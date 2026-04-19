#!/bin/bash
# sandbox env does not require secret configs
sed -i '/^source /d' init.env
# evaluate as a bash .env script (expand vars)
source init.env
# save as .env to be loaded for docker-compose
env > .env

# add repo files for bootstrapping
git init
git remote add origin $BOOTSTRAP_GIT_REMOTE
ssh-keyscan github.com >> ~/.ssh/known_hosts
git config --system url."https://${BOOTSTRAP_GITHUB_PAT}@github.com/".insteadOf "git@github.com:"
git config --system url."https://${BOOTSTRAP_GITHUB_PAT}@github.com/".insteadOf "https://github.com/"
git_deploy_branch=master # change to "deploy" later!
git fetch --depth=1 origin $git_deploy_branch
git checkout $git_deploy_branch

# docker services
until docker info >/dev/null 2>&1; do sleep 1; done

if [ "$BOOTSTRAP_MODE" == "sandbox" ]; then
    checkip_url="http://checkip.amazonaws.com"
    public_ip=$(retry --times=5 --delay=10 -- curl -s --max-time 10 "$checkip_url")
    # Docker compose prioritizes host environment variables over .env file values:
    export SANDBOX_PUBLIC_IP=$public_ip
    echo "SANDBOX_PUBLIC_IP=$public_ip" >> .env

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
        if docker compose --progress=plain -f sandbox_server.yml \
            -p $BOOTSTRAP_NODE_ID up --detach --remove-orphans --quiet-pull \
            >> docker-compose.log 2>&1; then
            break
        fi
        echo "Docker compose failed, retrying in 10 seconds (attempt $i of 5)..." > docker-compose.log
        sleep 10
    done

elif [ "$BOOTSTRAP_MODE" == "swarm" ]; then

    if [ -z "$BOOTSTRAP_MASTER_AD_PRIVATE_ADDR" ]; then
        # manager
        docker swarm init > docker-swarm.log 2>&1
        export BUILDKIT_PROGRESS=plain
        docker compose --progress=plain -f sandbox_server.yml -p g up \
            wireguard_server proxy \
            --build --detach --remove-orphans > docker-compose.log 2>&1
    else
        # worker
        docker swarm join --token $BOOTSTRAP_SWARM_TOKEN \
            $BOOTSTRAP_MASTER_AD_PRIVATE_ADDR > docker-swarm.log 2>&1
    fi
fi
