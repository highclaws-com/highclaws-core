import os
from fastapi import FastAPI, HTTPException, Header

from redis import Redis
from rq import Queue, Worker
from rq.job import Job, Dependency
from rq.exceptions import NoSuchJobError

from task_provision_gce import task_provision_gce_node, task_teardown_gce_node
from task_provision_s3 import task_provision_s3_bucket, task_teardown_s3_bucket
from task_utils import db_create_tables_if_not_exists, task_wrap

app = FastAPI()

max_queue_per_worker =  int(os.getenv('MAX_QUEUE_PER_WORKER', '1'))
max_provision_timeout = int(os.getenv('MAX_PROVISION_TIMEOUT', '600')) # 10 min
max_broker_job_ttl =    int(os.getenv('BROKER_JOB_TTL', '86400')) # 1 day
redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379')


def get_redis_connection():
    redis_conn = Redis.from_url(redis_url)
    redis_queue = Queue('default', connection=redis_conn, is_async=True)
    return redis_conn, redis_queue


def task_provision_agent_env(vps_job_id, bkt_job_id):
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
def sandbox_provision_start(tier: str, uid: int = Header(alias="X-User-Uid")):
    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    try:
        bkt = task_wrap("ProvisionBkt", uid, task_provision_s3_bucket)
        vps = task_wrap("ProvisionVPS", uid, task_provision_gce_node)
        #env = task_wrap("ProvisionEnv", uid, task_provision_agent_env)
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

    bkt_job = redis_queue.enqueue(
        bkt.pop('task'), tier, provider='r2', **bkt,
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl
    )

    vps_job = redis_queue.enqueue(
        vps.pop('task'), tier=tier, **vps,
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl
    )

    #env_job = redis_queue.enqueue(
    #    env.pop('task'), vps_job.id, bkt_job.id, **env,
    #    depends_on=Dependency(
    #        jobs=[vps_job, bkt_job],
    #        allow_failure=False # default, only execute if both vps and bkt jobs succeed
    #    ),
    #    job_timeout=max_provision_timeout,
    #    result_ttl=max_broker_job_ttl,
    #    failure_ttl=max_broker_job_ttl
    #)

    return {
        "vps_job_id": vps_job.id,
        "bkt_job_id": bkt_job.id,
        #"env_job_id": env_job.id,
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
    parser.add_argument('--check', type=str, help='Check job status by job_id')
    args = parser.parse_args()

    db_create_tables_if_not_exists()

    if args.check:
        result = sandbox_provision_check(job_id=args.check)
        print(result)
    else:
        import uvicorn
        uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
