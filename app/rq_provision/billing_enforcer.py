import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import psycopg

from task_utils import (
    UserFacingError,
    check_and_guard_workload,
    db_get_orphan_bkts,
    db_url,
    get_redis_connection,
    provision_tables,
    provision_summary,
    relay_sandbox_mgr_request,
)


BILLING_QUEUE = "billing_enforcer"
BILLING_JOB_ID = "billing_enforcer"
LOCK_CLASS = 71001
DEAD_STATUSES = ("deleted", "deleting", "failure")
dead_status_sql = "(" + ", ".join(f"'{status}'" for status in DEAD_STATUSES) + ")"
POLL_SECONDS = int(os.getenv("VPS_BILLING_ENFORCER_POLL_SECONDS", "60"))
# Days an unentitled user's orphan bucket is kept before deletion.
ORPHAN_BKT_RETENTION_DAYS = int(os.getenv("ORPHAN_BKT_RETENTION_DAYS", "30"))
ACTIVE_SANDBOX_PAGE_SIZE = 100
BILLING_API_URL = os.environ["BILLING_API_URL"].rstrip("/")
BILLING_API_V1_URL = f"{BILLING_API_URL}/api/v1"


################################################################################
# 0. common functions
################################################################################
def _get_vps_quota(uid):
    req = urllib.request.Request(
        f"{BILLING_API_V1_URL}/quota/vps",
        headers={"Accept": "application/json", "X-User-Uid": str(uid)},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _free_trial_exhausted(uid):
    req = urllib.request.Request(
        f"{BILLING_API_V1_URL}/quota/vps/free-trial-usage",
        headers={"Accept": "application/json", "X-User-Uid": str(uid)},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        trial = json.loads(resp.read().decode("utf-8"))
    return bool(trial["trial_exhausted"])


def trial_heartbeat(uid):
    req = urllib.request.Request(
        f"{BILLING_API_URL}/internal/vps/trial-heartbeat/{uid}",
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
    if quota["total_vps_units"] <= 0 or _free_trial_exhausted(uid):
        raise UserFacingError("vps_quota_denied", "No available VPS quota")
    return quota


def _count_active_units_and_orphan_bkts(cur, uid):
    cur.execute(f'''
        SELECT
            (
                SELECT COALESCE(SUM(def.vps_unit), 0)
                FROM "Sandbox" def
                LEFT JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
                WHERE def.user_uid = %s
                  AND def.status NOT IN {dead_status_sql}
                  AND (vps.id IS NULL OR vps.status NOT IN {dead_status_sql})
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
    if quota is None: return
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
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        active_units, orphan_bkts = _count_active_units_and_orphan_bkts(cur, uid)
    return active_units + orphan_bkts >= quota["total_vps_units"]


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


def _record_latest_user_disk_activity(uid, overviews):
    last_disk_activity_at = None
    for overview in overviews:
        for disk in overview.get("disks", {}).get("disks", []):
            if not disk.get("last_accessed_at"):
                continue
            accessed_at = datetime.fromisoformat(
                str(disk["last_accessed_at"]).replace("Z", "+00:00")
            )
            if last_disk_activity_at is None or accessed_at > last_disk_activity_at:
                last_disk_activity_at = accessed_at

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


def _mark_sandboxes_ever_ready(uid, provision_ids):
    if not provision_ids:
        return

    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute('''
            UPDATE "Sandbox"
            SET ever_ready = TRUE
            WHERE user_uid = %s
              AND provision_id = ANY(%s)
              AND ever_ready = FALSE
        ''', (uid, provision_ids))


def _reconcile_user_vps(uid, rows):

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    if not rows:
        return {"deleted": 0, "reason": "no_active_vps"}

    if _free_trial_exhausted(uid):
        to_delete = rows
        reason = "trial_hours_exceeded"
    else:
        to_delete = []
        reason = "within_quota"

        quota = _get_vps_quota(uid)
        running_units = sum(row["vps_unit"] for row in rows)
        quota_units = quota['total_vps_units']
        print(
            f"checking VPS units: uid={uid}, running_units={running_units}, "
            f"quota_units={quota_units}",
            flush=True,
        )
        while running_units > quota_units:
            row = rows.pop(0)
            to_delete.append(row)
            running_units -= row["vps_unit"]
            reason = "vps_units_exceeded"

    deleted = 0
    from main import sandbox_provision_delete
    for row in to_delete:
        print(
            f"forcing sandbox deletion: uid={uid}, "
            f"provision_id={row['provision_id']}, reason={reason}",
            flush=True,
        )
        try:
            sandbox_provision_delete(
                row["provision_id"],
                preserve_bkt=True,
                uid=uid,
            )
            deleted += 1
        except Exception as e:
            print(f"delete enqueue failed for {row['provision_id']}: {type(e).__name__}: {e}", flush=True)

    return {"deleted": deleted, "reason": reason}


def _delete_unentitled_orphan_bkts():
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute('''
            SELECT DISTINCT def.user_uid
            FROM "Sandbox" def
            JOIN "ProvisionBkt" bkt ON def.provision_id = bkt.provision_id
            WHERE def.user_uid NOT IN (0, 1)
              AND def.status = 'deleted'
              AND bkt.status = 'success'
        ''')
        users = [row[0] for row in cur.fetchall()]

    from main import sandbox_orphan_bkt_delete
    for uid in users:
        try:
            if (
                _get_vps_quota(uid)["total_vps_units"] > 0
                and not _free_trial_exhausted(uid)
            ):
                continue
            for orphan in db_get_orphan_bkts(uid, limit=100):
                # created_at is when the sandbox was deleted (or last renamed).
                if orphan["created_at"] > datetime.now(timezone.utc) - timedelta(
                    days=ORPHAN_BKT_RETENTION_DAYS
                ):
                    continue
                print(
                    f"deleting orphan bucket of unentitled user: uid={uid}, "
                    f"provision_id={orphan['provision_id']}",
                    flush=True,
                )
                sandbox_orphan_bkt_delete(orphan["provision_id"], uid=uid)
        except Exception as e:
            print(f"orphan bucket cleanup failed for uid={uid}: {type(e).__name__}: {e}", flush=True)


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
                WHERE def.user_uid NOT IN (0, 1)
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
            print(
                f"Active sandbox query failed for uid={uid}: "
                f"{type(e).__name__}: {e}",
                flush=True,
            )
            continue

        last_disk_activity_at = None
        overviews = []
        ready_provision_ids = []
        for row in rows:
            try:
                overview = relay_sandbox_mgr_request(
                    uid,
                    f'https://{row["ProvisionProxy_result"]["host"]}/mgr/api/v1/overview',
                    "GET",
                )
                overviews.append(overview)
                ready_provision_ids.append(row["provision_id"])
            except Exception as e:
                print(
                    f'Sandbox overview fetch failed for uid={uid}, '
                    f'provision_id={row["provision_id"]}: '
                    f'{type(e).__name__}: {e}',
                    flush=True,
                )

        try:
            _mark_sandboxes_ever_ready(uid, ready_provision_ids)
        except Exception as e:
            print(
                f"Sandbox ready marker failed for uid={uid}: "
                f"{type(e).__name__}: {e}",
                flush=True,
            )

        try:
            last_disk_activity_at = _record_latest_user_disk_activity(uid, overviews)
        except Exception as e:
            print(
                f"Sandbox usage reconcile failed for uid={uid}: "
                f"{type(e).__name__}: {e}",
                flush=True,
            )

        try:
            trial_heartbeat(uid)
            results.append({
                "uid": uid,
                "last_disk_activity_at": (
                    last_disk_activity_at.isoformat()
                    if last_disk_activity_at else None
                ),
                **_reconcile_user_vps(uid, rows.copy()),
            })
        except Exception as e:
            print(f"VPS billing reconcile failed for uid={uid}: {type(e).__name__}: {e}", flush=True)

    try:
        _delete_unentitled_orphan_bkts()
    except Exception as e:
        print(f"orphan bucket cleanup query failed: {type(e).__name__}: {e}", flush=True)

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
