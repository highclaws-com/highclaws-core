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
# Cores: 6 core, 12 thread
# RAM: 250 G
# Disk: 850 G (assuming SSD)
# Net: 1 GBit uplink
# capacity: 25 users, each 10G RAM and 32G logical disk from soft clone
CORES=${CORES:-2}
MEMORY=${MEMORY:-10240}
DISK_SIZE=${DISK_SIZE:-46G} # 16 + 30 = 46, with minimal 16G including pre-fetched docker images

# -------------------------------------------------------------------------------------------------
# | Resource | Bare Metal Limit       | Our Sandbox Cap    | Unit Match & Rationale for 25 Users    |
# |----------|------------------------|--------------------|----------------------------------------|
# | Network  | 1 GBit (~125 MB/s)     | 10 MB/s (~80 Mbps) | It takes 12 VMs maxing out to saturate |
# |          |                        |                    | host. 80 Mbps is plenty for dev work.  |
# | Disk BW  | SATA SSD (~550 MB/s)   | 45 MB/s            | 12 VMs maxing out will saturate host.  |
# |          |                        |                    | Safe for parallel AI Agent execution.  |
# | IOPS     | Basic SSD (~100k IOPS) | 3000 RD / 2000 WR  | 25 VMs * 3k = 75k IOPS. Fits nicely on |
# |          |                        |                    | modern SSDs preventing noisy neighbors.|
# -------------------------------------------------------------------------------------------------
NET_RATE=${NET_RATE:-10}
DISK_MBPS_RD=${DISK_MBPS_RD:-45}
DISK_MBPS_WR=${DISK_MBPS_WR:-45}
DISK_IOPS_RD=${DISK_IOPS_RD:-3000}
DISK_IOPS_WR=${DISK_IOPS_WR:-2000}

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
	DISK_MBPS_RD='$DISK_MBPS_RD' \
	DISK_MBPS_WR='$DISK_MBPS_WR' \
	DISK_IOPS_RD='$DISK_IOPS_RD' \
	DISK_IOPS_WR='$DISK_IOPS_WR' \
	NET_RATE='$NET_RATE' \
	bash /tmp/pve-template-staging/remote.sh"
