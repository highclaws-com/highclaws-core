# Reverse SSH Tunnel

This document covers how a user's computer reaches a sandbox's reverse SSH
server. All reverse SSH traffic is carried inside an obfuscated TLS transport
(sing-box, VLESS + XTLS-Vision + REALITY) on the sandbox host's port `443`.
The plain reverse SSH port is not exposed publicly on self-hosted nodes.

## Mental Model

```text
user computer
  hc safe-expose <endpoint>
    └─ ssh -o ProxyCommand="hc-proxy ssh-tunnel <info>" tunnel@<host>
          └─ hc-proxy  (sing-box client: VLESS + Vision + REALITY)
                │  TLS over TCP, to <host>:443
                ▼
PVE host  (:443 sing-box server)
  route: user "slot-N" → 10.20.0.N:2022 only; everything else rejected
          │
          ▼
sandbox_env  (sshd on :2022, user "tunnel")
  -R 127.0.0.1:2222 → user computer's sshd :22
```

The user's SSH client speaks to the sandbox's sshd exactly as before. The
tunnel only changes how the bytes travel between the two: instead of a direct
TCP connection to the reverse SSH port, they ride inside a TLS stream on `443`
that is indistinguishable from ordinary HTTPS to an on-path observer.

## Why the Extra Transport

Some networks score, throttle, or reset long-lived connections to uncommon
ports and to IP addresses that carry traffic those networks do not recognize.
A plain SSH session to a dedicated port is an easy target, and because every
sandbox slot on a self-hosted node shares one host IP, a single penalized
connection can degrade reachability for every sandbox on that host.

Carrying reverse SSH inside a standard TLS stream on `443` keeps the traffic
looking like normal web traffic, so these sessions stay reliable from more
restrictive networks. This is the sole reason for the added transport; it is
not a performance feature.

## What Changes and What Does Not

Unchanged:

- `sshd` still runs inside `sandbox_env` on port `2022` as user `tunnel`,
  with the same key-only auth, `ForceCommand /bin/false`, and
  `PermitListen 127.0.0.1:2222` (see
  `app/sandbox_env_default/supervisor/reverse_ssh/sshd_config`).
- The reverse forward `-R 127.0.0.1:2222:127.0.0.1:22` is the same.
- Key issuance and rotation in `sandbox_mgr` (`/api/v1/ssh/key`) are the same.
- SSH remains a single TCP stream; there is no TCP-over-TCP nesting.

Changed:

- The public reverse SSH port mapping is removed on self-hosted nodes. sing-box
  on the host reaches `sandbox_env:2022` over the internal `10.20.0.0/24`
  network; nothing dials `2022` from outside the host.
- `hc safe-expose` always connects through the tunnel via an `ssh`
  `ProxyCommand`.

## Server: sing-box on the PVE Host

Each self-hosted (PVE) host runs sing-box as a systemd service listening on
`443`. The config is generated once at host setup by `scripts/pve_singbox.py`
and does not change at runtime.

Inbound (one per host):

- Protocol: VLESS, `flow: xtls-rprx-vision`.
- Transport security: REALITY, with a host keypair, a short ID, and a borrowed
  handshake server name (a TLS 1.3 + HTTP/2 site, ideally in a nearby network).
- Users: one per sandbox slot, `slot-2` … `slot-65`. Each UUID is derived as
  `HMAC(host_secret, slot)` so the set is reproducible from the host secret.

Routing:

- `auth_user = slot-N` AND `ip_cidr = 10.20.0.N/32` AND `port = 2022`
  → `direct`.
- Everything else → `reject`.

This route rule is the security boundary that keeps each user limited to their
own sandbox's sshd. It must never be widened beyond `10.20.0.N/32:2022`, or a
user could reach other destinations on the host network.

Generated secrets are written to `secrets/provision/pve/<ip>.singbox`
(REALITY public key, short ID, borrowed server name, host secret).

