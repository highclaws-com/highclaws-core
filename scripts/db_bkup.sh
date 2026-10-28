#!/usr/bin/env bash
set -e

ip=$1
retention_days=${2:-7}
key=${3:-secrets/provision/id_ed25519}
SUDO=${4:-sudo}
user=${5:-sandbox}

bkup_dir=${HOME:?HOME is not set}
file=backend-db_$(date -u +%Y%m%dT%H%M%SZ).dump
SSH_OPTS="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"

ssh $SSH_OPTS -i "$key" "$user@$ip" \
    "$SUDO bash -s -- '/tmp/$file' '$user'" <<'REMOTE'
set -e
archive=$1
owner=$2

container=$(docker ps -q --filter 'label=com.docker.compose.service=postgres')
if [ -z "$container" ]; then
    echo "PostgreSQL container not found" >&2
    exit 1
fi

docker exec "$container" sh -c \
    'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' > "$archive"
chown "$owner" "$archive"
chmod 600 "$archive"
REMOTE

scp $SSH_OPTS -i "$key" "$user@$ip:/tmp/$file" "$bkup_dir/"
ssh $SSH_OPTS -i "$key" "$user@$ip" "rm -f /tmp/$file"
find "$bkup_dir" -maxdepth 1 -type f -name 'backend-db_*.dump' \
    -mmin "+$((retention_days * 1440))" -delete
echo "PostgreSQL backup saved to $bkup_dir/$file"
