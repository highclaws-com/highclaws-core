import os
import json
import math
import urllib.parse
import urllib.request
import urllib.error
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import psycopg
import stripe
import uvicorn
from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from quota import (
    LIKELY_ACTIVE_STATUSES,
    MODEL_PACKAGE_MULTIPLIER,
    get_sandbox_model_usage,
    get_user_model_quota,
    quota_assign_user_s3_budget,
    quota_rolling,
)
from s3 import create_usage_bucket_if_missing
from worker import sync_model_keys

DB_URL = os.environ["DB_URL"]
DB_ENTITLEMENT_FIELDS=[
    "monthly_quota__trial_hours",
    "monthly_quota__s3_cents",
    "active_usage_bar__vps_unit"
]

ADMISSION_URL = os.environ.get("ADMISSION_URL", "http://admission:8000")
# Set only by app/billing/docker-compose.yml: skips the admission
# capacity check at checkout, so billing runs without admission.
BILLING_TEST = os.environ.get("BILLING_TEST") == "1"
SKIP_FREE_TRIAL_CHECKOUT = os.environ["SKIP_FREE_TRIAL_CHECKOUT"] == "true"
ENTITLED_STATUSES = ("active", "trialing")
MAX_COMPUTE_UNITS = int(os.environ["MAX_COMPUTE_UNITS"])

stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
STRIPE_WEBHOOK_SECRET = os.environ["STRIPE_WEBHOOK_SECRET"]
STRIPE_SUPPORTED_LOCALES = frozenset({
    "auto", "bg", "cs", "da", "de", "el", "en", "en-GB", "es",
    "es-419", "et", "fi", "fil", "fr", "fr-CA", "hr", "hu", "id",
    "it", "ja", "ko", "lt", "lv", "ms", "mt", "nb", "nl", "pl",
    "pt", "pt-BR", "ro", "ru", "sk", "sl", "sv", "th", "tr", "vi",
    "zh", "zh-HK", "zh-TW",
})
STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY = os.environ.get(
    "STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY", "monthly_quota__trial_hours"
)
STRIPE_METADATA_S3_CENTS_QUOTA_KEY = os.environ.get(
    "STRIPE_METADATA_S3_CENTS_QUOTA_KEY", "monthly_quota__s3_cents"
)
STRIPE_METADATA_VPS_UNIT_QUOTA_KEY = os.environ.get(
    "STRIPE_METADATA_VPS_UNIT_QUOTA_KEY", "active_usage_bar__vps_unit"
)


def _normalize_stripe_locale(locale: str | None) -> str | None:
    if not locale or not locale.strip():
        return None

    locale = locale.strip().replace("_", "-")
    if locale.lower() == "auto":
        return "auto"

    parts = locale.split("-")
    language = parts[0].lower()
    normalized = language
    if len(parts) > 1:
        normalized = f"{language}-{parts[1].upper()}"

    if normalized in STRIPE_SUPPORTED_LOCALES:
        return normalized
    if language in STRIPE_SUPPORTED_LOCALES:
        return language
    return "auto"


def _admission_request(
    method: str,
    path: str,
    uid: int,
    query: dict | None = None,
    payload: dict | None = None,
    timeout: int = 5,
):
    url = f"{ADMISSION_URL}{path}"
    if query:
        url = f"{url}?{urllib.parse.urlencode(query)}"

    headers = {"X-User-Uid": str(uid)}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode())


def _redeem_checkout_invite_code(session):
    invite_code = getattr(session.metadata, "invite_code", None)
    if not invite_code:
        return

    try:
        _admission_request(
            "POST",
            "/api/v1/code/redeem",
            int(session.metadata.uid),
            payload={"invite_code": invite_code},
            timeout=10,
        )
        print(f"Redeem invite code: {invite_code}.")
    except urllib.error.URLError as e:
        error = f"{e.code} {e.read().decode()}" if isinstance(e, urllib.error.HTTPError) else str(e)
        print(
            f"WARNING: failed to redeem invite code for uid {session.metadata.uid}: {error}",
            flush=True,
        )


def _seed_billing_plans_from_stripe(cur):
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
            price_internal_key = price.lookup_key
            if not price_internal_key:
                raise ValueError(
                    f"Stripe price {price.id} is missing lookup_key"
                )

            # Same paygate_price_id: update that row in place.
            # New paygate_price_id: keep the old row for existing subscriptions,
            cur.execute('''
                UPDATE "BillingPlans"
                SET price_internal_key = NULL
                WHERE price_internal_key = %s
                  AND paygate_price_id != %s
            ''', (price_internal_key, price.id))

            updates = [
                "name = EXCLUDED.name",
                "price_internal_key = EXCLUDED.price_internal_key",
                "recurring = EXCLUDED.recurring",
                "price_cents = EXCLUDED.price_cents",
                "billing_cycle = EXCLUDED.billing_cycle"
            ] + [
                f"{f} = EXCLUDED.{f}" for f in DB_ENTITLEMENT_FIELDS
            ]
            values = (
                price_internal_key, price_internal_key, price.id,
                price.type == "recurring", price.unit_amount, billing_cycle,
                trial_hours, s3_cents, vps_unit
            )
            cur.execute(f'''
                INSERT INTO "BillingPlans" (
                    name,
                    price_internal_key,
                    paygate_price_id,
                    recurring,
                    price_cents,
                    billing_cycle,
                    {",".join(DB_ENTITLEMENT_FIELDS)}
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (paygate_price_id) DO UPDATE SET
                    {", ".join(updates)}
            ''', values)
    print("Successfully seeded billing plans from Stripe.")


