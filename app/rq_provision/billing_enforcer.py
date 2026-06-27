import math
import json
import urllib.request
import urllib.error
from contextlib import contextmanager
import json
import urllib.request
import urllib.error
from contextlib import contextmanager
"""VPS Billing Enforcer — periodic reconciliation loop.

Runs as a self-scheduling RQ job on the default worker queue.
No separate Docker service needed.

Usage:
    # Bootstrap the enforcer loop (one-time, e.g. from startup script):
    python billing_enforcer.py
"""
import os
import time
from datetime import timedelta, datetime, timezone

from fastapi import HTTPException

from task_utils import get_redis_connection, provision_summary, UserFacingError

provision_tables = ['ProvisionVPS', 'ProvisionBkt', 'ProvisionProxy']

import psycopg
from psycopg.rows import dict_row

POLL_SECONDS = int(os.getenv("VPS_BILLING_ENFORCER_POLL_SECONDS", "300"))
db_url = os.getenv('DB_URL', 'postgresql://postgres:postgres@localhost:5432/backend_db')
ACTIVE_VPS_EXCLUDED = ('deleted', 'deleting', 'failure')


def billing_request(path, method='GET', payload=None, user_uid=None):
    data = None if payload is None else json.dumps(payload, default=str).encode('utf-8')
    headers = {'Accept': 'application/json'}
    if data is not None:
        headers['Content-Type'] = 'application/json'
    if user_uid is not None:
        headers['X-User-Uid'] = str(user_uid)

    req = urllib.request.Request(
        f"{os.environ.get('BILLING_API_URL', 'http://billing:8000')}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        body = response.read().decode('utf-8')
        return json.loads(body) if body else {}


def billing_get_vps_quota(user_uid):
    try:
        return billing_request('/api/v1/quota/vps', user_uid=user_uid)
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', errors='replace')
        if e.code in (401, 402, 403, 404):
            return {
                'allowed': False,
                'reason': detail,
                'total_vps_units': 0,
                'is_free_tier': False,
            }
        raise RuntimeError(f"Billing quota request failed: HTTP {e.code}: {detail}")


def billing_report_trial_usage(user_uid, provision_id, started_at, ended_at):
    seconds = max(0, (ended_at - started_at).total_seconds())
    used_trial_hours = math.ceil(seconds / 3600) if seconds else 0
    return billing_request(
        '/internal/trial-usage',
        method='POST',
        payload={
            'uid': user_uid,
            'provision_id': provision_id,
            'started_at': started_at,
            'ended_at': ended_at,
            'used_trial_hours': used_trial_hours,
        },
    )


def db_get_active_vps_rows(user_uid):
    """Single query for all active VPS data for a user.
    Used by quota checks, reconciliation, and enforcer scheduling."""
    with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(f'''
            SELECT
                def.id AS sandbox_rid,
                def.user_uid,
                def.provision_id,
                def.init_timestamp,
                def.last_timestamp,
                def.status AS sandbox_status,
                def.vps_unit,
                vps.id AS vps_rid,
                vps.status AS vps_status,
                vps.result AS vps_result
            FROM "Sandbox" def
            LEFT JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
            WHERE def.user_uid = %s
              AND def.status NOT IN {ACTIVE_VPS_EXCLUDED}
              AND (vps.status IS NULL OR vps.status NOT IN {ACTIVE_VPS_EXCLUDED})
            ORDER BY def.init_timestamp DESC
        ''', (user_uid,))
        return cur.fetchall()



def db_reserve_sandbox(user_uid, provision_id, name, node_id, quota):
    """Atomically check quota and insert Sandbox row using xact lock."""
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute('SELECT pg_advisory_xact_lock(%s, %s)', (71001, user_uid))
        
        cur.execute(f'''
            SELECT COALESCE(SUM(def.vps_unit), 0)
            FROM "Sandbox" def
            LEFT JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
            WHERE def.user_uid = %s
              AND def.status NOT IN {ACTIVE_VPS_EXCLUDED}
              AND (vps.status IS NULL OR vps.status NOT IN {ACTIVE_VPS_EXCLUDED})
        ''', (user_uid,))
        active = cur.fetchone()[0]
        
        if active + 1 > int(quota['total_vps_units']):
            from task_utils import UserFacingError
            raise UserFacingError('vps_quota_exceeded', 'VPS quota exceeded')
            
        cur.execute('''
            INSERT INTO "Sandbox"
                (user_uid, provision_id, init_timestamp, last_timestamp, status, name, node_id, vps_unit)
            VALUES (%s, %s, %s, NULL, 'started', %s, %s, 1)
            RETURNING id
        ''', (user_uid, provision_id, datetime.now(timezone.utc), name, node_id))
        return cur.fetchone()[0]




def reconcile_user_vps(user_uid):
    from main import enqueue_provision_delete, check_and_guard_workload
    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    rows = db_get_active_vps_rows(user_uid)
    if not rows:
        return {"uid": user_uid, "deleted": [], "reason": "no_active_vps"}

    quota = billing_get_vps_quota(user_uid)

    over_trial = False
    if quota.get('is_free_tier') and quota.get('monthly_quota__trial_hours') is not None:
        now = datetime.now(timezone.utc)
        current_trial_hours = sum(max(0, (now - r['init_timestamp']).total_seconds()) / 3600 for r in rows)
        used = quota.get('used_trial_hours') or 0
        over_trial = used + current_trial_hours >= quota['monthly_quota__trial_hours']

    running_units = sum(row['vps_unit'] for row in rows)
    total_vps_units = int(quota.get('total_vps_units', 0))

    if not quota.get('allowed'):
        to_delete = rows
        reason = "billing_denied"
    elif over_trial:
        to_delete = rows
        reason = "trial_hours_exceeded"
    elif running_units > total_vps_units:
        to_delete = []
        for row in rows:
            to_delete.append(row)
            running_units -= row['vps_unit']
            if running_units <= total_vps_units:
                break
        reason = "vps_units_exceeded"
    else:
        return {"action": "ok", "reason": "within_quota", "units": running_units}

    deleted = []
    for row in to_delete:
        prov = provision_summary(user_uid, "Sandbox", provision_tables, result_src=provision_tables, provision_id=row['provision_id'])
        if prov:
            try:
                enqueue_provision_delete(redis_queue, prov[0])
                deleted.append(row['provision_id'])
            except Exception:
                pass

    return {"uid": user_uid, "deleted": deleted, "reason": reason}


def get_active_vps_user_uids():
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(f'''
            SELECT DISTINCT user_uid
            FROM "Sandbox"
            WHERE status NOT IN {ACTIVE_VPS_EXCLUDED}
              AND user_uid != 1
        ''')
        return [row[0] for row in cur.fetchall()]


def billing_enforcer_once():
    """Reconcile all active-VPS users, then re-schedule self."""
    results = []

    for user_uid in get_active_vps_user_uids():
        try:
            results.append(reconcile_user_vps(user_uid))
        except Exception as e:
            print(f"VPS billing reconcile failed for uid={user_uid}: {type(e).__name__}: {e}", flush=True)

    # Re-schedule
    _, redis_queue = get_redis_connection()
    redis_queue.enqueue_in(timedelta(seconds=POLL_SECONDS), billing_enforcer_once)
    return results


if __name__ == "__main__":
    # Bootstrap: enqueue the first run
    _, redis_queue = get_redis_connection()
    redis_queue.enqueue(billing_enforcer_once)
    print(f"VPS billing enforcer bootstrapped (poll every {POLL_SECONDS}s on default queue)", flush=True)
    
    # Replace process image entirely with rq worker to preserve signals
    os.execvp("rq", ["rq", "worker", "--with-scheduler", "default"])


def db_reserve_sandbox(user_uid, provision_id, name, node_id, quota):
    """Atomically check quota and insert Sandbox row using xact lock."""
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute('SELECT pg_advisory_xact_lock(%s, %s)', (71001, user_uid))
        
        cur.execute(f'''
            SELECT COALESCE(SUM(def.vps_unit), 0)
            FROM "Sandbox" def
            LEFT JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
            WHERE def.user_uid = %s
              AND def.status NOT IN {ACTIVE_VPS_EXCLUDED}
              AND (vps.status IS NULL OR vps.status NOT IN {ACTIVE_VPS_EXCLUDED})
        ''', (user_uid,))
        active = cur.fetchone()[0]
        
        if active + 1 > int(quota['total_vps_units']):
            from task_utils import UserFacingError
            raise UserFacingError('vps_quota_exceeded', 'VPS quota exceeded')
            
        cur.execute('''
            INSERT INTO "Sandbox"
                (user_uid, provision_id, init_timestamp, last_timestamp, status, name, node_id, vps_unit)
            VALUES (%s, %s, %s, NULL, 'started', %s, %s, 1)
            RETURNING id
        ''', (user_uid, provision_id, datetime.now(timezone.utc), name, node_id))
        return cur.fetchone()[0]
