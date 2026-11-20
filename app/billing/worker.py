import json
import os
import secrets
import socket
import threading
import time
import urllib.request

import psycopg

from quota import (
    LIKELY_ACTIVE_STATUSES,
    accumulate_model_usage_batch,
    calculate_model_quota,
    calculate_model_usage_cost,
    load_model_pricing,
    quota_refresh_s3_usage_batched,
)
from s3 import create_s3_client, create_usage_bucket_if_missing


S3_REFRESH_INTERVAL_SECONDS = int(
    os.environ.get("BILLING_S3_USAGE_REFRESH_INTERVAL_SECONDS", "60")
)
S3_REFRESH_BATCH_LIMIT = int(
    os.environ.get("BILLING_S3_USAGE_REFRESH_BATCH_LIMIT", "100")
)
MODEL_POOL_TASK_HOST = os.environ.get("MODEL_POOL_TASK_HOST", "tasks.model_pool")
MODEL_POOL_PORT = int(os.environ.get("MODEL_POOL_PORT", "8317"))
MODEL_POOL_MANAGEMENT_PASSWORD = os.environ.get("MODEL_POOL_MANAGEMENT_PASSWORD", "")
MODEL_POOL_USAGE_BATCH_SIZE = 500
MODEL_POOL_KEY_REFRESH_INTERVAL_SECONDS = 30
DB_URL = os.environ["DB_URL"]


def sync_model_keys(*, fail_on_error=False):
    with psycopg.connect(DB_URL, connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute('SET statement_timeout = 10000')
            cur.execute(
                '''SELECT DISTINCT ON (key.api_key)
                        key.api_key,
                        usage.used_quota__model_tokens,
                        sub.quantity,
                        plan.name,
                        usage.model_quota_dollars_addition,
                        sandbox.model_cap_dollars,
                        sandbox_usage.usage
                    FROM "ModelKeys" key
                    JOIN "BillingSubs" sub ON sub.uid = key.user_uid
                      AND sub.paygate_status = ANY(%s)
                    JOIN "BillingPlans" plan ON plan.id = sub.intended_plan_id
                    JOIN "BillingUsage" usage ON usage.sub_id = sub.id
                      AND usage.period_closed_at IS NULL
                    LEFT JOIN "Sandbox" sandbox
                      ON sandbox.provision_id = key.provision_id
                    LEFT JOIN "SandboxModelUsage" sandbox_usage
                      ON sandbox_usage.usage_id = usage.id
                      AND sandbox_usage.provision_id = key.provision_id
                    WHERE key.revoked_at IS NULL
                    ORDER BY key.api_key, usage.month_start DESC''',
                (list(LIKELY_ACTIVE_STATUSES),),
            )
            pricing = load_model_pricing()
            keys = []
            for (
                api_key, tokens, quantity, plan_name, addition,
                sandbox_cap, sandbox_tokens,
            ) in cur.fetchall():
                used = calculate_model_usage_cost(pricing, tokens)
                quota = calculate_model_quota(
                    pricing, plan_name, quantity, addition
                )
                if used >= quota:
                    continue

                if sandbox_cap is not None:
                    sandbox_used = calculate_model_usage_cost(
                        pricing, sandbox_tokens or {}
                    )
                    if sandbox_used >= sandbox_cap * 1_000_000:
                        continue

                keys.append(api_key)

    # CPA disables authentication for an empty list; we need some placeholder key here.
    if not keys:
        keys = [secrets.token_urlsafe(32)]

    body = json.dumps(keys).encode()
    for task in model_pool_tasks():
        try:
            request = urllib.request.Request(
                f"http://{task}:{MODEL_POOL_PORT}/v0/management/api-keys",
                data=body,
                method="PUT",
                headers={
                    "X-Management-Key": MODEL_POOL_MANAGEMENT_PASSWORD,
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(request, timeout=10):
                pass
        except Exception as error:
            print(f"model key sync failed for {task}: {error}", flush=True)
            if fail_on_error:
                raise


def refresh_model_keys():
    while True:
        try:
            sync_model_keys()
        except Exception as error:
            print(f"model key sync failed: {error}", flush=True)
        time.sleep(MODEL_POOL_KEY_REFRESH_INTERVAL_SECONDS)


def model_pool_tasks():
    return {
        item[4][0]
        for item in socket.getaddrinfo(
            MODEL_POOL_TASK_HOST,
            MODEL_POOL_PORT,
            family=socket.AF_INET,
            type=socket.SOCK_STREAM,
        )
    }


def pop_model_usage(task):
    request = urllib.request.Request(
        f"http://{task}:{MODEL_POOL_PORT}/v0/management/usage-queue"
        f"?count={MODEL_POOL_USAGE_BATCH_SIZE}",
        headers={
            "X-Management-Key": MODEL_POOL_MANAGEMENT_PASSWORD,
        },
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def process_model_pool_task(task):
    try:
        events = pop_model_usage(task)
    except Exception as error:
        print(f"model pool poll failed for {task}: {error}", flush=True)
        return

    try:
        accumulate_model_usage_batch(events)
    except Exception as error:
        print(f"model usage batch failed: {error}", flush=True)


def refresh_model_usage():
    while True:
        try:
            for task in model_pool_tasks():
                process_model_pool_task(task)
        except Exception as error:
            print(f"model pool discovery failed: {error}", flush=True)
        time.sleep(1)


def refresh_s3_usage():
    s3_client = create_s3_client()
    last_usage_id = 0
    while True:
        try:
            updated_rows, last_usage_id = quota_refresh_s3_usage_batched(
                s3_client,
                last_usage_id,
                S3_REFRESH_BATCH_LIMIT,
            )
            print(f"refreshed S3 usage for {len(updated_rows)} billing periods", flush=True)
        except Exception as error:
            print(f"S3 usage refresh failed: {error}", flush=True)
            s3_client = create_s3_client()
        time.sleep(S3_REFRESH_INTERVAL_SECONDS)


def main():
    print("billing usage refresh worker started", flush=True)
    print(f"S3 usage bucket: {create_usage_bucket_if_missing()}", flush=True)

    threads = [
        threading.Thread(target=refresh_model_keys),
        threading.Thread(target=refresh_model_usage),
        threading.Thread(target=refresh_s3_usage),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


if __name__ == "__main__":
    main()
