import os
import json
import urllib.request
from functools import partial
from typing import Annotated, Literal

from fastapi import Body, FastAPI, HTTPException, Header, Query, Path
from fastapi.responses import Response
from pydantic import BaseModel, Field
import psycopg

from rq.job import Job
from rq.exceptions import NoSuchJobError

import billing_enforcer
import target_router
from task_utils import (
    db_create_provision_tables,
    db_release_claimed_bkts,
    db_update_field,
    certs_cli_bootstrap,
    parse_spec_configs,
    get_public_vps_tiers,
    STORAGE_GIB_PER_VPS_UNIT,
    RESTORE_SAFETY_MARGIN_GIB,
    new_uuid,
    generate_jwt,
    certs_cli_gen_token,
    check_and_guard_workload,
    get_redis_queue,
    run_provision,
    run_bare_task,
    provision_tables,
    provision_summary,
    soft_delete_provision_records,
    hard_delete_provision_records,
    db_lock_provision_for_deletion,
    lock_connector_updates,
    db_get_sandbox_reload_ref_rids,
    db_get_any_live_sandbox_binding,
    db_guard_free_or_user_connectors,
    guard_and_resolve_agent_models,
    clear_unavailable_agent_model_rids,
    UserFacingError,
    valid_reload_tables,
    sandbox_persona_prompt_relay,
    sandbox_timezone_relay,
    sandbox_connectors_reload_relay,
    sandbox_passwords_reload_relay,
    sandbox_agents_reload_relay,
    relay_sandbox_mgr_request,
    relay_sandbox_metrics_request,
    query_sandbox_usage,
    revoke_model_pool_keys,
    db_get_orphan_bkts,
    db_claim_orphan_bkt,
    db_get_progress_addr,
    db_user_owns_sandbox_node,
)
from task_provision_s3       import (
    task_provision_s3_bucket,
    task_attach_s3_bucket,
    task_teardown_s3_bucket,
    read_mummy_bkup_bytes,
    guard_snapshot_size,
)
from task_provision_gce      import task_provision_gce_node, task_teardown_gce_node
from task_provision_selfhost import (
    task_provision_selfhost_node,
    task_teardown_selfhost_node,
    restart_vm,
)
from task_provision_localhost import task_provision_localhost_node, task_teardown_localhost_node
from task_provision_proxy    import task_provision_mtls_proxy, task_teardown_mtls_proxy


app = FastAPI()
SPEC_CFG_PATH = os.getenv('SPEC_CONFIGS', "/cloud-init/specs.ini")


def task_teardown_vps_node(provider, **kwargs):
    if provider == "selfhost":
        return task_teardown_selfhost_node(**kwargs)
    elif provider == "gce":
        return task_teardown_gce_node(**kwargs)
    elif provider == "localhost":
        return task_teardown_localhost_node(**kwargs)
    else:
        raise NotImplementedError(f"Unsupported VPS provider: {provider}")


provision_tables_teardown_fn_table = dict(
    ProvisionBkt=task_teardown_s3_bucket,
    ProvisionVPS=task_teardown_vps_node,
    ProvisionProxy=task_teardown_mtls_proxy,
)

CONNECTORS_API_URL = os.getenv('CONNECTORS_API_URL')
MAX_SANDBOX_AGENTS = int(os.environ["MAX_SANDBOX_AGENTS"])


class ProfilePersonaPayload(BaseModel):
    profile_id: str
    prompt: str = Field(max_length=10_000)


class GeneralConnReloadPayload(BaseModel):
    profile_id: str
    rids: list[int]


class TimezonePayload(BaseModel):
    timezone: str = Field(default="", max_length=128)


class AgentPayload(BaseModel):
    id: str | None = None
    display_name: str | None = Field(default=None, max_length=200)
    model_rid: int | None = None
    model_id: str | None = Field(default=None, max_length=200)


