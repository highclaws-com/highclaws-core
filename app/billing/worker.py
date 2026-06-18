import json
import os
import time
from datetime import timezone

import boto3
import botocore.exceptions
import psycopg

from main import (
    S3_ENDPOINT, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, USAGE_BUCKET_NAME,
    publish_s3_quota_file,
)

DB_URL = os.environ.get("DB_URL")
ROLL_INTERVAL_SECONDS = int(os.environ.get("BILLING_USAGE_ROLL_INTERVAL_SECONDS", "60"))
ROLL_BATCH_LIMIT = int(os.environ.get("BILLING_USAGE_ROLL_BATCH_LIMIT", "100"))


def query_s3_usage_cents(uid, sub_id, month_start, month_end):
    s3_client = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    )

    start_ts = month_start.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    end_ts = month_end.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stats_key = f"user{uid}/sub-{sub_id}_{start_ts}_{end_ts}-stats.json"

    try:
        resp = s3_client.get_object(Bucket=USAGE_BUCKET_NAME, Key=stats_key)
        stats = json.loads(resp["Body"].read().decode("utf-8"))
    except botocore.exceptions.ClientError as e:
        if e.response['Error']['Code'] == 'NoSuchKey':
            return 0
        raise

    # Cost is computed by sandbox_bkup which has the actual metrics.
    return stats.get("used_s3_cents", 0)


def roll_expired_usage_batch():
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                '''
                SELECT
                    u.id,
                    u.uid,
                    u.sub_id,
                    u.month_start,
                    u.month_end,
                    p.monthly_quota__s3_cents
                FROM "BillingUsage" u
                JOIN "BillingSubs" s ON s.id = u.sub_id
                JOIN "BillingPlans" p ON p.id = s.plan_id
                WHERE u.month_end <= now()
                  AND u.period_closed_at IS NULL
                ORDER BY u.month_end
                FOR UPDATE SKIP LOCKED
                LIMIT %s
                ''',
                (ROLL_BATCH_LIMIT,)
            )
            rows = cur.fetchall()
            if not rows:
                conn.commit()
                return []

            expired_ids = []
            for usage_id, uid, sub_id, month_start, month_end, monthly_quota__s3_cents in rows:
                used_quota__s3_cents = query_s3_usage_cents(
                    uid, sub_id, month_start, month_end,
                )
                cur.execute(
                    '''
                    UPDATE "BillingUsage"
                    SET used_quota__s3_cents = %s
                    WHERE id = %s
                    ''',
                    (used_quota__s3_cents, usage_id)
                )

                # Create next period: old end = new start
                cur.execute(
                    '''
                    INSERT INTO "BillingUsage" (
                        uid, sub_id, month_start, month_end
                    )
                    VALUES (%s, %s, %s, %s + INTERVAL '1 month')
                    RETURNING id, month_start, month_end
                    ''',
                    (uid, sub_id, month_end, month_end)
                )
                next_id, next_start, next_end = cur.fetchone()
                publish_s3_quota_file(
                    uid, sub_id, next_start, next_end, monthly_quota__s3_cents,
                )
                cur.execute(
                    '''
                    UPDATE "BillingUsage"
                    SET s3_quota_file_published_at = now()
                    WHERE id = %s
                    ''',
                    (next_id,)
                )

                expired_ids.append(usage_id)

            cur.execute(
                '''
                UPDATE "BillingUsage"
                SET period_closed_at = now()
                WHERE id = ANY(%s)
                RETURNING id
                ''',
                (expired_ids,)
            )
            closed_rows = cur.fetchall()
            conn.commit()
            return closed_rows


def main():
    print("billing usage rollover worker started", flush=True)

    while True:
        rows = roll_expired_usage_batch()
        count = len(rows)
        if count:
            print(f"rolled {count} expired billing usage periods", flush=True)
            continue

        time.sleep(ROLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
