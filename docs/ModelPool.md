# Model pool keys

`ModelKeys` is the source of truth for application API keys. Provisioning inserts
keys; teardown and billing set `revoked_at`. Billing revokes a user's keys when
the subscription leaves `active`/`trialing`/`past_due` (e.g. `canceled`,
`unpaid`). Running out of quota does not revoke keys: the key sync leaves out
keys of users whose usage has reached the quota of the open billing period, and
adds them back on the next sync once the quota has room again (e.g. after
buying a model package).

## Manual keys

A manual key is not bound to any sandbox (`provision_id = 'manual-<random hex>'`,
e.g. `manual-3f9a1c0b7e2d4a56`), so sandbox
teardown and agent reloads never revoke it. Its usage is billed to the user like
a sandbox key. Issue one to a user with an active subscription:

```bash
hc admin models issue-manual-key <uid>
```

It prints the key. Each run issues a new key, so a user can hold several
unrevoked manual keys; billing revokes them, and the key sync leaves them out,
together with the user's sandbox keys.

The billing worker reads all active keys once on startup and then at the interval
defined by `MODEL_POOL_KEY_REFRESH_INTERVAL_SECONDS` in `app/billing/worker.py`,
discovers `tasks.model_pool`, and replaces each replica's entire key list with
`PUT /v0/management/api-keys`. This runs independently of usage collection.
New replicas, new keys, and revocations are synchronized on the next cycle.

A failed database read publishes nothing. A failed replica update is logged
without preventing updates to other replicas; the next cycle tries again.
During failures, replicas retain their previous keys until synchronization
succeeds.

CPA treats an empty key list as authentication disabled. When there are no
active keys, billing sends a random, undistributed key instead. On a fresh
installation, CPA starts with the template's `unset` key until billing first
synchronizes it. CPA may instead load an existing config from its PostgreSQL
store; billing overwrites its key list on the next cycle.

## Per-key usage

`ModelKeys.used_model_tokens` stores cumulative token usage per key in JSONB format,
updated by the billing worker alongside usage processing:

```sql
SELECT id, user_uid, provision_id, used_model_tokens
FROM "ModelKeys"
ORDER BY id DESC;
```

## Gateway model allowlist

`service_discovery` reads `SELECT DISTINCT model_id FROM "Models" WHERE user_uid = 1 ORDER BY model_id`
into memory and pushes it into the `model_pool` route's `request-validation`
plugin. The database is optional: if the query fails, the last known list is
kept, and before the first success no allowlist is applied.

Admin models named with a `_` prefix (e.g. `_foo`) stay in the allowlist but are
hidden from the `free_models` list, i.e. the pooled-model dropdowns. Any pool key
can still request them by `model_id`, so each must be priced in
`app/billing/model_pricing.json`.

APISIX's `_meta.filter` scopes `request-validation` strictly to `POST /v1/chat/completions/?$`,
ensuring `body.model` is verified while allowing bodyless requests (`GET /v1/models` and
management APIs) to pass through without schema failure.

## Replica routing and consistent hashing

`model_pool` uses `gateway.upstream_chash` with `Authorization` header hashing for session affinity.
Because `model_pool` is multi-homed (attached to both `gateway_net` and `proxy_net`), `service_discovery`
uses `GATEWAY_NETWORK_NAME` to filter task IPs specifically on `gateway_net`, preventing APISIX
from receiving unreachable database-network IPs.

## Management page changes across replicas

CPA keeps OAuth credentials (e.g. `claude-<id>-<email>.json`) in the
`model_pool.auth_store` table and its config (providers, routing, model
aliases) in `model_pool.config_store`, but each replica reads both tables only
once, at startup (`PostgresStore.Bootstrap` in CPA `cmd/server/main.go`). After
that, a replica serves from its local copy in `/tmp/cli-proxy-api/pgstore/`;
the periodic `full client load complete` log line re-reads that directory, not
the database. The API key list is the exception: billing pushes it to every
replica on each key-sync cycle (see above).

The management page reaches only the replica the gateway routes it to. That
replica updates its local copy and writes the row; the other replicas never see
the change. Example with 4 replicas, after adding a new Claude credential and
disabling the old one through the page:

| Replica | Old credential | New credential |
|---|---|---|
| 10.0.1.80 | enabled | missing |
| 10.0.1.81 | enabled | missing |
| 10.0.1.82 | enabled | missing |
| 10.0.1.83 | disabled | enabled |