@app.post("/api/v1/job/{tier}/{name}")
def sandbox_provision_start(
    tier: str,
    name: str = Path(..., min_length=1, max_length=32, pattern=r"^[\w-]+$"),
    init_agents: list[AgentPayload] | None = Body(
        default=None,
        embed=True,
        min_length=0,
        max_length=MAX_SANDBOX_AGENTS,
    ),
    recover_storage: str | None = Query(default=None),
    restore: list[Literal["agents", "browser", "databases"]] = Body(
        default=[], embed=True,
    ),
    timezone: str | None = Query(default=None, pattern=r"^[\w/+-]+$"),
    locale: str | None = Query(default=None, pattern=r"^[\w-]+$"),
    uid: int = Header(alias="X-User-Uid")):

    redis_queue = get_redis_queue("default")
    check_and_guard_workload(redis_queue)

    init_agent_dicts = [agent.model_dump() for agent in init_agents] if init_agents else []
    if "__" in json.dumps([init_agent_dicts, timezone, locale]):
        raise HTTPException(status_code=400, detail="'__' is not allowed")

    try:
        guard_and_resolve_agent_models(
            init_agent_dicts, uid
        )
    except UserFacingError as e:
        raise HTTPException(
            status_code=400,
            detail={"code": e.code, "message": str(e)}
        )
    except Exception:
        raise HTTPException(
            status_code=500, detail="Failed to validate models."
        )

    vps_provider = (
        os.environ["CLOUD_INIT_SPEC_PROVIDER_VPS"]
        if uid != 0
        else os.environ["CLOUD_INIT_SPEC_PROVIDER_GATEWAY"]
    )
    s3_provider = os.environ["CLOUD_INIT_SPEC_PROVIDER_S3"]
    try:
        # how many billing units does this tier count for
        tier_config = parse_spec_configs(SPEC_CFG_PATH, f"{vps_provider}.{tier}")
        vps_unit = int(tier_config.get("vps_unit", 1))
    except Exception:
        raise HTTPException(status_code=400, detail=f"Unsupported VPS tier: {tier}")
    if uid != 0 and tier_config.get("public") != "true":
        raise HTTPException(status_code=400, detail=f"Unsupported VPS tier: {tier}")

    quota = None
    if uid != 0:
        try:
            quota = billing_enforcer.require_avail_vps_quota(uid)
            # If we sent this heartbeat before the quota check, then a denied
            # request would still start the user's trial clock.
            billing_enforcer.trial_heartbeat(uid)
        except UserFacingError as e:
            raise HTTPException(status_code=403, detail={"code": e.code, "message": str(e)})

    if vps_provider == "gce":
        task_provision_vps_node = task_provision_gce_node
    elif vps_provider == "selfhost":
        task_provision_vps_node = task_provision_selfhost_node
    elif vps_provider == "localhost":
        task_provision_vps_node = task_provision_localhost_node
    else:
        raise HTTPException(
            status_code=500,
            detail=f"Unsupported VPS provider: {vps_provider}"
        )

    bkt_key = None
    claimed_bkt = []
    provision_id = new_uuid(16)
    node_id = new_uuid(4)

    if recover_storage:
        try:
            res = db_claim_orphan_bkt(
                uid, recover_storage, provision_id,
                lambda bkt_result: guard_snapshot_size(
                    read_mummy_bkup_bytes(
                        bkt_result["tier"],
                        bkt_result["provider"],
                        bkt_result["bucket_name"],
                        bkt_result["bucket_key"],
                    ),
                    STORAGE_GIB_PER_VPS_UNIT * vps_unit
                    + RESTORE_SAFETY_MARGIN_GIB,
                ),
            )
        except UserFacingError as e:
            raise HTTPException(
                status_code=400,
                detail={"code": e.code, "message": str(e)}
            )
        if not res:
            raise HTTPException(
                status_code=400,
                detail=f"Source provision not found or not an orphan: {recover_storage}"
            )
        bkt_key = res['bkt_result']['bucket_key']
        claimed_bkt.append(res['bkt_rid'])

    try:
        def_job = run_provision(
            redis_queue, "Sandbox", uid, provision_id,
            dict(name=name, node_id=node_id, vps_unit=vps_unit),
            in_transaction=lambda cur: billing_enforcer.guard_units(
                cur, uid, quota, vps_unit
            ),
        )
    except Exception as e:
        # If we relied on release_claimed_on_failure here, then a failed
        # guard_units would leak the claim: it raises before any job exists.
        db_release_claimed_bkts(claimed_bkt, uid, provision_id)
        if isinstance(e, UserFacingError):
            raise HTTPException(
                status_code=403,
                detail={"code": e.code, "message": str(e)}
            )
        raise

    if bkt_key:
        bkt_job = run_provision(
            redis_queue, "ProvisionBkt", uid, provision_id,
            partial(task_attach_s3_bucket, bkt_key, tier, s3_provider),
            release_claimed_on_failure=claimed_bkt,
        )
    else:
        bkt_job = run_provision(
            redis_queue, "ProvisionBkt", uid, provision_id,
            partial(task_provision_s3_bucket, tier, s3_provider),
        )

    vps_job = run_provision(
        redis_queue, "ProvisionVPS", uid, provision_id,
        partial(
            task_provision_vps_node, tier, init_agent_dicts, node_id,
            timezone=timezone, locale=locale,
            restore=restore,
        ),
        dep_jobs=[bkt_job], release_claimed_on_failure=claimed_bkt,
    )

    proxy_job = run_provision(
        redis_queue, "ProvisionProxy", uid, provision_id,
        task_provision_mtls_proxy, dep_jobs=[vps_job],
        release_claimed_on_failure=claimed_bkt,
    )

    return {
        "provision_id": provision_id,
        "node_id": node_id,
        "def_job_id": def_job.id,
        "bkt_job_id": bkt_job.id,
        "vps_job_id": vps_job.id,
        "proxy_job_id": proxy_job.id,
        "recover_storage": recover_storage,
        "message": "Provisioning enqueued"
    }


