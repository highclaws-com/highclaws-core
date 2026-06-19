import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Header, HTTPException
import psycopg
from psycopg.rows import dict_row

from s3 import publish_s3_quota_file

DB_URL = os.environ.get("DB_URL")


def init_db():
    try:
        with psycopg.connect(DB_URL, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingPlans" (
                        id SERIAL PRIMARY KEY,
                        name TEXT NOT NULL,
                        price_cents INTEGER NOT NULL,
                        billing_cycle TEXT NOT NULL,
                        auto_renew BOOLEAN DEFAULT true,
                        monthly_quota__trial_hours INTEGER DEFAULT NULL,
                        monthly_quota__s3_cents INTEGER NOT NULL,
                        active_usage_bar__vps_unit INTEGER NOT NULL,
                        CHECK (price_cents >= 0),
                        CHECK (billing_cycle IN ('monthly', 'yearly')),
                        CHECK (
                            monthly_quota__trial_hours IS NULL
                            OR monthly_quota__trial_hours >= 0
                        ),
                        CHECK (monthly_quota__s3_cents >= 0),
                        CHECK (active_usage_bar__vps_unit >= 0)
                    )
                ''')
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingSubs" (
                        id SERIAL PRIMARY KEY,
                        uid INTEGER NOT NULL,
                        plan_id INTEGER NOT NULL REFERENCES "BillingPlans" (id),
                        pending_plan_id INTEGER REFERENCES "BillingPlans" (id),
                        pay_provider TEXT DEFAULT 'stripe',
                        pay_custom_id TEXT,
                        pay_sub_id TEXT UNIQUE,
                        cycle_start TIMESTAMP WITH TIME ZONE NOT NULL,
                        cycle_end TIMESTAMP WITH TIME ZONE NOT NULL,
                        UNIQUE (uid),
                        CHECK (cycle_end > cycle_start)
                    )
                ''')
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingUsage" (
                        id SERIAL PRIMARY KEY,
                        uid INTEGER NOT NULL,
                        sub_id INTEGER NOT NULL REFERENCES "BillingSubs" (id),
                        month_start TIMESTAMP WITH TIME ZONE NOT NULL,
                        month_end TIMESTAMP WITH TIME ZONE NOT NULL,
                        period_closed_at TIMESTAMP WITH TIME ZONE,
                        used_quota__trial_hours INTEGER NOT NULL DEFAULT 0,
                        used_quota__s3_cents INTEGER NOT NULL DEFAULT 0,
                        s3_quota_file_published_at TIMESTAMP WITH TIME ZONE,
                        UNIQUE (sub_id, month_start),
                        CHECK (month_end > month_start),
                        CHECK (used_quota__trial_hours >= 0),
                        CHECK (used_quota__s3_cents >= 0)
                    )
                ''')
                cur.execute('''
                    CREATE INDEX IF NOT EXISTS "BillingUsageUnclosedExpiredIdx"
                    ON "BillingUsage" (month_end)
                    WHERE period_closed_at IS NULL
                ''')
    except Exception as e:
        print(f"Failed to initialize database tables: {e}")
        raise


def add_usage_period_record(uid, sub_id, cycle_start, monthly_quota__s3_cents):
    """Create the first BillingUsage row for a new subscription,
    publish the corresponding quota.json, and stamp s3_quota_file_published_at.
    """
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                '''
                INSERT INTO "BillingUsage" (
                    uid,
                    sub_id,
                    month_start,
                    month_end
                )
                VALUES (%s, %s, %s, %s + INTERVAL '1 month')
                RETURNING id, month_start, month_end
                ''',
                (uid, sub_id, cycle_start, cycle_start)
            )
            usage_id, month_start, month_end = cur.fetchone()

            publish_s3_quota_file(
                uid, sub_id, month_start, month_end, monthly_quota__s3_cents,
            )
            cur.execute(
                '''
                UPDATE "BillingUsage"
                SET s3_quota_file_published_at = now()
                WHERE id = %s
                RETURNING s3_quota_file_published_at
                ''',
                (usage_id,)
            )
            s3_quota_file_published_at = cur.fetchone()[0]
        conn.commit()

    return {
        "id": usage_id,
        "uid": uid,
        "sub_id": sub_id,
        "month_start": month_start,
        "month_end": month_end,
        "s3_quota_file_published_at": s3_quota_file_published_at,
    }


def update_subscription_plan(cur, sub_id, set_clause, values):
    cur.execute(
        f'''
        UPDATE "BillingSubs"
        SET {set_clause}
        WHERE id = %s
        RETURNING id, uid, plan_id, pending_plan_id, cycle_start, cycle_end
        ''',
        (*values, sub_id)
    )
    return cur.fetchone()


def update_subscription_usage(cur, uid, sub_id, target_plan):
    cur.execute(
        '''
        SELECT id, month_start, month_end
        FROM "BillingUsage"
        WHERE sub_id = %s
          AND month_start <= now()
          AND month_end > now()
          AND period_closed_at IS NULL
        ''',
        (sub_id,)
    )
    usage = cur.fetchone()

    if usage is not None:
        publish_s3_quota_file(
            uid,
            sub_id,
            usage["month_start"],
            usage["month_end"],
            target_plan["monthly_quota__s3_cents"],
        )
        cur.execute(
            '''
            UPDATE "BillingUsage"
            SET s3_quota_file_published_at = now()
            WHERE id = %s
            RETURNING id, uid, sub_id, month_start, month_end, s3_quota_file_published_at
            ''',
            (usage["id"],)
        )
        usage = cur.fetchone()

    return usage


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(lifespan=lifespan)


@app.post("/api/v1/subscribe/{plan_id}")
def subscribe(plan_id: int, uid: int = Header(alias="X-User-Uid")):
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    '''
                    INSERT INTO "BillingSubs" (
                        uid,
                        plan_id,
                        cycle_start,
                        cycle_end
                    )
                    SELECT
                        %s,
                        p.id,
                        now(),
                        CASE p.billing_cycle
                            WHEN 'monthly' THEN now() + INTERVAL '1 month'
                            WHEN 'yearly' THEN now() + INTERVAL '1 year'
                        END
                    FROM "BillingPlans" p
                    WHERE p.id = %s
                    RETURNING id, uid, plan_id, cycle_start, cycle_end
                    ''',
                    (uid, plan_id)
                )
                sub = cur.fetchone()
            conn.commit()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="User already has a subscription")

    if sub is None:
        raise HTTPException(status_code=404, detail="Plan not found")

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                '''
                SELECT monthly_quota__s3_cents
                FROM "BillingPlans"
                WHERE id = %s
                ''',
                (plan_id,)
            )
            monthly_quota__s3_cents = cur.fetchone()[0]

    try:
        usage = add_usage_period_record(
            uid,
            sub["id"],
            sub["cycle_start"],
            monthly_quota__s3_cents,
        )
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Usage period already initialized")

    return {
        "uid": uid,
        "subscription": sub,
        "usage": usage,
    }


@app.post("/api/v1/change-plan/{target_plan_id}")
def change_plan(target_plan_id: int, uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT
                    s.id AS sub_id,
                    s.plan_id AS current_plan_id,
                    p.price_cents AS current_price_cents,
                    to_jsonb(t) AS target_plan
                FROM "BillingSubs" s
                JOIN "BillingPlans" p ON p.id = s.plan_id
                LEFT JOIN "BillingPlans" t ON t.id = %s
                WHERE s.uid = %s
                FOR UPDATE OF s
                ''',
                (target_plan_id, uid)
            )
            sub = cur.fetchone()
            if sub is None:
                raise HTTPException(status_code=404, detail="No subscription found with user")

            target_plan = sub["target_plan"]
            if target_plan is None:
                raise HTTPException(status_code=404, detail="Plan not found")

            usage = None
            if target_plan["price_cents"] < sub["current_price_cents"]:
                subscription = update_subscription_plan(
                    cur, sub["sub_id"],
                    "pending_plan_id = %s",
                    (target_plan["id"],),
                )
                response = {
                    "uid": uid,
                    "change": "pending_downgrade",
                    "subscription": subscription,
                }
            else:
                subscription = update_subscription_plan(
                    cur, sub["sub_id"],
                    "plan_id = %s, pending_plan_id = NULL",
                    (target_plan["id"],),
                )
                usage = update_subscription_usage(cur, uid, sub["sub_id"], target_plan)
                response = {
                    "uid": uid,
                    "change": "immediate_upgrade",
                    "subscription": subscription,
                    "usage": usage,
                }

            conn.commit()

    return response


