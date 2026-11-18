# Model Proxy

The model proxy gives sandbox clients one internal OpenAI-compatible endpoint
while keeping upstream credentials out of Hermes.

## Request flow

```text
Hermes or curl
  -> sandbox_model_proxy:18790
  -> resolve virtual key
  -> scan/redact request
  -> select upstream and inject its credential
  -> forward request
  -> translate provider-specific responses when required
  -> scan/redact response and update stats.json
  -> client
```

`sandbox_model_proxy` runs unmodified ClawShell.

The proxy reads:

- `app/sandbox_model_proxy/clawshell.toml`: upstream URLs and key mappings;
- `secrets/models/`: OAuth credentials;
- `${SANDBOX_MNT_ROOT}/clawshell/stats.json`: persisted request and token
  counters on the sandbox host.

`sandbox_mgr` reports saved model usage plus the current `stats.json` counters.
On every agent update it stops ClawShell, adds the counters to `history.json`,
resets `stats.json`, and starts ClawShell again. Billing does not use these
counters; it counts pooled-model usage in the model pool
(see `docs/BillingAndQuota.md`).

## Routing

Clients authenticate with a virtual key, not the provider's real credential:

```http
Authorization: Bearer vk-provider-name
```

A static mapping in `clawshell.toml` has this shape:

```toml
[upstream]
provider_url = "https://provider.example.com"

[[keys]]
virtual_key = "vk-provider-name"
real_key = "unset"
provider = "openai:provider_url"
```

The value before `:` selects the wire/authentication behavior. The optional
value after `:` selects a custom URL from `[upstream]`. The proxy appends the
incoming path, such as `/v1/chat/completions`, to that base URL.

OAuth mappings use `auth = "oauth"` and an `oauth_provider` instead of a
`real_key`. Provider adapters may rewrite paths or translate request and
response formats. For example, the Codex adapter presents Chat Completions to
Hermes while using the upstream Responses API. The xAI adapter (`vk-xai-oauth`)
passes Chat Completions through to `api.x.ai` unchanged.

As in Hermes, each OAuth provider has one login per sandbox
(`${SANDBOX_MNT_ROOT}/oauth/codex.json`, `${SANDBOX_MNT_ROOT}/oauth/xai.json`).

The management console and `sandbox_mgr` normally configure the selected model
and credential. Do not commit a populated `real_key`.

### Add a model provider

1. Add a token-authenticated entry to `modelProviderOptions` in
   `app/ui_console/src/ConnectorsView.vue`, with `api_token` and `model_id` fields.
   The console stores the token as `key: {key: "..."}` in the `Models` row.
2. Add the provider icon to `app/ui_console/src/assets/` and map it in
   `ConnectorsView.vue`, `SandboxView.vue`, and
   `components/CreateSandboxDialog.vue`.
3. Add its upstream URL and `vk-{provider}` template to
   `app/sandbox_model_proxy/clawshell.toml`. For example, Command Code uses
   `https://api.commandcode.ai/provider` with
   `provider = "openai:commandcode_base_url"`. An incoming
   `/v1/chat/completions` becomes `/provider/v1/chat/completions` upstream.
   `app/sandbox_mgr/file_config.py` reads this template to create each agent's
   `vk-profile-{profile}` mapping with that agent's credential.
4. Refresh `secrets/models/context.json` using
   `hc admin models fetch-shared-models`, which runs
   `scripts/update_models.py`, then apply it with `hc admin deploy --model-listing`.
   Providers listed in models.dev are matched by upstream URL.

### CPA request header passthrough memo

CLIProxyAPI does not automatically copy arbitrary client request headers to an
OpenAI-compatible upstream. Providers such as OpenCode Go require
`x-opencode-session` for session routing and prompt caching, so configure the
corresponding `openai-compatibility` provider to copy it explicitly:

```yaml
openai-compatibility:
  - name: "opencode-go"
    # Existing base-url, keys, and models...
    headers:
      x-opencode-session: "$x-opencode-session"
```

The `$` value means to read the named header from the incoming client request
and send that value to the upstream. Without `$`, the configured value is sent
as a fixed header value for every request.

The global `passthrough-headers` setting is unrelated: it controls whether
upstream response headers are returned to downstream clients, not whether
client request headers are forwarded upstream.

## Test the proxy

Run these commands from the repository root. The matching provider credential
must already be configured in `clawshell.toml` or its OAuth secret file.

### Start only the proxy

```bash
source ./config.local.env
virtual_key="vk-opencode-go"
model_id="glm-5.2"

docker compose -f sandbox_server.yml -p "$BOOTSTRAP_NODE_ID" \
  up -d --build --no-deps --wait sandbox_model_proxy
```

### List models

```bash
docker compose -f sandbox_server.yml -p "$BOOTSTRAP_NODE_ID" \
  exec -T sandbox_model_proxy \
  curl --fail-with-body -sS \
    http://127.0.0.1:18790/v1/models \
    -H "Authorization: Bearer ${virtual_key}"
```

Some providers expose a nonstandard model-list route. Use the path required by
that provider while keeping the same proxy address and virtual key.

### Test a non-streaming completion

```bash
request_body="$(
  printf '{"model":"%s","messages":[{"role":"user","content":"Reply with exactly: MODEL_PROXY_OK"}],"stream":false}' \
    "$model_id"
)"

docker compose -f sandbox_server.yml -p "$BOOTSTRAP_NODE_ID" \
  exec -T sandbox_model_proxy \
  curl --fail-with-body -sS \
    http://127.0.0.1:18790/v1/chat/completions \
    -H "Authorization: Bearer ${virtual_key}" \
    -H 'Content-Type: application/json' \
    -d "$request_body"
```

A successful response is a JSON Chat Completion whose assistant message
contains `MODEL_PROXY_OK`.

### Test streaming

```bash
request_body="$(
  printf '{"model":"%s","messages":[{"role":"user","content":"Reply with exactly: MODEL_PROXY_STREAM_OK"}],"stream":true}' \
    "$model_id"
)"

docker compose -f sandbox_server.yml -p "$BOOTSTRAP_NODE_ID" \
  exec -T sandbox_model_proxy \
  curl --fail-with-body -sS -N \
    http://127.0.0.1:18790/v1/chat/completions \
    -H "Authorization: Bearer ${virtual_key}" \
    -H 'Content-Type: application/json' \
    -d "$request_body"
```

A successful streaming response contains SSE `data:` records and terminates
normally.

## Common failures

- Local `401 Unknown API key`: the virtual key is absent from
  `clawshell.toml`.
- Upstream `401` or `403`: the mapped real credential is missing, invalid, or
  lacks access.
- Upstream `404`: the base URL, request path, or model API mode is wrong.
- Upstream `400`: inspect the returned body and proxy logs for unsupported
  request fields.
- Raw SSE returned for a non-streaming request: the provider adapter or
  response translation does not match that route.
