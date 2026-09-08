# WOPI Flow

This memo describes how the browser, central services, and a sandbox cooperate to
open and edit a document.

## Actors

- **Browser** runs the sandbox file browser and Collabora editor.
- **Central Gateway** exposes Collabora and each sandbox hostname.
- **Collabora** runs centrally at `office.${GATEWAY_DOMAIN}`.
- **Sandbox Gateway** routes requests inside one sandbox.
- **File API** reads and writes that sandbox's files on JuiceFS.

## Credentials

Three credentials serve different boundaries:

- The platform JWT authenticates browser requests.
- The sandbox WOPI token authenticates Collabora's file requests.
- mTLS authenticates the Central Gateway to the Sandbox Gateway.

The WOPI token is an opaque random value, not a JWT. It has no claims, quota, or
expiry. `access_token_ttl=0` is intentional.

The platform JWT on `office.${GATEWAY_DOMAIN}` is admission only: it answers
"may this browser use the central Collabora at all". It never answers "may this
token touch sandbox X". Sandbox authorization is carried exclusively by the
opaque WOPI token, checked at the sandbox's Central Gateway route.

## Sandbox Provisioning

When a sandbox is provisioned, RQ generates one WOPI token:

```python
EX['wopi_token'] = secrets.token_hex(16)
```

The same token is given to:

- the sandbox file browser;
- the sandbox File API;
- the Central Gateway route for that sandbox.

The token belongs to the sandbox and remains unchanged for its lifetime.

## Open `foo.docx`

### 1. The Browser Gets The WOPI Token

The browser requests the token from the sandbox:

```http
GET https://{node_id}.${GATEWAY_DOMAIN}/file-browser/wopi-token
Cookie: JWT_Token=<platform JWT>
```

The Central Gateway validates the JWT and confirms that its user owns the sandbox.
The file browser returns the sandbox WOPI token and central Collabora URL with
`Cache-Control: no-store`.

### 2. The Browser Opens Collabora

The browser builds a `WOPISrc` pointing back to the sandbox:

```text
https://{node_id}.${GATEWAY_DOMAIN}/file-api/wopi/files/{file_id}
```

It then submits a hidden form into the editor iframe:

```http
POST https://office.${GATEWAY_DOMAIN}/browser/dist/cool.html
    ?WOPISrc=<encoded WOPI source>
Cookie: JWT_Token=<platform JWT>

access_token=<sandbox WOPI token>
access_token_ttl=0
```

The Central Gateway validates the platform JWT and forwards the request to
Collabora.
Collabora keeps the `WOPISrc` and `access_token` for subsequent file requests.

Collabora does not validate the token here. It is a relay: whatever opaque
token the browser submits is stored and echoed back verbatim on later WOPI
calls. A logged-in user can submit any `WOPISrc` plus a garbage token; the
editor shell still loads. That is not an access gap — the garbage token is
rejected later, at the sandbox route (see step 4).

The JWT protects access to Collabora. It does not authenticate WOPI requests.

### 3. The Browser Connects To The Editor

Collabora returns the editor page. The page opens a WebSocket:

```text
wss://office.${GATEWAY_DOMAIN}/cool/...
```

The browser uses this connection for editor state, keystrokes, and rendered
document tiles. The Central Gateway protects it with the same platform JWT.

### 4. Collabora Reads File Metadata

Collabora now calls the `WOPISrc` as a backend service:

```http
GET https://{node_id}.${GATEWAY_DOMAIN}/file-api/wopi/files/{file_id}
Authorization: Bearer <sandbox WOPI token>
```

This request comes from Collabora, not the browser, so it has no platform JWT.

The Central Gateway handles it in this exact order:

1. The request `Host` selects this sandbox's route (created by
   `task_provision_proxy.py`). The sandbox-to-token mapping lives on the route,
   not inside the token.
2. For `/file-api/wopi/*`, user JWT authentication is bypassed.
3. A serverless Lua check compares the bearer value against the token embedded
   in this route. On mismatch it returns `401` **immediately**: the request is
   never forwarded, so it never touches mTLS, the Sandbox Gateway, or the File
   API.
