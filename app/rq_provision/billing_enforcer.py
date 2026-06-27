import json
import math
import os
import urllib.request
from datetime import datetime, timezone, timedelta
from functools import partial

import psycopg

from task_utils import (
    UserFacingError,
    check_and_guard_workload,
    db_url,
    get_redis_connection,
    hard_delete_provision_records,
    provision_summary,
    soft_delete_provision_records,
)
from task_provision_s3       import task_teardown_s3_bucket
from task_provision_gce      import task_teardown_gce_node
from task_provision_selfhost import task_teardown_selfhost_node
from task_provision_proxy    import task_teardown_mtls_proxy


VPS_UNIT = 1
provision_tables = ['ProvisionVPS', 'ProvisionBkt', 'ProvisionProxy']
reload_tables = ['SandboxExclusiveKey', 'SandboxReload']
BILLING_QUEUE = "billing_enforcer"
BILLING_JOB_ID = "billing_enforcer"
LOCK_CLASS = 71001
DEAD_STATUSES = ("deleted", "deleting", "failure")
DEAD_SQL = "('deleted', 'deleting', 'failure')"
POLL_SECONDS = int(os.getenv("VPS_BILLING_ENFORCER_POLL_SECONDS", "60"))

################################################################################
# 1. those used by main.py
################################################################################

def _get_vps_quota(uid):
    req = urllib.request.Request(
        f"{os.environ['BILLING_API_URL'].rstrip('/')}/api/v1/quota/vps",
        headers={"Accept": "application/json", "X-User-Uid": str(uid)},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def require_vps_quota(uid):
    quota = _get_vps_quota(uid)
    if int(quota["total_vps_units"]) <= 0:
        raise UserFacingError("vps_quota_denied", "No available VPS quota")
    return quota


def _active_units(cur, uid):
    cur.execute(f'''
        SELECT COALESCE(SUM(def.vps_unit), 0)
        FROM "Sandbox" def
        LEFT JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
        WHERE def.user_uid = %s
          AND def.status NOT IN {DEAD_SQL}
          AND (vps.id IS NULL OR vps.status NOT IN {DEAD_SQL})
    ''', (uid,))
    return cur.fetchone()[0]


def guard_units(cur, uid, quota):
    cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (LOCK_CLASS, uid))
    if _active_units(cur, uid) + VPS_UNIT > int(quota["total_vps_units"]):
        raise UserFacingError("vps_quota_exceeded", "VPS quota exceeded")


def schedule_free_tier_reconcile(uid, quota):
    remaining = quota.get("remaining_trial_hours")
    if not quota.get("is_free_tier") or not remaining:
        return None

    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        active_units = _active_units(cur, uid)

    if not active_units:
        return None

    _, queue = get_redis_connection(BILLING_QUEUE)
    return queue.enqueue_in(
        timedelta(hours=remaining / active_units),
        _reconcile_user_vps,
        uid,
    )


