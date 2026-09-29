import os
import json
import base64
import secrets
import socket
import subprocess
import configparser
import urllib.error
import urllib.parse
import urllib.request
from functools import partial
from datetime import datetime, timezone, timedelta
from collections import defaultdict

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


db_url = os.getenv('DB_URL', 'postgresql://postgres:postgres@localhost:5432/backend_db')
MODEL_POOL_TASK_HOST = os.environ.get("MODEL_POOL_TASK_HOST", "tasks.model_pool")
MODEL_POOL_PORT = int(os.environ.get("MODEL_POOL_PORT", "8317"))
MODEL_POOL_MANAGEMENT_PASSWORD = os.environ.get("MODEL_POOL_MANAGEMENT_PASSWORD", "")
BILLING_API_URL = os.environ.get("BILLING_API_URL", "").rstrip("/")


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


def parse_spec_configs(path, tier):
    assert os.path.exists(path)
    config = configparser.ConfigParser()
    config.read(path)
    return dict(config[tier])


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


def new_uuid(prefix_nbytes):
    random_prefix = secrets.token_hex(prefix_nbytes)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{random_prefix}-{timestamp}"


def model_pool_tasks():
    return {
        item[4][0]
        for item in socket.getaddrinfo(
            MODEL_POOL_TASK_HOST,
            MODEL_POOL_PORT,
            family=socket.AF_INET,
            type=socket.SOCK_STREAM,
        )
    }


