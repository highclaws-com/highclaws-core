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
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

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
                cur.execute('''
                    INSERT INTO "BillingPlans" (
                        name, paygate_price_id, auto_renew, price_cents,
                        billing_cycle,
                        monthly_quota__trial_hours, monthly_quota__s3_cents,
                        active_usage_bar__vps_unit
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


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