@app.get("/public/tiers")
def list_public_tiers(response: Response):
    # The tiers only change with a deployment, so let clients keep them.
    response.headers["Cache-Control"] = "public, max-age=3600"
    return get_public_vps_tiers(
        SPEC_CFG_PATH, os.environ["CLOUD_INIT_SPEC_PROVIDER_VPS"]
    )


@app.get("/api/v1/job/{job_id}")
def sandbox_provision_check(job_id: str):
    # Accepted risk: no uid check as job progress contains no sensitive info.
    redis_queue = get_redis_queue("default")
    try:
        job = Job.fetch(job_id, connection=redis_queue.connection)
    except NoSuchJobError:
        raise HTTPException(status_code=404, detail="Task not found")

    # we don't reveal job.result b/c they may be sensitive!
    response = {
        "job_id": job.id,
        "progress": job.meta.get("progress", ""),
        "status": job.get_status(), # queued, started, finished, failed, etc.
        "error": job.exc_info,      # Exception traceback if failed
        "error_code": job.meta.get("error_code", None),
        "error_message": job.meta.get("error_message", None),
    }
    return response


def provision_rows(uid, **filters):
    rows = provision_summary(uid, "Sandbox", provision_tables,
        result_src=["ProvisionVPS", "ProvisionProxy"], **filters)
    for row in rows:
        # Hide internal credentials and provider details from the UI.
        result = row.pop("ProvisionVPS_result", None)
        if not result:
            continue
        vps = json.loads(result) if isinstance(result, str) else result
        row["mapped_ports"] = {
            "progress": vps.get("progress_port", 8912),
            "webdav": vps.get("webdav_port", 8090),
            "rsync": vps.get("rsync_port", 873),
            "wireguard": vps.get("sandbox_public_wg_port", 51820),
            "reverse_ssh": vps.get("reverse_ssh_port"),
        }
    return rows


@app.get("/api/v1/provisions")
def list_provisions(uid: int = Header(alias="X-User-Uid"),
                    page: int = Query(0, ge=0),
                    limit: int = Query(10, ge=1, le=100),
                    sort_field: str = Query("created_at"),
                    sort_order: int = Query(-1, ge=-1, le=1),
                    show_deleted: str = Query("false")):
    try:
        rows = provision_rows(uid,
            page=page, limit=limit,
            show_deleted=show_deleted,
            sort_field=sort_field, sort_order=sort_order
        )
        total_records = rows[0]['total_count'] if rows else 0
        return {"items": rows, "total_records": total_records}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# One sandbox, as an item of /api/v1/provisions.
@app.get("/api/v1/provision/{provision_id}")
def get_provision(provision_id: str, uid: int = Header(alias="X-User-Uid")):
    rows = provision_rows(uid, provision_id=provision_id)
    if not rows:
        raise HTTPException(status_code=404, detail="No such sandbox.")
    return rows[0]


