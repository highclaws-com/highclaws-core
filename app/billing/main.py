import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
import psycopg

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
                        status TEXT,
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(lifespan=lifespan)


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
