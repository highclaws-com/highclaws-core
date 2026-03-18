import os
from fastapi import FastAPI, HTTPException

from redis import Redis
from rq import Queue, Worker
from rq.job import Job
from rq.exceptions import NoSuchJobError
from rq.command import send_stop_job_command

from task_provision_gce import task_provision_gce_node, task_teardown_gce_node
from task_provision_s3 import task_provision_s3_bucket, task_teardown_s3_bucket

app = FastAPI()
max_queue_per_worker =  int(os.getenv('MAX_QUEUE_PER_WORKER', '1'))
max_provision_timeout = int(os.getenv('MAX_PROVISION_TIMEOUT', '600')) # 10 min
max_broker_job_ttl =    int(os.getenv('BROKER_JOB_TTL', '86400')) # 1 day
redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379')
redis_conn = Redis.from_url(redis_url)
redis_queue = Queue('default', connection=redis_conn)


@app.post("/api/v1/sandbox/{tier}")
def sandbox_provision_start(tier: str):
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

    node_job = redis_queue.enqueue(
        task_provision_gce_node, tier,
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl
    )

    s3_job = redis_queue.enqueue(
        task_provision_s3_bucket, tier,
        job_timeout=max_provision_timeout,
        result_ttl=max_broker_job_ttl,
        failure_ttl=max_broker_job_ttl
    )

    return {
        "node_job_id": node_job.id,
        "s3_job_id": s3_job.id,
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


@app.delete("/api/v1/sandbox/{data_center}/{node_name}")
def sandbox_provision_destroy(data_center: str, node_name: str):
    try:
        teardown_job = redis_queue.enqueue(
            task_teardown_gce_node, node_name, data_center,
            job_timeout=max_provision_timeout,
            result_ttl=max_broker_job_ttl,
            failure_ttl=max_broker_job_ttl
        )
        return {
            "code": "ok",
            "message": "successful"
        }

    except Exception as e:
        return {
            "code": "failed",
            "message": str(e)
        }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
