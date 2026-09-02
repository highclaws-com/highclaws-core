#!/usr/bin/env bash
set -e

root=${1:-.}
retention_days=${2:-7}
bkup_dir=${HOME:?HOME is not set}
file=secrets_$(date -u +%Y%m%dT%H%M%SZ).tar.gz

if [ ! -d "$root/secrets" ]; then
    echo "Secrets directory not found: $root/secrets" >&2
    exit 1
fi

umask 077
tar -czf "$bkup_dir/$file" -C "$root" secrets
find "$bkup_dir" -maxdepth 1 -type f -name 'secrets_*.tar.gz' -mmin "+$((retention_days * 1440))" -delete
echo "Local secrets backup saved to $bkup_dir/$file"
