# New CPA model-pool setup

Two services:

- `model_pool`: one copy per node; holds provider API keys; public `/v1`.
- OAuth services (`model_oauth_1`, `model_oauth_2`, ...): one fixed copy each;
  hold OAuth logins; reachable at `http://<oauth-service>:8317`.

OAuth logins go only in the OAuth services. Never add them to `model_pool`, and
never move a login between OAuth services or behind a second copy: every copy
refreshes tokens on its own, so the credentials and the service stay stable and
fixed.

## Setup

### OAuth services

For each OAuth service:

- keep the service and its credential fixed: one copy, one schema, no moving
  logins between services;
- open its management page, replace the seed's `unset` API key with a random
  key (the pool uses it), and log in each OAuth account;
- no special cooling config; changes apply immediately and need no restart.

### Pool

Open `https://model-pool.<domain>/management.html` and delete any OAuth logins
imported there.

Set globally, once:

- strategy: round-robin (default)
- session affinity: on
- cooling: enabled (default)
- save cooldown status: on
- transient error cooldown: `1000` seconds
- request retry: `1`
- remote management: allowed
- usage statistics: enabled

Add OAuth bridges:

- one provider per OAuth API format;
- native formats use `http://<oauth-service>:8317`, OpenAI-compatible formats
  use `http://<oauth-service>:8317/v1`;
- use the OAuth service's API key;
- disable cooling on every bridge key;
- set request retry to `0`;
- set the priority.

Add direct API providers:

- add base URL and keys;
- map upstream models to client aliases; reuse an alias across providers for
  failover;
- set the priority;
- leave cooling inherited (enabled).

Request error rules:

- a plain HTTP `400` is a client fault; CPA will not cool or fail over;
- if an upstream reports a credential problem as `400`, add a rule on that
  provider: status `400`, match type "Contains text", condition is a
  distinctive part of the upstream message, action "Continue and cool down".

After any config or credential change, restart every pool replica:

```bash
docker service update --force swarm-1_model_pool
```

The management page reaches only one replica, and replicas read their config
only at startup.

## Non-default values

| Setting | Value |
| --- | --- |
| `config-version` | `8` |
| `routing.session-affinity` | `true` |
| `routing.cooldown.save-cooldown-status` | `true` |
| `routing.cooldown.transient-error-cooldown-seconds` | `1000` |
| `routing.retry.request-retry` | `1` |
| `management.allow-remote` | `true` |
| `observability.usage.usage-statistics-enabled` | `true` |
| `oauth.auth-dir` | `/tmp/cli-proxy-api/pgstore/auths` |

Cooling stays enabled (`disable-cooling: false`) and strategy stays
`round-robin`; those are CPA defaults. `save-cooldown-status` writes cooldowns
to `<pool>.cooldown_store` with the PostgreSQL store, otherwise to `.cds` files
beside auth files.

## Monitor

```bash
hc admin models monitor-pool-replicas
```

- `*` cooling enabled
- `#` currently cooling (OpenAI-compatible provider keys)
- `ok/total +retry` calls and effective retry
- `global_cooling`, `global_retry`, `global_cooldown_seconds` global values
- `config diverged` means replicas disagree; restart all pool replicas

User keys are billing-managed; never edit `access.api-keys` by hand.
