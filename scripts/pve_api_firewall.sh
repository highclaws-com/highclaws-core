#!/usr/bin/env bash

usage() {
	echo "Usage: $0 <pve-ip> [whitelist-ip ...]"
	echo "Example: $0 138.201.134.206 1.2.3.4 5.6.7.8"
}

if [ $# -lt 1 ]; then
	usage
	exit 1
fi

PVE_IP=${1}
shift

# Rebuild "$@" as the whitelist: always include this controller IP first,
# then append any extra whitelist IPs passed by hand.
set -- "${CTR_IP:-$(curl -fsS http://checkip.amazonaws.com)}" "$@"

SSH_ADDR=root@$PVE_IP
PVE_KEY=${PVE_KEY:-./secrets/provision/id_ed25519}
SSH_OPTS="-i $PVE_KEY -o StrictHostKeyChecking=no"

set -e

whitelist=$(printf '%s\n' "$@")

ssh -T $SSH_OPTS $SSH_ADDR "WHITELIST_IPS='$whitelist' bash -s" << 'EOF'
set -e

iptables -F INPUT

for ip in $WHITELIST_IPS; do
	iptables -A INPUT -p tcp --dport 8006 -s "$ip" -j ACCEPT
done

iptables -A INPUT -p tcp --dport 8006 -j DROP
iptables -L INPUT -n -v --line-numbers
EOF

echo "✅ API firewall: curl --insecure https://${PVE_IP}:8006/ | head -10"
