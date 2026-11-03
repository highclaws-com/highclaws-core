#!/usr/bin/env bash
set -e

if [ $# -eq 0 ] || [ "$1" = -h ] || [ "$1" = --help ]; then
    printf 'Usage: %s <node-ip> <backup> [ssh-key] [sudo] [stack] [ssh-user]\n\n' "$0"
    printf 'Restore a Step CA backup into the <stack>_step_data volume.\n'
    printf 'The volume must not exist yet on the node.\n\n'
    printf 'Defaults:\n'
    printf '  ssh-key:  secrets/provision/id_ed25519\n'
    printf '  sudo:     sudo\n'
    printf '  stack:    swarm-1\n'
    printf '  ssh-user: sandbox\n\n'
    printf 'Example:\n'
    printf '  %s 1.2.3.4 step-ca_20261102T051904Z.tar.gz\n' "$0"
    exit 0
fi

ip=$1
bkup=$2
key=${3:-secrets/provision/id_ed25519}
SUDO=${4:-sudo}
stack=${5:-swarm-1}
user=${6:-sandbox}

volume=${stack}_step_data
remote_bkup=/tmp/step-ca-restore.tar.gz
SSH_OPTS="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"

scp $SSH_OPTS -i "$key" "$bkup" "$user@$ip:$remote_bkup"
ssh $SSH_OPTS -i "$key" "$user@$ip" \
    "$SUDO bash -s -- '$stack' '$volume' '$remote_bkup'" <<'REMOTE'
set -e
stack=$1
volume=$2
bkup=$3

if docker volume inspect "$volume" >/dev/null 2>&1; then
    rm -f "$bkup"
    echo "Docker volume already exists: $volume" >&2
    exit 1
fi

docker volume create --label "com.docker.stack.namespace=$stack" "$volume"

mountpoint=$(docker volume inspect --format '{{ .Mountpoint }}' "$volume")
tar --numeric-owner -xzf "$bkup" -C "$mountpoint"
chown "$(stat -c '%u:%g' "$mountpoint/config")" "$mountpoint"

rm -f "$bkup"
REMOTE

echo "Step CA backup restored to $volume on $ip"
