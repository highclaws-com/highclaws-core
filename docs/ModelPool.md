# Model pool keys

`ModelKeys` is the source of truth for application API keys. Provisioning inserts
keys; teardown and billing set `revoked_at`.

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

APISIX's `_meta.filter` scopes `request-validation` strictly to `POST /v1/chat/completions/?$`,
ensuring `body.model` is verified while allowing bodyless requests (`GET /v1/models` and
management APIs) to pass through without schema failure.

## Replica routing and consistent hashing

`model_pool` uses `gateway.upstream_chash` with `Authorization` header hashing for session affinity.
Because `model_pool` is multi-homed (attached to both `gateway_net` and `proxy_net`), `service_discovery`
uses `GATEWAY_NETWORK_NAME` to filter task IPs specifically on `gateway_net`, preventing APISIX
from receiving unreachable database-network IPs.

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
