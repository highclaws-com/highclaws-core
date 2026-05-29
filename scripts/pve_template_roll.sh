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

TEMPLATE_VMID=${TEMPLATE_VMID:-9000}
STAGING_VMID=${STAGING_VMID:-9900}
TEMPLATE_NAME=${IMAGE_NAME%.qcow2}

ssh -T $SSH_OPTS "$SSH_ADDR" "rm -rf /tmp/pve-template-staging && mkdir -p /tmp/pve-template-staging/secrets"
scp $SSH_OPTS config.env         "$SSH_ADDR:/tmp/pve-template-staging/config.env"
scp $SSH_OPTS secrets/config.env "$SSH_ADDR:/tmp/pve-template-staging/secrets/config.env"
scp $SSH_OPTS sandbox_server.yml "$SSH_ADDR:/tmp/pve-template-staging/sandbox_server.yml"
scp $SSH_OPTS scripts/pve_template_roll.init.sh "$SSH_ADDR:/tmp/pve-template-staging/init.sh"
scp $SSH_OPTS scripts/pve_template_roll.cloud-init.yml "$SSH_ADDR:/tmp/pve-template-staging/cloud-init.yml"

ssh -T $SSH_OPTS "$SSH_ADDR" \
	"IMAGE_URL='$IMAGE_URL' \
	IMAGE_NAME='$IMAGE_NAME' \
	TEMPLATE_NAME='$TEMPLATE_NAME' \
	TEMPLATE_VMID='$TEMPLATE_VMID' \
	STAGING_VMID='$STAGING_VMID' \
	MEMORY='$MEMORY' \
	CORES='$CORES' \
	DISK_SIZE='$DISK_SIZE' \
	bash -s" <<'EOF'
set -euo pipefail

image_dir=/var/lib/vz/template/qcow2
image_path=$image_dir/$IMAGE_NAME
snippet_name=cloud-init-staging-$STAGING_VMID.yml

mkdir -p "$image_dir"
rm -f "$image_path.tmp"

if qm status "$STAGING_VMID" >/dev/null 2>&1; then
	if qm status "$STAGING_VMID" | grep -q "status: running"; then
		echo "🛑 Stopping previous staging VM $STAGING_VMID"
		qm stop "$STAGING_VMID"
		qm wait "$STAGING_VMID"
	fi

	echo "🧹 Removing previous staging VM $STAGING_VMID"
	qm destroy "$STAGING_VMID" --destroy-unreferenced-disks 1 --purge 1
fi

if [ ! -s "$image_path" ]; then
	find "$image_dir" -mindepth 1 -delete
	echo "📥 Downloading $IMAGE_URL"
	curl -fL "$IMAGE_URL" -o "$image_path.tmp"
	mv "$image_path.tmp" "$image_path"
else
	echo "✅ Reusing $image_path"
fi

echo "🧱 Creating staging template VM $STAGING_VMID"
qm create "$STAGING_VMID" \
	--name "$TEMPLATE_NAME-staging" \
	--pool sandbox-pool \
	--memory "$MEMORY" \
	--cores "$CORES" \
	--net0 "virtio,bridge=vmbr1" \
	--ostype l26 \
	--agent enabled=1

echo "💽 Importing disk into local-lvm"
qm importdisk "$STAGING_VMID" "$image_path" local-lvm
qm set "$STAGING_VMID" --scsihw virtio-scsi-pci --scsi0 "local-lvm:vm-$STAGING_VMID-disk-0"

echo "📏 Resizing disk to $DISK_SIZE"
qm disk resize "$STAGING_VMID" scsi0 "$DISK_SIZE"

qm set "$STAGING_VMID" --ide2 local-lvm:cloudinit
qm set "$STAGING_VMID" --ipconfig0 "ip=10.20.0.254/24,gw=10.20.0.1"
qm set "$STAGING_VMID" --nameserver 1.1.1.1
qm set "$STAGING_VMID" --boot c --bootdisk scsi0
qm set "$STAGING_VMID" --serial0 socket --vga serial0

echo "🐳 Preparing Docker image pull inside staging VM $STAGING_VMID"
env_b64=$(base64 -w0 /tmp/pve-template-staging/config.env)
senv_b64=$(base64 -w0 /tmp/pve-template-staging/secrets/config.env)
compose_b64=$(base64 -w0 /tmp/pve-template-staging/sandbox_server.yml)
init_b64=$(base64 -w0 /tmp/pve-template-staging/init.sh)
mkdir -p /var/lib/vz/snippets

cloud_init=$(cat /tmp/pve-template-staging/cloud-init.yml)
cloud_init=${cloud_init//SENV_IN_BASE64/$senv_b64}
cloud_init=${cloud_init//ENV_IN_BASE64/$env_b64}
cloud_init=${cloud_init//SANDBOX_SERVER_YML_IN_BASE64/$compose_b64}
cloud_init=${cloud_init//INIT_SH_IN_BASE64/$init_b64}
printf '%s\n' "$cloud_init" > "/var/lib/vz/snippets/$snippet_name"

qm set "$STAGING_VMID" --cicustom "user=local:snippets/$snippet_name"

echo "🚀 Booting staging VM $STAGING_VMID to pre-pull Docker images"
qm start "$STAGING_VMID"
qm wait "$STAGING_VMID"

qm set "$STAGING_VMID" --delete cicustom
qm set "$STAGING_VMID" --delete ipconfig0
qm set "$STAGING_VMID" --delete nameserver

echo "📦 Converting staging VM $STAGING_VMID to template"
qm template "$STAGING_VMID"

echo "🔁 Promoting staging template $STAGING_VMID to $TEMPLATE_VMID"
if qm status "$TEMPLATE_VMID" >/dev/null 2>&1; then
	qm destroy "$TEMPLATE_VMID" --destroy-unreferenced-disks 1 --purge 1 || {
		echo "🔒 Existing template $TEMPLATE_VMID still has references; staging template remains at $STAGING_VMID"
		exit 0
	}
fi

qm clone "$STAGING_VMID" "$TEMPLATE_VMID" \
	--name "$TEMPLATE_NAME" \
	--full 1 \
	--pool sandbox-pool
qm template "$TEMPLATE_VMID"
rm -rf "$image_path.tmp" "/var/lib/vz/snippets/$snippet_name" /tmp/pve-template-staging

echo "🎉 Template ready: $TEMPLATE_VMID ($TEMPLATE_NAME)"
EOF
