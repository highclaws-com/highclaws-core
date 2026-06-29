import json
import os
import urllib.request
from datetime import datetime, timezone, timedelta

import psycopg

from task_utils import (
    UserFacingError,
    check_and_guard_workload,
    db_url,
    get_redis_connection,
    provision_summary,
)


BILLING_QUEUE = "billing_enforcer"
BILLING_JOB_ID = "billing_enforcer"
LOCK_CLASS = 71001
DEAD_STATUSES = ("deleted", "deleting", "failure")
dead_status_sql = "(" + ", ".join(f"'{status}'" for status in DEAD_STATUSES) + ")"
POLL_SECONDS = int(os.getenv("VPS_BILLING_ENFORCER_POLL_SECONDS", "60"))
provision_tables = ['ProvisionVPS', 'ProvisionBkt', 'ProvisionProxy']


################################################################################
# 0. common internal functions
################################################################################
def _get_vps_quota(uid):
    req = urllib.request.Request(
        f"{os.environ['BILLING_API_URL'].rstrip('/')}/api/v1/quota/vps",
        headers={"Accept": "application/json", "X-User-Uid": str(uid)},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _trial_exhausted(uid):
    req = urllib.request.Request(
        f"{os.environ['BILLING_API_URL'].rstrip('/')}/api/v1/quota/vps/month-trial",
        headers={"Accept": "application/json", "X-User-Uid": str(uid)},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        trial = json.loads(resp.read().decode("utf-8"))

    if trial["monthly_trial_hours"] is None or trial["month_trial_started_at"] is None:
        return False
    started_at = datetime.fromisoformat(trial["month_trial_started_at"])
    used_hours = (datetime.now(timezone.utc) - started_at).total_seconds() / 3600
    return used_hours >= trial["monthly_trial_hours"]


################################################################################
# 1. those used by main.py
################################################################################
def require_avail_vps_quota(uid):
    quota = _get_vps_quota(uid)
    if quota["total_vps_units"] <= 0 or _trial_exhausted(uid):
        raise UserFacingError("vps_quota_denied", "No available VPS quota")
    return quota


def trial_heartbeat(uid):
    req = urllib.request.Request(
        f"{os.environ['BILLING_API_URL'].rstrip('/')}/internal/vps/trial-heartbeat/{uid}",
        data=b"",
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        pass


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
def _delete_provision(uid, provision_id):
    from main import sandbox_provision_delete
    return sandbox_provision_delete(provision_id, preserve_bkt=True, uid=uid)


def _reconcile_user_vps(uid):

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    rows = provision_summary(uid, "Sandbox", provision_tables, result_src=provision_tables, limit=100)
    rows = [r for r in rows if r["status"] not in DEAD_STATUSES]
    rows = [r for r in rows if r.get("ProvisionVPS_status") not in DEAD_STATUSES]
    if not rows:
        return {"deleted": 0, "reason": "no_active_vps"}

    if _trial_exhausted(uid):
        to_delete = rows
        reason = "trial_hours_exceeded"
    else:
        to_delete = []
        reason = "within_quota"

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
            _delete_provision(uid, row["provision_id"])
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
            try:
                trial_heartbeat(uid)
            except Exception as e:
                print(f"VPS trial heartbeat failed for uid={uid}: {type(e).__name__}: {e}", flush=True)
            results.append({"uid": uid, **_reconcile_user_vps(uid)})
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
