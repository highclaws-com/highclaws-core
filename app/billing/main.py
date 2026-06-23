import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta

import stripe
import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from s3 import publish_s3_quota_file, query_s3_usage_cents


DB_URL = os.environ["DB_URL"]
stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
STRIPE_WEBHOOK_SECRET = os.environ["STRIPE_WEBHOOK_SECRET"]
LIKELY_ACTIVE_STATUSES = ("active", "trialing", "past_due")
BILLING_ADVISORY_LOCK_NAMESPACE = 714281
STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY = os.environ.get(
    "STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY", "monthly_quota__trial_hours"
)
STRIPE_METADATA_S3_CENTS_QUOTA_KEY = os.environ.get(
    "STRIPE_METADATA_S3_CENTS_QUOTA_KEY", "monthly_quota__s3_cents"
)
STRIPE_METADATA_VPS_UNIT_QUOTA_KEY = os.environ.get(
    "STRIPE_METADATA_VPS_UNIT_QUOTA_KEY", "active_usage_bar__vps_unit"
)


def init_db_schema():
    try:
        with psycopg.connect(DB_URL, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingPlans" (
                        id SERIAL PRIMARY KEY,
                        name TEXT NOT NULL,
                        paygate_price_id_recurring TEXT NOT NULL UNIQUE,
                        paygate_price_id_onetime TEXT NOT NULL UNIQUE,
                        price_cents INTEGER NOT NULL,
                        monthly_quota__trial_hours INTEGER DEFAULT NULL,
                        monthly_quota__s3_cents INTEGER NOT NULL,
                        active_usage_bar__vps_unit INTEGER NOT NULL,
                        CHECK (price_cents >= 0),
                        CHECK (
                            monthly_quota__trial_hours IS NULL
                            OR monthly_quota__trial_hours >= 0
                        ),
                        CHECK (monthly_quota__s3_cents >= 0),
                        CHECK (active_usage_bar__vps_unit >= 0)
                    )
                ''')

                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingIntents" (
                        id SERIAL PRIMARY KEY,
                        uid INTEGER NOT NULL,
                        kind TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'open',
                        target_plan_id INTEGER NOT NULL REFERENCES "BillingPlans" (id),
                        target_quantity INTEGER NOT NULL,
                        target_auto_renew BOOLEAN NOT NULL,
                        expected_paygate_sub_id TEXT,
                        checkout_session_id TEXT UNIQUE,
                        paygate_cache JSONB,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                        expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
                        completed_at TIMESTAMP WITH TIME ZONE,
                        CHECK (target_quantity >= 1),
                        CHECK (status IN ('open', 'pending', 'completed', 'canceled', 'expired'))
                    )
                ''')

                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingEntitlements" (
                        id SERIAL PRIMARY KEY,
                        uid INTEGER NOT NULL,
                        plan_id INTEGER NOT NULL REFERENCES "BillingPlans" (id),
                        quantity INTEGER NOT NULL DEFAULT 1,
                        source TEXT NOT NULL,
                        source_id TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'active',
                        paygate_customer_id TEXT,
                        paygate_status TEXT,
                        paygate_sub_id TEXT,
                        paygate_cache JSONB,
                        starts_at TIMESTAMP WITH TIME ZONE NOT NULL,
                        ends_at TIMESTAMP WITH TIME ZONE NOT NULL,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                        UNIQUE (source, source_id),
                        CHECK (quantity >= 1),
                        CHECK (source IN ('free', 'stripe_subscription', 'stripe_onetime')),
                        CHECK (status IN ('active', 'expired', 'canceled')),
                        CHECK (ends_at > starts_at)
                    )
                ''')

                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingUsage" (
                        id SERIAL PRIMARY KEY,
                        uid INTEGER NOT NULL,
                        sub_id INTEGER NOT NULL REFERENCES "BillingEntitlements" (id),
                        month_start TIMESTAMP WITH TIME ZONE NOT NULL,
                        month_end TIMESTAMP WITH TIME ZONE NOT NULL,
                        period_closed_at TIMESTAMP WITH TIME ZONE,
                        used_quota__trial_hours INTEGER NOT NULL DEFAULT 0,
                        used_quota__s3_cents INTEGER NOT NULL DEFAULT 0,
                        UNIQUE (sub_id, month_start),
                        CHECK (month_end > month_start),
                        CHECK (used_quota__trial_hours >= 0),
                        CHECK (used_quota__s3_cents >= 0)
                    )
                ''')

                seed_billing_plans_from_stripe(cur)

    except Exception as e:
        print(f"Failed to initialize database tables: {e}")
        raise


