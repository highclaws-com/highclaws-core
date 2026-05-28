#!/bin/bash
set -euo pipefail

cd /opt/sandbox

curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
VERSION=29.4.2 sh /tmp/get-docker.sh

systemctl enable --now docker
until docker info >/dev/null 2>&1; do sleep 1; done

if [ -n "${BOOTSTRAP_DOCKER_ACCESS_TOKEN:-}" ]; then
       echo "$BOOTSTRAP_DOCKER_ACCESS_TOKEN" | docker login "$BOOTSTRAP_DOCKER_REGISTRY" \
               -u "$BOOTSTRAP_DOCKER_USER_NAME" --password-stdin
fi

# docker compose --env-file .env -f sandbox_server.yml pull \
#       --ignore-buildable \
#       --ignore-pull-failures
docker logout "$BOOTSTRAP_DOCKER_REGISTRY" || true
rm -rf /root/.docker
rm -rf .env sandbox_server.yml /tmp/get-docker.sh

echo "Init script finished successfully. Letting cloud-init handle the poweroff..."
exit 0
