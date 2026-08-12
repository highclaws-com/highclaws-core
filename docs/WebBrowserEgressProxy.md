# Web Browser Egress Proxy

## Linux client setup (Arch Linux)

The Linux client connects to the sandbox with WireGuard and exposes its local
Internet connection as a SOCKS5 proxy. Obtain these sandbox values first:

- `<SANDBOX_WG_ENDPOINT>`: public WireGuard endpoint in `host:port` form.
- `<SANDBOX_WG_PUBLIC_KEY>`: sandbox WireGuard public key.

The future frontend will supply these values and call the manager APIs shown
below.

1. Install WireGuard and MicroSocks:

   ```bash
   sudo pacman -S --needed wireguard-tools microsocks
   ```

   `wireguard-tools` provides `wg` and `wg-quick`. `wg-quick` creates the
   interface and routes from `/etc/wireguard/hc-egress.conf`.

2. Generate the client keypair:

   ```bash
   sudo install -d -m 700 -o root -g root /etc/wireguard
   sudo -i
   umask 077
   wg genkey > /etc/wireguard/hc-egress.key
   wg pubkey < /etc/wireguard/hc-egress.key > /etc/wireguard/hc-egress.pub
   exit
   ```

3. Create the WireGuard profile:

   ```bash
   sudoedit /etc/wireguard/hc-egress.conf
   ```

   ```ini
   [Interface]
   Address = 10.8.255.254/32
   PostUp = wg set %i private-key /etc/wireguard/hc-egress.key

   [Peer]
   PublicKey = <SANDBOX_WG_PUBLIC_KEY>
   Endpoint = <SANDBOX_WG_ENDPOINT>
   AllowedIPs = 10.8.0.0/16
   PersistentKeepalive = 25
   ```

   ```bash
   sudo chmod 600 /etc/wireguard/hc-egress.conf
   ```

   `10.8.255.254/32` is the client's virtual WireGuard address. Only
   `10.8.0.0/16` is routed through the tunnel; the default route is unchanged.

4. Read the client public key:

   ```bash
   sudo cat /etc/wireguard/hc-egress.pub
   ```

   Register it with the sandbox manager:

   ```http
   POST /api/v1/browser/egress-connect
   Content-Type: application/json

   {
     "public_key": "<CLIENT_WG_PUBLIC_KEY>"
   }
   ```

5. Start WireGuard:

   ```bash
   sudo wg-quick up hc-egress
   ```

6. Start the SOCKS5 proxy and keep it running:

   ```bash
   microsocks -i 10.8.255.254 -p 1080
   ```

7. Enable browser egress through the sandbox manager:

   ```http
   PUT /api/v1/browser/egress-switch
   ```

   ```text
   Chromium
     -> sandbox GOST :1080
     -> WireGuard
     -> 10.8.255.254:1080
     -> MicroSocks
     -> Linux client Internet connection
   ```
