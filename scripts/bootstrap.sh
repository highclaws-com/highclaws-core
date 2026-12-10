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
    printf '  setup [--billing-test] [--cdn-test] [--force-update]\n'
    printf '    --billing-test: use Stripe sandbox checkout instead of mock billing\n'
    printf '    --cdn-test: push the test branch and build with CDN asset URLs\n'
    printf '    --force-update: refresh all central services after deployment\n'
    printf '  --reset-all\n'
    printf '  --reset-local-sandbox\n'
    printf '  --reset-local-sandbox-quota\n'
    printf '  --reset-local-subscription\n'
    printf '  --set-local-trial-remaining [SECONDS]\n'
    printf '    SECONDS: remaining trial time of uid 2 (default 14400, 4 hours)\n'
    printf '  --prebuild-local-sandbox\n'
    printf '  --provision-local-sandbox\n'
    printf '  --provision-swarm-1st-node\n'
    printf '  --provision-swarm-new-node <manager-address> <join-token>\n'
    printf '  --delete-swarm-node <provision_id>\n'
    printf '  --list-swarm-nodes\n'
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

# `docker service logs SERVICE` also prints the logs of shut-down tasks, e.g.
# workers that crashed when rq_redis restarted. Only show running tasks.
running_service_logs() {
    local task
    for task in $(docker service ps -q -f desired-state=running "$1"); do
        docker service logs --tail 20 "$task"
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
            # Leftovers (e.g. swarm-held overlay networks) are handled
            # by the caller, so don't abort the whole teardown here.
            docker compose \
                -p "$node_id" \
                -f sandbox_server.yml \
                -f sandbox_server.localhost.yml \
                --env-file "$env_file" \
                down || true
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
    docker ps -q | xargs -r docker stop
    docker ps -aq | xargs -r docker rm -f
    docker container prune -f
    # Leaving the swarm drops all swarm state, including orphaned
    # network-attachment tasks that keep overlay networks "in use".
    # `setup` re-initializes the swarm.
    if [ "$(docker info --format '{{.Swarm.LocalNodeState}}')" != inactive ]; then
        docker swarm leave --force
    fi
    docker volume ls -q | xargs -r docker volume rm
    docker network prune -f
    sudo umount -l mnt/*/jfs* 2>/dev/null || true
    sudo rm -rf mnt
}

reset_local_sandbox() {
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

set_local_trial_remaining() {
    local billing_container
    billing_container=$(wait_for_container swarm-1_billing)
    docker exec "$billing_container" python test.py \
        --uid 2 \
        --set-trial-remaining "$1"
}

prebuild_local_sandbox() {
    source ./config.local.env

    printf '%s\n' "$GITHUB_PAT" |
        docker login ghcr.io -u "$DOCKER_USER_NAME" --password-stdin
    docker compose -f sandbox_server.yml pull --ignore-buildable

    docker compose -f sandbox_server.yml build
}

setup_local_swarm() {
    local billing_test=false cdn_test=false force_update=false
    for option in "$@"; do
        case "$option" in
            --billing-test) billing_test=true ;;
            --cdn-test) cdn_test=true ;;
            --force-update) force_update=true ;;
            *) printf 'Unknown setup option: %s\n' "$option" >&2; return 2 ;;
        esac
    done

    # include local test environment
    source ./config.local.env

    if "$billing_test"; then
        # The Stripe CLI signs forwarded events with this secret.
        STRIPE_WEBHOOK_SECRET=$(docker run --rm \
            -e STRIPE_API_KEY="$STRIPE_SECRET_KEY" \
            stripe/stripe-cli:latest listen --print-secret)
        export STRIPE_WEBHOOK_SECRET
    fi

    if "$cdn_test"; then
        # push to trigger CI/CD builds for CDN repos
        git push -f origin HEAD:test
    fi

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

    # Start and Setup Local S3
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
    printf '%s\n' \
        's3.configure -access_key any -secret_key any -user admin -actions Admin,Read,Write -apply' |
        docker exec -i s3_2-seaweed_filer-1 weed shell -master=seaweed_master:9333

    # Build And Deploy The Central Swarm

    # This step only builds images. The localhost file changes UI asset URLs.
    if "$cdn_test"; then
        docker compose -f swarm_service.yml build
    else
        docker compose \
            -f swarm_service.yml \
            -f swarm_service.localhost.yml \
            build
    fi

    # Update central services in place, preserving the stack's overlay networks.
    docker stack deploy \
        --prune \
        --compose-file swarm_service.yml \
        --compose-file swarm_service.localhost.yml \
        swarm-1 \
        --resolve-image never

    # Refresh rebuilt :latest images and mounted source without recreating networks.
    if "$force_update"; then
        docker service scale swarm-1_grafana=0 swarm-1_model_oauth_1=0
        services=$(docker service ls -q \
            --filter label=com.docker.stack.namespace=swarm-1)
        for service in $services; do
            docker service update --force --no-resolve-image --detach=true "$service"
        done
        # Wait for auth and billing before running initialization in their containers.
        for service in swarm-1_auth swarm-1_billing; do
            docker service update --no-resolve-image --detach=false "$service"
        done
    fi

    print_browser_access

    # Billing Test requires Stripe CLI Local Webhook
    if "$billing_test"; then
        # Forward Stripe sandbox events to local billing.
        docker rm -f stripe-listen >/dev/null 2>&1 || true
        docker run -d --name stripe-listen --restart unless-stopped \
            --net host -e STRIPE_API_KEY="$STRIPE_SECRET_KEY" \
            stripe/stripe-cli:latest listen --skip-verify \
            --forward-to https://localhost/billing/webhook/stripe \
            -e checkout.session.completed \
            -e checkout.session.async_payment_succeeded \
            -e checkout.session.async_payment_failed \
            -e customer.subscription.updated \
            -e customer.subscription.deleted \
            -e customer.updated \
            -e invoice.created
    fi

    # Initialize a Test User (UID=2)
    local auth_container
    auth_container=$(wait_for_container swarm-1_auth)
    if ! docker exec "$auth_container" node database.js \
        --lookup-user-by AuthUser.uid 2 2>/dev/null | grep -q 'found user'; then
        until docker exec "$auth_container" node database.js --reset 2>/dev/null; do
            sleep 1
        done
        docker exec "$auth_container" node database.js \
            --change-email \
            no_password_user@no_password_user.local \
            "$test_username"
        docker exec "$auth_container" node database.js \
            --bind-or-change-password "$test_username" "$test_password"
    fi

    # Clean Up Test User Subscription for Idempotency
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

    # Add a Mock Subscription if We Aren't Testing Billing
    if ! "$billing_test"; then
        docker exec "$billing_container" python test.py \
            --uid 2 \
            --plan-name free_trial
        docker exec "$billing_container" python test.py \
            --uid 2 \
            --reset-trial-usage
    fi

}

provision_swarm_node() {
    source ./config.env

    server_id=$(docker exec g-wireguard-server-1 printenv WG_SERVER_ID)
    server_id=$((server_id + 1))
    printf 'Provisioning swarm node with WG_SERVER_ID=%s\n' "$server_id"

    # Restore the template and refresh its worker mount when the script exits.
    config_env=$(<config.env)
    trap 'printf "%s\n" "$config_env" > config.env;
        docker service update --force swarm-1_rq_worker' EXIT

    # Clear join settings for the first node; inject them for additional nodes.
    if [ "$1" = --provision-swarm-1st-node ]; then
        sed -i \
            -e '/^export BOOTSTRAP_MASTER_AD_PRIVATE_ADDR=/c\export BOOTSTRAP_MASTER_AD_PRIVATE_ADDR=' \
            -e '/^export BOOTSTRAP_SWARM_TOKEN=/c\export BOOTSTRAP_SWARM_TOKEN=' \
            config.env
    else
        sed -i \
            -e "/^export BOOTSTRAP_MASTER_AD_PRIVATE_ADDR=/c\\export BOOTSTRAP_MASTER_AD_PRIVATE_ADDR=$2" \
            -e "/^export BOOTSTRAP_SWARM_TOKEN=/c\\export BOOTSTRAP_SWARM_TOKEN=$3" \
            config.env
    fi

    # Temporarily set the new node's ID and refresh the worker's template mount.
    sed -i "s/^export WG_SERVER_ID=.*/export WG_SERVER_ID=$server_id/" config.env
    docker service update --force swarm-1_rq_worker

    rq_api_container=$(wait_for_container swarm-1_rq_api)
    response=$(docker exec "$rq_api_container" \
        curl --fail-with-body -sS \
        -H 'X-User-Uid: 0' \
        -X POST \
        "http://localhost:8000/api/v1/job/swarm_mid_tier1/swarm-$server_id")
    printf '%s\n' "$response"
    vps_job_id=$(jq -er '.vps_job_id' <<<"$response")

    # Keep the template in place until the VPS provisioning job finishes.
    deadline=$((SECONDS + 180))
    while (( SECONDS < deadline )); do
        ready=$(docker exec "$rq_api_container" curl -sS --max-time 5 \
            "http://localhost:8000/api/v1/job/$vps_job_id" 2>/dev/null | \
            jq -r '.status' 2>/dev/null || true)
        if [ "$ready" = finished ]; then
            break
        fi
        running_service_logs swarm-1_rq_worker
        sleep 5
    done
    if [ "$ready" != finished ]; then
        printf 'Timed out waiting for swarm node %s\n' "$server_id" >&2
        return 1
    fi
}

