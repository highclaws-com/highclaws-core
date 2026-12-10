#!/bin/sh
set -eu

redis_cli() {
  redis-cli -e -h "${JFS_REDIS_HOST:?}" "$@"
}

# A dump is a JSON metadata snapshot (file tree and S3 piece references);
# file data stays in S3, so copying DB 1 into DB 2 copies no data.
DUMP_PATH=/tmp/jfs_metadata.json

# /mnt/jfs-init is a temporary mount of DB 1's whole root, so init can see
# /bkup and /lower side by side.
cleanup() {
  umount "${JFS_INIT_MOUNT:?}" 2>/dev/null || true
}
trap cleanup EXIT TERM INT

prepare_trees() {
  # JFS_META_LOWER is DB 1 (or JFS_META_URL), mount it as jfs-init
  juicefs mount \
    -d \
    --no-upload \
    --backup-meta=0 \
    --cache-dir "${JFS_INIT_TEMP_FOLDER:?}" \
    --cache-size "${JFS_READ_CACHE_MB:?}" \
    "${JFS_META_LOWER:?}" \
    "${JFS_INIT_MOUNT:?}"

  # wait until the mount is ready
  while true; do
    if grep -Eq "^[^ ]+ ${JFS_INIT_MOUNT} .*juicefs" /proc/mounts; then
      echo "Init mount is ready: ${JFS_INIT_MOUNT}"
      break
    fi
    echo "Waiting for init mount: ${JFS_INIT_MOUNT}"
    sleep 1
  done

  # For restore: format_or_recover.sh loads the snapshot into DB 1 which was
  # dumped from the old sandbox's DB 2, whose root holds /bkup and the frozen /lower.

  # On a new sandbox, DB 1 has neither /lower nor /bkup, so create an empty
  # /bkup/disks. the next block of code will create /lower from /bkup
  if [ ! -d "${JFS_INIT_MOUNT}/lower" ]; then
    mkdir -p "${JFS_INIT_MOUNT}/bkup/${DISKS_FOLDER_NAME:?}"
  fi

  # start to rotate the two (false only on a retry after the rename finished):
  if [ -d "${JFS_INIT_MOUNT}/bkup" ]; then
    # throw away the stale /lower, and make a fresh /lower that points at /bkup data.
    rm -rf "${JFS_INIT_MOUNT}/lower"
    juicefs clone -p "${JFS_INIT_MOUNT}/bkup" "${JFS_INIT_MOUNT}/lower"
    sync

    # copy all metadata of DB 1 (now it has both /lower and /bkup) into DB 2.
    # From now on, the backup (rsync) writes only to DB 2's /bkup, while DB 2's
    # /lower stays frozen (rsync only do DB 1's /lower ==> DB 2's /bkup).
    echo "Copying ${JFS_META_LOWER} metadata into ${JFS_META_BKUP:?}..."
    redis_cli -n 2 FLUSHDB
    juicefs dump "${JFS_META_LOWER}" "${DUMP_PATH}"
    juicefs load "${JFS_META_BKUP}" "${DUMP_PATH}"
    rm -f "${DUMP_PATH}"

    # set up DB 2 with no quota or capacity.
    # DB 2 holds /bkup and /lower, so it counts files twice.
    juicefs config "${JFS_META_BKUP}" \
      --access-key "${AWS_ACCESS_KEY_ID:?}" \
      --secret-key "${AWS_SECRET_ACCESS_KEY:?}" \
      --capacity 0 \
      --trash-days 0 \
      --yes

    # DB 1's /bkup has to go because rsync never touches it.
    echo "Renaming /bkup to /lower inside ${JFS_META_LOWER}..."
    rm -rf "${JFS_INIT_MOUNT}/lower"
    mv "${JFS_INIT_MOUNT}/bkup" "${JFS_INIT_MOUNT}/lower"
    # You might ask why not simply `rm -rf /bkup`, since the result is the same:
    # IF `rm -rf /bkup` crashes, then retry clones incomplete files into /lower
  fi
}

if [ "$(redis_cli -n 0 GET jfs_setup)" = loaded ]; then
  prepare_trees

  # now place the cap on the working tree (/lower)
  # fs_stats: "$1 $2 $3" = "<free blocks> <total blocks> <block size>"
  fs_stats=$(stat -f -c "%a %b %S" "${JFS_LOWER_LOOP:?}")
  capacity_bytes=$(
    echo "$fs_stats" \
      | awk -v ratio="${JFS_FREE_SPACE_RATIO:?}" \
        '{ printf "%d", $1 * $3 - ratio * $2 * $3 }'
  )
  juicefs config "${JFS_META_LOWER:?}" --capacity "${capacity_bytes}B" --yes

  redis_cli -n 0 SET jfs_setup done
fi
