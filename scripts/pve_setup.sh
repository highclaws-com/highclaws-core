if [ $# -ne 1 ]; then
	echo "Bad arg: specify the PVE IP!"
	exit
fi;
PVE_IP=${1}
CTR_IP=${CTR_IP:-$(curl -fsS http://checkip.amazonaws.com)}
SSH_ADDR=root@$PVE_IP
PVE_KEY=./secrets/provision/id_ed25519
SSH_OPTS="-i $PVE_KEY -o StrictHostKeyChecking=no"
SANDBOX_VG=${SANDBOX_VG:-vg0}

set -e

ssh-keygen -R $PVE_IP
ssh-copy-id $SSH_OPTS $SSH_ADDR
echo "✅ ssh setup"

ssh $SSH_OPTS $SSH_ADDR 'mkdir -p /etc/network/interfaces.d'
scp $SSH_OPTS ./scripts/pve_vmbr1 $SSH_ADDR:/etc/network/interfaces.d/vmbr1

ssh $SSH_OPTS $SSH_ADDR 'mkdir -p /etc/nftables'
default_route=$(ssh $SSH_OPTS $SSH_ADDR 'ip route show default')
ntf=`mktemp`
PHYSICAL_NIC=$(echo $default_route | awk '{print $5}' | head -n 1)
python ./scripts/pve_netw_mapping.py \
	--physical-nic "$PHYSICAL_NIC" \
	--output $ntf
scp $SSH_OPTS $ntf $SSH_ADDR:/etc/nftables/sandbox.nft

sysctl_cfg=/etc/sysctl.d/99-sandbox-router.conf
ssh $SSH_OPTS $SSH_ADDR "echo net.ipv4.ip_forward=1 > $sysctl_cfg"
ssh $SSH_OPTS $SSH_ADDR "sysctl -p $sysctl_cfg > /dev/null"

ssh $SSH_OPTS $SSH_ADDR << 'EOF'
    if ip link show vmbr1 > /dev/null 2>&1; then
        ifdown vmbr1 && ifup vmbr1
    else
        ifup vmbr1
    fi
EOF
echo "✅ network setup"

ssh -T $SSH_OPTS $SSH_ADDR "SANDBOX_VG='$SANDBOX_VG' bash -s" < ./scripts/pve_storage.sh
echo "✅ storage setup"

ssh -T $SSH_OPTS $SSH_ADDR < ./scripts/pve_sandboxer.sh

mkdir -p secrets/pve
scp $SSH_OPTS $SSH_ADDR:/etc/pve/pve-root-ca.pem      ./secrets/pve/${PVE_IP}.pem
scp $SSH_OPTS $SSH_ADDR:/etc/pve/sandboxer_token.json ./secrets/pve/${PVE_IP}.token
echo "✅ sandboxer setup"

ssh -T $SSH_OPTS $SSH_ADDR << EOF
if ! iptables -C INPUT -p tcp --dport 8006 -s "$CTR_IP" -j ACCEPT 2>/dev/null; then
  iptables -I INPUT -p tcp --dport 8006 -s "$CTR_IP" -j ACCEPT
fi
if ! iptables -C INPUT -p tcp --dport 8006 -j DROP 2>/dev/null; then
  iptables -A INPUT -p tcp --dport 8006 -j DROP
fi
EOF
echo "✅ API firewall"

echo "🎉 PVE ready: curl --insecure https://${PVE_IP}:8006/ | head -10"
