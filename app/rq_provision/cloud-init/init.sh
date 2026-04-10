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
git config --system url."https://github.com/".insteadOf "git@github.com:"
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

    docker swarm init > docker-swarm.log 2>&1
    retry --times=5 --delay=10 docker compose --progress=plain -f sandbox_server.yml \
        -p $BOOTSTRAP_NODE_ID up --build --detach --remove-orphans --quiet-pull \
        > docker-compose.log 2>&1

elif [ "$BOOTSTRAP_MODE" == "swarm" ]; then

    if [ -z "$BOOTSTRAP_MASTER_AD_PRIVATE_ADDR" ]; then
        # manager
        docker swarm init > docker-swarm.log 2>&1
        docker compose -f sandbox_server.yml -p g up \
            wireguard_server proxy \
            --build --detach --remove-orphans > docker-compose.log 2>&1
    else
        # worker
        docker swarm join --token $BOOTSTRAP_SWARM_TOKEN \
            $BOOTSTRAP_MASTER_AD_PRIVATE_ADDR > docker-swarm.log 2>&1
    fi
fi
