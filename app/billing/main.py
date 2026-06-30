import os
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import psycopg
import stripe
import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from quota import quota_assign_user_s3_budget, quota_rolling
from s3 import create_usage_bucket_if_missing


# Plan-switch edge-cases behavior checklist for current code:
# Cases:
# a) one-time -> monthly, same quantity
# b) one-time -> one-time, different quantity
# c) one-time -> monthly, different quantity
# d) monthly -> one-time, same quantity
# e) monthly -> monthly, different quantity
# f) monthly -> one-time, different quantity
# g) monthly canceled
# h) one-time canceled
# i) monthly force canceled
# j) one-time force canceled
#
# Expected behavior:
# a) Unsupported: switch_plan intended_plan_id guard returns unable_to_switch_unless_cancel.
# b) Unsupported: modify_subscription non-recurring guard returns unable_to_modify_onetime_plan.
# c) Unsupported: switch_plan intended_plan_id guard returns unable_to_switch_unless_cancel.
# d) Unsupported: switch_plan intended_plan_id guard returns unable_to_switch_unless_cancel.
# e) Supported: modify_subscription opens Stripe Portal; webhook keeps auto-renew.
# f) Unsupported: switch_plan intended_plan_id guard returns unable_to_switch_unless_cancel.
# g) Supported: cancel_subscription sets cancel_at_period_end=True.
# h) Supported: cancel_subscription is effectively a no-op for already non-renewing backing subs.
# i) Supported: cancel_subscription(immediate=True) deletes the Stripe subscription.
# j) Supported: cancel_subscription(immediate=True) deletes the backing subscription.
#
# Switching policy: active paid users cannot change intended_plan_id. They must cancel first:
# - Graceful: keep access until cycle_end; checkout remains blocked while active.
# - Immediate: end access now; rely on Stripe proration/customer balance before checkout.

DB_URL = os.environ["DB_URL"]
DB_ENTITLEMENT_FIELDS=[
    "monthly_quota__trial_hours",
    "monthly_quota__s3_cents",
    "active_usage_bar__vps_unit"
]

stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
STRIPE_WEBHOOK_SECRET = os.environ["STRIPE_WEBHOOK_SECRET"]
LIKELY_ACTIVE_STATUSES = ("active", "trialing", "past_due")
STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY = os.environ.get(
    "STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY", "monthly_quota__trial_hours"
)
STRIPE_METADATA_S3_CENTS_QUOTA_KEY = os.environ.get(
    "STRIPE_METADATA_S3_CENTS_QUOTA_KEY", "monthly_quota__s3_cents"
)
STRIPE_METADATA_VPS_UNIT_QUOTA_KEY = os.environ.get(
    "STRIPE_METADATA_VPS_UNIT_QUOTA_KEY", "active_usage_bar__vps_unit"
)


def seed_billing_plans_from_stripe(cur):
    try:
        products = stripe.Product.list(active=True)
        for product in products.data:
            metadata = product.metadata
            trial_hours = getattr(
                metadata, STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY, None
            )
            trial_hours = int(trial_hours) if trial_hours else None
            s3_cents = int(getattr(metadata, STRIPE_METADATA_S3_CENTS_QUOTA_KEY, 0))
            vps_unit = int(getattr(metadata, STRIPE_METADATA_VPS_UNIT_QUOTA_KEY, 0))
            print(
                '[quota]',
                f'trial_hours={trial_hours}, '
                f's3_cents=${s3_cents}, '
                f'vps_unit={vps_unit}'
            )

            for price in stripe.Price.list(product=product.id, active=True).data:
                print('[seed plan]', product.name, price.unit_amount, price.type)
                if price.type not in ("recurring", "one_time"):
                    continue
                billing_cycle = price.recurring.interval if price.recurring else None

                updates = [
                    "name = EXCLUDED.name",
                    "recurring = EXCLUDED.recurring",
                    "price_cents = EXCLUDED.price_cents",
                    "billing_cycle = EXCLUDED.billing_cycle"
                ] + [
                    f"{f} = EXCLUDED.{f}" for f in DB_ENTITLEMENT_FIELDS
                ]

                cur.execute(f'''
                    INSERT INTO "BillingPlans" (
                        name,
                        paygate_price_id,
                        recurring,
                        price_cents,
                        billing_cycle,
                        {",".join(DB_ENTITLEMENT_FIELDS)}
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (paygate_price_id) DO UPDATE SET
                        {", ".join(updates)}
                ''', (
                    product.name, price.id, price.type == "recurring",
                    price.unit_amount, billing_cycle, trial_hours, s3_cents, vps_unit
                ))
        print("Successfully seeded billing plans from Stripe.")

    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"Failed to seed billing plans from Stripe: {e}")


