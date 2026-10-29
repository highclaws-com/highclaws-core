### Hetzner PVE server
Panel: https://robot.hetzner.com/server

SSH and set up:
```sh
installimage
# Select "Others" -> "Proxmox VE"
# In the editor, click "10 Quit"
# Install... (~15 min)
reboot
# assuming PVE IP is $PVE_IP
./scripts/pve_setup.sh $PVE_IP
# to allow swarm access
./scripts/pve_firewall.sh root $PVE_IP <swarm-ip-1> <swarm-ip-2> ...
# test access
curl --insecure https://$PVE_IP:8006/ | head -10
```
where we have to allow **ALL swarm nodes** to access PVE because `rq_worker`
could be placed on any node. However, setting incorrect swarm IPs can be
useful in testing both the deletion of failed provisions or simulating the
full capacity of the PVE.

On the swarm nodes:
```sh
./scripts/pve_save_secrets.sh root $PVE_IP
```

(Optional) Utilize the PVE firewall setup script to secure swarm nodes as well:
```sh
./scripts/pve_firewall.sh sandbox <swarm-ip>
```

Update and pre-build a VM template
```sh
URL_PREFIX=https://cloud.debian.org/images/cloud
URL_PATH=trixie/20261021-2638
URL_IMG=debian-13-genericcloud-amd64-20261021-2638.qcow2
./scripts/pve_template_roll.sh $PVE_IP \
    ${URL_PREFIX}/${URL_PATH}/${URL_IMG}
# To test a hello-world provisioning:
uv run --with requests --with proxmoxer -- \
    scripts/pve_test.py \
    --pve-ip $PVE_IP \
    --assign-ip 10.20.0.65/24 \
    --cloud-init app/rq_provision/cloud-init/selfhost-debian-trixie.hello.yml
```
