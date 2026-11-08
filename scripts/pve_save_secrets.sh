#!/usr/bin/env bash

usage() {
	echo "Usage: $0 <ssh-user> <pve-ip>"
	echo "Example: $0 root 1.2.3.4"
}

if [ $# -ne 2 ]; then
	usage
	exit 1
fi

SSH_USER=${1}
PVE_IP=${2}
SSH_ADDR=$SSH_USER@$PVE_IP
PVE_KEY=${PVE_KEY:-./secrets/provision/id_ed25519}
SSH_OPTS="-i $PVE_KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"

set -e

mkdir -p secrets/provision/pve
scp $SSH_OPTS $SSH_ADDR:/etc/pve/pve-root-ca.pem      ./secrets/provision/pve/${PVE_IP}.pem
scp $SSH_OPTS $SSH_ADDR:/etc/pve/sandboxer_token.json ./secrets/provision/pve/${PVE_IP}.token
scp $SSH_OPTS "$SSH_ADDR:/etc/sing-box/singbox-client.json" "./secrets/provision/pve/${PVE_IP}.singbox"

echo "✅ PVE secrets saved"