# The newest sandbox with this name, as an item of /api/v1/provisions.
@app.get("/api/v1/provision-by-name/{name}")
def get_provision_by_name(name: str, uid: int = Header(alias="X-User-Uid")):
    rows = provision_rows(uid, name=name)
    if not rows:
        raise HTTPException(status_code=404, detail="No such sandbox.")
    return rows[0]


def should_keep_bkup_bkt_on_failed_recovery(provision, table):
    bkt_result = provision.get('ProvisionBkt_result') or {}
    return (
        table == 'ProvisionBkt'
        and bool(bkt_result.get('mummy_metadata_url'))
        and any(
            provision.get(f'{tab}_rid') is not None
            and provision.get(f'{tab}_status') != 'success'
            for tab in provision_tables
        )
    )


@app.delete("/api/v1/provision/{provision_id}")
def sandbox_provision_delete(
    provision_id: str,
    preserve_bkt: bool = Query(default=False),
    backups: Annotated[dict, Body(embed=True)] = {},
    uid: int = Header(alias="X-User-Uid")):
    redis_queue = get_redis_queue("default")
    check_and_guard_workload(redis_queue)

    with psycopg.connect(os.environ["DB_URL"]) as conn, conn.cursor() as cur:
        lock_connector_updates(cur, uid)
        provision = db_lock_provision_for_deletion(
            cur, uid, provision_id, redis_queue.connection
        )
        cur.execute(
            '''UPDATE "Sandbox" SET status='deleting', last_timestamp=CURRENT_TIMESTAMP
                WHERE id=%s AND user_uid=%s AND status != 'deleted' ''',
            (provision['id'], uid),
        )
        # Free this sandbox's locks and delete its binding records.
        hard_delete_provision_records(cur, "SandboxExclusiveKey", uid, provision_id)
        hard_delete_provision_records(cur, "SandboxReload", uid, provision_id)
        if preserve_bkt:
            bkt_result = provision.get("ProvisionBkt_result") or {}
            if bkt_result.get("bucket_key"):
                bkup_bytes = read_mummy_bkup_bytes(
                    bkt_result["tier"],
                    bkt_result["provider"],
                    bkt_result["bucket_name"],
                    bkt_result["bucket_key"],
                )
            else:
                bkup_bytes = None
            # Record the latest backup time (ms) per kind into the preserved
            # bucket, so a later sandbox attaching it knows what can be restored,
            # e.g. {"agents": 1791306000000, "browser": null, "jfs": 1791306060000}
            cur.execute(
                '''UPDATE "ProvisionBkt"
                   SET result = result || jsonb_build_object(
                       'backups', %s::jsonb,
                       'bkup_bytes', %s::jsonb
                   )
                   WHERE provision_id=%s AND user_uid=%s''',
                (json.dumps(backups), json.dumps(bkup_bytes), provision_id, uid),
            )

    job_ids = dict()
    dep_jobs = list()
    for tab in provision_tables:
        rid = provision.get(f'{tab}_rid')
        if rid is None:
            continue
        if provision.get(f'{tab}_status') in ('cleanup', 'deleted'):
            # A previous delete request may have failed halfway through.
            # Skip this finished part so the user can retry deleting the remaining parts.
            continue
        if tab == "ProvisionBkt" and preserve_bkt:
            continue

        kwargs = provision.get(f'{tab}_result') or {}
        teardown_fn = None if should_keep_bkup_bkt_on_failed_recovery(
            provision, tab
        ) else partial(
            provision_tables_teardown_fn_table[tab], **kwargs
        )
        job = soft_delete_provision_records(
            redis_queue, tab, rid, teardown_fn, enqueue=False
        )
        job_ids[tab] = job.id
        dep_jobs.append(job)

    # Delete the Sandbox table
    teardown_fn = partial(revoke_model_pool_keys, uid, provision_id)
    job = soft_delete_provision_records(
        redis_queue, "Sandbox", provision.get('id'), teardown_fn, dep_jobs
    )
    # Queue part jobs only after the Sandbox job depends on them.
    for dep_job in dep_jobs:
        redis_queue.enqueue_job(dep_job)

    return {
        "provision_id": provision_id, "delete_job_id": job.id, "jobs": job_ids, "message": "Deletion enqueued"
    }


