#!/bin/sh
set -eu

profile=/home/neko/.config/chromium/Default
rm -rf "$profile/Sessions"
rm -f "$profile/Current Tabs" "$profile/Last Tabs"
rm -f "$profile/Current Session" "$profile/Last Session"

set -- \
  --no-sandbox \
  --window-position=0,0 \
  --display="$DISPLAY" \
  --user-data-dir=/home/neko/.config/chromium \
  --no-first-run \
  --start-maximized \
  --bwsi \
  --disable-gpu \
  --disable-software-rasterizer \
  --disable-dev-shm-usage \
  --kiosk \
  --remote-debugging-port=9222 \
  --remote-allow-origins='*'

if [ -s /browser_egress/wg_ip ]; then
  set -- "$@" \
    --proxy-server=socks5://wireguard-server:1080 \
    --disable-quic \
    --force-webrtc-ip-handling-policy=disable_non_proxied_udp
fi

exec /usr/bin/chromium "$@" 'about:blank'
