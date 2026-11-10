import argparse
import json
import os
import secrets
import subprocess
import uuid
from pathlib import Path


NFT_TEMPLATE = """#!/usr/sbin/nft -f

table ip sandbox_nat
delete table ip sandbox_nat # for idempotency

table ip sandbox_nat {
    map tcp_port_to_sys_service {
        typeof tcp dport : ip daddr . tcp dport
        elements = {
{{TCP_PORT_TO_SYS_SERVICE_ELEMENTS}}
        }
    }

    map udp_port_to_usr_service {
        typeof udp dport : ip daddr . udp dport
        elements = {
{{UDP_PORT_TO_USR_SERVICE_ELEMENTS}}
        }
    }

    chain postrouting {
        type nat hook postrouting priority 100; policy accept;
{{HAIRPIN_SNAT_RULE}}
        ip saddr 10.20.0.0/24 oifname "{{PHYSICAL_NIC}}" masquerade
    }

    chain prerouting {
        type nat hook prerouting priority -100; policy accept;
        iifname "{{PHYSICAL_NIC}}" meta l4proto tcp dnat ip to tcp dport map @tcp_port_to_sys_service
        iifname "{{PHYSICAL_NIC}}" meta l4proto udp dnat ip to udp dport map @udp_port_to_usr_service
{{HAIRPIN_DNAT_RULE}}
{{WG_DNAT_RULES}}
{{WEBRTC_DNAT_RULES}}
    }
}
"""
INDENT = " " * 12

# 512GiB host memory / 8GiB per sandbox = 64 sandboxes.
SANDBOX_SLOT_STOP = 66
SANDBOX_SLOTS = range(2, SANDBOX_SLOT_STOP)
PORT_BLOCK_BASE = 10000
PORT_BLOCK_SIZE = 256
WEBRTC_PORT_OFFSET_START = 128
WEBRTC_PORT_COUNT = PORT_BLOCK_SIZE - WEBRTC_PORT_OFFSET_START
# WireGuard has a separate UDP mapping outside the system and user port offsets.
WG_PORT_OFFSET = WEBRTC_PORT_OFFSET_START - 1
WG_GUEST_PORT = 51820
# Sandbox TCP ports reachable only through the authenticated host transport.
REVERSE_SSH_PORT = 2022
FORWARD_TCP_PORT = 2023
SANDBOX_PORTS = {
    22:   0,
    8912: 1,
    873:  2,
    8090: 3,
    443:  4,
    80:   5,
}
SANDBOX_USR_PORTS = range(8000, 8081)
for port in SANDBOX_USR_PORTS:
    SANDBOX_PORTS[port] = 10 + port - SANDBOX_USR_PORTS.start


def public_port(slot, guest_port):
    sandbox_id = slot - 2
    return PORT_BLOCK_BASE + (sandbox_id * PORT_BLOCK_SIZE) + SANDBOX_PORTS[guest_port]


def public_webrtc_port_range(slot):
    sandbox_id = slot - 2
    start = PORT_BLOCK_BASE + (sandbox_id * PORT_BLOCK_SIZE) + WEBRTC_PORT_OFFSET_START
    return start, start + WEBRTC_PORT_COUNT - 1


def public_wg_port(slot):
    sandbox_id = slot - 2
    return PORT_BLOCK_BASE + (sandbox_id * PORT_BLOCK_SIZE) + WG_PORT_OFFSET


def port_to_ip_elements(ports):
    elements = []

    for slot in SANDBOX_SLOTS:
        for guest_port in ports:
            elements.append(
                f"{INDENT}{public_port(slot, guest_port)} : 10.20.0.{slot} . {guest_port},"
            )

    return "\n".join(elements)


def webrtc_dnat_rules():
    rules = []

    for slot in SANDBOX_SLOTS:
        start, end = public_webrtc_port_range(slot)
        rules.append(
            f'{INDENT}iifname "{{{{PHYSICAL_NIC}}}}" udp dport {start}-{end} dnat to 10.20.0.{slot}'
        )

    return "\n".join(rules)


