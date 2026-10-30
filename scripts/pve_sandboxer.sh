#!/usr/bin/env bash
set -euo pipefail

SANDBOX_USER=sandboxer@pve
SANDBOX_ROLE=SandboxProvisioner
GUEST_AUDIT_ROLE=GuestCapacityReader
SANDBOX_POOL=sandbox-pool
SANDBOX_TOKEN=sandboxer_token
SANDBOX_PRIVS="VM.Allocate VM.Audit VM.Clone VM.Config.CDROM VM.Config.CPU VM.Config.Cloudinit VM.Config.Disk VM.Config.Memory VM.Config.Network VM.Config.Options VM.PowerMgmt Datastore.AllocateSpace Datastore.AllocateTemplate Datastore.Audit Sys.Audit SDN.Use"

if ! pveum user list | grep -qw "$SANDBOX_USER"; then
	pveum user add "$SANDBOX_USER"
fi

if ! pveum role list | grep -qw "$SANDBOX_ROLE"; then
	pveum role add "$SANDBOX_ROLE" --privs "$SANDBOX_PRIVS"
else
	pveum role modify "$SANDBOX_ROLE" --privs "$SANDBOX_PRIVS"
fi

if ! pveum role list | grep -qw "$GUEST_AUDIT_ROLE"; then
	pveum role add "$GUEST_AUDIT_ROLE" --privs "VM.Audit VM.Config.Disk"
else
	pveum role modify "$GUEST_AUDIT_ROLE" --privs "VM.Audit VM.Config.Disk"
fi

if ! pvesh get "/pools/$SANDBOX_POOL" >/dev/null 2>&1; then
	pveum pool add "$SANDBOX_POOL"
fi

pveum acl list
# VM permissions live on the pool path.
pveum acl modify "/pool/$SANDBOX_POOL" --users "$SANDBOX_USER" --roles "$SANDBOX_ROLE"

# Capacity accounting reads all guests, including those outside the pool.
pveum acl modify /vms --users "$SANDBOX_USER" \
	--roles "$GUEST_AUDIT_ROLE" --propagate 1

# Disk allocation permissions live on the storage path.
pveum acl modify "/storage/local-lvm" --users "$SANDBOX_USER" --roles "$SANDBOX_ROLE"
pveum acl modify "/storage/local" --users "$SANDBOX_USER" --roles "$SANDBOX_ROLE"

# Capacity reads live on the node path.
pveum acl modify "/nodes" --users "$SANDBOX_USER" --roles "$SANDBOX_ROLE"

# Network attach permissions live on the SDN bridge path.
pveum acl modify "/sdn/zones/localnetwork/vmbr1" --users "$SANDBOX_USER" --roles "$SANDBOX_ROLE"

if ! pveum user token list "$SANDBOX_USER" | grep -qw "$SANDBOX_TOKEN"; then
	pveum user token add "$SANDBOX_USER" "$SANDBOX_TOKEN" \
	--privsep 0 --output-format json > /etc/pve/sandboxer_token.json
fi
