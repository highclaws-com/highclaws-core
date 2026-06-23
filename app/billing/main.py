"""
Draft billing rewrite.

Move code here gradually from main.py. Keep each step small enough to review.
"""

import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import psycopg
import stripe
import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from s3 import publish_s3_quota_file, query_s3_usage_cents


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
            trial_hours = getattr(metadata, STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY, None)
            trial_hours = int(trial_hours) if trial_hours else None
            s3_cents = int(getattr(metadata, STRIPE_METADATA_S3_CENTS_QUOTA_KEY, 0))
            vps_unit = int(getattr(metadata, STRIPE_METADATA_VPS_UNIT_QUOTA_KEY, 0))
            print('[quota]', f'trial_hours={trial_hours}, s3_cents=${s3_cents}, vps_unit={vps_unit}')

            for price in stripe.Price.list(product=product.id, active=True).data:
                print('[seed plan]', product.name, price.unit_amount, price.type)
                if price.type not in ("recurring", "one_time"):
                    continue
                billing_cycle = price.recurring.interval if price.recurring else None
                cur.execute(f'''
                    INSERT INTO "BillingPlans" (
                        name, paygate_price_id, auto_renew, price_cents,
                        billing_cycle, {",".join(DB_ENTITLEMENT_FIELDS)}
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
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
                        auto_renew BOOLEAN NOT NULL,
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
                        quantity INTEGER NOT NULL DEFAULT 1,
                        paygate_status TEXT NOT NULL DEFAULT 'incomplete',
                        paygate_customer_id TEXT,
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db_schema()
    yield


app = FastAPI(lifespan=lifespan)

# Mount the test directory to serve our static demo files
app.mount("/test", StaticFiles(directory="test"), name="test")


def handle_checkout_complete(cur, session):
    print(f"Checkout complete for session: {session.id}")

    mode = getattr(session, "mode", None)
    customer_id = getattr(session, "customer", None)
    metadata = getattr(session, "metadata", {}) or {}
    uid = getattr(metadata, "uid", None) if metadata else None

    if mode == "payment":
        # It's a one-time payment (e.g. for a trial)
        plan_id = getattr(metadata, "plan_id", None) if metadata else None
        amount_total = getattr(session, "amount_total", 0)

        if plan_id and amount_total > 0:
            # Look up the purchased plan
            cur.execute('SELECT * FROM "BillingPlans" WHERE id = %s', (plan_id,))
            plan = cur.fetchone()
            if not plan:
                print(f"Error: Plan {plan_id} not found in database for session {session.id}")
                return False

            # Find the recurring counterpart for this one-time plan
            recurring_plan = equivalent_recurring_plan(cur, plan)
            if not recurring_plan:
                print(f"Error: Missing recurring counterpart for plan {plan_id}")
                return False

            recurring_price_id = recurring_plan["paygate_price_id"]

            # 1. Top up the customer balance (negative amount = credit)
            stripe.Customer.create_balance_transaction(
                customer_id,
                amount=-amount_total,
                currency=getattr(session, "currency", "usd"),
                description="Credit from one-time trial payment"
            )

            # 2. Subscribe them to the recurring plan with cancel_at_period_end=True
            quantity = int(getattr(metadata, "quantity", 1) if metadata else 1)
            subscription = stripe.Subscription.create(
                customer=customer_id,
                items=[{"price": recurring_price_id, "quantity": quantity}],
                cancel_at_period_end=True
            )
            print(f"Created Stripe subscription {subscription.id} for one-time payment.")

            # TODO: Sync the new subscription to your DB (BillingSubs)

    elif mode == "subscription":
        # Standard recurring subscription checkout
        subscription_id = getattr(session, "subscription", None)
        # TODO: Sync the subscription to your DB (BillingSubs)
        pass

    return True


def dispatch_stripe_event(cur, event):
    event_type = getattr(event, "type", None)
    data_object = getattr(getattr(event, "data", None), "object", {})

    print(f"Dispatching Stripe Event: {event_type}")

    handled = False
    if event_type == "checkout.session.completed":
        handled = handle_checkout_complete(cur, data_object)
    elif event_type in (
        "customer.subscription.updated",
        "customer.subscription.deleted"
    ):
        #handled = sync_stripe_subscription(cur, data_object)
        pass
    elif event_type == "invoice.paid":
        pass
        #subscription_id = data_object.get("subscription")
        #if subscription_id:
        #    subscription = stripe.Subscription.retrieve(subscription_id)
        #    handled = sync_stripe_subscription(cur, subscription)

    return handled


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
                print(f"WARNING: Stripe event {getattr(event, 'type')} not handled!")

    return {"received": True, "handled": handled}


class PlanRequest(BaseModel):
    success_url: str
    cancel_url: str
    quantity: int = Field(ge=1)
    email: str | None = None


def equivalent_recurring_plan(cur, plan):
    conditions = ["auto_renew = TRUE", "price_cents = %s"]
    values = [plan["price_cents"]]

    for field in DB_ENTITLEMENT_FIELDS:
        # IS NOT DISTINCT FROM safely handles NULL = NULL comparisons in Postgres
        conditions.append(f"{field} IS NOT DISTINCT FROM %s")
        values.append(plan[field])

    query = f'''
        SELECT paygate_price_id
        FROM "BillingPlans"
        WHERE {" AND ".join(conditions)}
        LIMIT 1
    '''
    cur.execute(query, tuple(values))
    return cur.fetchone()


@app.post("/api/v1/checkout/{plan_id}")
def checkout_plan(
    plan_id: int,
    payload: PlanRequest,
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
            cur.execute('SELECT paygate_customer_id FROM "BillingSubs" WHERE uid = %s', (uid,))
            existing_sub = cur.fetchone()
            if existing_sub and existing_sub["paygate_customer_id"]:
                session_kwargs["customer"] = existing_sub["paygate_customer_id"]
            elif payload.email:
                # If they don't have a customer yet, we can pre-fill their email.
                # (Stripe throws an error if you pass BOTH customer and customer_email)
                session_kwargs["customer_email"] = payload.email

            if plan["auto_renew"]:
                # Standard recurring subscription
                # (Stripe automatically creates a customer for subscriptions)
                session_kwargs["mode"] = "subscription"
                session_kwargs["line_items"] = [
                    {
                        "price": plan["paygate_price_id"],
                        "quantity": payload.quantity
                    }
                ]
            else:
                # One-time payment
                session_kwargs["mode"] = "payment"
                session_kwargs["customer_creation"] = "always"
                session_kwargs["line_items"] = [
                    {
                        "price": plan["paygate_price_id"],
                        "quantity": payload.quantity
                    }
                ]

            # Create the checkout session
            session = stripe.checkout.Session.create(**session_kwargs)
            return {"checkout_url": session.url}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
