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

TEMPLATE_VMID=${TEMPLATE_VMID:-9000}
TEMPLATE_NAME=${IMAGE_NAME%.qcow2}

ssh -T $SSH_OPTS "$SSH_ADDR" \
	"IMAGE_URL='$IMAGE_URL' \
	IMAGE_NAME='$IMAGE_NAME' \
	TEMPLATE_NAME='$TEMPLATE_NAME' \
	TEMPLATE_VMID='$TEMPLATE_VMID' \
	MEMORY='$MEMORY' \
	CORES='$CORES' \
	bash -s" <<'EOF'
set -euo pipefail

image_dir=/var/lib/vz/template/qcow2
image_path=$image_dir/$IMAGE_NAME

mkdir -p "$image_dir"
rm -f "$image_path.tmp"

if qm status "$TEMPLATE_VMID" >/dev/null 2>&1; then
	echo "🧹 Removing old template VM $TEMPLATE_VMID"
	qm destroy "$TEMPLATE_VMID" --destroy-unreferenced-disks 1 --purge 1 || {
		echo "🔒 Template $TEMPLATE_VMID still has references; keeping it"
		exit 0
	}
fi

if [ ! -s "$image_path" ]; then
	find "$image_dir" -mindepth 1 -delete
	echo "📥 Downloading $IMAGE_URL"
	curl -fL "$IMAGE_URL" -o "$image_path.tmp"
	mv "$image_path.tmp" "$image_path"
else
	echo "✅ Reusing $image_path"
fi

echo "🧱 Creating template VM $TEMPLATE_VMID"
qm create "$TEMPLATE_VMID" \
	--name "$TEMPLATE_NAME" \
	--pool sandbox-pool \
	--memory "$MEMORY" \
	--cores "$CORES" \
	--net0 "virtio,bridge=vmbr1" \
	--ostype l26 \
	--agent enabled=1

echo "💽 Importing disk into local-lvm"
qm importdisk "$TEMPLATE_VMID" "$image_path" local-lvm
qm set "$TEMPLATE_VMID" --scsihw virtio-scsi-pci --scsi0 "local-lvm:vm-$TEMPLATE_VMID-disk-0"
qm set "$TEMPLATE_VMID" --ide2 local-lvm:cloudinit
qm set "$TEMPLATE_VMID" --boot c --bootdisk scsi0
qm set "$TEMPLATE_VMID" --serial0 socket --vga serial0

echo "📦 Converting VM $TEMPLATE_VMID to template"
qm template "$TEMPLATE_VMID"
rm -f "$image_path.tmp"

echo "🎉 Template ready: $TEMPLATE_VMID ($TEMPLATE_NAME)"
EOF