def seed_billing_plans_from_stripe(cur):
    try:
        products = stripe.Product.list(active=True)
        for product in products.data:
            metadata = product.metadata

            # Only active (non-archived) Stripe prices are used for seeding!
            # This avoids users picking up old plans that we do not want to offer.
            prices = stripe.Price.list(product=product.id, active=True)
            recurring_price = None
            onetime_price = None

            for p in prices.data:
                if p.type == 'recurring':
                    recurring_price = p
                elif p.type == 'one_time':
                    onetime_price = p

            if not recurring_price or not onetime_price:
                print(f"Skipping product {product.name}: missing recurring or one_time price.")
                continue

            price_cents = recurring_price.unit_amount

            trial_hours = metadata.get(STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY)
            trial_hours = int(trial_hours) if trial_hours else None

            s3_cents = int(metadata.get(STRIPE_METADATA_S3_CENTS_QUOTA_KEY, 0))
            vps_unit = int(metadata.get(STRIPE_METADATA_VPS_UNIT_QUOTA_KEY, 0))

            cur.execute('''
                INSERT INTO "BillingPlans" (
                    name, paygate_price_id_recurring, paygate_price_id_onetime,
                    price_cents, monthly_quota__trial_hours, monthly_quota__s3_cents,
                    active_usage_bar__vps_unit
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                -- ON CONFLICT DO NOTHING enforces immutable billing plans.
                -- If you want to change quotas/pricing, create a NEW product on Stripe.
                -- Do NOT silently rewrite historical DB rows, which would break legacy users.
                ON CONFLICT DO NOTHING
            ''', (
                product.name, recurring_price.id, onetime_price.id,
                price_cents, trial_hours, s3_cents, vps_unit
            ))
        print("Successfully seeded billing plans from Stripe.")

    except Exception as e:
        print(f"Failed to seed billing plans from Stripe: {e}")


def refresh_open_s3_usage_batch(limit=100):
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


def assign_usage_s3_quota(cur, usage, total_quota_s3_cents):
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


