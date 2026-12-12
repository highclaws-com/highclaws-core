#!/bin/sh
set -eu

img="${JFS_BKUP_LOOP_IMG:?}"
if [ ! -f "$img" ]; then
  truncate -s "${JFS_BKUP_LOOP_SIZE_MB:?}M" "$img.tmp"
  mkfs.ext4 -q -F -m 0 "$img.tmp"
  fallocate -l "${JFS_BKUP_LOOP_SIZE_MB}M" "$img.tmp"
  mv "$img.tmp" "$img"
fi
mkdir -p "${JFS_BKUP_LOOP:?}"
mount -o loop "$img" "${JFS_BKUP_LOOP}"

exec juicefs mount \
  --writeback \
  --subdir /snapshot/bkup \
  --backup-meta=0 \
  --cache-dir "${JFS_BKUP_LOOP}" \
  --buffer-size "${JFS_BUFFER_SIZE_MB:?}" \
  --cache-size "${JFS_BKUP_READ_CACHE_MB:?}" \
  --upload-limit "${JFS_UPLOAD_LIMIT:?}" \
  --max-uploads "${JFS_MAX_UPLOADS:?}" \
  --download-limit "${JFS_DOWNLOAD_LIMIT:?}" \
  --max-downloads "${JFS_MAX_DOWNLOADS:?}" \
  --free-space-ratio "${JFS_FREE_SPACE_RATIO:?}" \
  --get-timeout 10 \
  --put-timeout 25 \
  --io-retries 2 \
  --prefetch 0 \
  "${JFS_META_BKUP:?}" \
  "${JFS_BKUP_MOUNT:?}"