def _set_model_pool_key_registered(api_key, registered):
    success = True
    try:
        tasks = model_pool_tasks()
    except Exception as error:
        print(f"Failed to resolve model pool tasks: {error}")
        return False

    for task in tasks:
        try:
            if registered:
                url = f"http://{task}:{MODEL_POOL_PORT}/v0/management/api-keys"
                body = json.dumps({"old": api_key, "new": api_key}).encode()
                method = "PATCH"
            else:
                url = (
                    f"http://{task}:{MODEL_POOL_PORT}/v0/management/api-keys"
                    f"?value={urllib.parse.quote(api_key)}"
                )
                body = None
                method = "DELETE"
            request = urllib.request.Request(
                url,
                data=body,
                method=method,
                headers={
                    "X-Management-Key": MODEL_POOL_MANAGEMENT_PASSWORD,
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(request, timeout=10):
                pass
        except Exception as error:
            success = False
            action = "register" if registered else "delete"
            print(f"Failed to {action} model pool key on {task}: {error}")
    return success


def ensure_model_pool_key(user_uid, provision_id):
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            '''SELECT api_key FROM "ModelKeys"
                WHERE user_uid=%s AND provision_id=%s AND revoked_at IS NULL''',
            (user_uid, provision_id),
        )
        row = cur.fetchone()
        if row is not None:
            return row[0]

        request = urllib.request.Request(
            f"{BILLING_API_URL}/public/model-quota/{provision_id}"
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            quota = json.load(response)
        if quota["used_microdollars"] > quota["quota_microdollars"]:
            cur.execute(
                '''SELECT api_key FROM "ModelKeys"
                    WHERE user_uid=%s AND provision_id=%s
                    ORDER BY created_at DESC LIMIT 1''',
                (user_uid, provision_id),
            )
            row = cur.fetchone()
            if row is not None:
                return row[0]

            api_key = f"vk-{secrets.token_urlsafe(32)}"
            cur.execute(
                '''INSERT INTO "ModelKeys"
                    (user_uid, provision_id, api_key, revoked_at)
                    VALUES (%s, %s, %s, now())''',
                (user_uid, provision_id, api_key),
            )
            return api_key

        api_key = f"vk-{secrets.token_urlsafe(32)}"
        if not _set_model_pool_key_registered(api_key, True):
            raise RuntimeError("Failed to register model pool key")

        cur.execute(
            '''INSERT INTO "ModelKeys" (user_uid, provision_id, api_key)
                VALUES (%s, %s, %s)''',
            (user_uid, provision_id, api_key),
        )
    return api_key


def revoke_model_pool_keys(user_uid, provision_id):
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            '''UPDATE "ModelKeys" SET revoked_at=now()
                WHERE user_uid=%s AND provision_id=%s AND revoked_at IS NULL
                RETURNING api_key''',
            (user_uid, provision_id),
        )
        api_keys = [row[0] for row in cur.fetchall()]
    for api_key in api_keys:
        _set_model_pool_key_registered(api_key, False)


def cloud_init_inject(cloud_init, inject_files, inject_vars, EX):
    env_bootstrap_git_remote          = os.getenv('BOOTSTRAP_GIT_REMOTE')
    env_bootstrap_docker_user_name    = os.getenv('BOOTSTRAP_DOCKER_USER_NAME')
    env_bootstrap_docker_access_token = os.getenv('BOOTSTRAP_DOCKER_ACCESS_TOKEN')
    env_bootstrap_docker_registry     = os.getenv('BOOTSTRAP_DOCKER_REGISTRY')
    env_bootstrap_github_pat          = os.getenv('BOOTSTRAP_GITHUB_PAT')

    # stick with the pub domain so we don't need to worry about X-Forwarded-Host
    # see: https://github.com/apache/apisix/issues/12721
    env_gateway_domain = os.getenv('GATEWAY_DOMAIN')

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
max_queue_per_worker =  int(os.getenv('MAX_QUEUE_PER_WORKER', '1'))
max_provision_timeout = int(os.getenv('MAX_PROVISION_TIMEOUT', '600')) # 10 min
max_teardown_timeout = int(os.getenv('MAX_TEARDOWN_TIMEOUT', '30'))
max_broker_job_ttl =    int(os.getenv('BROKER_JOB_TTL', '86400')) # 1 day
redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379')


def get_redis_connection(name="default"):
    redis_conn = Redis.from_url(redis_url)
    redis_queue = Queue(name, connection=redis_conn, is_async=True)
    return redis_conn, redis_queue


def check_and_guard_workload(redis_conn, redis_queue):
    workers = Worker.all(connection=redis_conn)
    total_workers = len(workers)

    # Usually better to fail fast if the entire backend is down.
    if total_workers == 0:
        raise HTTPException(
            status_code=503,
            detail="No workers are currently available."
        )

    # We only accept new jobs if the total jobs (queued, not running)
    # doesn't exceed max_allowed_in_queue.
    max_allowed_in_queue = total_workers * max_queue_per_worker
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


def db_create_tables_if_not_exists(
    tables,
    extra_fields=None,
    no_result=False, # whether to store job result
    persistent=True, # whether table rows are soft-deleted rather than transient
    unique_provision_id=True,
    indexes=None
):
    if extra_fields is None:
        extra_fields = []
    if indexes is None:
        indexes = []
    custom_fields = [] if no_result else ['result JSONB']
    custom_fields += extra_fields
    fields_str = ',' + ','.join(custom_fields) if len(custom_fields) > 0 else ''
    provision_id_constraint = "UNIQUE" if unique_provision_id else ""
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        for table in tables:
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS "{table}" (
                    id SERIAL PRIMARY KEY,
                    user_uid INTEGER NOT NULL,
                    provision_id TEXT NOT NULL {provision_id_constraint},
                    init_timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
                    last_timestamp TIMESTAMP WITH TIME ZONE,
                    status TEXT NOT NULL,
                    job_id TEXT
                    {fields_str}
                )
            """)
            cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_{table}_user_uid" ON "{table}" (user_uid)')
            if persistent:
                cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_{table}_active" ON "{table}" (user_uid)'
                    + " WHERE status != 'deleted'")
            for name, columns in indexes:
                cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_{table}_{name}" ON "{table}" ({columns})')
        conn.commit()
    print(f"Tables ensured: {', '.join(tables)}")


def db_add_provision_record(table, user_uid, provision_id, in_transaction=None):
    init_timestamp = datetime.now(timezone.utc)
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        if in_transaction:
            in_transaction(cur)
        cur.execute(
            f"""INSERT INTO "{table}"
                (user_uid, provision_id, init_timestamp, last_timestamp, status)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id""",
            (user_uid, provision_id, init_timestamp, None, "started")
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
        if allows_user is not None:
            where_clause += " AND user_uid=%s"
            where_values.append(allows_user)

        with psycopg.connect(db_url) as conn, conn.cursor() as cur:
            cur.execute(
                f'UPDATE "{table}" SET {set_string} WHERE {where_clause}',
                tuple(values + where_values)
            )
            return cur.rowcount
    except Exception as e:
        print(f"Failed to update {table}:{record_id}: {e}")
        return 0


def task_with_db_sync(prov_func_or_fields, artificial_fail):
    job = get_current_job()
    table, rid = job.meta.get('table'), job.meta.get('rid')
    db_update_field(table, rid, dict(job_id=job.id))

    job_vars = dict()
    if dep_job_ids := job.meta.get('dep_job_ids'):
        dep_jobs = Job.fetch_many(dep_job_ids, connection=job.connection)
        for dep_job in dep_jobs:
            dep_table = dep_job.meta.get('table')
            job_vars[dep_table] = dep_job.result

    if artificial_fail: raise RuntimeError("Artificial Failure")

    if isinstance(prov_func_or_fields, dict):
        rowcount = db_update_field(table, rid, prov_func_or_fields)
        if rowcount == 0:
            raise RuntimeError(f"Failed to update {table}:{rid}")

    elif callable(prov_func_or_fields):
        result = prov_func_or_fields(meta=job.meta, dep_result=job_vars)
        db_update_field(table, rid, dict(result=json.dumps(result)))
        return result

    else:
        raise NotImplementedError


def task_with_db_mark_success(job, connection, result, *args, **kwargs):
    table, rid = job.meta.get('table'), job.meta.get('rid')
    db_update_field(table, rid, dict(status='success'))


def db_release_claimed_bkts(bkt_rids, uid, claimed_by_provision_id):
    if not bkt_rids:
        return
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute('''
            UPDATE "ProvisionBkt"
            SET status = 'success', result = result - 'claimed_by_provision_id'
            WHERE id = ANY(%s)
              AND user_uid = %s
              AND status = 'claimed'
              AND result->>'claimed_by_provision_id' = %s
        ''', (bkt_rids, uid, claimed_by_provision_id))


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

    if isinstance(value, UserFacingError):
        job.meta['error_code'] = value.code
        job.meta['error_message'] = str(value)
        job.save_meta()

    error_trace = {
        "type": type.__name__,
        "message": str(value),
        "code": getattr(value, 'code', None),
        "traceback": "".join(traceback.format_exception(type, value, tb))
    }
    db_update_field(table, rid, dict(result=json.dumps(error_trace)))


def run_provision(redis_queue, table, user_uid, provision_id, prov_func_or_fields,
                  dep_jobs=None, artificial_fail=False, release_claimed_on_failure=None,
                  in_transaction=None):
    if dep_jobs is None:
        dep_jobs = []

    if provision_id is not None:
        rid = db_add_provision_record(table, user_uid, provision_id, in_transaction=in_transaction)
    else:
        rid = None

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
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl
    )

    if dep_jobs:
        enqueue_kwargs['depends_on'] = Dependency(
            jobs=dep_jobs,
            allow_failure=False # default, only execute if all dep_jobs succeed
        )

    return redis_queue.enqueue(
        partial(task_with_db_sync, prov_func_or_fields, artificial_fail),
        **enqueue_kwargs
    )


def run_bare_task(redis_queue, func, dep_jobs=None):
    if dep_jobs is None:
        dep_jobs = []

    enqueue_kwargs = dict(
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl,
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


def soft_delete_provision_records(redis_queue, table, rid, teardown_fn, dep_jobs=None, enqueue=True):
    if dep_jobs is None:
        dep_jobs = []

    # Avoid enqueueing another teardown while deletion is already in progress.
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            f"""UPDATE "{table}" SET status='deleting', last_timestamp=%s
                WHERE id=%s AND status NOT IN ('deleting', 'cleanup', 'deleted')""",
            (datetime.now(timezone.utc), rid)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=409, detail="deletion conflict.")
        conn.commit()

    job_kwargs = dict(
        meta=dict(
            table=table,
            rid=rid
        ),
        on_success=task_with_db_mark_teardown_status,
        on_failure=task_with_db_mark_teardown_status,
        timeout=max_teardown_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl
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
    job.save()
    return job


def hard_delete_provision_records(table, user_uid, provision_id):
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            f'''DELETE FROM "{table}"
                WHERE user_uid=%s AND provision_id=%s
                RETURNING id''',
            (user_uid, provision_id)
        )
        ids = [row[0] for row in cur.fetchall()]
        conn.commit()
        return ids


#######################
# Provision Interface
#######################
provision_tables = ['ProvisionVPS', 'ProvisionBkt', 'ProvisionProxy']


def provision_summary(user_uid, def_table, tables,
    result_src=None,
    provision_id=None,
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

    if provision_id:
        provision_id_filter = 'AND def.provision_id = %s'
        params = [user_uid, provision_id, limit, page * limit]
    else:
        provision_id_filter = ""
        params = [user_uid, limit, page * limit]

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

    with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        rows = cur.fetchall()

    return rows


def db_get_progress_addr(user_uid, provision_id):
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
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

    with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        return cur.fetchall()


def db_claim_orphan_bkt(user_uid: int, provision_id: str,
                        claimed_by_provision_id: str):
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
    with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, (claimed_by_provision_id, user_uid, provision_id))
        return cur.fetchone()


def claim_prebuilt_node(user_uid: int, name: str, vps_unit: int,
                        def_table: str, tables: list[str],
                        require_ready_magic_name: bool = False, in_transaction=None):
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
        SET user_uid = %s, name = %s, init_timestamp = %s
        WHERE id = (
            SELECT def.id
            FROM "{def_table}" def
            {joins}
            WHERE def.user_uid = 1
            {conditions}
            {magic_condition}
            AND def.vps_unit = %s
            ORDER BY def.init_timestamp ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        RETURNING *
    """
    try:
        with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
            if in_transaction:
                in_transaction(cur)
            cur.execute(query, [user_uid, name, datetime.now(timezone.utc), vps_unit])
            row = cur.fetchone()
            if not row:
                return None
            conn.commit()
            return row
    except UserFacingError:
        raise
    except Exception as e:
        print(f"claim_prebuilt_node failed: {e}")
        return None


def assign_available(provision_id, meta=None, dep_result=None):
    table = meta['table']

    query = f"""
        SELECT result FROM "{table}"
        WHERE provision_id = %s
    """

    with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, [provision_id])
        rows = cur.fetchall()

    if not rows:
        raise RuntimeError("No available instance to assign")
    return rows[0]['result']


