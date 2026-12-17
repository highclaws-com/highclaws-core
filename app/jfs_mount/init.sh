#!/bin/sh
set -eu

redis_cli() {
  redis-cli -e -h "${JFS_REDIS_HOST:?}" "$@"
}

LOWER_MOUNT=/mnt/jfs-lower
BKUP_MOUNT=/mnt/jfs-bkup

cleanup() {
  umount "$BKUP_MOUNT" 2>/dev/null || true
  umount "$LOWER_MOUNT" 2>/dev/null || true
}
trap cleanup EXIT TERM INT

# Mount the JuiceFS root with uploads disabled and wait until the mount is ready.
# $1: Redis URL for the JuiceFS metadata, e.g. redis://jfs_redis:6379/2
# $2: Temporary mount point, e.g. /mnt/jfs-bkup
# The last part of $2 names the cache directory, e.g. /var/jfs_init_temp/jfs-bkup.
mount_root() {
  juicefs mount \
    -d \
    --no-upload \
    --backup-meta=0 \
    --cache-dir "${JFS_INIT_TEMP_FOLDER:?}/$(basename "$2")" \
    --cache-size "${JFS_READ_CACHE_MB:?}" \
    "$1" "$2"

  # wait until the mount is ready
  while true; do
    if grep -Eq "^[^ ]+ $2 .*juicefs" /proc/mounts; then
      echo "Init mount is ready: $2"
      break
    fi
    echo "Waiting for init mount: $2"
    sleep 1
  done
}

prepare_tree() {
  # /bkup only exists in restore process
  if [ -d "$1/bkup" ]; then
    echo "Renaming $1/bkup to $2..."
    mv -T "$1/bkup" "$2" # -T option treats the dest as the exact target
  fi
  # refresh sandbox placeholder
  mkdir -p "$2/${DISKS_FOLDER_NAME:?}"
}

prepare_trees() {
  mount_root "${JFS_META_LOWER:?}" "$LOWER_MOUNT"
  mount_root "${JFS_META_BKUP:?}" "$BKUP_MOUNT"

  # TEMPORARY migration: old snapshots contain both /bkup and a stale /lower.
  # New snapshots contain only /bkup at the root. For example, dumping
  # DB 2's /snapshot saves /snapshot/bkup/disks/a.txt as /bkup/disks/a.txt.
  # Remove this loop once all sandboxes use the new format and no old backups remain.
  for root in "$LOWER_MOUNT" "$BKUP_MOUNT"; do
    if [ -d "$root/bkup" ] && [ -d "$root/lower" ]; then
      rm -rf "$root/lower"
    fi
  done

  # DB 2: /bkup -> /snapshot/bkup
  mkdir -p "$BKUP_MOUNT/snapshot"
  prepare_tree "$BKUP_MOUNT" "$BKUP_MOUNT/snapshot/bkup"

  # DB 2: clone /snapshot/bkup -> /snapshot/bkup, /lower (frozen)
  # (the `if` guard here is for retry safety)
  #
  # Why keep a frozen /lower in the backup database (DB 2)?
  # DB 1 and DB 2 share R2 objects, but each counts only its own references.
  # After the user renames foo.mp4 to bar.mp4 in DB 1, before rsync:
  #
  #   DB 1  bar.mp4 ──┐
  #                   ├──► R2 object A
  #   DB 2  foo.mp4 ──┘
  #
  # DB 2 can't see DB 1's rename. It sees rsync delete foo.mp4 and create
  # bar.mp4 with the same contents in a new object.
  # DB 2's frozen /lower still references A, preventing DB 2 from deleting
  # the object DB 1 needs to read bar.mp4.
  if [ ! -d "$BKUP_MOUNT/lower" ]; then
    juicefs clone -p "$BKUP_MOUNT/snapshot/bkup" "$BKUP_MOUNT/lower"
  fi

  # DB 1: /bkup -> /lower
  prepare_tree "$LOWER_MOUNT" "$LOWER_MOUNT/lower"

  # The snapshot was dumped before its run touched the finish marker, but
  # that run did finish, so its start time becomes the finish time, e.g.
  #   start 09:00, finish 03:05 -> finish 09:00
  if [ -f "$BKUP_MOUNT/snapshot/bkup/last-backup-start.timestamp" ]; then
    mv "$BKUP_MOUNT/snapshot/bkup/last-backup-start.timestamp" \
      "$BKUP_MOUNT/snapshot/bkup/last-backup-finish.timestamp"
  fi
}

if [ "$(redis_cli -n 0 GET jfs_setup)" = loaded ]; then
  prepare_trees
  redis_cli -n 0 SET jfs_setup done
fi
