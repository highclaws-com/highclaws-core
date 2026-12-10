#!/bin/bash
# sandbox env does not require secret configs
sed -i '/^source /d' init.env
# evaluate as a bash .env script (expand vars)
source init.env
echo >> init.env
echo "# ============================================================" >> init.env
echo "# Runtime values injected by init.sh" >> init.env
echo "# ============================================================" >> init.env

# add repo files for bootstrapping
git_deploy_branch=deploy
git init
git remote add origin $BOOTSTRAP_GIT_REMOTE
ssh-keyscan github.com >> ~/.ssh/known_hosts
git config --system url."https://x-access-token:${BOOTSTRAP_GITHUB_PAT}@github.com/".insteadOf "git@github.com:"
git fetch --depth=1 origin $git_deploy_branch
git checkout $git_deploy_branch

# docker services
until docker info >/dev/null 2>&1; do sleep 1; done

if [ "$BOOTSTRAP_MODE" == "sandbox" ]; then
    # Inject some runtime environment variables
    checkip_url="http://checkip.amazonaws.com"
    public_ip=$(retry --times=5 --delay=10 -- curl -s --max-time 10 "$checkip_url")
    echo "export SANDBOX_PUBLIC_IP=$public_ip" >> init.env

    disk_free_MiB=$(($(df -B1 --output=avail "$SANDBOX_MNT_ROOT" | tail -1) / 1024 ** 2))
    disk_needed_MiB=$((
        (JFS_LOWER_LOOP_SIZE_GB + SYSTEM_RESERVED_DISK_GIB) * 1024 + JFS_BKUP_LOOP_SIZE_MB
    ))
    if [ $disk_free_MiB -lt $disk_needed_MiB ]; then
        echo "Disk too small: ${disk_free_MiB} MiB free, ${disk_needed_MiB} MiB needed" >&2
        exit 1
    fi

    jfs_lower=$(realpath "$SANDBOX_MNT_ROOT")/jfs_lower
    mkdir -p "$jfs_lower"

    truncate -s "${JFS_LOWER_LOOP_SIZE_GB}G" "$jfs_lower.img"
    mkfs.ext4 -q -F -m 0 "$jfs_lower.img"
    fallocate -l "${JFS_LOWER_LOOP_SIZE_GB}G" "$jfs_lower.img"

    # Without X-fstrim.notrim, the weekly fstrim gives the image's unused
    # space back to the root disk, e.g. 8 GiB locked, 1 GiB used -> 1 GiB locked.
    echo "$jfs_lower.img $jfs_lower ext4 loop,X-fstrim.notrim 0 0" \
        >> /etc/fstab
    mount "$jfs_lower" || exit 1

    # Set the read-cache ceiling to the plan size to reduce cache thrashing
    # and save S3 GETs when repeated scans evict blocks the next pass needs.
    echo "export JFS_READ_CACHE_MB=$((JFS_LOWER_LOOP_SIZE_GB * 1024))" >> init.env

    # Docker Compose can load these values from .env, but the shell environment
    # takes precedence. Source init.env so Compose inherits the persisted updates.
    source init.env

    # sandbox may need overlay network to access self-hosted storage
    docker swarm init > docker-swarm.log 2>&1

    # While modern versions of Docker Compose try to automatically pass the
    # --progress=plain preference down to BuildKit, there are edge cases
    # (especially in older versions of Docker Compose v2, or when standard
    # output is piped/redirected).
    export BUILDKIT_PROGRESS=plain

    for i in {1..5}; do
        # docker login
        echo $BOOTSTRAP_DOCKER_ACCESS_TOKEN | docker login $BOOTSTRAP_DOCKER_REGISTRY \
            -u $BOOTSTRAP_DOCKER_USER_NAME --password-stdin > docker-login.log 2>&1

        # docker compose
        if docker compose --progress=plain -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID up \
            --detach --remove-orphans --quiet-pull --pull missing \
            >> docker-compose.log 2>&1; then
            break
        fi
        echo "Docker compose failed, retrying in 10 seconds (attempt $i of 5)..." >> docker-compose.log
        sleep 10
    done

elif [ "$BOOTSTRAP_MODE" == "swarm" ]; then
    # swarm services like *gateway* relies on local code in submodules
    git submodule update --init --recursive --depth 1

    if [ -z "$BOOTSTRAP_MASTER_AD_PRIVATE_ADDR" ]; then
        # manager
        docker swarm init > docker-swarm.log 2>&1
        docker node update --label-add control=true "$(docker info --format '{{.Swarm.NodeID}}')"
        export BUILDKIT_PROGRESS=plain
        docker compose --progress=plain -f sandbox_server.yml -p g up \
            wireguard-server proxy \
            --build --detach --remove-orphans > docker-compose.log 2>&1
    else
        # worker
        docker swarm join --token $BOOTSTRAP_SWARM_TOKEN \
            $BOOTSTRAP_MASTER_AD_PRIVATE_ADDR > docker-swarm.log 2>&1
    fi

    # docker login
    echo $BOOTSTRAP_DOCKER_ACCESS_TOKEN | docker login $BOOTSTRAP_DOCKER_REGISTRY \
        -u $BOOTSTRAP_DOCKER_USER_NAME --password-stdin > docker-login.log 2>&1
fi
