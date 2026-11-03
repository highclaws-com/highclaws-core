# Hetzner Proxmox Server (Example)

Sandboxes run on any server with Proxmox VE. This is one example: installing
Proxmox VE on a Hetzner dedicated server.

Panel: https://robot.hetzner.com/server

Boot the server into the rescue system, SSH in, and install:
```sh
installimage
# Select "Others" -> "Proxmox VE"
# In the editor, click "10 Quit"
# Install... (~15 min)
reboot
```

Then, from this repository, set up the server for sandboxes. For example,
for `1.2.3.5`:
```sh
./scripts/pve_setup.sh 1.2.3.5
```
`ssh-copy-id` asks once for the root password from the Hetzner panel.
The script uses the volume group `vg0`, which `installimage` creates for
Proxmox VE. It sets up the sandbox network (`vmbr1` and NAT), the LVM thin
pool storage, and the sandbox API token, then applies the Proxmox firewall.
It ends with `🎉 PVE ready!`.

This is also how you get the Proxmox secrets that bootstrapping needs. The
script saves them locally, e.g. for `1.2.3.5`:
* `secrets/provision/pve/1.2.3.5.pem`: the Proxmox root CA;
* `secrets/provision/pve/1.2.3.5.token`: the sandbox API token.
