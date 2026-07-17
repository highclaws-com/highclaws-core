# HighClaws Core - External API Documentation

This document provides a comprehensive summary of all externally callable APIs within the HighClaws Core repository (including submodules), grouped by functional categories and showing their actual external authentication requirements as enforced by the APISIX gateways.

---

## 1. Authentication & Identity Service (`/auth`)

Defined in: [authd.js](file:///home/tk/Desktop/highclaws-core/app/auth/authd.js)

These routes run on the central server and handle user registration, logins, and session validation.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/auth/oauth2/:provider` | None (Public) | Initiates OAuth2 flow with the specified provider (e.g. `google`, `github`). Supports query parameter `next` for redirects. |
| **GET** | `/auth/oauth2/:provider/callback` | None (Public) | Callback URL for OAuth2 provider. Issues JWT cookie and redirects to `next`. |
| **GET** | `/auth/ip` | None (Public) | Returns the requester's IP address. |
| **GET** | `/auth/session` | **JWT** | Retrieves session details for the logged-in user (validated via Express middleware). |
| **GET** | `/auth/profile` | **JWT** | Retrieves the user profile and all linked accounts (validated via Express middleware). |
| **GET** | `/auth/challenge` | None (Public) | Generates a Proof of Work (PoW) challenge for rate limiting. |
| **POST** | `/auth/email` | PoW (Public) | Requests a verification email with a 6-digit login/bind code. Requires a PoW challenge response. |
| **POST** | `/auth/login` | None (Public) | Logs in the user. Supported methods: `email_and_password` or `email_and_verify`. |
| **POST** | `/auth/bind` | **JWT** | Binds/updates the email or password on the user's account (validated via Express middleware). |
| **POST** | `/auth/logout` | None (Public) | Clears the `JWT_Token` cookie. |
| **GET** | `/auth/secret` | **Blocked** | Internal JWT secret retrieval. Blocked from external access. |
| **POST** | `/auth/email/code` | **Blocked** | Internal verification email trigger. Blocked from external access. |
| **POST** | `/auth/delete_account/:uid` | **Blocked** | Internal account deletion. Blocked from external access. |

---

## 2. Billing & Subscriptions Service (`/billing`)

Defined in: [main.py](file:///home/tk/Desktop/highclaws-core/app/billing/main.py)

Exposed on the central server. The gateway enforces JWT validation on all paths under `/billing/api/*`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/billing/webhook/stripe` | None (Public) | Receives Stripe webhook events. |
| **GET** | `/billing/public/plans` | None (Public) | Lists all available subscription plans. |
| **GET** | `/billing/api/v1/subscription` | **JWT** | Gets the current user's active/intended plans and usage. |
| **GET** | `/billing/api/v1/invoices` | **JWT** | Lists Stripe invoices for the logged-in user. |
| **GET** | `/billing/api/v1/quota/vps` | **JWT** | Gets total allowed VPS units. |
| **GET** | `/billing/api/v1/quota/vps/free-trial-usage` | **JWT** | Checks free trial usage limits (in seconds). |
| **GET** | `/billing/api/v1/quota/storage` | **JWT** | Checks JFS/S3 storage usage limits (in cents). |
| **GET** | `/billing/api/v1/auto_cancel` | **JWT** | Gets current auto-cancel preference. |
| **PUT** | `/billing/api/v1/auto_cancel` | **JWT** | Updates auto-cancel preference. |
| **DELETE**| `/billing/api/v1/subscription` | **JWT** | Cancels subscription (Graceful or Immediate). |
| **POST** | `/billing/api/v1/plan/{plan_id}` | **JWT** | Switches subscription plan. |
| **POST** | `/billing/api/v1/delete_account` | **JWT** | Clears account data and terminates user (if no active subscription). |
| **GET** | `/billing/internal/associated-uids/{uid}` | **Blocked** | Internal associated account lookup. Blocked externally. |
| **POST** | `/billing/internal/vps/trial-heartbeat/{uid}` | **Blocked** | Internal free trial usage tracking heartbeat. Blocked externally. |

---

## 3. Sandbox Provisioning Service (`/provision`)

Defined in: [main.py](file:///home/tk/Desktop/highclaws-core/app/rq_provision/main.py)

Exposed on the central server. The gateway enforces JWT validation on all paths under `/provision/*`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/provision/api/v1/job/{tier}/{name}` | **JWT** | Enqueues a sandbox provisioning job. |
| **GET** | `/provision/api/v1/job/{job_id}` | **JWT** | Checks the status and progress of a background provisioning task. |
| **GET** | `/provision/api/v1/provisions` | **JWT** | Lists all sandboxes owned by the user. |
| **DELETE**| `/provision/api/v1/provision/{provision_id}` | **JWT** | Enqueues a teardown task to destroy a sandbox instance. |
| **GET** | `/provision/api/v1/progress/{provision_id}` | **JWT** | Proxies provisioning details from the nodes. |
| **GET** | `/provision/api/v1/sandbox/reload/{provision_id}`| **JWT** | Returns currently configured/active connector or model IDs. |
| **POST** | `/provision/api/v1/sandbox/reload/{provision_id}`| **JWT** | Updates models/connectors bindings. |
| **POST** | `/provision/api/v1/sandbox/persona/{provision_id}`| **JWT** | Updates the AI agent persona. |
| **POST** | `/provision/api/v1/sandbox/timezone/{provision_id}`| **JWT** | Updates the sandbox timezone. |
| **GET** | `/provision/api/v1/sandbox/binding/{table}` | **JWT** | Retrieves active bindings on any live sandbox instance. |
| **GET** | `/provision/api/v1/orphan-bkt` | **JWT** | Lists orphaned S3/JFS buckets. |
| **DELETE**| `/provision/api/v1/orphan-bkt/{provision_id}` | **JWT** | Deletes an orphaned bucket. |
| **POST** | `/provision/api/v1/sandbox/rename/{provision_id}/{new_name}` | **JWT** | Renames a sandbox. |
| **GET** | `/provision/api/v1/certs_token/{subject}` | **JWT** | Obtains step-ca cert token for mTLS. |
| **GET** | `/provision/api/v1/jwt/{user_uid}` | **JWT (Admin)** | Generates a sandbox JWT. Admin role required (UID=1). |

---

## 4. Models & Connectors Configuration (`/connectors`)

Defined in: [main.py](file:///home/tk/Desktop/highclaws-core/app/connectors/main.py) & [weixin_plugin.py](file:///home/tk/Desktop/highclaws-core/app/connectors/weixin_plugin.py)

Exposed on the central server. The gateway enforces JWT validation on all paths under `/connectors/*`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/connectors/api/v1/models` | **JWT** | Registers a model configuration (OpenAI, Anthropic, etc.). |
| **GET** | `/connectors/api/v1/models` | **JWT** | Lists all model configurations registered by the user. |
| **GET** | `/connectors/api/v1/free_models` | **JWT** | Lists model configurations registered under public user (UID=1). |
| **DELETE**| `/connectors/api/v1/models/{row_id}` | **JWT** | Deletes a model configuration. |
| **POST** | `/connectors/api/v1/connectors` | **JWT** | Registers a messaging connector configuration (WeChat, Feishu). |
| **GET** | `/connectors/api/v1/connectors` | **JWT** | Lists all connector configurations registered by the user. |
| **DELETE**| `/connectors/api/v1/connectors/{row_id}` | **JWT** | Deletes a connector configuration. |
| **POST** | `/connectors/api/v1/prompts/persona` | **JWT** | Stores a recent system prompt configuration. |
| **GET** | `/connectors/api/v1/prompts/persona` | **JWT** | Returns recent persona prompts. |
| **PATCH** | `/connectors/api/v1/rename/{table}/{row_id}/name`| **JWT** | Renames a model or connector entry. |
| **POST** | `/connectors/api/v1/connectors/weixin/qr/start` | **JWT** | Generates WeChat QR code login session. |
| **GET** | `/connectors/api/v1/connectors/weixin/qr/{session_id}.svg`| **JWT** | Renders WeChat login QR code as SVG. |
| **GET** | `/connectors/api/v1/connectors/weixin/qr/{session_id}/status`| **JWT** | Polls scan status (wait, scanned_but_redirect, confirmed). |
| **GET** | `/connectors/api/v1/connectors/weixin/qr/{session_id}/key`| **JWT** | Retrieves OAuth credentials after confirmation. |

---

## 5. Admission & Waitlist Service (`/admission`)

Defined in: [main.py](file:///home/tk/Desktop/highclaws-core/app/admission/main.py)

Exposed on the central server. The gateway enforces JWT validation on all paths under `/admission/api/*`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/admission/api/v1/code/redeem` | **JWT** | Redeems invite code for subscriptions bonus. |
| **GET** | `/admission/api/v1/code/validate/{invite_code}`| **JWT** | Validates invitation code status. |
| **GET** | `/admission/api/v1/waitlist/emails` | **JWT** | Lists user's verified waitlist destinations. |
| **PUT** | `/admission/api/v1/waitlist` | **JWT** | Joins waitlist queue with priority boost options. |
| **DELETE**| `/admission/api/v1/waitlist` | **JWT** | Removes user from waitlist. |
| **POST** | `/admission/api/v1/host/toggle-status/{host}` | **JWT (Admin)** | Toggle host status (Admin only). |
| **DELETE**| `/admission/api/v1/host/{host}` | **JWT (Admin)** | Deletes host (Admin only). |
| **GET** | `/admission/api/v1/host/state` | **JWT (Admin)** | Gets host resource allocation/usage state (Admin only). |
| **POST** | `/admission/api/v1/code/generate` | **JWT (Admin)** | Generates an invite code (Admin only). |
| **GET** | `/admission/api/v1/general_availability` | **JWT (Admin)** | Gets general availability stats (Admin only). |
| **POST** | `/admission/internal/sync-usage` | **Blocked** | Receive resource usage heartbeat. Blocked externally. |

---

## 6. Sandbox Internal Manager (`/mgr`)

Defined in: [main.py](file:///home/tk/Desktop/highclaws-core/app/sandbox_mgr/main.py)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/mgr/*`.
- **Authentication**: **JWT (Sandbox Owner only)**. The sandbox gateway verifies the client's JWT cookie and checks that the user ID matches the sandbox owner.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/mgr/api/v1/ready` | **JWT (Owner)** | Readiness probe for JFS mount and server. |
| **GET** | `/mgr/api/v1/overview` | **JWT (Owner)** | Fetches container statuses, CPU/memory, processes, etc. |
| **GET** | `/mgr/api/v1/disks` | **JWT (Owner)** | Lists JuiceFS worktree folders. |
| **POST** | `/mgr/api/v1/disk/{name}` | **JWT (Owner)** | Creates a new worktree directory. |
| **POST** | `/mgr/api/v1/clone/{old}/{new}` | **JWT (Owner)** | Clones a worktree folder. |
| **POST** | `/mgr/api/v1/rename/{old}/{new}` | **JWT (Owner)** | Renames a worktree folder. |
| **DELETE**| `/mgr/api/v1/disk/{name}` | **JWT (Owner)** | Removes a worktree folder. |
| **GET** | `/mgr/api/v1/rsync/token` | **JWT (Owner)** | Retrieves the active rsync token. |
| **POST** | `/mgr/api/v1/rsync/token` | **JWT (Owner)** | Updates/sets rsync token value. |
| **GET** | `/mgr/api/v1/browser/tabs` | **JWT (Owner)** | Lists CDP browser tabs. |
| **DELETE**| `/mgr/api/v1/browser/tabs` | **JWT (Owner)** | Closes specified CDP tab(s). |
| **POST** | `/mgr/api/v1/db/{name}` | **JWT (Owner)** | Creates user Postgres database + credentials. |
| **DELETE**| `/mgr/api/v1/db/{name}` | **JWT (Owner)** | Deletes user Postgres database. |
| **GET** | `/mgr/api/v1/db` | **JWT (Owner)** | Lists custom databases. |
| **GET** | `/mgr/api/v1/reload/models` | **JWT (Owner)** | Lists models configured in Clawshell. |
| **POST** | `/mgr/api/v1/reload/models` | **JWT (Owner)** | Overwrites Clawshell model configs. |
| **DELETE**| `/mgr/api/v1/reload/models` | **JWT (Owner)** | Removes Clawshell model credentials. |
| **GET** | `/mgr/api/v1/modelproxy/status` | **JWT (Owner)** | Checks Clawshell logs, latency stats. |
| **GET** | `/mgr/api/v1/reload/connectors` | **JWT (Owner)** | Lists loaded connector configs. |
| **POST** | `/mgr/api/v1/reload/connectors` | **JWT (Owner)** | Overwrites sandbox connector configs. |
| **DELETE**| `/mgr/api/v1/reload/connectors` | **JWT (Owner)** | Clears sandbox connector configs. |
| **GET** | `/mgr/api/v1/timezone` | **JWT (Owner)** | Gets active timezone. |
| **POST** | `/mgr/api/v1/reload/timezone` | **JWT (Owner)** | Applies new timezone. |
| **POST** | `/mgr/api/v1/reload/locale` | **JWT (Owner)** | Applies new locale. |
| **GET** | `/mgr/api/v1/prompt/persona` | **JWT (Owner)** | Gets current system prompt. |
| **PUT** | `/mgr/api/v1/prompt/persona` | **JWT (Owner)** | Sets new system prompt. |

---

## 7. File API & Collabora WOPI (`/file-api`)

Defined in: [server.js](file:///home/tk/Desktop/highclaws-core/app/file_api/server.js), [wopi.js](file:///home/tk/Desktop/highclaws-core/app/file_api/wopi.js), [multer.js](file:///home/tk/Desktop/highclaws-core/app/file_api/multer.js), & [hls.js](file:///home/tk/Desktop/highclaws-core/app/file_api/hls.js)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/file-api/*`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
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

---

## 8. WebDAV File Storage Service (`/webdav`)

Defined in: [main.go](file:///home/tk/Desktop/highclaws-core/app/webdav/main.go)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/webdav/*`.
- **Authentication**: **WebDAV Token**. Bypasses JWT at the gateway level. The Go server directly validates `Authorization: Bearer <token>` or Basic authentication password against `WEBDAV_TOKEN` / `RSYNC_SECRETS_FILE`.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **OPTIONS / PROPFIND / MKCOL / GET / HEAD / DELETE / PUT / PROPPATCH / COPY / MOVE / LOCK / UNLOCK** | `/webdav/*` | WebDAV Token | Exposes standard WebDAV protocol verbs for direct file storage system mounts. |
| **GET** | `/webdav/healthz` | None (Public) | Health check probe. |

---

## 9. Hybrid Search Engine API (`/search-api`)

Defined in: [daemon.py](file:///home/tk/Desktop/highclaws-core/app/search_engine/src/daemon.py)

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

Defined in: [server.js](file:///home/tk/Desktop/highclaws-core/app/ui_web_browser/server.js)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/web-browser/*`.
- **Authentication**: **JWT (Sandbox Owner only)**. Enforced by the sandbox gateway.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/web-browser/api/config` | **JWT (Owner)** | Retrieves WebRTC streaming target endpoint configuration. |
| **GET** | `/web-browser/api/stream-status` | **JWT (Owner)** | Health status of the WebRTC stream connection. |
| **GET** | `/web-browser/api/tabs` | **JWT (Owner)** | Lists browser tabs. |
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

Defined in: [web_server.py](file:///home/tk/Desktop/highclaws-core/app/sandbox_env_default/hermes/fork/hermes_cli/web_server.py) & [api_server.py](file:///home/tk/Desktop/highclaws-core/app/sandbox_env_default/hermes/fork/gateway/platforms/api_server.py)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/openai-endpoint/*`.
- **Authentication**: **JWT (Sandbox Owner only)**. Enforced by the sandbox gateway.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/openai-endpoint/health` | **JWT (Owner)** | Returns basic API server status. |
| **GET** | `/openai-endpoint/health/detailed`| **JWT (Owner)** | Detailed system resource and status checks. |
| **GET** | `/openai-endpoint/v1/health` | **JWT (Owner)** | OpenAI-compatible health status endpoint. |
| **GET** | `/openai-endpoint/v1/models` | **JWT (Owner)** | Lists models configured in clawshell. |
| **GET** | `/openai-endpoint/v1/capabilities` | **JWT (Owner)** | Lists AI capabilities and skill availability. |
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
| **POST** | `/openai-endpoint/v1/chat/completions`| **JWT (Owner)** | OpenAI-compatible completions router. |
| **POST** | `/openai-endpoint/v1/runs` | **JWT (Owner)** | Initiates a structured multi-step execution. |
| **GET** | `/openai-endpoint/v1/runs/{run_id}` | **JWT (Owner)** | Polls workflow run status. |
| **GET** | `/openai-endpoint/v1/runs/{run_id}/events`| **JWT (Owner)**| Streams workflow execution trace events. |
| **POST** | `/openai-endpoint/v1/runs/{run_id}/approval`| **JWT (Owner)**| Submits approval/rejection for agent actions. |
| **POST** | `/openai-endpoint/v1/runs/{run_id}/stop` | **JWT (Owner)** | Halts the execution run. |
| **POST** | `/openai-endpoint/v1/responses` | **JWT (Owner)** | Launches a background non-session completion. |
| **GET** | `/openai-endpoint/v1/responses/{response_id}`| **JWT (Owner)**| Polls status of non-session completion. |
| **DELETE**| `/openai-endpoint/v1/responses/{response_id}`| **JWT (Owner)**| Cancels background completion. |
| **GET** | `/openai-endpoint/api/jobs` | **JWT (Owner)** | Lists all background/cron schedules. |
| **POST** | `/openai-endpoint/api/jobs` | **JWT (Owner)** | Sets up a cron job. |
| **GET** | `/openai-endpoint/api/jobs/{job_id}` | **JWT (Owner)** | Gets a cron job configuration. |
| **PATCH**| `/openai-endpoint/api/jobs/{job_id}` | **JWT (Owner)** | Edits a cron job configuration. |
| **DELETE**| `/openai-endpoint/api/jobs/{job_id}` | **JWT (Owner)** | Removes a cron job schedule. |
| **POST** | `/openai-endpoint/api/jobs/{job_id}/pause`| **JWT (Owner)**| Suspends a cron job. |
| **POST** | `/openai-endpoint/api/jobs/{job_id}/resume`| **JWT (Owner)**| Activates a paused cron job. |
| **POST** | `/openai-endpoint/api/jobs/{job_id}/run` | **JWT (Owner)** | Forces a cron job to trigger immediately. |

---

## 12. Dynamic Messaging Webhooks (`/webhooks` / `/openai-endpoint`)

Defined in: platforms adapters in [gateway/platforms](file:///home/tk/Desktop/highclaws-core/app/sandbox_env_default/hermes/fork/gateway/platforms)

These endpoints are dynamically mounted on the Hermes agent's gateway web server when their respective platform integrations are enabled.
- **Authentication**: **None (Public)**. Webhook endpoints must be publicly accessible by platforms (e.g. Twilio, Feishu) to receive external triggers.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **POST** | `/webhooks/{route_name}` | None (Public) | Generic incoming HTTP webhooks adapter for external triggers. |
| **POST** | `/webhooks/twilio` | None (Public) | Handles incoming SMS / MMS webhook callbacks from Twilio. |
| **POST** | `/:path` | None (Public) | WeCom callback verification and notification handler. |
| **POST** | `/:webhook_path` | None (Public) | Handles incoming events from Feishu (Lark) bots. |
| **POST** | `/:webhook_path` | None (Public) | Handles MS Graph / Outlook webhook notification triggers. |
| **POST** | `/:webhook_path` | None (Public) | Handles incoming iMessage hooks via BlueBubbles. |

---

## 13. Sandbox Model Proxy (`clawshell` / port 18790)

Defined in: [app.rs](file:///home/tk/Desktop/highclaws-core/app/sandbox_model_proxy/clawshell/src/app.rs)

Runs on port 18790 inside the sandbox instance. Acts as a secure local model proxy and agent email interface.
- **Authentication**: **None (Public)**. However, since the container is not exposed via the APISIX gateway, it is only callable internally or via other sandbox services.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/v1/email/messages` | None | Lists secure incoming emails for the AI agent workspace (e.g. from IMAP accounts). |
| **GET** | `/v1/email/messages/{id}` | None | Gets the raw or parsed content of a specific secure email. |
| **GET** | `/admin/stats` | None | Fetches Clawshell request logs, model usage stats, and latency metrics. |
| **ANY** | `/` or `/{*path}` | Key | Intercepts standard OpenAI/Anthropic/OpenRouter requests and proxies them using secure keys. |

---

## 14. Sandbox Event & Notification Service (`/event`)

Defined in: [main.py](file:///home/tk/Desktop/highclaws-core/app/sandbox_event/main.py)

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
| **GET** | `/event/api/v1/crons/{cronjob_id}/msgs`| **JWT (Owner)**| Lists recent messages/thinkings logs. |
| **POST** | `/event/api/v1/crons/{cronjob_id}/read`| **JWT (Owner)**| Toggles read/unread state of a cron. |
| **POST** | `/event/api/v1/crons/read-all`| **JWT (Owner)** | Marks all crons as read. |
| **POST** | `/event/api/v1/event` | **JWT (Owner)** | Ingests a new message payload (called by Hermes). |

---

## 15. Certificate Authority Service (`step_ca` / port 9000)

Exposed by Apisix directly onto `/root`, `/provisioners`, `/sign`, `/renew`, `/revoke`, and `/acme`.
- **Authentication**: **None (Public)**. Publicly accessible by design for ACME certificate issuance.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET / POST**| `/root/*` / `/acme/*` / etc. | None (Public) | Exposes the Smallstep CA endpoints for managing bootstrap tokens, signing, renewing, and revoking HTTPS/mTLS certificates. |

---

## 16. Backup Service (`/backup`)

Defined in: [backup.py](file:///home/tk/Desktop/highclaws-core/app/sandbox_bkup/backup.py)

Runs inside the sandbox instance. Routed externally via the sandbox gateway under `https://<node_id>.highclaws.com/backup/*`.
- **Authentication**: **JWT (Sandbox Owner only)**. Enforced by the sandbox gateway.

| Method | Path | External Auth | Description |
| :--- | :--- | :--- | :--- |
| **GET** | `/backup/api/v1/last_time` | **JWT (Owner)** | Returns start/finish timestamps of the last backup run, and quota warnings. |
| **POST** | `/backup/api/v1/trigger` | **JWT (Owner)** | Explicitly wakes the backup daemon worker thread to start backup. |
