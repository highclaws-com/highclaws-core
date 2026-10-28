#!/usr/bin/env bash
set -e

ip=$1
retention_days=${2:-7}
key=${3:-secrets/provision/id_ed25519}
SUDO=${4:-sudo}
volume=${5:-swarm-1_step_data}
user=${6:-sandbox}

bkup_dir=${HOME:?HOME is not set}
file=step-ca_$(date -u +%Y%m%dT%H%M%SZ).tar.gz
SSH_OPTS="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"

ssh $SSH_OPTS -i "$key" "$user@$ip" \
    "$SUDO bash -s -- '$volume' '/tmp/$file' '$user'" <<'REMOTE'
set -e
volume=$1
archive=$2
owner=$3

containers=$(docker ps -q --filter "volume=$volume")
trap 'docker unpause $containers >/dev/null' EXIT
docker pause $containers >/dev/null
tar --numeric-owner -czf "$archive" \
    -C "$(docker volume inspect --format '{{ .Mountpoint }}' "$volume")" \
    config secrets certs
chown "$owner" "$archive"
chmod 600 "$archive"
REMOTE

scp $SSH_OPTS -i "$key" "$user@$ip:/tmp/$file" "$bkup_dir/"
ssh $SSH_OPTS -i "$key" "$user@$ip" "rm -f /tmp/$file"
find "$bkup_dir" -maxdepth 1 -type f -name 'step-ca_*.tar.gz' -mmin "+$((retention_days * 1440))" -delete
echo "Step CA backup saved to $bkup_dir/$file"
