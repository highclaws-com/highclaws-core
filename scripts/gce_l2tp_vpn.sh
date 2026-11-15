#!/usr/bin/env bash
# Set up a SoftEther L2TP/IPsec VPN on a GCE host (udp:500,4500 must be open),
# e.g. ./scripts/gce_l2tp_vpn.sh 35.203.93.77
# Every run resets the DEFAULT hub and prints new credentials.
set -e

ip=${1:?Usage: $0 <ip> [ssh-key] [user]}
key=${2:-secrets/provision/id_ed25519}
user=${3:-sandbox}

ssh -o StrictHostKeyChecking=no -i "$key" "$user@$ip" 'sudo bash -s' <<'REMOTE'
set -e
command -v vpncmd >/dev/null || { apt-get update -qq &&
    apt-get install -y -qq softether-vpnserver softether-vpncmd; }
until ss -tln | grep -q ':5555 '; do sleep 1; done

# vpncmd needs the port, or it connects to 443 (the gateway).
admin=/root/.softether_admin
[ -s $admin ] || { openssl rand -hex 16 > $admin
    vpncmd localhost:5555 /SERVER /CMD ServerPasswordSet "$(<$admin)" </dev/null; }

u=u$(openssl rand -hex 4) p=$(openssl rand -hex 8) k=$(openssl rand -hex 8)
printf '%s\n' 'ListenerDelete 443' 'ListenerDelete 992' 'ListenerDelete 1194' \
    'HubDelete DEFAULT' 'HubCreate DEFAULT /PASSWORD:' 'Hub DEFAULT' \
    SecureNatEnable "UserCreate $u /GROUP:none /REALNAME:none /NOTE:none" \
    "UserPasswordSet $u /PASSWORD:$p" \
    "IPsecEnable /L2TP:yes /L2TPRAW:no /ETHERIP:no /PSK:$k /DEFAULTHUB:DEFAULT" \
    > /tmp/l2tp.vpncmd
vpncmd localhost:5555 /SERVER /PASSWORD:"$(<$admin)" /IN:/tmp/l2tp.vpncmd </dev/null
rm /tmp/l2tp.vpncmd
echo "Account: \`$u\`"
echo "Password: \`$p\`"
echo "Secret: \`$k\`"
REMOTE
echo "Server: \`$ip\`"
