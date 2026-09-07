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

The Central Gateway handles it as follows:

1. Bypass JWT authentication for `/file-api/wopi/*`.
2. Compare the bearer token with this sandbox's WOPI token.
3. Forward the request to the Sandbox Gateway through mTLS.

The Sandbox Gateway routes the request to the File API. The File API checks the
same WOPI token again, resolves `{file_id}`, and returns the document metadata.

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

## Flow At A Glance

```text
Browser
  -- platform JWT --> Central Gateway
  -- editor load --> Collabora

Collabora
  -- opaque WOPI token --> sandbox route

Central Gateway
  -- mTLS --> Sandbox Gateway

Sandbox Gateway
  --> File API
  --> JuiceFS
```
