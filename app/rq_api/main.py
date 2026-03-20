import os
import json
from functools import partial
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Header
import psycopg

from redis import Redis
from rq import Queue, Worker
from rq.job import Job, Dependency
from rq.exceptions import NoSuchJobError

from task_provision_gce import task_provision_gce_node, task_teardown_gce_node
from task_provision_s3 import task_provision_s3_bucket, task_teardown_s3_bucket

app = FastAPI()

db_url = os.getenv('DB_URL', 'postgresql://postgres:postgres@localhost:5432/backend_db')

max_queue_per_worker =  int(os.getenv('MAX_QUEUE_PER_WORKER', '1'))
max_provision_timeout = int(os.getenv('MAX_PROVISION_TIMEOUT', '600')) # 10 min
max_broker_job_ttl =    int(os.getenv('BROKER_JOB_TTL', '86400')) # 1 day
redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379')


def get_redis_connection():
    redis_conn = Redis.from_url(redis_url)
    redis_queue = Queue('default', connection=redis_conn)
    return redis_conn, redis_queue


def db_create_tables_if_not_exists():
    tables = ['ProvisionVPS', 'ProvisionBkt', 'ProvisionEnv']
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        for table in tables:
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS "{table}" (
                    id SERIAL PRIMARY KEY,
                    user_uid INTEGER NOT NULL,
                    init_timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
                    last_timestamp TIMESTAMP WITH TIME ZONE,
                    task_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    params JSONB,
                    result JSONB
                )
            """)
        conn.commit()
    print(f"Tables ensured: {', '.join(tables)}")


def db_add_provision_record(table, user_uid, task_name):
    init_timestamp = datetime.now(timezone.utc)
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            f"""INSERT INTO "{table}"
                (user_uid, init_timestamp, last_timestamp, task_name, status, params, result)
                VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (user_uid, init_timestamp, None, task_name, "provisioning", None, None)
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


def task_wrap(table, user_uid, task_func, teardown_func):
    resources = dict()
    # add record before actual provisioning to be able to track resources.
    func = task_func.func if hasattr(task_func, "func") else task_func
    rid = db_add_provision_record(table, user_uid, func.__name__)

    def task_with_db_sync(**kwargs):
        db_update_status(table, rid, 'params', json.dumps(kwargs))
        result = task_func(**kwargs)
        db_update_status(table, rid, 'result', json.dumps(result))
        resources.update(result)

    def task_teardown():
        if resources:
            db_update_status(table, rid, 'status', 'failure_unfree')
            teardown_func(**resources)
        db_update_status(table, rid, 'status', 'failure')

    return dict(
        rid=rid, task=task_with_db_sync,
        on_success=partial(db_update_status, table, rid, 'status', 'success'),
        on_failure=task_teardown
    )


def task_provision_agent_env(user_id, vps_rid, bkt_rid, vps_job_id, bkt_job_id):
    redis_conn, redis_queue = get_redis_connection()
    vps_resource = Job.fetch(vps_job_id, connection=redis_conn).result
    bkt_resource = Job.fetch(bkt_job_id, connection=redis_conn).result
    print(vps_resource, bkt_resource)
    # TODO: mount zfs, etc.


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

@app.post("/api/v1/sandbox/{tier}")
def sandbox_provision_start(tier: str, user_uid: int = Header(alias="X-User-Uid")):
    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    try:
        uid = user_uid
        vps = task_wrap("ProvisionVPS", uid, task_provision_gce_node, task_teardown_gce_node)
        bkt = task_wrap("ProvisionBkt", uid, task_provision_s3_bucket, task_teardown_s3_bucket)
        env = task_wrap("ProvisionEnv", uid,
            partial(task_provision_agent_env, uid, vps['rid'], bkt['rid']),
            lambda x: (task_teardown_gce_node(**x), task_teardown_s3_bucket(**x))
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

    vps_job = redis_queue.enqueue(
        vps['task'], tier=tier,
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl,
        on_success=vps['on_success'],
        on_failure=vps['on_failure'],
    )

    bkt_job = redis_queue.enqueue(
        bkt['task'], tier, provider='r2',
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl,
        on_success=bkt['on_success'],
        on_failure=bkt['on_failure'],
    )

    env_job = redis_queue.enqueue(
        env['task'], vps_job.id, bkt_job.id,
        depends_on=Dependency(
            jobs=[vps_job, bkt_job],
            allow_failure=False # default, only execute if both vps and bkt jobs succeed
        ),
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl,
        on_success=env['on_success'],
        on_failure=env['on_failure'],
    )

    return {
        "vps_job_id": vps_job.id,
        "bkt_job_id": bkt_job.id,
        "env_job_id": env_job.id,
        "message": "Provisioning enqueued in RQ"
    }


@app.get("/api/v1/sandbox/{job_id}")
def sandbox_provision_check(job_id: str):
    redis_conn, redis_queue = get_redis_connection()
    try:
        job = Job.fetch(job_id, connection=redis_conn)
    except NoSuchJobError:
        raise HTTPException(status_code=404, detail="Task not found")

    return {
        "job_id": job.id,
        "progress": job.meta.get("progress", ""),
        "status": job.get_status(), # queued, started, finished, failed, etc.
        "result": job.result,       # Will be populated when finished
        "error": job.exc_info       # Exception traceback if failed
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--test-provision', action='store_true', help='Test sandbox provision')
    parser.add_argument('--check', type=str, help='Check job status by job_id')
    args = parser.parse_args()

    db_create_tables_if_not_exists()

    if args.test_provision:
        result = sandbox_provision_start(tier='sandbox_low_tier1', user_uid=1)
        print(result)
    elif args.check:
        result = sandbox_provision_check(job_id=args.check)
        print(result)
    else:
        import uvicorn
        uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
