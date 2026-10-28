#!/usr/bin/env bash
set -e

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
