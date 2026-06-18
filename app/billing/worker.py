import os
import time

import psycopg

DB_URL = os.environ.get("DB_URL")
ROLL_INTERVAL_SECONDS = int(os.environ.get("BILLING_USAGE_ROLL_INTERVAL_SECONDS", "60"))
ROLL_BATCH_LIMIT = int(os.environ.get("BILLING_USAGE_ROLL_BATCH_LIMIT", "100"))


def roll_expired_usage_batch():
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                '''
                SELECT id, uid, sub_id, month_end
                FROM "BillingUsage"
                WHERE month_end <= now()
                  AND period_closed_at IS NULL
                ORDER BY month_end
                FOR UPDATE SKIP LOCKED
                LIMIT %s
                ''',
                (ROLL_BATCH_LIMIT,)
            )
            rows = cur.fetchall()
            if not rows:
                conn.commit()
                return []

            expired_ids = [row[0] for row in rows]
            next_usage_rows = [
                (uid, sub_id, month_end, month_end)
                for _, uid, sub_id, month_end in rows
            ]

            cur.executemany(
                '''
                INSERT INTO "BillingUsage" (
                    uid,
                    sub_id,
                    month_start,
                    month_end
                )
                VALUES (%s, %s, %s, %s + INTERVAL '1 month')
                ON CONFLICT (sub_id, month_start) DO NOTHING
                ''',
                next_usage_rows
            )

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
