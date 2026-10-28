#!/usr/bin/env bash
set -e

repo_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo_dir"

test_username=test@test.local
test_password='test'

print_browser_access() {
    local sandbox_host=${1:-}
    local hosts=(
        "$GATEWAY_DOMAIN" "$STEPCA_CA_SNI"
        "model-pool.${GATEWAY_DOMAIN}" "office.${GATEWAY_DOMAIN}"
    )
    if [ -n "$sandbox_host" ]; then
        hosts+=("$sandbox_host")
    fi

    tput bold
    tput setaf 3
    printf '\nRun this on the browser host for Web UI access:\n'
    printf 'sudo ./scripts/update_local_hosts.sh'
    printf ' %q' "$LOCALHOST_PUBLIC_IP" "${hosts[@]}"
    printf '\n\nThen visit: https://%s/\n' "$GATEWAY_DOMAIN"
    printf 'Model pool: https://model-pool.%s/\n' "$GATEWAY_DOMAIN"
    if [ -n "$sandbox_host" ]; then
        printf 'Unlock browser to trust: https://%s/\n' "$sandbox_host"
    fi
    printf 'Username: %s\n' "$test_username"
    printf 'Password: %s\n' "$test_password"
    tput sgr0
}

usage() {
    printf 'Usage: %s [ACTION]\n\n' "$0"
    printf 'Actions:\n'
    printf '  --setup-gateway\n'
    printf '  --reset-all\n'
    printf '  --reset-local-sandbox\n'
    printf '  --reset-local-sandbox-quota\n'
    printf '  --prebuild-local-sandbox\n'
    printf '  --provision-local-sandbox\n'
    printf '  --help\n'
}

wait_for_container() {
    local label=$1
    local container

    for _ in {1..120}; do
        container=$(docker ps -q \
            --filter "label=com.docker.swarm.service.name=$label" | head -n 1)
        if [ -n "$container" ]; then
            printf '%s\n' "$container"
            return
        fi
        sleep 1
    done

    printf 'Timed out waiting for %s\n' "$label" >&2
    return 1
}

wait_for_stack_down() {
    local namespace=$1
    while \
        [ -n "$(docker service ls -q --filter label=com.docker.stack.namespace=$namespace)" ] || \
        [ -n "$(docker network ls -q --filter label=com.docker.stack.namespace=$namespace)" ]
    do
        sleep 1
    done
}

