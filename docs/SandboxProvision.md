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

For non-admin users, the API first tries to claim a prebuilt sandbox. If no
prebuilt node is available, it provisions a new bucket, VPS, and proxy route.

The VPS provider is selected by `CLOUD_INIT_SPEC_PROVIDER_VPS`; supported
values are `gce`, `selfhost`, and `localhost`.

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
- `/opt/sandbox/mnt/sandbox.configs/hermes/.env`
- `/opt/sandbox/mnt/sandbox.configs/hermes/config.yaml`
- `/opt/sandbox/mnt/sandbox.configs/hermes/SOUL.md`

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

After Docker services start, `app/sandbox_mgr/main.py` performs a loopback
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

For admin prebuilds, it renames the sandbox to `__prebuilt__`.

For normal users, it asks the provision API to initialize the requested agents.

This means VPS provisioning success and full sandbox readiness are separate
milestones. The VPS can exist and have a route before the sandbox manager has
finished its local initialization callback.
