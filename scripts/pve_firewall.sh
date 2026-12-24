#!/usr/bin/env bash
set -e

usage() {
	echo "Usage: $0 <ssh-user> <pve-ip> [--remove] [whitelist-ip ...]"
	echo "Apply:  $0 root 1.2.3.4 5.6.7.8"
	echo "Remove: $0 root 1.2.3.4 --remove"
}

if [ $# -lt 2 ]; then
	usage
	exit 1
fi

SSH_USER=${1}
PVE_IP=${2}
shift 2

ACTION=apply
if [ "$1" = "--remove" ]; then
	ACTION=remove
	shift
fi

SSH_ADDR=$SSH_USER@$PVE_IP
PVE_KEY=${PVE_KEY:-./secrets/provision/id_rsa}
SSH_OPTS="-i $PVE_KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"
if [ "$SSH_USER" = root ]; then
	REMOTE_BASH="bash -s --"
else
	REMOTE_BASH="sudo -n bash -s --"
fi

if [ "$ACTION" = remove ]; then
	ssh -T $SSH_OPTS $SSH_ADDR $REMOTE_BASH << 'EOF'
set -e
iptables -F INPUT
iptables -L INPUT -n -v --line-numbers
EOF
	echo "✅ Firewall removed"
	exit 0
fi

# Rebuild "$@" as the whitelist: always include this controller IP first,
# then append any extra whitelist IPs passed by hand.
set -- "${CTR_IP:-$(curl -fsS http://checkip.amazonaws.com)}" "$@"

ssh -T $SSH_OPTS $SSH_ADDR $REMOTE_BASH "$@" << 'EOF'
set -e

######################
# Disable risky ports
######################
if systemctl cat rpcbind.socket >/dev/null 2>&1; then
	systemctl stop rpcbind.socket rpcbind.service
	systemctl disable rpcbind.socket rpcbind.service
fi
ss -lunp

##############
# Protect API
##############
iptables -F INPUT

# Drop IPv4 TCP packets carrying IP options (header length > 20 bytes).
# Blocks CVE-2026-98432 until the host runs a fixed kernel.
iptables -A INPUT -p tcp -m u32 --u32 "0>>24&0xF=6:15" -j DROP

for ip in "$@"; do
	iptables -A INPUT -p tcp --dport 8006 -s "$ip" -j ACCEPT
done

iptables -A INPUT -p tcp --dport 8006 -j DROP

# print iptables
iptables -L INPUT -n -v --line-numbers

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

# print sshd jail
fail2ban-client status sshd
# fail2ban-client unban --all
EOF

echo "✅ Firewall"
echo "🧱 API test: curl --insecure https://${PVE_IP}:8006/ | head -10"
echo "🧱 SSH test: ssh $SSH_OPTS $SSH_ADDR"
