import os
import time

from main import refresh_open_s3_usage_batch


REFRESH_INTERVAL_SECONDS = int(os.environ.get("BILLING_S3_USAGE_REFRESH_INTERVAL_SECONDS", "60"))
REFRESH_BATCH_LIMIT = int(os.environ.get("BILLING_S3_USAGE_REFRESH_BATCH_LIMIT", "100"))


def main():
    print("billing S3 usage refresh worker started", flush=True)

    while True:
        rows = refresh_open_s3_usage_batch(REFRESH_BATCH_LIMIT)
        count = len(rows)
        if count:
            print(f"refreshed S3 usage for {count} billing periods", flush=True)

        time.sleep(REFRESH_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
