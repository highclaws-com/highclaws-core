import os
import time

import psycopg

DB_URL = os.environ.get("DB_URL")
ROLL_INTERVAL_SECONDS = int(os.environ.get("BILLING_USAGE_ROLL_INTERVAL_SECONDS", "60"))
ROLL_BATCH_LIMIT = int(os.environ.get("BILLING_USAGE_ROLL_BATCH_LIMIT", "100"))


def query_s3_usage_cents(uid, sub_id, month_start, month_end):
    raise NotImplementedError("TODO: query previous period S3 usage in cents")


def publish_s3_quota_file(uid, sub_id, month_start, month_end, monthly_quota__s3_cents):
    raise NotImplementedError("TODO: publish sandbox quota.json for S3 usage enforcement")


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
                    uid,
                    sub_id,
                    month_start,
                    month_end,
                )
                cur.execute(
                    '''
                    UPDATE "BillingUsage"
                    SET used_quota__s3_cents = %s
                    WHERE id = %s
                    ''',
                    (used_quota__s3_cents, usage_id)
                )

                cur.execute(
                    '''
                    INSERT INTO "BillingUsage" (
                        uid,
                        sub_id,
                        month_start,
                        month_end
                    )
                    VALUES (%s, %s, %s, %s + INTERVAL '1 month')
                    ON CONFLICT (sub_id, month_start) DO NOTHING
                    RETURNING id, uid, sub_id, month_start, month_end, s3_quota_file_published_at
                    ''',
                    (uid, sub_id, month_end, month_end)
                )
                next_usage = cur.fetchone()

                if next_usage is None:
                    cur.execute(
                        '''
                        SELECT id, uid, sub_id, month_start, month_end, s3_quota_file_published_at
                        FROM "BillingUsage"
                        WHERE sub_id = %s
                          AND month_start = %s
                        ''',
                        (sub_id, month_end)
                    )
                    next_usage = cur.fetchone()

                next_usage_id = next_usage[0]
                next_uid = next_usage[1]
                next_sub_id = next_usage[2]
                next_month_start = next_usage[3]
                next_month_end = next_usage[4]
                s3_quota_file_published_at = next_usage[5]

                if s3_quota_file_published_at is None:
                    publish_s3_quota_file(
                        next_uid,
                        next_sub_id,
                        next_month_start,
                        next_month_end,
                        monthly_quota__s3_cents,
                    )
                    cur.execute(
                        '''
                        UPDATE "BillingUsage"
                        SET s3_quota_file_published_at = now()
                        WHERE id = %s
                        ''',
                        (next_usage_id,)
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
