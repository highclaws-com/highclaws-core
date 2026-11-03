#!/usr/bin/env bash
set -e

container=$(docker ps -q \
    --filter "label=com.docker.swarm.service.name=${1:-swarm-1}_rq_api" |
    head -1)

docker exec "$container" python sandbox_proxy_restore.py
