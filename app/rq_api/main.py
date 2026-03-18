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
redis_conn = Redis.from_url(redis_url)
redis_queue = Queue('default', connection=redis_conn)


# add record before actual provisioning to be able to track resources.
def db_add_provision_record(table, user_uid, provider):
    start_timestamp = datetime.now(timezone.utc)
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            f"""INSERT INTO "{table}" (user_uid, start_timestamp, complete_timestamp, provider, status)
               VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
            (user_uid, start_timestamp, None, provider, "provisioning")
        )
        db_record_id = cur.fetchone()[0]
    return db_record_id


# update record status so we are able to recognize and potentially delete orphan resources.
def db_update_status(table, record_id, status):
    complete_timestamp = datetime.now(timezone.utc)
    try:
        with psycopg.connect(db_url) as conn, conn.cursor() as cur:
            cur.execute(
                f'UPDATE "{table}" SET status=%s, complete_timestamp=%s WHERE id=%s',
                (status, complete_timestamp, record_id)
            )
    except Exception as e:
        print(f"Failed to update {table}:{record_id}: {e}")


def task_provision_cloudinit(node_job_id, s3_job_id, user_id, tier):
    redis_conn = Redis.from_url(redis_url)

    node_job = Job.fetch(node_job_id, connection=redis_conn)
    s3_job = Job.fetch(s3_job_id, connection=redis_conn)

    if node_job.is_finished and s3_job.is_finished:
        # TODO: provisioning here

        cur.execute(
            """INSERT INTO "ProvisionEnv" (user_id, vps, storage, tier)
               VALUES (%s, %s, %s, %s)""",
            (user_id, json.dumps(node_job.result), json.dumps(s3_job.result), tier)
        )
    else:
        return {
            "status": "skipped",
            "reason": "one or more dependencies did not finish successfully"
        }


@app.post("/api/v1/sandbox/{tier}")
def sandbox_provision_start(tier: str, user_uid: int = Header(alias="X-User-Uid")):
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

    try:
        vps_db_id = db_add_provision_record("ProvisionVPS", user_uid, "gce")
        bucket_db_id = db_add_provision_record("ProvisionBucket", user_uid, "r2")
        env_id = db_add_provision_record("ProvisionEnv", user_uid, "VPS+S3Bucket")
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database connection or query failed: {e}")

    node_job = redis_queue.enqueue(
        task_provision_gce_node, tier,
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl,
        on_success=partial(db_update_status, 'ProvisionVPS', vps_db_id, 'success'),
        on_failure=partial(db_update_status, 'ProvisionVPS', vps_db_id, 'failure')
    )

    s3_job = redis_queue.enqueue(
        task_provision_s3_bucket, tier, provider='r2',
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl,
        on_success=partial(db_update_status, 'ProvisionBucket', bucket_db_id, 'success'),
        on_failure=partial(db_update_status, 'ProvisionBucket', bucket_db_id, 'failure')
    )

    cloudinit_job = redis_queue.enqueue(
        task_provision_cloudinit, node_job.id, s3_job.id, user_uid, tier,
        depends_on=Dependency(
            jobs=[node_job, s3_job],
            allow_failure=True # execute regardless if the jobs has any failures
        ),
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl,
        on_success=partial(db_update_status, 'ProvisionEnv', env_id, 'success'),
        on_failure=partial(db_update_status, 'ProvisionEnv', env_id, 'failure')
    )

    return {
        "node_job_id": node_job.id,
        "s3_job_id": s3_job.id,
        "cloudinit_job_id": cloudinit_job.id,
        "message": "Provisioning enqueued in RQ"
    }


@app.get("/api/v1/sandbox/{job_id}")
def sandbox_provision_check(job_id: str):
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
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
