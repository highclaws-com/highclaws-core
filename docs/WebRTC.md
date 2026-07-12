# Web Browser (Neko) - WebRTC Stream & CDP Debug Reference

## Architecture Overview

```
Client Browser
  |
  |  HTTPS/WSS (TCP 443)
  v
gateway (APISIX) -----> web_browser (neko) :8080
  |                        |
  |                        |--- supervisord
  |                        |     |-- chromium (:9222 loopback)
  |                        |     |-- neko server (:8080)
  |                        |     |-- openbox
  |                        |     \-- pulseaudio
  |                        |
  |                        |--- devtool_proxy (gost, shares network namespace)
  |                              TCP :9223 -> 127.0.0.1:9222
  |
  |  UDP (SANDBOX_WEBRTC_EPR) --- direct to VPS/PVE DNAT --->  web_browser container
  |
  v
web_browser_test :8080   (CDP-based browser control API)
  |
  \--- chrome-remote-interface ---> web_browser:9223 (via devtool_proxy)
```

## Services Involved

| Service | Image | Role |
|---------|-------|------|
| `web_browser` | `ghcr.io/m1k1o/neko/chromium:3.0.10` | Virtual browser with WebRTC streaming |
| `devtool_proxy` | `gogost/gost` | TCP proxy, exposes Chrome DevTools on :9223 |
| `web_browser_test` | `node:20-slim` | REST API for browser control (back/forward/history/tabs) |
| `gateway` | APISIX | Reverse proxy, terminates TLS, routes HTTP/WebSocket |
| `service_discovery` | `node:20-slim` | Registers container routes in APISIX every 10s |

## WebRTC Basics

WebRTC separates connection setup from media transport. In this stack, setup
uses normal HTTPS/WebSocket through the gateway, but browser pixels and input
state use direct UDP between the user's browser and the Neko container.

Signaling is the control channel. Neko and the client exchange SDP messages
over `wss://<domain>/web-browser/ws`. The SDP offer/answer describes codecs,
media tracks, data channels, and ICE candidates. APISIX only needs to proxy
this WebSocket correctly; it does not carry the video stream itself.

ICE is the connectivity check layer. Each side advertises candidate addresses
where it might be reachable. Neko runs in ICE Lite mode, so it advertises a
host candidate using `NEKO_WEBRTC_NAT1TO1` plus a UDP port from
`NEKO_WEBRTC_EPR`, then waits for the client to reach it. The client sends STUN
binding requests to that advertised IP and port. If those UDP packets reach
Neko and Neko can reply, ICE moves from `checking` to `connected` or
`completed`. If UDP is blocked or DNAT points at the wrong place, signaling can
look healthy while ICE still ends in `failed`.

After ICE succeeds, WebRTC uses the same UDP path for DTLS, SRTP video/audio,
and the SCTP data channel. That is why the HTTP page and WebSocket can load
while the stream remains blank: the TCP control path is working, but the UDP
media path is not.

EPR means Ephemeral Port Range. `NEKO_WEBRTC_EPR` tells Neko which UDP ports it
may allocate for WebRTC candidates. `SANDBOX_WEBRTC_EPR` is our wrapper config
value that becomes `NEKO_WEBRTC_EPR` inside the `web_browser` container.

For selfhost/PVE, each sandbox gets a 256-port public block. We currently cap
the PVE slot range at 64 sandboxes (`10.20.0.2` through `10.20.0.65`), which
uses public ports `10000-26383`. Fixed TCP services use the low half of the
block, and WebRTC uses the remaining 128 UDP ports from offset `128` through
`255`.

Example for sandbox slot `4`:

| Purpose | Public Port(s) | Guest Target |
|---------|----------------|--------------|
| SSH | `10512` | `10.20.0.4:22` |
| Progress | `10513` | `10.20.0.4:8912` |
| HTTPS gateway | `10516` | `10.20.0.4:443` |
| HTTP debug | `10517` | `10.20.0.4:80` |
| WebRTC UDP | `10640-10767` | `10.20.0.4:10640-10767` |

## What Happens When the Client Clicks "Start Stream"

### Phase 1: Page Load (HTTP through gateway)

1. Client visits `https://<domain>/web-browser/`
2. DNS resolves `<domain>` to VPS public IP
3. TCP connection to VPS port 443 (HTTPS)
4. Gateway (APISIX) terminates TLS
5. `service_discovery` has registered route: `/web-browser/*` -> `web_browser:8080`
   - Label `gateway.preserve_uri: true` means the URI is NOT stripped
   - Label `gateway.websocket: true` enables WebSocket upgrade support
   - Upstream timeout: 3600s for WebSocket connections