def upsert_usage_period(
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

    # If the row already exists but is closed (period_closed_at IS NOT NULL),
    # we gracefully catch this by manually SELECTing the existing closed row.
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
        # the upsert above guarantees this returns a row!
        usage = cur.fetchone()

    return usage


def close_usage_periods_before(cur, uid, sub_id, period_start):
    cur.execute(
        '''
        SELECT *
        FROM "BillingUsage"
        WHERE uid = %s
          AND sub_id = %s
          AND month_start < %s
          AND period_closed_at IS NULL
        ORDER BY month_start
        FOR UPDATE
        ''',
        (uid, sub_id, period_start)
    )
    rows = cur.fetchall()

    closed = []
    for row in rows:
        used_quota__s3_cents = query_s3_usage_cents(
            uid, sub_id, row["month_start"], period_start,
        )
        cur.execute(
            '''
            UPDATE "BillingUsage"
            SET used_quota__s3_cents = %s,
                month_end = %s,
                period_closed_at = now()
            WHERE id = %s
            RETURNING *
            ''',
            (used_quota__s3_cents, period_start, row["id"])
        )
        closed.append(cur.fetchone())

    return closed


def get_customer_id(cur, uid):
    cur.execute(
        '''
        SELECT paygate_customer_id
        FROM "BillingEntitlements"
        WHERE uid = %s
          AND paygate_customer_id IS NOT NULL
        ORDER BY created_at DESC, id DESC
        LIMIT 1
        ''',
        (uid,)
    )
    row = cur.fetchone()
    return row["paygate_customer_id"] if row else None


def get_current_entitlement(cur, uid, for_update=False):
    cur.execute(
        f'''
        SELECT ent.*, plan.price_cents
        FROM "BillingEntitlements" ent
        JOIN "BillingPlans" plan ON plan.id = ent.plan_id
        WHERE ent.uid = %s
          AND ent.status = 'active'
          AND ent.starts_at <= now()
          AND (ent.source = 'free' OR ent.ends_at > now())
        ORDER BY ent.starts_at DESC, ent.id DESC
        LIMIT 1
        {'FOR UPDATE OF ent' if for_update else ''}
        ''',
        (uid,)
    )
    return cur.fetchone()


def create_intent(
    cur, uid, kind, plan, quantity, auto_renew,
    expected_paygate_sub_id=None, status="open", expires_at=None
):
    cur.execute(
        '''
        SELECT checkout_session_id
        FROM "BillingIntents"
        WHERE uid = %s
          AND status IN ('open', 'pending')
          AND checkout_session_id IS NOT NULL
        FOR UPDATE
        ''',
        (uid,)
    )
    old_checkout_session_ids = [row["checkout_session_id"] for row in cur.fetchall()]
    cur.execute(
        '''
        UPDATE "BillingIntents"
        SET status = 'canceled'
        WHERE uid = %s
          AND status IN ('open', 'pending')
        ''',
        (uid,)
    )
    for checkout_session_id in old_checkout_session_ids:
        try:
            stripe.checkout.Session.expire(checkout_session_id)
        except stripe.error.InvalidRequestError:
            pass

    cur.execute(
        '''
        INSERT INTO "BillingIntents" (
            uid, kind, status, target_plan_id, target_quantity,
            target_auto_renew, expected_paygate_sub_id, expires_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, COALESCE(%s, now() + INTERVAL '1 hour'))
        RETURNING *
        ''',
        (
            uid, kind, status, plan["id"], quantity, auto_renew,
            expected_paygate_sub_id, expires_at
        )
    )
    return cur.fetchone()


def load_intent(cur, intent_id, for_update=False):
    cur.execute(
        f'''
        SELECT intent.*
        FROM "BillingIntents" intent
        WHERE intent.id = %s
        {'FOR UPDATE OF intent' if for_update else ''}
        ''',
        (intent_id,)
    )
    return cur.fetchone()


def complete_intent(cur, intent_id, paygate_cache=None):
    cur.execute(
        '''
        UPDATE "BillingIntents"
        SET status = 'completed',
            completed_at = now(),
            paygate_cache = COALESCE(%s, paygate_cache)
        WHERE id = %s
        ''',
        (Jsonb(paygate_cache) if paygate_cache is not None else None, intent_id)
    )


def cancel_intent(cur, intent_id, paygate_cache=None):
    cur.execute(
        '''
        UPDATE "BillingIntents"
        SET status = 'canceled',
            paygate_cache = COALESCE(%s, paygate_cache)
        WHERE id = %s
        ''',
        (Jsonb(paygate_cache) if paygate_cache is not None else None, intent_id)
    )


def upsert_entitlement(
    cur, uid, plan, quantity, source, source_id,
    starts_at, ends_at,
    status="active",
    paygate_customer_id=None,
    paygate_status=None,
    paygate_sub_id=None,
    paygate_cache=None,
):
    cur.execute(
        '''
        INSERT INTO "BillingEntitlements" (
            uid, plan_id, quantity, source, source_id, status,
            paygate_customer_id, paygate_status, paygate_sub_id,
            paygate_cache, starts_at, ends_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (source, source_id) DO UPDATE
        SET uid = EXCLUDED.uid,
            plan_id = EXCLUDED.plan_id,
            quantity = EXCLUDED.quantity,
            status = EXCLUDED.status,
            paygate_customer_id = COALESCE(
                EXCLUDED.paygate_customer_id,
                "BillingEntitlements".paygate_customer_id
            ),
            paygate_status = EXCLUDED.paygate_status,
            paygate_sub_id = EXCLUDED.paygate_sub_id,
            paygate_cache = EXCLUDED.paygate_cache,
            starts_at = EXCLUDED.starts_at,
            ends_at = EXCLUDED.ends_at
        RETURNING *
        ''',
        (
            uid, plan["id"], quantity, source, source_id, status,
            paygate_customer_id, paygate_status, paygate_sub_id,
            Jsonb(paygate_cache) if paygate_cache is not None else None,
            starts_at, ends_at
        )
    )
    entitlement = cur.fetchone()

    if status == "active":
        usage = upsert_usage_period(cur, uid, entitlement["id"], starts_at, ends_at)
        assign_usage_s3_quota(
            cur, usage,
            plan["monthly_quota__s3_cents"] * entitlement["quantity"]
        )

        if starts_at <= datetime.now(timezone.utc):
            cur.execute(
                '''
                SELECT id
                FROM "BillingEntitlements"
                WHERE uid = %s
                  AND id <> %s
                  AND status = 'active'
                  AND starts_at <= %s
                  AND (source = 'free' OR ends_at > %s)
                FOR UPDATE
                ''',
                (uid, entitlement["id"], starts_at, starts_at)
            )
            for old in cur.fetchall():
                close_usage_periods_before(cur, uid, old["id"], starts_at)
            cur.execute(
                '''
                UPDATE "BillingEntitlements"
                SET status = 'expired'
                WHERE uid = %s
                  AND id <> %s
                  AND status = 'active'
                  AND starts_at <= %s
                  AND (source = 'free' OR ends_at > %s)
                ''',
                (uid, entitlement["id"], starts_at, starts_at)
            )

    return entitlement


def sync_stripe_subscription(cur, subscription, uid=None, intent=None):
    price_id = subscription["items"]["data"][0]["price"]["id"]
    quantity = subscription["items"]["data"][0]["quantity"]
    status = subscription["status"]
    sub_id = subscription["id"]
    customer_id = subscription["customer"]

    cur.execute(
        'SELECT * FROM "BillingPlans" WHERE paygate_price_id_recurring = %s',
        (price_id,)
    )
    plan = cur.fetchone()
    if not plan:
        return False

    cur.execute(
        '''
        SELECT *
        FROM "BillingEntitlements"
        WHERE source = 'stripe_subscription'
          AND source_id = %s
        FOR UPDATE
        ''',
        (sub_id,)
    )
    existing = cur.fetchone()

    metadata = subscription.get("metadata") or {}
    intent_id = metadata.get("intent_id")
    if intent is None and intent_id:
        intent = load_intent(cur, int(intent_id), for_update=True)

    if uid is None:
        if existing:
            uid = existing["uid"]
        elif intent and intent["status"] == "open":
            uid = intent["uid"]
        elif metadata.get("uid"):
            uid = int(metadata["uid"])
        else:
            return False

    cur.execute('SELECT pg_advisory_xact_lock(%s, %s)', (BILLING_ADVISORY_LOCK_NAMESPACE, uid))

    period_start = datetime.fromtimestamp(
        int(subscription["current_period_start"]), tz=timezone.utc
    )
    period_end = datetime.fromtimestamp(
        int(subscription["current_period_end"]), tz=timezone.utc
    )

    if status not in LIKELY_ACTIVE_STATUSES:
        if existing:
            cur.execute(
                '''
                UPDATE "BillingEntitlements"
                SET status = 'canceled',
                    paygate_status = %s,
                    paygate_cache = %s,
                    ends_at = %s
                WHERE id = %s
                ''',
                (
                    status,
                    Jsonb(subscription._to_dict_recursive() if hasattr(subscription, "_to_dict_recursive") else dict(subscription)),
                    period_end,
                    existing["id"]
                )
            )

        if intent and intent["status"] == "open" and intent["kind"] == "sub_to_free":
            cur.execute('SELECT * FROM "BillingPlans" WHERE id = %s', (intent["target_plan_id"],))
            free_plan = cur.fetchone()
            now = datetime.now(timezone.utc)
            upsert_entitlement(
                cur, intent["uid"], free_plan, 1, "free", f"free:{intent['uid']}",
                now, now + timedelta(days=30)
            )
            complete_intent(cur, intent["id"], subscription._to_dict_recursive() if hasattr(subscription, "_to_dict_recursive") else dict(subscription))
        return True

    if not existing and (not intent or intent["status"] != "open"):
        return False
    if existing and existing["status"] != "active" and (not intent or intent["status"] != "open"):
        return True

    upsert_entitlement(
        cur, uid, plan, quantity,
        "stripe_subscription", sub_id,
        period_start, period_end,
        paygate_customer_id=customer_id,
        paygate_status=status,
        paygate_sub_id=sub_id,
        paygate_cache=subscription._to_dict_recursive() if hasattr(subscription, "_to_dict_recursive") else dict(subscription)
    )
    if intent and intent["status"] == "open":
        complete_intent(cur, intent["id"], subscription._to_dict_recursive() if hasattr(subscription, "_to_dict_recursive") else dict(subscription))
    return True


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db_schema()
    yield


app = FastAPI(lifespan=lifespan)


class PlanRequest(BaseModel):
    success_url: str | None = None
    cancel_url: str | None = None
    auto_renew: bool
    quantity: int = Field(ge=1)


def create_checkout_for_intent(cur, intent, plan, payload, customer_id=None):
    checkout_params = {
        "mode": "subscription" if intent["target_auto_renew"] else "payment",
        "line_items": [
            {
                "price": (
                    plan["paygate_price_id_recurring"]
                    if intent["target_auto_renew"]
                    else plan["paygate_price_id_onetime"]
                ),
                "quantity": intent["target_quantity"],
            }
        ],
        "success_url": payload.success_url,
        "cancel_url": payload.cancel_url,
        "metadata": {
            "intent_id": str(intent["id"]),
            "uid": str(intent["uid"]),
        },
    }

    if customer_id:
        checkout_params["customer"] = customer_id
    elif not intent["target_auto_renew"]:
        checkout_params["customer_creation"] = "always"

    if intent["target_auto_renew"]:
        checkout_params["subscription_data"] = {
            "metadata": {
                "uid": str(intent["uid"]),
                "intent_id": str(intent["id"]),
            }
        }
    else:
        checkout_params["saved_payment_method_options"] = {"payment_link": "optional"}
        checkout_params["payment_intent_data"] = {"setup_future_usage": "off_session"}

    session = stripe.checkout.Session.create(
        **checkout_params,
        idempotency_key=f"billing-intent-{intent['id']}-checkout"
    )
    cur.execute(
        '''
        UPDATE "BillingIntents"
        SET checkout_session_id = %s,
            paygate_cache = %s
        WHERE id = %s
        ''',
        (
            session["id"],
            Jsonb(session._to_dict_recursive() if hasattr(session, "_to_dict_recursive") else dict(session)),
            intent["id"]
        )
    )
    return {
        "code": "CHECKOUT_REQUIRED",
        "checkout_session_id": session["id"],
        "checkout_url": session["url"],
        "subscription": None
    }


def setup_free_entitlement(cur, uid, plan):
    now = datetime.now(timezone.utc)
    entitlement = upsert_entitlement(
        cur, uid, plan, 1, "free", f"free:{uid}",
        now, now + timedelta(days=30)
    )
    return {
        "code": "PLAN_UPDATED",
        "subscription": entitlement,
    }


def refund_checkout_payment(session, reason):
    payment_intent = session.get("payment_intent")
    if not payment_intent:
        return False

    stripe.Refund.create(
        payment_intent=payment_intent,
        metadata={
            "checkout_session_id": session["id"],
            "reason": reason,
        },
        idempotency_key=f"billing-checkout-{session['id']}-refund"
    )
    return True


def cancel_and_refund_checkout_subscription(session, intent):
    subscription_id = session.get("subscription")
    if not subscription_id:
        return False

    subscription = stripe.Subscription.retrieve(subscription_id)
    if subscription["status"] != "canceled":
        stripe.Subscription.delete(
            subscription_id,
            idempotency_key=f"billing-intent-{intent['id']}-cancel-stale-sub"
        )

    latest_invoice_id = subscription.get("latest_invoice")
    if latest_invoice_id:
        invoice = stripe.Invoice.retrieve(latest_invoice_id)
        payment_intent = invoice.get("payment_intent")
        if payment_intent:
            stripe.Refund.create(
                payment_intent=payment_intent,
                metadata={
                    "checkout_session_id": session["id"],
                    "subscription_id": subscription_id,
                    "reason": "stale_subscription_checkout",
                },
                idempotency_key=f"billing-checkout-{session['id']}-subscription-refund"
            )

    return True


def apply_paid_onetime_checkout(cur, intent, plan, session):
    current = get_current_entitlement(cur, intent["uid"], for_update=True)
    session_cache = session._to_dict_recursive() if hasattr(session, "_to_dict_recursive") else dict(session)

    if intent["expected_paygate_sub_id"]:
        if (
            not current
            or current["source"] != "stripe_subscription"
            or current["paygate_sub_id"] != intent["expected_paygate_sub_id"]
        ):
            refund_checkout_payment(session, "stale_sub_to_onetime_checkout")
            cancel_intent(cur, intent["id"], session_cache)
            return True

        subscription = stripe.Subscription.retrieve(intent["expected_paygate_sub_id"])
        if subscription["status"] != "canceled":
            stripe.Subscription.delete(
                intent["expected_paygate_sub_id"],
                idempotency_key=f"billing-intent-{intent['id']}-cancel-sub"
            )
        starts_at = datetime.now(timezone.utc)
    elif current and current["source"] == "stripe_subscription":
        refund_checkout_payment(session, "onetime_checkout_conflicts_with_subscription")
        cancel_intent(cur, intent["id"], session_cache)
        return True
    else:
        now = datetime.now(timezone.utc)
        cur.execute(
            '''
            SELECT max(ends_at) AS latest_onetime_end
            FROM "BillingEntitlements"
            WHERE uid = %s
              AND source = 'stripe_onetime'
              AND status = 'active'
              AND ends_at > %s
            ''',
            (intent["uid"], now)
        )
        latest_onetime = cur.fetchone()
        starts_at = latest_onetime["latest_onetime_end"] or now

    upsert_entitlement(
        cur, intent["uid"], plan,
        intent["target_quantity"],
        "stripe_onetime", session["id"],
        starts_at, starts_at + timedelta(days=30),
        paygate_customer_id=session.get("customer"),
        paygate_status=session.get("payment_status"),
        paygate_cache=session_cache
    )
    complete_intent(cur, intent["id"], session_cache)
    return True


@app.post("/api/v1/subscription/plan/{plan_id}")
def post_subscription_plan(
    plan_id: int,
    payload: PlanRequest,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT pg_advisory_xact_lock(%s, %s)', (BILLING_ADVISORY_LOCK_NAMESPACE, uid))
            cur.execute('SELECT * FROM "BillingPlans" WHERE id = %s', (plan_id,))
            plan = cur.fetchone()

            if plan is None:
                raise HTTPException(status_code=404, detail="PLAN_NOT_FOUND")

            current = get_current_entitlement(cur, uid, for_update=True)
            customer_id = (
                current["paygate_customer_id"]
                if current and current["paygate_customer_id"]
                else get_customer_id(cur, uid)
            )

            if plan["price_cents"] == 0:
                if current and current["source"] == "stripe_subscription":
                    intent = create_intent(
                        cur, uid, "sub_to_free", plan, 1, False,
                        expected_paygate_sub_id=current["paygate_sub_id"]
                    )
                    conn.commit()
                    subscription = stripe.Subscription.retrieve(current["paygate_sub_id"])
                    if subscription["status"] != "canceled":
                        stripe.Subscription.delete(
                            current["paygate_sub_id"],
                            idempotency_key=f"billing-intent-{intent['id']}-cancel-sub"
                        )
                    result = setup_free_entitlement(cur, uid, plan)
                    complete_intent(cur, intent["id"], subscription._to_dict_recursive() if hasattr(subscription, "_to_dict_recursive") else dict(subscription))
                else:
                    result = setup_free_entitlement(cur, uid, plan)
                conn.commit()
                return result

            if current and current["source"] == "stripe_subscription":
                if not payload.auto_renew and (not payload.success_url or not payload.cancel_url):
                    raise HTTPException(
                        status_code=400,
                        detail="MISSING_CHECKOUT_URLS"
                    )

                if payload.auto_renew:
                    intent = create_intent(
                        cur, uid, "sub_to_sub", plan, payload.quantity, True,
                        expected_paygate_sub_id=current["paygate_sub_id"]
                    )
                    conn.commit()
                    subscription = stripe.Subscription.retrieve(current["paygate_sub_id"])
                    item_id = subscription["items"]["data"][0]["id"]
                    subscription = stripe.Subscription.modify(
                        current["paygate_sub_id"],
                        items=[{
                            "id": item_id,
                            "price": plan["paygate_price_id_recurring"],
                            "quantity": payload.quantity
                        }],
                        proration_behavior="always_invoice",
                        payment_behavior="error_if_incomplete",
                        metadata={"uid": str(uid), "intent_id": str(intent["id"])},
                        idempotency_key=f"billing-intent-{intent['id']}-modify-sub"
                    )
                    sync_stripe_subscription(cur, subscription, uid=uid, intent=intent)
                    complete_intent(cur, intent["id"], subscription._to_dict_recursive() if hasattr(subscription, "_to_dict_recursive") else dict(subscription))
                    result = {"code": "PLAN_UPDATED"}
                else:
                    intent = create_intent(
                        cur, uid, "sub_to_onetime", plan, payload.quantity, False,
                        expected_paygate_sub_id=current["paygate_sub_id"]
                    )
                    conn.commit()
                    result = create_checkout_for_intent(cur, intent, plan, payload, customer_id)
                conn.commit()
                return result

            if current and current["source"] == "stripe_onetime" and payload.auto_renew:
                intent = create_intent(
                    cur, uid, "onetime_to_sub", plan, payload.quantity, True,
                    status="pending",
                    expires_at=current["ends_at"] + timedelta(days=1)
                )
                conn.commit()
                return {
                    "code": "PLAN_CHANGE_DEFERRED",
                    "starts_at": current["ends_at"],
                    "intent": intent,
                }

            if not payload.success_url or not payload.cancel_url:
                raise HTTPException(
                    status_code=400,
                    detail="MISSING_CHECKOUT_URLS"
                )
            intent = create_intent(
                cur, uid,
                "new_sub" if payload.auto_renew else "new_onetime",
                plan, payload.quantity, payload.auto_renew
            )
            conn.commit()
            result = create_checkout_for_intent(cur, intent, plan, payload, customer_id)
            conn.commit()
            return result


def handle_stripe_checkout_completed(cur, session):
    metadata = session.get("metadata") or {}
    intent_id = metadata.get("intent_id")
    if not intent_id:
        return False
    intent = load_intent(cur, int(intent_id), for_update=True)
    if not intent:
        return False
    cur.execute(
        'SELECT pg_advisory_xact_lock(%s, %s)',
        (BILLING_ADVISORY_LOCK_NAMESPACE, intent["uid"])
    )

    session_cache = session._to_dict_recursive() if hasattr(session, "_to_dict_recursive") else dict(session)
    if intent["checkout_session_id"] is None:
        cur.execute(
            'UPDATE "BillingIntents" SET checkout_session_id = %s WHERE id = %s',
            (session.get("id"), intent["id"])
        )
    elif intent["checkout_session_id"] != session.get("id"):
        if session.get("mode") == "payment" and session.get("payment_status") == "paid":
            refund_checkout_payment(session, "checkout_session_mismatch")
        elif session.get("mode") == "subscription":
            cancel_and_refund_checkout_subscription(session, intent)
        cancel_intent(cur, intent["id"], session_cache)
        return True

    cur.execute('SELECT * FROM "BillingPlans" WHERE id = %s', (intent["target_plan_id"],))
    plan = cur.fetchone()
    if not plan:
        if session.get("mode") == "payment" and session.get("payment_status") == "paid":
            refund_checkout_payment(session, "missing_plan")
        elif session.get("mode") == "subscription":
            cancel_and_refund_checkout_subscription(session, intent)
        cancel_intent(cur, intent["id"], session_cache)
        return True

    if intent["status"] != "open" or intent["expires_at"] <= datetime.now(timezone.utc):
        if session.get("mode") == "payment" and session.get("payment_status") == "paid":
            return apply_paid_onetime_checkout(cur, intent, plan, session)
        if session.get("mode") == "subscription":
            cancel_and_refund_checkout_subscription(session, intent)
        cancel_intent(cur, intent["id"], session_cache)
        return True

    if session.get("mode") == "payment":
        if session.get("payment_status") != "paid":
            cancel_intent(cur, intent["id"], session_cache)
            return True
        return apply_paid_onetime_checkout(cur, intent, plan, session)

    elif session.get("mode") == "subscription":
        subscription_id = session.get("subscription")
        if not subscription_id or not intent["target_auto_renew"]:
            cancel_and_refund_checkout_subscription(session, intent)
            cancel_intent(cur, intent["id"], session_cache)
            return True
        subscription = stripe.Subscription.retrieve(subscription_id)
        handled = sync_stripe_subscription(cur, subscription, uid=intent["uid"], intent=intent)
        if handled:
            complete_intent(cur, intent["id"], session_cache)
        return handled

    return False


def dispatch_stripe_event(cur, event):
    """
    Dispatches Stripe webhook events. The webhook should be configured to listen to:
    1. checkout.session.completed: Initial subscription creation and paid card payments.
    2. checkout.session.async_payment_succeeded: Delayed one-time payment success.
    3. checkout.session.async_payment_failed: Delayed one-time payment failure.
    4. customer.subscription.updated: Upgrades, downgrades, renewals, past_due, etc.
    5. customer.subscription.deleted: Full cancellations.
    6. invoice.paid: Successful recurring payments (syncs the subscription period).

    Note on Payment Failures:
    - Recurring failures trigger `customer.subscription.updated` with status `past_due`.
      (This gracefully maintains user access during Stripe's automated retry period).
    - Exhausted retries trigger `customer.subscription.deleted` (status `canceled`),
      which cleanly cuts off the user's access.
    """
    event_type = event.get("type")
    data_object = (event.get("data") or {}).get("object") or {}

    print(f"Dispatching Stripe Event: {event_type}")

    if event_type in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        return handle_stripe_checkout_completed(cur, data_object)
    elif event_type == "checkout.session.async_payment_failed":
        metadata = data_object.get("metadata") or {}
        intent_id = metadata.get("intent_id")
        if not intent_id:
            return False
        intent = load_intent(cur, int(intent_id), for_update=True)
        if not intent:
            return False
        cancel_intent(
            cur,
            intent["id"],
            data_object._to_dict_recursive() if hasattr(data_object, "_to_dict_recursive") else dict(data_object)
        )
        return True
    elif event_type in (
        "customer.subscription.updated",
        "customer.subscription.deleted"
    ):
        return sync_stripe_subscription(cur, data_object)
    elif event_type == "invoice.paid":
        subscription_id = data_object.get("subscription")
        if subscription_id:
            subscription = stripe.Subscription.retrieve(subscription_id)
            return sync_stripe_subscription(cur, subscription)

    return False


@app.post("/api/v1/paygate/webhook")
async def paygate_webhook(request: Request):
    payload = await request.body()
    try:
        event = stripe.Webhook.construct_event(
            payload,
            request.headers.get("Stripe-Signature"),
            STRIPE_WEBHOOK_SECRET,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            handled = dispatch_stripe_event(cur, event)
            if handled:
                conn.commit()
            else:
                print(f"WARNING: Stripe event {event.get('type')} was not handled!")

    return {"received": True, "handled": handled}


def build_subscription_query(select_clause, extra_conditions=""):
    return f'''
        SELECT
            {select_clause}
        FROM (
            SELECT *
            FROM "BillingEntitlements"
            WHERE uid = %s
              AND status = 'active'
              AND starts_at <= now()
              AND (source = 'free' OR ends_at > now())
            ORDER BY starts_at DESC, id DESC
            LIMIT 1
        ) sub
        JOIN "BillingPlans" plan ON plan.id = sub.plan_id
        LEFT JOIN "BillingUsage" usage
          ON usage.sub_id = sub.id
         AND usage.month_start <= now()
         AND usage.month_end > now()
         AND usage.period_closed_at IS NULL
        {extra_conditions}
    '''


@app.get("/api/v1/quota/vps/{uid}")
def get_vps_quota(uid: int):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                build_subscription_query(
                    select_clause='''
                        plan.active_usage_bar__vps_unit * sub.quantity AS total_vps_units,
                        sub.quantity AS quantity
                    ''',
                    extra_conditions='''
                      WHERE (
                          sub.source != 'stripe_subscription'
                          OR sub.paygate_status = ANY(%s)
                      )
                      -- Enforce trial limits:
                      -- 1. Grace fallback if usage row not yet created
                      -- 2. Unlimited if plan has no trial limit
                      -- 3. Cut off if used hours exceed plan limit
                      AND (
                          usage.id IS NULL
                          OR plan.monthly_quota__trial_hours IS NULL
                          OR usage.used_quota__trial_hours < plan.monthly_quota__trial_hours
                      )
                    '''
                ),
                (uid, list(LIKELY_ACTIVE_STATUSES))
            )
            row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=403, detail="No available trial quota")

    return row


@app.get("/api/v1/quota/storage/{uid}")
def get_storage_quota(uid: int):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                build_subscription_query(
                    select_clause='''
                        plan.monthly_quota__s3_cents * sub.quantity AS total_quota_s3_cents,
                        COALESCE(usage.used_quota__s3_cents, 0) AS used_s3_cents,
                        sub.quantity AS quantity
                    ''',
                    extra_conditions='''
                      WHERE (
                          sub.source != 'stripe_subscription'
                          OR sub.paygate_status = ANY(%s)
                      )
                    '''
                ),
                (uid, list(LIKELY_ACTIVE_STATUSES))
            )
            row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=403, detail="No available storage quota")

    return row


@app.get("/api/v1/subscription")
def get_subscription(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                build_subscription_query(
                    select_clause='''
                        to_jsonb(sub) - 'paygate_cache' AS subscription,
                        to_jsonb(plan) AS plan,
                        to_jsonb(usage) AS current_usage,
                        sub.paygate_cache AS paygate_subscription
                    '''
                ),
                (uid,)
            )
            row = cur.fetchone()

    if row is None:
        return {
            "subscription": None,
            "plan": None,
            "current_usage": None,
            "paygate_subscription": None,
        }

    return row


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
