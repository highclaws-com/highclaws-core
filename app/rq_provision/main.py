import os
from functools import partial

from fastapi import FastAPI, HTTPException, Header, Cookie
from typing import Annotated

from rq.job import Job
from rq.exceptions import NoSuchJobError

from task_utils import (
    db_create_tables_if_not_exists,
    certs_cli_bootstrap,
    parse_spec_configs,
    new_uuid,
    certs_cli_gen_token,
    check_and_guard_workload,
    get_redis_connection,
    run_provision,
    generate_jwt,
)
from task_provision_gce   import task_provision_gce_node, task_teardown_gce_node
from task_provision_s3    import task_provision_s3_bucket, task_teardown_s3_bucket
from task_provision_proxy import task_provision_mtls_proxy, task_teardown_mtls_proxy

app = FastAPI()
jwt_cookie_name = os.getenv('JWT_COOKIE_NAME')
spec_cfg_path = os.getenv('SPEC_CONFIGS', "/cloud-init/specs.ini")


@app.post("/api/v1/job/{tier}")
def sandbox_provision_start(tier: str, uid: int = Header(alias="X-User-Uid")):
    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    provider_specs = parse_spec_configs(spec_cfg_path, "provider")
    vps_provider = provider_specs["vps"]
    s3_provider = provider_specs["s3"]

    node_id = new_uuid(8)
    provision_id = new_uuid(16)

    if vps_provider == "gce":
        task_provision_vps_node = task_provision_gce_node
    else:
        task_provision_vps_node = None # fall fast

    bkt_job = run_provision(redis_queue, "ProvisionBkt", uid, provision_id,
                            partial(task_provision_s3_bucket, tier, provider=s3_provider))
    vps_job = run_provision(redis_queue, "ProvisionVPS", uid, provision_id,
                            partial(task_provision_vps_node, node_id, tier), [bkt_job])
    proxy_job = run_provision(redis_queue, "ProvisionProxy", uid, provision_id,
                              task_provision_mtls_proxy, [vps_job])

    return {
        "provision_id": provision_id,
        "node_id": node_id,
        "vps_job_id": vps_job.id,
        "bkt_job_id": bkt_job.id,
        "proxy_job_id": proxy_job.id,
        "message": "Provisioning enqueued in RQ"
    }


@app.get("/api/v1/job/{job_id}")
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


@app.get("/api/v1/jwt_token")
def get_jwt_token(uid: int = Header(alias="X-User-Uid")):
    try:
        return dict(token=generate_jwt(uid))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"test_token: {e}")


@app.get("/api/v1/certs_token/{subject}")
@app.get("/api/v1/certs_token/{subject}/{alt_subject}")
def get_certs_token(subject: str,
                    jwt_token: Annotated[str, Cookie(alias=jwt_cookie_name)],
                    alt_subject: str | None = None):
    try:
        certs_token = certs_cli_gen_token(subject, alt_subject=alt_subject)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"certs_cli: {e}")

    return dict(**certs_token)


@app.post("/api/v1/ready")
def sandbox_ready(uid: int = Header(alias="X-User-Uid")):
    # Placeholder for sandbox readiness signal
    return {"message": "Sandbox marked as ready"}


if __name__ == "__main__":
    db_create_tables_if_not_exists()
    certs_cli_bootstrap()

    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
