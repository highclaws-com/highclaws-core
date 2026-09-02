#!/usr/bin/env bash
set -Eeuo pipefail

repo_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo_dir"

usage() {
    printf 'Usage: %s [--reset]\n' "$0" >&2
    exit 2
}

wait_for_container() {
    local label=$1
    local container

    for _ in {1..120}; do
        container=$(docker ps -q --filter "label=com.docker.swarm.service.name=$label")
        if [ -n "$container" ]; then
            printf '%s\n' "$container"
            return
        fi
        sleep 1
    done

    printf 'Timed out waiting for %s\n' "$label" >&2
    return 1
}

reset_all() {
    local answer
    read -r -p 'This will nuke ALL Docker containers and volumes on this host. Type yes to continue: ' answer
    [ "$answer" = yes ] || exit 1

    docker stack rm swarm-1 || true
    docker ps -q | xargs -r docker stop
    docker ps -aq | xargs -r docker rm -f
    docker container prune -f
    docker volume ls -q | xargs -r docker volume rm
    docker network prune -f
    sudo umount mnt/*/jfs* 2>/dev/null || true
    sudo rm -rf mnt
}

run_updated_test() {
    set -x
    for env_file in mnt/*/.env; do
        [ -f "$env_file" ] || continue
        sandbox_dir=${env_file%/.env}
        node_id=${sandbox_dir##*/}
        docker compose \
            -p "$node_id" \
            -f sandbox_server.yml \
            -f sandbox_server.localhost.yml \
            --env-file "$env_file" \
            down
    done

    git push -f origin HEAD:test

    if [ "$(docker info --format '{{.Swarm.LocalNodeState}}')" = inactive ]; then
        docker swarm init
    fi

    docker node update --label-add control=true \
        "$(docker info --format '{{.Swarm.NodeID}}')"

    source ./config.local.env

    if ! docker network inspect localhost_simulated_internet >/dev/null 2>&1; then
        docker network create --driver overlay --attachable \
            localhost_simulated_internet
    fi

    docker compose -f sandbox_server.yml -p g \
        up -d wireguard-server proxy

    WG_CLIENT_IP=10.8.0.1 \
        docker compose -f db_client.yml -p db_1 \
        up -d --remove-orphans

    until ./app/wg_customized/connect.sh \
        "$USER" "$HOSTNAME" \
        g-wireguard-server-1 \
        db_1-wireguard_client-1; do
        sleep 1
    done

    SEAWEED_HOST0="$HOSTNAME" WG_CLIENT_IP=10.8.0.2 \
        docker compose -f s3_client.yml -p s3_2 \
        up -d --remove-orphans

    until ./app/wg_customized/connect.sh \
        "$USER" "$HOSTNAME" \
        g-wireguard-server-1 \
        s3_2-wireguard_client-1; do
        sleep 1
    done

    docker exec -i s3_2-seaweed_filer-1 \
        weed shell -master=seaweed_master:9333 <<'EOF'
s3.configure -access_key any -secret_key any -user admin -actions Admin,Read,Write -apply
EOF

    printf '%s\n' "$GITHUB_PAT" |
        docker login ghcr.io -u "$DOCKER_USER_NAME" --password-stdin

    docker compose -f sandbox_server.yml pull --ignore-buildable

    docker compose -f sandbox_server.yml build

    docker compose \
        -f swarm_service.yml \
        -f swarm_service.localhost.yml \
        build

    docker stack deploy \
        --prune \
        --compose-file swarm_service.yml \
        --compose-file swarm_service.localhost.yml \
        swarm-1 \
        --resolve-image never

    local auth_container
    auth_container=$(wait_for_container swarm-1_auth)
    docker exec "$auth_container" node database.js --reset
    docker exec "$auth_container" node database.js \
        --change-email \
        no_password_user@no_password_user.local \
        uid2@test.local
    docker exec "$auth_container" node database.js \
        --bind-or-change-password uid2@test.local 'test!'

    local billing_container
    billing_container=$(wait_for_container swarm-1_billing)
    docker exec "$billing_container" python test.py \
        --uid 2 \
        --reset-provisions
    docker exec "$billing_container" python test.py \
        --uid 2 \
        --plan-id 4
    docker exec "$billing_container" python test.py \
        --uid 2 \
        --reset-trial-usage

    set +x
}

case $# in
    0)
        run_updated_test
        ;;
    1)
        [ "$1" = --reset ] || usage
        reset_all
        ;;
    *)
        usage
        ;;
esac
