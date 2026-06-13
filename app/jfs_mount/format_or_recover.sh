#!/bin/sh
set -eu

if juicefs status "${JFS_META_URL:?}" >/dev/null 2>&1; then
  echo "JuiceFS metadata already exists at ${JFS_META_URL}."

elif [ -n "${MUMMY_METADATA_URL}" ]; then
  echo "Downloading mummy metadata: ${MUMMY_METADATA_URL} ..."
  wget -t 3 -qO /tmp/jfs_metadata.json "${MUMMY_METADATA_URL}"
  cat /tmp/jfs_metadata.json
  echo "Loading mummy metadata to ${JFS_META_URL} ..."
  juicefs load "${JFS_META_URL}" /tmp/jfs_metadata.json
  rm -f /tmp/jfs_metadata.json

else
  echo "Formatting new JuiceFS metadata at ${JFS_META_URL}..."
  juicefs format \
    --storage s3 \
    --bucket "${JFS_S3_ENDPOINT:?}/${JFS_S3_BUCKET_NAME:?}" \
    --access-key "${AWS_ACCESS_KEY_ID:?}" \
    --secret-key "${AWS_SECRET_ACCESS_KEY:?}" \
    --capacity "${JFS_CAPACITY_GB:?}" \
    --trash-days 0 \
    "${JFS_META_URL}" \
    "${JFS_S3_KEY_NAME:?}"
fi

juicefs config "${JFS_META_URL}" \
  --access-key "${AWS_ACCESS_KEY_ID:?}" \
  --secret-key "${AWS_SECRET_ACCESS_KEY:?}" \
  --capacity "${JFS_CAPACITY_GB:?}" \
  --trash-days 0 \
  --yes
