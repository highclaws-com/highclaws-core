#!/bin/sh
set -e

SECRETS_FILE="${RSYNC_SECRETS_FILE:?RSYNC_SECRETS_FILE not set}"
[ -f "$SECRETS_FILE" ] || { echo "Error: $SECRETS_FILE not found"; exit 1; }

TOKEN=$(head -1 "$SECRETS_FILE" | cut -d: -f2)
[ -n "$TOKEN" ] || { echo "Error: Could not extract token from $SECRETS_FILE"; exit 1; }

export WEBDAV_TOKEN="$TOKEN"
exec "$@"
