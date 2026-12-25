#!/usr/bin/env bash
set -e

usage() {
	echo "Usage: $0 <ip> [key] [user] [sudo]"
}
if [ $# -lt 1 ]; then
	usage
	exit 1
fi

ip=${1}
key=${2:-secrets/provision/id_rsa}
user=${3:-sandbox}
SUDO=${4:-sudo}
SSH_OPTS="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"

ssh $SSH_OPTS -i "$key" ${user}@${ip} "mkdir -p /home/${user}/secret_source && find /home/${user}/secret_source -type f -delete"
scp $SSH_OPTS -i "$key" -r ./secrets/. ${user}@${ip}:/home/${user}/secret_source
ssh $SSH_OPTS -i "$key" ${user}@${ip} "$SUDO rm -rf /home/${user}/secrets && $SUDO ln -sfT /home/${user}/secret_source /home/${user}/secrets"
ssh $SSH_OPTS -i "$key" ${user}@${ip} "[ -d /opt/${user} ] && $SUDO rm -rf /opt/${user}/secrets && $SUDO ln -sfT /home/${user}/secret_source /opt/${user}/secrets || true"
