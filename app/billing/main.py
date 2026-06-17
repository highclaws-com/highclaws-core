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
                        quota_s3 JSONB,
                        quota_vps_unit INTEGER
                    )
                ''')
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingSubs" (
                        id SERIAL PRIMARY KEY,
                        uid INTEGER NOT NULL,
                        plan_id INTEGER NOT NULL,
                        pay_provider TEXT DEFAULT 'stripe',
                        pay_custom_id TEXT,
                        pay_sub_id TEXT,
                        status TEXT,
                        pending_plan_id INTEGER,
                        month_start TIMESTAMP WITH TIME ZONE,
                        month_end TIMESTAMP WITH TIME ZONE
                    )
                ''')
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "BillingUsage" (
                        id SERIAL PRIMARY KEY,
                        uid INTEGER NOT NULL,
                        sub_id INTEGER NOT NULL,
                        month_start TIMESTAMP WITH TIME ZONE,
                        month_end TIMESTAMP WITH TIME ZONE,
                        quota_s3_used JSONB
                    )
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
