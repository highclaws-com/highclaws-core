#!/bin/sh
set -eu

exec juicefs mount \
  --no-upload \
  --io-retries 1 \
  --subdir /lower \
  --backup-meta=0 \
  --cache-dir "${JFS_LOWER:?}" \
  --cache-size "${JFS_READ_CACHE_MB:?}" \
  --free-space-ratio "${JFS_FREE_SPACE_RATIO:?}" \
  "${JFS_META_LOWER:?}" \
  "${JFS_LOWER_MOUNT:?}"
