import os
import secrets
from functools import partial

import urllib.request
from fastapi import FastAPI, HTTPException, Header, Cookie
import jwt as pyjwt
from jwt.exceptions import InvalidTokenError
from typing import Annotated

from rq.job import Job
from rq.exceptions import NoSuchJobError

from task_utils import (
    new_node_name,
    db_create_tables_if_not_exists,
    certs_cli_bootstrap,
    certs_cli_gen_token,
    check_and_guard_workload,
    get_redis_connection,
    run_provision
)
from task_provision_gce   import task_provision_gce_node, task_teardown_gce_node
from task_provision_s3    import task_provision_s3_bucket, task_teardown_s3_bucket

app = FastAPI()
jwt_cookie_name = os.getenv('JWT_COOKIE_NAME')
jwt_secret_url = os.getenv('JWT_SECRET_URL')


@app.post("/api/v1/sandbox/{tier}")
def sandbox_provision_start(tier: str, uid: int = Header(alias="X-User-Uid")):
    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    node_id = new_node_name(secrets.token_hex(8) + '.')

    bkt_job = run_provision(redis_queue, "ProvisionBkt", uid,
                            partial(task_provision_s3_bucket, tier, provider='r2'))
    vps_job = run_provision(redis_queue, "ProvisionVPS", uid,
                            partial(task_provision_gce_node, node_id, tier), [bkt_job])

    return {
        "node_id": node_id,
        "vps_job_id": vps_job.id,
        "bkt_job_id": bkt_job.id,
        "message": "Provisioning enqueued in RQ"
    }


@app.get("/api/v1/sandbox/{job_id}")
def sandbox_provision_check(job_id: str):
    redis_conn, _ = get_redis_connection()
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


@app.get("/api/v1/certs_token/{subject}")
@app.get("/api/v1/certs_token/{subject}/{alt_subject}")
async def get_certs_token(subject: str, alt_subject: str | None = None,
                          jwt_token: Annotated[str, Cookie(alias=jwt_cookie_name)]):
    # request JWT secret from jwt_secret_url (do not cache)
    try:
        req = urllib.request.Request(jwt_secret_url)
        with urllib.request.urlopen(req, timeout=5) as response:
            secret = response.read().decode('utf-8')
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch JWT secret: {e}")

    # verify and decode jwt_token
    try:
        payload = pyjwt.decode(
            jwt_token,
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", "iss"]},
        )
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"pyjwt: {e}")

    # provide certs token
    try:
        certs_token = certs_cli_gen_token(subject, alt_subject=alt_subject):
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"certs_cli: {e}")

    return dict(**certs_token)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', type=str, help='Check job status by job_id')
    args = parser.parse_args()

    db_create_tables_if_not_exists()
    certs_cli_bootstrap()

    if args.check:
        result = sandbox_provision_check(job_id=args.check)
        print(result)
    else:
        import uvicorn
        uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
