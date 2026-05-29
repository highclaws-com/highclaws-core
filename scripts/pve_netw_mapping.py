import argparse
from pathlib import Path


NFT_TEMPLATE = """#!/usr/sbin/nft -f

table ip sandbox_nat
flush table ip sandbox_nat # for idempotency

table ip sandbox_nat {
    map port_to_service {
        typeof tcp dport : ip daddr . tcp dport
        elements = {
{{PORT_TO_IP_ELEMENTS}}
        }
    }

    chain postrouting {
        type nat hook postrouting priority 100; policy accept;
        ip saddr 10.20.0.0/24 oifname "{{PHYSICAL_NIC}}" masquerade
    }

    chain prerouting {
        type nat hook prerouting priority -100; policy accept;
        iifname "{{PHYSICAL_NIC}}" meta l4proto tcp dnat ip to tcp dport map @port_to_service
    }
}
"""

SANDBOX_SLOTS = range(2, 255)
SANDBOX_PORTS = {
    22:   0,
    8912: 1,
    873:  2,
    8079: 3,
    443:  4,
    80:   5,
    8000: 10,
    8080: 11,
}
PORT_BLOCK_BASE = 10000
PORT_BLOCK_SIZE = 50
INDENT = " " * 12


def public_port(slot, guest_port):
    sandbox_id = slot - 2
    return PORT_BLOCK_BASE + (sandbox_id * PORT_BLOCK_SIZE) + SANDBOX_PORTS[guest_port]


def port_to_ip_elements():
    elements = []

    for slot in SANDBOX_SLOTS:
        for guest_port in SANDBOX_PORTS.keys():
            elements.append(
                f"{INDENT}{public_port(slot, guest_port)} : 10.20.0.{slot} . {guest_port},"
            )

    return "\n".join(elements)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--physical-nic", default="eth0")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    text = NFT_TEMPLATE
    text = text.replace("{{PHYSICAL_NIC}}", args.physical_nic)
    text = text.replace("{{PORT_TO_IP_ELEMENTS}}", port_to_ip_elements())
    if args.output:
        args.output.write_text(text)
    else:
        print(text, end="")
