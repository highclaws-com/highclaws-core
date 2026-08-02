import json
import math
import os

import psycopg
from psycopg.rows import dict_row
from s3 import query_s3_usage_cents, publish_s3_quota_file
from s3 import mock_s3_usage as mock_s3_usage_file

DB_URL = os.environ["DB_URL"]


def quota_refresh_s3_usage_batched(limit=100):
    """ To be called by background worker(s) """
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT id, uid, sub_id, month_start, month_end
                FROM "BillingUsage"
                WHERE period_closed_at IS NULL
                  AND month_start <= now()
                  AND month_end > now()
                ORDER BY month_start
                FOR UPDATE SKIP LOCKED
                LIMIT %s
                ''',
                (limit,)
            )
            rows = cur.fetchall()

            refreshed = []
            for row in rows:
                used_quota__s3_cents = query_s3_usage_cents(
                    row["uid"], row["sub_id"],
                    row["month_start"], row["month_end"],
                )
                cur.execute(
                    '''
                    UPDATE "BillingUsage"
                    SET used_quota__s3_cents = %s
                    WHERE id = %s
                    RETURNING id
                    ''',
                    (used_quota__s3_cents, row["id"])
                )
                refreshed.append(cur.fetchone())

            conn.commit()
            return refreshed


def quota_assign_user_s3_budget(cur, usage, total_quota_s3_cents):
    if usage["period_closed_at"] is not None:
        return usage

    publish_s3_quota_file(
        usage["uid"],
        usage["sub_id"],
        usage["month_start"],
        usage["month_end"],
        total_quota_s3_cents,
    )
    return usage


def _quota_close_usage_before(cur, uid, sub_id, period_start):
    cur.execute(
        '''
        SELECT *
        FROM "BillingUsage"
        WHERE uid = %s
          AND sub_id = %s
          -- Use < instead of <= so we don't accidentally close the current active period
          -- when handling a mid-cycle update (where period_start equals the active month_start)
          AND month_start < %s
          AND period_closed_at IS NULL
        ORDER BY month_end
        FOR UPDATE
        ''',
        (uid, sub_id, period_start)
    )
    for row in cur.fetchall():
        used_quota__s3_cents = query_s3_usage_cents(
            uid, sub_id, row["month_start"], row["month_end"],
        )
        cur.execute(
            '''
            UPDATE "BillingUsage"
            SET used_quota__s3_cents = %s,
                period_closed_at = now()
            WHERE id = %s
            RETURNING *
            ''',
            (used_quota__s3_cents, row["id"])
        )


def _quota_upsert_usage(
    cur, uid, sub_id, month_start, month_end
):
    cur.execute(
        '''
        INSERT INTO "BillingUsage" (uid, sub_id, month_start, month_end)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (sub_id, month_start) DO UPDATE
        SET month_end = EXCLUDED.month_end
        WHERE "BillingUsage".period_closed_at IS NULL
        RETURNING *
        ''',
        (uid, sub_id, month_start, month_end)
    )
    usage = cur.fetchone()

    if usage is None:
        cur.execute(
            '''
            SELECT *
            FROM "BillingUsage"
            WHERE sub_id = %s
              AND month_start = %s
            ''',
            (sub_id, month_start)
        )
        usage = cur.fetchone()

    return usage


def quota_rolling(cur, uid, sub_id, cycle_start, cycle_end, close_current=False):
    usage = _quota_upsert_usage(cur, uid, sub_id, cycle_start, cycle_end)
    close_before_time = cycle_end if close_current else cycle_start
    _quota_close_usage_before(cur, uid, sub_id, close_before_time)
    return usage


def mock_s3_usage(uid, used_s3_cents):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT uid, sub_id, month_start
                FROM "BillingUsage"
                WHERE uid = %s
                  AND period_closed_at IS NULL
                  AND month_start <= now()
                  AND month_end > now()
                ORDER BY month_start DESC
                LIMIT 1
                ''',
                (uid,)
            )
            usage = cur.fetchone()

    if usage is None:
        raise ValueError(f"No active billing usage found for uid {uid}")

    return mock_s3_usage_file(
        usage["uid"],
        usage["sub_id"],
        usage["month_start"],
        used_s3_cents,
    )


