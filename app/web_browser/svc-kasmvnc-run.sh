#!/usr/bin/with-contenv bash

# Pass gpu flags if mounted
if ls /dev/dri/renderD* 1> /dev/null 2>&1 && [ -z ${DISABLE_DRI+x} ] && ! which nvidia-smi; then
  HW3D="-hw3d"
fi
if [ -z ${DRINODE+x} ]; then
  DRINODE="/dev/dri/renderD128"
fi

# Fetch the public IP of the Sandbox VPS directly
# Fallback to 'auto' if curl fails
PUBLIC_IP=$(curl -s --max-time 10 http://checkip.amazonaws.com)
if [ -z "$PUBLIC_IP" ]; then
  PUBLIC_IP="auto"
fi

# Dynamically generate KasmVNC configuration
mkdir -p /config/.vnc
cat << INNER_EOF > /config/.vnc/kasmvnc.yaml
desktop:
  allow_resize: false
  resolution:
    width: 1280
    height: 720

network:
  udp:
    public_ip: ${PUBLIC_IP}
    port: 4901

runtime_configuration:
  allow_client_to_override_kasm_server_settings: false
  allow_override_standard_vnc_server_settings: false

encoding:
  max_frame_rate: 6
  video_encoding_mode:
    jpeg_quality: -1
    webp_quality: -1
  rect_encoding_mode:
    min_quality: 3
    max_quality: 7
    consider_lossless_quality: 10
INNER_EOF
chown abc:abc /config/.vnc/kasmvnc.yaml

exec s6-setuidgid abc \
  /usr/local/bin/Xvnc $DISPLAY \
    ${HW3D} \
    -drinode ${DRINODE} \
    -disableBasicAuth \
    -SecurityTypes None \
    -AlwaysShared \
    -http-header Cross-Origin-Embedder-Policy=require-corp \
    -http-header Cross-Origin-Opener-Policy=same-origin \
    -geometry 1280x720 \
    -sslOnly 0 \
    -RectThreads 0 \
    -websocketPort 6901 \
    -interface 0.0.0.0 \
    -Log *:stdout:10
