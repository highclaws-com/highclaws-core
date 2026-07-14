import json
import os
import time
import urllib.request
from datetime import datetime, timedelta

import psycopg

from task_utils import (
    UserFacingError,
    check_and_guard_workload,
    db_url,
    get_redis_connection,
    provision_summary,
    relay_sandbox_mgr_request,
)


BILLING_QUEUE = "billing_enforcer"
BILLING_JOB_ID = "billing_enforcer"
LOCK_CLASS = 71001
DEAD_STATUSES = ("deleted", "deleting", "failure")
dead_status_sql = "(" + ", ".join(f"'{status}'" for status in DEAD_STATUSES) + ")"
POLL_SECONDS = int(os.getenv("VPS_BILLING_ENFORCER_POLL_SECONDS", "60"))
ACTIVE_SANDBOX_PAGE_SIZE = 100
provision_tables = ['ProvisionVPS', 'ProvisionBkt', 'ProvisionProxy']


################################################################################
# 0. common functions
################################################################################
def _get_vps_quota(uid):
    req = urllib.request.Request(
        f"{os.environ['BILLING_API_URL'].rstrip('/')}/api/v1/quota/vps",
        headers={"Accept": "application/json", "X-User-Uid": str(uid)},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _free_trial_exhaustion(uid):
    req = urllib.request.Request(
        f"{os.environ['BILLING_API_URL'].rstrip('/')}/api/v1/quota/vps/free-trial-usage",
        headers={"Accept": "application/json", "X-User-Uid": str(uid)},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            trial = json.loads(resp.read().decode("utf-8"))
        return bool(trial["trial_exhausted"]), True
    except Exception as e:
        print(f"VPS free trial check failed for uid={uid}: {type(e).__name__}: {e}", flush=True)
        return True, False


def trial_heartbeat(uid):
    req = urllib.request.Request(
        f"{os.environ['BILLING_API_URL'].rstrip('/')}/internal/vps/trial-heartbeat/{uid}",
        data=b"",
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        pass


################################################################################
# 1. those used by main.py
################################################################################
def require_avail_vps_quota(uid):
    quota = _get_vps_quota(uid)
    trial_exhausted, _ = _free_trial_exhaustion(uid)
    if quota["total_vps_units"] <= 0 or trial_exhausted:
        raise UserFacingError("vps_quota_denied", "No available VPS quota")
    return quota


def guard_units(cur, uid, quota, vps_unit):
    cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (LOCK_CLASS, uid))
    cur.execute(f'''
        SELECT COALESCE(SUM(def.vps_unit), 0)
        FROM "Sandbox" def
        LEFT JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
        WHERE def.user_uid = %s
          AND def.status NOT IN {dead_status_sql}
          AND (vps.id IS NULL OR vps.status NOT IN {dead_status_sql})
    ''', (uid,))
    active_units = cur.fetchone()[0]
    if active_units + vps_unit > quota["total_vps_units"]:
        raise UserFacingError("vps_quota_exceeded", "VPS quota exceeded")


################################################################################
# 2. those used by worker
################################################################################
def _active_user_vps_rows(uid):
    rows = []
    page = 0
    while True:
        page_rows = provision_summary(
            uid,
            "Sandbox",
            provision_tables,
            result_src=provision_tables,
            limit=ACTIVE_SANDBOX_PAGE_SIZE,
            page=page,
        )
        # provision_summary does not filter deleting and failure
        rows.extend(
            row for row in page_rows
            if row["status"] not in DEAD_STATUSES
            and row.get("ProvisionVPS_status") not in DEAD_STATUSES
        )
        if len(page_rows) < ACTIVE_SANDBOX_PAGE_SIZE:
            break
        page += 1
        time.sleep(1)
    return rows


def _latest_user_disk_activity(uid, rows):
    latest = None
    for row in rows:
        if row.get("ProvisionProxy_status") in DEAD_STATUSES:
            continue

        proxy = row.get("ProvisionProxy_result") or {}
        host = proxy.get("host")
        if not host:
            continue

        try:
            overview = relay_sandbox_mgr_request(
                uid,
                f"https://{host}/mgr/api/v1/overview",
                "GET",
            )
            disks = overview.get("disks", {}).get("disks", [])
            for disk in disks:
                if not disk.get("last_accessed_at"):
                    continue
                accessed_at = datetime.fromisoformat(
                    str(disk["last_accessed_at"]).replace("Z", "+00:00")
                )
                if latest is None or accessed_at > latest:
                    latest = accessed_at
        except Exception as e:
            print(f"sandbox overview failed: uid={uid}, host={host}: {e}", flush=True)
            continue
    return latest


def _record_latest_user_disk_activity(uid, rows):
    last_disk_activity_at = _latest_user_disk_activity(uid, rows)
    if last_disk_activity_at is None:
        return None

    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute('''
            UPDATE "BillingUsage"
            SET last_disk_activity_at = CASE
                WHEN last_disk_activity_at IS NULL OR last_disk_activity_at < %s THEN %s
                ELSE last_disk_activity_at
            END
            WHERE uid = %s
              AND period_closed_at IS NULL
              AND month_start <= now()
              AND month_end > now()
        ''', (last_disk_activity_at, last_disk_activity_at, uid))
    return last_disk_activity_at


def _delete_provision(uid, provision_id, preserve_bkt):
    from main import sandbox_provision_delete
    return sandbox_provision_delete(
        provision_id,
        preserve_bkt=preserve_bkt,
        uid=uid,
    )


def _reconcile_user_vps(uid, rows):

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    if not rows:
        return {"deleted": 0, "reason": "no_active_vps"}

    trial_exhausted, trial_check_succeeded = _free_trial_exhaustion(uid)
    if trial_exhausted:
        to_delete = rows
        reason = "trial_hours_exceeded"
        preserve_bkt = False if trial_check_succeeded else True
    else:
        to_delete = []
        reason = "within_quota"
        preserve_bkt = True

        quota = _get_vps_quota(uid)
        running_units = sum(row["vps_unit"] for row in rows)
        while running_units > quota["total_vps_units"]:
            row = rows.pop(0)
            to_delete.append(row)
            running_units -= row["vps_unit"]
            reason = "vps_units_exceeded"

    deleted = 0
    for row in to_delete:
        try:
            _delete_provision(
                uid,
                row["provision_id"],
                preserve_bkt=preserve_bkt,
            )
            deleted += 1
        except Exception as e:
            print(f"delete enqueue failed for {row['provision_id']}: {type(e).__name__}: {e}", flush=True)

    return {"deleted": deleted, "reason": reason}


def _billing_enforcer_repeat():
    _, queue = get_redis_connection(BILLING_QUEUE)
    results = []
    users = []

    try:
        with psycopg.connect(db_url) as conn, conn.cursor() as cur:
            cur.execute(f'''
                SELECT DISTINCT def.user_uid
                FROM "Sandbox" def
                JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
                WHERE def.user_uid != 1
                  AND def.status NOT IN {dead_status_sql}
                  AND vps.status NOT IN {dead_status_sql}
            ''')
            users = [row[0] for row in cur.fetchall()]
    except Exception as e:
        print(f"VPS billing active_users query failed: {type(e).__name__}: {e}", flush=True)

    for uid in users:
        try:
            rows = _active_user_vps_rows(uid)
        except Exception as e:
            print(f"VPS billing active rows query failed for uid={uid}: {type(e).__name__}: {e}", flush=True)
            continue

        last_disk_activity_at = None
        try:
            last_disk_activity_at = _record_latest_user_disk_activity(uid, rows)
        except Exception as e:
            print(f"billing activity record failed for uid={uid}: {type(e).__name__}: {e}", flush=True)

        try:
            try:
                trial_heartbeat(uid)
            except Exception as e:
                print(f"VPS trial heartbeat failed for uid={uid}: {type(e).__name__}: {e}", flush=True)

            results.append({
                "uid": uid,
                "last_disk_activity_at": last_disk_activity_at.isoformat() if last_disk_activity_at else None,
                **_reconcile_user_vps(uid, rows),
            })
        except Exception as e:
            print(f"VPS billing reconcile failed for uid={uid}: {type(e).__name__}: {e}", flush=True)

    queue.enqueue_in(
        timedelta(seconds=POLL_SECONDS),
        "billing_enforcer._billing_enforcer_repeat",
        job_id=BILLING_JOB_ID
    )
    return results


def main():
    _, queue = get_redis_connection(BILLING_QUEUE)
    queue.enqueue("billing_enforcer._billing_enforcer_repeat", job_id=BILLING_JOB_ID)
    print("VPS billing enforcer scheduler started", flush=True)
    os.execvp("rq", ["rq", "worker", BILLING_QUEUE, "--with-scheduler"])


if __name__ == "__main__":
    main()
