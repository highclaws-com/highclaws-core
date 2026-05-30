#!/usr/bin/env bash

usage() {
	echo "Usage: $0 <pve-ip> [whitelist-ip ...]"
	echo "Example: $0 138.201.134.206 1.2.3.4 5.6.7.8"
}

if [ $# -lt 1 ]; then
	usage
	exit 1
fi

PVE_IP=${1}
shift

# Rebuild "$@" as the whitelist: always include this controller IP first,
# then append any extra whitelist IPs passed by hand.
set -- "${CTR_IP:-$(curl -fsS http://checkip.amazonaws.com)}" "$@"

SSH_ADDR=root@$PVE_IP
PVE_KEY=${PVE_KEY:-./secrets/provision/id_ed25519}
SSH_OPTS="-i $PVE_KEY -o StrictHostKeyChecking=no"

set -e

whitelist=$(printf '%s\n' "$@")

ssh -T $SSH_OPTS $SSH_ADDR "WHITELIST_IPS='$whitelist' bash -s" << 'EOF'
set -e

##############
# Protect API
##############
iptables -F INPUT

for ip in $WHITELIST_IPS; do
	iptables -A INPUT -p tcp --dport 8006 -s "$ip" -j ACCEPT
done

iptables -A INPUT -p tcp --dport 8006 -j DROP

##############
# Protect SSH
##############
if ! command -v fail2ban-client >/dev/null 2>&1; then
	apt-get update
	apt-get install -y fail2ban
fi

mkdir -p /etc/fail2ban/jail.d
cat > /etc/fail2ban/jail.d/sshd.local << 'JAIL'
[sshd]
enabled = true
backend = systemd
port = ssh
maxretry = 3
findtime = 15m
bantime = 1h
JAIL

systemctl enable fail2ban >/dev/null
systemctl restart fail2ban

for _ in 1 2 3 4 5; do
	fail2ban-client ping >/dev/null 2>&1 && break
	sleep 1
done
fail2ban-client status sshd
# fail2ban-client unban --all
EOF

echo "✅ Firewall"
echo "🧱 API test: curl --insecure https://${PVE_IP}:8006/ | head -10"
echo "🧱 SSH test: ssh $SSH_OPTS $SSH_ADDR"
