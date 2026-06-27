import os
import time

from quota import quota_refresh_s3_usage_batched
from s3 import create_usage_bucket_if_missing


REFRESH_INTERVAL_SECONDS = int(os.environ.get("BILLING_S3_USAGE_REFRESH_INTERVAL_SECONDS", "60"))
REFRESH_BATCH_LIMIT = int(os.environ.get("BILLING_S3_USAGE_REFRESH_BATCH_LIMIT", "100"))


def main():
    print("billing S3 usage refresh worker started", flush=True)
    print(f"S3 usage bucket: {create_usage_bucket_if_missing()}", flush=True)

    while True:
        rows = quota_refresh_s3_usage_batched(REFRESH_BATCH_LIMIT)
        count = len(rows)
        print(f"refreshed S3 usage for {count} billing periods", flush=True)

        time.sleep(REFRESH_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
