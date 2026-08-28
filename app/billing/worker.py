import json
import os
import socket
import threading
import time
import urllib.request

from quota import (
    accumulate_model_usage_batch,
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
MODEL_POOL_MANAGEMENT_PASSWORD = os.environ["MODEL_POOL_MANAGEMENT_PASSWORD"]
MODEL_POOL_USAGE_BATCH_SIZE = 500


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


def revoke_model_key(api_key):
    for task in model_pool_tasks():
        request = urllib.request.Request(
            f"http://{task}:{MODEL_POOL_PORT}/v0/management/api-keys?value={api_key}",
            method="DELETE",
            headers={"X-Management-Key": MODEL_POOL_MANAGEMENT_PASSWORD},
        )
        with urllib.request.urlopen(request, timeout=10):
            pass


def process_model_pool_task(task):
    try:
        events = pop_model_usage(task)
    except Exception as error:
        print(f"model pool poll failed for {task}: {error}", flush=True)
        return

    try:
        for api_key in accumulate_model_usage_batch(events):
            revoke_model_key(api_key)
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
        threading.Thread(target=refresh_model_usage),
        threading.Thread(target=refresh_s3_usage),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


if __name__ == "__main__":
    main()
