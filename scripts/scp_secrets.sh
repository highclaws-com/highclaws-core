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
key=${2:-secrets/provision/id_ed25519}
user=${3:-sandbox}
SUDO=${4:-sudo}

ssh-keygen -R $ip
ssh -i "$key" ${user}@${ip} $SUDO rm -rf /home/${user}/secret_source.bkup
ssh -i "$key" ${user}@${ip} $SUDO mv -f /home/${user}/secret_source /home/${user}/secret_source.bkup 2>/dev/null || true
scp -i "$key" -r ./secrets ${user}@${ip}:/home/${user}/secret_source
ssh -i "$key" ${user}@${ip} "$SUDO rm -rf /home/${user}/secrets && $SUDO ln -sfT /home/${user}/secret_source /home/${user}/secrets"
ssh -i "$key" ${user}@${ip} "[ -d /opt/${user} ] && $SUDO rm -rf /opt/${user}/secrets && $SUDO ln -sfT /home/${user}/secret_source /opt/${user}/secrets || true"