def _init_db_schema():
    try:
        with psycopg.connect(DB_URL, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingBlockedEmail" (
                        email TEXT PRIMARY KEY
                    )
                ''')

                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingPlans" (
                        id SERIAL PRIMARY KEY,
                        name TEXT NOT NULL,
                        price_internal_key TEXT UNIQUE,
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
                        -- Not on BillingUsage: a trial started on day 28 would
                        -- lose its bonus at renewal and end early.
                        -- The heartbeat sets it to 0 when the next trial starts.
                        trial_hours_addition INTEGER NOT NULL DEFAULT 0,
                        trial_started_at TIMESTAMP WITH TIME ZONE,
                        paygate_balance_cents INTEGER NOT NULL DEFAULT 0,
                        paygate_auto_renew BOOLEAN NOT NULL DEFAULT TRUE,
                        cancel_if_inactive BOOLEAN NOT NULL DEFAULT TRUE,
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
                        last_disk_activity_at TIMESTAMP WITH TIME ZONE,
                        used_quota__s3_cents INTEGER NOT NULL DEFAULT 0,
                        used_quota__model_tokens JSONB NOT NULL DEFAULT '{}'::jsonb,
                        -- When the billing worker last added model tokens
                        -- to this row.
                        last_token_activity_at TIMESTAMP WITH TIME ZONE,
                        -- When the user last redeemed an invite code
                        -- in this period.
                        last_code_redeemed_at TIMESTAMP WITH TIME ZONE,
                        -- Not on BillingSubs: the bonus would be added again
                        -- every month after renewal.
                        model_quota_dollars_addition INTEGER NOT NULL DEFAULT 0,
                        UNIQUE (sub_id, month_start),
                        CHECK (month_end > month_start),
                        CHECK (used_quota__s3_cents >= 0)
                    )
                ''')

                # One row per purchased extra model package.
                # session_id is the Stripe Checkout session id, so a redelivered
                # webhook grants the dollars only once.
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingModelPackages" (
                        id SERIAL PRIMARY KEY,
                        session_id TEXT NOT NULL UNIQUE,
                        uid INTEGER NOT NULL,
                        dollars INTEGER NOT NULL,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                        CHECK (dollars >= 1)
                    )
                ''')

                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "SandboxModelUsage" (
                        usage_id INTEGER NOT NULL
                            REFERENCES "BillingUsage" (id) ON DELETE CASCADE,
                        provision_id TEXT NOT NULL,
                        usage JSONB NOT NULL,
                        PRIMARY KEY (usage_id, provision_id)
                    )
                ''')

                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "ModelKeys" (
                        id SERIAL PRIMARY KEY,
                        user_uid INTEGER NOT NULL,
                        provision_id TEXT NOT NULL,
                        api_key TEXT NOT NULL UNIQUE,
                        used_model_tokens JSONB NOT NULL DEFAULT '{}'::jsonb,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                        revoked_at TIMESTAMP WITH TIME ZONE
                    )
                ''')
                # Used to enforce one unrevoked model key per sandbox.
                cur.execute('''
                    CREATE UNIQUE INDEX IF NOT EXISTS "idx_ModelKeys_unrevoked_sandbox"
                    ON "ModelKeys" (user_uid, provision_id) WHERE revoked_at IS NULL
                ''')

                # Supports customer balance updates that locate subscriptions by Stripe customer id.
                cur.execute('''
                    CREATE INDEX IF NOT EXISTS "idx_BillingSubs_paygate_customer_id"
                    ON "BillingSubs" (paygate_customer_id)
                ''')
                # Supports Admission capacity reservation scans over active-like subscriptions.
                cur.execute(f'''
                    CREATE INDEX IF NOT EXISTS "idx_BillingSubs_active_status"
                    ON "BillingSubs" (paygate_status)
                    WHERE paygate_status IN {LIKELY_ACTIVE_STATUSES}
                ''')
                # Supports the S3 worker's id cursor over open usage periods.
                cur.execute('''
                    CREATE INDEX IF NOT EXISTS "idx_BillingUsage_open_by_id"
                    ON "BillingUsage" (id)
                    WHERE period_closed_at IS NULL
                ''')
                # Supports open usage lookups by uid: model usage accumulation,
                # rq disk activity updates, and admission code redemption.
                cur.execute('''
                    CREATE INDEX IF NOT EXISTS "idx_BillingUsage_open_by_uid"
                    ON "BillingUsage" (uid)
                    WHERE period_closed_at IS NULL
                ''')

                with conn.transaction():
                    _seed_billing_plans_from_stripe(cur)

    except Exception as e:
        print(f"Failed to initialize database tables: {e}")
        raise


def _equivalent_recurring_plan(cur, plan_id):
    conditions = [
        "recurring.recurring = TRUE",
        "recurring.price_internal_key IS NOT NULL",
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


def _should_auto_cancel_subscription(
    cur,
    uid,
    sub_id,
    paygate_status,
    cancel_if_inactive,
    price_cents,
):
    if not cancel_if_inactive or price_cents <= 0:
        return False
    if paygate_status not in LIKELY_ACTIVE_STATUSES:
        return False

    cur.execute('''
        SELECT id FROM "BillingUsage"
        WHERE uid = %s
          AND sub_id = %s
          AND period_closed_at IS NULL
          AND now() >= month_end
          AND (last_disk_activity_at IS NULL OR last_disk_activity_at < month_start)
    ''', (uid, sub_id))
    return bool(cur.fetchone())


def upsert_subscription(
    cur,
    uid,
    plan_id,
    intended_plan_id,
    quantity,
    subscription,
):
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
    paygate_auto_renew = (
        paygate_status in LIKELY_ACTIVE_STATUSES
        and not subscription.cancel_at_period_end
    )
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
        RETURNING id, cancel_if_inactive
    ''', (
        uid, plan_id, intended_plan_id, quantity, paygate_status,
        paygate_customer_id, paygate_sub_id, cycle_start, cycle_end,
        paygate_auto_renew, Jsonb(paygate_cache) if paygate_cache is not None else None
    ))
    row = cur.fetchone()
    sub_id = row["id"]
    cancel_if_inactive = row["cancel_if_inactive"]

    cur.execute('SELECT monthly_quota__s3_cents, price_cents FROM "BillingPlans" WHERE id = %s', (plan_id,))
    plan = cur.fetchone()

    # Evaluated before quota_rolling: rolling closes the ended period
    # (e.g. Sep 1 -> Oct 1) that this check looks for.
    # Acted on after commit: cancel_subscription updates this BillingSubs
    # row from its own connection and would block on our row lock.
    auto_cancel = _should_auto_cancel_subscription(
        cur, uid, sub_id, paygate_status, cancel_if_inactive, plan["price_cents"]
    )

    usage = quota_rolling(
        cur, uid, sub_id, cycle_start, cycle_end,
        close_current=(paygate_status == "canceled")
    )

    monthly_quota = plan["monthly_quota__s3_cents"] or 0
    total_quota_s3_cents = (
        monthly_quota * quantity
        if paygate_status in ENTITLED_STATUSES
        else 0
    )

    # Safeguard for manual model keys, which no sandbox teardown revokes:
    # an ended subscription (e.g. "canceled") revokes all the user's keys.
    if paygate_status not in LIKELY_ACTIVE_STATUSES:
        cur.execute(
            '''UPDATE "ModelKeys" SET revoked_at = now()
                WHERE user_uid = %s AND revoked_at IS NULL''',
            (uid,),
        )

    # Commit DB early to ensure payment state is saved even if S3 assignment fails
    cur.connection.commit()

    quota_assign_user_s3_budget(cur, usage, total_quota_s3_cents)

    if auto_cancel:
        try:
            cancel_subscription(CancelSubscriptionRequest(), uid)
        except Exception as e:
            print(f"Failed to auto cancel idle subscription for uid {uid}: {e}", flush=True)


