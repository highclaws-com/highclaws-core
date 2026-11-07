import json
import os
import time
import urllib.request
from collections import defaultdict
from datetime import datetime

import psycopg
from psycopg.rows import dict_row

from task_utils import (
    UserFacingError,
    DB_URL,
    relay_sandbox_mgr_request,
)


LOCK_CLASS = 71001
DEAD_STATUSES = ("deleted", "deleting", "failure")
dead_status_sql = "(" + ", ".join(f"'{status}'" for status in DEAD_STATUSES) + ")"
POLL_SECONDS = int(os.getenv("VPS_BILLING_ENFORCER_POLL_SECONDS", "60"))
# Seconds the enforcer waits for one sandbox overview, so an unreachable
# sandbox delays a pass by at most this long instead of the relay's 60s.
OVERVIEW_TIMEOUT_SECONDS = 5
# Days an unentitled user's orphan bucket is kept before deletion.
ORPHAN_BKT_RETENTION_DAYS = int(os.getenv("ORPHAN_BKT_RETENTION_DAYS", "30"))
BILLING_API_URL = os.environ["BILLING_API_URL"].rstrip("/")
BILLING_API_V1_URL = f"{BILLING_API_URL}/api/v1"


################################################################################
# 0. billing API
################################################################################
def _billing_request(url, uid=None, method="GET"):
    headers = {"Accept": "application/json"}
    if uid is not None:
        headers["X-User-Uid"] = str(uid)
    req = urllib.request.Request(
        url,
        data=b"" if method == "POST" else None,
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_vps_quota(uid):
    return _billing_request(f"{BILLING_API_V1_URL}/quota/vps", uid=uid)


def _free_trial_exhausted(uid):
    trial = _billing_request(
        f"{BILLING_API_V1_URL}/quota/vps/free-trial-usage", uid=uid
    )
    return bool(trial["trial_exhausted"])


def _entitled(uid, quota):
    return quota["total_vps_units"] > 0 and not _free_trial_exhausted(uid)


def trial_heartbeat(uid):
    _billing_request(
        f"{BILLING_API_URL}/internal/vps/trial-heartbeat/{uid}", method="POST"
    )


################################################################################
# 1. provision-time checks, used by main.py
################################################################################
def require_avail_vps_quota(uid):
    quota = _get_vps_quota(uid)
    if not _entitled(uid, quota):
        raise UserFacingError("vps_quota_denied", "No available VPS quota")
    return quota


def _count_active_units_and_orphan_bkts(cur, uid):
    cur.execute(f'''
        SELECT
            (
                -- Failed and deleting sandboxes free their units, e.g. a user
                -- can create a new sandbox right after deleting one.
                SELECT COALESCE(SUM(def.vps_unit), 0)
                FROM "Sandbox" def
                WHERE def.user_uid = %s
                  AND def.status NOT IN {dead_status_sql}
            ),
            (
                SELECT COUNT(*)
                FROM "Sandbox" def
                JOIN "ProvisionBkt" bkt ON def.provision_id = bkt.provision_id
                WHERE def.user_uid = %s
                  AND def.status = 'deleted'
                  AND bkt.status = 'success'
            )
    ''', (uid, uid))
    return cur.fetchone()


def guard_units(cur, uid, quota, vps_unit):
    if quota is not None:
        cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (LOCK_CLASS, uid))
        active_units, orphan_bkts = _count_active_units_and_orphan_bkts(cur, uid)
        if active_units + vps_unit > quota["total_vps_units"]:
            raise UserFacingError("vps_quota_exceeded", "VPS quota exceeded")
        # Each sandbox unit owns one bucket, either running or orphan, e.g. with
        # 2 units: 1 running + 1 orphan -> a new sandbox must recover the orphan.
        if active_units + orphan_bkts + vps_unit > quota["total_vps_units"]:
            raise UserFacingError("bkt_quota_exceeded", "Storage quota exceeded")


