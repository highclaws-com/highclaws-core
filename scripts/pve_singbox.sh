#!/usr/bin/env bash
set -eu
version=1.14.11
server=$1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
archive="sing-box-${version}-linux-$(dpkg --print-architecture)"
curl -fsSL "https://github.com/SagerNet/sing-box/releases/download/v${version}/${archive}.tar.gz" \
    -o "$work/$archive.tar.gz"
tar -xzf "$work/$archive.tar.gz" -C "$work"
install "$work/$archive/sing-box" /usr/local/bin/sing-box
python3 /tmp/pve_netw_mapping.py --public-ip "$server" --singbox-output /etc/sing-box
sing-box check -c /etc/sing-box/singbox-server.json
cat > /etc/systemd/system/sing-box.service <<'EOF'
[Unit]
Description=Reverse SSH transport
Wants=network-online.target
After=network-online.target

[Service]
ExecStart=/usr/local/bin/sing-box run -c /etc/sing-box/singbox-server.json
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable sing-box
systemctl restart sing-box
