import json
import math
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from functools import partial

import psycopg
from psycopg.rows import dict_row

from task_utils import (
    UserFacingError,
    check_and_guard_workload,
    db_url,
    get_redis_connection,
    get_redis_queue,
    hard_delete_provision_records,
    provision_summary,
    soft_delete_provision_records,
)


VPS_UNIT = 1
BILLING_QUEUE = "billing_enforcer"
LOCK_CLASS = 71001
DEAD_STATUSES = ("deleted", "deleting", "failure")
DEAD_SQL = "('deleted', 'deleting', 'failure')"
POLL_SECONDS = int(os.getenv("VPS_BILLING_ENFORCER_POLL_SECONDS", "60"))


def _billing_request(path, method="GET", payload=None, uid=None):
    data = None if payload is None else json.dumps(payload, default=str).encode("utf-8")
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if uid is not None:
        headers["X-User-Uid"] = str(uid)

    req = urllib.request.Request(
        f"{os.environ['BILLING_API_URL'].rstrip('/')}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body) if body else {}


def get_vps_quota(uid):
    try:
        return _billing_request("/api/v1/quota/vps", uid=uid)
    except urllib.error.HTTPError as e:
        if e.code in (401, 402, 403, 404):
            return {
                "allowed": False,
                "total_vps_units": 0,
                "reason": e.read().decode("utf-8", errors="replace"),
            }
        raise


def require_vps_quota(uid):
    quota = get_vps_quota(uid)
    if not quota.get("allowed"):
        raise UserFacingError("vps_quota_denied", quota.get("reason", "No available VPS quota"))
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


def _guard_units(cur, uid, quota):
    cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (LOCK_CLASS, uid))
    if _active_units(cur, uid) + VPS_UNIT > int(quota["total_vps_units"]):
        raise UserFacingError("vps_quota_exceeded", "VPS quota exceeded")


def reserve_sandbox(uid, provision_id, name, node_id, quota):
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        _guard_units(cur, uid, quota)
        cur.execute('''
            INSERT INTO "Sandbox"
                (user_uid, provision_id, init_timestamp, last_timestamp, status, name, node_id, vps_unit)
            VALUES (%s, %s, %s, NULL, 'started', %s, %s, %s)
            RETURNING id
        ''', (uid, provision_id, datetime.now(timezone.utc), name, node_id, VPS_UNIT))
        return cur.fetchone()[0]


def claim_prebuilt_node(uid, name, require_ready_magic_name, quota):
    magic = "AND def.name = '__prebuilt__'" if require_ready_magic_name else ""
    with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
        _guard_units(cur, uid, quota)
        cur.execute(f'''
            UPDATE "Sandbox"
            SET user_uid = %s, name = %s, init_timestamp = %s, vps_unit = %s
            WHERE id = (
                SELECT def.id
                FROM "Sandbox" def
                JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
                JOIN "ProvisionBkt" bkt ON def.provision_id = bkt.provision_id
                WHERE def.user_uid = 1
                  AND vps.status = 'success'
                  AND bkt.status = 'success'
                  {magic}
                ORDER BY def.init_timestamp ASC
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            RETURNING *
        ''', (uid, name, datetime.now(timezone.utc), VPS_UNIT))
        return cur.fetchone()


def schedule_free_tier_reconcile(uid, quota):
    remaining = quota.get("remaining_trial_hours")
    if not quota.get("is_free_tier") or not remaining:
        return None

    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        active_units = _active_units(cur, uid) or VPS_UNIT

    _, queue = get_redis_queue(BILLING_QUEUE)
    return queue.enqueue_in(
        timedelta(hours=remaining / active_units),
        "billing_enforcer.reconcile_user_vps",
        uid,
    )


