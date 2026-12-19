# HighClaws Core - External API Documentation

This document summarizes the production HTTP APIs implemented by HighClaws Core (including checked-out submodules), grouped by service and showing the external authentication requirements enforced by the APISIX gateways and the upstream service.

The paths below are the client-visible paths after gateway routing. Static SPA fallbacks, framework-generated FastAPI `/docs`, `/redoc`, and `/openapi.json` routes, test-only services, the full API surfaces of third-party images such as Grafana, RQ Dashboard, Collabora, and PostgreSQL, and endpoints reachable only on the internal service network are outside this document.

Authentication labels used below:

- **JWT**: the central gateway validates the `JWT_Token` cookie and supplies `X-User-Uid` to the upstream.
- **JWT (Owner)**: the per-sandbox gateway additionally verifies that the JWT user owns the sandbox.
- **Bearer key / provider signature**: the upstream service performs an additional authentication check after gateway routing.

Successful model-context reads can be cached publicly for five minutes. Model-pool catalog reads use `Cache-Control: no-cache` and require revalidation before reuse. Billing plans, provisioning tiers, and connector schemas can be cached publicly for one hour. Sandbox browser favicons can be cached privately for one hour.

---

## 1. Authentication & Identity Service (`/auth`)

Defined in: [authd.js](../app/auth/authd.js)

