#!/usr/bin/env bash
set -euo pipefail

EXAMPLE_URL="https://cloud.debian.org/images/cloud/trixie/20260525-2489/"
EXAMPLE_URL+="debian-13-genericcloud-amd64-20260525-2489.qcow2"

if [ $# -ne 2 ]; then
	echo "Example:"
	echo "  $0 1.2.3.4 $EXAMPLE_URL"
	exit 1
fi

PVE_IP=${1}
IMAGE_URL=${2}

PVE_KEY=${PVE_KEY:-./secrets/provision/id_ed25519}
SSH_OPTS="-i $PVE_KEY -o StrictHostKeyChecking=no"
SSH_ADDR=root@$PVE_IP

# Minimal PVE specs:
# RAM: 250 G
# Disk: 480 G
# capacity: 25 users, each 10G RAM and 19G Disk

CORES=${CORES:-2}
MEMORY=${MEMORY:-10240}
DISK_SIZE=${DISK_SIZE:-19G} # minimal 15G to hold pre-fetched docker images

echo "📦 Preparing Proxmox host and copying template files"
ssh -T $SSH_OPTS "$SSH_ADDR" "rm -rf /tmp/pve-template-staging && mkdir -p /tmp/pve-template-staging/secrets"
scp $SSH_OPTS config.env         "$SSH_ADDR:/tmp/pve-template-staging/config.env"
scp $SSH_OPTS secrets/config.env "$SSH_ADDR:/tmp/pve-template-staging/secrets/config.env"
scp $SSH_OPTS sandbox_server.yml "$SSH_ADDR:/tmp/pve-template-staging/sandbox_server.yml"
scp $SSH_OPTS scripts/pve_template_roll.init.sh "$SSH_ADDR:/tmp/pve-template-staging/init.sh"
scp $SSH_OPTS scripts/pve_template_roll.remote.sh "$SSH_ADDR:/tmp/pve-template-staging/remote.sh"
scp $SSH_OPTS scripts/pve_template_roll.cloud-init.yml "$SSH_ADDR:/tmp/pve-template-staging/cloud-init.yml"

ssh -T $SSH_OPTS "$SSH_ADDR" \
	"IMAGE_URL='$IMAGE_URL' \
	MEMORY='$MEMORY' \
	CORES='$CORES' \
	DISK_SIZE='$DISK_SIZE' \
	bash /tmp/pve-template-staging/remote.sh"