#####################
# CA certificates
#####################
root_ca_url = os.getenv('ROOT_CA_URL', "https://localhost:9000")
root_ca_config = os.getenv('STEP_CONFIG', "/step/config/defaults.json")
bootstrap_file = os.getenv('BOOTSTRAP_FILE', "/root/.step/config/defaults.json")


def _certs_cli_get_fingerprint():
    with open(root_ca_config, 'r') as fh:
        j = json.load(fh)
    return j.get('fingerprint', 'N/A')


def certs_cli_bootstrap():
    fingerprint = _certs_cli_get_fingerprint()
    cmd = [
        "step", "ca", "bootstrap", "--force",
        "--ca-url", root_ca_url, "--fingerprint", fingerprint
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)


def certs_cli_gen_token(subject, alt_subject=None):
    cmd = [
        "step", "ca", "token", subject, "--force",
        "--password-file", "/step/secrets/password"
    ]
    if alt_subject:
        cmd += ["--san", alt_subject]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    token = result.stdout.strip()

    fingerprint = _certs_cli_get_fingerprint()
    return dict(
        token=token,
        root_ca_fingerprint=fingerprint,
        root_ca_url=root_ca_url
    )


########################
# short-lived JWT token
########################
import jwt as pyjwt
from jwt.exceptions import InvalidTokenError