6. Gateway proxies to `http://web_browser:8080/web-browser/`
7. Neko serves `index.html` (custom-mounted from `app/web_browser/index.html`)
8. Client browser loads neko JS app

### Phase 2: WebSocket Signaling (TCP through gateway)

9. Neko JS opens WebSocket: `wss://<domain>/web-browser/ws`
10. Gateway upgrades connection to WebSocket, proxies to `ws://web_browser:8080/web-browser/ws`
11. Client authenticates with neko (password: `admin`)
12. Neko accepts, session is created

### Phase 3: WebRTC Negotiation (over the WebSocket)

13. Neko creates an SDP offer containing:
    - `a=ice-lite` (server won't do connectivity checks)
    - `a=candidate:... udp ... <SANDBOX_PUBLIC_IP> <port> typ host`
      - The IP comes from `NEKO_WEBRTC_NAT1TO1` env var (= `SANDBOX_PUBLIC_IP`)
      - The port is allocated from `NEKO_WEBRTC_EPR` / `SANDBOX_WEBRTC_EPR`
    - Audio: opus/48000, Video: VP8/90000, Data channel: SCTP
14. Offer is sent to client via the WebSocket
15. Client creates SDP answer with its own ICE candidates:
    - Local candidate (mDNS: `*.local`)
    - Server-reflexive candidate (`srflx`, via STUN: `stun:stun.l.google.com:19302`)
16. Answer is sent back to neko via the WebSocket

### Phase 4: ICE Connectivity & Media (UDP direct to VPS)

17. Client sends STUN binding request directly to `<SANDBOX_PUBLIC_IP>:<port>` over UDP
18. Packet path: Client -> Internet -> VPS/PVE public IP -> DNAT -> container `172.x.x.x:<port>`
    - GCE/direct VPS default: `SANDBOX_WEBRTC_EPR=52000-52100`
    - Selfhost/PVE: `SANDBOX_WEBRTC_EPR` is slot-specific, for example `10640-10767`
    - No userland proxy; kernel-space forwarding. `ss -unp` on VPS host shows nothing.
19. Neko responds with STUN binding response (ICE Lite)
20. ICE state: `completed` (direct UDP path found)
21. DTLS handshake over the same UDP connection
22. SRTP media flows: video (VP8), audio (Opus), data channel (SCTP)
23. Stream is visible in the client browser

## Key URLs

| URL | Protocol | Path | Purpose |
|-----|----------|------|---------|
| `https://<domain>/web-browser/` | HTTPS | gateway -> web_browser:8080 | Neko UI page load |
| `wss://<domain>/web-browser/ws` | WSS | gateway -> web_browser:8080 | WebRTC signaling |
| `<SANDBOX_PUBLIC_IP>:<SANDBOX_WEBRTC_EPR>` | UDP | DNAT -> container | WebRTC media (direct) |
| `https://<domain>/web-browser-test/api/tabs` | HTTPS | gateway -> web_browser_test:8080 | CDP: list tabs |
| `https://<domain>/web-browser-test/api/history` | HTTPS | gateway -> web_browser_test:8080 | CDP: navigation history |
| `https://<domain>/web-browser-test/api/back` | HTTPS POST | gateway -> web_browser_test:8080 | CDP: navigate back |
| `https://<domain>/web-browser-test/api/forward` | HTTPS POST | gateway -> web_browser_test:8080 | CDP: navigate forward |
| `https://<domain>/web-browser-test/api/new-tab` | HTTPS POST | gateway -> web_browser_test:8080 | CDP: open new tab |

## CDP (Chrome DevTools Protocol) Path

```
web_browser_test ---TCP---> web_browser:9223 (devtool_proxy/gost)
                                |
                            TCP forward
                                |
                                v
                        127.0.0.1:9222 (Chromium DevTools, loopback only)
```

- `chrome-remote-interface` library resolves `web_browser` hostname to IP via DNS
  before making HTTP requests, so the `Host` header contains an IP address
  (Chrome rejects non-IP/non-localhost Host headers since Chrome 66).
- Chrome policy `DeveloperToolsAvailability` must be `0` or `1` (not `2`)
  for CDP page-level sessions to work. Set via `app/web_browser/policies.json`.

## Debugging Commands

### Check if neko is healthy
```bash
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID \
  exec web_browser curl -s http://localhost:8080/web-browser/health
```

### Check what public IP neko is advertising for WebRTC
```bash
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID \
  exec web_browser printenv NEKO_WEBRTC_NAT1TO1
```
Must match VPS public IP. If `127.0.0.1`, WebRTC will fail (see known issues).

### Check neko/WebRTC logs
```bash
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID \
  logs web_browser 2>&1 | grep -i "ice\|webrtc\|error" | tail -20
```

### Check active WebRTC UDP flows
```bash
# iptables DNAT rules (always present when container is running)
iptables -t nat -L DOCKER -n | grep 520

# Active NAT sessions (only while a client is streaming)
conntrack -L -p udp --dport-nat 52000:52100

# Source IP = client public IP means direct UDP (not through gateway)
# Example: src=69.157.61.108 dst=10.162.0.23 sport=49074 dport=52050
```

### Check from client browser
Open `chrome://webrtc-internals/` in the tab viewing the neko stream.
- Look at "ICE Candidate pair": should show `<client_ip>:<port> <=> <vps_ip>:<52xxx>`
- If the remote address is NOT the VPS IP on a 52xxx port, media is not going direct.

### Check if devtool_proxy is reachable
```bash
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID \
  exec web_browser_test sh -c 'curl -s http://web_browser:9223/json/list'
```

### Restart web_browser + devtool_proxy together
`devtool_proxy` uses `network_mode: service:web_browser`. Recreating `web_browser`
destroys the shared network namespace, so `devtool_proxy` must always be
included:
```bash
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID \
  up --force-recreate -d web_browser devtool_proxy
```

## Known Issues & Fixes Applied

### 1. SANDBOX_PUBLIC_IP=127.0.0.1 on fresh VPS (fixed)

**Symptom:** Neko UI loads, "Start Stream" clicked, cat icon spins forever.
`printenv NEKO_WEBRTC_NAT1TO1` inside container shows `127.0.0.1`.

**Root cause:** `init.sh` runs `source init.env` which exports
`SANDBOX_PUBLIC_IP=127.0.0.1` (from `config.env`) into the shell. Then
`env > .env` writes it to disk. Later, the real public IP is fetched and
appended to `.env`. But docker compose **prioritizes shell environment
variables over `.env` file values**, so the stale `127.0.0.1` wins.

**Fix:** `app/rq_provision/cloud-init/init.sh` line 24:
```bash
export SANDBOX_PUBLIC_IP=$public_ip   # <-- added: update shell env
echo "SANDBOX_PUBLIC_IP=$public_ip" >> .env
```

### 2. DeveloperToolsAvailability=2 blocks CDP sessions (fixed)

**Symptom:** CDP HTTP endpoints (`/json/list`, tabs API) work, but any
page-level command (`Page.getNavigationHistory`) hangs forever or returns
"Session with given id not found."

**Root cause:** Neko image ships with Chrome policy
`DeveloperToolsAvailability: 2` (DevTools disabled). Chrome creates CDP
sessions but immediately invalidates them.

**Fix:** Custom `app/web_browser/policies.json` mounted into the container
with `DeveloperToolsAvailability: 1`. Volume mount in `sandbox_server.yml`:
```yaml
- ./app/web_browser/policies.json:/etc/chromium/policies/managed/policies.json:ro
```

### Browser file uploads

Chromium permits file-selection dialogs and mounts the active user worktree at
`/home/neko/Downloads`. In the Neko browser, use a site's upload button and
select images from the Downloads folder. Browser downloads are saved to the
same user worktree.

### 3. devtool_proxy orphaned on web_browser recreate

**Symptom:** `ECONNREFUSED` on port 9223 after recreating `web_browser`
without `devtool_proxy`.

**Root cause:** `devtool_proxy` uses `network_mode: service:web_browser`.
Recreating `web_browser` destroys the network namespace that `devtool_proxy`
was attached to.

**Fix:** Always recreate both together. Both now have `restart: always`.

### 4. Chrome rejects non-IP Host header (mitigated)

**Symptom:** `Host header is specified and is not an IP address or localhost`
from `chrome-remote-interface`.

**Root cause:** Chrome DevTools rejects HTTP requests with hostname-based
`Host` headers (since Chrome 66). However, `chrome-remote-interface` already
handles this internally by resolving hostnames to IPs before sending requests
(in `external-request.js`), so this is normally not an issue.

**Note:** The library's built-in DNS resolution handles this. No application-
level fix is needed as long as Docker DNS works (which it does on bridge
networks).
