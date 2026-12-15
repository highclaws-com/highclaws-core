# Web Browser And WebRTC

The sandbox exposes a browser control UI at `/web-browser/` and keeps the Neko
stream behind a separate `/web-browser-webrtc/` route.

## Runtime topology

```text
browser
  -> sandbox gateway
     -> /web-browser/*         -> web_browser_frontend:8080
     -> /web-browser-webrtc/*  -> web_browser:8080

web_browser_frontend
  -> Chrome DevTools Protocol -> web_browser:9223

devtool_proxy
  -> 127.0.0.1:9222 in web_browser's network namespace

WebRTC media
  -> direct UDP to SANDBOX_PUBLIC_IP:SANDBOX_WEBRTC_EPR
```

Services are defined in `sandbox_server.yml`:

- `web_browser` runs Camouwolf on Neko's Xorg display using the container's
  fonts. See `app/web_browser/entrypoint.py` for the launch settings.
- `devtool_proxy` uses `network_mode: service:web_browser` and forwards TCP
  `9223` and `9224` to Chromium's loopback CDP port `9222`.
- `web_browser_frontend` serves the user-facing controls and talks to CDP through
  `web_browser:9223`.

The commented `web_browser_test` service is not part of the production runtime.

## Chromium seccomp profile

`sandbox_server.yml` applies `seccomp-chromium.json` to `web_browser` so Chromium
can use its namespace sandbox without `CAP_SYS_ADMIN`.

Source: [`moby/profiles` default profile at commit
`4b8214fc4971e06172938a1f1554ccff6647ee80`][seccomp-source]. Only two changes:

- Remove the conditional `clone3` rule returning ENOSYS (errno 38).
- Unconditionally allow `clone`, `clone3`, `setns`, and `unshare`.

When updating Docker, compare against that release's default profile and reapply
these changes as needed. Verify Chromium starts as `neko` without `--no-sandbox`.
The local headless test exited 0 with this profile; Docker's default produced
“No usable sandbox”. This confirms the profile works, not that every allowance
is necessary.

[seccomp-source]: https://github.com/moby/profiles/blob/4b8214fc4971e06172938a1f1554ccff6647ee80/seccomp/default.json

## Request paths

The browser first loads the HighClaws UI:

```text
https://<sandbox-host>/web-browser/
```

The UI requests `/web-browser/api/config`; the frontend server returns the Neko
stream URL. The UI embeds that URL in an iframe:

```text
https://<sandbox-host>/web-browser-webrtc/?usr=admin&pwd=admin&cast=1&mute_chat=1
```

Neko signaling stays under `/web-browser-webrtc/`. APISIX proxies the HTTPS and
WebSocket traffic to `web_browser:8080` with the path preserved.

Media does not pass through APISIX. Neko advertises `SANDBOX_PUBLIC_IP` and
allocates a UDP port from `SANDBOX_WEBRTC_EPR`. The client sends ICE/STUN, DTLS,
SRTP, and SCTP traffic directly to that address and port.

## CDP control

`app/ui_web_browser/server.js` implements the production browser-control API:

- `GET /web-browser/api/config`
- `GET /web-browser/api/stream-status`
- `GET /web-browser/api/tabs`
- `GET /web-browser/api/favicon?url=`
- `POST /web-browser/api/switch-tab/:id`
- `POST /web-browser/api/close-tab/:id`
- `POST /web-browser/api/new-tab`
- `POST /web-browser/api/back/:id?`
- `POST /web-browser/api/forward/:id?`
- `POST /web-browser/api/reload/:id?`
- `POST /web-browser/api/type/:id?`
- `POST /web-browser/api/key/:id?`
- `POST /web-browser/api/color-scheme`
- `POST /web-browser/api/language`

Chromium rejects CDP requests whose `Host` header names a service. On `9223`,
`devtool_proxy` forwards bytes unchanged, so the frontend connects by the
resolved IP and `sandbox_mgr` sends `Host: localhost`. On `9224`, used by
`agent-browser`, it rewrites the header, e.g. `Host: web_browser:9224` ->
`Host: localhost`; see `app/devtool_proxy/gost.yaml`. The managed policy keeps
DevTools available for these page-level sessions.

## WebRTC port allocation

`SANDBOX_WEBRTC_EPR` is passed to Neko as `NEKO_WEBRTC_EPR`. Self-hosted/PVE
sandboxes receive a slot-specific UDP range; other providers may use a fixed
configured range. The host firewall and provider NAT must forward the complete
range to the sandbox.

HTTP loading can succeed while streaming fails. That means the TCP control path
is working but the direct UDP media path is not.

## Operational checks

Check the Neko and CDP health probes:

```bash
docker compose -f sandbox_server.yml -p "$BOOTSTRAP_NODE_ID" \
  exec web_browser \
  sh -c 'curl -sf http://localhost:8080/web-browser-webrtc/health && curl -sf http://localhost:9222/json/version'
```

Check the advertised address and UDP range:

```bash
docker compose -f sandbox_server.yml -p "$BOOTSTRAP_NODE_ID" \
  exec web_browser \
  sh -c 'printf "%s %s\n" "$NEKO_WEBRTC_NAT1TO1" "$NEKO_WEBRTC_EPR"'
```

Check CDP through the production frontend container:

```bash
docker compose -f sandbox_server.yml -p "$BOOTSTRAP_NODE_ID" \
  exec web_browser_frontend \
  wget -qO- http://web_browser:9223/json/version
```

Inspect Neko logs:

```bash
docker compose -f sandbox_server.yml -p "$BOOTSTRAP_NODE_ID" \
  logs web_browser
```

Use `chrome://webrtc-internals/` in the client browser to inspect the selected
ICE candidate pair.

## Restart rule

`devtool_proxy` shares the `web_browser` network namespace. Recreating
`web_browser` destroys that namespace, so recreate both services together:

```bash
docker compose -f sandbox_server.yml -p "$BOOTSTRAP_NODE_ID" \
  up -d --force-recreate web_browser devtool_proxy
```

The sandbox manager follows the same rule when starting or stopping the browser.
For timezone or egress changes it restarts only Chromium under supervisord, which
keeps the shared network namespace alive.

## Browser files

The active worktree mount is available to Chromium at `/home/neko/Downloads`.
Browser uploads select files from that directory, and browser downloads are
saved there.
