import os
import ssl
import json
import math
import time
import base64
import secrets
import subprocess
import configparser
import functools
import urllib.error
import urllib.parse
import urllib.request
from functools import partial
from collections.abc import Callable
from datetime import datetime, timezone, timedelta

from fastapi import HTTPException
from redis import Redis
from rq import get_current_job
from rq import Queue, Worker
from rq.job import Job, Dependency
from rq.exceptions import NoSuchJobError

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
import traceback


DB_URL = os.getenv('DB_URL', 'postgresql://postgres:postgres@localhost:5432/backend_db')
BILLING_API_URL = os.environ.get("BILLING_API_URL", "").rstrip("/")
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://prometheus:9090")


##############
# Shorthands
##############
def update_job_meta(key, val):
    job = get_current_job()
    if job:
        job.meta[key] = val
        job.save_meta()
    else:
        job = 'NoBroker'
    print(f'{job}.meta[{key}] = {val}')
    return job


def get_job_meta(job, key):
    return job.meta.get(key, None) if job else None


def read_spec_section(config, section):
    # "extends = other.section" copies other.section's fields, then this
    # section's own fields override them, e.g. a medium tier only states
    # vps_unit and required_memory on top of the low tier.
    fields = dict(config[section])
    if parent := fields.pop("extends", None):
        fields = {**read_spec_section(config, parent), **fields}
    return fields


def eval_spec_fields(fields):
    names = {}
    for key, value in fields.items():
        if value.startswith("="):
            names[key] = eval(value[1:], globals(), names)
            fields[key] = str(names[key])
    return fields


def parse_spec_configs(path, tier):
    assert os.path.exists(path)
    config = configparser.ConfigParser()
    config.read(path)
    return eval_spec_fields(read_spec_section(config, tier))


def get_all_s3_tiers(path, provider):
    config = configparser.ConfigParser()
    config.read(path)
    prefix = provider + "."
    tiers = [
        section.removeprefix(prefix)
        for section in config.sections()
        if section.startswith(prefix)
    ]
    if not tiers:
        raise RuntimeError(f"No tier configured for S3 provider {provider}")
    return tiers


# What a user gets per vps_unit of a tier.
VCPUS_PER_VPS_UNIT = 2
FREE_MEMORY_GIB_PER_VPS_UNIT = int(os.environ["FREE_MEMORY_GIB_PER_VPS_UNIT"])
STORAGE_GIB_PER_VPS_UNIT = int(os.environ["STORAGE_GIB_PER_VPS_UNIT"])
SYSTEM_RESERVED_DISK_GIB = int(os.environ["SYSTEM_RESERVED_DISK_GIB"])
JFS_BKUP_CACHE_SIZE_MB = int(os.environ["JFS_BKUP_CACHE_SIZE_MB"])
# A full backup is a bit bigger than the quota it came from (e.g. backup
# timestamp files), so restores accept tier storage + this margin.
RESTORE_SAFETY_MARGIN_GIB = 1


# Cached: the spec file does not change while the service runs.
@functools.cache
def get_public_vps_tiers(path, provider):
    # The tiers users may create, smallest first, e.g.
    # [{"tier": "sandbox_low_tier1", "units": 1, "vcpus": 2, "memory": 4}, ...]
    config = configparser.ConfigParser()
    config.read(path)
    prefix = provider + "."
    tiers = []
    for section in config.sections():
        if not section.startswith(prefix):
            continue
        fields = eval_spec_fields(read_spec_section(config, section))
        if fields.get("public") == "true":
            units = int(fields["vps_unit"])
            tiers.append({
                "tier": section.removeprefix(prefix),
                "units": units,
                "vcpus": VCPUS_PER_VPS_UNIT * units,
                "memory": FREE_MEMORY_GIB_PER_VPS_UNIT * units,
                "storage": STORAGE_GIB_PER_VPS_UNIT * units,
                "restore_safety_margin": RESTORE_SAFETY_MARGIN_GIB,
            })
    return sorted(tiers, key=lambda tier: tier["units"])


def new_uuid(prefix_nbytes):
    random_prefix = secrets.token_hex(prefix_nbytes)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{random_prefix}-{timestamp}"


def sync_model_pool_keys():
    request = urllib.request.Request(
        f"{BILLING_API_URL}/internal/model-keys/sync",
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10):
        pass


def ensure_model_pool_key(user_uid, provision_id):
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute(
            '''SELECT api_key FROM "ModelKeys"
                WHERE user_uid=%s AND provision_id=%s AND revoked_at IS NULL''',
            (user_uid, provision_id),
        )
        row = cur.fetchone()
        if row is not None:
            return row[0]

        active_model_key = f"vk-{secrets.token_urlsafe(32)}"
        cur.execute(
            '''INSERT INTO "ModelKeys" (user_uid, provision_id, api_key)
                VALUES (%s, %s, %s)''',
            (user_uid, provision_id, active_model_key),
        )
    # The billing worker syncs keys periodically, but actively trigger
    # key sync now so the user's new key is immediately ready in the pool.
    sync_model_pool_keys()
    return active_model_key


def revoke_model_pool_keys(user_uid, provision_id):
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute(
            '''UPDATE "ModelKeys" SET revoked_at=now()
                WHERE user_uid=%s AND provision_id=%s AND revoked_at IS NULL''',
            (user_uid, provision_id),
        )