list_swarm_nodes() {
    rq_api_container=$(wait_for_container swarm-1_rq_api)
    docker exec "$rq_api_container" \
        curl --fail-with-body -sS \
        -H 'X-User-Uid: 0' \
        http://localhost:8000/api/v1/provisions |
        jq '.items | map({provision_id, init_timestamp, ip: .ProvisionProxy_result.upstream_ip})'
}

delete_swarm_node() {
    rq_api_container=$(wait_for_container swarm-1_rq_api)
    docker exec "$rq_api_container" \
        curl --fail-with-body -sS \
        -H 'X-User-Uid: 0' \
        -X DELETE \
        "http://localhost:8000/api/v1/provision/$1"
}

# The sandbox measures its working-tree loop image on first start, so the
# image has to be mounted before the task starts the sandbox.
mount_local_sandbox_loop() {
    local node_id=$1 vps_unit=$2
    local sandbox_dir=$repo_dir/mnt/$node_id
    local loop_dir=$sandbox_dir/jfs_lower
    local loop_img=$loop_dir.img
    local loop_size_gb=$((vps_unit * STORAGE_GIB_PER_VPS_UNIT))

    sudo mkdir -p "$loop_dir"
    sudo truncate -s "${loop_size_gb}G" "$loop_img"
    sudo mkfs.ext4 -q -F -m 0 "$loop_img"
    sudo fallocate -l "${loop_size_gb}G" "$loop_img"
    sudo mount -o loop "$loop_img" "$loop_dir"
}

