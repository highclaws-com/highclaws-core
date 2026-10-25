# Proxmox Upgrade

Upgrade one Proxmox host at a time.

1. Shut down guests, forcing any that do not stop within 60 seconds:

   ```sh
   pvenode stopall --timeout 60 --force-stop 1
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
   pvenode startall --force 1
   ```