def bkt_quota_full(uid):
    quota = _get_vps_quota(uid)
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        active_units, orphan_bkts = _count_active_units_and_orphan_bkts(cur, uid)
    return active_units + orphan_bkts >= quota["total_vps_units"]


################################################################################
# 2. background enforcement, run by the worker
################################################################################
def _users_with_live_sandboxes():
    # Billed users that have at least one live sandbox, e.g. [42, 57].
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute(f'''
            SELECT DISTINCT def.user_uid
            FROM "Sandbox" def
            JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
            WHERE def.user_uid != 0
              AND def.status NOT IN {dead_status_sql}
              AND vps.status NOT IN {dead_status_sql}
        ''')
        return [uid for (uid,) in cur.fetchall()]


def _live_sandboxes(uid):
    # Live sandboxes of one user, newest first, read right before enforcing
    # so a long pass never acts on an old list, e.g.
    # [{"provision_id": "sbx-C", "vps_unit": 1, "host": ...}, ...]
    with psycopg.connect(DB_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(f'''
            SELECT def.provision_id, def.vps_unit,
                   proxy.result->>'host' AS host
            FROM "Sandbox" def
            JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
            LEFT JOIN "ProvisionProxy" proxy
                   ON def.provision_id = proxy.provision_id
            WHERE def.user_uid = %s
              AND def.status NOT IN {dead_status_sql}
              AND vps.status NOT IN {dead_status_sql}
            ORDER BY def.init_timestamp DESC
        ''', (uid,))
        return cur.fetchall()


def _fetch_overviews(uid, sandboxes):
    # Overviews of the sandboxes that answered, keyed by provision_id.
    # A sandbox still installing may have no proxy host yet; it is skipped.
    overviews = {}
    for sandbox in sandboxes:
        if sandbox["host"] is None:
            continue
        try:
            overviews[sandbox["provision_id"]] = relay_sandbox_mgr_request(
                uid,
                f'https://{sandbox["host"]}/mgr/api/v1/overview',
                "GET",
                timeout=OVERVIEW_TIMEOUT_SECONDS,
            )
        except Exception as e:
            print(
                f'Sandbox overview fetch failed for uid={uid}, '
                f'provision_id={sandbox["provision_id"]}: '
                f'{type(e).__name__}: {e}',
                flush=True,
            )
    return overviews


def _mark_sandboxes_ever_ready(uid, provision_ids):
    if provision_ids:
        with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
            cur.execute('''
                UPDATE "Sandbox"
                SET ever_ready = TRUE
                WHERE user_uid = %s
                  AND provision_id = ANY(%s)
                  AND ever_ready = FALSE
            ''', (uid, provision_ids))


def _record_latest_user_disk_activity(uid, overviews):
    last_disk_activity_at = max(
        (
            datetime.fromisoformat(disk["last_accessed_at"])
            for overview in overviews
            for disk in overview.get("disks", {}).get("disks", [])
            if disk.get("last_accessed_at")
        ),
        default=None,
    )

    if last_disk_activity_at is not None:
        with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
            cur.execute('''
                UPDATE "BillingUsage"
                SET last_disk_activity_at = GREATEST(last_disk_activity_at, %s)
                WHERE uid = %s
                  AND period_closed_at IS NULL
                  AND month_start <= now()
                  AND month_end > now()
            ''', (last_disk_activity_at, uid))


def _reconcile_user_vps(uid, sandboxes):
    from main import sandbox_provision_delete

    if _free_trial_exhausted(uid):
        to_delete = sandboxes
        reason = "trial_hours_exceeded"
    else:
        to_delete = []
        reason = "within_quota"

        running_units = sum(sandbox["vps_unit"] for sandbox in sandboxes)
        quota_units = _get_vps_quota(uid)["total_vps_units"]
        print(
            f"checking VPS units: uid={uid}, running_units={running_units}, "
            f"quota_units={quota_units}",
            flush=True,
        )
        # Delete the newest sandboxes first until usage fits the quota, e.g.
        # newest-first units [2, 1, 1] with quota 2 -> delete only the first.
        for sandbox in sandboxes:
            if running_units <= quota_units:
                break
            to_delete.append(sandbox)
            running_units -= sandbox["vps_unit"]
            reason = "vps_units_exceeded"

        for sandbox in reversed(list(to_delete)):
            if running_units + sandbox["vps_unit"] <= quota_units:
                to_delete.remove(sandbox)
                running_units += sandbox["vps_unit"]

    for sandbox in to_delete:
        print(
            f"forcing sandbox deletion: uid={uid}, "
            f"provision_id={sandbox['provision_id']}, reason={reason}",
            flush=True,
        )
        try:
            sandbox_provision_delete(
                sandbox["provision_id"],
                preserve_bkt=True,
                uid=uid,
            )
        except Exception as e:
            print(f"delete enqueue failed for {sandbox['provision_id']}: {type(e).__name__}: {e}", flush=True)


def _enforce_user(uid):
    sandboxes = _live_sandboxes(uid)
    overviews = _fetch_overviews(uid, sandboxes)

    try:
        _mark_sandboxes_ever_ready(uid, list(overviews))
    except Exception as e:
        print(
            f"Sandbox ready marker failed for uid={uid}: "
            f"{type(e).__name__}: {e}",
            flush=True,
        )

    try:
        _record_latest_user_disk_activity(uid, overviews.values())
    except Exception as e:
        print(
            f"Sandbox usage reconcile failed for uid={uid}: "
            f"{type(e).__name__}: {e}",
            flush=True,
        )

    try:
        trial_heartbeat(uid)
        _reconcile_user_vps(uid, sandboxes)
    except Exception as e:
        print(f"VPS billing reconcile failed for uid={uid}: {type(e).__name__}: {e}", flush=True)


def _delete_unentitled_orphan_bkts():
    from main import sandbox_orphan_bkt_delete

    # Orphan buckets past retention, e.g. {42: ["sbx-A", "sbx-B"]}.
    # COALESCE(last_timestamp, init_timestamp) is when the sandbox was
    # deleted (or last renamed).
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute('''
            SELECT def.user_uid, def.provision_id
            FROM "Sandbox" def
            JOIN "ProvisionBkt" bkt ON def.provision_id = bkt.provision_id
            WHERE def.user_uid != 0
              AND def.status = 'deleted'
              AND bkt.status = 'success'
              AND COALESCE(def.last_timestamp, def.init_timestamp)
                  < now() - make_interval(days => %s)
        ''', (ORPHAN_BKT_RETENTION_DAYS,))
        expired_bkts_by_user = defaultdict(list)
        for uid, provision_id in cur.fetchall():
            expired_bkts_by_user[uid].append(provision_id)

    for uid, provision_ids in expired_bkts_by_user.items():
        try:
            if not _entitled(uid, _get_vps_quota(uid)):
                for provision_id in provision_ids:
                    print(
                        f"deleting orphan bucket of unentitled user: uid={uid}, "
                        f"provision_id={provision_id}",
                        flush=True,
                    )
                    sandbox_orphan_bkt_delete(provision_id, uid=uid)
        except Exception as e:
            print(f"orphan bucket cleanup failed for uid={uid}: {type(e).__name__}: {e}", flush=True)


def _billing_enforcer_pass():
    uids = []
    try:
        uids = _users_with_live_sandboxes()
    except Exception as e:
        print(f"VPS billing active_users query failed: {type(e).__name__}: {e}", flush=True)

    for uid in uids:
        try:
            _enforce_user(uid)
        except Exception as e:
            print(
                f"VPS billing sandboxes query failed for uid={uid}: "
                f"{type(e).__name__}: {e}",
                flush=True,
            )

    try:
        _delete_unentitled_orphan_bkts()
    except Exception as e:
        print(f"orphan bucket cleanup query failed: {type(e).__name__}: {e}", flush=True)


################################################################################
# 3. entrypoint
################################################################################
def main():
    print("VPS billing enforcer started", flush=True)
    # Wait POLL_SECONDS after each pass ends, so passes never overlap.
    while True:
        _billing_enforcer_pass()
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
