# Hermes Configuration Case Study

## Introduction

This case study details the configuration and propagation mechanisms used to apply parameters (using timezone as a concrete example) across the sandbox lifecycle. To support these configuration updates from initial VM creation to live sandbox sessions, the system utilizes three distinct propagation pathways:

1. **Bootstrap Injection:** For completely new nodes, variables are injected at VM creation via cloud-init.
2. **Prebuilt Node Relay:** For pre-provisioned nodes claimed by a user, updates are relayed from the central gateway via an asynchronous job queue.
3. **Direct Remote API:** For runtime updates on live sandboxes, clients call the sandbox manager directly via mTLS proxy, bypassing the central gateway.

## Why Three Pathways?

1. **Via Bootstrap Environment Variable Injection (For New Nodes):**
   When spinning up a completely new virtual machine, we inject the timezone variable via `cloud-init`. This is the most efficient and robust method for new infrastructure. It ensures that when `sandbox_mgr` boots for the first time, the timezone is already present in its environment as `SANDBOX_INIT_TIME_ZONE`, so `sandbox_mgr` can write the value into Hermes' mounted `config.yaml` without a secondary network call.

2. **Via Relay Function on Prebuilt Nodes:** 
   When a user claims a "prebuilt" node, the VM is already running, meaning the `cloud-init` phase has passed. Therefore, the central gateway (`rq_provision`) must trigger a configuration update immediately after assigning the node. It does this by enqueueing a `sandbox_timezone_relay` job. 
   **Design Rationale:** We debated merging the timezone payload into the model reload relay (a "fat payload" approach) to save the 2-3 second penalty of restarting the `sandbox_env` container twice. However, this creates a fragile coupling: if a user claims a prebuilt node and sets a timezone but chooses *no* models, a merged relay would never fire. We explicitly accepted the negligible double-restart penalty to maintain a clean separation of concerns. If both a timezone and models are applied during a prebuilt claim, their separate relay jobs are chained sequentially to prevent race conditions during sandbox restarts.

3. **Via Direct Remote API Call (For Runtime Updates):** 
   Models, connectors, and personas require `rq_provision` because they depend on the central database to resolve specific keys, retrieve user preferences, and establish exclusive resource locks. Timezone, conversely, is a simple string preference. It does not require central synchronization or secrets exchange. 
   **Design Rationale:** Because it does not depend on the central database, routing runtime timezone updates through `rq_provision` (using the relay mechanism) is unnecessary overhead. Instead, we allow clients (like the UI) to bypass the central gateway entirely. The client directly calls the remote endpoint on the sandbox (`/mgr/api/v1/reload/timezone`) over the established mTLS proxy. This isolates runtime state management to the sandbox itself, reduces load on the central gateway, and simplifies the overall architecture.

---

## 1. Pathway 1: Bootstrap Injection (New Nodes)

### `config.env`
Add the new variable so it is populated in the sandbox's base `/config.env` template:
```bash
export SANDBOX_INIT_TIME_ZONE="__sandbox_init_time_zone__"
```

### `app/rq_provision/cloud-init/specs.ini`
Inject the timezone variable for both the `gce.sandbox_low_tier1` and `selfhost.sandbox_low_tier1` specs in the `cloud_init_inject_vars` block:
```ini
        ["__sandbox_init_time_zone__",  "val = EX.get('timezone', '')"],
```

### `sandbox_server.yml`
Pass the rendered variable from Compose into `sandbox_mgr`:
```yaml
    environment:
      - SANDBOX_INIT_TIME_ZONE=${SANDBOX_INIT_TIME_ZONE}
```

### `app/sandbox_mgr/main.py` (Boot-time consumption)
In the `__main__` execution block, read the injected environment variable and apply it to Hermes' mounted `config.yaml`:
```python
    init_tz = os.environ.get("SANDBOX_INIT_TIME_ZONE")
    if init_tz:
        try:
            from file_config import update_hermes_timezone
            update_hermes_timezone(init_tz)
        except Exception as e:
            print(f"Failed to set initial timezone: {e}")
```

---

## 2. Pathway 2: Prebuilt Node Relay (`rq_provision`)

### `app/rq_provision/task_utils.py`
Add the relay function that the central gateway uses to dispatch the timezone update to the target sandbox manager immediately after a prebuilt node is claimed:
```python
def sandbox_timezone_relay(provision_id: str, timezone_str: str, host: str, **_vars):
    uid = _vars['meta']['user_uid']
    host = host or _vars['dep_result']['ProvisionProxy']['host']
    url = f"https://{host}/mgr/api/v1/reload/timezone"
    return relay_sandbox_mgr_request(uid, url, 'POST', {"timezone": timezone_str})
```

### `app/rq_provision/main.py` (`sandbox_provision_start`)
Modify the main provisioning orchestrator to handle the `timezone` parameter:
1. Accept the `timezone: str | None = Query(default=None)` parameter.
2. **For fresh non-prebuilt user nodes:** Pass `timezone=timezone` down into the `task_provision_vps_node` kwargs to be picked up by `cloud-init`.
3. **For prebuilt nodes:** If `timezone` is provided, enqueue a new `sandbox_timezone_relay` job that depends on the `proxy_job`.
4. **Job Chaining:** If `init_model_rids` is also provided during a prebuilt claim, make the resulting `init_job` depend on the `timezone_job` instead of the `proxy_job`. This ensures the container restarts sequentially and avoids race conditions.

---

## 3. Pathway 3: Direct Runtime API (`sandbox_mgr`)

### `app/sandbox_mgr/file_config.py`
Add utility functions to read and safely modify the `timezone` parameter within `hermes/config.yaml`:
```python
def get_hermes_timezone() -> dict:
    with open(HERMES_CONFIG_PATH, "r") as f:
        yaml_data = yaml.safe_load(f) or {}

    timezone_str = yaml_data.get("timezone") or ""
    return {"timezone": timezone_str}


def update_hermes_timezone(timezone_str: str):
    with open(HERMES_CONFIG_PATH, "r") as f:
        yaml_data = yaml.safe_load(f)

    if timezone_str:
        yaml_data["timezone"] = timezone_str
    elif "timezone" in yaml_data:
        del yaml_data["timezone"]

    with open(HERMES_CONFIG_PATH, "w") as f:
        yaml.safe_dump(yaml_data, f, default_flow_style=False, sort_keys=False)
```

### `app/sandbox_mgr/main.py`
Provide endpoints to read the current timezone and to update it. The POST endpoint is what both the `sandbox_timezone_relay` (Pathway 2) and the direct client UI (Pathway 3) call to execute the change:
```python
class TimezonePayload(BaseModel):
    timezone: str = ""


@app.get("/api/v1/reload/timezone")
def get_timezone():
    return get_hermes_timezone()

@app.post("/api/v1/reload/timezone")
def reload_timezone(payload: TimezonePayload):
    try:
        from file_config import update_hermes_timezone
        update_hermes_timezone(payload.timezone)
        _restart_docker_service("sandbox_env")
        return {"status": "ok"}
    except Exception as e:
        print(f"Failed to update timezone: {e}")
        raise HTTPException(status_code=500, detail=str(e))
```
