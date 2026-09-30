import os
import json
import math
import time
import urllib.parse
import urllib.request
from functools import partial

from fastapi import Body, FastAPI, HTTPException, Header, Query, Path
from fastapi.responses import Response
from pydantic import BaseModel, Field
import psycopg

from rq.job import Job
from rq.exceptions import NoSuchJobError

import billing_enforcer
import target_router
from task_utils import (
    db_create_tables_if_not_exists,
    db_release_claimed_bkts,
    db_update_field,
    certs_cli_bootstrap,
    parse_spec_configs,
    new_uuid,
    generate_jwt,
    certs_cli_gen_token,
    check_and_guard_workload,
    get_redis_connection,
    run_provision,
    run_bare_task,
    provision_tables,
    provision_summary,
    claim_prebuilt_node,
    assign_available,
    soft_delete_provision_records,
    hard_delete_provision_records,
    lock_connector_updates,
    db_get_sandbox_reload_ref_rids,
    db_get_any_live_sandbox_binding,
    db_guard_free_or_user_connectors,
    guard_sandbox_exclusive_keys,
    guard_unique_requested_keys,
    guard_and_resolve_agent_models,
    clear_unavailable_agent_model_rids,
    UserFacingError,
    valid_reload_tables,
    sandbox_reload_relay,
    sandbox_persona_prompt_relay,
    sandbox_timezone_relay,
    sandbox_locale_relay,
    sandbox_agents_reload_task,
    sandbox_touch_disk_relay,
    relay_sandbox_mgr_request,
    relay_sandbox_metrics_request,
    revoke_model_pool_keys,
    db_get_orphan_bkts,
    db_claim_orphan_bkt,
    db_get_progress_addr,
)
from task_provision_s3       import task_provision_s3_bucket, task_attach_s3_bucket, task_teardown_s3_bucket
from task_provision_gce      import task_provision_gce_node, task_teardown_gce_node
from task_provision_selfhost import task_provision_selfhost_node, task_teardown_selfhost_node
from task_provision_localhost import task_provision_localhost_node, task_teardown_localhost_node
from task_provision_proxy    import task_provision_mtls_proxy, task_teardown_mtls_proxy


app = FastAPI()
spec_cfg_path = os.getenv('SPEC_CONFIGS', "/cloud-init/specs.ini")
prometheus_url = os.getenv("PROMETHEUS_URL", "http://prometheus:9090")
PRODUCT_CLAIMED_RAM = 4 * 1024 ** 3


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

INIT_DISK_NAME = os.environ['SANDBOX_INIT_DISK_NAME']
connectors_api_url = os.getenv('CONNECTORS_API_URL')
MAX_SANDBOX_AGENTS = int(os.environ["MAX_SANDBOX_AGENTS"])


class ProfilePersonaPayload(BaseModel):
    profile_id: str
    prompt: str = Field(max_length=10_000)


class ProfileConnectorsPayload(BaseModel):
    profile_id: str
    rids: list[int]


class TimezonePayload(BaseModel):
    timezone: str = Field(default="", max_length=128)