provision_local_sandbox() {
    source ./config.local.env
    reserved_ports=$(sysctl -n net.ipv4.ip_local_reserved_ports)
    sudo sysctl -w \
        "net.ipv4.ip_local_reserved_ports=${reserved_ports:+$reserved_ports,}$SANDBOX_WEBRTC_EPR"

    # Submit A Provision Request
    rq_api_container=$(wait_for_container swarm-1_rq_api)
    response=$(docker exec "$rq_api_container" \
        curl -sS \
        -H 'X-User-Uid: 2' \
        -H 'Content-Type: application/json' \
        -X POST \
        'http://localhost:8000/api/v1/job/sandbox_low_tier1/local-test' \
        -d '{}')
    printf '%s\n' "$response"
    node_id=$(jq -er '.node_id' <<<"$response")

    # sandbox_low_tier1 is one unit
    mount_local_sandbox_loop $node_id 1

    # Verify The Result
    gateway=$(wait_for_container swarm-1_gateway)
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
        running_service_logs swarm-1_rq_worker
        sleep 5
    done
    if [ "$ready" != ready ]; then
        printf 'Timed out waiting for sandbox %s\n' "$node_id" >&2
        return 1
    fi

    printf '\nnode_id=%s\n' "$node_id"
    print_browser_access "${node_id}.${GATEWAY_DOMAIN}"
}

case ${1:---help} in
    --help|-h)
        usage
        ;;
    setup)
        shift
        setup_local_swarm "$@"
        ;;
    --reset-all)
        reset_all
        ;;
    --reset-local-sandbox)
        reset_local_sandbox --reset-provisions
        ;;
    --reset-local-sandbox-quota)
        reset_local_sandbox --plan-name free_trial
        ;;
    --reset-local-subscription)
        reset_local_sandbox --delete
        ;;
    --set-local-trial-remaining)
        set_local_trial_remaining "${2:-14400}"
        ;;
    --prebuild-local-sandbox)
        prebuild_local_sandbox
        ;;
    --provision-local-sandbox)
        provision_local_sandbox
        ;;
    --provision-swarm-1st-node|--provision-swarm-new-node)
        provision_swarm_node "$@"
        ;;
    --list-swarm-nodes)
        list_swarm_nodes
        ;;
    --delete-swarm-node)
        delete_swarm_node "${2:?Provide <provision_id>}"
        ;;
    *)
        usage >&2
        exit 2
        ;;
esac
