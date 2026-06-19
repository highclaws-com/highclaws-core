import os
import time

import psycopg

from s3 import publish_s3_quota_file, query_s3_usage_cents

DB_URL = os.environ.get("DB_URL")
ROLL_INTERVAL_SECONDS = int(os.environ.get("BILLING_USAGE_ROLL_INTERVAL_SECONDS", "60"))
ROLL_BATCH_LIMIT = int(os.environ.get("BILLING_USAGE_ROLL_BATCH_LIMIT", "100"))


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