abort_sandbox_fuse_mounts() {
    local mountpoint
    local connection

    for mountpoint in "$repo_dir"/mnt/*/jfs*; do
        if connection=$(findmnt -rn -M "$mountpoint" \
            -t fuse.juicefs -o MAJ:MIN)
        then
            connection=${connection#*:}
            sudo sh -c 'printf 1 > "$1"' sh \
                "/sys/fs/fuse/connections/$connection/abort"
            sudo umount -fl "$mountpoint"
        fi
    done
}

sandboxes_down() {
    for env_file in mnt/*/.env; do
        [ -f "$env_file" ] || continue
        sandbox_dir=${env_file%/.env}
        node_id=${sandbox_dir##*/}
        if ! docker compose \
            -p "$node_id" \
            -f sandbox_server.yml \
            -f sandbox_server.localhost.yml \
            --env-file "$env_file" \
            down
        then
            abort_sandbox_fuse_mounts
            docker compose \
                -p "$node_id" \
                -f sandbox_server.yml \
                -f sandbox_server.localhost.yml \
                --env-file "$env_file" \
                down
        fi
        sudo umount -l "$sandbox_dir"/jfs* 2>/dev/null || true
        sudo rm -rf "$sandbox_dir"
    done
    sudo umount -l mnt/*/jfs* 2>/dev/null || true
}

reset_all() {
    local answer
    read -r -p 'This will nuke ALL Docker containers and volumes on this host. Type yes to continue: ' answer
    [ "$answer" = yes ] || exit 1

    sandboxes_down
    docker stack rm swarm-1 || true
    wait_for_stack_down swarm-1
    docker ps -q | xargs -r docker stop
    docker ps -aq | xargs -r docker rm -f
    docker container prune -f
    docker volume ls -q | xargs -r docker volume rm
    docker network prune -f
    sudo umount -l mnt/*/jfs* 2>/dev/null || true
    sudo rm -rf mnt
}

reset_provision() {
    source ./config.local.env
    local action=$1
    if [ "$action" = "--reset-provisions" ]; then
        sandboxes_down
    fi

    local billing_container
    billing_container=$(wait_for_container swarm-1_billing)
    docker exec "$billing_container" python test.py \
        --uid 2 \
        "$@"
    docker exec "$billing_container" python test.py \
        --uid 2 \
        --reset-trial-usage
}

prebuild_provision() {
    source ./config.local.env

    printf '%s\n' "$GITHUB_PAT" |
        docker login ghcr.io -u "$DOCKER_USER_NAME" --password-stdin
    docker compose -f sandbox_server.yml pull --ignore-buildable

    docker compose -f sandbox_server.yml build
}

setup_gateway() {
    source ./config.local.env

    # Replace central services without stopping existing sandboxes.
    docker stack rm swarm-1 || true

    # Publish The CDN UI Assets for This Test
    git push -f origin HEAD:test

    # Configure The Host
    if [ "$(docker info --format '{{.Swarm.LocalNodeState}}')" = inactive ]; then
        docker swarm init
    fi

    docker node update --label-add control=true \
        "$(docker info --format '{{.Swarm.NodeID}}')"

    if ! docker network inspect localhost_simulated_internet >/dev/null 2>&1; then
        docker network create --driver overlay --attachable \
            localhost_simulated_internet
    fi

    # Start The WireGuard Proxy Server
    docker compose -f sandbox_server.yml -p g \
        up -d wireguard-server proxy

    # Start The Local Database
    WG_CLIENT_IP=10.8.0.1 \
        docker compose -f db_client.yml -p db_1 \
        up -d --remove-orphans

    until ./app/wg_customized/connect.sh \
        "$USER" "$HOSTNAME" \
        g-wireguard-server-1 \
        db_1-wireguard_client-1; do
        sleep 1
    done

    # Start Local S3
    SEAWEED_HOST0="$HOSTNAME" WG_CLIENT_IP=10.8.0.2 \
        docker compose -f s3_client.yml -p s3_2 \
        up -d --remove-orphans

    until ./app/wg_customized/connect.sh \
        "$USER" "$HOSTNAME" \
        g-wireguard-server-1 \
        s3_2-wireguard_client-1; do
        sleep 1
    done

    until docker exec s3_2-seaweed_filer-1 \
        curl -fsS http://localhost:8888/ >/dev/null; do
        sleep 1
    done
    docker exec -i s3_2-seaweed_filer-1 \
        weed shell -master=seaweed_master:9333 <<'EOF'
s3.configure -access_key any -secret_key any -user admin -actions Admin,Read,Write -apply
EOF

    # Prepare Sandbox Images
    prebuild_provision

    # Build And Deploy The Central Swarm
    docker compose \
        -f swarm_service.yml \
        -f swarm_service.localhost.yml \
        build

    wait_for_stack_down swarm-1

    docker stack deploy \
        --prune \
        --compose-file swarm_service.yml \
        --compose-file swarm_service.localhost.yml \
        swarm-1 \
        --resolve-image never

    print_browser_access

    # Initialize Local Auth
    local auth_container
    auth_container=$(wait_for_container swarm-1_auth)
    if docker exec "$auth_container" node database.js \
        --lookup-user-by AuthUser.uid 2 2>/dev/null | grep -q 'found user'; then
        return
    fi
    until docker exec "$auth_container" node database.js --reset 2>/dev/null; do
        sleep 1
    done
    docker exec "$auth_container" node database.js \
        --change-email \
        no_password_user@no_password_user.local \
        "$test_username"
    docker exec "$auth_container" node database.js \
        --bind-or-change-password "$test_username" "$test_password"

    # Add A Mock Subscription
    local billing_container
    billing_container=$(wait_for_container swarm-1_billing)
    until docker exec "$billing_container" \
        python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/public/plans')" \
        2>/dev/null; do
        sleep 1
    done
    docker exec "$billing_container" python test.py \
        --uid 2 \
        --delete
    docker exec "$billing_container" python test.py \
        --uid 2 \
        --plan-name free_trial
    docker exec "$billing_container" python test.py \
        --uid 2 \
        --reset-trial-usage

}

submit_provision() {
    source ./config.local.env
    reserved_ports=$(sysctl -n net.ipv4.ip_local_reserved_ports)
    sudo sysctl -w \
        "net.ipv4.ip_local_reserved_ports=${reserved_ports:+$reserved_ports,}$SANDBOX_WEBRTC_EPR"

    # Submit A Provision Request
    local rq_api_container
    rq_api_container=$(wait_for_container swarm-1_rq_api)
    until docker exec "$rq_api_container" \
        curl -fsS http://localhost:8000/openapi.json >/dev/null; do
        sleep 1
    done
    local node_id
    local response
    response=$(docker exec "$rq_api_container" \
        curl -sS \
        -H 'X-User-Uid: 2' \
        -H 'Content-Type: application/json' \
        -X POST \
        'http://localhost:8000/api/v1/job/sandbox_low_tier1/local-test' \
        -d '{}')
    printf '%s\n' "$response"
    node_id=$(jq -er '.node_id' <<<"$response")

    # Verify The Result
    local gateway
    gateway=$(wait_for_container swarm-1_gateway)
    local token
    token=$(docker exec "$rq_api_container" \
        curl -sS -H 'X-User-Uid: 1' \
        'http://localhost:8000/api/v1/jwt/2' | jq -r '.token')

    deadline=$((SECONDS + 180))
    while (( SECONDS < deadline )); do
        ready=$(docker exec "$gateway" curl -sS --max-time 5 \
            -b "JWT_Token=$token" \
            -H "Host: ${node_id}.${GATEWAY_DOMAIN}" \
            http://localhost/mgr/api/v1/ready 2>/dev/null | \
            jq -r '.status' 2>/dev/null || true)
        if [ "$ready" = ready ]; then
            break
        fi
        docker service logs --tail 20 swarm-1_rq_worker
        sleep 5
    done
    if [ "$ready" != ready ]; then
        printf 'Timed out waiting for sandbox %s\n' "$node_id" >&2
        return 1
    fi

    printf '\nnode_id=%s\n' "$node_id"
    print_browser_access "${node_id}.${GATEWAY_DOMAIN}"
}

case $# in
    0)
        usage
        ;;
    1)
        case $1 in
            --setup-gateway)
                setup_gateway
                ;;
            --help|-h)
                usage
                ;;
            --reset-all)
                reset_all
                ;;
            --reset-local-sandbox)
                reset_provision --reset-provisions
                ;;
            --reset-local-sandbox-quota)
                reset_provision --plan-name free_trial
                ;;
            --prebuild-local-sandbox)
                prebuild_provision
                ;;
            --provision-local-sandbox)
                submit_provision
                ;;
            *)
                usage >&2
                exit 2
                ;;
        esac
        ;;
    *)
        usage >&2
        exit 2
        ;;
esac
