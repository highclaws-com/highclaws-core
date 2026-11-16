# Authenticated Sandbox TCP Transport

Self-hosted nodes use a host-level VLESS + XTLS-Vision + REALITY listener
for authenticated TCP access to individual sandboxes. The configuration owner
is `scripts/pve_netw_mapping.py`; `scripts/pve_singbox.sh` installs and runs it.

## Connection Paths

```text
user computer → PVE host TCP 443 (VLESS + REALITY)
                  │ slot credentials and destination restriction
                  ├─ own sandbox TCP 2022 → Reverse SSH Tunnel
                  │                         └─ sandbox loopback <client port>, e.g. 2222
                  │                              → user computer TCP 22
                  └─ own sandbox TCP 2023 → Forward TCP Tunnel
```

The host authorizes the authenticated slot, the exact sandbox IP, the TCP
network, and the allowed destination ports together. All other requests are
rejected, including another slot's sandbox and arbitrary Internet targets.
Both sandbox listeners are published by `sandbox_server.yml` for the host to
reach internally; neither receives a public PVE DNAT mapping.

REALITY changes the transport appearance. It does not guarantee reachability
or immunity from IP blocking. A service's Internet egress still uses the
host's NAT and shared public IP unless configured otherwise.

## Reverse SSH Tunnel

`cli/src/commands/safe-expose.ts` starts SSH with
`hc-proxy ssh-tunnel` as its ProxyCommand. The helper in
`cli/proxy-helper/ssh_tunnel.go` opens a stream to port `2022` of the
endpoint's `destination` and relays stdin/stdout. The SSH client requests the
remote forward from sandbox loopback to the user's local SSH server.

The SSH server policy is owned by
`app/sandbox_env_default/supervisor/reverse_ssh/sshd_config`.
Each client has its own key, login user, and sandbox port, issued by the
sandbox manager's `/api/v1/ssh/clients` endpoints in
`app/sandbox_mgr/reverse_tunnel.py`.
The CLI usage and saved endpoint behavior are documented in `cli/README.md`.

## Forward TCP Tunnel

The Forward TCP Tunnel carries whatever TCP application protocol the user
and agent choose. The user initiates the connection to the sandbox; once
connected, both sides can send data. The tunnel does not itself let the
sandbox initiate new connections to the user's computer. No service or
application protocol is provided for it out of the box.

`cli/src/commands/safe-forward.ts` starts `hc-proxy forward`, which listens on
a local port and relays each connection to port `2023` of the endpoint's
`destination`.

The agent installs a service as needed, binds it to all container interfaces,
and configures its authentication and User Supervisor definition. The user
points a compatible client at the local port. A TCP stream can carry DNS queries
using an appropriate application protocol; this does not provide native UDP.

The endpoint is base64url JSON. It contains `server`, `destination`, `uuid`,
`pbk`, `sid`, and `sni`, plus the SSH `key` and `host_key` supplied by the
console. `destination` is the sandbox IP without a port, e.g. `10.20.0.5`;
each CLI command adds its own port. The SSH key fields are not transport
credentials and are unnecessary for the Forward TCP Tunnel.

The endpoint is secret. Do not publish it with a website or embed it in a
public URL. Transport authentication uses slot credentials, not a platform
JWT; user-created services do not receive a long-lived platform JWT.

## Configuration and Provisioning

`configure_singbox()` in `scripts/pve_netw_mapping.py` generates the server
configuration and per-slot client data on initial host setup. It skips
generation when the server configuration already exists. Slot credentials
are generated ahead of sandbox allocation; no per-allocation route update
is performed.

`scripts/pve_save_secrets.sh` retrieves the generated client data.
`app/rq_provision/task_provision_selfhost.py` selects the allocated sandbox's
entry and returns it as `reverse_ssh_port`. The provision API exposes it as
`mapped_ports.reverse_ssh`; the console combines it with the SSH keys when
building the endpoint. The same transport data supports the Forward TCP
Tunnel without a new API field.

Host binary installation and version selection are owned by
`scripts/pve_singbox.sh`; client dependencies and build tags are owned by
`cli/proxy-helper/go.mod` and the CLI build configuration.
The host relay described here is specific to self-hosted PVE nodes.

## Public Services

User service port numbers retain their existing slot offsets, but their
public DNAT and Docker publication use UDP only. The mapping source is
`scripts/pve_netw_mapping.py`; the provisioned range is injected into
`/home/agent/AGENTS.md`. UDP hairpin access uses the same mapping.

System TCP mappings, including the sandbox mTLS gateway, remain separate.
WireGuard and WebRTC retain their dedicated UDP mappings. Removing the user
TCP mappings does not remove these system entrances.

Public websites and webhooks use Cloudflare Tunnel and user-owned domains
for stable addresses. Quick Tunnels provide temporary addresses. Arbitrary
user services are not registered under the platform's gateway domain.
Application authentication belongs to the user-created service.

## Verification

- Validate generated nftables and sing-box configurations.
- Verify each slot can reach its own allowed TCP entrances but not another
  slot, an unlisted port, an Internet destination, or a UDP destination
  through the host transport.
- Verify the original reverse SSH forward still reaches the user's SSH server.
- Use a temporary TCP service to verify bidirectional data transfer through
  the Forward TCP Tunnel with a user-initiated connection.
- Verify user UDP forwarding, including hairpin traffic, and the absence of
  user TCP mappings; check the system TCP and dedicated UDP mappings separately.
