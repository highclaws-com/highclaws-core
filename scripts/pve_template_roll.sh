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
IMAGE_NAME=${IMAGE_URL##*/}

PVE_KEY=${PVE_KEY:-./secrets/provision/id_ed25519}
SSH_OPTS="-i $PVE_KEY -o StrictHostKeyChecking=no"
SSH_ADDR=root@$PVE_IP

CORES=${CORES:-2}
MEMORY=${MEMORY:-8192}
DISK_SIZE=${DISK_SIZE:-25G} # minimal 15G to hold pre-fetched docker images

STAGING_VMID=${STAGING_VMID:-9900}
TEMPLATE_TAG=${TEMPLATE_TAG:-sandbox-template}
ACTIVE_TAG=${ACTIVE_TAG:-sandbox-template-active}
TEMPLATE_NAME=${IMAGE_NAME%.qcow2}

ssh -T $SSH_OPTS "$SSH_ADDR" "rm -rf /tmp/pve-template-staging && mkdir -p /tmp/pve-template-staging/secrets"
scp $SSH_OPTS config.env         "$SSH_ADDR:/tmp/pve-template-staging/config.env"
scp $SSH_OPTS secrets/config.env "$SSH_ADDR:/tmp/pve-template-staging/secrets/config.env"
scp $SSH_OPTS sandbox_server.yml "$SSH_ADDR:/tmp/pve-template-staging/sandbox_server.yml"
scp $SSH_OPTS scripts/pve_template_roll.init.sh "$SSH_ADDR:/tmp/pve-template-staging/init.sh"
scp $SSH_OPTS scripts/pve_template_roll.cloud-init.yml "$SSH_ADDR:/tmp/pve-template-staging/cloud-init.yml"
scp $SSH_OPTS scripts/pve_template_roll.remote.sh "$SSH_ADDR:/tmp/pve-template-staging/remote.sh"

ssh -T $SSH_OPTS "$SSH_ADDR" \
	"IMAGE_URL='$IMAGE_URL' \
	IMAGE_NAME='$IMAGE_NAME' \
	TEMPLATE_NAME='$TEMPLATE_NAME' \
	STAGING_VMID='$STAGING_VMID' \
	TEMPLATE_TAG='$TEMPLATE_TAG' \
	ACTIVE_TAG='$ACTIVE_TAG' \
	MEMORY='$MEMORY' \
	CORES='$CORES' \
	DISK_SIZE='$DISK_SIZE' \
	bash /tmp/pve-template-staging/remote.sh"
