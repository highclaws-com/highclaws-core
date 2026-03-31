import os
import json
import base64
import secrets
import subprocess
import configparser
from functools import partial
from datetime import datetime, timezone, timedelta

from fastapi import HTTPException
from redis import Redis
from rq import get_current_job
from rq import Queue, Worker
from rq.job import Job, Dependency
from rq.exceptions import NoSuchJobError

import psycopg
import traceback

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


def new_uuid(prefix_nbytes):
    random_prefix = secrets.token_hex(prefix_nbytes)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{random_prefix}-{timestamp}"


def cloud_init_inject(cloud_init, inject_files, inject_vars, V):
    bootstrap_git_remote = os.getenv('BOOTSTRAP_GIT_REMOTE')
    # stick with the pub domain so we don't need to worry about X-Forwarded-Host
    # see: https://github.com/apache/apisix/issues/12721
    sandbox_ca_domain = os.getenv('GATEWAY_DOMAIN')
    sandbox_ca_callbk_sni = os.getenv('SANDBOX_CA_CALLBK_SNI')
    sandbox_provision_api_callbk_prefix = os.getenv(
        'SANDBOX_PROVISION_API_CALLBK_PREFIX'
    )
    for file_dst, inject_src_file_path in inject_files:
        with open(inject_src_file_path, 'r') as inject_src_file:
            file_content = inject_src_file.read()
            # first, inject template variables
            for var_dst, src in inject_vars:
                val = eval(src)
                val = str(val) if val is not None else ""
                file_content = file_content.replace(var_dst, val)
            # then, encode source file to base64
            file_bytes = file_content.encode('utf-8')
            inject_b64 = base64.b64encode(file_bytes).decode()
        cloud_init = cloud_init.replace(file_dst, inject_b64)
    return cloud_init


#####################
# Redis Queue Utils
#####################
max_queue_per_worker =  int(os.getenv('MAX_QUEUE_PER_WORKER', '1'))
max_provision_timeout = int(os.getenv('MAX_PROVISION_TIMEOUT', '600')) # 10 min
max_broker_job_ttl =    int(os.getenv('BROKER_JOB_TTL', '86400')) # 1 day
redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379')


def get_redis_connection():
    redis_conn = Redis.from_url(redis_url)
    redis_queue = Queue('default', connection=redis_conn, is_async=True)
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
db_url = os.getenv('DB_URL', 'postgresql://postgres:postgres@localhost:5432/backend_db')


def db_create_tables_if_not_exists():
    tables = ['ProvisionVPS', 'ProvisionBkt', 'ProvisionProxy']
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        for table in tables:
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS "{table}" (
                    id SERIAL PRIMARY KEY,
                    user_uid INTEGER NOT NULL,
                    provision_id TEXT NOT NULL UNIQUE,
                    init_timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
                    last_timestamp TIMESTAMP WITH TIME ZONE,
                    status TEXT NOT NULL,
                    result JSONB,
                    job_id TEXT
                )
            """)
            cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_{table}_user_uid" ON "{table}" (user_uid)')
        conn.commit()
    print(f"Tables ensured: {', '.join(tables)}")


def db_add_provision_record(table, user_uid, provision_id):
    init_timestamp = datetime.now(timezone.utc)
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            f"""INSERT INTO "{table}"
                (user_uid, provision_id, init_timestamp, last_timestamp, status, result)
                VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
            (user_uid, provision_id, init_timestamp, None, "provisioning", None)
        )
        rid = cur.fetchone()[0] # Record ID
    return rid


def db_update_status(table, record_id, key, val):
    last_timestamp = datetime.now(timezone.utc)
    try:
        with psycopg.connect(db_url) as conn, conn.cursor() as cur:
            cur.execute(
                f'UPDATE "{table}" SET {key}=%s, last_timestamp=%s WHERE id=%s',
                (val, last_timestamp, record_id)
            )
    except Exception as e:
        print(f"Failed to update {table}:{record_id}: {e}")