@app.get("/api/v1/billing-info")
def get_billing_info(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT
                    s.uid AS uid,
                    to_jsonb(s) AS subscription,
                    to_jsonb(p) AS plan,
                    to_jsonb(pp) AS pending_plan,
                    to_jsonb(u) AS current_usage
                FROM "BillingSubs" s
                JOIN "BillingPlans" p ON p.id = s.plan_id
                LEFT JOIN "BillingPlans" pp ON pp.id = s.pending_plan_id
                LEFT JOIN "BillingUsage" u
                  ON u.sub_id = s.id
                 AND u.month_start <= now()
                 AND u.month_end > now()
                 AND u.period_closed_at IS NULL
                WHERE s.uid = %s
                ''',
                (uid,)
            )
            row = cur.fetchone()

    if row is None:
        return {
            "uid": uid,
            "subscription": None
        }

    return row


@app.get("/api/v1/vps-quota/{uid}")
def get_vps_quota(uid: int):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            # LEFT JOIN keeps the subscription row even when there is no current
            # BillingUsage row. That can happen briefly while the rollover worker
            # is creating the new month. In that case u.id is NULL, and the WHERE
            # clause below allows the user optimistically instead of failing them.
            cur.execute(
                '''
                SELECT
                    p.active_usage_bar__vps_unit AS vps_unit
                FROM "BillingSubs" s
                JOIN "BillingPlans" p ON p.id = s.plan_id
                LEFT JOIN "BillingUsage" u
                  ON u.sub_id = s.id
                 AND u.month_start <= now()
                 AND u.month_end > now()
                 AND u.period_closed_at IS NULL
                WHERE s.uid = %s
                  AND (
                      u.id IS NULL
                      OR u.used_quota__trial_hours < p.monthly_quota__trial_hours
                  )
                ''',
                (uid,)
            )
            row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=403, detail="No available trial quota")

    return row


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