jwt_secret_url = os.getenv('JWT_SECRET_URL')


def _get_jwt_secret():
    req = urllib.request.Request(jwt_secret_url)
    with urllib.request.urlopen(req, timeout=5) as response:
        secret = response.read().decode('utf-8')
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
max_rids_per_reload = int(os.getenv('MAX_RIDS_PER_RELOAD', '6'))
valid_reload_tables = {'Models', 'Connectors'}


def db_guard_free_or_user_connectors(table: str, rids: list, user_uid: int):
    if table not in valid_reload_tables:
        raise ValueError(f"Invalid reload table: {table}")
    if len(rids) > max_rids_per_reload:
        raise UserFacingError(
            "reload_too_many_targets",
            f"Reload target exceeds limit: {table}:{rids}"
        )
    if not rids:
        return []

    with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL('SELECT * FROM {} WHERE id = ANY(%s) AND (user_uid=%s OR user_uid=1)')
               .format(sql.Identifier(table)),
            (rids, user_uid)
        )
        rows = cur.fetchall()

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

    models = iter(db_guard_free_or_user_connectors(
        "Models",
        [agent["model_rid"] for agent in agents if agent.get("model_rid") is not None],
        uid,
    ))
    return [
        {
            **agent,
            "model": next(models) if agent.get("model_rid") is not None else None,
        }
        for agent in agents
    ]