def _handle_model_package_checkout(cur, session):
    """Grant model dollars to the purchased period, or refund an expired purchase."""
    uid = int(session.metadata.uid)
    dollars = int(session.metadata.amount_dollars)
    granted_dollars = int(session.metadata.granted_dollars)

    cur.execute('''
        INSERT INTO "BillingModelPackages" (session_id, uid, dollars)
        VALUES (%s, %s, %s)
        ON CONFLICT (session_id) DO NOTHING
        RETURNING id
    ''', (session.id, uid, dollars))
    if cur.fetchone() is None:
        print(f"Model package {session.id} was already processed.")
        return True

    cur.execute('''
        UPDATE "BillingUsage"
        SET model_quota_dollars_addition = model_quota_dollars_addition + %s
        WHERE id = %s AND uid = %s
          AND period_closed_at IS NULL
          AND month_start <= now() AND month_end > now()
        RETURNING id
    ''', (granted_dollars, int(session.metadata.usage_id), uid))
    if cur.fetchone() is None:
        stripe.Refund.create(
            payment_intent=session.payment_intent,
            idempotency_key=f"{session.id}_expired_model_package",
        )
        print(f"Refunded model package {session.id}: billing period ended.")
    else:
        print(f"Granted {granted_dollars} USD model quota to uid {uid}.")
    return True


def _handle_onetime_payment_checkout(cur, session):
    if getattr(session.metadata, "purchase_type", None) == "model_package":
        return _handle_model_package_checkout(cur, session)

    recurring_plan = _equivalent_recurring_plan(cur, session.metadata.plan_id)
    if not recurring_plan:
        raise ValueError(
            f"No equivalent recurring plan found for {session.metadata.plan_id}."
        )

    if session.amount_total > 0:
        stripe.Customer.create_balance_transaction(
            session.customer,
            amount=-session.amount_total,
            currency=session.currency,
            description="Credit from one-time trial payment",
            idempotency_key=f"{session.id}_balance_txn"
        )

    _activate_onetime_plan(
        cur, session.metadata.uid, session.customer, session.metadata.plan_id,
        recurring_plan, int(session.metadata.quantity),
        idempotency_key=f"{session.id}_subscription",
    )
    _redeem_checkout_invite_code(session)
    return True


def _activate_onetime_plan(
    cur, uid, customer, plan_id, recurring_plan, quantity, *, idempotency_key=None,
):
    subscription = stripe.Subscription.create(
        customer=customer,
        items=[{"price": recurring_plan["paygate_price_id"], "quantity": quantity}],
        cancel_at_period_end=True,
        idempotency_key=idempotency_key,
    )
    print(f"Created Stripe subscription {subscription.id} for one-time payment.")

    upsert_subscription(cur, uid, recurring_plan["id"], plan_id, quantity, subscription)
    print(f"Saved one-time payment subscription {subscription.id} to database.")


def _handle_subscription_checkout(cur, session):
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

    _redeem_checkout_invite_code(session)
    return True


