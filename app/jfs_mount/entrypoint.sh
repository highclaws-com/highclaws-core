#!/bin/sh
set -eu

cleanup() {
  echo "Caught stop signal, unmounting JuiceFS..."
  umount /mnt/jfs /mnt/jfs-bkup 2>/dev/null || true
  exit 0
}

trap cleanup TERM INT

"$@" &
PID=$!

wait "$PID"
