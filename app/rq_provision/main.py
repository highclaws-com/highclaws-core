import os
from functools import partial
from fastapi import FastAPI, HTTPException, Header
from rq.job import Job
from rq.exceptions import NoSuchJobError

from task_provision_gce import task_provision_gce_node, task_teardown_gce_node
from task_provision_s3 import task_provision_s3_bucket, task_teardown_s3_bucket
from task_utils import (
    db_create_tables_if_not_exists,
    check_and_guard_workload,
    get_redis_connection,
    run_provision
)

app = FastAPI()


@app.post("/api/v1/sandbox/{tier}")
def sandbox_provision_start(tier: str, uid: int = Header(alias="X-User-Uid")):
    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    bkt_job = run_provision(redis_queue, "ProvisionBkt", uid,
                            partial(task_provision_s3_bucket, tier, provider='r2'))
    vps_job = run_provision(redis_queue, "ProvisionVPS", uid,
                            partial(task_provision_gce_node, tier), [bkt_job])

    return {
        "vps_job_id": vps_job.id,
        "bkt_job_id": bkt_job.id,
        "message": "Provisioning enqueued in RQ"
    }


@app.get("/api/v1/sandbox/{job_id}")
def sandbox_provision_check(job_id: str):
    redis_conn, redis_queue = get_redis_connection()
    try:
        job = Job.fetch(job_id, connection=redis_conn)
    except NoSuchJobError:
        raise HTTPException(status_code=404, detail="Task not found")

    # we don't reveal job.result b/c they may be sensitive!
    return {
        "job_id": job.id,
        "progress": job.meta.get("progress", ""),
        "status": job.get_status(), # queued, started, finished, failed, etc.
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
