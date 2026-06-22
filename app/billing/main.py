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
                    CREATE TABLE IF NOT EXISTS "BillingSubs" (
                        id SERIAL PRIMARY KEY,
                        uid INTEGER NOT NULL,
                        plan_id INTEGER NOT NULL REFERENCES "BillingPlans" (id),
                        quantity INTEGER NOT NULL DEFAULT 1,
                        paygate_customer_id TEXT,
                        paygate_status TEXT NOT NULL DEFAULT 'incomplete',
                        paygate_sub_id TEXT UNIQUE,
                        paygate_cache JSONB,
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


def upsert_subscription(
    cur, uid, plan,
    quantity=1,
    paygate_status='active',
    paygate_sub_id=None,
    paygate_customer_id=None,
    paygate_cache=None,
    cycle_start=None,
    cycle_end=None
):
    cur.execute(
        '''
        INSERT INTO "BillingSubs" (
            uid, plan_id, quantity, paygate_status, paygate_sub_id,
            paygate_customer_id, paygate_cache, cycle_start, cycle_end
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s,
            COALESCE(%s, now()),
            COALESCE(%s, now() + INTERVAL '1 month')
        )
        ON CONFLICT (uid) DO UPDATE
        SET plan_id = EXCLUDED.plan_id,
            quantity = EXCLUDED.quantity,
            paygate_status = EXCLUDED.paygate_status,
            paygate_sub_id = EXCLUDED.paygate_sub_id,
            paygate_customer_id = COALESCE(
                EXCLUDED.paygate_customer_id,
                "BillingSubs".paygate_customer_id
            ),
            paygate_cache = EXCLUDED.paygate_cache,
            cycle_start = COALESCE(EXCLUDED.cycle_start, "BillingSubs".cycle_start),
            cycle_end = COALESCE(EXCLUDED.cycle_end, "BillingSubs".cycle_end)
        RETURNING *
        ''',
        (
            uid, plan["id"], quantity, paygate_status, paygate_sub_id, paygate_customer_id,
            Jsonb(paygate_cache) if paygate_cache is not None else None,
            cycle_start, cycle_end
        )
    )
    return cur.fetchone()


def sync_stripe_subscription(cur, subscription, uid=None):
    """ This function is idempotent """
    price_id = subscription["items"]["data"][0]["price"]["id"]
    quantity = subscription["items"]["data"][0]["quantity"]
    status = subscription["status"]
    sub_id = subscription["id"]
    customer_id = subscription["customer"]

    period_start = datetime.fromtimestamp(
        int(subscription["current_period_start"]), tz=timezone.utc
    )
    period_end = datetime.fromtimestamp(
        int(subscription["current_period_end"]), tz=timezone.utc
    )

    cur.execute(
        'SELECT * FROM "BillingPlans" WHERE paygate_price_id_recurring = %s',
        (price_id,)
    )
    plan = cur.fetchone()

    if not plan:
        return False

    if uid is None:
        metadata = subscription.get("metadata") or {}
        uid_str = metadata.get("uid")
        if not uid_str:
            return False
        uid = int(uid_str)

    sub = upsert_subscription(
        cur, uid, plan,
        quantity=quantity,
        paygate_status=status,
        paygate_sub_id=sub_id,
        paygate_customer_id=customer_id,
        paygate_cache=(
            subscription._to_dict_recursive()
            if hasattr(subscription, "_to_dict_recursive")
            else dict(subscription)
        ),
        cycle_start=period_start,
        cycle_end=period_end
    )
    # Proration keeps the exact same billing cycle. period_start stays the
    # same and the current usage period is kept open with an upgraded S3 quota.
    # Stripe only starts a new billing cycle in rare cases like changing
    # monthly to yearly. In these cases, close_usage_periods_before safely
    # seals the old usage period.
    close_usage_periods_before(cur, uid, sub["id"], period_start)

    if status in LIKELY_ACTIVE_STATUSES:
        usage = upsert_usage_period(
            cur, uid, sub["id"], sub["cycle_start"], sub["cycle_end"]
        )
        assign_usage_s3_quota(
            cur, usage,
            plan["monthly_quota__s3_cents"] * sub["quantity"]
        )

    return True


def sync_onetime_invoice(cur, invoice):
    """ Syncs a successful one-time payment into the DB natively """
    metadata = invoice.get("metadata") or {}
    uid = metadata.get("uid")
    plan_id = metadata.get("plan_id")
    customer_id = invoice.get("customer")

    if not uid or not plan_id:
        return False

    uid = int(uid)
    plan_id = int(plan_id)

    # extract quantity
    quantity = 1
    if invoice.get("lines") and invoice["lines"].get("data"):
        for line in invoice["lines"]["data"]:
            if line.get("price") and line["price"]["id"]:
                quantity = line["quantity"]
                break

    cur.execute('SELECT * FROM "BillingPlans" WHERE id = %s', (plan_id,))
    plan = cur.fetchone()
    if not plan:
        return False

    now = datetime.now(timezone.utc)
    sub = upsert_subscription(
        cur, uid, plan,
        quantity=quantity,
        paygate_status="active",
        paygate_sub_id=None,
        paygate_customer_id=customer_id,
        paygate_cache=(
            invoice._to_dict_recursive()
            if hasattr(invoice, "_to_dict_recursive")
            else dict(invoice)
        ),
        cycle_start=now,
        cycle_end=now + timedelta(days=30)
    )

    close_usage_periods_before(cur, uid, sub["id"], now)
    usage = upsert_usage_period(cur, uid, sub["id"], sub["cycle_start"], sub["cycle_end"])
    assign_usage_s3_quota(cur, usage, plan["monthly_quota__s3_cents"] * sub["quantity"])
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


def _handle_downgrade_to_free(billing_ctx):
    # let user keep paid features until the cycle ends
    stripe.Subscription.modify(
        billing_ctx["current_paygate_sub_id"],
        cancel_at_period_end=True
    )
    return {
        "code": "DOWNGRADE_SCHEDULED"
    }


def _handle_free_plan_setup(cur, uid, billing_ctx):
    # Trial limits are strictly per-account, so they are not multiplied by quantity.
    # Free plans omit the quantity argument, defaulting to quantity = 1.
    sub = upsert_subscription(cur, uid, billing_ctx)
    usage = upsert_usage_period(
        cur, uid, sub["id"], sub["cycle_start"], sub["cycle_end"]
    )
    assign_usage_s3_quota(
        cur, usage,
        billing_ctx["monthly_quota__s3_cents"] * sub["quantity"]
    )
    return {
        "code": "PLAN_UPDATED",
        "subscription": sub,
    }


def _handle_stripe_modification(cur, uid, billing_ctx, payload, customer_id):
    if payload.auto_renew:
        # Scenario 3: Sub -> Sub
        subscription = stripe.Subscription.retrieve(billing_ctx["current_paygate_sub_id"])
        item_id = subscription["items"]["data"][0]["id"]

        # No checkout page needed — Stripe uses the saved payment method from the original checkout.
        # - Upgrade: Stripe prorates the difference and auto-charges the
        #   saved payment method immediately.
        # - Downgrade: Stripe creates a credit balance on the customer,
        #   applied to the next invoice automatically.
        subscription = stripe.Subscription.modify(
            billing_ctx["current_paygate_sub_id"],
            items=[{
                "id": item_id,
                "price": billing_ctx["paygate_price_id_recurring"],
                "quantity": payload.quantity
            }],
            proration_behavior="always_invoice",
            metadata={"uid": str(uid)}
        )
        sync_stripe_subscription(cur, subscription, uid=uid)
    else:
        # Scenario 2: Sub -> One-time
        # Cancel current subscription and refund prorated value to Customer Balance
        try:
            stripe.Subscription.delete(
                billing_ctx["current_paygate_sub_id"],
                proration_behavior="create_prorations"
            )
        except Exception as e:
            print(f"Failed to cancel subscription for proration: {e}")

        # Create one-off invoice and pay it synchronously. Stripe deducts balance natively.
        return _handle_direct_charge(cur, uid, billing_ctx, payload, customer_id)

    return {
        "code": "PLAN_UPDATED",
    }


def _handle_direct_charge(cur, uid, billing_ctx, payload, customer_id):
    """ Executes a direct Stripe API charge bypassing checkout """
    try:
        if payload.auto_renew:
            sub = stripe.Subscription.create(
                customer=customer_id,
                items=[{
                    "price": billing_ctx["paygate_price_id_recurring"],
                    "quantity": payload.quantity
                }],
                metadata={"uid": str(uid)}
            )
            sync_stripe_subscription(cur, sub, uid=uid)
        else:
            stripe.InvoiceItem.create(
                customer=customer_id,
                price=billing_ctx["paygate_price_id_onetime"],
                quantity=payload.quantity
            )
            invoice = stripe.Invoice.create(
                customer=customer_id,
                auto_advance=True,
                metadata={"uid": str(uid), "plan_id": str(billing_ctx["id"]), "is_onetime": "true"}
            )
            paid_invoice = stripe.Invoice.pay(invoice.id)
            sync_onetime_invoice(cur, paid_invoice)

        return {"code": "PLAN_UPDATED"}
    except (stripe.error.CardError, stripe.error.InvalidRequestError):
        # Fallback to checkout session if payment method fails or is missing
        return _handle_stripe_checkout(uid, billing_ctx, payload, customer_id)


def _handle_stripe_checkout(uid, billing_ctx, payload, customer_id=None):
    checkout_params = {
        "mode": "subscription" if payload.auto_renew else "payment",
        "line_items": [
            {
                "price": (
                    billing_ctx["paygate_price_id_recurring"]
                    if payload.auto_renew
                    else billing_ctx["paygate_price_id_onetime"]
                ),
                "quantity": payload.quantity,
            }
        ],
        "success_url": payload.success_url,
        "cancel_url": payload.cancel_url,
        # Session metadata: used by checkout.session.completed webhook
        "metadata": {
            "uid": str(uid),
            "plan_id": str(billing_ctx["id"]),
            "quantity": str(payload.quantity)
        },
    }

    if customer_id:
        checkout_params["customer"] = customer_id
    else:
        checkout_params["customer_creation"] = "always"

    if payload.auto_renew:
        # Subscription metadata: used by subscription.updated/deleted webhooks
        checkout_params["subscription_data"] = {
            "metadata": {
                "uid": str(uid),
            }
        }
    else:
        checkout_params["metadata"]["is_onetime"] = "true"
        checkout_params["saved_payment_method_options"] = {"payment_link": "optional"}
        checkout_params["payment_intent_data"] = {"setup_future_usage": "off_session"}

    session = stripe.checkout.Session.create(**checkout_params)
    return {
        "code": "CHECKOUT_REQUIRED",
        "checkout_session_id": session["id"],
        "checkout_url": session["url"],
        "subscription": None
    }


def calculate_unused_cents(sub_row, current_price_cents, now):
    if not sub_row:
        return 0
    if current_price_cents == 0 or sub_row["paygate_status"] not in LIKELY_ACTIVE_STATUSES:
        return 0

    cycle_start = sub_row["cycle_start"]
    cycle_end = sub_row["cycle_end"]

    if now >= cycle_end:
        return 0

    remaining_seconds = (cycle_end - now).total_seconds()
    total_seconds = (cycle_end - cycle_start).total_seconds()

    if total_seconds <= 0:
        return 0

    unused_cents = int(
        (current_price_cents * sub_row["current_quantity"] * remaining_seconds)
        // total_seconds
    )
    return max(0, unused_cents)


@app.post("/api/v1/subscription/plan/{plan_id}")
def post_subscription_plan(
    plan_id: int,
    payload: PlanRequest,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT
                    plan.*,
                    sub.id AS sub_id,
                    sub.id IS NOT NULL AS has_sub,
                    sub.plan_id AS current_plan_id,
                    sub.quantity AS current_quantity,
                    sub.paygate_status AS paygate_status,
                    sub.paygate_sub_id AS current_paygate_sub_id,
                    sub.paygate_customer_id AS paygate_customer_id,
                    sub.cycle_start AS cycle_start,
                    sub.cycle_end AS cycle_end
                FROM "BillingPlans" plan
                LEFT JOIN "BillingSubs" sub ON sub.uid = %s
                WHERE plan.id = %s
                ''',
                (uid, plan_id)
            )
            billing_ctx = cur.fetchone()

            if billing_ctx is None:
                raise HTTPException(status_code=404, detail="PLAN_NOT_FOUND")

            if billing_ctx["price_cents"] == 0:
                # Target is $0 Plan
                if billing_ctx["current_paygate_sub_id"] is not None:
                    return _handle_downgrade_to_free(billing_ctx)
                else:
                    result = _handle_free_plan_setup(cur, uid, billing_ctx)
                    conn.commit()
                    return result

            # Target is Paid Plan
            customer_id = billing_ctx["paygate_customer_id"]

            if billing_ctx["current_paygate_sub_id"] is not None:
                # User is on an active Stripe Subscription
                result = _handle_stripe_modification(cur, uid, billing_ctx, payload, customer_id)
                conn.commit()
                return result
            else:
                # User has NO subscription. They might be on a One-Time plan!
                if (
                    billing_ctx["has_sub"]
                    and billing_ctx["paygate_status"] in LIKELY_ACTIVE_STATUSES
                ):
                    # Scenario 1: Transitioning FROM a One-Time Plan
                    cur.execute(
                        'SELECT price_cents FROM "BillingPlans" WHERE id = %s',
                        (billing_ctx['current_plan_id'],)
                    )
                    current_plan_row = cur.fetchone()
                    current_price_cents = current_plan_row["price_cents"] if current_plan_row else 0

                    now = datetime.now(timezone.utc)
                    unused_cents = calculate_unused_cents(billing_ctx, current_price_cents, now)
                    if unused_cents > 0 and customer_id:
                        stripe.Customer.create_balance_transaction(
                            customer_id,
                            amount=-unused_cents,
                            currency="usd",
                            description="Refund unused one-time plan value",
                            idempotency_key=(
                                f"unused-credit-{billing_ctx['sub_id']}"
                                f"-{billing_ctx['id']}"
                                f"-{int(billing_ctx['cycle_start'].timestamp())}"
                            )
                        )
                    # Proceed with direct charge using the newly funded balance
                    if customer_id:
                        return _handle_direct_charge(cur, uid, billing_ctx, payload, customer_id)

                if not payload.success_url or not payload.cancel_url:
                    raise HTTPException(
                        status_code=400,
                        detail="MISSING_CHECKOUT_URLS"
                    )
                return _handle_stripe_checkout(uid, billing_ctx, payload, customer_id)


def handle_stripe_checkout_completed(cur, session):
    metadata = session.get("metadata") or {}
    uid_str = metadata.get("uid")
    if not uid_str:
        return False
    uid = int(uid_str)

    customer_id = session.get("customer")

    if session.get("mode") == "payment":
        plan_id_str = metadata.get("plan_id")
        quantity_str = metadata.get("quantity")
        if not plan_id_str or not quantity_str:
            return False

        plan_id = int(plan_id_str)
        quantity = int(quantity_str)

        cur.execute('SELECT * FROM "BillingPlans" WHERE id = %s', (plan_id,))
        plan = cur.fetchone()
        if not plan:
            return False

        now = datetime.now(tz=timezone.utc)
        sub = upsert_subscription(
            cur, uid, plan,
            quantity=quantity,
            paygate_status="active",
            paygate_sub_id=None,
            paygate_customer_id=customer_id,
            cycle_start=now,
            cycle_end=now + timedelta(days=30)
        )
        usage = upsert_usage_period(
            cur, uid, sub["id"], sub["cycle_start"], sub["cycle_end"]
        )
        assign_usage_s3_quota(
            cur, usage,
            plan["monthly_quota__s3_cents"] * sub["quantity"]
        )
        return True

    elif session.get("mode") == "subscription":
        subscription_id = session.get("subscription")
        if not subscription_id:
            return False
        subscription = stripe.Subscription.retrieve(subscription_id)
        return sync_stripe_subscription(cur, subscription, uid=uid)

    return False


def dispatch_stripe_event(cur, event):
    """
    Dispatches Stripe webhook events. The webhook should be configured to listen to:
    1. checkout.session.completed: Initial subscription creation and one-time payments.
    2. customer.subscription.updated: Upgrades, downgrades, renewals, past_due, etc.
    3. customer.subscription.deleted: Full cancellations.
    4. invoice.paid: Successful recurring payments (syncs new cycle_start/cycle_end).

    Note on Payment Failures:
    - Recurring failures trigger `customer.subscription.updated` with status `past_due`.
      (This gracefully maintains user access during Stripe's automated retry period).
    - Exhausted retries trigger `customer.subscription.deleted` (status `canceled`),
      which cleanly cuts off the user's access.
    """
    event_type = event.get("type")
    data_object = (event.get("data") or {}).get("object") or {}

    print(f"Dispatching Stripe Event: {event_type}")

    if event_type == "checkout.session.completed":
        return handle_stripe_checkout_completed(cur, data_object)
    elif event_type in (
        "customer.subscription.updated",
        "customer.subscription.deleted"
    ):
        return sync_stripe_subscription(cur, data_object)
    elif event_type == "invoice.paid":
        metadata = data_object.get("metadata") or {}
        if metadata.get("is_onetime") == "true":
            return sync_onetime_invoice(cur, data_object)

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


def build_subscription_query(select_clause, where_clause=""):
    return f'''
        SELECT
            {select_clause}
        FROM "BillingSubs" sub
        JOIN "BillingPlans" plan ON plan.id = sub.plan_id
        LEFT JOIN "BillingUsage" usage
          ON usage.sub_id = sub.id
         AND usage.month_start <= now()
         AND usage.month_end > now()
         AND usage.period_closed_at IS NULL
        WHERE sub.uid = %s
        {where_clause}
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
                    where_clause='''
                      AND sub.paygate_status = ANY(%s)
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
                    where_clause="  AND sub.paygate_status = ANY(%s)"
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