def _report_trial_usage(provision, ended_at):
    if provision["user_uid"] == 1:
        return None

    hours = math.ceil(
        max(0, (ended_at - provision["init_timestamp"]).total_seconds()) / 3600
        * provision["vps_unit"]
    )
    return _billing_request(
        "/internal/trial-usage",
        method="POST",
        payload={
            "uid": provision["user_uid"],
            "provision_id": provision["provision_id"],
            "started_at": provision["init_timestamp"],
            "ended_at": ended_at,
            "used_trial_hours": hours,
        },
    )


def _teardown_vps(teardown_fn, provision):
    result = teardown_fn()
    try:
        _report_trial_usage(provision, datetime.now(timezone.utc))
    except Exception as e:
        print(f"trial usage report failed: {type(e).__name__}: {e}", flush=True)
    return result


def enqueue_delete(redis_queue, provision, provision_tables, teardown_fns, reload_tables, preserve_bkt=False):
    jobs = {}
    deps = []
    for tab in provision_tables:
        rid = provision.get(f"{tab}_rid")
        if rid is None or (tab == "ProvisionBkt" and preserve_bkt):
            continue

        teardown_fn = partial(teardown_fns[tab], **(provision.get(f"{tab}_result") or {}))
        if tab == "ProvisionVPS":
            teardown_fn = partial(_teardown_vps, teardown_fn, provision)

        job = soft_delete_provision_records(redis_queue, tab, rid, teardown_fn)
        jobs[tab] = job.id
        deps.append(job)

    for tab in reload_tables:
        hard_delete_provision_records(tab, provision["user_uid"], provision["provision_id"])

    job = soft_delete_provision_records(redis_queue, "Sandbox", provision["id"], None, deps)
    return job, jobs


def active_users():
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


def reconcile_user_vps(uid):
    from main import provision_tables, provision_tables_teardown_fn_table, reload_tables

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    rows = provision_summary(uid, "Sandbox", provision_tables, result_src=provision_tables, limit=1000)
    rows = [r for r in rows if r["status"] not in DEAD_STATUSES]
    rows = [r for r in rows if r.get("ProvisionVPS_status") not in DEAD_STATUSES]
    if not rows:
        return {"deleted": 0, "reason": "no_active_vps"}

    quota = get_vps_quota(uid)
    running_units = sum(row["vps_unit"] for row in rows)
    now = datetime.now(timezone.utc)
    current_hours = sum(
        max(0, (now - row["init_timestamp"]).total_seconds()) / 3600 * row["vps_unit"]
        for row in rows
    )

    over_trial = (
        quota.get("is_free_tier")
        and quota.get("monthly_quota__trial_hours") is not None
        and (quota.get("used_trial_hours") or 0) + current_hours >= quota["monthly_quota__trial_hours"]
    )
    if not quota.get("allowed") or over_trial:
        to_delete = rows
        reason = "trial_hours_exceeded" if over_trial else "billing_denied"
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
            enqueue_delete(redis_queue, row, provision_tables, provision_tables_teardown_fn_table, reload_tables)
            deleted += 1
        except Exception as e:
            print(f"delete enqueue failed for {row['provision_id']}: {type(e).__name__}: {e}", flush=True)

    return {"deleted": deleted, "reason": reason}


def billing_enforcer_once():
    _, queue = get_redis_queue(BILLING_QUEUE)
    results = []

    for uid in active_users():
        try:
            results.append({"uid": uid, **reconcile_user_vps(uid)})
        except Exception as e:
            print(f"VPS billing reconcile failed for uid={uid}: {type(e).__name__}: {e}", flush=True)

    queue.enqueue_in(timedelta(seconds=POLL_SECONDS), billing_enforcer_once)
    return results


def main():
    _, queue = get_redis_queue(BILLING_QUEUE)
    queue.enqueue(billing_enforcer_once)
    print("VPS billing enforcer scheduler started", flush=True)
    os.execvp("rq", ["rq", "worker", BILLING_QUEUE, "--with-scheduler"])


if __name__ == "__main__":
    main()
