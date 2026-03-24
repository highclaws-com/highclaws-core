#!/bin/bash
# do not require secret configs
sed -i '/^source /d' init.env
# evaluate as a bash .env script
source init.env
# save as .env to be loaded for docker-compose
env > .env

# add repo files for bootstrapping
git init
git remote add origin $SANDBOX_GIT_REMOTE
ssh-keyscan github.com >> ~/.ssh/known_hosts
git config --system url."https://github.com/".insteadOf "git@github.com:"
git fetch --depth=1 origin master
git checkout master

# docker services
until docker info >/dev/null 2>&1; do sleep 1; done
docker swarm init
docker compose -f sandbox_server.yml -p $SANDBOX_ID up --build --detach > startup.log 2>&1

ip=$(curl checkip.amazonaws.com)
url="$SANDBOX_CA_CALLBACK_PREFIX/api/v1/certs_token/$ip/$ip"
curl -b "JWT_Token=$SANDBOX_JWT" $url > certs_token.json 2> certs_token.error.log