def _calculate_model_quota(used_model_tokens, plan_quantity, plan_name):
    with open(
        os.environ.get("MODEL_PRICING_PATH", "/app/model_pricing.json"),
        encoding="utf-8",
    ) as f:
        pricing = json.load(f)

    used_microdollars = 0
    for model, used in used_model_tokens.items():
        model_pricing = pricing.get(model, pricing["_"])
        used_microdollars += (
            used.get("input_tokens", 0) * model_pricing["input_price"]
            + used.get("output_tokens", 0) * model_pricing["output_price"]
        )

    plan_quota = pricing["quota_per_plan_quantity"]
    return {
        "used_microdollars": math.ceil(used_microdollars),
        "quota_microdollars": (
            plan_quota.get(plan_name, plan_quota["_"])
            * plan_quantity
        ),
        "pricing": pricing,
    }


def get_sandbox_model_quota(provision_id: str):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    usage.id AS usage_id,
                    usage.month_start AS period_start,
                    usage.model_usage_reset_at,
                    usage.used_quota__model_tokens,
                    sub.quantity AS plan_quantity,
                    plan.name AS plan_name
                FROM "Sandbox" sandbox
                JOIN "BillingSubs" sub ON sub.uid = sandbox.user_uid
                JOIN "BillingPlans" plan ON plan.id = sub.intended_plan_id
                JOIN "BillingUsage" usage ON usage.sub_id = sub.id
                    AND usage.period_closed_at IS NULL
                WHERE sandbox.provision_id = %s
                  AND sandbox.status NOT IN ('deleted', 'deleting', 'failure')
                  AND sub.paygate_status IN ('active', 'trialing', 'past_due')
                ORDER BY usage.month_start DESC
                LIMIT 1
                """,
                (provision_id,),
            )
            row = cur.fetchone()
            if row is None:
                return None

    return {
        "usage_id": row["usage_id"],
        "period_start": row["period_start"],
        "model_usage_reset_at": row["model_usage_reset_at"],
        **_calculate_model_quota(
            used_model_tokens=row["used_quota__model_tokens"],
            plan_quantity=row["plan_quantity"],
            plan_name=row["plan_name"],
        ),
    }


def get_user_model_quota(uid: int):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT
                    usage.used_quota__model_tokens,
                    sub.quantity AS plan_quantity,
                    plan.name AS plan_name
                FROM "BillingSubs" sub
                JOIN "BillingPlans" plan ON plan.id = sub.intended_plan_id
                JOIN "BillingUsage" usage ON usage.sub_id = sub.id
                    AND usage.period_closed_at IS NULL
                WHERE sub.uid = %s
                  AND sub.paygate_status IN ('active', 'trialing', 'past_due')
                ORDER BY usage.month_start DESC
                LIMIT 1
                ''',
                (uid,),
            )
            row = cur.fetchone()
            if row is None:
                return {
                    "used_quota__model_tokens": {},
                    "used_microdollars": 0,
                    "quota_microdollars": 0,
                }

    quota = _calculate_model_quota(
        used_model_tokens=row["used_quota__model_tokens"],
        plan_quantity=row["plan_quantity"],
        plan_name=row["plan_name"],
    )
    return {
        "used_quota__model_tokens": row["used_quota__model_tokens"],
        "used_microdollars": quota["used_microdollars"],
        "quota_microdollars": quota["quota_microdollars"],
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--uid", type=int, required=True)
    parser.add_argument("--used-s3-cents", type=int, required=True)
    args = parser.parse_args()

    print(mock_s3_usage(uid=args.uid, used_s3_cents=args.used_s3_cents))
