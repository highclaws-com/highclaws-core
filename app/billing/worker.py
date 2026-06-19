import os
import time

import psycopg
from psycopg.rows import dict_row

from main import roll_usage_period, switch_to_pending_plan
from s3 import query_s3_usage_cents

DB_URL = os.environ.get("DB_URL")
ROLL_INTERVAL_SECONDS = int(os.environ.get("BILLING_USAGE_ROLL_INTERVAL_SECONDS", "60"))
ROLL_BATCH_LIMIT = int(os.environ.get("BILLING_USAGE_ROLL_BATCH_LIMIT", "100"))


def roll_expired_usage_batch():
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT
                    u.id,
                    u.uid,
                    u.sub_id,
                    u.month_start,
                    u.month_end,
                    s.cycle_end,
                    s.pending_plan_id,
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
            for row in rows:
                # before rolling to the new usage period, query and record used S3
                used_quota__s3_cents = query_s3_usage_cents(
                    row["uid"], row["sub_id"], row["month_start"], row["month_end"],
                )
                cur.execute(
                    '''
                    UPDATE "BillingUsage"
                    SET used_quota__s3_cents = %s
                    WHERE id = %s
                    ''',
                    (used_quota__s3_cents, row["id"])
                )

                # check if the next period is a new plan, if so, switch to it!
                if row["pending_plan_id"] is not None and row["cycle_end"] <= row["month_end"]:
                    plan = switch_to_pending_plan(cur, row["sub_id"])
                    monthly_quota__s3_cents = plan["monthly_quota__s3_cents"]
                else:
                    monthly_quota__s3_cents = row["monthly_quota__s3_cents"]

                # rolling to the new usage period
                roll_usage_period(
                    cur,
                    row["uid"],
                    row["sub_id"],
                    row["month_end"],
                    monthly_quota__s3_cents,
                )

                expired_ids.append(row["id"])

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
