#!/usr/bin/env bash
set -euo pipefail

SANDBOX_USER=sandboxer@pve
SANDBOX_ROLE=SandboxProvisioner
SANDBOX_POOL=sandbox-pool
SANDBOX_TOKEN=sandboxer_token
SANDBOX_STORAGE=local-lvm
SANDBOX_PRIVS="VM.Allocate VM.Audit VM.Clone VM.Config.CDROM VM.Config.CPU VM.Config.Cloudinit VM.Config.Disk VM.Config.Memory VM.Config.Network VM.Config.Options VM.PowerMgmt Datastore.AllocateSpace"

if ! pveum user list | grep -qw "$SANDBOX_USER"; then
	pveum user add "$SANDBOX_USER"
fi

if ! pveum role list | grep -qw "$SANDBOX_ROLE"; then
	pveum role add "$SANDBOX_ROLE" --privs "$SANDBOX_PRIVS"
else
	pveum role modify "$SANDBOX_ROLE" --privs "$SANDBOX_PRIVS"
fi

if ! pvesh get "/pools/$SANDBOX_POOL" >/dev/null 2>&1; then
	pveum pool add "$SANDBOX_POOL"
fi

pveum acl list
# VM permissions live on the pool path.
pveum acl modify "/pool/$SANDBOX_POOL" --users "$SANDBOX_USER" --roles "$SANDBOX_ROLE"

pvesm set local --content iso,vztmpl,snippets # allow cloud-init snippet files
pvesm set "$SANDBOX_STORAGE" --content images,rootdir
# Disk allocation permissions live on the storage path.
pveum acl modify "/storage/$SANDBOX_STORAGE" --users "$SANDBOX_USER" --roles "$SANDBOX_ROLE"

if ! pveum user token list "$SANDBOX_USER" | grep -qw "$SANDBOX_TOKEN"; then
	pveum user token add "$SANDBOX_USER" "$SANDBOX_TOKEN" \
	--privsep 0 --output-format json > /etc/pve/sandboxer_token.json
fi
