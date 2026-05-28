#!/usr/bin/env bash
set -euo pipefail

SANDBOX_VG=${SANDBOX_VG:?SANDBOX_VG not set}
SANDBOX_THINPOOL=data

if ! vgs "$SANDBOX_VG" >/dev/null 2>&1; then
	echo "Missing volume group: $SANDBOX_VG"
	exit 1
fi

if ! lvs "$SANDBOX_VG/$SANDBOX_THINPOOL" >/dev/null 2>&1; then
	lvcreate -l 100%FREE -T "$SANDBOX_VG/$SANDBOX_THINPOOL" \
		--chunksize 256K \
		--zero y
fi

# Sparse qcow2 imports rely on unwritten image sectors reading back as zeroes.
zero_mode=$(lvs --noheadings --options zero "$SANDBOX_VG/$SANDBOX_THINPOOL" | awk '{print $1}')
if [ "$zero_mode" != "zero" ]; then
	lvchange --zero y "$SANDBOX_VG/$SANDBOX_THINPOOL"
fi

if ! pvesm status | awk 'NR > 1 {print $1}' | grep -qx local-lvm; then
	pvesm add lvmthin local-lvm \
		--vgname "$SANDBOX_VG" \
		--thinpool "$SANDBOX_THINPOOL" \
		--content images,rootdir
fi

pvesm set local --content iso,vztmpl,snippets
pvesm set local-lvm --content images,rootdir
