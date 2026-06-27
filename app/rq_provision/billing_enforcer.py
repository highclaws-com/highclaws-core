import json
import math
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from functools import partial

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from task_utils import (
    provision_tables,
    reload_tables,
    provision_tables_teardown_fn_table,
    UserFacingError,
    check_and_guard_workload,
    db_url,
    get_redis_connection,
    hard_delete_provision_records,
    provision_summary,
    soft_delete_provision_records,
)


VPS_UNIT = 1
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
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return None
        raise


def require_vps_quota(uid):
    quota = _get_vps_quota(uid)
    if quota is None or int(quota["total_vps_units"]) <= 0:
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


def _guard_units(cur, uid, quota):
    cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (LOCK_CLASS, uid))
    if _active_units(cur, uid) + VPS_UNIT > int(quota["total_vps_units"]):
        raise UserFacingError("vps_quota_exceeded", "VPS quota exceeded")


def reserve_sandbox(uid, provision_id, table, custom_fields, quota):
    all_fields = {
        "user_uid": uid,
        "provision_id": provision_id,
        "init_timestamp": datetime.now(timezone.utc),
        "last_timestamp": None,
        "status": 'started',
        "vps_unit": VPS_UNIT,
        **custom_fields
    }

    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        _guard_units(cur, uid, quota)

        columns = sql.SQL(', ').join(map(sql.Identifier, all_fields.keys()))
        values = sql.SQL(', ').join(sql.Placeholder() * len(all_fields))
        query = sql.SQL('INSERT INTO {} ({}) VALUES ({}) RETURNING id').format(
            sql.Identifier(table), columns, values
        )

        cur.execute(query, list(all_fields.values()))
        return cur.fetchone()[0]


def claim_prebuilt_node(user_uid: int, name: str, def_table: str, tables: list[str],
                        require_ready_magic_name: bool = False, quota: dict = None):
    joins = "\n".join([
        f'JOIN "{tab}" ON def.provision_id = "{tab}".provision_id'
        for tab in tables
    ])
    conditions = "\n".join([
        f'AND "{tab}".status = \'success\''
        for tab in tables
    ])

    if require_ready_magic_name:
        magic_condition = "AND def.name = '__prebuilt__'"
    else:
        magic_condition = ""

    query = f"""
        UPDATE "{def_table}"
        SET user_uid = %s, name = %s, init_timestamp = %s, vps_unit = %s
        WHERE id = (
            SELECT def.id
            FROM "{def_table}" def
            {joins}
            WHERE def.user_uid = 1
            {conditions}
            {magic_condition}
            ORDER BY def.init_timestamp ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        RETURNING *
    """
    with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
        _guard_units(cur, user_uid, quota)
        cur.execute(query, [user_uid, name, datetime.now(timezone.utc), VPS_UNIT])
        row = cur.fetchone()
        if not row:
            return None
        conn.commit()
        return row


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

    if quota is None:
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
            enqueue_delete(redis_queue, row, provision_tables, provision_tables_teardown_fn_table, reload_tables)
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