def _handle_subscription_rolling(cur, subscription, event_id):
    # Stripe webhooks may arrive out of order; always sync the current state.
    subscription = stripe.Subscription.retrieve(subscription.id)
    cur.execute(
        '''
            SELECT
                sub.uid,
                sub.plan_id,
                sub.quantity,
                sub.intended_plan_id,
                plan.recurring AS plan_recurring,
                plan.price_cents AS plan_price_cents,
                intended.recurring AS intended_recurring
            FROM "BillingSubs" sub
            JOIN "BillingPlans" plan ON sub.plan_id = plan.id
            JOIN "BillingPlans" intended ON sub.intended_plan_id = intended.id
            WHERE sub.paygate_sub_id = %s
        ''',
        (subscription.id,)
    )
    existing = cur.fetchone()

    if not existing:
        return True

    sub_item = subscription.items.data[0]

    # Stripe is the source of truth after Checkout/webhook changes. Map the
    # current Stripe price back to our local BillingPlans row before saving.
    cur.execute(
        'SELECT id, recurring, price_cents FROM "BillingPlans" WHERE paygate_price_id = %s',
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

    # Keep webhooks boring: only sync Stripe's actual subscription state.
    # one exception is free-tier plan upgrade where we will call modify here.
    # we will also need to handle intended_plan_id updates as it is our logics.
    is_free_tier_upgrade = (
        plan_row
        and plan_row["recurring"]
        and plan_row["price_cents"] > 0
        and existing["plan_recurring"]
        and existing["plan_price_cents"] == 0
        and (
            plan_id != existing["plan_id"]
        )
    )

    # A canceled paid recurring user may confirm a plan/quantity change in
    # Portal; only then should webhook resume auto-renew for the new terms.
    is_paid_recurring_change = (
        plan_row
        and plan_row["recurring"]
        and plan_row["price_cents"] > 0
        and existing["intended_recurring"]
        and existing["plan_price_cents"] > 0
        and (
            plan_id != existing["plan_id"]
            or quantity != existing["quantity"]
        )
    )

    # Resume case, as Portal has no option for resume auto renew.
    if (
        subscription.cancel_at_period_end
        and (is_free_tier_upgrade or is_paid_recurring_change)
    ):
        subscription = stripe.Subscription.modify(
            subscription.id,
            cancel_at_period_end=False,
            idempotency_key=f"{event_id}_subscription_resume"
        )

    # if webhook asks to change plan? then update intended_plan_id with caution!
    # as the one-time plan is implemented as a Stripe Subscription under the hood,
    # we may receive webhook for its lifecycle! unless we are watchful here, if we
    # receive a plan change from a intended one-time plan to another recurring plan
    # unexpectedly, it would blindly overwrite the "one-time" plan to a recurring one.
    if (
        plan_id != existing["plan_id"]
        and (existing["intended_recurring"] or is_free_tier_upgrade)
    ):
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


def _handle_customer_updated(cur, customer):
    balance = getattr(customer, 'balance', 0)
    cur.execute('''
        UPDATE "BillingSubs" SET paygate_balance_cents = %s
        WHERE paygate_customer_id = %s
    ''', (balance, customer.id))
    print(f"Updated customer {customer.id} balance to {balance}")
    return True


def _checkout_session_paid(session):
    return getattr(session, "payment_status", None) in ("paid", "no_payment_required")


def _dispatch_stripe_event(cur, event):
    event_type = event.type
    data_object = event.data.object

    print(f"[Dispatching Stripe Event] {event_type}")

    event_processed = False
    if event_type == "checkout.session.completed":
        session = data_object
        print(f"Checkout complete for session: {session.id}")
        if session.mode == "payment":
            if _checkout_session_paid(session):
                event_processed = _handle_onetime_payment_checkout(cur, session)
            else:
                print(f"Waiting for async payment settlement for session: {session.id}")
                event_processed = True
        elif session.mode == "subscription":
            event_processed = _handle_subscription_checkout(cur, session)

    elif event_type == "checkout.session.async_payment_succeeded":
        session = data_object
        print(f"Checkout async payment succeeded for session: {session.id}")
        if session.mode == "payment":
            event_processed = _handle_onetime_payment_checkout(cur, session)
        elif session.mode == "subscription":
            event_processed = _handle_subscription_checkout(cur, session)

    elif event_type == "checkout.session.async_payment_failed":
        print(f"Checkout async payment failed for session: {data_object.id}")
        event_processed = True

    elif event_type in ("customer.subscription.updated", "customer.subscription.deleted"):
        event_processed = _handle_subscription_rolling(cur, data_object, event.id)

    elif event_type == "customer.updated":
        event_processed = _handle_customer_updated(cur, data_object)

    elif event_type == "invoice.created":
        invoice = data_object
        if invoice.status == "draft" and invoice.total < 0:
            # if we don't finalize invoice, it default to take 1hr draft to credit user
            stripe.Invoice.finalize_invoice(
                invoice.id,
                idempotency_key=f"{event.id}_invoice_finalize"
            )
            print(f"Finalized negative draft invoice {invoice.id} for customer credit")
        event_processed = True

    return event_processed


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"S3 usage bucket: {create_usage_bucket_if_missing()}")
    _init_db_schema()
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
            event_processed = _dispatch_stripe_event(cur, event)
            if event_processed:
                conn.commit()
            else:
                print(f"WARNING: Stripe event {event.type} not handled!")


@app.get("/public/plans")
def get_plans(response: Response):
    response.headers["Cache-Control"] = "public, max-age=3600"
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT * FROM "BillingPlans" ORDER BY id ASC')
            plans = cur.fetchall()
            return {"plans": plans}


@app.get("/api/v1/quota/free-model")
def get_user_model_quota_handler(uid: int = Header(alias="X-User-Uid")):
    return get_user_model_quota(uid)


@app.get("/api/v1/usage/sandbox/{provision_id}")
def get_sandbox_model_usage_handler(
    provision_id: str, uid: int = Header(alias="X-User-Uid"),
):
    return get_sandbox_model_usage(uid, provision_id)


@app.post("/internal/model-keys/sync")
def sync_model_keys_handler():
    sync_model_keys(fail_on_error=True)
    return {"status": "success"}


class AutoCancelPreferenceRequest(BaseModel):
    cancel_if_inactive: bool


