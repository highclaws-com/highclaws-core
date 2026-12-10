#!/bin/bash
set -euo pipefail

cd /opt/sandbox

source config.env
env > .env

echo "Installing Docker..."
# iptables-only port forwarding: no docker-proxy process per published port.
mkdir -p /etc/docker
cat > /etc/docker/daemon.json <<'EOF'
{
  "userland-proxy": false,
  "features": {"containerd-snapshotter": false},
  "log-opts": {"max-size": "10m"}
}
EOF
curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
VERSION=29.9.2 sh /tmp/get-docker.sh

systemctl enable --now docker
until docker info >/dev/null 2>&1; do sleep 1; done

echo "Pulling Docker images..."
echo "$DOCKER_ACCESS_TOKEN" | docker login "$DOCKER_REGISTRY" \
       -u "$DOCKER_USER_NAME" --password-stdin

# Not `docker compose pull`: compose rejects placeholders like
# mem_limit: __sandbox_browser_mem_limit__ and pulls nothing.
sed -n 's/^\s*image:\s*//p' sandbox_server.yml | tr -d '"' | sort -u \
	| xargs -P 8 -n 1 docker pull

docker logout "$DOCKER_REGISTRY" || true
rm -rf /root/.docker /tmp/get-docker.sh /var/lib/dpkg/lock*
rm -rf /opt/sandbox

echo "Poweroff..."
exit 0