def clear_unavailable_agent_model_rids(agents, user_uid):
    rids = [agent["model_rid"] for agent in agents if agent.get("model_rid") is not None]
    if not rids:
        return

    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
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
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            '''SELECT ref_rid FROM "SandboxReload"
                WHERE user_uid=%s AND provision_id=%s AND ref_table=%s AND profile_id=%s''',
            (user_uid, provision_id, table, profile_id)
        )
        return [row[0] for row in cur.fetchall()]


def db_get_any_live_sandbox_binding(user_uid, table):
    with psycopg.connect(db_url) as conn, conn.cursor(row_factory=dict_row) as cur:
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
                LIMIT 1'''
        ).format(sql.Identifier(table))
        cur.execute(query, (table, user_uid))
        return cur.fetchone()


def db_clear_sandbox_reload_refs(user_uid, provision_id, table, profile_id):
    if table not in valid_reload_tables:
        raise ValueError(f"Invalid reload table: {table}")
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        if profile_id is not None:
            cur.execute(
                '''DELETE FROM "SandboxReload"
                    WHERE user_uid=%s AND provision_id=%s AND ref_table=%s AND profile_id=%s''',
                (user_uid, provision_id, table, profile_id)
            )
            cur.execute(
                '''DELETE FROM "SandboxExclusiveKey"
                    WHERE user_uid=%s AND provision_id=%s AND ref_table=%s AND profile_id=%s''',
                (user_uid, provision_id, table, profile_id)
            )
        else:
            cur.execute(
                '''DELETE FROM "SandboxReload"
                    WHERE user_uid=%s AND provision_id=%s AND ref_table=%s''',
                (user_uid, provision_id, table)
            )
            cur.execute(
                '''DELETE FROM "SandboxExclusiveKey"
                    WHERE user_uid=%s AND provision_id=%s AND ref_table=%s''',
                (user_uid, provision_id, table)
            )
        return cur.rowcount


def db_clear_removed_profile_reload_refs(user_uid, provision_id, profile_ids):
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            '''DELETE FROM "SandboxReload"
                WHERE user_uid=%s AND provision_id=%s AND ref_table='Connectors'
                  AND NOT (profile_id = ANY(%s))''',
            (user_uid, provision_id, profile_ids)
        )
        cur.execute(
            '''DELETE FROM "SandboxExclusiveKey"
                WHERE user_uid=%s AND provision_id=%s AND ref_table='Connectors'
                  AND NOT (profile_id = ANY(%s))''',
            (user_uid, provision_id, profile_ids)
        )


def _sandbox_reload_ref_update(
    user_uid: int, provision_id: str, table: str, rows: list[dict], profile_id: str | None
):
    if table not in valid_reload_tables:
        raise ValueError(f"Invalid reload table: {table}")
    init_timestamp = datetime.now(timezone.utc)
    try:
        with psycopg.connect(db_url) as conn, conn.cursor() as cur:
            for row in rows:
                cur.execute(
                    '''INSERT INTO "SandboxReload"
                        (user_uid, provision_id, init_timestamp, last_timestamp, status, ref_table, ref_rid, profile_id)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)''',
                    (user_uid, provision_id, init_timestamp, None, "success", table, row['id'], profile_id)
                )
    except Exception:
        with psycopg.connect(db_url) as conn, conn.cursor() as cur:
            for row in rows:
                cur.execute(
                    '''DELETE FROM "SandboxExclusiveKey"
                        WHERE user_uid=%s AND provision_id=%s AND ref_table=%s AND ref_rid=%s AND profile_id=%s''',
                    (user_uid, provision_id, table, row['id'], profile_id)
                )
        raise


########################
# Relay function
########################
cookie_name = os.getenv("JWT_COOKIE_NAME", "JWT_Token")

def relay_sandbox_mgr_request(user_uid, dest_url, method, payload=None, restart=True):
    token = generate_jwt(user_uid, minutes=2)

    parsed_url = urllib.parse.urlparse(dest_url)
    host = parsed_url.netloc

    # Route internally to bypass Cloudflare WAF/Bot Protection. The gateway
    # service receives the request; the original Host selects the sandbox route.
    internal_url = f"http://gateway{parsed_url.path}"
    query_parts = [parsed_url.query] if parsed_url.query else []
    if method == 'DELETE':
        query_parts.append(f"restart={'true' if restart else 'false'}")
    if query_parts:
        internal_url += "?" + "&".join(query_parts)

    headers = {
        "Cookie": f"{cookie_name}={token}",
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
        with urllib.request.urlopen(req, timeout=60) as response:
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
            "Cookie": f"{cookie_name}={token}",
            "Host": sandbox_host,
        },
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.read(), response.headers.get("Content-Type")


def sandbox_scoped_exclusive_key(table: str, user_uid: int, provision_id: str, exclusive_key: str):
    """
    Connectors: User-scoped lock to prevent a single user's sandboxes from bot conflicts.
    Models: Provision-scoped lock to neutralize the constraint, allowing concurrent sharing.
    """
    if table == 'Connectors':
        return f"{user_uid}:{exclusive_key}"
    elif table == "Models":
        return f"{provision_id}:{exclusive_key}"
    else:
        raise NotImplementedError()


def guard_sandbox_exclusive_keys(user_uid, provision_id, profile_id, rows):
    lock_keys = [sandbox_scoped_exclusive_key(
        "Connectors", user_uid, provision_id, row["exclusive_key"]
    ) for row in rows]
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            '''SELECT 1 FROM "SandboxExclusiveKey"
                WHERE key = ANY(%s) AND (provision_id != %s OR profile_id != %s)
                LIMIT 1''',
            (lock_keys, provision_id, profile_id)
        )
        if cur.fetchone():
            raise UserFacingError(
                "reload_conflicting_binding",
                "Exclusive key is already used by another sandbox or profile."
            )


def db_claim_sandbox_exclusive_key(
    cur, user_uid, provision_id, ref_table, ref_rid, key, profile_id
):
    """Claim a key in the caller's transaction; accept the same profile on retry.

    This ensures that a given exclusive_key (like a bot token) can only be assigned
    to one active profile per user. This prevents a single user's Connectors/Bots
    from having conflicts (e.g. rate limits or connection drops) when the exact same token
    is used concurrently in multiple profiles or sandboxes. (Cross-user conflicts are out of scope).

    For Models, the caller neutralizes this user-level lock by passing a key formatted as
    `provision_id:exclusive_key`, allowing model APIs to be shared concurrently across their sandboxes.
    """
    init_timestamp = datetime.now(timezone.utc)
    cur.execute(
        '''INSERT INTO "SandboxExclusiveKey"
            (user_uid, provision_id, init_timestamp, status,
             ref_table, ref_rid, key, profile_id)
            VALUES (%s, %s, %s, 'success', %s, %s, %s, %s)
            ON CONFLICT (key) DO UPDATE
            SET ref_rid = EXCLUDED.ref_rid
            WHERE "SandboxExclusiveKey".user_uid = EXCLUDED.user_uid
              AND "SandboxExclusiveKey".provision_id = EXCLUDED.provision_id
              AND "SandboxExclusiveKey".profile_id = EXCLUDED.profile_id
            RETURNING id''',
        (user_uid, provision_id, init_timestamp, ref_table, ref_rid, key, profile_id),
    )
    # Reject discord123 for profile2 if profile1 claimed it
    # after this request passed the API's conflict check.
    row = cur.fetchone()
    if row is None:
        raise UserFacingError(
            "reload_conflicting_binding",
            "Exclusive key is already used by another sandbox or profile."
        )
    return row[0]


def sandbox_touch_disk_relay(user_uid: int, disk_name: str, proxy_job_id: str):
    job = get_current_job()
    proxy_job = Job.fetch(proxy_job_id, connection=job.connection)
    host = proxy_job.result['host']
    url = f"https://{host}/mgr/api/v1/disk/{disk_name}"

    try:
        return relay_sandbox_mgr_request(user_uid, url, 'POST')
    except Exception as e:
        return {"status": "ignored_error", "error": str(e)}


def db_get_sandbox_proxy_host(user_uid, provision_id):
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            '''SELECT result->>'host' FROM "ProvisionProxy"
                WHERE user_uid=%s AND provision_id=%s AND status='success' ''',
            (user_uid, provision_id),
        )
        return cur.fetchone()[0]


def sandbox_agents_reload_task(user_uid, provision_id, agents, host):
    # One request connects conn-A to profile-A; another deletes profile-A.
    # Share the connector worker's lock so deletion cannot run between
    # connecting conn-A in the manager and saving its database binding.
    with psycopg.connect(db_url, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT pg_advisory_lock(hashtextextended(%s, 0))",
            (f"connector-update:{user_uid}",),
        )
        return _sandbox_agents_reload_task(user_uid, provision_id, agents, host)


def _sandbox_agents_reload_task(user_uid, provision_id, agents, host):
    if host is None:
        # Initial model setup runs as a bare task after proxy provisioning.
        # Unlike run_provision(), run_bare_task() does not inject dependency
        # results through _vars["dep_result"], so resolve the proxy host here.
        host = db_get_sandbox_proxy_host(user_uid, provision_id)

    models = [agent["model"] for agent in agents if agent["model"] is not None]

    selfhost_models = [
        model for model in models
        if model.get("provider") == "highclaws" and model.get("user_uid") == 1
    ]
    if selfhost_models:
        api_key = ensure_model_pool_key(user_uid, provision_id)
        for model in selfhost_models:
            model["key"] = {"key": api_key}

    result = relay_sandbox_mgr_request(
        user_uid,
        f"https://{host}/mgr/api/v1/reload/agents",
        "PUT",
        {"agents": agents},
    )

    # Deleting a Hermes profile also removes its connector bindings.
    # Release its database tracking rows and exclusive IM locks so the
    # connectors can be assigned to another profile.
    db_clear_removed_profile_reload_refs(
        user_uid,
        provision_id,
        [agent["id"] for agent in agents],
    )

    if not selfhost_models:
        revoke_model_pool_keys(user_uid, provision_id)

    unique_rows = list({model["id"]: model for model in models}.values())
    # Model bindings are irrelevant to profiles, so profile_id is None:
    # (user_uid, provision_id, None, model_id).
    db_clear_sandbox_reload_refs(user_uid, provision_id, "Models", None)
    _sandbox_reload_ref_update(user_uid, provision_id, "Models", unique_rows, None)
    return result


def sandbox_reload_relay(uid, provision_id, profiles, host):
    with psycopg.connect(db_url, autocommit=True) as conn, conn.cursor() as cur:
        # Serialize this user's connector updates through reservation and application.
        # Closing this connection releases the session lock, including on failure.
        cur.execute(
            "SELECT pg_advisory_lock(hashtextextended(%s, 0))",
            (f"connector-update:{uid}",),
        )
        timestamp = datetime.now(timezone.utc)
        with conn.transaction():
            for profile in profiles:
                for row in profile["rows"]:
                    key = sandbox_scoped_exclusive_key(
                        "Connectors", uid, provision_id, row["exclusive_key"]
                    )
                    db_claim_sandbox_exclusive_key(
                        cur, uid, provision_id, "Connectors", row["id"], key,
                        profile["profile_id"],
                    )

        # Keep old bindings and both old/new keys if application fails or times out.
        result = relay_sandbox_mgr_request(
            uid, f"https://{host}/mgr/api/v1/reload/connectors", "POST", profiles
        )
        with conn.transaction():
            for profile in profiles:
                profile_id = profile["profile_id"]
                keys = [sandbox_scoped_exclusive_key(
                    "Connectors", uid, provision_id, row["exclusive_key"]
                ) for row in profile["rows"]]
                cur.execute(
                    '''DELETE FROM "SandboxExclusiveKey"
                        WHERE user_uid=%s AND provision_id=%s
                          AND ref_table='Connectors' AND profile_id=%s
                          AND NOT (key = ANY(%s))''',
                    (uid, provision_id, profile_id, keys),
                )
                cur.execute(
                    '''DELETE FROM "SandboxReload"
                        WHERE user_uid=%s AND provision_id=%s
                          AND ref_table='Connectors' AND profile_id=%s''',
                    (uid, provision_id, profile_id),
                )
                for row in profile["rows"]:
                    cur.execute(
                        '''INSERT INTO "SandboxReload"
                            (user_uid, provision_id, init_timestamp, status,
                             ref_table, ref_rid, profile_id)
                            VALUES (%s, %s, %s, 'success', 'Connectors', %s, %s)''',
                        (uid, provision_id, timestamp, row["id"], profile_id),
                    )
    return result


def sandbox_persona_prompt_relay(provision_id, items, host, **_vars):
    uid = _vars['meta']['user_uid']
    url = f"https://{host}/mgr/api/v1/prompt/persona"
    return relay_sandbox_mgr_request(uid, url, 'PUT', items)


def sandbox_timezone_relay(provision_id: str, timezone_str: str, host: str, **_vars):
    uid = _vars['meta']['user_uid']
    host = host or _vars['dep_result']['ProvisionProxy']['host']
    url = f"https://{host}/mgr/api/v1/reload/timezone"
    return relay_sandbox_mgr_request(uid, url, 'POST', {"timezone": timezone_str})


def sandbox_locale_relay(provision_id: str, locale_str: str, host: str, **_vars):
    uid = _vars['meta']['user_uid']
    host = host or _vars['dep_result']['ProvisionProxy']['host']
    url = f"https://{host}/mgr/api/v1/reload/locale"
    return relay_sandbox_mgr_request(uid, url, 'POST', {"locale": locale_str})