@app.get("/api/v1/orphan-bkt")
def list_orphan_bkt(
    uid: int = Header(alias="X-User-Uid"),
    include_claimed: bool = Query(default=True),
    page: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100)
):
    orphans = db_get_orphan_bkts(
        uid, limit=limit, include_claimed=include_claimed, page=page
    )
    for orphan in orphans:
        # bkt_result contains S3 secrets; filter out all of it except backups.
        bkt_result = orphan.pop("bkt_result")
        orphan["backups"] = bkt_result.get("backups")
        orphan["bkup_bytes"] = bkt_result.get("bkup_bytes")
    return {
        "items": orphans,
        "total_records": orphans[0]["total_count"] if orphans else 0,
        "bkt_quota_full": billing_enforcer.bkt_quota_full(uid),
    }


@app.delete("/api/v1/orphan-bkt/{provision_id}")
def sandbox_orphan_bkt_delete(
    provision_id: str,
    uid: int = Header(alias="X-User-Uid")):
    redis_queue = get_redis_queue("default")
    check_and_guard_workload(redis_queue)

    res = db_get_orphan_bkts(uid, limit=1, provision_id=provision_id)
    if not res:
        raise HTTPException(status_code=400, detail="No orphan storage found or it is currently being used.")

    provision = res[0]
    rid = provision.get('bkt_rid')
    kwargs = provision.get('bkt_result') or {}
    teardown_fn = partial(
        task_teardown_s3_bucket,
        **kwargs
    )
    job = soft_delete_provision_records(redis_queue, "ProvisionBkt", rid, teardown_fn)

    return {
        "provision_id": provision_id, "delete_job_id": job.id, "message": "Deletion enqueued"
    }


@app.post("/api/v1/sandbox/rename/{provision_id}/{new_name}")
def sandbox_provision_rename(
    provision_id: str,
    new_name: str = Path(..., min_length=1, max_length=32, pattern=r"^[\w-]+$"),
    uid: int = Header(alias="X-User-Uid")):

    res = provision_summary(uid, "Sandbox", provision_tables,
                            provision_id=provision_id, show_deleted="true")
    if res is None or len(res) == 0:
        raise HTTPException(status_code=403, detail="Not authorized or instance not found.")

    rowcount = db_update_field(
        "Sandbox", res[0]["id"], {"name": new_name}, allows_user=uid
    )
    if rowcount == 0:
        raise HTTPException(status_code=403, detail="Not authorized to modify this instance.")

    return {
        "provision_id": provision_id,
        "message": "Sandbox renamed"
    }


@app.post("/api/v1/sandbox/model-cap/{provision_id}")
def update_sandbox_model_cap(
    provision_id: str,
    model_cap_dollars: int | None = Body(default=None, ge=0, embed=True),
    uid: int = Header(alias="X-User-Uid")):

    with psycopg.connect(os.environ["DB_URL"]) as conn, conn.cursor() as cur:
        cur.execute(
            '''UPDATE "Sandbox" SET model_cap_dollars = %s
                WHERE provision_id = %s AND user_uid = %s''',
            (model_cap_dollars, provision_id, uid),
        )
        if cur.rowcount == 0:
            raise HTTPException(
                status_code=403,
                detail="Not authorized or instance not found.",
            )


def require_sandbox_proxy(uid, provision_id):
    res = provision_summary(uid, "Sandbox", ["ProvisionProxy"],
                            result_src=["ProvisionProxy"], provision_id=provision_id)
    if res is None or len(res) == 0:
        raise HTTPException(status_code=403, detail="Not authorized or instance not found.")

    proxy = res[0].get('ProvisionProxy_result')
    if not proxy or 'host' not in proxy:
        raise HTTPException(status_code=400, detail="Proxy URL not established yet.")
    return proxy