class AgentPayload(BaseModel):
    id: str | None = None
    display_name: str | None = Field(default=None, max_length=200)
    model_rid: int | None = None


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
    timezone: str | None = Query(default=None),
    locale: str | None = Query(default=None),
    recover_provision_id: str | None = Query(default=None),
    uid: int = Header(alias="X-User-Uid")):

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    init_agent_dicts = [agent.model_dump() for agent in init_agents] if init_agents else []
    try:
        init_agent_models = guard_and_resolve_agent_models(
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
        tier_config = parse_spec_configs(spec_cfg_path, f"{vps_provider}.{tier}")
        vps_unit = int(tier_config.get("vps_unit", 1))
        if vps_unit != 1:
            raise ValueError(f"Unsupported VPS unit: {vps_unit}")
    except Exception:
        raise HTTPException(status_code=400, detail=f"Unsupported VPS tier: {tier}")

    quota = None
    if uid not in [0, 1]:
        try:
            quota = billing_enforcer.require_avail_vps_quota(uid)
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
    def_job = None
    bkt_job = None
    vps_job = None
    proxy_job = None
    touch_disk_job = None
    init_job = None
    timezone_job = None
    locale_job = None
    node_id = new_uuid(4)

    if recover_provision_id:
        res = db_claim_orphan_bkt(uid, recover_provision_id, provision_id)
        if not res:
            raise HTTPException(
                status_code=400,
                detail=f"Source provision not found or not an orphan: {recover_provision_id}"
        )
        bkt_key = res['bkt_result']['bucket_key']
        claimed_bkt.append(res['bkt_rid'])

    if uid == 1:
        def_job = run_provision(redis_queue, "Sandbox", uid, provision_id,
                                dict(name=name, node_id=node_id))
        if bkt_key:
            bkt_job = run_provision(redis_queue, "ProvisionBkt", uid, provision_id,
                                    partial(task_attach_s3_bucket, bkt_key, tier, s3_provider),
                                    release_claimed_on_failure=claimed_bkt)
        else:
            bkt_job = run_provision(redis_queue, "ProvisionBkt", uid, provision_id,
                                    partial(task_provision_s3_bucket, tier, s3_provider))
        vps_job = run_provision(redis_queue, "ProvisionVPS", uid, provision_id,
                                partial(task_provision_vps_node, tier, [], node_id),
                                dep_jobs=[bkt_job], release_claimed_on_failure=claimed_bkt)
    else:
        try:
            free_node = claim_prebuilt_node(
                uid, name, vps_unit, "Sandbox", provision_tables[:-1],
                require_ready_magic_name=bool(init_agent_dicts),
                in_transaction=lambda cur: billing_enforcer.guard_units(cur, uid, quota, vps_unit)
            ) if not bkt_key else None  # attaching always provisions fresh

        except UserFacingError as e:
            raise HTTPException(status_code=403, detail={"code": e.code, "message": str(e)})

        if free_node is None:
            try:
                def_job = run_provision(
                    redis_queue, "Sandbox", uid, provision_id,
                    dict(name=name, node_id=node_id, vps_unit=vps_unit),
                    in_transaction=lambda cur: billing_enforcer.guard_units(cur, uid, quota, vps_unit)
                )
            except Exception as e:
                db_release_claimed_bkts(claimed_bkt, uid, provision_id)
                if isinstance(e, UserFacingError):
                    raise HTTPException(
                        status_code=403,
                        detail={"code": e.code, "message": str(e)}
                    )
                raise
            if bkt_key:
                bkt_job = run_provision(redis_queue, "ProvisionBkt", uid, provision_id,
                                        partial(task_attach_s3_bucket, bkt_key, tier, s3_provider),
                                        release_claimed_on_failure=claimed_bkt)
            else:
                bkt_job = run_provision(redis_queue, "ProvisionBkt", uid, provision_id,
                                        partial(task_provision_s3_bucket, tier, s3_provider))
            vps_job = run_provision(redis_queue, "ProvisionVPS", uid, provision_id,
                                    partial(task_provision_vps_node, tier, init_agent_dicts, node_id,
                                            timezone=timezone, locale=locale),
                                    dep_jobs=[bkt_job], release_claimed_on_failure=claimed_bkt)
            proxy_job = run_provision(redis_queue, "ProvisionProxy", uid, provision_id,
                                      task_provision_mtls_proxy, dep_jobs=[vps_job],
                                      release_claimed_on_failure=claimed_bkt)
        else:
            provision_id = free_node['provision_id']
            node_id = free_node['node_id']
            def_job = bkt_job = vps_job = None
            mock_job = run_provision(redis_queue, "ProvisionVPS", uid, None,
                                    partial(assign_available, provision_id))
            proxy_job = run_provision(redis_queue, "ProvisionProxy", uid, provision_id,
                                      task_provision_mtls_proxy, dep_jobs=[mock_job])
            touch_disk_job = run_bare_task(
                redis_queue,
                partial(
                    # update timestamp so user does not notice it is pre-built
                    sandbox_touch_disk_relay, uid,
                    INIT_DISK_NAME,
                    proxy_job.id,
                ),
                dep_jobs=[proxy_job]
            )
            if locale:
                locale_job = run_bare_task(
                    redis_queue,
                    partial(
                        sandbox_locale_relay, uid, provision_id,
                        locale, None
                    ),
                    dep_jobs=[proxy_job]
                )

            last_job = proxy_job
            if timezone:
                timezone_job = run_bare_task(
                    redis_queue,
                    partial(
                        sandbox_timezone_relay, uid, provision_id,
                        timezone, None
                    ),
                    dep_jobs=[last_job]
                )
                last_job = timezone_job
            if init_agent_dicts:
                init_job = run_bare_task(
                    redis_queue,
                    partial(
                        sandbox_agents_reload_task, uid, provision_id,
                        init_agent_models,
                        None,
                    ),
                    dep_jobs=[last_job]
                )

    return {
        "provision_id": provision_id,
        "node_id": node_id,
        "def_job_id": def_job.id if def_job else None,
        "bkt_job_id": bkt_job.id if bkt_job else None,
        "vps_job_id": vps_job.id if vps_job else None,
        "proxy_job_id": proxy_job.id if proxy_job else None,
        "init_job_id": init_job.id if init_job else None,
        "touch_disk_job_id": touch_disk_job.id if touch_disk_job else None,
        "timezone_job_id": timezone_job.id if timezone_job else None,
        "locale_job_id": locale_job.id if locale_job else None,
        "recover_provision_id": recover_provision_id,
        "message": "Provisioning enqueued"
    }


@app.get("/api/v1/job/{job_id}")
def sandbox_provision_check(job_id: str):
    # Accepted risk: no uid check as job progress contains no sensitive info.
    redis_conn, _ = get_redis_connection()
    try:
        job = Job.fetch(job_id, connection=redis_conn)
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


@app.get("/api/v1/provisions")
def list_provisions(uid: int = Header(alias="X-User-Uid"),
                    page: int = Query(0, ge=0),
                    limit: int = Query(10, ge=1, le=100),
                    sort_field: str = Query("created_at"),
                    sort_order: int = Query(-1, ge=-1, le=1),
                    show_deleted: str = Query("false")):
    try:
        rows = provision_summary(uid, "Sandbox", provision_tables,
            result_src=["ProvisionVPS", "ProvisionProxy"],
            page=page, limit=limit,
            show_deleted=show_deleted,
            sort_field=sort_field, sort_order=sort_order
        )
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
            }
        total_records = rows[0]['total_count'] if rows else 0
        return {"items": rows, "total_records": total_records}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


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
    uid: int = Header(alias="X-User-Uid")):
    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    res = provision_summary(uid, "Sandbox", provision_tables,
                            result_src=provision_tables,
                            provision_id=provision_id)
    if res is None or len(res) == 0:
        raise HTTPException(status_code=500, detail=f"No such provision for user {uid}.")

    provision = res[0]

    with psycopg.connect(os.environ["DB_URL"]) as conn, conn.cursor() as cur:
        lock_connector_updates(cur, uid)
        cur.execute(
            '''UPDATE "Sandbox" SET status='deleting', last_timestamp=CURRENT_TIMESTAMP
                WHERE id=%s AND user_uid=%s AND status != 'deleted' ''',
            (provision['id'], uid),
        )
        # Free this sandbox's locks and delete its binding records.
        hard_delete_provision_records(cur, "SandboxExclusiveKey", uid, provision_id)
        hard_delete_provision_records(cur, "SandboxReload", uid, provision_id)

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
    return {
        "items": orphans,
        "total_records": orphans[0]["total_count"] if orphans else 0,
        "bkt_quota_full": (
            uid not in [0, 1] and billing_enforcer.bkt_quota_full(uid)
        ),
    }