def cloud_init_inject(cloud_init, inject_files, inject_vars, EX):
    env_bootstrap_git_remote          = os.getenv('BOOTSTRAP_GIT_REMOTE')
    env_bootstrap_docker_user_name    = os.getenv('BOOTSTRAP_DOCKER_USER_NAME')
    env_bootstrap_docker_access_token = os.getenv('BOOTSTRAP_DOCKER_ACCESS_TOKEN')
    env_bootstrap_docker_registry     = os.getenv('BOOTSTRAP_DOCKER_REGISTRY')
    env_bootstrap_github_pat          = os.getenv('BOOTSTRAP_GITHUB_PAT')

    # stick with the pub domain so we don't need to worry about X-Forwarded-Host
    # see: https://github.com/apache/apisix/issues/12721
    env_gateway_domain = os.getenv('GATEWAY_DOMAIN')
    env_model_pool_domain = os.getenv('MODEL_POOL_DOMAIN')

    env_sandbox_ca_callbk_sni = os.getenv('SANDBOX_CA_CALLBK_SNI')
    env_sandbox_provision_api_callbk_prefix = os.getenv('SANDBOX_PROVISION_API_CALLBK_PREFIX')
    env_sandbox_init_disk_name = os.getenv('SANDBOX_INIT_DISK_NAME')

    temp_content = dict()
    for file_dst, inject_src_file_path in inject_files:
        with open(inject_src_file_path, 'r') as inject_src_file:
            file_content = inject_src_file.read()
            temp_content[file_dst] = file_content

    # We must explicitly pass a dictionary to exec() to capture local variables.
    # Otherwise, Python 3's exec() will modify locals() but those modifications
    # will not be reflected in actual local variables (like 'val').
    exec_locals = locals().copy()

    # ensure each inject_var "executes" only once
    for var_dst, src in inject_vars:
        exec_locals['val'] = None
        exec(src, globals(), exec_locals)
        val = exec_locals.get('val')
        val = str(val) if val is not None else ""
        for file_dst in temp_content.keys():
            temp_content[file_dst] = temp_content[file_dst].replace(var_dst, val)

    for file_dst in temp_content.keys():
        file_content = temp_content[file_dst]
        # encode source file to base64
        file_bytes = file_content.encode('utf-8')
        inject_b64 = base64.b64encode(file_bytes).decode()
        cloud_init = cloud_init.replace(file_dst, inject_b64)

    return cloud_init


#####################
# Redis Queue Utils
#####################
MAX_QUEUE_PER_WORKER =  int(os.getenv('MAX_QUEUE_PER_WORKER', '1'))
MAX_PROVISION_TIMEOUT = int(os.getenv('MAX_PROVISION_TIMEOUT', '600')) # 10 min
MAX_TEARDOWN_TIMEOUT = int(os.getenv('MAX_TEARDOWN_TIMEOUT', '30'))
MAX_BROKER_JOB_TTL =    int(os.getenv('BROKER_JOB_TTL', '86400')) # 1 day
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379')


def get_redis_queue(name):
    redis_conn = Redis.from_url(REDIS_URL)
    return Queue(name, connection=redis_conn, is_async=True)


def check_and_guard_workload(redis_queue):
    workers = Worker.all(queue=redis_queue)
    total_workers = len(workers)

    # Usually better to fail fast if the entire backend is down.
    if total_workers == 0:
        raise HTTPException(
            status_code=503,
            detail="No workers are currently available."
        )

    # We only accept new jobs if the total jobs (queued, not running)
    # doesn't exceed max_allowed_in_queue.
    max_allowed_in_queue = total_workers * MAX_QUEUE_PER_WORKER
    current_queue_len = len(redis_queue)
    if current_queue_len >= max_allowed_in_queue:
        busy_workers = sum(1 for w in workers if w.get_state() == 'busy')
        raise HTTPException(
            status_code=503,
            detail=(
                "Service is at capacity." +
                f"{busy_workers} workers busy, {current_queue_len} in queue."
            )
        )


