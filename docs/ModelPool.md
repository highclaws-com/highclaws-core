# New CPA model-pool setup

Two services:

- `model_pool`: one copy per node; holds provider API keys; public `/v1`.
- OAuth services (`model_oauth_1`, `model_oauth_2`, ...): optional; one fixed
  copy each; hold OAuth logins; reachable at `http://<oauth-service>:3430`.

OAuth logins go only in the OAuth services. Never add them to `model_pool`, and
never move a login between OAuth services or behind a second copy: every copy
refreshes tokens on its own, so the credentials and the service stay stable and
fixed.

## Setup

### OAuth services

For each OAuth service:

- keep the service and its credential fixed: one copy, no moving logins between
  services;
- open its management page, set an API key (the pool uses it), and log in each
  OAuth account;
- set Settings -> Models -> Advanced -> "Start a held stream after" to "Never".
  Otherwise an upstream that takes over 3 s to refuse (e.g. `429` "Credits
  exhausted") reaches the pool as an error inside a `200` stream, which the pool
  passes to the user instead of failing over. Request error rules cannot fix
  this;
- changes apply immediately and need no restart.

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
- native formats use `http://<oauth-service>:3430`, OpenAI-compatible formats
  use `http://<oauth-service>:3430/v1`;
- use the OAuth service's API key;
- disable cooling on every bridge key;
- set request retry to `0`;
- set the priority.

To also pool a bridge into a shared alias (e.g. `highclaws-pro`) with cooling,
add a second entry for the same OAuth service: the first keeps
`disable-cooling: true` and serves direct model names; the second leaves
cooling enabled and carries the pooled aliases.

Give the second entry its own API key on the OAuth service. CPA silently drops a `gemini` entry whose api-key,
base URL, proxy URL, prefix, headers and connection pool all equal an earlier
one; `disable-cooling`, models and priority do not count. The dropped entry's
aliases vanish with no error, so the alias never fails over to it. `codex` and
`openai-compatibility` entries are not deduplicated. Check the replica log
after a reload: `N Gemini API keys` must match the entries in the config.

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
  distinctive part of the upstream message, action "Continue and cool down";
- a plain HTTP `429` quota error is not covered by
  `transient-error-cooldown-seconds` (that setting only covers 408 and
  5xx/timeouts); CPA cools the key by its own quota backoff, which starts
  around 1 s and doubles per repeated failure up to a 30 min cap, so the key
  re-fails long before a multi-day quota window resets;
- an upstream that is itself a pool (e.g. an OAuth bridge) answers an
  exhausted quota with `429` `model_cooldown` and a `Retry-After` header of
  the real reset time (can be days), but the Gemini path drops that hint, so
  add a rule on the bridge key: status `429`, match type "Contains text",
  condition a distinctive part of the message (e.g. "quota reached"), action
  "Continue and cool down". The key is then force-cooled by CPA's own backoff
  and the request fails over instead of dying immediately.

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
- `#` currently cooling (provider keys, OpenAI-compatible keys, and OAuth files)
- `ok/total +retry` calls and effective retry
- `global_cooling`, `global_retry`, `global_cooldown_seconds` global values
- `config diverged` means replicas disagree; restart all pool replicas

If an alias reports `all credentials are cooling down`, compare the
`N of N candidate(s) ... (providers=...)` list in the replica log with the
config. A provider missing from that list was dropped at load time (see the
`gemini` dedup rule above), not cooled.

User keys are billing-managed; never edit `access.api-keys` by hand.