def _teardown_vps(teardown_fn, provision):
    result = teardown_fn()

    if provision["user_uid"] != 1:
        ended_at = datetime.now(timezone.utc)
        hours = math.ceil(
            max(0, (ended_at - provision["init_timestamp"]).total_seconds()) / 3600
            * provision["vps_unit"]
        )
        payload = {
            "uid": provision["user_uid"],
            "used_trial_hours": hours,
        }
        req = urllib.request.Request(
            f"{os.environ['BILLING_API_URL'].rstrip('/')}/internal/trial-usage",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                pass
        except Exception as e:
            print(f"VPS billing usage report failed for uid={provision['user_uid']}: {type(e).__name__}: {e}", flush=True)

    return result


def wrap_vps_teardown(teardown_fn, provision):
    return partial(_teardown_vps, teardown_fn, provision)


def task_teardown_vps_node(provider, **kwargs):
    if provider == "selfhost":
        return task_teardown_selfhost_node(**kwargs)
    elif provider == "gce":
        return task_teardown_gce_node(**kwargs)
    else:
        raise NotImplementedError(f"Unsupported VPS provider: {provider}")


provision_tables_teardown_fn_table = dict(
    ProvisionBkt=task_teardown_s3_bucket,
    ProvisionVPS=task_teardown_vps_node,
    ProvisionProxy=task_teardown_mtls_proxy,
)


def _enqueue_delete(redis_queue, provision, preserve_bkt=False):
    jobs = {}
    deps = []
    for tab in provision_tables:
        rid = provision.get(f"{tab}_rid")
        if rid is None or (tab == "ProvisionBkt" and preserve_bkt):
            continue

        teardown_fn = partial(provision_tables_teardown_fn_table[tab], **(provision.get(f"{tab}_result") or {}))
        if tab == "ProvisionVPS":
            teardown_fn = wrap_vps_teardown(teardown_fn, provision)

        job = soft_delete_provision_records(redis_queue, tab, rid, teardown_fn)
        jobs[tab] = job.id
        deps.append(job)

    for tab in reload_tables:
        hard_delete_provision_records(tab, provision["user_uid"], provision["provision_id"])

    job = soft_delete_provision_records(redis_queue, "Sandbox", provision["id"], None, deps)
    return job, jobs

################################################################################
# 2. those used by worker
################################################################################

def _active_users():
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(f'''
            SELECT DISTINCT def.user_uid
            FROM "Sandbox" def
            JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
            WHERE def.user_uid != 1
              AND def.status NOT IN {DEAD_SQL}
              AND vps.status NOT IN {DEAD_SQL}
        ''')
        return [row[0] for row in cur.fetchall()]


def _reconcile_user_vps(uid):

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    rows = provision_summary(uid, "Sandbox", provision_tables, result_src=provision_tables, limit=100)
    rows = [r for r in rows if r["status"] not in DEAD_STATUSES]
    rows = [r for r in rows if r.get("ProvisionVPS_status") not in DEAD_STATUSES]
    if not rows:
        return {"deleted": 0, "reason": "no_active_vps"}

    quota = _get_vps_quota(uid)

    running_units = sum(row["vps_unit"] for row in rows)
    now = datetime.now(timezone.utc)
    current_hours = sum(
        max(0, (now - row["init_timestamp"]).total_seconds()) / 3600 * row["vps_unit"]
        for row in rows
    )

    if int(quota["total_vps_units"]) <= 0:
        to_delete = rows
        reason = "billing_denied"
    else:
        over_trial = (
            quota.get("is_free_tier")
            and quota.get("remaining_trial_hours") is not None
            and current_hours >= quota["remaining_trial_hours"]
        )
        if over_trial:
            to_delete = rows
            reason = "trial_hours_exceeded"
        elif running_units > int(quota["total_vps_units"]):
            to_delete = []
            for row in rows:
                to_delete.append(row)
                running_units -= row["vps_unit"]
                if running_units <= int(quota["total_vps_units"]):
                    break
            reason = "vps_units_exceeded"
        else:
            return {"deleted": 0, "reason": "within_quota"}

    deleted = 0
    for row in to_delete:
        try:
            _enqueue_delete(redis_queue, row)
            deleted += 1
        except Exception as e:
            print(f"delete enqueue failed for {row['provision_id']}: {type(e).__name__}: {e}", flush=True)

    return {"deleted": deleted, "reason": reason}


def _billing_enforcer_repeat():
    _, queue = get_redis_connection(BILLING_QUEUE)
    results = []
    users = []

    try:
        users = _active_users()
    except Exception as e:
        print(f"VPS billing active_users query failed: {type(e).__name__}: {e}", flush=True)

    for uid in users:
        try:
            results.append({"uid": uid, **_reconcile_user_vps(uid)})
        except Exception as e:
            print(f"VPS billing reconcile failed for uid={uid}: {type(e).__name__}: {e}", flush=True)

    queue.enqueue_in(timedelta(seconds=POLL_SECONDS), _billing_enforcer_repeat, job_id=BILLING_JOB_ID)
    return results


def main():
    _, queue = get_redis_connection(BILLING_QUEUE)
    queue.enqueue(_billing_enforcer_repeat, job_id=BILLING_JOB_ID)
    print("VPS billing enforcer scheduler started", flush=True)
    os.execvp("rq", ["rq", "worker", BILLING_QUEUE, "--with-scheduler"])


if __name__ == "__main__":
    main()
