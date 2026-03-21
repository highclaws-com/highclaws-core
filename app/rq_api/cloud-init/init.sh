#!/bin/bash
sed -i '/^source /d' .env
until docker info >/dev/null 2>&1; do sleep 1; done
docker swarm init

