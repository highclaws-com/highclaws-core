import os
import secrets

import psycopg
from psycopg.types.json import Jsonb


DB_URL = os.environ["DB_URL"]
DEAD_STATUS_SQL = "('deleted', 'deleting', 'failure')"
LIKELY_ACTIVE_STATUSES = ["active", "trialing", "past_due"]


def get_host_candidates(hosts, provider, requested_units, unit_memory, unit_disk):
    candidates = []
    for host, entry in hosts["capacity"].items():
        if (
            entry["provider"] != provider
            or hosts["status"].get(host) != "online"
            or entry["capacity"] is None
        ):
            continue

        capacity = entry["capacity"]
        usage = hosts["usage"][host]
        free_units = max(0, min(
            int((capacity["ram"] - usage["ram"]) / unit_memory),
            int((capacity["disk"] - usage["disk"]) / unit_disk),
        ))
        if free_units >= requested_units:
            candidates.append(host)
    return candidates


def reconcile_hosts(cur, pve_token_dir: str, provider_vps: str):
    ext = ".token"
    host_ips = sorted(
        fname[:-len(ext)]
        for fname in os.listdir(pve_token_dir)
        if fname.endswith(ext)
    )
    for host_ip in host_ips:
        cur.execute('''
            INSERT INTO "AdmissionHost" (host, provider, status)
            VALUES (%s, %s, 'online')
            ON CONFLICT (host) DO UPDATE
                SET provider = EXCLUDED.provider,
                    status = 'online'
        ''', (host_ip, provider_vps))


def get_reserved_sandbox_units():
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute('''
                WITH entitlements AS (
                    SELECT
                        plan.price_cents,
                        plan.monthly_quota__trial_hours,
                        usage.month_trial_started_at,
                        plan.active_usage_bar__vps_unit * sub.quantity AS units,
                        (
                            plan.monthly_quota__trial_hours
                            + COALESCE((sub.bonus->>'trial_hours_addition')::integer, 0)
                        ) * 3600 AS trial_seconds
                    FROM "BillingSubs" sub
                    JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                    LEFT JOIN LATERAL (
                        SELECT month_trial_started_at
                        FROM "BillingUsage"
                        WHERE sub_id = sub.id
                          AND period_closed_at IS NULL
                        ORDER BY month_start DESC
                        LIMIT 1
                    ) usage ON true
                    WHERE sub.paygate_status = ANY(%s)
                )
                SELECT COALESCE(SUM(
                    CASE
                        WHEN units <= 0 THEN 0
                        WHEN price_cents > 0 THEN units
                        WHEN monthly_quota__trial_hours IS NULL THEN units
                        WHEN month_trial_started_at IS NULL THEN units
                        WHEN EXTRACT(EPOCH FROM (
                            now() - month_trial_started_at
                        )) < trial_seconds THEN units
                        ELSE 0
                    END
                ), 0)
                FROM entitlements
            ''', (LIKELY_ACTIVE_STATUSES,))
            return cur.fetchone()[0]


def get_inviting_units(cur):
    cur.execute('''
        SELECT COUNT(*) AS count
        FROM "AdmissionQueue" queue
        WHERE queue.reachout_timestamp IS NOT NULL
          AND EXISTS (
              SELECT 1
              FROM "AdmissionCode" code
              WHERE (
                    code.uid = queue.uid
                    OR code.code = queue.invite_code
                )
                AND code.used_count < code.max_uses
                AND (code.expires_at IS NULL OR code.expires_at > now())
          )
          AND NOT EXISTS (
              SELECT 1
              FROM "BillingSubs" sub
              WHERE sub.uid = queue.uid
                AND sub.paygate_status = ANY(%s)
          )
    ''', (LIKELY_ACTIVE_STATUSES,))
    row = cur.fetchone()
    return row["count"] if isinstance(row, dict) else row[0]


def insert_admission_code(
    cur,
    uid: int | None,
    max_uses: int,
    expiry_hours: int,
    bonus: dict | None = None,
    priority_boost: int = 1,
):
    code = secrets.token_hex(4).upper()
    cur.execute(
        '''
        INSERT INTO "AdmissionCode" (code, uid, bonus, priority_boost, max_uses, expires_at)
        VALUES (%s, %s, %s, %s, %s, now() + (%s * interval '1 hour'))
        ''',
        (
            code,
            uid,
            Jsonb(bonus) if bonus is not None else None,
            priority_boost,
            max_uses,
            expiry_hours,
        )
    )
    return code


def upsert_waitlist_user(
    cur,
    uid: int,
    email: str,
    priority_boost: int = 0,
    invite_code: str | None = None,
):
    cur.execute('''
        WITH default_priority AS (
            SELECT column_default::integer AS value
            FROM information_schema.columns
            WHERE table_name = 'AdmissionQueue'
              AND column_name = 'priority'
        )
        INSERT INTO "AdmissionQueue" (uid, email, priority, invite_code)
        SELECT %s, %s, value + %s, %s
        FROM default_priority
        ON CONFLICT (uid) DO UPDATE
            SET email = EXCLUDED.email,
                priority = GREATEST("AdmissionQueue".priority, EXCLUDED.priority),
                invite_code = COALESCE(
                    EXCLUDED.invite_code,
                    "AdmissionQueue".invite_code
                )
    ''', (uid, email, priority_boost, invite_code))


def validated_code(cur, code: str | None, uid: int, for_update: bool = False):
    code = (code or "").strip().upper()

    # SELECT ... FOR UPDATE takes an exclusive row lock on each returned row
    # until this transaction commits or rolls back. A concurrent SELECT ...
    # FOR UPDATE targeting the same row waits for that lock, then evaluates
    # the WHERE clause to avoid double-spending.
    lock_clause = " FOR UPDATE" if for_update else ""
    cur.execute(
        f'''
        SELECT *
        FROM "AdmissionCode"
        WHERE code = %s
          AND (uid IS NULL OR uid = %s)
          AND used_count < max_uses
          AND (expires_at IS NULL OR expires_at > now())
        {lock_clause}
        ''',
        (code, uid)
    )
    return cur.fetchone()