#####################
# Task with DB Sync
#####################
class UserFacingError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def db_create_provision_tables(
    tables,
    extra_fields=None,
    unique_provision_id=True,
    indexes=None,
    user_uid_index=True
):
    if extra_fields is None:
        extra_fields = []
    if indexes is None:
        indexes = []
    fields_str = ',' + ','.join(extra_fields) if extra_fields else ''
    provision_id_constraint = "UNIQUE" if unique_provision_id else ""
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        for table in tables:
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS "{table}" (
                    id SERIAL PRIMARY KEY,
                    user_uid INTEGER NOT NULL,
                    provision_id TEXT NOT NULL {provision_id_constraint},
                    init_timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
                    last_timestamp TIMESTAMP WITH TIME ZONE,
                    status TEXT NOT NULL,
                    job_id TEXT,
                    result JSONB
                    {fields_str}
                )
            """)
            # Skip when another index already starts with user_uid.
            if user_uid_index:
                cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_{table}_user_uid" ON "{table}" (user_uid)')
            for name, columns in indexes:
                cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_{table}_{name}" ON "{table}" ({columns})')
        conn.commit()
    print(f"Tables ensured: {', '.join(tables)}")


def db_add_provision_record(
    table, user_uid, provision_id, fields, in_transaction=None
):
    init_timestamp = datetime.now(timezone.utc)
    columns = ", ".join([
        "user_uid", "provision_id", "init_timestamp", "last_timestamp", "status",
        *fields.keys(),
    ])
    values = [
        user_uid, provision_id, init_timestamp, None, "started",
        *fields.values(),
    ]
    placeholders = ", ".join(["%s"] * len(values))
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        if in_transaction:
            in_transaction(cur)
        cur.execute(
            f"""INSERT INTO "{table}" ({columns}) VALUES ({placeholders})
                RETURNING id""",
            values
        )
        row = cur.fetchone()
        rid = row[0] if row else None # Record ID
    return rid


def db_update_field(table, record_id, set_dict, allows_user=None):
    last_timestamp = datetime.now(timezone.utc)
    try:
        set_clauses = [f"{k}=%s" for k in set_dict.keys()]
        set_clauses.append("last_timestamp=%s")
        set_string = ", ".join(set_clauses)

        values = list(set_dict.values())
        values.append(last_timestamp)

        where_clause = "id=%s"
        where_values = [record_id]
        # An older task may finish after deletion starts.
        # Prevent rebirth: do not change a deleting or deleted row back to success or failure.
        if set_dict.get("status") in ("success", "failure"):
            where_clause += " AND status NOT IN ('deleting', 'cleanup', 'deleted')"
        if allows_user is not None:
            where_clause += " AND user_uid=%s"
            where_values.append(allows_user)

        with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
            cur.execute(
                f'UPDATE "{table}" SET {set_string} WHERE {where_clause}',
                tuple(values + where_values)
            )
            return cur.rowcount
    except Exception as e:
        print(f"Failed to update {table}:{record_id}: {e}")
        return 0


def db_get_provision_status(provision_id):
    # Pairs with db_lock_provision_for_deletion: FOR UPDATE waits while a
    # deletion holds this row, so we then see its "deleting" status.
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute(
            '''SELECT status FROM "Sandbox"
                WHERE provision_id = %s FOR UPDATE''',
            (provision_id,)
        )
        return cur.fetchone()[0]


def task_with_db_sync(prov_func, artificial_fail):
    job = get_current_job()
    table, rid = job.meta.get('table'), job.meta.get('rid')
    # Deletion must see this job ID before provisioning starts.
    if db_update_field(table, rid, dict(job_id=job.id)) == 0:
        raise RuntimeError(f"Failed to record job ID for {table}:{rid}")

    job_vars = dict()
    if dep_job_ids := job.meta.get('dep_job_ids'):
        dep_jobs = Job.fetch_many(dep_job_ids, connection=job.connection)
        for dep_job in dep_jobs:
            dep_table = dep_job.meta.get('table')
            job_vars[dep_table] = dep_job.result

    if artificial_fail: raise RuntimeError("Artificial Failure")

    if prov_func is not None:
        status = db_get_provision_status(job.meta['provision_id'])
        if status in ('deleting', 'cleanup', 'deleted'):
            raise RuntimeError("Sandbox is being deleted")
        result = prov_func(meta=job.meta, dep_result=job_vars)
        db_update_field(table, rid, dict(result=json.dumps(result)))
        return result


def task_with_db_mark_success(job, connection, result, *args, **kwargs):
    table, rid = job.meta.get('table'), job.meta.get('rid')
    db_update_field(table, rid, dict(status='success'))


def record_user_facing_error(job, connection, type, value, tb):
    if isinstance(value, UserFacingError):
        job.meta['error_code'] = value.code
        job.meta['error_message'] = str(value)
        job.save_meta()


def task_with_db_mark_failure(job, connection, type, value, tb):
    table, rid, uid, provision_id = (
        job.meta.get('table'), job.meta.get('rid'),
        job.meta.get('user_uid'), job.meta.get('provision_id')
    )
    db_update_field(table, rid, dict(status='failure'))

    if release_claimed := job.meta.get('release_claimed_on_failure'):
        try:
            db_release_claimed_bkts(release_claimed, uid, provision_id)
        except Exception as e:
            print(f"Failed to release claimed resources {release_claimed}: {e}")

    record_user_facing_error(job, connection, type, value, tb)

    error_trace = {
        "type": type.__name__,
        "message": str(value),
        "code": getattr(value, 'code', None),
        "traceback": "".join(traceback.format_exception(type, value, tb))
    }
    db_update_field(table, rid, dict(result=json.dumps(error_trace)))


def run_provision(
    redis_queue,
    table,
    user_uid,
    provision_id,
    # A dict is written to the row right away by db_add_provision_record.
    # A function is run later by the job in task_with_db_sync, which writes
    # its result to the row.
    prov_func_or_fields,
    dep_jobs=None,
    artificial_fail=False,
    release_claimed_on_failure=None,
    in_transaction=None,
):
    if dep_jobs is None:
        dep_jobs = []

    rid = db_add_provision_record(
        table, user_uid, provision_id,
        prov_func_or_fields if isinstance(prov_func_or_fields, dict) else {},
        in_transaction=in_transaction,
    )

    job_meta = dict(
        provision_id=provision_id,
        user_uid=user_uid,
        table=table,
        rid=rid,
        dep_job_ids=[job.id for job in dep_jobs],
        release_claimed_on_failure=release_claimed_on_failure,
    )

    enqueue_kwargs = dict(
        meta=job_meta,
        on_success=task_with_db_mark_success,
        on_failure=task_with_db_mark_failure,
        job_timeout=MAX_PROVISION_TIMEOUT,
        result_ttl=MAX_BROKER_JOB_TTL,
        failure_ttl=MAX_BROKER_JOB_TTL
    )

    if dep_jobs:
        enqueue_kwargs['depends_on'] = Dependency(
            jobs=dep_jobs,
            allow_failure=False # default, only execute if all dep_jobs succeed
        )

    return redis_queue.enqueue(
        partial(
            task_with_db_sync,
            None if isinstance(prov_func_or_fields, dict) else prov_func_or_fields,
            artificial_fail,
        ),
        **enqueue_kwargs
    )


def run_bare_task(redis_queue, func, dep_jobs=None):
    if dep_jobs is None:
        dep_jobs = []

    enqueue_kwargs = dict(
        on_failure=record_user_facing_error,
        job_timeout=MAX_PROVISION_TIMEOUT,
        result_ttl=MAX_BROKER_JOB_TTL,
        failure_ttl=MAX_BROKER_JOB_TTL,
    )
    if dep_jobs:
        enqueue_kwargs['depends_on'] = Dependency(
            jobs=dep_jobs,
            allow_failure=False
        )

    return redis_queue.enqueue(func, **enqueue_kwargs)


def task_with_db_mark_teardown_status(job, connection, result, *args, **kwargs):
    table, rid = job.meta.get('table'), job.meta.get('rid')
    status = result.get('status', 'deleted') if isinstance(result, dict) else 'deleted'
    db_update_field(table, rid, dict(status=status))


def noob_teardown(**kwargs):
    return None


def soft_delete_provision_records(
    redis_queue, table, rid, teardown_fn, dep_jobs=None, enqueue=True,
):
    # Soft delete keeps the database row, marks it 'deleting', and schedules deletion.
    if dep_jobs is None:
        dep_jobs = []

    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        # Allow the user to retry deletion when the status is 'deleting'.
        cur.execute(
            f'''UPDATE "{table}" SET status='deleting', last_timestamp=%s
                WHERE id=%s AND status NOT IN ('cleanup', 'deleted')''',
            (datetime.now(timezone.utc), rid),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=409, detail="deletion conflict.")

    job_kwargs = dict(
        meta=dict(
            table=table,
            rid=rid
        ),
        on_success=task_with_db_mark_teardown_status,
        on_failure=task_with_db_mark_teardown_status,
        timeout=MAX_TEARDOWN_TIMEOUT,
        result_ttl=MAX_BROKER_JOB_TTL,
        failure_ttl=MAX_BROKER_JOB_TTL
    )

    if dep_jobs:
        job_kwargs['depends_on'] = Dependency(
            jobs=dep_jobs,
            allow_failure=True # allow failure, to avoid getting stuck in "deleting" state
        )

    fn = noob_teardown if teardown_fn is None else teardown_fn
    job = redis_queue.create_job(fn, **job_kwargs)
    if enqueue:
        return redis_queue.enqueue_job(job)
    else:
        # Save without queuing so another job can depend on it;
        # the caller enqueues it later.
        job.save()
        return job


def hard_delete_provision_records(cur, table, user_uid, provision_id):
    # Hard delete removes the database rows instead of changing their status to "deleted"
    cur.execute(
        f'''DELETE FROM "{table}" WHERE user_uid=%s AND provision_id=%s''',
        (user_uid, provision_id),
    )


#######################
# Provision Interface
#######################
provision_tables = ['ProvisionVPS', 'ProvisionBkt', 'ProvisionProxy']


def provision_summary(user_uid, def_table, tables,
    result_src=None,
    provision_id=None,
    name=None,
    limit=1, page=0,
    show_deleted="false",
    sort_field='created_at', sort_order=-1):

    status_cols = []
    for tab in tables:
        status_cols.append(f'"{tab}".id AS "{tab}_rid"')
        status_cols.append(f'"{tab}".status AS "{tab}_status"')
        status_cols.append(f'"{tab}".job_id AS "{tab}_job_id"')

    for tab in (result_src or []):
        status_cols.append(f'"{tab}".result AS "{tab}_result"')

    status = ",\n".join(status_cols)

    joins = "\n".join([
        f'LEFT JOIN "{tab}" ON def.provision_id = "{tab}".provision_id'
        for tab in tables
    ])

    provision_id_filter = ""
    params = [user_uid]
    if provision_id:
        provision_id_filter += ' AND def.provision_id = %s'
        params.append(provision_id)
    if name:
        provision_id_filter += ' AND def.name = %s'
        params.append(name)
    params += [limit, page * limit]

    if show_deleted == 'with_orphan' and "ProvisionBkt" in tables:
        deleted_filter = "AND (def.status != 'deleted' OR \"ProvisionBkt\".status != 'deleted')"
    elif str(show_deleted).lower() == 'false':
        deleted_filter = "AND def.status != 'deleted'"
    else:
        deleted_filter = ""

    sort_dir = "ASC" if sort_order == 1 else "DESC"
    if sort_field == 'name':
        order_by = f'def.name {sort_dir}'
    elif sort_field == 'status':
        order_by = f'def.status {sort_dir}'
    else: # created_at
        order_by = f'def.init_timestamp {sort_dir}'

    query = f"""
        SELECT
            def.*,
            {status},
            COUNT(*) OVER() AS total_count
        FROM "{def_table}" def
        {joins}
        WHERE def.user_uid = %s {provision_id_filter}
        {deleted_filter}
        ORDER BY {order_by} LIMIT %s OFFSET %s
    """

    with psycopg.connect(DB_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        rows = cur.fetchall()

    return rows


def db_lock_provision_for_deletion(cur, uid, provision_id, redis_conn):
    # Pairs with db_get_provision_status: this row lock makes a starting
    # job wait until we mark the sandbox deleting, so it stops before
    # creating anything. Refuse if a job is already creating resources.
    cur.execute(
        '''SELECT 1 FROM "Sandbox"
            WHERE provision_id = %s AND user_uid = %s FOR UPDATE''',
        (provision_id, uid)
    )
    res = provision_summary(
        uid, "Sandbox", provision_tables,
        result_src=provision_tables,
        provision_id=provision_id
    )
    if not res:
        raise HTTPException(status_code=500, detail=f"No such provision for user {uid}.")
    provision = res[0]
    job_ids = [
        provision[f'{tab}_job_id'] for tab in provision_tables
        if provision[f'{tab}_job_id']
    ]
    jobs = Job.fetch_many(job_ids, connection=redis_conn)
    if any(job and job.get_status() == 'started' for job in jobs):
        raise HTTPException(status_code=409, detail="Creation is still running; retry shortly.")
    return provision


def db_get_progress_addr(user_uid, provision_id):
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute('''
            SELECT CONCAT(
                result->'public_ips'->>0,
                ':',
                COALESCE(result->>'progress_port', '8912')
            )
            FROM "ProvisionVPS"
            WHERE user_uid = %s
              AND provision_id = %s
              AND status = 'success'
        ''', (user_uid, provision_id))
        row = cur.fetchone()
        return row[0] if row else None


def db_get_orphan_bkts(
    user_uid: int,
    limit: int = 5,
    provision_id: str | None = None,
    include_claimed: bool = False,
    page: int = 0
):
    statuses = ['success', 'claimed'] if include_claimed else ['success']
    query = """
        SELECT def.provision_id,
               def.name,
               bkt.id AS bkt_rid,
               bkt.status AS bkt_status,
               bkt.result AS bkt_result,
               COALESCE(def.last_timestamp, def.init_timestamp) AS created_at,
               COUNT(*) OVER() AS total_count
        FROM "Sandbox" def
        JOIN "ProvisionBkt" bkt ON def.provision_id = bkt.provision_id
        WHERE def.user_uid = %s
          AND def.status = 'deleted'
          AND bkt.status = ANY(%s)
    """
    params = [user_uid, statuses]
    if provision_id:
        query += " AND def.provision_id = %s"
        params.append(provision_id)

    query += " ORDER BY created_at DESC LIMIT %s OFFSET %s"
    params += [limit, page * limit]

    with psycopg.connect(DB_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        return cur.fetchall()


def db_user_owns_sandbox_node(user_uid, node_id):
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute(
            'SELECT 1 FROM "Sandbox" WHERE user_uid=%s AND node_id=%s',
            (user_uid, node_id),
        )
        return cur.fetchone() is not None


def db_claim_orphan_bkt(user_uid: int, provision_id: str,
                        claimed_by_provision_id: str,
                        guard_snapshot_size: Callable[[dict], None]):
    query = '''
        UPDATE "ProvisionBkt" bkt
        SET status = 'claimed', result = bkt.result ||
            jsonb_build_object('claimed_by_provision_id', %s::text)
        FROM "Sandbox" def
        WHERE def.provision_id = bkt.provision_id
          AND def.user_uid = %s
          AND def.provision_id = %s
          AND def.status = 'deleted'
          AND bkt.status = 'success'
        RETURNING bkt.id AS bkt_rid, bkt.result AS bkt_result
    '''
    with psycopg.connect(DB_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, (claimed_by_provision_id, user_uid, provision_id))
        res = cur.fetchone()
        if res:
            guard_snapshot_size(res['bkt_result'])
        return res


def db_release_claimed_bkts(bkt_rids, uid, claimed_by_provision_id):
    if not bkt_rids:
        return
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute('''
            UPDATE "ProvisionBkt"
            SET status = 'success', result = result - 'claimed_by_provision_id'
            WHERE id = ANY(%s)
              AND user_uid = %s
              AND status = 'claimed'
              AND result->>'claimed_by_provision_id' = %s
        ''', (bkt_rids, uid, claimed_by_provision_id))


#####################
# CA certificates
#####################
ROOT_CA_URL = os.getenv('ROOT_CA_URL', "https://localhost:9000")


def fetch_roots_pem():
    with urllib.request.urlopen(
        f"{ROOT_CA_URL}/roots.pem",
        context=ssl._create_unverified_context(),
        timeout=10,
    ) as response:
        return response.read()


def _fetch_root_ca_fingerprint():
    result = subprocess.run(
        ["step", "certificate", "fingerprint", "-"],
        input=fetch_roots_pem(), capture_output=True, check=True,
    )
    return result.stdout.decode().strip()


def certs_cli_bootstrap():
    cmd = [
        "step", "ca", "bootstrap", "--force",
        "--ca-url", ROOT_CA_URL, "--fingerprint", _fetch_root_ca_fingerprint()
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)


def certs_cli_gen_token(subject):
    cmd = [
        "step", "ca", "token", subject, "--force",
        "--password-file", "/dev/stdin"
    ]
    result = subprocess.run(
        cmd,
        input=os.environ["STEPCA_INIT_PASSWORD"],
        capture_output=True,
        text=True,
        check=True,
    )
    token = result.stdout.strip()

    return dict(
        token=token,
        root_ca_fingerprint=_fetch_root_ca_fingerprint(),
        root_ca_url=ROOT_CA_URL
    )


########################
# short-lived JWT token
########################
import jwt as pyjwt
from jwt.exceptions import InvalidTokenError

JWT_SECRET_URL = os.getenv('JWT_SECRET_URL')
JWT_SECRET_CACHE_SECONDS = 15
_jwt_secret_cache = (None, 0.0)


def _get_jwt_secret():
    global _jwt_secret_cache
    secret, fetched_at = _jwt_secret_cache
    if secret is None or time.monotonic() - fetched_at > JWT_SECRET_CACHE_SECONDS:
        req = urllib.request.Request(JWT_SECRET_URL)
        with urllib.request.urlopen(req, timeout=5) as response:
            secret = response.read().decode('utf-8')
        _jwt_secret_cache = (secret, time.monotonic())
    return secret


def generate_jwt(uid, minutes=10):
    secret = _get_jwt_secret()
    payload = dict(
        exp=datetime.now(tz=timezone.utc) + timedelta(minutes=minutes),
        uid=uid, iss="gateway-auth", role=("admin" if uid == 1 else "member")
    )
    return pyjwt.encode(payload, secret, algorithm="HS256")


########################
# Connectors
########################
MAX_RIDS_PER_RELOAD = int(os.getenv('MAX_RIDS_PER_RELOAD', '6'))
valid_reload_tables = {'Models', 'Connectors', 'Passwords'}


def db_guard_free_or_user_connectors(table: str, rids: list, user_uid: int):
    if table not in valid_reload_tables:
        raise ValueError(f"Invalid reload table: {table}")
    if len(rids) > MAX_RIDS_PER_RELOAD:
        raise UserFacingError(
            "reload_too_many_targets",
            f"Reload target exceeds limit: {table}:{rids}"
        )
    if not rids:
        return []

    with psycopg.connect(DB_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL('SELECT * FROM {} WHERE id = ANY(%s) AND (user_uid=%s OR user_uid=1)')
               .format(sql.Identifier(table)),
            (rids, user_uid)
        )
        rows = cur.fetchall()

    # One row per rid in request order, repeats kept for position pairing,
    # e.g. rids [7, 9, 7] -> rows [r7, r9, r7].
    row_map = {row['id']: row for row in rows}
    result = []
    for rid in rids:
        row = row_map.get(rid)
        if not row:
            raise UserFacingError(
                "reload_target_not_authorized",
                f"Reload target not authorized or not found: {table}:{rid}"
            )
        result.append(row)
    return result


def guard_and_resolve_agent_models(agents, uid):
    # An empty agent list means "the built-in default agent with no model".
    if not agents:
        return [{"id": "default", "display_name": None, "model_rid": None, "model": None}]

    # Only agents with a model_rid get a model, so next(models) is called only
    # for them, and zip(agents, models) would misalign. For example:
    #
    #   agents = [
    #       {"id": "default",    "model_rid": 7},
    #       {"id": "agent-1a2b", "model_rid": None},
    #       {"id": "agent-3c4d", "model_rid": 9},
    #   ]
    #   models = iter([
    #       {"id": 7, "provider": "openrouter", ...},
    #       {"id": 9, "provider": "highclaws", ...},
    #   ])
    #
    #   result = [
    #       {"id": "default",    "model_rid": 7,    "model": {"id": 7, ...}},
    #       {"id": "agent-1a2b", "model_rid": None, "model": None},
    #       {"id": "agent-3c4d", "model_rid": 9,    "model": {"id": 9, ...}},
    #   ]
    models = iter(db_guard_free_or_user_connectors(
        "Models",
        [agent["model_rid"] for agent in agents if agent.get("model_rid") is not None],
        uid,
    ))
    result = []
    for agent in agents:
        model = None
        if agent.get("model_rid") is not None:
            model = next(models).copy()
            # The admin's (uid 1) shared models allow only their own model_id.
            if agent.get("model_id") and model["user_uid"] != 1:
                model["model_id"] = agent["model_id"]
        result.append({**agent, "model": model})
    return result


def clear_unavailable_agent_model_rids(agents, user_uid):
    rids = [agent["model_rid"] for agent in agents if agent.get("model_rid") is not None]
    if not rids:
        return

    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute(
            'SELECT id FROM "Models" WHERE id = ANY(%s) AND (user_uid=%s OR user_uid=1)',
            (rids, user_uid),
        )
        available_rids = {row[0] for row in cur.fetchall()}

    for agent in agents:
        if agent.get("model_rid") not in available_rids:
            agent["model_rid"] = None


def db_get_sandbox_reload_ref_rids(user_uid, provision_id, table, profile_id):
    if table not in valid_reload_tables:
        raise ValueError(f"Invalid reload table: {table}")
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute(
            '''SELECT ref_rid FROM "SandboxReload"
                WHERE user_uid=%s AND provision_id=%s AND ref_table=%s AND profile_id=%s''',
            (user_uid, provision_id, table, profile_id)
        )
        return [row[0] for row in cur.fetchall()]


def db_get_any_live_sandbox_binding(user_uid, table):
    with psycopg.connect(DB_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        query = sql.SQL(
            '''SELECT
                    s.provision_id,
                    s.name AS sandbox_name,
                    proxy.result->>'host' AS host,
                    ARRAY_AGG(ref.name) OVER (
                        PARTITION BY s.provision_id
                    ) AS binding_names
                FROM "Sandbox" s
                JOIN "ProvisionProxy" proxy
                  ON proxy.provision_id = s.provision_id
                 AND proxy.status = 'success'
                JOIN "SandboxReload" sr
                  ON sr.provision_id = s.provision_id
                 AND sr.ref_table = %s
                 AND sr.status = 'success'
                JOIN {} ref ON ref.id = sr.ref_rid
                WHERE s.user_uid = %s
                  AND s.status = 'success'
                ORDER BY s.id DESC
                LIMIT 1'''
        ).format(sql.Identifier(table))
        cur.execute(query, (table, user_uid))
        return cur.fetchone()


def db_clear_removed_profile_reload_refs(user_uid, provision_id, profile_ids):
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute(
            '''DELETE FROM "SandboxReload"
                WHERE user_uid=%s AND provision_id=%s
                  AND ref_table IN ('Connectors', 'Passwords')
                  AND NOT (profile_id = ANY(%s))''',
            (user_uid, provision_id, profile_ids)
        )
        cur.execute(
            '''DELETE FROM "SandboxExclusiveKey"
                WHERE user_uid=%s AND provision_id=%s AND ref_table='Connectors'
                  AND NOT (profile_id = ANY(%s))''',
            (user_uid, provision_id, profile_ids)
        )


def _sandbox_reload_ref_clear_and_update(
    cur, user_uid: int, provision_id: str, table: str, rows: list[dict], profile_id: str | None
):
    if table not in valid_reload_tables:
        raise ValueError(f"Invalid reload table: {table}")
    # Depending on table:
    # - Connectors: deletes profile-A's connector records; other profiles' stay.
    # - Models: profile_id is None, so it deletes the sandbox's model records.
    # IS NOT DISTINCT FROM makes None match the stored NULL;
    # plain `profile_id = NULL` never matches in SQL.
    cur.execute(
        '''DELETE FROM "SandboxReload"
            WHERE user_uid=%s AND provision_id=%s AND ref_table=%s
              AND profile_id IS NOT DISTINCT FROM %s''',
        (user_uid, provision_id, table, profile_id),
    )
    init_timestamp = datetime.now(timezone.utc)
    for row in rows:
        cur.execute(
            '''INSERT INTO "SandboxReload"
                (user_uid, provision_id, init_timestamp, status,
                 ref_table, ref_rid, profile_id)
                VALUES (%s, %s, %s, 'success', %s, %s, %s)''',
            (user_uid, provision_id, init_timestamp, table, row["id"], profile_id),
        )


########################
# Relay function
########################
COOKIE_NAME = os.getenv("JWT_COOKIE_NAME", "JWT_Token")

def relay_sandbox_mgr_request(
    user_uid, dest_url, method, payload=None, timeout=60
):
    token = generate_jwt(user_uid, minutes=2)

    parsed_url = urllib.parse.urlparse(dest_url)
    host = parsed_url.netloc

    # Route internally to bypass Cloudflare WAF/Bot Protection. The gateway
    # service receives the request; the original Host selects the sandbox route.
    internal_url = f"http://gateway{parsed_url.path}"
    if parsed_url.query:
        internal_url += "?" + parsed_url.query

    headers = {
        "Cookie": f"{COOKIE_NAME}={token}",
        # APISIX matches this hostname against the per-sandbox route.
        "Host": host
    }

    data = None if payload is None else json.dumps(payload, default=str).encode('utf-8')
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(
        internal_url,
        data=data,
        headers=headers,
        method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            result_body = response.read().decode('utf-8')
            return json.loads(result_body) if result_body else {}
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f"""
            HTTPError {e.code} {e.reason} for {internal_url}
            (Host: {host}). Body: {error_body}
        """)
    except Exception as e:
        raise RuntimeError(f"Request to {internal_url} failed: {e}")


def relay_sandbox_metrics_request(user_uid, sandbox_host):
    token = generate_jwt(user_uid, minutes=2)
    req = urllib.request.Request(
        "http://gateway/node-metrics/metrics",
        headers={
            "Cookie": f"{COOKIE_NAME}={token}",
            "Host": sandbox_host,
        },
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.read(), response.headers.get("Content-Type")


def query_prometheus_range(query, minutes, samples, end):
    # Sandbox scrape interval in app/gateway/prometheus.yml; finest useful step.
    scrape_seconds = 15
    start = end - minutes * 60
    step = max(math.ceil((end - start) / samples), scrape_seconds)
    # Average the query sampled every scrape inside each step,
    # e.g. step 720s -> mean of 48 samples 15s apart.
    params = urllib.parse.urlencode({
        "query": f"avg_over_time(({query})[{step}s:{scrape_seconds}s])",
        "start": start,
        "end": end,
        "step": step,
    })
    with urllib.request.urlopen(
        f"{PROMETHEUS_URL}/api/v1/query_range?{params}",
        timeout=5,
    ) as response:
        result = json.loads(response.read().decode("utf-8"))["data"]["result"]
    if not result:
        return []
    return [
        {"timestamp": timestamp, "value": float(value)}
        for timestamp, value in result[0]["values"]
    ]


def query_sandbox_usage(node_id, minutes, samples):
    node_id_json = json.dumps(node_id)
    cpu_query = f'''
        100 * (1 - avg(
            rate(node_cpu_seconds_total{{sandbox={node_id_json},mode="idle"}}[1m])
        ))
    '''
    memory_query = f'''
        100 * (
            1 - node_memory_MemAvailable_bytes{{sandbox={node_id_json}}}
              / node_memory_MemTotal_bytes{{sandbox={node_id_json}}}
        )
    '''
    memory_used_query = f'''
        node_memory_MemTotal_bytes{{sandbox={node_id_json}}}
      - node_memory_MemAvailable_bytes{{sandbox={node_id_json}}}
    '''
    cpu_cores_query = f'''
        count(node_cpu_seconds_total{{sandbox={node_id_json},mode="idle"}})
    '''
    memory_total_query = f'''
        node_memory_MemTotal_bytes{{sandbox={node_id_json}}}
    '''

    end = int(time.time())
    cpu_cores = query_prometheus_range(cpu_cores_query, minutes, samples, end)
    memory_total = query_prometheus_range(memory_total_query, minutes, samples, end)
    return {
        "cpu_percent": query_prometheus_range(
            cpu_query,
            minutes,
            samples,
            end,
        ),
        "memory_percent": query_prometheus_range(
            memory_query,
            minutes,
            samples,
            end,
        ),
        "memory_used_bytes": query_prometheus_range(
            memory_used_query,
            minutes,
            samples,
            end,
        ),
        "cpu_cores": cpu_cores[-1]["value"] if cpu_cores else None,
        "memory_total_bytes": memory_total[-1]["value"] if memory_total else None,
    }


def sandbox_scoped_exclusive_key(table: str, user_uid: int, provision_id: str, exclusive_key: str):
    """
    Connectors: User-scoped lock to prevent a single user's sandboxes from bot conflicts.
    """
    if table == 'Connectors':
        return f"{user_uid}:{exclusive_key}"
    else:
        raise NotImplementedError()


def db_claim_sandbox_exclusive_key(
    cur, user_uid, provision_id, ref_table, ref_rid, key, profile_id
):
    """Claim a key in the caller's transaction after the requested profiles were reset.

    This ensures that a given exclusive_key (like a bot token) can only be assigned
    to one active profile per user. This prevents a single user's Connectors/Bots
    from having conflicts (e.g. rate limits or connection drops) when the exact same token
    is used concurrently in multiple profiles or sandboxes. (Cross-user conflicts are out of scope).
    """
    init_timestamp = datetime.now(timezone.utc)
    cur.execute(
        '''INSERT INTO "SandboxExclusiveKey"
            (user_uid, provision_id, init_timestamp, status,
             ref_table, ref_rid, key, profile_id)
            VALUES (%s, %s, %s, 'success', %s, %s, %s, %s)
            ON CONFLICT (key) DO NOTHING
            RETURNING id''',
        (user_uid, provision_id, init_timestamp, ref_table, ref_rid, key, profile_id),
    )
    # Reject discord123 for profile2 if profile1 already holds it,
    # including when both profiles request it in this transaction.
    row = cur.fetchone()
    if row is None:
        raise UserFacingError(
            "reload_conflicting_binding",
            "Exclusive key is already used by another sandbox or profile."
        )
    return row[0]


def lock_connector_updates(cur, uid):
    cur.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (f"connector-update:{uid}",),
    )


def sandbox_agents_reload_relay(user_uid, provision_id, agents, host):
    # One request connects conn-A to profile-A; another deletes profile-A.
    # Share the connector worker's lock so deletion cannot run between
    # connecting conn-A in the manager and saving its database binding.
    # Session-level pg_advisory_lock is incompatible with PgBouncer transaction pooling.
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        lock_connector_updates(cur, user_uid)
        return _sandbox_agents_reload_relay(user_uid, provision_id, agents, host)


def _sandbox_agents_reload_relay(user_uid, provision_id, agents, host):
    models = [agent["model"] for agent in agents if agent["model"] is not None]

    pooled_models = [
        model for model in models
        if model.get("provider") == "highclaws" and model.get("user_uid") == 1
    ]
    if pooled_models:
        api_key = ensure_model_pool_key(user_uid, provision_id)
        for model in pooled_models:
            model["key"] = {"key": api_key}

    result = relay_sandbox_mgr_request(
        user_uid,
        f"https://{host}/mgr/api/v1/reload/agents",
        "PUT",
        {"agents": agents},
    )

    if not pooled_models:
        # Revoke only after relay_sandbox_mgr_request() succeeds.
        # Retain the key on failure because the sandbox might still be using
        # its previous configuration.
        revoke_model_pool_keys(user_uid, provision_id)

    # Deleting a Hermes profile also removes its connector bindings.
    # Release its database tracking rows and exclusive IM locks so the
    # connectors can be assigned to another profile.
    db_clear_removed_profile_reload_refs(
        user_uid,
        provision_id,
        [agent["id"] for agent in agents],
    )

    unique_rows = list({model["id"]: model for model in models}.values())
    # Model bindings are irrelevant to profiles, so profile_id is None:
    # (user_uid, provision_id, None, model_id).
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        _sandbox_reload_ref_clear_and_update(
            cur, user_uid, provision_id, "Models", unique_rows, None
        )
    return result


def lock_and_check_sandbox_before_claiming_connector_keys(cur, uid, provision_id):
    # The check looks at the sandbox state so we avoid operating on deleting/deleted ones.
    # The lock ensures only one connector task or sandbox deletion reads the state
    # at a time, so deletion cannot change the state during the connector changes.
    # PostgreSQL releases the lock when the transaction in
    # sandbox_connectors_reload_relay ends.
    lock_connector_updates(cur, uid)
    cur.execute(
        '''SELECT status FROM "Sandbox"
            WHERE user_uid=%s AND provision_id=%s''',
        (uid, provision_id),
    )
    sandbox = cur.fetchone()
    if sandbox is None or sandbox[0] in ('deleting', 'cleanup', 'deleted'):
        raise UserFacingError(
            "reload_target_not_authorized",
            "Sandbox is being deleted or already deleted.",
        )


def sandbox_connectors_reload_relay(uid, provision_id, profiles, host):
    with psycopg.connect(DB_URL, autocommit=True) as conn, conn.cursor() as cur:
        # One transaction: if the manager request fails or times out,
        # the reset, claims, and bindings all roll back to the old state.
        with conn.transaction():
            # Serialize this user's connector updates through reservation and application.
            # Session-level pg_advisory_lock is incompatible with PgBouncer transaction pooling.
            lock_and_check_sandbox_before_claiming_connector_keys(cur, uid, provision_id)
            # Reset: release every key of the requested profiles, then claim the new set.
            # Moving discord123 profile-A -> profile-B releases it from profile-A
            # and claims it for profile-B in this one transaction.
            cur.execute(
                '''DELETE FROM "SandboxExclusiveKey"
                    WHERE user_uid=%s AND provision_id=%s
                      AND ref_table='Connectors' AND profile_id = ANY(%s)''',
                (uid, provision_id, [profile["profile_id"] for profile in profiles]),
            )
            for profile in profiles:
                for row in profile["rows"]:
                    key = sandbox_scoped_exclusive_key(
                        "Connectors", uid, provision_id, row["exclusive_key"]
                    )
                    db_claim_sandbox_exclusive_key(
                        cur, uid, provision_id, "Connectors", row["id"], key,
                        profile["profile_id"],
                    )

            result = relay_sandbox_mgr_request(
                uid, f"https://{host}/mgr/api/v1/reload/connectors", "PUT", profiles
            )
            for profile in profiles:
                _sandbox_reload_ref_clear_and_update(
                    cur, uid, provision_id, "Connectors",
                    profile["rows"], profile["profile_id"]
                )
    return result


def sandbox_passwords_reload_relay(uid, provision_id, profiles, host):
    # Password managers are not exclusive: one 1Password token may serve many sandboxes,
    # so there is no SandboxExclusiveKey claim, only the binding rows.
    with psycopg.connect(DB_URL, autocommit=True) as conn, conn.cursor() as cur:
        with conn.transaction():
            lock_and_check_sandbox_before_claiming_connector_keys(cur, uid, provision_id)
            result = relay_sandbox_mgr_request(
                uid, f"https://{host}/mgr/api/v1/reload/passwords", "PUT", profiles
            )
            for profile in profiles:
                _sandbox_reload_ref_clear_and_update(
                    cur, uid, provision_id, "Passwords",
                    profile["rows"], profile["profile_id"]
                )
    return result


def sandbox_persona_prompt_relay(provision_id, items, host, **_vars):
    uid = _vars['meta']['user_uid']
    url = f"https://{host}/mgr/api/v1/prompt/persona"
    return relay_sandbox_mgr_request(uid, url, 'PUT', items)


def sandbox_timezone_relay(uid, provision_id, timezone_str, host, **_vars):
    url = f"https://{host}/mgr/api/v1/reload/timezone"
    return relay_sandbox_mgr_request(uid, url, 'POST', {"timezone": timezone_str})