@app.delete("/api/v1/orphan-bkt/{provision_id}")
def sandbox_orphan_bkt_delete(
    provision_id: str,
    uid: int = Header(alias="X-User-Uid")):
    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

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


def require_sandbox_proxy(uid, provision_id):
    res = provision_summary(uid, "Sandbox", ["ProvisionProxy"],
                            result_src=["ProvisionProxy"], provision_id=provision_id)
    if res is None or len(res) == 0:
        raise HTTPException(status_code=403, detail="Not authorized or instance not found.")

    proxy = res[0].get('ProvisionProxy_result')
    if not proxy or 'host' not in proxy:
        raise HTTPException(status_code=400, detail="Proxy URL not established yet.")
    return proxy


def query_prometheus_range(query, minutes, samples, end):
    start = end - minutes * 60
    step = max(math.ceil((end - start) / samples), 15)
    params = urllib.parse.urlencode({
        "query": f"avg_over_time(({query})[{step}s:])",
        "start": start,
        "end": end,
        "step": step,
    })
    with urllib.request.urlopen(
        f"{prometheus_url}/api/v1/query_range?{params}",
        timeout=5,
    ) as response:
        result = json.loads(response.read().decode("utf-8"))["data"]["result"]
    if not result:
        return []
    return [
        {"timestamp": timestamp, "value": float(value)}
        for timestamp, value in result[0]["values"]
    ]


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

    node_id_json = json.dumps(res[0]["node_id"])
    cpu_query = f'''
        100 * (1 - avg(
            rate(node_cpu_seconds_total{{sandbox={node_id_json},mode="idle"}}[1m])
        ))
    '''
    memory_query = f'''
        100 * clamp_min(
            {PRODUCT_CLAIMED_RAM} - node_memory_MemAvailable_bytes{{sandbox={node_id_json}}},
            0
        ) / {PRODUCT_CLAIMED_RAM}
    '''

    try:
        end = int(time.time())
        return {
            "cpu_percent": query_prometheus_range(
                cpu_query,
                minutes,
                samples,
                end,
            ),
            "memory_percent": query_prometheus_range(
                memory_query,
                minutes,
                samples,
                end,
            ),
        }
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


