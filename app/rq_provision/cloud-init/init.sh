#!/bin/bash
# do not require secret configs
sed -i '/^source /d' init.env
# evaluate as a bash .env script
source init.env
# save as .env to be loaded for docker-compose
env > .env

# add repo files for bootstrapping
ssh-keyscan github.com >> ~/.ssh/known_hosts
git init
git remote add origin $SANDBOX_GIT_REMOTE
git config --global url."https://github.com/".insteadOf "git@github.com:"
git fetch --depth=1 origin master
git checkout master

# docker services
until docker info >/dev/null 2>&1; do sleep 1; done
docker swarm init
