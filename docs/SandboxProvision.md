# Sandbox Provisioning

This document describes the current sandbox provisioning path and how cloud-init,
injected config, Docker Compose, and the sandbox gateway bootstrap fit together.

## Provision API Flow

The provisioning API lives in `app/rq_provision/main.py`.

`POST /api/v1/job/{tier}/{name}` creates a `provision_id` and queues a chain of
RQ jobs:

1. Create the `Sandbox` DB record.
2. Provision object storage with `ProvisionBkt`.
3. Provision the VPS with `ProvisionVPS`.
4. Provision the APISIX mTLS route with `ProvisionProxy`.

Every request provisions a new VPS and proxy route. Storage is either a new
bucket or an existing orphan backup selected for recovery.

The VPS provider is selected by `CLOUD_INIT_SPEC_PROVIDER_VPS`; supported
values are `gce`, `selfhost`, and `localhost`.

Users other than UID `0` may only use tiers marked `public = true` in
`specs.ini`; other tiers return `Unsupported VPS tier`. Only self-hosted tiers
(and `localhost` for local tests) are public; GCE tiers are not.

GCE is used only to provision swarm nodes. Leave the legacy GCE sandbox path
out of sandbox sizing, maintenance and testing.

## Deleting During Creation

`DELETE /api/v1/provision/{provision_id}` must not leave a VM that nothing
deletes. For example, if the user deletes while the VPS job is still creating
the VM, the deletion has no VM ID yet, frees the user's quota, and the VM
keeps running.

Each creation job and the deletion lock the same `Sandbox` row briefly:

- **Creation job** (`task_with_db_sync`): saves its `job_id`, then reads the
  sandbox status with `db_get_provision_status`. If the sandbox is
  `deleting`, `cleanup` or `deleted`, the job fails without creating
  anything. Jobs that depend on it, e.g. `ProvisionProxy`, then never run.
- **Deletion** (`db_lock_provision_for_deletion`): reads the provision and its
  job IDs under the lock. If any creation job is `started`, it returns `409`
  and the user retries shortly. Otherwise it marks the sandbox `deleting`.

So:

| Creation job | Deletion |
|---|---|
| queued | proceeds; the job later sees `deleting` and fails |
| running | refused with `409` |
| finished or failed | proceeds, using the job's saved result |

The lock is held only for these quick reads, never while a VM is created, so
it holds no database connection during provisioning. If a worker crashes
mid-job, RQ keeps the job `started` until its timeout (`MAX_PROVISION_TIMEOUT`,
10 minutes), and deletion returns `409` until then.

Deletion stays best effort, like `free()` in C: a teardown that fails, e.g.
because a host is unreachable, is not retried.

## Cloud-Init Injection

The GCE provision task is `app/rq_provision/task_provision_gce.py`.

It reads:

- provider selection from environment variables and tier settings from
  `app/rq_provision/cloud-init/specs.ini`
- the selected cloud-init YAML
- injected source files such as `cloud-init/init.sh`, `config.env`,
  `progress_tracker.sh`, `AGENTS.md`, and mutable service configuration

The actual injection happens in `cloud_init_inject()` in
`app/rq_provision/task_utils.py`.

That function:

1. Loads each configured source file.
2. Replaces placeholders such as `__bootstrap_node_id__`,
   `__sandbox_jwt__`, S3 credentials, WOPI token, DB password, and callback URLs.
3. Base64-encodes each rendered file.
4. Replaces cloud-init placeholders such as `SANDBOX_INIT_IN_BASE64` and
   `SANDBOX_ENV_IN_BASE64`.

For GCE, the final rendered cloud-init is sent as instance metadata:

```python
{"key": "user-data", "value": cloud_init}
```

The public SSH key is sent separately through GCE metadata as `ssh-keys`.

## Cloud-Init Runtime

The GCE template is `app/rq_provision/cloud-init/gcp-ubuntu-min-questing.yml`.

Cloud-init writes bootstrap files under `/opt/sandbox`, including:

- `/opt/sandbox/init.sh`
- `/opt/sandbox/init.env`
- `/opt/sandbox/progress/tracker.sh`
- `/opt/sandbox/mnt/sandbox.configs/AGENTS.md`
- `/opt/sandbox/mnt/sandbox.configs/clawshell.toml`

Then cloud-init starts a small progress tracker and runs:

```sh
cd /opt/sandbox && ./init.sh
```

## Sandbox Init Script

The main VM bootstrap script is `app/rq_provision/cloud-init/init.sh`.

It:

1. Removes `source` lines from `init.env`.
2. Sources `init.env` as a Bash environment file.
3. Writes the current environment to `.env` for Docker Compose.
4. Initializes a git checkout of this repository.
5. Waits for Docker.
6. Starts services with `sandbox_server.yml`.

In `sandbox` mode it also:

- detects the VM public IP
- appends `SANDBOX_PUBLIC_IP` to `.env`
- initializes Docker swarm
- logs into the configured Docker registry
- runs Docker Compose with project name `$BOOTSTRAP_NODE_ID`

The Compose environment comes from the injected `.env`, especially values from
`config.env`.

## Sandbox Gateway Bootstrap

The sandbox gateway service is defined in `sandbox_server.yml`.

It injects these important variables into `app/gateway/entrypoint.sh`:

- `BOOTSTRAP_NODE_ID`
- `SANDBOX_JWT`
- `SANDBOX_PROVISION_API_CALLBK_PREFIX`
- `SANDBOX_CA_DOMAIN`
- `SANDBOX_CA_CALLBK_SNI`

When `entrypoint.sh` runs in `sandbox` mode, it:

1. Builds the sandbox SNI:

   ```sh
   ${BOOTSTRAP_NODE_ID}.${SANDBOX_CA_DOMAIN}
   ```

2. Calls the provision API callback endpoint to get a Step CA fingerprint and
   certificate token.
3. Bootstraps the CA using `SANDBOX_CA_CALLBK_SNI`.
4. Generates the sandbox TLS certificate.
5. Starts certificate renewal.
6. Starts APISIX in the foreground.

## APISIX Route Provisioning

After the VPS job succeeds, `task_provision_mtls_proxy()` in
`app/rq_provision/task_provision_proxy.py` creates the external APISIX route.

It uses:

- `node_id` from `ProvisionVPS`
- the VPS public IP
- the user UID
- the sandbox WOPI token generated during cloud-init injection

The route points HTTPS traffic to the sandbox host on port `443` and uses mTLS
client verification. The route also installs auth behavior for normal sandbox
traffic, WOPI, WebDAV, and browser login redirects.

## Sandbox Manager Callback

After Docker services start, `app/sandbox_mgr/provision.py` performs a loopback
readiness check and calls back to the provision API.

It uses:

- `SANDBOX_JWT`
- `SANDBOX_PROVISION_ID`
- `SANDBOX_PROVISION_API_CALLBK_PREFIX`
- `SANDBOX_INIT_AGENTS`
- `SANDBOX_INIT_TIME_ZONE`
- `SANDBOX_INIT_LOCALE`

Before the readiness callback, `sandbox_mgr` initializes local sandbox state such
as disks, the localized tutorial disk, and Hermes' mounted `config.yaml` timezone
from these injected environment values.

`SANDBOX_INIT_LOCALE` carries the application's full BCP 47 locale tag (for
example, `zh-CN`). Tutorial translation keys and top-level directories use the
same exact locale tags.

It asks the provision API to initialize the requested agents.

This means VPS provisioning success and full sandbox readiness are separate
milestones. The VPS can exist and have a route before the sandbox manager has
finished its local initialization callback.
