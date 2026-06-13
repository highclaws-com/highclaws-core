#!/bin/sh
set -eu

exec juicefs mount \
  --no-upload \
  --subdir /lower \
  --backup-meta=0 \
  --cache-dir "${JFS_LOWER_CACHE:?}" \
  --cache-size "${JFS_CACHE_SIZE_MB:?}" \
  "${JFS_META_LOWER:?}" \
  "${JFS_LOWER_MOUNT:?}"