@app.get("/api/v1/auto_cancel")
def get_auto_cancel(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT cancel_if_inactive FROM "BillingSubs" WHERE uid = %s', (uid,))
            sub = cur.fetchone()
            if not sub:
                raise HTTPException(status_code=404, detail="subscription_not_found")
            return {"cancel_if_inactive": sub["cancel_if_inactive"]}


@app.put("/api/v1/auto_cancel")
def set_auto_cancel(payload: AutoCancelPreferenceRequest, uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                UPDATE "BillingSubs"
                SET cancel_if_inactive = %s
                WHERE uid = %s
                RETURNING cancel_if_inactive
            ''', (payload.cancel_if_inactive, uid))
            sub = cur.fetchone()
            if not sub:
                raise HTTPException(status_code=404, detail="subscription_not_found")
            conn.commit()
            return {"cancel_if_inactive": sub["cancel_if_inactive"]}


@app.get("/api/v1/invoices")
def get_invoices(
    page: int = Query(default=0, ge=0),
    limit: int = Query(default=5, ge=1, le=100),
    uid: int = Header(alias="X-User-Uid")
):
    max_invoices = 100
    response_meta = {
        "page": page,
        "limit": limit,
        "max_invoices": max_invoices,
    }

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT paygate_customer_id
                FROM "BillingSubs"
                WHERE uid = %s
            ''', (uid,))
            sub = cur.fetchone()

            if not sub or not sub["paygate_customer_id"]:
                return {
                    **response_meta,
                    "invoices": [],
                    "total_records": 0,
                    "has_more": False,
                }

            try:
                start = page * limit
                invoices = stripe.Invoice.list(
                    customer=sub["paygate_customer_id"],
                    limit=max_invoices,
                )
                total_records = len(invoices.data)
                page_invoices = invoices.data[start:start + limit]
                page_invoices = [
                    inv._to_dict_recursive()
                    for inv in page_invoices
                ]

                has_more = invoices.has_more
                return {
                    **response_meta,
                    "invoices": page_invoices,
                    "total_records": total_records,
                    "has_more": has_more,
                }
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
                    to_jsonb(intended) AS intended_plan,
                    to_jsonb(usage) AS current_usage,
                    sub.paygate_cache AS paygate_subscription,
                    email.email AS verified_email
                FROM (SELECT %s::integer AS uid) user_row
                LEFT JOIN "AuthEmail" email ON email.uid = user_row.uid
                LEFT JOIN "BillingSubs" sub ON sub.uid = user_row.uid
                LEFT JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                LEFT JOIN "BillingPlans" intended ON sub.intended_plan_id = intended.id
                LEFT JOIN LATERAL (
                    SELECT * FROM "BillingUsage"
                    WHERE sub_id = sub.id
                    ORDER BY month_start DESC
                    LIMIT 1
                ) usage ON true
            ''', (uid,))
            row = cur.fetchone()

            if row is None:
                return {
                    "subscription": None,
                    "plan": None,
                    "intended_plan": None,
                    "current_usage": None,
                    "paygate_subscription": None,
                    "verified_email": None,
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
            ''', (uid, list(ENTITLED_STATUSES)))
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


@app.get("/internal/associated-uids/{uid}")
def get_associated_uids(uid: int):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT b.uid
                FROM (SELECT email FROM "AuthUsedEmail" WHERE uid = %s LIMIT 50) a
                JOIN "AuthUsedEmail" b ON a.email = b.email
                UNION
                SELECT %s
                LIMIT 200
            ''', (uid, uid))
            rows = cur.fetchall()
            return {"associated_uids": [r["uid"] for r in rows]}


@app.get("/api/v1/quota/vps/free-trial-usage")
def get_vps_free_trial_usage(uid: int = Header(alias="X-User-Uid")):
    associated_uids = get_associated_uids(uid)["associated_uids"]

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT MIN(trial.trial_started_at) AS month_trial_started_at,
                       (
                         plan.monthly_quota__trial_hours
                         + sub.trial_hours_addition
                       ) * 3600 AS monthly_trial_seconds,
                       CASE
                         WHEN MIN(trial.trial_started_at) IS NULL THEN 0
                         ELSE EXTRACT(EPOCH FROM (now() - MIN(trial.trial_started_at)))::bigint
                        END AS trial_used_seconds
                FROM "BillingSubs" sub
                JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                -- Account trial clocks survive cancellation and billing-period changes.
                LEFT JOIN "BillingSubs" trial ON trial.uid = ANY(%s)
                    -- The lookback window dynamically scales to accommodate "super benefit" trial ext.
                    -- (> 30 days) to prevent the initial trial start date from prematurely aging out.
                    AND trial.trial_started_at >= now() - GREATEST(
                        interval '30 days',
                        (
                            plan.monthly_quota__trial_hours
                            + sub.trial_hours_addition
                        ) * interval '1 hour'
                    )
                WHERE sub.uid = %s
                  AND sub.paygate_status = ANY(%s)
                  AND plan.price_cents = 0
                  AND plan.monthly_quota__trial_hours IS NOT NULL
                GROUP BY plan.monthly_quota__trial_hours, sub.trial_hours_addition
                LIMIT 1
            ''', (associated_uids, uid, list(ENTITLED_STATUSES)))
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
    trial = get_vps_free_trial_usage(uid=uid)
    if trial["trial_exhausted"]:
        return {"ok": False, "trial_exhausted": True}

    # Keep the associated accounts' earliest trial start until its window expires.
    if trial["month_trial_started_at"] is not None:
        return {"ok": True, "trial_exhausted": False}

    now = datetime.now(timezone.utc)
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                UPDATE "BillingSubs" sub
                SET trial_started_at = %s,
                    -- First trial after redeem keeps the bonus; later trials reset it to 0.
                    trial_hours_addition = CASE
                        WHEN sub.trial_started_at IS NULL
                            THEN sub.trial_hours_addition
                        ELSE 0
                    END
                FROM "BillingPlans" plan
                WHERE sub.plan_id = plan.id
                  AND sub.uid = %s
                  AND sub.paygate_status = ANY(%s)
                  AND plan.price_cents = 0
                  AND plan.monthly_quota__trial_hours IS NOT NULL
                  AND (
                    sub.trial_started_at IS NULL
                    OR sub.trial_started_at < now() - GREATEST(
                        interval '30 days',
                        (
                            plan.monthly_quota__trial_hours
                            + sub.trial_hours_addition
                        ) * interval '1 hour'
                    )
                  )
                RETURNING sub.trial_started_at
            ''', (now, uid, list(ENTITLED_STATUSES)))
            row = cur.fetchone()

    return {"ok": row is not None, "trial_exhausted": False}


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
            ''', (uid, list(ENTITLED_STATUSES)))
            row = cur.fetchone()

    if row is None:
        return {
            "total_quota_s3_cents": 0,
            "used_s3_cents": 0,
            "quantity": 0,
        }

    return row


