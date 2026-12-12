#!/bin/sh
set -eu

redis_cli() {
  redis-cli -e -h "${JFS_REDIS_HOST:?}" "$@"
}

# jfs_setup marks setup progress so a rerun resumes safely:
#   (empty) -> loading -> loaded (this script) -> done (init.sh)
# Empty or "loading" means DB 1 may be partial, so load or format again.
case "$(redis_cli -n 0 GET jfs_setup)" in
loaded|done)
  echo "JuiceFS metadata already exists at ${JFS_META_LOWER:?}."
  ;;

*)
  redis_cli -n 0 SET jfs_setup loading

  if [ -n "${MUMMY_METADATA_URL:-}" ]; then
    echo "Downloading mummy metadata: ${MUMMY_METADATA_URL} ..."
    wget -t 3 -qO /tmp/jfs_metadata.json "${MUMMY_METADATA_URL}"
    echo "Loading mummy metadata to ${JFS_META_LOWER} ..."
    redis_cli -n 1 FLUSHDB
    juicefs load "${JFS_META_LOWER}" /tmp/jfs_metadata.json
    # The snapshot may still have a pending deletion for file ID 5000.
    # After restore, JuiceFS may assign ID 5000 to a new file.
    # Clear pending deletions so background cleanup won't delete the new file.
    redis_cli -n 1 DEL delfiles
  else
    echo "Formatting new JuiceFS metadata at ${JFS_META_LOWER}..."
    juicefs format \
      --storage s3 \
      --bucket "${JFS_S3_ENDPOINT:?}/${JFS_S3_BUCKET_NAME:?}" \
      --access-key "${AWS_ACCESS_KEY_ID:?}" \
      --secret-key "${AWS_SECRET_ACCESS_KEY:?}" \
      --trash-days 0 \
      "${JFS_META_LOWER}" \
      "${JFS_S3_KEY_NAME:?}"
    juicefs dump "${JFS_META_LOWER}" /tmp/jfs_metadata.json
  fi

  echo "Loading mummy metadata to ${JFS_META_BKUP:?} ..."
  redis_cli -n 2 FLUSHDB
  juicefs load "${JFS_META_BKUP}" /tmp/jfs_metadata.json
  # Clear pending deletions in DB 2 for the same reason.
  redis_cli -n 2 DEL delfiles
  rm -f /tmp/jfs_metadata.json
  redis_cli -n 0 SET jfs_setup loaded
  ;;
esac

configure_volume() {
  juicefs config "$1" \
    --capacity "$2" \
    --access-key "${AWS_ACCESS_KEY_ID:?}" \
    --secret-key "${AWS_SECRET_ACCESS_KEY:?}" \
    --trash-days 0 \
    --yes
}

configure_volume "${JFS_META_LOWER:?}" "${JFS_CAPACITY_GB:?}"
# 0 means unlimited. DB 2 mirrors the quota-limited /lower and also holds a frozen copy.
configure_volume "${JFS_META_BKUP:?}" 0
