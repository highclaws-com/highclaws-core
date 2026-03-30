#!/bin/sh

# Trap SIGTERM (Docker stop signal) and cleanly unmount JuiceFS
trap 'echo "Caught SIGTERM, unmounting JuiceFS..."; umount /mnt/jfs; exit 0' TERM INT

# Start JuiceFS in the background so we can trap signals
"$@" &
PID=$!

# Wait for the background process
wait $PID
