# Proxmox Upgrade

Upgrade one Proxmox host at a time.

1. Shut down all VMs on the host cleanly:

   ```sh
   qm stopall
   ```

2. Upgrade host packages:

   ```sh
   apt update && apt full-upgrade
   ```

3. Reboot the host:

   ```sh
   reboot
   ```

4. Restore the API firewall (from the repo root):

   ```sh
   hc admin pve --update-firewall
   ```

5. If VMs do not start automatically on boot:

   ```sh
   qm startall
   ```
