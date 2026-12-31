if [ $# -ne 1 ]; then
	echo "Bad arg: specify the PVE IP!"
	exit
fi;
PVE_IP=${1}
SSH_ADDR=root@$PVE_IP
PVE_KEY=./secrets/provision/id_rsa
SSH_OPTS="-i $PVE_KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"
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
	--public-ip "$PVE_IP" \
	--output $ntf
scp $SSH_OPTS $ntf $SSH_ADDR:/etc/nftables/sandbox.nft

sysctl_cfg=/etc/sysctl.d/99-sandbox-router.conf
ssh $SSH_OPTS $SSH_ADDR "echo net.ipv4.ip_forward=1 > $sysctl_cfg"
ssh $SSH_OPTS $SSH_ADDR "sysctl -p $sysctl_cfg > /dev/null"

ssh $SSH_OPTS $SSH_ADDR << 'EOF'
    set -e
    # pve_firewall.sh only filters IPv4, so IPv6 bypasses the Proxmox API
    # allowlist on port 8006 even on patched kernels. Binding to IPv4 also
    # protects the API from the IPv6 firewall bypass in CVE-2026-157642.
    if ! grep -Fxq 'LISTEN_IP="0.0.0.0"' /etc/default/pveproxy 2>/dev/null; then
        echo 'LISTEN_IP="0.0.0.0"' >> /etc/default/pveproxy
        systemctl restart pveproxy spiceproxy
    fi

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
echo "✅ sandboxer setup"

scp $SSH_OPTS ./scripts/pve_netw_mapping.py "$SSH_ADDR:/tmp/pve_netw_mapping.py"
ssh -T $SSH_OPTS "$SSH_ADDR" bash -s -- "$PVE_IP" < ./scripts/pve_singbox.sh
echo "✅ sing-box setup"

./scripts/pve_save_secrets.sh root "$PVE_IP"
./scripts/pve_firewall.sh root "$PVE_IP"

echo "🎉 PVE ready!"
