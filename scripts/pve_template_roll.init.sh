#!/bin/bash
set -euo pipefail

cd /opt/sandbox

source config.env
env > .env

echo "Installing Docker..."
# iptables-only port forwarding: no docker-proxy process per published port.
mkdir -p /etc/docker
echo '{"userland-proxy": false}' > /etc/docker/daemon.json
curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
VERSION=29.9.2 sh /tmp/get-docker.sh

systemctl enable --now docker
until docker info >/dev/null 2>&1; do sleep 1; done

echo "Pulling Docker images..."
echo "$DOCKER_ACCESS_TOKEN" | docker login "$DOCKER_REGISTRY" \
       -u "$DOCKER_USER_NAME" --password-stdin

docker compose -f sandbox_server.yml pull --ignore-pull-failures

docker logout "$DOCKER_REGISTRY" || true
rm -rf /root/.docker /tmp/get-docker.sh /var/lib/dpkg/lock*
rm -rf /opt/sandbox

echo "Poweroff..."
exit 0
