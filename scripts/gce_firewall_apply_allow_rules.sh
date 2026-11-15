#!/usr/bin/env bash
# Create the GCE VPC ingress rules that swarm nodes need, e.g.
# ./scripts/gce_firewall_apply_allow_rules.sh
# -> allow-wireguard (udp:51820), default-allow-http (tcp:80),
#    default-allow-https (tcp:443), allow-softether-ipsec (udp:500,4500
#    for L2TP/IPsec, tag vpn-server) in the service account's project.
set -e

if [ "$1" = -h ] || [ "$1" = --help ]; then
    printf 'Usage: %s [service-account-json]\n\n' "$0"
    printf 'Default service-account-json: '
    printf 'secrets/provision/gce_service_account.json\n'
    exit 0
fi

key=${1:-secrets/provision/gce_service_account.json}

# Install the Google Cloud CLI into ~/google-cloud-sdk if it is missing.
if ! command -v gcloud >/dev/null; then
    if [ ! -x "$HOME/google-cloud-sdk/bin/gcloud" ]; then
        curl -fsSL https://sdk.cloud.google.com |
            bash -s -- --disable-prompts --install-dir="$HOME"
    fi
    PATH="$HOME/google-cloud-sdk/bin:$PATH"
fi

# Authenticate with the service account key without changing the
# active gcloud account.
export CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE=$key
project=$(jq -er .project_id "$key")

# Each rule: name, ports, target tag ("" = all instances).
rules=(
    "allow-wireguard udp:51820 "
    "default-allow-http tcp:80 http-server"
    "default-allow-https tcp:443 https-server"
    "allow-softether-ipsec udp:500,udp:4500 vpn-server"
)

for rule in "${rules[@]}"; do
    read -r name ports tag <<<"$rule"
    if gcloud compute firewall-rules describe "$name" \
        --project="$project" >/dev/null 2>&1; then
        printf 'Firewall rule already exists: %s\n' "$name"
    else
        gcloud compute firewall-rules create "$name" \
            --project="$project" \
            --network=default \
            --direction=INGRESS \
            --action=ALLOW \
            --rules="$ports" \
            --source-ranges=0.0.0.0/0 \
            ${tag:+--target-tags="$tag"}
    fi
done

gcloud compute firewall-rules list --project="$project"