These routes run on the central server and handle user registration, logins, and session validation.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/auth/` | None (Public) | Returns the authentication service status page. |
| **GET** | `/auth/oauth2/:provider` | None (Public) | Initiates OAuth2 flow with the specified provider (e.g. `google`, `github`). Supports query parameter `next` for redirects. |
| **GET** | `/auth/oauth2/:provider/callback` | None (Public) | Callback URL for OAuth2 provider. Issues JWT cookie and redirects to `next`. |
| **GET** | `/auth/ip` | None (Public) | Returns the requester's IP address. |
| **GET** | `/auth/session` | **JWT** | Retrieves session details for the logged-in user (validated via Express middleware). |
| **GET** | `/auth/code` | **JWT** | Returns the current authenticated user's short account code. |
| **GET** | `/auth/profile` | **JWT** | Retrieves the user profile and all linked accounts (validated via Express middleware). |
| **GET** | `/auth/challenge` | None (Public) | Generates a Proof of Work (PoW) challenge for rate limiting. |
| **POST** | `/auth/email` | PoW (Public) | Requests a verification email with a 6-digit login/bind code. Requires a PoW challenge response. |
| **POST** | `/auth/login` | None (Public) | Logs in the user. Supported methods: `email_and_password` or `email_and_verify`. |
| **POST** | `/auth/bind` | **JWT** | Binds/updates the email or password on the user's account (validated via Express middleware). |
| **POST** | `/auth/logout` | None (Public) | Clears the `JWT_Token` cookie. |

---

## 2. Billing & Subscriptions Service (`/billing`)

Defined in: [main.py](../app/billing/main.py)

Exposed on the central server. The gateway enforces JWT validation on all paths under `/billing/api/*`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/billing/webhook/stripe` | Stripe signature | Verifies `Stripe-Signature` and processes the webhook event. |
| **GET** | `/billing/public/plans` | None (Public) | Lists all available subscription plans. |
| **GET** | `/billing/api/v1/quota/free-model` | **JWT** | Returns current-period model usage, quota, pricing, and the extra model package multiplier. |
| **GET** | `/billing/api/v1/usage/sandbox/{provision_id}` | **JWT** | Returns one sandbox's current-period model usage, its cost in microdollars, and pricing. |
| **GET** | `/billing/api/v1/subscription` | **JWT** | Gets the current user's active/intended plans and usage. |
| **GET** | `/billing/api/v1/invoices` | **JWT** | Lists Stripe invoices for the logged-in user. |
| **GET** | `/billing/api/v1/quota/vps` | **JWT** | Gets total allowed VPS units. |
| **GET** | `/billing/api/v1/quota/vps/free-trial-usage` | **JWT** | Checks free trial usage limits (in seconds). |
| **GET** | `/billing/api/v1/quota/storage` | **JWT** | Checks JFS/S3 storage usage limits (in cents). |
| **GET** | `/billing/api/v1/auto_cancel` | **JWT** | Gets current auto-cancel preference. |
| **PUT** | `/billing/api/v1/auto_cancel` | **JWT** | Updates auto-cancel preference. |
| **DELETE**| `/billing/api/v1/subscription` | **JWT** | Cancels subscription (Graceful or Immediate). |
| **POST** | `/billing/api/v1/plan/{plan_id}` | **JWT** | Switches subscription plan. |
| **POST** | `/billing/api/v1/model-package` | **JWT** | Returns a Stripe Checkout URL to buy whole-dollar extra model quota for the current billing period. |
| **POST** | `/billing/api/v1/delete_account` | **JWT** | Clears account data and terminates user (if no active subscription). |

---

## 3. Sandbox Provisioning Service (`/provision`)

Defined in: [main.py](../app/rq_provision/main.py)

Exposed on the central server. The gateway enforces JWT validation on all paths under `/provision/api/*`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/provision/public/tiers` | None (Public) | Lists the tiers a sandbox can be created with: units, vCPUs, and memory of each. |
| **POST** | `/provision/api/v1/job/{tier}/{name}` | **JWT** | Enqueues a sandbox provisioning job. |
| **GET** | `/provision/api/v1/job/{job_id}` | **JWT** | Checks the status and progress of a background provisioning task. |
| **GET** | `/provision/api/v1/provisions` | **JWT** | Lists all sandboxes owned by the user. |
| **GET** | `/provision/api/v1/provision/{provision_id}` | **JWT** | Returns one sandbox, as an item of `/provisions`; `404` if none. |
| **GET** | `/provision/api/v1/provision-by-name/{name}` | **JWT** | Returns the newest sandbox with this name, as an item of `/provisions`; `404` if none. |
| **DELETE**| `/provision/api/v1/provision/{provision_id}` | **JWT** | Enqueues a teardown task to destroy a sandbox instance. Returns `409` while one of its creation jobs is running. |
| **GET** | `/provision/api/v1/progress/{provision_id}` | **JWT** | Proxies provisioning details from the nodes. |
| **GET** | `/provision/api/v1/sandbox/usage/{provision_id}` | **JWT** | Returns recent CPU and memory utilization samples from Prometheus for an owned sandbox. |
| **POST** | `/provision/api/v1/sandbox/model-cap/{provision_id}` | **JWT** | Sets the owned sandbox's model spending cap. Send `{"model_cap_dollars": 10}` for a $10 cap or `{"model_cap_dollars": null}` to clear it. Accepts nonnegative whole dollars. |
| **GET** | `/provision/api/v1/sandbox/reload/{provision_id}`| **JWT** | Returns the row IDs of the `Models`, `Connectors`, or `Passwords` presets (query `table`) bound to an agent profile (query `profile_id`). |
| **PUT** | `/provision/api/v1/sandbox/{table}/{provision_id}`| **JWT** | Replaces the connector (`table=connectors`) or password manager (`table=passwords`) bindings of the given agent profiles. |
| **GET** | `/provision/api/v1/sandbox/agents/{provision_id}` | **JWT** | Lists agent profiles. |
| **PUT** | `/provision/api/v1/sandbox/agents/{provision_id}` | **JWT** | Reconciles all agent profiles and model assignments; an agent's optional `model_id` overrides its model row's, except on the admin's shared rows. |
| **PUT** | `/provision/api/v1/sandbox/persona/{provision_id}`| **JWT** | Updates the AI agent persona. |
| **POST** | `/provision/api/v1/sandbox/timezone/{provision_id}`| **JWT** | Updates the sandbox timezone. |
| **GET** | `/provision/api/v1/sandbox/binding/{table}` | **JWT** | Returns the newest live sandbox with `Models`, `Connectors`, or `Passwords` bindings, its host, and the bound names. |
| **GET** | `/provision/api/v1/orphan-bkt` | **JWT** | Lists orphaned S3/JFS buckets (paginated) and whether storage slots are full (running sandbox units + orphan backups >= `total_vps_units`). |
| **DELETE**| `/provision/api/v1/orphan-bkt/{provision_id}` | **JWT** | Deletes an orphaned bucket. |
| **POST** | `/provision/api/v1/sandbox/rename/{provision_id}/{new_name}` | **JWT** | Renames a sandbox. |
| **GET** | `/provision/api/v1/certs_token/{subject}` | **JWT** | Obtains step-ca cert token for mTLS. |
| **GET** | `/provision/api/v1/jwt/{user_uid}` | **JWT (Admin)** | Generates a sandbox JWT. Admin role required (UID=1). |

---

## 4. Models & Connectors Configuration (`/connectors`)

These are reusable credential presets, saved so users need not re-enter
credentials whenever they configure a sandbox. Creating, editing, or deleting
a preset must never update a sandbox. Only explicitly applying a configuration
from SandboxView updates that sandbox.

Defined in: [main.py](../app/connectors/main.py), [schema.py](../app/connectors/schema.py), & [weixin_plugin.py](../app/connectors/weixin_plugin.py)

The central gateway requires a JWT under `/connectors/api/*`. The metadata under `/connectors/public/*` is public.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/connectors/api/v1/models` | **JWT** | Registers a model configuration (OpenAI, Anthropic, etc.). |
| **GET** | `/connectors/api/v1/models` | **JWT** | Lists all model configurations registered by the user. |
| **GET** | `/connectors/api/v1/free_models` | **JWT** | Lists model configurations registered under public user (UID=1). |
| **POST** | `/connectors/api/v1/models/ids` | **JWT** | Lists the model IDs at the `/v1/models` of `provider`, or of `custom_base_url`, using `api_key`; fetched through Smokescreen. |
| **GET** | `/connectors/api/v1/models/{row_id}/ids` | **JWT** | Lists the model IDs of the caller's saved model row, using its stored key (the access token for OAuth rows, which may have expired). |
| **POST** | `/connectors/api/v1/models/test` | **JWT** | Sends a short request to `model_id` at the same base URL as `/models/ids`, through Smokescreen: a chat completion, or a Responses request when `api_mode` is `codex_responses`. Returns `ok`, or 502 with the upstream error. |
| **POST** | `/connectors/api/v1/models/oauth/start` | **JWT** | Starts an OAuth login for `provider` (`openai-codex` or `xai-oauth`); returns the sign-in `url`, plus `user_code` for xAI's device login. |
| **POST** | `/connectors/api/v1/models/oauth/{session_id}/finish` | **JWT** | Ends the login: Codex exchanges the pasted `callback_url`, xAI checks the device approval. Returns `pending`, or `confirmed` with the model `key`. |
| **POST** | `/connectors/api/v1/models/oauth/ids` | **JWT** | Lists the model IDs of `provider` (`openai-codex` or `xai-oauth`) using the signed-in `access_token`. |
| **POST** | `/connectors/api/v1/models/oauth/test` | **JWT** | Sends a short request to `model_id` using `access_token`; returns `ok`, or 502 with the upstream error. |
| **DELETE**| `/connectors/api/v1/models/{row_id}` | **JWT** | Deletes a model preset; sandboxes are not updated. |
| **POST** | `/connectors/api/v1/connectors` | **JWT** | Registers a messaging connector configuration (WeChat, Feishu). |
| **GET** | `/connectors/api/v1/connectors` | **JWT** | Lists all connector configurations registered by the user. |
| **DELETE**| `/connectors/api/v1/connectors/{row_id}` | **JWT** | Deletes a connector preset; sandboxes are not updated. |
| **POST** | `/connectors/api/v1/passwords` | **JWT** | Registers a password manager configuration (1Password, Bitwarden). |
| **GET** | `/connectors/api/v1/passwords` | **JWT** | Lists all password manager configurations registered by the user. |
| **DELETE**| `/connectors/api/v1/passwords/{row_id}` | **JWT** | Deletes a password manager preset; sandboxes are not updated. |
| **POST** | `/connectors/api/v1/prompts/persona` | **JWT** | Stores a recent system prompt configuration. |
| **GET** | `/connectors/api/v1/prompts/persona` | **JWT** | Returns recent persona prompts. |
| **PATCH** | `/connectors/api/v1/rename/{table}/{row_id}/name`| **JWT** | Renames a model, connector, or password manager entry (`table` is `models`, `connectors`, or `passwords`). |
| **POST** | `/connectors/api/v1/connectors/weixin/qr/start` | **JWT** | Generates WeChat QR code login session. |
| **GET** | `/connectors/api/v1/connectors/weixin/qr/{session_id}.svg`| **JWT** | Renders WeChat login QR code as SVG. |
| **GET** | `/connectors/api/v1/connectors/weixin/qr/{session_id}/status`| **JWT** | Polls scan status (wait, scanned_but_redirect, confirmed). |
| **GET** | `/connectors/api/v1/connectors/weixin/qr/{session_id}/key`| **JWT** | Retrieves OAuth credentials after confirmation. |
| **GET** | `/connectors/public/model-context` | None (Public) | Returns public model-context metadata used by clients. |
| **GET** | `/connectors/public/schema/{kind}` | None (Public) | Lists the providers accepted for `kind` (`models`, `connectors`, or `passwords`) and the fields of a create request for each. Create requests are validated against it. |

### Persona History: Convenience, Not Exact Ranking

**History helps users reuse prompts; it is not a search-ranking system.**
Prompts left unedited for a long time should fall below recently edited and
saved prompts. That is the ordering requirement.

- **Order within the same saved batch does not matter.** Do not track keystroke
  order to rank prompts within a batch.
- Editing a prompt and then restoring its original text still counts as an
  edit and may bump it in history when saved. **This is an intentional tradeoff
  for simpler logic, not a bug.** No original-text comparison is required.

---

## 5. Admission & Waitlist Service (`/admission`)

Defined in: [main.py](../app/admission/main.py)

Exposed on the central server. The gateway enforces JWT validation on all paths under `/admission/api/*`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/admission/api/v1/code/redeem` | **JWT** | Redeems invite code: trial-hour bonus on the subscription, model-quota bonus for the current billing period. |
| **GET** | `/admission/api/v1/code/validate/{invite_code}`| **JWT** | Validates invitation code status. |
| **GET** | `/admission/api/v1/waitlist/emails` | **JWT** | Lists user's verified waitlist destinations. |
| **PUT** | `/admission/api/v1/waitlist` | **JWT** | Joins waitlist queue with priority boost options. |
| **DELETE**| `/admission/api/v1/waitlist` | **JWT** | Removes user from waitlist. |
| **POST** | `/admission/api/v1/host/toggle-status/{host}` | **JWT (Admin)** | Toggle host status (Admin only). |
| **DELETE**| `/admission/api/v1/host/{host}` | **JWT (Admin)** | Deletes host (Admin only). |
| **GET** | `/admission/api/v1/host/state` | **JWT (Admin)** | Gets host resource allocation/usage state (Admin only). |
| **POST** | `/admission/api/v1/code/generate` | **JWT (Admin)** | Generates an invite code (Admin only). |
| **GET** | `/admission/api/v1/general_availability` | **JWT** | Gets general availability and the current user's waitlist status. Supports `quick_check`. |

---

## 6. Sandbox Internal Manager (`/mgr`)

Defined in: [app/sandbox_mgr](../app/sandbox_mgr/); [main.py](../app/sandbox_mgr/main.py)
includes the router of each module.

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/mgr/*`.
- **Authentication**: **JWT (Sandbox Owner only)**. The sandbox gateway verifies the client's JWT cookie and checks that the user ID matches the sandbox owner.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/mgr/api/v1/ready` | **JWT (Owner)** | Readiness probe for JFS mount and server. |
| **POST** | `/mgr/api/v1/restart` | **JWT (Owner)** | Restarts the agent container. Returns `409` while provisioning is still in progress. |
| **GET** | `/mgr/api/v1/overview` | **JWT (Owner)** | Aggregates the agent image, home page, worktrees, browser tabs, desktop, reverse SSH tunnel, databases, agents, initialization, search, connectors, model usage, and scheduled-task unread count. |
| **GET** | `/mgr/api/v1/disks` | **JWT (Owner)** | Lists JuiceFS worktree folders. |
| **POST** | `/mgr/api/v1/disk/{name}` | **JWT (Owner)** | Creates a new worktree directory. |
| **POST** | `/mgr/api/v1/clone/{old}/{new}` | **JWT (Owner)** | Clones a worktree folder. |
| **POST** | `/mgr/api/v1/rename/{old}/{new}` | **JWT (Owner)** | Renames a worktree folder. |
| **DELETE**| `/mgr/api/v1/disk/{name}` | **JWT (Owner)** | Removes a worktree folder. |
| **GET** | `/mgr/api/v1/rsync/token` | **JWT (Owner)** | Retrieves the active rsync token. |
| **POST** | `/mgr/api/v1/rsync/token` | **JWT (Owner)** | Rotates the rsync token and restarts the file-access services that consume it. |
| **GET** | `/mgr/api/v1/ssh/clients` | **JWT (Owner)** | Lists the reverse SSH tunnel clients with their sandbox port and whether each is connected. |
| **POST** | `/mgr/api/v1/ssh/clients` | **JWT (Owner)** | Adds a client by `name` if new and returns its private key, the tunnel server public host key, and its port. |
| **POST** | `/mgr/api/v1/ssh/clients/{name}/key` | **JWT (Owner)** | Rotates a client's key, drops that client's tunnel sessions, and returns the new key. |
| **DELETE**| `/mgr/api/v1/ssh/clients/{name}` | **JWT (Owner)** | Removes a client and drops its tunnel sessions. |
| **GET** | `/mgr/api/v1/browser/tabs` | **JWT (Owner)** | Lists CDP browser tabs. |
| **DELETE**| `/mgr/api/v1/browser/tabs` | **JWT (Owner)** | Closes all current page tabs and opens one blank tab. |
| **PUT** | `/mgr/api/v1/browser` | **JWT (Owner)** | Starts or restarts the browser and CDP proxy services. |
| **DELETE** | `/mgr/api/v1/browser` | **JWT (Owner)** | Stops the browser and CDP proxy services. |
| **PUT** | `/mgr/api/v1/guacamole` | **JWT (Owner)** | Starts the optional Guacamole desktop service. |
| **DELETE** | `/mgr/api/v1/guacamole` | **JWT (Owner)** | Stops the optional Guacamole desktop service. |
| **GET** | `/mgr/api/v1/browser/egress-connect` | **JWT (Owner)** | Returns WireGuard peer, handshake, and SOCKS health state for browser egress. |
| **POST** | `/mgr/api/v1/browser/egress-connect` | **JWT (Owner)** | Registers or replaces the client WireGuard public key. Omit `preshared_key` to keep the same peer's key or send `""` to clear it. |
| **GET** | `/mgr/api/v1/browser/egress-switch` | **JWT (Owner)** | Returns whether browser egress is routed through the client. |
| **PUT** | `/mgr/api/v1/browser/egress-switch` | **JWT (Owner)** | Enables browser egress through the registered client SOCKS proxy. |
| **DELETE** | `/mgr/api/v1/browser/egress-switch` | **JWT (Owner)** | Disables client-routed browser egress. |
| **GET** | `/mgr/api/v1/backups` | **JWT (Owner)** | Lists profile backups newest first as `{name, timestamp}` objects; `timestamp` is the file's UTC modification time. Requires `kind=agents` or `kind=browser`; optional `recent_k` limits the returned array (default and maximum 10, minimum 0). |
| **PUT** | `/mgr/api/v1/browser/backup` | **JWT (Owner)** | Backs up the browser profile to `browser-profile.bkup.<YYYYMMDD-HHMMSS>.zip` in the worktrees root, and keeps only the newest `retention` backups (see `auto-backup`). A running browser is stopped during the backup and started again afterwards. Returns `202` if the backup is still running after 10s (it continues), `409` if a previous one is still running. |
| **PUT** | `/mgr/api/v1/browser/restore` | **JWT (Owner)** | Replaces the browser profile with the backup zip `name` in the worktrees root. A running browser is stopped during the restore and started again afterwards. |
| **POST** | `/mgr/api/v1/db/{name}` | **JWT (Owner)** | Creates a user Postgres database and credentials. The default per-sandbox limit is two databases. |
| **DELETE**| `/mgr/api/v1/db/{name}` | **JWT (Owner)** | Deletes user Postgres database. |
| **GET** | `/mgr/api/v1/db` | **JWT (Owner)** | Lists custom databases. |
| **GET** | `/mgr/api/v1/agents` | **JWT (Owner)** | Lists agent profiles. |
| **PUT** | `/mgr/api/v1/reload/agents` | **JWT (Owner)** | Reconciles all agent profiles and model assignments. |
| **PUT** | `/mgr/api/v1/agents/backup` | **JWT (Owner)** | Backs up all agent profiles to `agents-profile.bkup.<YYYYMMDD-HHMMSS>.zip` in the worktrees root, and keeps only the newest `retention` backups (see `auto-backup`). Returns `202` if the backup is still running after 10s (it continues), `409` if a previous one is still running. |
| **GET** | `/mgr/api/v1/{kind}/auto-backup` | **JWT (Owner)** | Returns the backup settings of `kind` (`agents`, `browser` or `databases`): `enabled`, `interval_hours` (default 6) and `retention` (default 3). The browser has no scheduled backup, so only its `retention` applies. |
| **PUT** | `/mgr/api/v1/{kind}/auto-backup` | **JWT (Owner)** | Replaces the backup settings of `kind`; `interval_hours` is 1-170 and `retention` is 1-5. |
| **PUT** | `/mgr/api/v1/agents/restore` | **JWT (Owner)** | Restores all agent profiles from the backup zip `name` in the worktrees root, and removes every agent's model and messaging apps. The agents are stopped while the restore runs. |
| **GET** | `/mgr/api/v1/connectors` | **JWT (Owner)** | Lists an agent profile's connector configs. |
| **PUT** | `/mgr/api/v1/reload/connectors` | **JWT (Owner)** | Replaces the connector configs of the given agent profiles. |
| **GET** | `/mgr/api/v1/passwords` | **JWT (Owner)** | Lists an agent profile's password manager configs. |
| **PUT** | `/mgr/api/v1/reload/passwords` | **JWT (Owner)** | Replaces the password manager configs of the given agent profiles. |
| **GET** | `/mgr/api/v1/timezone` | **JWT (Owner)** | Gets active timezone. |
| **POST** | `/mgr/api/v1/reload/timezone` | **JWT (Owner)** | Applies new timezone. |
| **GET** | `/mgr/api/v1/prompt/persona` | **JWT (Owner)** | Gets the system prompts of all agent profiles. |
| **PUT** | `/mgr/api/v1/prompt/persona` | **JWT (Owner)** | Sets the system prompts of the given agent profiles. |

---

## 7. File API & Collabora WOPI (`/file-api`)

Defined in: [server.js](../app/file_api/server.js), [wopi.js](../app/file_api/wopi.js), [multer.js](../app/file_api/multer.js), & [hls.js](../app/file_api/hls.js)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/file-api/*`.

The same file API is also routed at `/file-api-bkup/*` against the preserved backup mount. Its read endpoints have the same contract; write operations are not supported by the read-only backup mount. The special gateway WOPI-token bypass applies only to `/file-api/wopi/*`, not `/file-api-bkup/wopi/*`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/file-api/api/healthz` | **JWT (Owner)** | Returns `{ "ok": true }` when the file API process is available. |
| **GET** | `/file-api/api/files` | **JWT (Owner)** | Reads a sorted list of files (paginated). |
| **GET** | `/file-api/api/locate` | **JWT (Owner)** | Locates a specific file within paginated lists. |
| **GET** | `/file-api/api/file/content` | **JWT (Owner)** | Downloads file content. |
| **PUT** | `/file-api/api/file/content` | **JWT (Owner)** | Saves a file directly via binary stream. |
| **POST** | `/file-api/api/folders` | **JWT (Owner)** | Creates a new subfolder. |
| **POST** | `/file-api/api/file/rename` | **JWT (Owner)** | Renames a file or folder. |
| **POST** | `/file-api/api/file/move` | **JWT (Owner)** | Moves a file/folder. |
| **POST** | `/file-api/api/file/copy` | **JWT (Owner)** | Copies a file/folder. |
| **DELETE**| `/file-api/api/file` | **JWT (Owner)** | Deletes a file/folder. |
| **POST** | `/file-api/api/upload` | **JWT (Owner)** | Uploads a file (multipart format). |
| **GET** | `/file-api/api/file/playback/start` | **JWT (Owner)** | Triggers transcoding of video to HLS. |
| **GET** | `/file-api/api/file/playback/status`| **JWT (Owner)** | Checks video playback ready status. |
| **POST** | `/file-api/api/file/playback/stop` | **JWT (Owner)** | Halts video transcoding. |
| **GET** | `/file-api/api/file/hls/:name` | **JWT (Owner)** | Serves `.m3u8` playlist and `.ts` video chunks. |
| **GET** | `/file-api/wopi/files/:id` | **WOPI Token** | Checks WOPI file metadata. Bypasses JWT, requires `Authorization: Bearer <wopi_token>`. |
| **POST** | `/file-api/wopi/files/:id` | **WOPI Token** | Performs locks/unlocks. Bypasses JWT, requires `Authorization: Bearer <wopi_token>`. |
| **GET** | `/file-api/wopi/files/:id/contents` | **WOPI Token** | Retrieves file binary content. Bypasses JWT, requires `Authorization: Bearer <wopi_token>`. |
| **POST** | `/file-api/wopi/files/:id/contents`| **WOPI Token** | Saves updated file content. Bypasses JWT, requires `Authorization: Bearer <wopi_token>`. |
| **GET** | `/file-browser/wopi-token` | **JWT (Owner)** | Returns the sandbox WOPI token to the authenticated file-browser frontend with `Cache-Control: no-store`. |

For the backup mount, replace `/file-api` above with `/file-api-bkup`. Backup WOPI requests require both the sandbox-owner JWT at the gateway and the WOPI bearer token at the upstream.

---

## 8. WebDAV File Storage Service (`/webdav`)

Defined in: [main.go](../app/webdav/main.go)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/webdav/*`.
- **WebDAV token authentication** bypasses JWT at the gateway. The Go server checks the bearer token or Basic authentication password against `WEBDAV_TOKEN`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **OPTIONS / PROPFIND / MKCOL / GET / HEAD / DELETE / PUT / PROPPATCH / COPY / MOVE / LOCK / UNLOCK** | `/webdav/*` | WebDAV Token | Exposes standard WebDAV protocol verbs for direct file storage system mounts. |

---

## 9. Hybrid Search Engine API (`/search-api`)

Defined in: [daemon.py](../app/search_engine/src/daemon.py)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/search-api/*`.
- **Authentication**: **JWT (Sandbox Owner only)**. Enforced by the sandbox gateway.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/search-api/api/v1/search/fts` | **JWT (Owner)** | Full-text query against Tantivy wrapper. |
| **POST** | `/search-api/api/v1/search/vec` | **JWT (Owner)** | Vector/Semantic search against PGVector. |
| **POST** | `/search-api/api/v1/search/hybrid` | **JWT (Owner)** | Reciprocal Rank Fusion (RRF) hybrid search. |
| **POST** | `/search-api/api/v1/index` | **JWT (Owner)** | Triggers indexing background job on `/data`. |
| **POST** | `/search-api/api/v1/index/{worktree}` | **JWT (Owner)** | Triggers indexing background job on a worktree. |
| **GET** | `/search-api/api/v1/tags` | **JWT (Owner)** | Looks up search tags of target file paths. |
| **PUT** | `/search-api/api/v1/tags` | **JWT (Owner)** | Updates tags of a file. |
| **GET** | `/search-api/api/v1/status` | **JWT (Owner)** | Returns search indexing statistics. |

---

## 10. Web Browser Control API (`/web-browser`)

Defined in: [server.js](../app/ui_web_browser/server.js)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/web-browser/*`.
- **Authentication**: **JWT (Sandbox Owner only)**. Enforced by the sandbox gateway.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/web-browser/api/config` | **JWT (Owner)** | Retrieves WebRTC streaming target endpoint configuration. |
| **GET** | `/web-browser/api/stream-status` | **JWT (Owner)** | Health status of the WebRTC stream connection. |
| **GET** | `/web-browser/api/tabs` | **JWT (Owner)** | Lists browser tabs. |
| **GET** | `/web-browser/api/favicon?url=` | **JWT (Owner)** | Cached tab icon as an image. |
| **POST** | `/web-browser/api/switch-tab/:id` | **JWT (Owner)** | Switches the active emulated browser tab. |
| **POST** | `/web-browser/api/close-tab/:id` | **JWT (Owner)** | Closes the target tab. |
| **POST** | `/web-browser/api/new-tab` | **JWT (Owner)** | Creates a new tab. |
| **POST** | `/web-browser/api/back/:id?` | **JWT (Owner)** | Performs navigate back history on tab. |
| **POST** | `/web-browser/api/forward/:id?` | **JWT (Owner)** | Performs navigate forward history on tab. |
| **POST** | `/web-browser/api/reload/:id?` | **JWT (Owner)** | Triggers page reload on tab. |
| **POST** | `/web-browser/api/type/:id?` | **JWT (Owner)** | Emulates text typing events into focus inputs. |
| **POST** | `/web-browser/api/key/:id?` | **JWT (Owner)** | Emulates key virtual event (Enter, Tab, Backspace). |
| **POST** | `/web-browser/api/color-scheme` | **JWT (Owner)** | Sets emulated OS scheme (`dark` / `light`). |
| **POST** | `/web-browser/api/language` | **JWT (Owner)** | Updates emulated locales on browser. |

---

## 11. Hermes Agent API (`/openai-endpoint`)

Defined in: [api_server.py](../app/sandbox_env_default/hermes/fork/gateway/platforms/api_server.py), [api_server_runs.py](../app/sandbox_env_default/hermes/fork/gateway/platforms/api_server_runs.py), & [api_server_room_grants.py](../app/sandbox_env_default/hermes/fork/gateway/platforms/api_server_room_grants.py)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/openai-endpoint/*`.
- **Gateway authentication**: **JWT (Sandbox Owner only)** on every route.
- **Upstream authentication**: every route except `/health`, `/health/detailed`, and `/v1/health` additionally requires `Authorization: Bearer <API_SERVER_KEY>`, unless its row names another credential. Hermes refuses to start this API server without that key.

| Method | Path | Gateway Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/openai-endpoint/health` | **JWT (Owner)** | Returns basic API server status. |
| **GET** | `/openai-endpoint/health/detailed`| **JWT (Owner)** | Detailed system resource and status checks. |
| **GET** | `/openai-endpoint/v1/health` | **JWT (Owner)** | OpenAI-compatible health status endpoint. |
| **GET** | `/openai-endpoint/v1/models` | **JWT (Owner)** | Advertises the Hermes agent as an OpenAI-compatible model. Requires the upstream bearer key. |
| **GET** | `/openai-endpoint/api/model/options` | **JWT (Owner)** | Returns model and provider options available to the API server. |
| **GET** | `/openai-endpoint/v1/capabilities` | **JWT (Owner)** | Describes the stable API surface and enabled features. Requires the upstream bearer key. |
| **GET** | `/openai-endpoint/v1/skills` | **JWT (Owner)** | Lists active agent skills. |
| **GET** | `/openai-endpoint/v1/toolsets` | **JWT (Owner)** | Lists available toolsets. |
| **GET** | `/openai-endpoint/api/sessions` | **JWT (Owner)** | Lists active chat sessions. |
| **POST** | `/openai-endpoint/api/sessions` | **JWT (Owner)** | Creates a new chat session. |
| **GET** | `/openai-endpoint/api/sessions/{session_id}`| **JWT (Owner)**| Gets detailed state of a chat session. |
| **PATCH**| `/openai-endpoint/api/sessions/{session_id}`| **JWT (Owner)**| Updates chat session metadata. |
| **DELETE**| `/openai-endpoint/api/sessions/{session_id}`| **JWT (Owner)**| Deletes a session and clean logs. |
| **GET** | `/openai-endpoint/api/sessions/{session_id}/messages`| **JWT (Owner)**| Retrieves message history in session. |
| **POST** | `/openai-endpoint/api/sessions/{session_id}/fork`| **JWT (Owner)**| Duplicates a session at a specific state. |
| **POST** | `/openai-endpoint/api/sessions/{session_id}/chat`| **JWT (Owner)**| Sends user message and blocks on agent completion. |
| **POST** | `/openai-endpoint/api/sessions/{session_id}/chat/stream`| **JWT (Owner)**| Sends user message and streams SSE responses. |
| **POST** | `/openai-endpoint/api/sessions/{session_id}/model`| **JWT (Owner)**| Sets or clears the session model lock. |
| **POST** | `/openai-endpoint/v1/chat/completions`| **JWT (Owner)** | OpenAI-compatible completions router. |
| **POST** | `/openai-endpoint/v1/runs` | **JWT (Owner)** | Initiates a structured multi-step execution. |
| **GET** | `/openai-endpoint/v1/runs/{run_id}` | **JWT (Owner)** | Polls workflow run status. |
| **GET** | `/openai-endpoint/v1/runs/{run_id}/events`| **JWT (Owner)**| Streams workflow execution trace events. |
| **POST** | `/openai-endpoint/v1/runs/{run_id}/approval`| **JWT (Owner)**| Submits approval/rejection for agent actions. |
| **POST** | `/openai-endpoint/v1/runs/{run_id}/clarify`| **JWT (Owner)**| Submits the answer to a clarifying question asked by a run. |
| **POST** | `/openai-endpoint/v1/runs/{run_id}/steer`| **JWT (Owner)**| Adds steering input to an active run. |
| **POST** | `/openai-endpoint/v1/runs/{run_id}/resolve-unknown`| **JWT (Owner)**| Acknowledges a run whose outcome was lost with its owner process. |
| **POST** | `/openai-endpoint/v1/runs/{run_id}/stop` | **JWT (Owner)** | Halts the execution run. |
| **POST** | `/openai-endpoint/v1/responses` | **JWT (Owner)** | Runs a Responses API turn, optionally streaming it and storing the response for continuation. |
| **GET** | `/openai-endpoint/v1/responses/{response_id}`| **JWT (Owner)**| Retrieves a response held in the API server's response store. |
| **DELETE**| `/openai-endpoint/v1/responses/{response_id}`| **JWT (Owner)**| Deletes a response from the response store. |
| **POST** | `/openai-endpoint/v1/room-members/invitations` | **JWT (Owner)** | Mints a short-lived room/profile grant for a trusted home gateway. |
| **GET** | `/openai-endpoint/v1/room-members/capabilities` | **JWT (Owner)** | Returns this agent's room catalog. Authenticated upstream by the scoped grant instead of `API_SERVER_KEY`. |
| **POST** | `/openai-endpoint/v1/room-members/grants/refresh` | **JWT (Owner)** | Refreshes a scoped grant. Authenticated upstream by that grant instead of `API_SERVER_KEY`. |
| **POST** | `/openai-endpoint/v1/room-members/grants/revoke` | **JWT (Owner)** | Revokes the scoped grant that authenticates the request, used instead of `API_SERVER_KEY`. |
| **POST** | `/openai-endpoint/api/platforms/{platform}/events` | Provider verifier | Receives adapter-specific platform events; authenticated by the target platform adapter rather than `API_SERVER_KEY`. |
| **GET** | `/openai-endpoint/api/jobs` | **JWT (Owner)** | Lists all background/cron schedules. |
| **POST** | `/openai-endpoint/api/jobs` | **JWT (Owner)** | Sets up a cron job. |
| **GET** | `/openai-endpoint/api/jobs/{job_id}` | **JWT (Owner)** | Gets a cron job configuration. |
| **PATCH**| `/openai-endpoint/api/jobs/{job_id}` | **JWT (Owner)** | Edits a cron job configuration. |
| **DELETE**| `/openai-endpoint/api/jobs/{job_id}` | **JWT (Owner)** | Removes a cron job schedule. |
| **POST** | `/openai-endpoint/api/jobs/{job_id}/pause`| **JWT (Owner)**| Suspends a cron job. |
| **POST** | `/openai-endpoint/api/jobs/{job_id}/resume`| **JWT (Owner)**| Activates a paused cron job. |
| **POST** | `/openai-endpoint/api/jobs/{job_id}/run` | **JWT (Owner)** | Forces a cron job to trigger immediately. |
| **POST** | `/openai-endpoint/api/cron/fire` | NAS JWT | Receives a Chronos fire callback when cron support is available. |

Every native route also has a `/openai-endpoint/p/{profile}/...` mirror for
multiplexed Hermes profiles. Any other path under
`/openai-endpoint/p/{profile}/` is passed to that profile's messaging
listener.

---

## 12. Dynamic Messaging Webhook Listeners

Defined in: platform adapters under [gateway/platforms](../app/sandbox_env_default/hermes/fork/gateway/platforms) and bundled platform plugins under [plugins/platforms](../app/sandbox_env_default/hermes/fork/plugins/platforms).

These listeners are created only when their platform integration is enabled. They run on adapter-specific ports and are **not** published under `/openai-endpoint` by the standard sandbox APISIX route; deployment normally requires an explicit reverse proxy or tunnel. Authentication is performed by each adapter using the provider's signature or shared secret.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/webhooks/{route_name}` | HMAC/provider signature | Generic webhook adapter; each route requires a secret and validates GitHub, GitLab, Svix, or generic HMAC signatures. |
| **POST** | `/webhooks/twilio` | Twilio signature | Handles incoming SMS/MMS callbacks and validates `X-Twilio-Signature`. |
| **GET / POST** | `{configured WeCom path}` | WeCom signature/encryption | Verifies the callback URL and handles encrypted WeCom notifications. |
| **POST** | `{configured Feishu path}` | Feishu token/signature | Handles Feishu/Lark events using a verification token and/or encrypt-key signature. |
| **GET / POST** | `{configured MS Graph path}` | Validation token / `clientState` | Handles Microsoft Graph subscription validation and Outlook notifications. |
| **POST** | `{configured BlueBubbles path}` | BlueBubbles password token | Handles incoming iMessage events. |
| **POST** | `{configured Telegram path}` | Telegram secret token | Handles Telegram webhook updates when webhook mode is enabled. |
| **POST** | `/api/messages` | Microsoft Bot Framework credentials | Handles incoming Microsoft Teams activities when the Teams plugin is enabled. |
| **GET / POST** | `{configured WhatsApp Cloud path}` | Verify token / `X-Hub-Signature-256` | Verifies the callback URL and handles WhatsApp Cloud API events. |
| **POST** | `/line/webhook` | LINE signature | Handles LINE events and validates `X-Line-Signature`. |
| **GET** | `/line/webhook/health` | None | Health probe for an explicitly exposed LINE listener. |
| **GET** | `/line/media/{token}/{filename}` | Opaque media token | Serves short-lived media generated for LINE delivery. |
| **GET** | `/health` or `{configured health path}` | None | Health probe exposed by the generic webhook, Twilio, WeCom, MS Graph, BlueBubbles, WhatsApp Cloud, and Teams listeners. |

---

## 13. Sandbox Event & Notification Service (`/event`)

Defined in: [main.py](../app/sandbox_event/main.py)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/event/*`.
- **Authentication**: **JWT (Sandbox Owner only)**. Enforced by the sandbox gateway.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/event/api/v1/crons` | **JWT (Owner)** | Lists cron logs along with watch configurations. |
| **GET** | `/event/api/v1/crons/unread-total`| **JWT (Owner)** | Checks total count of unread cron reports. |
| **POST** | `/event/api/v1/crons/{cronjob_id}/watch`| **JWT (Owner)**| Toggles unread state notification tracking. |
| **POST** | `/event/api/v1/crons/{cronjob_id}/pause`| **JWT (Owner)**| Relays pause command to Hermes agent. |
| **POST** | `/event/api/v1/crons/{cronjob_id}/resume`| **JWT (Owner)**| Relays resume command to Hermes agent. |
| **DELETE**| `/event/api/v1/crons/{cronjob_id}`| **JWT (Owner)**| Relays delete command to Hermes and purges DB logs. |
| **DELETE**| `/event/api/v1/profiles`| **JWT (Owner)**| Purges the logs of every agent profile not in the given list (called by the sandbox manager). |
| **GET** | `/event/api/v1/crons/{cronjob_id}/msgs`| **JWT (Owner)**| Lists recent messages/thinkings logs. |
| **POST** | `/event/api/v1/crons/{cronjob_id}/read`| **JWT (Owner)**| Toggles read/unread state of a cron. |
| **POST** | `/event/api/v1/crons/read-all`| **JWT (Owner)** | Marks all crons as read. |
| **POST** | `/event/api/v1/event` | **JWT (Owner)** | Ingests a new message payload (called by Hermes). |

---

## 14. Certificate Authority Service (`step_ca` / port 9000)

APISIX exposes only `/root`, `/roots.pem`, `/roots`, `/provisioners`, `/sign`, and `/renew` from the Smallstep CA API. Other CA endpoints, including `/revoke` and `/acme`, are not routed publicly by this deployment.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/root/*`, `/roots.pem`, `/roots`, `/provisioners/*` | None (Public) | Returns CA roots and provisioner metadata used during certificate bootstrap. |
| **POST** | `/sign` | Smallstep provisioner token | Signs a certificate signing request after Smallstep validates the one-time provisioner token. |
| **POST** | `/renew` | Existing client certificate (mTLS) | Renews an existing certificate authenticated by mutual TLS. |

---

## 15. Backup Service (`/backup`)

Defined in: [backup.py](../app/sandbox_bkup/backup.py)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/backup/*`.
- **Authentication**: **JWT (Sandbox Owner only)**. Enforced by the sandbox gateway.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/backup/api/v1/last_time` | **JWT (Owner)** | Returns start/finish timestamps of the last backup run, and quota warnings. |
| **POST** | `/backup/api/v1/trigger` | **JWT (Owner)** | Explicitly wakes the backup daemon worker thread to start backup. |
| **GET** | `/backup/api/v1/auto-backup` | **JWT (Owner)** | Returns `interval_hours` between file backups (default 6). |
| **PUT** | `/backup/api/v1/auto-backup` | **JWT (Owner)** | Sets `interval_hours` between file backups (1-170). |

---

## Model pool catalog

These public routes run on `model-pool.${GATEWAY_DOMAIN}`. Both formats expose the same model IDs. A single-model lookup returns `404` for an unknown or hidden model. [Handler](../app/model_pool/list_models.py)

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/v1/models` | None (Public) | Lists models in the OpenAI `data` array. |
| **GET** | `/v1/models/{model_id}` | None (Public) | Returns the OpenAI model object. |
| **GET** | `/v1beta/models` | None (Public) | Lists models in the Gemini `models` array. |
| **GET** | `/v1beta/models/{model_id}` | None (Public) | Returns the Gemini model object. |