4. Only on match, the request is forwarded through mTLS to the Sandbox
   Gateway. mTLS proves the caller is the Central Gateway; it plays no role in
   the token decision.
5. The File API compares the same bearer against its own `WOPI_TOKEN`
   environment value, resolves `{file_id}`, and returns the document metadata.

The sandbox routing and the token are bound on the route:

```text
sandbox-a.${GATEWAY_DOMAIN} route -> token A
sandbox-b.${GATEWAY_DOMAIN} route -> token B
```

Presenting token A against sandbox B fails the string comparison and returns
`401`. The check is a constant-time comparison at the Central Gateway; a failed
attempt costs the sandbox nothing.

### 5. Collabora Reads The File

Collabora downloads the document with the same token:

```http
GET https://{node_id}.${GATEWAY_DOMAIN}/file-api/wopi/files/{file_id}/contents
Authorization: Bearer <sandbox WOPI token>
```

The request follows the same path:

```text
Collabora
  -> Central Gateway: verify opaque token
  -> Sandbox Gateway: authenticate Central Gateway with mTLS
  -> File API: verify opaque token again
  -> JuiceFS: read file
```

Collabora renders the returned document and sends the result to the browser over the
editor WebSocket.

## Edit And Save

Collabora locks the document before writing:

```http
POST /file-api/wopi/files/{file_id}
Authorization: Bearer <sandbox WOPI token>
X-WOPI-Override: LOCK
X-WOPI-Lock: <lock ID>
```

Collabora later saves the updated contents:

```http
POST /file-api/wopi/files/{file_id}/contents
Authorization: Bearer <sandbox WOPI token>

<updated document bytes>
```

The File API writes a temporary file and atomically replaces the original JuiceFS
file. Lock refresh, unlock, metadata, read, and save requests all reuse the same
sandbox WOPI token.

## Sandbox Deletion

Deleting the sandbox removes its public Central Gateway route and its running
services. The old WOPI token may remain in provisioning history, but it no longer
has a route or File API to authorize against.

There is no separate token revocation step. Collabora never owns or registers the
token; it only returns the value supplied by the browser when calling WOPI.

The token therefore has no independent lifecycle. Its validity is exactly:

```text
sandbox route exists  AND  sandbox File API is running
```

Both ends are aligned with the mTLS route lifecycle: route creation arms the
token, route teardown disarms it.

## What An Invalid Attempt Costs

A logged-in user can point Collabora at a foreign sandbox with a garbage token:

```text
WOPISrc = https://victim-sandbox.../file-api/wopi/files/{id}
access_token = garbage
```

What happens:

1. The editor shell loads: static `cool.html` plus cached JS/CSS assets.
2. The browser opens the editor WebSocket; Collabora creates a transient
   client session.
3. Collabora issues one `CheckFileInfo` HTTPS call to the victim host.
4. The victim's Central Gateway route compares the bearer string and returns
   `401`.
5. Collabora tears the session down and the editor shows an error.

What does **not** happen:

- no mTLS forward to the victim sandbox;
- no File API work, no JuiceFS access;
- no document Kit process fork — Collabora only assigns a document to a Kit
  after `CheckFileInfo` succeeds, before loading it;
- no document download, render, lock, or save.

So the cost of abuse is confined to Collabora ingress churn: one page load, one
transient WebSocket session, and one outbound `CheckFileInfo` roundtrip per
attempt. That is an availability concern, bounded by the JWT gate, Collabora's
memory limit, the 100 MiB WOPI file cap, and gateway rate/concurrency limits —
not an authorization gap. The `401` decision itself is a single string
comparison at the Central Gateway.

## Flow At A Glance

```text
Browser
  -- platform JWT --> Central Gateway
  -- editor load --> Collabora          (JWT = admission only)

Collabora
  -- opaque WOPI token --> sandbox route
  (route: bearer == embedded token, else 401 HERE — request stops)

Central Gateway
  -- mTLS --> Sandbox Gateway           (identity only, no token decision)

Sandbox Gateway
  --> File API                          (token compared again)
  --> JuiceFS
```