@app.post("/api/v1/sandbox/restart/{provision_id}")
def restart_sandbox(
    provision_id: str,
    force: bool = Query(default=False),
    uid: int = Header(alias="X-User-Uid"),
):
    res = provision_summary(
        uid,
        "Sandbox",
        ["ProvisionVPS", "ProvisionProxy"],
        result_src=["ProvisionVPS", "ProvisionProxy"],
        provision_id=provision_id,
    )
    if not res:
        raise HTTPException(status_code=403, detail="Not authorized or instance not found.")

    if force:
        task = partial(restart_vm, **res[0]["ProvisionVPS_result"])
    else:
        host = res[0]["ProvisionProxy_result"]["host"]
        task = partial(
            relay_sandbox_mgr_request,
            uid,
            f"https://{host}/mgr/api/v1/restart",
            "POST",
        )

    redis_queue = get_redis_queue("default")
    check_and_guard_workload(redis_queue)
    job = run_bare_task(redis_queue, task)
    return {"reload_job_id": job.id}


@app.get("/api/v1/sandbox/usage/{provision_id}")
def get_sandbox_usage(
    provision_id: str,
    minutes: int = Query(default=1440, ge=10, le=4320),
    samples: int = Query(default=120, ge=1, le=288),
    uid: int = Header(alias="X-User-Uid"),
):
    res = provision_summary(
        uid,
        "Sandbox",
        ["ProvisionProxy"],
        provision_id=provision_id,
    )
    if not res:
        raise HTTPException(
            status_code=403,
            detail="Not authorized or instance not found.",
        )

    try:
        return query_sandbox_usage(res[0]["node_id"], minutes, samples)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/internal/metrics/sandbox-targets")
def list_sandbox_metrics_targets():
    with psycopg.connect(os.environ["DB_URL"]) as conn, conn.cursor() as cur:
        cur.execute('''
            SELECT def.provision_id, def.node_id
            FROM "Sandbox" def
            JOIN "ProvisionProxy" proxy
              ON proxy.provision_id = def.provision_id
            WHERE def.status = 'success'
              AND proxy.status = 'success'
        ''')
        return [
            {
                "targets": ["rq_api:8000"],
                "labels": {
                    "__metrics_path__": f"/internal/metrics/sandbox/{provision_id}",
                    "sandbox": node_id,
                },
            }
            for provision_id, node_id in cur.fetchall()
        ]


@app.get("/internal/metrics/sandbox/{provision_id}")
def get_sandbox_metrics(provision_id: str):
    with psycopg.connect(os.environ["DB_URL"]) as conn, conn.cursor() as cur:
        cur.execute('''
            SELECT def.user_uid, proxy.result->>'host'
            FROM "Sandbox" def
            JOIN "ProvisionProxy" proxy
              ON proxy.provision_id = def.provision_id
            WHERE def.provision_id = %s
              AND def.status = 'success'
              AND proxy.status = 'success'
        ''', (provision_id,))
        sandbox_proxy = cur.fetchone()

    if not sandbox_proxy or not sandbox_proxy[1]:
        raise HTTPException(status_code=404, detail="Sandbox not found")

    try:
        body, content_type = relay_sandbox_metrics_request(*sandbox_proxy)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
    return Response(content=body, headers={"Content-Type": content_type})


@app.get("/api/v1/sandbox/reload/{provision_id}")
def get_sandbox_reload_refs(
    provision_id: str,
    table: str = Query(...),
    profile_id: str = Query(...),
    uid: int = Header(alias="X-User-Uid")
):
    if table not in valid_reload_tables:
        raise HTTPException(status_code=400, detail=f"Invalid table: {table}")
    # used by frontend to retrieve attached connectors
    require_sandbox_proxy(uid, provision_id)
    return {"rids": db_get_sandbox_reload_ref_rids(uid, provision_id, table, profile_id)}


@app.get("/api/v1/sandbox/binding/{table}")
def get_any_live_sandbox_binding(table: str, uid: int = Header(alias="X-User-Uid")):
    if table not in valid_reload_tables:
        raise HTTPException(status_code=400, detail=f"Invalid table: {table}")

    return db_get_any_live_sandbox_binding(uid, table)