def wg_dnat_rules():
    return "\n".join(
        f'{INDENT}iifname "{{{{PHYSICAL_NIC}}}}" udp dport {public_wg_port(slot)} '
        f'dnat to 10.20.0.{slot}:{WG_GUEST_PORT}'
        for slot in SANDBOX_SLOTS
    )


def configure_singbox(server, directory):
    os.umask(0o077)
    directory.mkdir(parents=True, exist_ok=True)
    config_path = directory / "singbox-server.json"
    if config_path.exists():
        return

    keys = dict(
        line.split(": ", 1)
        for line in subprocess.check_output(
            ["sing-box", "generate", "reality-keypair"], text=True,
        ).strip().splitlines()
    )
    sni = os.environ.get("REALITY_SERVER_NAME", "www.cloudflare.com")
    sid = secrets.token_hex(8)
    users, rules, tunnels = [], [], {}

    for slot in SANDBOX_SLOTS:
        ip = f"10.20.0.{slot}"
        user = {
            "name": f"slot-{slot}",
            "uuid": str(uuid.uuid4()),
            "flow": "xtls-rprx-vision",
        }
        users.append(user)
        rules.append({
            "auth_user": user["name"],
            "network": "tcp",
            "ip_cidr": f"{ip}/32",
            "port": [REVERSE_SSH_PORT, FORWARD_TCP_PORT],
            "action": "route",
            "outbound": "direct",
        })
        tunnels[ip] = dict(
            server=server,
            destination=ip,
            uuid=user["uuid"],
            pbk=keys["PublicKey"],
            sid=sid,
            sni=sni,
        )

    config = {
        "dns": {"servers": [{"type": "local", "tag": "local"}]},
        "inbounds": [{
            "type": "vless",
            "listen": "0.0.0.0",
            "listen_port": 443,
            "users": users,
            "tls": {
                "enabled": True,
                "server_name": sni,
                "reality": {
                    "enabled": True,
                    "private_key": keys["PrivateKey"],
                    "short_id": [sid],
                    "handshake": {"server": sni, "server_port": 443},
                },
            },
        }],
        "outbounds": [{"type": "direct", "tag": "direct"}],
        "route": {
            "default_domain_resolver": "local",
            "rules": rules + [{"action": "reject"}],
        },
    }

    (directory / "singbox-client.json").write_text(json.dumps(tunnels))
    config_path.write_text(json.dumps(config, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--physical-nic", default="eth0")
    parser.add_argument("--public-ip")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--singbox-output", type=Path)
    args = parser.parse_args()

    if args.singbox_output:
        if not args.public_ip:
            parser.error("--singbox-output requires --public-ip")
        configure_singbox(args.public_ip, args.singbox_output)
        parser.exit()

    text = NFT_TEMPLATE
    text = text.replace(
        "{{TCP_PORT_TO_SYS_SERVICE_ELEMENTS}}",
        port_to_ip_elements([
            port for port in SANDBOX_PORTS if port not in SANDBOX_USR_PORTS
        ]),
    )
    text = text.replace(
        "{{UDP_PORT_TO_USR_SERVICE_ELEMENTS}}",
        port_to_ip_elements(SANDBOX_USR_PORTS),
    )
    text = text.replace("{{WG_DNAT_RULES}}", wg_dnat_rules())
    text = text.replace("{{WEBRTC_DNAT_RULES}}", webrtc_dnat_rules())
    text = text.replace("{{PHYSICAL_NIC}}", args.physical_nic)
    text = text.replace("{{HAIRPIN_DNAT_RULE}}", (
        "\n".join(
            f"{INDENT}ip saddr 10.20.0.0/24 ip daddr {args.public_ip} "
            f"meta l4proto {protocol} dnat ip to {protocol} dport map @{mapping}"
            for protocol, mapping in (
                ("tcp", "tcp_port_to_sys_service"),
                ("udp", "udp_port_to_usr_service"),
            )
        )
    ) if args.public_ip else "")
    text = text.replace("{{HAIRPIN_SNAT_RULE}}", (
        f"{INDENT}ip saddr 10.20.0.0/24 ip daddr 10.20.0.0/24 ct status dnat masquerade"
    ) if args.public_ip else "")
    if args.output:
        args.output.write_text(text)
    else:
        print(text, end="")
