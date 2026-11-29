#!/usr/bin/env bash
set -euo pipefail

IMAGE_NAME=${IMAGE_URL##*/}
TEMPLATE_NAME=${IMAGE_NAME%.qcow2}
TEMPLATE_TAG=sandbox-template
ACTIVE_TAG=sandbox-template-active
image_dir=/var/lib/vz/template/qcow2
image_path=$image_dir/$IMAGE_NAME

mkdir -p "$image_dir"
rm -f "$image_path.tmp"

STAGING_VMID=$(pvesh get /cluster/nextid)
snippet_name=cloud-init-staging-$STAGING_VMID.yml

has_tag() {
	# $1 is a Proxmox tag list like "tag-a;tag-b".
	# $2 is the single tag to find.
	# In Bash, 0 indicates true / success.
	case ";$1;" in
		*";$2;"*) return 0 ;;
		*) return 1 ;;
	esac
}

delete_inactive_templates() {
	for vmid in $(qm list | awk 'NR > 1 {print $1}'); do
		if [ "$vmid" = "$STAGING_VMID" ]; then
			continue
		fi

		config=$(qm config "$vmid")
		tags=$(printf '%s\n' "$config" | awk -F': ' '$1 == "tags" {print $2}')
		if has_tag "$tags" "$TEMPLATE_TAG" && ! has_tag "$tags" "$ACTIVE_TAG"; then
			echo "🧹 Removing inactive tagged VM/template $vmid"
			if qm status "$vmid" | grep -q "status: running"; then
				qm stop "$vmid"
				qm wait "$vmid"
			fi

			qm destroy "$vmid" --destroy-unreferenced-disks 1 --purge 1 || {
				echo "🔒 Inactive tagged VM/template $vmid still has references; keeping it"
			}
		fi
	done
}

delete_inactive_templates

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
	--tags "$TEMPLATE_TAG" \
	--pool sandbox-pool \
	--memory "$MEMORY" \
	--balloon 0 \
	--cores "$CORES" \
	--cpu host \
	--net0 "virtio,bridge=vmbr1,rate=${NET_RATE:-10}" \
	--ostype l26 \
	--agent enabled=1

echo "💽 Importing disk into local-lvm"
qm importdisk "$STAGING_VMID" "$image_path" local-lvm

# No discard=on: guest TRIMs on LVM-thin stalled VM disk IO (~95% iowait).
# Storage is not overcommitted, so reclaiming freed space is not needed.
disk_params="local-lvm:vm-$STAGING_VMID-disk-0"
disk_params="$disk_params,mbps_rd=$DISK_MBPS_RD"
disk_params="$disk_params,mbps_wr=$DISK_MBPS_WR"
disk_params="$disk_params,iops_rd=$DISK_IOPS_RD"
disk_params="$disk_params,iops_wr=$DISK_IOPS_WR"

qm set "$STAGING_VMID" --scsihw virtio-scsi-pci --scsi0 "$disk_params"

echo "📏 Resizing disk to ${PVE_TEMPLATE_DISK_GIB}G"
qm disk resize "$STAGING_VMID" scsi0 "${PVE_TEMPLATE_DISK_GIB}G"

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
cloud_init=${cloud_init//COMPOSE_YML_IN_BASE64/$compose_b64}
cloud_init=${cloud_init//INIT_SH_IN_BASE64/$init_b64}
printf '%s\n' "$cloud_init" > "/var/lib/vz/snippets/$snippet_name"

qm set "$STAGING_VMID" --cicustom "user=local:snippets/$snippet_name"

echo "🐌 Booting staging VM $STAGING_VMID to pre-pull Docker images"
qm start "$STAGING_VMID"
# The VM powers itself off only after a successful image pull. A good build
# takes ~9 min, so after 900s (15 min) it fails here instead of templating
# a VM without images, which we would deploy online unnoticed.
qm wait "$STAGING_VMID" --timeout 900

qm set "$STAGING_VMID" --delete cicustom
qm set "$STAGING_VMID" --delete ipconfig0
qm set "$STAGING_VMID" --delete nameserver

echo "📦 Converting staging VM $STAGING_VMID to template"
qm template "$STAGING_VMID"
# `qm set` replaces the whole tag list, so keep TEMPLATE_TAG while adding ACTIVE_TAG.
qm set "$STAGING_VMID" --name "$TEMPLATE_NAME" --tags "$TEMPLATE_TAG;$ACTIVE_TAG" >/dev/null

echo "🔁 De-activating old templates"
# remove the ACTIVE_TAG from other template VMs
for vmid in $(qm list | awk 'NR > 1 {print $1}'); do
	if [ "$vmid" = "$STAGING_VMID" ]; then
		continue
	fi

	tags=$(qm config "$vmid" | awk -F': ' '$1 == "tags" {print $2}')
	if has_tag "$tags" "$TEMPLATE_TAG" && has_tag "$tags" "$ACTIVE_TAG"; then
		qm set "$vmid" --tags "$TEMPLATE_TAG" >/dev/null
	fi
done

delete_inactive_templates
# Remove uploaded env/secrets from the Proxmox host after the template is ready.
rm -rf "$image_path.tmp" "/var/lib/vz/snippets/$snippet_name" /tmp/pve-template-staging

echo "🎉 Active template ready: $STAGING_VMID ($TEMPLATE_NAME)"
