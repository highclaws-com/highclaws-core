#!/usr/bin/env bash
set -euo pipefail

image_dir=/var/lib/vz/template/qcow2
image_path=$image_dir/$IMAGE_NAME
snippet_name=cloud-init-staging-$STAGING_VMID.yml

mkdir -p "$image_dir"
rm -f "$image_path.tmp"

has_tag() {
	case ";$1;" in
		*";$2;"*) return 0 ;;
		*) return 1 ;;
	esac
}

vm_tags() {
	qm config "$1" | awk -F': ' '$1 == "tags" {print $2}'
}

remove_tag() {
	vmid=$1
	tag=$2
	tags=$(vm_tags "$vmid")
	new_tags=""
	old_ifs=$IFS
	IFS=';'
	for item in $tags; do
		if [ "$item" != "$tag" ] && [ -n "$item" ]; then
			if [ -n "$new_tags" ]; then
				new_tags="$new_tags;$item"
			else
				new_tags="$item"
			fi
		fi
	done
	IFS=$old_ifs

	if [ -n "$new_tags" ]; then
		qm set "$vmid" --tags "$new_tags" >/dev/null
	else
		qm set "$vmid" --delete tags >/dev/null
	fi
}

gc_inactive_templates() {
	for vmid in $(qm list | awk 'NR > 1 {print $1}'); do
		if [ "$vmid" = "$STAGING_VMID" ]; then
			continue
		fi

		config=$(qm config "$vmid")
		if ! printf '%s\n' "$config" | grep -q '^template: 1$'; then
			continue
		fi

		tags=$(printf '%s\n' "$config" | awk -F': ' '$1 == "tags" {print $2}')
		if has_tag "$tags" "$TEMPLATE_TAG" && ! has_tag "$tags" "$ACTIVE_TAG"; then
			echo "🧹 Removing inactive template $vmid"
			qm destroy "$vmid" --destroy-unreferenced-disks 1 --purge 1 || {
				echo "🔒 Inactive template $vmid still has references; keeping it"
			}
		fi
	done
}

if qm status "$STAGING_VMID" >/dev/null 2>&1; then
	if qm status "$STAGING_VMID" | grep -q "status: running"; then
		echo "🛑 Stopping previous staging VM $STAGING_VMID"
		qm stop "$STAGING_VMID"
		qm wait "$STAGING_VMID"
	fi

	echo "🧹 Removing previous staging VM $STAGING_VMID"
	qm destroy "$STAGING_VMID" --destroy-unreferenced-disks 1 --purge 1
fi

gc_inactive_templates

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
cloud_init=${cloud_init//COMPOSE_YML_IN_BASE64/$compose_b64}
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

echo "🔁 Activating staging template $STAGING_VMID"
qm set "$STAGING_VMID" --name "$TEMPLATE_NAME" --tags "$TEMPLATE_TAG;$ACTIVE_TAG" >/dev/null
for vmid in $(qm list | awk 'NR > 1 {print $1}'); do
	if [ "$vmid" = "$STAGING_VMID" ]; then
		continue
	fi

	tags=$(vm_tags "$vmid")
	if has_tag "$tags" "$TEMPLATE_TAG" && has_tag "$tags" "$ACTIVE_TAG"; then
		remove_tag "$vmid" "$ACTIVE_TAG"
	fi
done

gc_inactive_templates
rm -rf "$image_path.tmp" "/var/lib/vz/snippets/$snippet_name" /tmp/pve-template-staging

echo "🎉 Active template ready: $STAGING_VMID ($TEMPLATE_NAME)"
