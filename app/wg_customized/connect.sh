#!/bin/bash
set -e
usage() {
    echo "Usage: $0 <REMOTE_USER> <REMOTE_IP> [REMOTE_CONTAINER] [LOCAL_CONTAINER] [SSH] [REMOTE_DOCKER]"
    exit 1
}

if [ -z "$1" ]; then usage; fi

REMOTE_USER=$1
REMOTE_IP=$2
REMOTE_CONTAINER=${3:-wg_server}
LOCAL_CONTAINER=${4:-wg_client}
SSH=${5:-"ssh -o ConnectTimeout=5"}
REMOTE_DOCKER=${6:-"docker"}

echo "⏳ establishing wg tunnel to ${REMOTE_USER}@${REMOTE_IP} ..."
echo "🚃 Using ssh command: $SSH"

LOCAL_PUBKEY=$(docker exec "${LOCAL_CONTAINER}" wg show wg0 public-key)
LOCAL_WG_IP=$(docker exec "${LOCAL_CONTAINER}" sh -c "ip -4 addr show wg0 | grep -oP '(?<=inet\s)[.\d]+'")
echo "🗝️ Local: $LOCAL_PUBKEY @ WG:$LOCAL_WG_IP"

REMOTE_PUBKEY=$($SSH "${REMOTE_USER}@${REMOTE_IP}" \
    "$REMOTE_DOCKER exec ${REMOTE_CONTAINER} wg show wg0 public-key")
REMOTE_WG_IP=$($SSH "${REMOTE_USER}@${REMOTE_IP}" \
    "$REMOTE_DOCKER exec ${REMOTE_CONTAINER} sh -c \"ip -4 addr show wg0 | grep -oP '(?<=inet\s)[.\d]+'\"")
echo "🔑 Remote: $REMOTE_PUBKEY @ $REMOTE_IP (WG:$REMOTE_WG_IP)"

PSK=$(docker exec "${LOCAL_CONTAINER}" wg genpsk)

docker exec -i "${LOCAL_CONTAINER}" wg set wg0 \
    peer "${REMOTE_PUBKEY}" \
    preshared-key /dev/stdin \
    endpoint "${REMOTE_IP}:51820" \
    allowed-ips "${REMOTE_WG_IP}/32" \
    persistent-keepalive 25 <<< "$PSK"
docker exec "${LOCAL_CONTAINER}" bash -c "wg showconf wg0 > /config/wg_confs/wg0.conf"

$SSH "${REMOTE_USER}@${REMOTE_IP}" \
    "$REMOTE_DOCKER exec -i ${REMOTE_CONTAINER} wg set wg0 peer ${LOCAL_PUBKEY} \
    preshared-key /dev/stdin allowed-ips ${LOCAL_WG_IP}/32" <<< "$PSK"
$SSH "${REMOTE_USER}@${REMOTE_IP}" \
    "$REMOTE_DOCKER exec ${REMOTE_CONTAINER} bash -c 'wg showconf wg0 > /config/wg_confs/wg0.conf'"

echo "✅ established wg tunnel to ${REMOTE_IP} ..."
