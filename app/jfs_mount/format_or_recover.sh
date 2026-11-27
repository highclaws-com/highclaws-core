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
  echo "JuiceFS metadata already exists at ${JFS_META_URL:?}."
  ;;

*)
  redis_cli -n 0 SET jfs_setup loading

  # Load the dead sandbox's DB 2 snapshot into JFS_META_URL (DB 1), or format a new one
  if [ -n "${MUMMY_METADATA_URL:-}" ]; then
    echo "Downloading mummy metadata: ${MUMMY_METADATA_URL} ..."
    wget -t 3 -qO /tmp/jfs_metadata.json "${MUMMY_METADATA_URL}"
    echo "Loading mummy metadata to ${JFS_META_URL} ..."
    redis_cli -n 1 FLUSHDB
    juicefs load "${JFS_META_URL}" /tmp/jfs_metadata.json
    rm -f /tmp/jfs_metadata.json

  else
    echo "Formatting new JuiceFS metadata at ${JFS_META_URL}..."
    juicefs format \
      --storage s3 \
      --bucket "${JFS_S3_ENDPOINT:?}/${JFS_S3_BUCKET_NAME:?}" \
      --access-key "${AWS_ACCESS_KEY_ID:?}" \
      --secret-key "${AWS_SECRET_ACCESS_KEY:?}" \
      --trash-days 0 \
      "${JFS_META_URL}" \
      "${JFS_S3_KEY_NAME:?}"
  fi

  redis_cli -n 0 SET jfs_setup loaded
  ;;
esac

# No --capacity here: init.sh clones /bkup to /lower, briefly counting the
# backup twice, we set the quota after renaming /bkup away.
juicefs config "${JFS_META_URL}" \
  --access-key "${AWS_ACCESS_KEY_ID:?}" \
  --secret-key "${AWS_SECRET_ACCESS_KEY:?}" \
  --trash-days 0 \
  --yes