@app.put("/api/v1/sandbox/persona/{provision_id}")
def update_sandbox_persona_prompt(
    provision_id: str,
    payload: list[ProfilePersonaPayload],
    save_prompt: bool = Query(default=False),
    uid: int = Header(alias="X-User-Uid")
):
    if not payload or len({item.profile_id for item in payload}) != len(payload):
        raise HTTPException(status_code=400, detail="Expected unique profile IDs")
    if any(not item.prompt.strip() for item in payload):
        raise HTTPException(status_code=400, detail="Persona prompt cannot be empty")
    proxy = require_sandbox_proxy(uid, provision_id)

    redis_queue = get_redis_queue("default")
    check_and_guard_workload(redis_queue)

    reload_job = run_provision(
        redis_queue, "SandboxReload", uid, provision_id,
        partial(
            sandbox_persona_prompt_relay, provision_id,
            [item.model_dump() for item in payload], proxy['host']
        )
    )
    result = {
        "message": "Persona prompt reload enqueued",
        "reload_job_id": reload_job.id,
    }
    if save_prompt:
        for item in payload:
            req = urllib.request.Request(
                f"{CONNECTORS_API_URL}/prompts/persona",
                data=json.dumps({"prompt": item.prompt}).encode('utf-8'),
                headers={
                    'Content-Type': 'application/json',
                    'X-User-Uid': str(uid),
                },
                method='POST'
            )
            with urllib.request.urlopen(req, timeout=5):
                pass
    return result


@app.get("/api/v1/sandbox/agents/{provision_id}")
def list_sandbox_agents(
    provision_id: str,
    uid: int = Header(alias="X-User-Uid"),
):
    proxy = require_sandbox_proxy(uid, provision_id)
    result = relay_sandbox_mgr_request(
        uid,
        f"https://{proxy['host']}/mgr/api/v1/agents",
        "GET",
    )
    # A sandbox keeps a deleted model until its agents are saved again;
    # report that model_rid as None. Keep this guard.
    clear_unavailable_agent_model_rids(result.get("agents", []), uid)
    return result


@app.put("/api/v1/sandbox/agents/{provision_id}")
def update_sandbox_agents(
    provision_id: str,
    agents: list[AgentPayload] = Body(
        embed=True,
        min_length=0,
        max_length=MAX_SANDBOX_AGENTS,
    ),
    uid: int = Header(alias="X-User-Uid"),
):
    proxy = require_sandbox_proxy(uid, provision_id)
    agents = [agent.model_dump() for agent in agents]
    try:
        agents = guard_and_resolve_agent_models(agents, uid)
    except UserFacingError as e:
        raise HTTPException(
            status_code=400,
            detail={"code": e.code, "message": str(e)},
        )

    redis_queue = get_redis_queue("default")
    check_and_guard_workload(redis_queue)
    reload_job = run_bare_task(
        redis_queue,
        partial(
            sandbox_agents_reload_relay,
            uid,
            provision_id,
            agents,
            proxy["host"],
        ),
    )
    return {"message": "Agents update enqueued", "reload_job_id": reload_job.id}


@app.put("/api/v1/sandbox/{table}/{provision_id}")
def update_sandbox_connectors(
    table: str,
    provision_id: str,
    payload: list[GeneralConnReloadPayload],
    uid: int = Header(alias="X-User-Uid")
):
    if table == "connectors":
        table = "Connectors"
        relay_func = sandbox_connectors_reload_relay
    elif table == "passwords":
        table = "Passwords"
        relay_func = sandbox_passwords_reload_relay
    else:
        raise HTTPException(status_code=404, detail="Unsupported table")
    # validate user ownership first
    proxy = require_sandbox_proxy(uid, provision_id)
    if not payload or len({item.profile_id for item in payload}) != len(payload):
        raise HTTPException(status_code=400, detail="Expected unique profile IDs")
    profiles = []
    try:
        for item in payload:
            rows = db_guard_free_or_user_connectors(table, item.rids, uid)
            # An agent's .env has one OP_SERVICE_ACCOUNT_TOKEN and one BW_SESSION,
            # so a second 1Password or Bitwarden would overwrite the first.
            # For several 1Password vaults, grant one service account access to all of them.
            # No DB constraint covers this: SandboxReload's UNIQUE only blocks the same row twice.
            if (
                table == "Passwords"
                and len({row["provider"] for row in rows}) != len(rows)
            ):
                raise UserFacingError(
                    "reload_duplicate_password_provider",
                    f"At most one password manager per provider: {item.profile_id}",
                )
            profiles.append({"profile_id": item.profile_id, "rows": rows})
    except UserFacingError as e:
        raise HTTPException(
            status_code=400,
            detail={"code": e.code, "message": str(e)}
        )

    redis_queue = get_redis_queue("default")
    check_and_guard_workload(redis_queue)

    reload_job = run_bare_task(
        redis_queue,
        partial(
            relay_func,
            uid, provision_id, profiles, proxy["host"],
        ),
    )
    return {
        "message": "Reload enqueued",
        "reload_job_id": reload_job.id,
    }