def _guard_capacity(uid, requested_vps_units, existing_vps_units=0):
    # Best-effort and unlocked: capacity is only taken at provision time, where
    # hosts make the final call, so concurrent buyers may both pass here.
    added_vps_units = requested_vps_units - existing_vps_units
    if added_vps_units > 0 and not BILLING_TEST:
        try:
            availability = _admission_request(
                "GET",
                "/api/v1/general_availability",
                uid,
                query={
                    "quick_check": "false",
                },
            )
        except urllib.error.URLError as e:
            raise HTTPException(status_code=502, detail=str(e))
        fleet_full = added_vps_units > availability["general_avail"]
        # A sandbox cannot span hosts, so the biggest one must fit on one host.
        user_biggest_sandbox_units = min(
            requested_vps_units, availability["max_public_vps_unit"]
        )
        host_full = user_biggest_sandbox_units > availability["max_host_free_units"]
        if fleet_full or host_full:
            raise HTTPException(
                status_code=409,
                detail="admission_capacity_unavailable"
            )


def _checkout_plan(
    plan_id: int,
    uid: int,
    success_url: str,
    cancel_url: str,
    quantity: int,
    email: str | None = None,
    locale: str | None = None,
    invite_code: str | None = None,
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT * FROM "BillingPlans"
                WHERE id = %s
                  AND price_internal_key IS NOT NULL
            ''', (plan_id,))
            plan = cur.fetchone()

            if not plan:
                # invalid plan?
                raise HTTPException(status_code=404, detail="plan_not_found")

            elif plan["recurring"] and plan["price_cents"] == 0:
                # A directly bought recurring $0 plan never ends, so a manual
                # model key on it would get free model quota every period.
                raise HTTPException(status_code=400, detail="plan_not_purchasable")

            elif plan["price_cents"] == 0 and quantity != 1:
                # Public checkout fixes free-plan quantity at 1 so users cannot
                # multiply their model allowance. Dashboard changes remain allowed.
                raise HTTPException(
                    status_code=400, detail="free_plan_quantity_must_be_one"
                )

            # Setup the common checkout session parameters
            session_kwargs = {
                "success_url": success_url,
                "cancel_url": cancel_url,
                "metadata": {
                    "uid": str(uid),
                    "plan_id": str(plan_id),
                    "quantity": str(quantity)
                },
            }

            # Multiple pending Checkouts are allowed. Duplicate subscriptions require
            # paying twice and are rare enough for support to cancel/refund manually.
            # Check if we already have a customer_id saved for this user from a past subscription
            cur.execute('''
                SELECT
                    sub.paygate_customer_id,
                    sub.paygate_status,
                    sub.intended_plan_id,
                    plan.price_cents
                FROM "BillingSubs" sub
                JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                WHERE sub.uid = %s
            ''', (uid,))
            existing_sub = cur.fetchone()

            # Checkout creates a new paid subscription. That is fine for an
            # active free plan, but active paid plans must be rejected here.
            if (
                existing_sub
                and existing_sub["paygate_status"] in LIKELY_ACTIVE_STATUSES
                and (
                    existing_sub["price_cents"] > 0
                    or existing_sub["intended_plan_id"] == plan_id
                )
            ):
                raise HTTPException(
                    status_code=400,
                    detail="unable_to_switch_unless_cancel"
                )

            invite_code = invite_code.strip() if invite_code else None
            if invite_code:
                try:
                    code_resp = _admission_request(
                        "GET",
                        f"/api/v1/code/validate/{urllib.parse.quote(invite_code)}",
                        uid,
                    )
                except urllib.error.URLError as e:
                    raise HTTPException(status_code=502, detail=str(e))
                if code_resp.get("valid") is not True:
                    raise HTTPException(status_code=400, detail="invalid_code")

                session_kwargs["metadata"]["invite_code"] = invite_code

            # Invite-code checkout is gated by code validity; this capacity gate
            # only blocks organic checkout when general availability is gone.
            requested_vps_units = plan["active_usage_bar__vps_unit"] * quantity
            if not invite_code:
                _guard_capacity(uid, requested_vps_units)

            if (
                SKIP_FREE_TRIAL_CHECKOUT
                and plan["price_internal_key"] == "free_trial"
                and plan["price_cents"] == 0
            ):
                customer = existing_sub and existing_sub["paygate_customer_id"]
                if not customer:
                    customer = stripe.Customer.create(email=email).id
                recurring_plan = _equivalent_recurring_plan(cur, plan_id)
                _activate_onetime_plan(cur, uid, customer, plan_id, recurring_plan, quantity)
                if invite_code:
                    _admission_request(
                        "POST", "/api/v1/code/redeem", uid,
                        payload={"invite_code": invite_code},
                    )
                return {"checkout_url": success_url}

            if existing_sub and existing_sub["paygate_customer_id"]:
                session_kwargs["customer"] = existing_sub["paygate_customer_id"]
            elif email:
                # If they don't have a customer yet, we can pre-fill their email.
                # (Stripe throws an error if you pass BOTH customer and customer_email)
                session_kwargs["customer_email"] = email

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
                    "quantity": quantity
                }
            ]

            stripe_locale = _normalize_stripe_locale(locale)
            if stripe_locale:
                session_kwargs["locale"] = stripe_locale

            try:
                session = stripe.checkout.Session.create(**session_kwargs)
            except Exception as e:
                raise HTTPException(status_code=400, detail=str(e))

            return {"checkout_url": session.url}


def _modify_plan(
    target_plan,
    existing_sub,
    quantity: int,
    return_url: str,
    locale: str | None = None,
):
    try:
        paygate_sub = stripe.Subscription.retrieve(
            existing_sub["paygate_sub_id"]
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    # resume a gracefully cancelled plan?
    is_same_price = (
        paygate_sub.items.data[0].price.id == target_plan["paygate_price_id"]
    )
    is_same_qty = paygate_sub.items.data[0].quantity == quantity
    is_resume = is_same_price and is_same_qty and paygate_sub.cancel_at_period_end

    # This is the small door for canceled paid recurring users: let Portal
    # confirm a new paid recurring plan/quantity without touching one-time plans.
    is_paid_recurring_change = (
        target_plan["recurring"]
        and target_plan["price_cents"] > 0
        and existing_sub["intended_recurring"]
        and existing_sub["plan_price_cents"] > 0
    )

    # Paid one-time plans are backed by canceling Stripe subscriptions too.
    # Only same-plan resume or real recurring changes may proceed here.
    if (
        paygate_sub.cancel_at_period_end
        and not is_resume
        and not is_paid_recurring_change
    ):
        raise HTTPException(
            status_code=400,
            detail="unable_to_switch_unless_cancel"
        )

    # allow one-click resume, no need to redirect user to the Portal
    if is_resume:
        try:
            updated_sub = stripe.Subscription.modify(
                paygate_sub.id,
                cancel_at_period_end=False
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

        with psycopg.connect(DB_URL) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                _early_update_for_cancel_or_resume(cur, updated_sub)
                conn.commit()

        return {"status": "success", "paygate_auto_renew": True}

    # Targeted portal flow covers both plan switches and same-plan quantity
    # changes. Without flow_data Stripe would open the generic portal.
    session_kwargs = {
        "customer": paygate_sub.customer,
        "return_url": return_url,
        "flow_data": {
            "type": "subscription_update_confirm",
            "subscription_update_confirm": {
                "subscription": paygate_sub.id,
                "items": [{
                    "id": paygate_sub.items.data[0].id,
                    "price": target_plan["paygate_price_id"],
                    "quantity": quantity,
                }],
            },
            "after_completion": {
                "type": "redirect",
                "redirect": {"return_url": return_url},
            },
        },
    }
    stripe_locale = _normalize_stripe_locale(locale)
    if stripe_locale:
        session_kwargs["locale"] = stripe_locale
    try:
        session = stripe.billing_portal.Session.create(**session_kwargs)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {"portal_url": session.url}


class CancelSubscriptionRequest(BaseModel):
    immediate: bool = False


def _early_update_for_cancel_or_resume(cur, updated_sub):
    """
    Sync update database so that frontend doesn't need to poll while waiting for webhook
    """
    paygate_auto_renew = (
        updated_sub.status in LIKELY_ACTIVE_STATUSES
        and not updated_sub.cancel_at_period_end
    )
    cur.execute('''
        UPDATE "BillingSubs"
        SET paygate_status = %s,
            paygate_auto_renew = %s
        WHERE paygate_sub_id = %s
    ''', (updated_sub.status, paygate_auto_renew, updated_sub.id))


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
                    detail="subscription_not_found"
                )

            if existing_sub["paygate_status"] not in LIKELY_ACTIVE_STATUSES:
                raise HTTPException(
                    status_code=400,
                    detail="unable_to_cancel_inactive_subscription"
                )

            try:
                if payload.immediate:
                    # Cancel immediately and issue a prorated credit to the customer balance
                    updated_sub = stripe.Subscription.delete(
                        existing_sub["paygate_sub_id"],
                        prorate=True,
                        invoice_now=True
                    )
                else:
                    # Cancel gracefully at the end of the current billing cycle
                    updated_sub = stripe.Subscription.modify(
                        existing_sub["paygate_sub_id"],
                        cancel_at_period_end=True
                    )

                _early_update_for_cancel_or_resume(cur, updated_sub)
                conn.commit()
            except Exception as e:
                raise HTTPException(status_code=400, detail=str(e))

            return {
                "status": "success",
                "subscription_id": updated_sub.id,
                "cancel_at_period_end": updated_sub.cancel_at_period_end,
                "status_after_cancel": updated_sub.status
            }


class PlanSwitchRequest(BaseModel):
    success_url: str
    cancel_url: str
    return_url: str
    # Quota scales with quantity.
    quantity: int = Field(ge=1, le=MAX_COMPUTE_UNITS)
    email: str | None = None
    locale: str | None = None
    invite_code: str | None = None


@app.post("/api/v1/plan/{plan_id}")
def switch_plan(
    plan_id: int,
    payload: PlanSwitchRequest,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT 1
                FROM "AuthUsedEmail" used
                JOIN "BillingBlockedEmail" blocked
                  ON blocked.email = used.email
                WHERE used.uid = %s
                LIMIT 1
            ''', (uid,))
            if cur.fetchone():
                raise HTTPException(
                    status_code=403,
                    detail="purchases_disabled",
                )

            cur.execute('''
                SELECT * FROM "BillingPlans"
                WHERE id = %s
                  AND price_internal_key IS NOT NULL
            ''', (plan_id,))
            target_plan = cur.fetchone()
            if not target_plan:
                raise HTTPException(status_code=404, detail="plan_not_found")

            cur.execute('''
                SELECT
                    sub.paygate_sub_id,
                    sub.paygate_status,
                    sub.intended_plan_id,
                    sub.quantity,
                    plan.active_usage_bar__vps_unit * sub.quantity AS vps_units,
                    plan.recurring AS plan_recurring,
                    plan.price_cents AS plan_price_cents,
                    intended.recurring AS intended_recurring
                FROM "BillingSubs" sub
                JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                LEFT JOIN "BillingPlans" intended ON sub.intended_plan_id = intended.id
                WHERE sub.uid = %s
            ''', (uid,))
            existing_sub = cur.fetchone()

            has_active_sub = (
                existing_sub
                and existing_sub["paygate_status"] in LIKELY_ACTIVE_STATUSES
            )

    # Only paid -> paid changes use Portal. Free -> paid must use Checkout so
    # Stripe can collect the first payment method instead of bouncing on return_url.
    if (
        has_active_sub
        and existing_sub["plan_price_cents"] > 0
        and target_plan["price_cents"] > 0
    ):
        if payload.invite_code:
            raise HTTPException(
                status_code=400,
                detail="use_active_plan_redeem"
            )

        changing_plan_or_quantity = (
            plan_id != existing_sub["intended_plan_id"]
            or payload.quantity != existing_sub["quantity"]
        )
        # even for one-time purchases, plan.recurring is always true because
        # they are backed by an internal recurring subscription. Using only
        # actual plan.recurring here would allow paid one-time purchases
        # like one_month_trial to modify plan which is what we want to avoid.
        recurring_to_recurring = (
            (
                existing_sub["intended_recurring"]
                or (
                    # free plan is made one-time purchase because that does not
                    # prompt user payment info which is important to gain trust.
                    # allow free plan upgrade here even if it is one-time purchase!
                    existing_sub["plan_recurring"]
                    and existing_sub["plan_price_cents"] == 0
                )
            )
            and target_plan["recurring"]
        )
        if changing_plan_or_quantity and not recurring_to_recurring:
            raise HTTPException(
                status_code=400,
                detail="unable_to_switch_unless_cancel"
            )

        _guard_capacity(
            uid,
            target_plan["active_usage_bar__vps_unit"] * payload.quantity,
            existing_sub["vps_units"],
        )

        return _modify_plan(
            target_plan,
            existing_sub,
            payload.quantity,
            payload.return_url,
            payload.locale,
        )

    else:
        return _checkout_plan(
            plan_id,
            uid,
            success_url=payload.success_url,
            cancel_url=payload.cancel_url,
            quantity=payload.quantity,
            email=payload.email,
            locale=payload.locale,
            invite_code=payload.invite_code,
        )


