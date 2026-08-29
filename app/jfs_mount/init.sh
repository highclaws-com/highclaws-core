#!/bin/sh
set -eu

DUMP_PATH=/tmp/jfs_metadata.json

cleanup() {
  umount "${JFS_INIT_MOUNT:?}" 2>/dev/null || true
}

guard_no_runtime_mounts() {
  if juicefs status "${JFS_META_LOWER:?}" | \
    grep -q "\"MountPoint\": \"${JFS_LOWER_MOUNT:?}\""; then
    echo "Skipping JFS init: ${JFS_LOWER_MOUNT} is already mounted." >&2
    exit 0
  fi

  if juicefs status "${JFS_META_BKUP:?}" 2>/dev/null | \
    grep -q "\"MountPoint\": \"${JFS_BKUP_MOUNT:?}\""; then
    echo "Skipping JFS init: ${JFS_BKUP_MOUNT} is already mounted." >&2
    exit 0
  fi
}

trap cleanup EXIT TERM INT

guard_no_runtime_mounts

redis-cli -h "${JFS_REDIS_HOST:?}" -n 2 FLUSHDB

mkdir -p "${JFS_INIT_MOUNT:?}" "${JFS_INIT_CACHE:?}"

juicefs mount \
  -d \
  --no-upload \
  --backup-meta=0 \
  --cache-dir "${JFS_INIT_CACHE}" \
  --cache-size "${JFS_CACHE_SIZE_MB:?}" \
  "${JFS_META_LOWER:?}" \
  "${JFS_INIT_MOUNT}"

while true; do
  if grep -Eq "^[^ ]+ ${JFS_INIT_MOUNT} .*juicefs" /proc/mounts; then
    echo "Init mount is ready: ${JFS_INIT_MOUNT}"
    break
  fi
  echo "Waiting for init mount: ${JFS_INIT_MOUNT}"
  sleep 1
done

if [ -d "${JFS_INIT_MOUNT}/bkup" ]; then
  echo "Refreshing /lower from /bkup inside ${JFS_META_LOWER}..."
  rm -rf "${JFS_INIT_MOUNT}/lower"
  juicefs clone -p "${JFS_INIT_MOUNT}/bkup" "${JFS_INIT_MOUNT}/lower"
else
  echo "Creating fresh /lower and /bkup layout..."
  mkdir -p "${JFS_INIT_MOUNT}/lower" "${JFS_INIT_MOUNT}/bkup"
fi

mkdir -p \
  "${JFS_INIT_MOUNT}/lower/${DISKS_FOLDER_NAME:?}" \
  "${JFS_INIT_MOUNT}/bkup/${DISKS_FOLDER_NAME}"

sync

echo "Copying ${JFS_META_LOWER} metadata into ${JFS_META_BKUP}..."
juicefs dump "${JFS_META_LOWER}" "${DUMP_PATH}"
juicefs load "${JFS_META_BKUP:?}" "${DUMP_PATH}"
rm -f "${DUMP_PATH}"

juicefs config "${JFS_META_BKUP}" \
  --access-key "${AWS_ACCESS_KEY_ID:?}" \
  --secret-key "${AWS_SECRET_ACCESS_KEY:?}" \
  --capacity "${JFS_CAPACITY_GB:?}" \
  --trash-days 0 \
  --yes
