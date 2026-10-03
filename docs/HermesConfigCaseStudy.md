# Sandbox Configuration Propagation

Timezone and locale illustrate the two paths used to configure a sandbox.
The central provision service remains the owner of user-triggered runtime
updates; clients do not call the sandbox manager directly for these settings.

## Fresh sandbox

`POST /provision/api/v1/job/{tier}/{name}` accepts optional `timezone` and
`locale` query parameters. For a newly provisioned VM, `rq_provision` passes
them to the VPS task and cloud-init renders them into the sandbox environment.

At first startup, `sandbox_mgr` applies the initial values before reporting the
sandbox ready:

- timezone updates Hermes configuration and the browser timezone files;
- locale initializes the localized tutorial worktree.

## Runtime update

The console calls the authenticated central endpoint:

```text
POST /provision/api/v1/sandbox/timezone/{provision_id}
```

`rq_provision` verifies sandbox ownership, enqueues a `SandboxReload` job, and
relays the payload to:

```text
POST https://<sandbox-host>/mgr/api/v1/reload/timezone
```

The sandbox manager updates Hermes' timezone and restarts `sandbox_env` and the
supervised Chromium process concurrently. It does not recreate `web_browser`,
because `devtool_proxy` shares that container's network namespace.

The current timezone can be read from:

```text
GET /mgr/api/v1/timezone
```

Locale is supplied during provisioning and applied at startup.

## Ownership rule

Use the central provision API when a setting is initiated by the console. It
owns sandbox authorization, workload guarding, job tracking, and retries. The
sandbox-manager endpoints are the internal execution layer used by provision
jobs and trusted sandbox traffic.