Keys hashed to `.80`–`.82` keep hitting the old credential (e.g. Anthropic's
`429 rate_limit_error`). Writes also flow back: when `.82` refreshes the old
token, it writes its stale copy (`disabled: false`) over the row, undoing the
disable. Replicas holding the pre-refresh token then fail with `invalid grant`.

After any credential or config change in the management page, restart every
replica so each one reloads the tables:

```bash
docker service update --force swarm-1_model_pool
```

Check the stored state first (e.g. in pgweb): if a replica overwrote a disable,
fix the row's `disabled` value, then restart immediately.

To check that every replica holds the same credentials and provider keys, and
to see each replica's in-memory ok/total upstream calls and priority per credential or key
(the management page's dots, reset on restart), run:

```bash
hc admin models monitor-pool-replicas
```

A rate-limited credential that stays enabled does not fail requests after the
restart, it only costs an extra upstream call: on a 429, CPA retries the same
request on the next untried credential, for both streaming and non-streaming
requests, and session affinity never re-picks a credential already tried in
that request.

## OAuth logins in `model_pool_1`

Every replica refreshes every OAuth login it loaded, with no coordination. With
4 replicas, each one ends up holding a different token for the same login, e.g.
`claude-0d9cce7a-...json` refreshed on `.81` while `.79` still holds the
original, and the provider may revoke the login once a spent refresh token is
reused. So OAuth logins (Claude, Codex, Antigravity) live only in single-task
services such as `model_pool_1`, each with its own schema (`model_pool_1`) and
the same `app/model_pool/config.yaml` seed; `model_pool` keeps the provider API
keys and spreads them across node IPs.

`model_pool_1` runs only on the node labeled `model_pool=1`. A node holds one
`model_pool` value, so a later `model_pool_2` (label `model_pool=2`) runs on a
different node with a different egress IP. Label the node once, on a manager:

```bash
docker node update --label-add model_pool=1 <node>
```

Its public route only serves the management page and the login callbacks, e.g.
`https://model-pool-1.<domain>/management.html`; its `/v1` API is reachable
only inside the cluster at `http://model_pool_1:8317`.

One-time wiring, both in the management pages:

1. In `https://model-pool-1.<domain>/management.html`, replace the `unset`
   API key with a random key, delete the seeded provider API keys, and log in
   to each OAuth account.
2. In `https://model-pool.<domain>/management.html`, delete the OAuth
   credentials and add provider keys pointing to `http://model_pool_1:8317`
   with that key: a Claude key group for Claude models (keeps the Anthropic
   Messages format), a Codex key group for Codex models, and an
   OpenAI-compatible group for the rest. Then restart `model_pool` (see above).

A changed login in `model_pool_1` needs no restart, since its only task
already holds it.

## End-to-end testing workflow

1. **Configure an upstream provider in CPA:**
   Ensure `app/model_pool/config.yaml` contains valid credentials/endpoints for
   the test model (e.g. Gemini, DeepSeek, or Opencode).

2. **Register the model under admin (`user_uid = 1`):**
   Log in to the console as `admin@admin.local` and add the model under the
   provider (`highclaws/{model_id}`) with an arbitrary API key. Within 10 seconds,
   `service_discovery` queries `Models` for `user_uid = 1` and updates APISIX's
   allowlist.

3. **Provision a sandbox for a stable key:**
   Log in as a user (e.g. `test@test.local`) and provision a test sandbox. This
   inserts a persistent key into `ModelKeys`, which the billing worker syncs to
   CPA (avoiding the 30-second random fallback key used when `ModelKeys` is empty).

4. **Positive test (allowed model):**
   ```bash
   curl -k -i -H "Authorization: Bearer <sandbox_key>" \
     -H "Content-Type: application/json" \
     -d '{"model": "gemini-3.8-flash-high", "messages": [{"role": "user", "content": "hi"}]}' \
     https://model-pool.testbench.test/v1/chat/completions
   ```
   Returns `HTTP/2 200` with the model completion from the upstream provider.

5. **Negative test (unauthorized model):**
   Revise the payload to request an unregistered model:
   ```bash
   curl -k -i -H "Authorization: Bearer <sandbox_key>" \
     -H "Content-Type: application/json" \
     -d '{"model": "unauthorized-expensive-model", "messages": [{"role": "user", "content": "hi"}]}' \
     https://model-pool.testbench.test/v1/chat/completions
   ```
   APISIX intercepts the request at the perimeter and returns `HTTP/2 403 model not allowed`
   without forwarding to CPA.