class ModelPackageRequest(BaseModel):
    success_url: str
    cancel_url: str
    # Whole dollars of model quota granted for the current billing period.
    amount_dollars: int = Field(ge=1)
    locale: str | None = None


@app.post("/api/v1/model-package")
def buy_model_package(
    payload: ModelPackageRequest,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT 1
                FROM "AuthUsedEmail" used
                JOIN "BillingBlockedEmail" blocked
                  ON blocked.email = used.email
                WHERE used.uid = %s
                LIMIT 1
            ''', (uid,))
            if cur.fetchone():
                raise HTTPException(
                    status_code=403,
                    detail="purchases_disabled",
                )

            # The grant lands on the open usage period, so the user needs an
            # active subscription with one.
            cur.execute('''
                SELECT sub.paygate_customer_id, usage.id AS usage_id
                FROM "BillingSubs" sub
                JOIN "BillingUsage" usage ON usage.sub_id = sub.id
                    AND usage.period_closed_at IS NULL
                    AND usage.month_start <= now() AND usage.month_end > now()
                WHERE sub.uid = %s
                  AND sub.paygate_status = ANY(%s)
            ''', (uid, list(LIKELY_ACTIVE_STATUSES)))
            sub = cur.fetchone()
            if not sub:
                raise HTTPException(
                    status_code=400,
                    detail="active_subscription_required"
                )

    granted_dollars = math.floor(payload.amount_dollars * MODEL_PACKAGE_MULTIPLIER)

    # The invoice goes to the subscription's customer, because
    # GET /api/v1/invoices lists only that customer's invoices.
    session_kwargs = {
        "mode": "payment",
        "customer": sub["paygate_customer_id"],
        "invoice_creation": {"enabled": True},
        "success_url": payload.success_url,
        "cancel_url": payload.cancel_url,
        "line_items": [{
            "price_data": {
                "currency": "usd",
                "product_data": {"name": "Extra Model Package"},
                "unit_amount": payload.amount_dollars * 100,
            },
            "quantity": 1,
        }],
        "metadata": {
            "uid": str(uid),
            "purchase_type": "model_package",
            "amount_dollars": str(payload.amount_dollars),
            "granted_dollars": str(granted_dollars),
            "usage_id": str(sub["usage_id"]),
        },
    }

    stripe_locale = _normalize_stripe_locale(payload.locale)
    if stripe_locale:
        session_kwargs["locale"] = stripe_locale

    try:
        session = stripe.checkout.Session.create(**session_kwargs)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {"checkout_url": session.url}


@app.post("/api/v1/delete_account")
def delete_account(
    uid: int = Header(alias="X-User-Uid")
):
    row = get_subscription(uid=uid)
    sub = row.get("subscription")
    if sub and sub.get("paygate_status") in LIKELY_ACTIVE_STATUSES:
        return {"pass": False, "errcode": "active_subscription"}

    auth_url = os.environ.get("AUTH_DELETE_ACCOUNT_URL", "http://auth:19721/delete_account")
    req = urllib.request.Request(f"{auth_url}/{uid}", method="POST")

    try:
        with urllib.request.urlopen(req) as response:
            resp_data = json.loads(response.read().decode())
            return JSONResponse(content=resp_data)

    except urllib.error.HTTPError as e:
        return {"pass": False, "errcode": "auth_service_error"}
    except Exception as e:
        return {"pass": False, "errcode": "unknown_error"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