@app.post("/api/v1/sandbox/timezone/{provision_id}")
def update_sandbox_timezone(
    provision_id: str,
    payload: TimezonePayload,
    uid: int = Header(alias="X-User-Uid")
):
    proxy = require_sandbox_proxy(uid, provision_id)

    redis_queue = get_redis_queue("default")
    check_and_guard_workload(redis_queue)

    reload_job = run_provision(
        redis_queue, "SandboxReload", uid, provision_id,
        partial(
            sandbox_timezone_relay, uid, provision_id,
            payload.timezone, proxy['host']
        )
    )
    return {
        "message": "Timezone reload enqueued",
        "reload_job_id": reload_job.id,
    }


@app.get("/api/v1/progress/{provision_id}")
def get_provision_progress(
    provision_id: str,
    uid: int = Header(alias="X-User-Uid"),
):
    addr = db_get_progress_addr(uid, provision_id)
    if not addr:
        raise HTTPException(status_code=404, detail="Provision not found")

    try:
        req = urllib.request.Request(
            f"http://{addr}/progress.json",
            headers={'Accept': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            return json.loads(response.read().decode('utf-8'))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/internal/jwt/{user_uid}")
def get_jwt(user_uid: int, uid: int = Header(alias="X-User-Uid")):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin access required.")

    return {"token": generate_jwt(user_uid)}


@app.get("/api/v1/certs_token/{subject}")
def get_certs_token(subject: str, uid: int | None = Header(None, alias="X-User-Uid")):
    # Users may only request their own sandbox, e.g. "a1b2.domain.com" needs
    # node a1b2. The central gateway calls rq_api directly without X-User-Uid.
    if uid is not None and not db_user_owns_sandbox_node(uid, subject.split(".")[0]):
        raise HTTPException(status_code=403, detail="Subject not owned by user.")
    try:
        certs_token = certs_cli_gen_token(subject)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"certs_cli: {e}")

    return dict(**certs_token)


if __name__ == "__main__":
    db_create_provision_tables(
        tables=['Sandbox'],
        extra_fields=[
            'name TEXT',
            'node_id TEXT',
            'vps_unit INTEGER NOT NULL DEFAULT 1',
            'ever_ready BOOLEAN NOT NULL DEFAULT FALSE',
            'model_cap_dollars INTEGER',
        ],
        unique_provision_id=True,
        indexes=[
            ('name', 'name'),
            ('node_id', 'node_id'),
        ]
    )

    db_create_provision_tables(
        provision_tables,
        indexes=[('status', 'status')]
    )

    db_create_provision_tables(
        tables=['SandboxExclusiveKey'],
        extra_fields=[
            'ref_table TEXT',
            'ref_rid INTEGER',
            'key TEXT UNIQUE',
            'profile_id TEXT NOT NULL',
        ],
        unique_provision_id=False,
        indexes=[
            # help sandbox-scoped reload cleanup
            ('user_provision_profile', 'user_uid, provision_id, profile_id'),
        ],
        user_uid_index=False
    )

    db_create_provision_tables(
        tables=['SandboxReload'],
        extra_fields=[
            'ref_table TEXT',
            'ref_rid INTEGER',
            'profile_id TEXT',
            # Allow ONLY one binding per connector ID and profile in this sandbox.
            # SandboxExclusiveKey prevents assigning the same connector to another profile;
            # it does not prevent duplicate records here in SandboxReload.
            # This constraint rejects duplicate binding inserts.
            'UNIQUE (user_uid, provision_id, profile_id, ref_table, ref_rid)',
        ],
        unique_provision_id=False,
        indexes=[
            # Help find which sandboxes use a saved model or connector.
            ('user_ref', 'user_uid, ref_table, ref_rid'),
            # Help count a saved model or connector's users across all users.
            ('ref', 'ref_table, ref_rid')
        ],
        user_uid_index=False
    )

    target_router.create_table()

    certs_cli_bootstrap()

    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
