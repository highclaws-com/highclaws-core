# Proxmox Join

Add a Proxmox host to a running cluster. Each host stands alone: do not join
hosts with `pvecm`, because provisioning uses the first node a host reports.

For example, for a new host that `hc admin pve --proxmox` lists as `[2]`:

1. Install Proxmox VE, run `pve_setup.sh`, and add the host to
   `secrets/cli.json`, following
   [Set Up Proxmox Hosts](Bootstrap.md#set-up-proxmox-hosts).

2. Build the VM template on the new host. Finish this before uploading secrets,
   because the host can get sandboxes as soon as it is registered:

   ```sh
   hc admin deploy --pve-image 2
   ```

3. Optionally, test a hello-world VM as in
   [Set Up Proxmox Hosts](Bootstrap.md#set-up-proxmox-hosts), then delete it.

4. Let the swarm nodes reach the host, upload its token, and restart Admission,
   which registers new hosts at startup:

   ```sh
   hc admin pve --update-firewall
   hc admin deploy --secrets
   hc admin deploy --services admission
   ```

5. Check that the host is `online` with RAM and disk numbers:

   ```sh
   hc admin pve --status
   ```

6. Create a sandbox. It goes to the least used host, so it should show up on
   the new one in `hc admin pve --status`.

To retire a host, see [Admission.md](Admission.md#admissionhost).