`pve_setup.sh` installs the sing-box release binary, renders the config, and
enables the service with `Restart=always`. Because reverse SSH has no direct
public port to fall back to, treat sing-box as a critical per-host service:
if it is down, reverse SSH is unavailable for every sandbox on that host.

### Version Pinning

Pin one sing-box version for both the host service and the `hc-proxy` client;
the config format can change between releases. The client transport must be
built with uTLS support (`-tags with_utls`), or REALITY fails at connect time.

## Client: hc-proxy and hc safe-expose

The existing `cli/proxy-helper` Go binary (`hc-proxy`) gains an `ssh-tunnel`
subcommand. `ssh` starts it as a `ProxyCommand`, so there is no local listening
port to manage: the helper opens one VLESS/REALITY connection to the host's
`10.20.0.N:2022` and copies bytes between that connection and its own
stdin/stdout. When `ssh` exits, the helper exits with it.

`hc safe-expose` builds the `ssh` invocation with:

```sh
ssh -N \
  -o BatchMode=yes \
  -o ExitOnForwardFailure=yes \
  -o HostKeyAlias=sandbox \
  -o UserKnownHostsFile=<cache>/known_hosts \
  -o StrictHostKeyChecking=yes \
  -o ProxyCommand="<hc-proxy path> ssh-tunnel <tunnel-info>" \
  -R 127.0.0.1:2222:127.0.0.1:22 \
  -i <key-file> \
  tunnel@<host>
```

The endpoint is the single base64url JSON value carrying the tunnel info
(server host, UUID, REALITY public key, short ID, borrowed server name) plus
the SSH `key` and `host_key`. The command takes it as a required argument; no
separate key argument or saved state is needed.

## Provisioning

`task_provision_selfhost.py` reads `secrets/provision/pve/<ip>.singbox` and
returns a `tunnel` object with its result (server host, UUID, public key, short
ID, borrowed server name). `rq_provision/main.py` surfaces that object in the
sandbox list so `hc` and the console can read it.

The reverse SSH port mapping (`2022`) is removed from `SANDBOX_PORTS` in both
`scripts/pve_netw_mapping.py` and `app/rq_provision/task_provision_selfhost.py`,
and `reverse_ssh_port` is dropped from the provision result and the sandbox
list.

### Other Providers

- **localhost (dev):** port `443` is the sandbox's own gateway, so there is no
  separate host for sing-box. The direct `2022` mapping is retained there.
- **GCE:** the VM's `443` is its gateway, and the GCE ingress rules
  (`scripts/gce_firewall_apply_allow_rules.sh`) open only `80/443/51820`.
  Confirm reverse SSH reachability before relying on the tunnel on GCE.

## Console

The reverse SSH dialog in `app/ui_console/src/SandboxView.vue` presents the
tunnel info in place of the former `upstream_ip:<reverse_ssh port>` endpoint,
so the user still copies a single value for `hc`.

## Implementation Plan

Estimated total: about 120 changed lines. None of this is implemented yet.

