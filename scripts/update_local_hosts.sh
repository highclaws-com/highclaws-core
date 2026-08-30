#!/bin/sh

if [ "$#" -lt 2 ]; then
  echo "Usage: $0 IP HOST [HOST...]"
  exit 1
fi

ip=$1
shift
tag="# managed by update_local_hosts.sh"

sed -i "\|$tag$|d" /etc/hosts
printf '%s %s %s\n' "$ip" "$*" "$tag" >> /etc/hosts
