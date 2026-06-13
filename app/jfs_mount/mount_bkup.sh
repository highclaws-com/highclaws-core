#!/bin/sh
set -eu

exec juicefs mount \
  --writeback \
  --subdir /bkup \
  --backup-meta=0 \
  --cache-dir "${JFS_BKUP_CACHE:?}" \
  --buffer-size "${JFS_BUFFER_SIZE_MB:?}" \
  --cache-size "${JFS_CACHE_SIZE_MB:?}" \
  --upload-limit "${JFS_UPLOAD_LIMIT:?}" \
  --max-uploads "${JFS_MAX_UPLOADS:?}" \
  --download-limit "${JFS_DOWNLOAD_LIMIT:?}" \
  --max-downloads "${JFS_MAX_DOWNLOADS:?}" \
  --free-space-ratio 0.1 \
  --get-timeout 10 \
  --put-timeout 25 \
  --io-retries 2 \
  --prefetch 0 \
  "${JFS_META_BKUP:?}" \
  "${JFS_BKUP_MOUNT:?}"