def init_db_schema():
    try:
        with psycopg.connect(DB_URL, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingPlans" (
                        id SERIAL PRIMARY KEY,
                        name TEXT NOT NULL,
                        paygate_price_id TEXT NOT NULL UNIQUE,
                        recurring BOOLEAN NOT NULL,
                        price_cents INTEGER NOT NULL,
                        billing_cycle TEXT,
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
                    CREATE TABLE IF NOT EXISTS "BillingSubs" (
                        id SERIAL PRIMARY KEY,
                        uid INTEGER NOT NULL,
                        plan_id INTEGER NOT NULL REFERENCES "BillingPlans" (id),
                        intended_plan_id INTEGER NOT NULL REFERENCES "BillingPlans" (id),
                        quantity INTEGER NOT NULL DEFAULT 1,
                        paygate_status TEXT NOT NULL DEFAULT 'incomplete',
                        paygate_customer_id TEXT,
                        paygate_sub_id TEXT UNIQUE,
                        paygate_cache JSONB,
                        paygate_balance_cents INTEGER NOT NULL DEFAULT 0,
                        paygate_auto_renew BOOLEAN NOT NULL DEFAULT TRUE,
                        cycle_start TIMESTAMP WITH TIME ZONE NOT NULL,
                        cycle_end TIMESTAMP WITH TIME ZONE NOT NULL,
                        UNIQUE (uid),
                        CHECK (quantity >= 1),
                        CHECK (paygate_status IN (
                            'incomplete',
                            'incomplete_expired',
                            'trialing',
                            'active',
                            'past_due',
                            'canceled',
                            'unpaid',
                            'paused'
                        )),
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
                        month_trial_started_at TIMESTAMP WITH TIME ZONE,
                        used_quota__s3_cents INTEGER NOT NULL DEFAULT 0,
                        UNIQUE (sub_id, month_start),
                        CHECK (month_end > month_start),
                        CHECK (used_quota__s3_cents >= 0)
                    )
                ''')

                cur.execute('''
                    CREATE INDEX IF NOT EXISTS "idx_BillingSubs_paygate_customer_id"
                    ON "BillingSubs" (paygate_customer_id)
                ''')
                cur.execute('''
                    CREATE INDEX IF NOT EXISTS "idx_BillingUsage_open_periods"
                    ON "BillingUsage" (month_start)
                    WHERE period_closed_at IS NULL
                ''')

                seed_billing_plans_from_stripe(cur)

    except Exception as e:
        print(f"Failed to initialize database tables: {e}")
        raise


def equivalent_recurring_plan(cur, plan_id):
    conditions = [
        "recurring.recurring = TRUE",
        "recurring.price_cents = one_time.price_cents"
    ]

    for field in DB_ENTITLEMENT_FIELDS:
        # IS NOT DISTINCT FROM safely handles NULL = NULL comparisons in Postgres
        conditions.append(f"recurring.{field} IS NOT DISTINCT FROM one_time.{field}")

    query = f'''
        SELECT recurring.*
        FROM "BillingPlans" one_time
        JOIN "BillingPlans" recurring
          ON {" AND ".join(conditions)}
        WHERE one_time.id = %s
        LIMIT 1
    '''
    cur.execute(query, (plan_id,))
    return cur.fetchone()


def upsert_subscription(cur, uid, plan_id, intended_plan_id, quantity, subscription):
    sub_item = subscription.items.data[0]
    cycle_start = datetime.fromtimestamp(
        sub_item.current_period_start, tz=timezone.utc
    )
    cycle_end = datetime.fromtimestamp(
        sub_item.current_period_end, tz=timezone.utc
    )

    paygate_status = subscription.status
    paygate_customer_id = subscription.customer
    paygate_sub_id = subscription.id
    paygate_auto_renew = not subscription.cancel_at_period_end
    paygate_cache = json.loads(json.dumps(subscription._to_dict_recursive(), default=str))
    cur.execute('''
        INSERT INTO "BillingSubs" (
            uid, plan_id, intended_plan_id, quantity, paygate_status,
            paygate_customer_id, paygate_sub_id,
            cycle_start, cycle_end, paygate_auto_renew, paygate_cache
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        ON CONFLICT (uid) DO UPDATE SET
            plan_id = EXCLUDED.plan_id,
            intended_plan_id = EXCLUDED.intended_plan_id,
            quantity = EXCLUDED.quantity,
            paygate_status = EXCLUDED.paygate_status,
            paygate_customer_id = EXCLUDED.paygate_customer_id,
            paygate_sub_id = EXCLUDED.paygate_sub_id,
            cycle_start = EXCLUDED.cycle_start,
            cycle_end = EXCLUDED.cycle_end,
            paygate_auto_renew = EXCLUDED.paygate_auto_renew,
            paygate_cache = EXCLUDED.paygate_cache
        RETURNING id
    ''', (
        uid, plan_id, intended_plan_id, quantity, paygate_status,
        paygate_customer_id, paygate_sub_id, cycle_start, cycle_end,
        paygate_auto_renew, Jsonb(paygate_cache) if paygate_cache is not None else None
    ))
    sub_id = cur.fetchone()["id"]

    cur.execute('SELECT monthly_quota__s3_cents FROM "BillingPlans" WHERE id = %s', (plan_id,))
    plan = cur.fetchone()

    usage = quota_rolling(cur, uid, sub_id, cycle_start, cycle_end)

    monthly_quota = plan["monthly_quota__s3_cents"] or 0
    total_quota_s3_cents = monthly_quota * quantity

    # Commit DB early to ensure payment state is saved even if S3 assignment fails
    cur.connection.commit()

    quota_assign_user_s3_budget(cur, usage, total_quota_s3_cents)


def handle_onetime_payment_checkout(cur, session):
    recurring_plan = equivalent_recurring_plan(cur, session.metadata.plan_id)
    if not recurring_plan:
        raise ValueError(
            f"No equivalent recurring plan found for one-time plan {session.metadata.plan_id}. "
        )

    recurring_price_id = recurring_plan["paygate_price_id"]

    if session.amount_total > 0:
        stripe.Customer.create_balance_transaction(
            session.customer,
            amount=-session.amount_total,
            currency=session.currency,
            description="Credit from one-time trial payment",
            idempotency_key=f"{session.id}_balance_txn"
        )

    quantity = int(session.metadata.quantity)
    subscription = stripe.Subscription.create(
        customer=session.customer,
        items=[{"price": recurring_price_id, "quantity": quantity}],
        cancel_at_period_end=True,
        idempotency_key=f"{session.id}_subscription"
    )
    print(f"Created Stripe subscription {subscription.id} for one-time payment.")

    upsert_subscription(
        cur, session.metadata.uid,
        recurring_plan["id"], session.metadata.plan_id,
        quantity, subscription
    )
    print(f"Saved one-time payment subscription {subscription.id} to database.")
    return True


def handle_subscription_checkout(cur, session):
    # Stripe automatically creates the subscription during checkout.
    # We just need to retrieve it to pull the active status and cycle dates.
    subscription = stripe.Subscription.retrieve(session.subscription)
    quantity = int(session.metadata.quantity)

    upsert_subscription(
        cur, session.metadata.uid,
        session.metadata.plan_id, session.metadata.plan_id,
        quantity, subscription
    )
    print(f"Saved recurring subscription {subscription.id} to database.")
    return True


def handle_subscription_rolling(cur, subscription):
    cur.execute(
        'SELECT uid, plan_id, quantity, intended_plan_id FROM "BillingSubs" WHERE paygate_sub_id = %s',
        (subscription.id,)
    )
    existing = cur.fetchone()

    if not existing:
        return True

    sub_item = subscription.items.data[0]

    # Stripe is the source of truth after Checkout/Portal changes. Map the
    # current Stripe price back to our local BillingPlans row before saving.
    cur.execute(
        'SELECT id FROM "BillingPlans" WHERE paygate_price_id = %s',
        (sub_item.price.id,)
    )
    plan_row = cur.fetchone()

    if plan_row:
        plan_id = plan_row["id"]
        quantity = sub_item.quantity
    else:
        # Unknown/off-catalog Stripe prices should not erase our local plan
        # selection; still refresh status, period dates, and Stripe cache below.
        plan_id = existing["plan_id"]
        quantity = existing["quantity"]

    # subscription.updated fires for many reasons, including cancel-at-period-end.
    # Note: If a user changes plan via our checkout, handle_subscription_checkout already
    # updated the DB, so this will be False. This evaluates to True ONLY if the plan was
    # changed outside our system's attention (e.g. via Stripe Customer Portal).
    plan_or_quantity_changed = (
        plan_id != existing["plan_id"] or quantity != existing["quantity"]
    )

    if (
        plan_or_quantity_changed
        and subscription.cancel_at_period_end
    ):
        # Case e) monthly -> graceful cancel -> monthly, different quantity.
        # The quantity change did not create cancel_at_period_end=True; the
        # earlier graceful cancel did. Once Portal confirms the quantity change,
        # treat it as keeping the monthly plan and clear the graceful-cancel flag.
        subscription = stripe.Subscription.modify(
            subscription.id,
            cancel_at_period_end=False
        )

    if plan_or_quantity_changed:
        # Since Stripe Customer Portal only allows switching between recurring plans,
        # any plan change here guarantees they are switching to a recurring tier.
        # We explicitly track this new plan as the intended plan to remain consistent.
        intended_plan_id = plan_id
    else:
        intended_plan_id = existing["intended_plan_id"]

    upsert_subscription(
        cur, existing["uid"],
        plan_id, intended_plan_id,
        quantity, subscription
    )

    print(
        f"Updated subscription {subscription.id} status to {subscription.status} "
        f"(plan_id: {plan_id}, quantity: {quantity})"
    )
    return True


def handle_customer_updated(cur, customer):
    balance = getattr(customer, 'balance', 0)
    cur.execute('''
        UPDATE "BillingSubs" SET paygate_balance_cents = %s
        WHERE paygate_customer_id = %s
    ''', (balance, customer.id))
    print(f"Updated customer {customer.id} balance to {balance}")
    return True


def dispatch_stripe_event(cur, event):
    event_type = event.type
    data_object = event.data.object

    print(f"[Dispatching Stripe Event] {event_type}")

    event_processed = False
    if event_type == "checkout.session.completed":
        session = data_object
        print(f"Checkout complete for session: {session.id}")
        if session.mode == "payment":
            event_processed = handle_onetime_payment_checkout(cur, session)
        elif session.mode == "subscription":
            event_processed = handle_subscription_checkout(cur, session)

    elif event_type in ("customer.subscription.updated", "customer.subscription.deleted"):
        event_processed = handle_subscription_rolling(cur, data_object)

    elif event_type == "customer.updated":
        event_processed = handle_customer_updated(cur, data_object)

    return event_processed


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"S3 usage bucket: {create_usage_bucket_if_missing()}")
    init_db_schema()
    yield


app = FastAPI(lifespan=lifespan)


@app.post("/webhook/stripe")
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
            event_processed = dispatch_stripe_event(cur, event)
            if event_processed:
                conn.commit()
            else:
                print(f"WARNING: Stripe event {event.type} not handled!")


@app.get("/public/plans")
def get_plans():
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT * FROM "BillingPlans" ORDER BY id ASC')
            plans = cur.fetchall()
            return {"plans": plans}


@app.get("/api/v1/invoices")
def get_invoices(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT paygate_customer_id
                FROM "BillingSubs"
                WHERE uid = %s
            ''', (uid,))
            sub = cur.fetchone()

            if not sub or not sub["paygate_customer_id"]:
                return {"invoices": []}

            try:
                invoices = stripe.Invoice.list(customer=sub["paygate_customer_id"], limit=100)
                simplified = []
                for inv in invoices.data:
                    simplified.append({
                        "id": inv.id,
                        "amount_paid": inv.amount_paid,
                        "currency": inv.currency,
                        "status": inv.status,
                        "created": inv.created,
                        "period_start": inv.period_start,
                        "period_end": inv.period_end,
                        "hosted_invoice_url": inv.hosted_invoice_url,
                        "invoice_pdf": inv.invoice_pdf
                    })
                return {"invoices": simplified}
            except Exception as e:
                raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/v1/subscription")
def get_subscription(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT
                    to_jsonb(sub) - 'paygate_cache' AS subscription,
                    to_jsonb(plan) AS plan,
                    to_jsonb(usage) AS current_usage,
                    sub.paygate_cache AS paygate_subscription
                FROM "BillingSubs" sub
                LEFT JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                LEFT JOIN "BillingUsage" usage ON usage.sub_id = sub.id
                    AND usage.period_closed_at IS NULL
                WHERE sub.uid = %s
                ORDER BY usage.month_start DESC NULLS LAST
            ''', (uid,))
            row = cur.fetchone()

            if row is None:
                return {
                    "subscription": None,
                    "plan": None,
                    "current_usage": None,
                    "paygate_subscription": None,
                }

            return row


@app.get("/api/v1/quota/vps")
def get_vps_quota(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT
                    plan.active_usage_bar__vps_unit,
                    sub.paygate_status,
                    sub.quantity AS quantity
                FROM "BillingSubs" sub
                JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                WHERE sub.uid = %s
                  AND sub.paygate_status = ANY(%s)
            ''', (uid, list(LIKELY_ACTIVE_STATUSES)))
            row = cur.fetchone()

    if row is None:
        return {
            "total_vps_units": 0,
            "quantity": 0,
        }

    row.update({
        "total_vps_units": row.pop("active_usage_bar__vps_unit") * row["quantity"],
    })

    return row


@app.get("/api/v1/quota/vps/free-trial-usage")
def get_vps_free_trial_usage(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT usage.month_trial_started_at,
                       plan.monthly_quota__trial_hours * 3600 AS monthly_trial_seconds,
                       CASE
                         WHEN usage.month_trial_started_at IS NULL THEN 0
                         ELSE EXTRACT(EPOCH FROM (now() - usage.month_trial_started_at))::bigint
                       END AS trial_used_seconds
                FROM "BillingSubs" sub
                JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                LEFT JOIN "BillingUsage" usage ON usage.sub_id = sub.id
                    AND usage.period_closed_at IS NULL
                WHERE sub.uid = %s
                  AND sub.paygate_status = ANY(%s)
                  AND plan.price_cents = 0
                  AND plan.monthly_quota__trial_hours IS NOT NULL
                ORDER BY usage.month_start DESC NULLS LAST
                LIMIT 1
            ''', (uid, list(LIKELY_ACTIVE_STATUSES)))
            row = cur.fetchone()

    month_trial_started_at = row["month_trial_started_at"] if row else None
    monthly_trial_seconds = row["monthly_trial_seconds"] if row else None
    trial_used_seconds = row["trial_used_seconds"] if row else 0
    trial_exhausted = row is not None and trial_used_seconds >= monthly_trial_seconds
    return {
        "month_trial_started_at": month_trial_started_at,
        "monthly_trial_seconds": monthly_trial_seconds,
        "trial_used_seconds": trial_used_seconds,
        "trial_exhausted": trial_exhausted,
    }


@app.post("/internal/vps/trial-heartbeat/{uid}")
def vps_trial_heartbeat(uid: int):
    now = datetime.now(timezone.utc)
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                UPDATE "BillingUsage" usage
                SET month_trial_started_at = COALESCE(usage.month_trial_started_at, %s)
                FROM "BillingSubs" sub
                JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                WHERE usage.sub_id = sub.id
                  AND usage.uid = %s
                  AND usage.period_closed_at IS NULL
                  AND sub.paygate_status = ANY(%s)
                  AND plan.price_cents = 0
                  AND plan.monthly_quota__trial_hours IS NOT NULL
                RETURNING usage.month_trial_started_at
            ''', (now, uid, list(LIKELY_ACTIVE_STATUSES)))
            row = cur.fetchone()

    return {"ok": row is not None}


@app.get("/api/v1/quota/storage")
def get_storage_quota(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT
                    plan.monthly_quota__s3_cents * sub.quantity AS total_quota_s3_cents,
                    COALESCE(usage.used_quota__s3_cents, 0) AS used_s3_cents,
                    sub.quantity AS quantity
                FROM "BillingSubs" sub
                JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                LEFT JOIN "BillingUsage" usage ON usage.sub_id = sub.id
                    AND usage.period_closed_at IS NULL
                WHERE sub.uid = %s
                  AND sub.paygate_status = ANY(%s)
                ORDER BY usage.month_start DESC NULLS LAST
            ''', (uid, list(LIKELY_ACTIVE_STATUSES)))
            row = cur.fetchone()

    if row is None:
        return {
            "total_quota_s3_cents": 0,
            "used_s3_cents": 0,
            "quantity": 0,
        }

    return row


class CheckoutRequest(BaseModel):
    success_url: str
    cancel_url: str
    quantity: int = Field(ge=1)
    email: str | None = None
    locale: str | None = None


def checkout_plan(
    plan_id: int,
    payload: CheckoutRequest,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT * FROM "BillingPlans" WHERE id = %s', (plan_id,))
            plan = cur.fetchone()
            if not plan:
                raise HTTPException(status_code=404, detail="Plan not found")

            # Setup the common checkout session parameters
            session_kwargs = {
                "success_url": payload.success_url,
                "cancel_url": payload.cancel_url,
                "metadata": {
                    "uid": str(uid),
                    "plan_id": str(plan_id),
                    "quantity": str(payload.quantity)
                },
            }

            # Check if we already have a customer_id saved for this user from a past subscription
            cur.execute('''
                SELECT sub.paygate_customer_id, sub.paygate_status, plan.price_cents
                FROM "BillingSubs" sub
                LEFT JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                WHERE sub.uid = %s
            ''', (uid,))
            existing_sub = cur.fetchone()

            if existing_sub and existing_sub["paygate_status"] in LIKELY_ACTIVE_STATUSES:
                if existing_sub.get("price_cents", 0) > 0:
                    raise HTTPException(
                        status_code=400,
                        detail="User already has an active subscription"
                    )

            if existing_sub and existing_sub["paygate_customer_id"]:
                session_kwargs["customer"] = existing_sub["paygate_customer_id"]
            elif payload.email:
                # If they don't have a customer yet, we can pre-fill their email.
                # (Stripe throws an error if you pass BOTH customer and customer_email)
                session_kwargs["customer_email"] = payload.email

            # Create the checkout session
            if plan["recurring"]:
                # Standard recurring subscription
                # (Stripe automatically creates a customer for subscriptions)
                session_kwargs["mode"] = "subscription"
            else:
                # One-time payment
                session_kwargs["mode"] = "payment"
                if "customer" not in session_kwargs:
                    session_kwargs["customer_creation"] = "always"

            session_kwargs["line_items"] = [
                {
                    "price": plan["paygate_price_id"],
                    "quantity": payload.quantity
                }
            ]

            if payload.locale:
                session_kwargs["locale"] = payload.locale

            session = stripe.checkout.Session.create(**session_kwargs)
            return {"checkout_url": session.url}


class CancelSubscriptionRequest(BaseModel):
    immediate: bool = False


def early_update_for_cancel_or_resume(cur, updated_sub):
    """
    Sync update database so that frontend doesn't need to poll while waiting for webhook
    """
    cur.execute('''
        UPDATE "BillingSubs"
        SET paygate_status = %s,
            paygate_auto_renew = %s
        WHERE paygate_sub_id = %s
    ''', (updated_sub.status, not updated_sub.cancel_at_period_end, updated_sub.id))


@app.delete("/api/v1/subscription")
def cancel_subscription(
    payload: CancelSubscriptionRequest,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT paygate_sub_id, paygate_status FROM "BillingSubs" WHERE uid = %s', (uid,))
            existing_sub = cur.fetchone()

            if not existing_sub or not existing_sub["paygate_sub_id"]:
                raise HTTPException(
                    status_code=404,
                    detail="No active subscription found to cancel"
                )

            if existing_sub["paygate_status"] not in LIKELY_ACTIVE_STATUSES:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot cancel a subscription in {existing_sub['paygate_status']} state"
                )

            try:
                if payload.immediate:
                    # Cancel immediately and issue a prorated credit to the customer balance
                    updated_sub = stripe.Subscription.delete(
                        existing_sub["paygate_sub_id"],
                        prorate=True
                    )
                else:
                    # Cancel gracefully at the end of the current billing cycle
                    updated_sub = stripe.Subscription.modify(
                        existing_sub["paygate_sub_id"],
                        cancel_at_period_end=True
                    )

                early_update_for_cancel_or_resume(cur, updated_sub)
                conn.commit()
            except Exception as e:
                raise HTTPException(status_code=400, detail=str(e))

            return {
                "status": "success",
                "subscription_id": updated_sub.id,
                "cancel_at_period_end": updated_sub.cancel_at_period_end,
                "status_after_cancel": updated_sub.status
            }


class SubscriptionModifyRequest(BaseModel):
    quantity: int | None = Field(default=None, ge=1)
    return_url: str
    locale: str | None = None


def modify_subscription(
    new_plan_id: int,
    payload: SubscriptionModifyRequest,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT * FROM "BillingPlans" WHERE id = %s', (new_plan_id,))
            new_plan = cur.fetchone()
            if not new_plan:
                raise HTTPException(status_code=404, detail="Plan not found")

            if not new_plan["recurring"]:
                # Stripe Customer Portal API does not allow us to pass
                # cancel_at_period_end=True into the portal session.
                raise HTTPException(
                    status_code=400,
                    detail="unable_to_modify_onetime_plan"
                )

            cur.execute('''
                SELECT paygate_sub_id, paygate_status, paygate_customer_id, quantity
                FROM "BillingSubs"
                WHERE uid = %s
            ''', (uid,))
            existing_sub = cur.fetchone()

            if not existing_sub or not existing_sub["paygate_sub_id"]:
                raise HTTPException(
                    status_code=404,
                    detail="No active subscription found to modify"
                )

            if existing_sub["paygate_status"] not in LIKELY_ACTIVE_STATUSES:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot modify an inactive subscription"
                )

            try:
                paygate_sub = stripe.Subscription.retrieve(existing_sub["paygate_sub_id"])

                new_quantity = (
                    payload.quantity
                    if payload.quantity is not None
                    else existing_sub["quantity"]
                )

                is_same_price = paygate_sub.items.data[0].price.id == new_plan["paygate_price_id"]
                is_same_qty = paygate_sub.items.data[0].quantity == new_quantity

                if is_same_price and is_same_qty:
                    # Same plan and quantity: resume auto-renew without opening Portal.
                    if paygate_sub.cancel_at_period_end:
                        updated_sub = stripe.Subscription.modify(
                            paygate_sub.id,
                            cancel_at_period_end=False
                        )
                        early_update_for_cancel_or_resume(cur, updated_sub)
                        conn.commit()
                    return {"portal_url": payload.return_url}

                else:
                    # Different plan or quantity: let Portal collect confirmation.
                    # The webhook resumes auto-renew after Stripe confirms the update.
                    portal_kwargs = {
                        "customer": existing_sub["paygate_customer_id"],
                        "return_url": payload.return_url,
                        "flow_data": {
                            "type": "subscription_update_confirm",
                            "subscription_update_confirm": {
                                "subscription": paygate_sub.id,
                                "items": [{
                                    "id": paygate_sub.items.data[0].id,
                                    "price": new_plan["paygate_price_id"],
                                    "quantity": new_quantity,
                                }]
                            }
                        }
                    }

                    if payload.locale:
                        portal_kwargs["locale"] = payload.locale

                    portal_session = stripe.billing_portal.Session.create(**portal_kwargs)
                    return {"portal_url": portal_session.url}

            except Exception as e:
                raise HTTPException(status_code=400, detail=str(e))


class PlanSwitchRequest(BaseModel):
    success_url: str
    cancel_url: str
    return_url: str
    quantity: int = Field(ge=1)
    email: str | None = None
    locale: str | None = None


@app.post("/api/v1/plan/{plan_id}")
def switch_plan(
    plan_id: int,
    payload: PlanSwitchRequest,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT * FROM "BillingPlans" WHERE id = %s', (plan_id,))
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Plan not found")

            cur.execute('''
                SELECT
                    sub.paygate_status,
                    sub.intended_plan_id,
                    plan.price_cents
                FROM "BillingSubs" sub
                LEFT JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                WHERE sub.uid = %s
            ''', (uid,))
            existing_sub = cur.fetchone()

            has_active_sub = (
                existing_sub
                and existing_sub["paygate_status"] in LIKELY_ACTIVE_STATUSES
            )

    has_active_paid_sub = has_active_sub and existing_sub.get("price_cents", 0) > 0

    if has_active_paid_sub:
        if plan_id != existing_sub["intended_plan_id"]:
            raise HTTPException(
                status_code=400,
                detail="unable_to_switch_unless_cancel"
            )

        mod_payload = SubscriptionModifyRequest(
            quantity=payload.quantity,
            return_url=payload.return_url,
            locale=payload.locale
        )
        return modify_subscription(plan_id, mod_payload, uid)
    else:
        checkout_payload = CheckoutRequest(
            success_url=payload.success_url,
            cancel_url=payload.cancel_url,
            quantity=payload.quantity,
            email=payload.email,
            locale=payload.locale
        )
        return checkout_plan(plan_id, checkout_payload, uid)


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
