import os
import psycopg
from psycopg.rows import dict_row
from s3 import query_s3_usage_cents, publish_s3_quota_file

DB_URL = os.environ.get("DB_URL", "postgresql://tk:tk@localhost:5432/highclaws")


def quota_refresh_s3_usage_batched(limit=100):
    """ To be called by background worker(s) """
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT id, uid, sub_id, month_start, month_end
                FROM "BillingUsage"
                WHERE period_closed_at IS NULL
                  AND month_start <= now()
                  AND month_end > now()
                ORDER BY month_start
                FOR UPDATE SKIP LOCKED
                LIMIT %s
                ''',
                (limit,)
            )
            rows = cur.fetchall()

            refreshed = []
            for row in rows:
                used_quota__s3_cents = query_s3_usage_cents(
                    row["uid"], row["sub_id"],
                    row["month_start"], row["month_end"],
                )
                cur.execute(
                    '''
                    UPDATE "BillingUsage"
                    SET used_quota__s3_cents = %s
                    WHERE id = %s
                    RETURNING id
                    ''',
                    (used_quota__s3_cents, row["id"])
                )
                refreshed.append(cur.fetchone())

            conn.commit()
            return refreshed


def quota_assign_user_s3_budget(cur, usage, total_quota_s3_cents):
    if usage["period_closed_at"] is not None:
        return usage

    publish_s3_quota_file(
        usage["uid"],
        usage["sub_id"],
        usage["month_start"],
        usage["month_end"],
        total_quota_s3_cents,
    )
    return usage


def quota_close_usage_before(cur, uid, sub_id, period_start):
    cur.execute(
        '''
        SELECT *
        FROM "BillingUsage"
        WHERE uid = %s
          AND sub_id = %s
          AND month_end <= %s
          AND period_closed_at IS NULL
        ORDER BY month_end
        FOR UPDATE
        ''',
        (uid, sub_id, period_start)
    )
    for row in cur.fetchall():
        used_quota__s3_cents = query_s3_usage_cents(
            uid, sub_id, row["month_start"], row["month_end"],
        )
        cur.execute(
            '''
            UPDATE "BillingUsage"
            SET used_quota__s3_cents = %s,
                period_closed_at = now()
            WHERE id = %s
            RETURNING *
            ''',
            (used_quota__s3_cents, row["id"])
        )


def quota_upsert_usage(
    cur, uid, sub_id, month_start, month_end
):
    cur.execute(
        '''
        INSERT INTO "BillingUsage" (uid, sub_id, month_start, month_end)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (sub_id, month_start) DO UPDATE
        SET month_end = EXCLUDED.month_end
        WHERE "BillingUsage".period_closed_at IS NULL
        RETURNING *
        ''',
        (uid, sub_id, month_start, month_end)
    )
    usage = cur.fetchone()

    if usage is None:
        cur.execute(
            '''
            SELECT *
            FROM "BillingUsage"
            WHERE sub_id = %s
              AND month_start = %s
            ''',
            (sub_id, month_start)
        )
        usage = cur.fetchone()

    return usage


def quota_rolling(cur, uid, sub_id, cycle_start, cycle_end):
    quota_close_usage_before(cur, uid, sub_id, cycle_start)
    return quota_upsert_usage(cur, uid, sub_id, cycle_start, cycle_end)