| # | File | Change | Size |
|---|---|---|---|
| 1 | `scripts/pve_singbox.py` (new) | Generate the host secret, REALITY keypair, and short ID on first run. Render the sing-box server config: VLESS + Vision + REALITY inbound on `443`, users `slot-2` … `slot-65` with `HMAC(host_secret, slot)` UUIDs, and the per-slot route rules plus a final `reject`. Write the client-facing values to `secrets/provision/pve/<ip>.singbox`. Reuse existing secrets on rerun so client configs stay valid. | ~50 |
| 2 | `scripts/pve_setup.sh` | Download the pinned sing-box release to the host, run `pve_singbox.py`, copy the config to `/etc/sing-box/config.json`, and install and enable a systemd unit with `Restart=always`. | ~6 |
| 3 | `scripts/pve_netw_mapping.py` | Remove `2022: 6` from `SANDBOX_PORTS`. | −1 |
| 4 | `app/rq_provision/task_provision_selfhost.py` | Remove `2022: 6` from `SANDBOX_PORTS` and `reverse_ssh_port` from the result. Read `<ip>.singbox` and return `tunnel={server, uuid, pbk, sid, sni}`, with `uuid` derived for this VM's slot. | ~10 |
| 5 | `app/rq_provision/main.py` | Drop `reverse_ssh` from `mapped_ports` (keep it for localhost), and add `tunnel` from the provision result to each sandbox list row. | ~4 |
| 6 | `cli/proxy-helper/main.go` | Add `ssh-tunnel <tunnel-info>`: build a sing-box VLESS/REALITY outbound, dial `10.20.0.N:2022`, then copy bytes between stdin/stdout and the connection. | ~40 |
| 7 | `cli/proxy-helper/go.mod` + release build | Add the pinned sing-box module and build with `-tags with_utls`. | 1–2 |
| 8 | `cli/src/commands/safe-expose.ts` | Take the endpoint as a required positional argument; decode the SSH `key` and `host_key` from it and use both in the `ssh` invocation with `-o ProxyCommand=<hc-proxy> ssh-tunnel <endpoint>` connecting to `tunnel@sandbox`. | ~10 |
| 9 | `cli/src/config.ts` | Remove the saved reverse SSH config. | ~2 |
| 10 | `app/ui_console/src/SandboxView.vue` (~`:2182`, `:3335`) | Show the tunnel info in the reverse SSH dialog in place of `upstream_ip:mapped_ports.reverse_ssh`. | ~5–10 |
| 11 | `app/ui_console/src/locales/*/translation.json` | Rename the `reverse_ssh_endpoint` label if the dialog's wording changes. | small |
| 12 | `cli/README.md` | Replace the old endpoint/key instructions with the single endpoint argument. | small |

Unchanged: `sshd_config`, `sandbox_server.yml` (`2022` stays mapped inside the
VM for the host to reach), and the `sandbox_mgr` key endpoints.

### Verification

1. On one PVE host, confirm `ss -tlnp` shows sing-box on `443` and that
   connections to the old public reverse SSH port are refused.
2. Run `hc safe-expose` against a sandbox on that host. Then confirm
   `GET /api/v1/ssh/status` reports `connected: true`, and that
   `ssh -p 2222 <user>@localhost` works from inside the sandbox.
3. Using a valid UUID for slot N, try to reach `10.20.0.M:2022` (M ≠ N) and
   an external address. Both attempts must be rejected.
4. Restart sing-box and check that the tunnel reconnects after `hc` is rerun.

## Rollout Order

Closing the direct port breaks older `hc` builds that still dial the saved
`endpoint`. Roll out in this order:

1. Release the new `hc` and console that use the tunnel.
2. Deploy sing-box to every PVE host (`pve_setup.sh`).
3. Remove the `2022` mapping in nftables and reload on each host.

## Overhead

The added transport is cheap; only connection setup is noticeable.

| Cost | Estimate | Cause |
|---|---|---|
| Connection setup | +1 round trip, once | REALITY TLS 1.3 handshake precedes the SSH handshake; the VLESS header rides the first data frame and adds no wait of its own. |
| Bulk transfer | < 1% more bytes | ~22 bytes per TLS record of up to 16 KB. |
| Interactive packets | +~22 bytes each | Large in percentage on a tiny keystroke packet, negligible in absolute bytes. |
| Vision padding | a few KB, once | Vision pads only the first few packets of a connection. |
| Per-packet delay | well under 1 ms | One extra user-space hop on each side (helper pipe, host relay). |
| CPU / memory | negligible | One extra AEAD layer per side; at most 64 slots per host. |

SSH stays a single TCP stream, so there is no TCP-over-TCP amplification, and
the network path to the same host IP still sets the throughput ceiling. In
practice a session feels like direct SSH once connected, and often more
reliable on restrictive networks.