def task_with_db_sync(prov_func, artificial_fail):
    job = get_current_job()
    table, rid = job.meta.get('table'), job.meta.get('rid')
    db_update_status(table, rid, 'job_id', job.id)

    job_vars = dict()
    if dep_job_ids := job.meta.get('dep_job_ids'):
        dep_jobs = Job.fetch_many(dep_job_ids, connection=job.connection)
        for dep_job in dep_jobs:
            if dep_job.result:
                job_vars.update(dep_job.result)

    if artificial_fail: raise RuntimeError("Artificial Failure")

    # Remove any keys from job_vars that are already bound.
    # Example:
    #   def my_task(tier, region="us-east", **job_vars): pass
    #   prov_func = partial(my_task, "sandbox_tier", region="eu-west")

    # 1. Remove bound keyword arguments (e.g., prov_func.keywords is {'region': 'eu-west'})
    if hasattr(prov_func, 'keywords') and prov_func.keywords:
        bound_kwargs = prov_func.keywords
        for k in bound_kwargs:
            job_vars.pop(k, None)

    # 2. Remove bound positional arguments (e.g., prov_func.args is ('sandbox_tier',))
    if hasattr(prov_func, 'func') and hasattr(prov_func, 'args'):
        import inspect
        sig = inspect.signature(prov_func.func)
        # bind_partial maps the raw values to their variable names: {'tier': 'sandbox_tier'}
        bound_args = sig.bind_partial(*prov_func.args).arguments
        for k in bound_args:
            job_vars.pop(k, None)

    meta_vars = job.meta
    result = prov_func(**meta_vars, **job_vars)

    db_update_status(table, rid, 'result', json.dumps(result))
    return result


def task_with_db_mark_success(job, connection, result, *args, **kwargs):
    table, rid = job.meta.get('table'), job.meta.get('rid')
    db_update_status(table, rid, 'status', 'success')


def task_with_db_mark_failure(job, connection, type, value, tb):
    table, rid = job.meta.get('table'), job.meta.get('rid')
    db_update_status(table, rid, 'status', 'failure')

    error_trace = {
        "type": type.__name__,
        "message": str(value),
        "traceback": "".join(traceback.format_exception(type, value, tb))
    }
    db_update_status(table, rid, 'result', json.dumps(error_trace))


def run_provision(redis_queue, table, user_uid, provision_id,
                  prov_func, dep_jobs=None, artificial_fail=False):
    if dep_jobs is None:
        dep_jobs = []

    # add record before actual provisioning to be able to track resources.
    rid = db_add_provision_record(table, user_uid, provision_id)

    enqueue_kwargs = dict(
        meta=dict(
            provision_id=provision_id,
            user_uid=user_uid,
            table=table,
            rid=rid,
            dep_job_ids=[job.id for job in dep_jobs]
        ),
        on_success=task_with_db_mark_success,
        on_failure=task_with_db_mark_failure,
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl
    )

    if dep_jobs:
        enqueue_kwargs['depends_on'] = Dependency(
            jobs=dep_jobs,
            allow_failure=False # default, only execute if both vps and bkt jobs succeed
        )

    return redis_queue.enqueue(
        partial(task_with_db_sync, prov_func, artificial_fail),
        **enqueue_kwargs
    )


###################
# database query
###################
def db_list_provisions(user_uid, limit=100):
    query = """
        SELECT
            bkt.provision_id,
            bkt.init_timestamp,
            bkt.status AS bkt_status, bkt.result AS bkt_result, bkt.job_id AS bkt_job_id,
            vps.status AS vps_status, vps.result AS vps_result, vps.job_id AS vps_job_id,
            proxy.status AS proxy_status, proxy.result AS proxy_result, proxy.job_id AS proxy_job_id
        FROM "ProvisionBkt" bkt
        LEFT JOIN "ProvisionVPS" vps ON bkt.provision_id = vps.provision_id
        LEFT JOIN "ProvisionProxy" proxy ON bkt.provision_id = proxy.provision_id
        WHERE bkt.user_uid = %s
        ORDER BY bkt.init_timestamp DESC LIMIT %s
    """

    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(query, [user_uid, limit])
        rows = cur.fetchall()

    return [{
        "provision_id": r[0],
        "init_timestamp": r[1].isoformat() if hasattr(r[1], 'isoformat') else r[1],
        "bkt_status": r[2],
        "bkt_result": r[3],
        "bkt_job_id": r[4],
        "vps_status": r[5],
        "vps_result": r[6],
        "vps_job_id": r[7],
        "proxy_status": r[8],
        "proxy_result": r[9],
        "proxy_job_id": r[10]
    } for r in rows]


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
import urllib.request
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
