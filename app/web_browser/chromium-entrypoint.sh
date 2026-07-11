#!/bin/sh
set -eu

profile=/home/neko/.config/chromium/Default
rm -rf "$profile/Sessions"
rm -f "$profile/Current Tabs" "$profile/Last Tabs"
rm -f "$profile/Current Session" "$profile/Last Session"

exec /usr/bin/chromium \
  --no-sandbox \
  --window-position=0,0 \
  --display="$DISPLAY" \
  --user-data-dir=/home/neko/.config/chromium \
  --no-first-run \
  --start-maximized \
  --bwsi \
  --disable-file-system \
  --disable-gpu \
  --disable-software-rasterizer \
  --disable-dev-shm-usage \
  --kiosk \
  --remote-debugging-port=9222 \
  --remote-allow-origins='*' \
  'https://www.google.com/?gl=us&pws=0'