@app.put("/api/v1/sandbox/connectors/{provision_id}")
def update_sandbox_connectors(
    provision_id: str,
    payload: list[ProfileConnectorsPayload],
    uid: int = Header(alias="X-User-Uid")
):
    table = "Connectors"
    # validate user ownership first
    proxy = require_sandbox_proxy(uid, provision_id)
    if not payload or len({item.profile_id for item in payload}) != len(payload):
        raise HTTPException(status_code=400, detail="Expected unique profile IDs")
    profiles = []
    try:
        for item in payload:
            rows = db_guard_free_or_user_connectors(table, item.rids, uid)
            profiles.append({"profile_id": item.profile_id, "rows": rows})
        guard_unique_requested_keys(profiles)
        guard_sandbox_exclusive_keys(uid, provision_id, profiles)
    except UserFacingError as e:
        raise HTTPException(
            status_code=400,
            detail={"code": e.code, "message": str(e)}
        )

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

    reload_job = run_bare_task(
        redis_queue,
        partial(
            sandbox_reload_relay,
            uid, provision_id, profiles, proxy["host"],
        ),
    )
    return {
        "message": "Reload enqueued",
        "reload_job_id": reload_job.id,
    }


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

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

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
                f"{connectors_api_url}/prompts/persona",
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

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)
    reload_job = run_bare_task(
        redis_queue,
        partial(
            sandbox_agents_reload_task,
            uid,
            provision_id,
            agents,
            proxy["host"],
        ),
    )
    return {"message": "Agents update enqueued", "reload_job_id": reload_job.id}


@app.post("/api/v1/sandbox/timezone/{provision_id}")
def update_sandbox_timezone(
    provision_id: str,
    payload: TimezonePayload,
    uid: int = Header(alias="X-User-Uid")
):
    proxy = require_sandbox_proxy(uid, provision_id)

    redis_conn, redis_queue = get_redis_connection()
    check_and_guard_workload(redis_conn, redis_queue)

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


@app.get("/api/v1/jwt/{user_uid}")
def get_jwt(user_uid: int, uid: int = Header(alias="X-User-Uid")):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin access required.")

    return {"token": generate_jwt(user_uid)}


@app.get("/api/v1/certs_token/{subject}")
@app.get("/api/v1/certs_token/{subject}/{alt_subject}")
def get_certs_token(subject: str, alt_subject: str | None = None):
    # TODO: Any authenticated user can currently request a token for any
    # subject. Exploiting it however requires matching an APISIX SNI and access to
    # its network path, so we accept the lower risk for now. Later, verify that
    # the subject belongs to the sandbox owned by X-User-Uid.
    try:
        certs_token = certs_cli_gen_token(subject, alt_subject=alt_subject)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"certs_cli: {e}")

    return dict(**certs_token)


if __name__ == "__main__":
    target_router.create_table()

    db_create_tables_if_not_exists(
        tables=['Sandbox'],
        extra_fields=[
            'name TEXT',
            'node_id TEXT',
            'vps_unit INTEGER NOT NULL DEFAULT 1',
            'ever_ready BOOLEAN NOT NULL DEFAULT FALSE',
        ],
        no_result=True,
        unique_provision_id=True,
        indexes=[
            ('name', 'name'),
            ('node_id', 'node_id'),
        ]
    )

    db_create_tables_if_not_exists(
        provision_tables,
        indexes=[('status', 'status')]
    )

    # Without profile_id, updating or deleting one profile could only clean up
    # the entire sandbox, potentially removing other profiles' bindings and locks.
    # task_utils.py:sandbox_reload_relay() uses it to clean up one profile.
    db_create_tables_if_not_exists(
        tables=['SandboxExclusiveKey'],
        extra_fields=[
            'ref_table TEXT',
            'ref_rid INTEGER',
            'key TEXT UNIQUE',
            'profile_id TEXT NOT NULL',
        ],
        no_result=True,
        persistent=False,
        unique_provision_id=False,
        indexes=[
            # help sandbox-scoped reload cleanup
            ('user_provision_profile', 'user_uid, provision_id, profile_id'),
        ]
    )
    db_create_tables_if_not_exists(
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
        persistent=False,
        unique_provision_id=False,
        indexes=[
            # help sandbox-scoped reload cleanup
            ('user_provision_profile', 'user_uid, provision_id, profile_id'),
            # Help find which sandboxes use a saved model or connector.
            ('user_ref', 'user_uid, ref_table, ref_rid')
        ]
    )

    certs_cli_bootstrap()

    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
