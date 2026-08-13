# Web Browser Egress Proxy

The client connects to the sandbox with WireGuard and exposes SOCKS5 at
`10.8.255.254:1080`.

Open **Browser -> Actions -> Egress Proxy** to get:

- `<SANDBOX_WG_ENDPOINT>`: public endpoint, such as `host:10127`.
- `<SANDBOX_WG_PUBLIC_KEY>`: sandbox WireGuard public key.

## Backend

The Egress Proxy dialog uses these sandbox manager APIs:

| API | Purpose |
| --- | --- |
| `GET /mgr/api/v1/browser/egress-connect` | Get the server key, registered client key, handshake, and health. |
| `POST /mgr/api/v1/browser/egress-connect` | Register or replace the client key using `{"public_key":"<CLIENT_WG_PUBLIC_KEY>"}`. |
| `GET /mgr/api/v1/browser/egress-switch` | Get the browser egress switch state. |
| `PUT /mgr/api/v1/browser/egress-switch` | Route the browser through the client SOCKS5 proxy. |
| `DELETE /mgr/api/v1/browser/egress-switch` | Disable the proxy route. |

To enable it, WireGuard and SOCKS5 must already be running. The dialog posts
the client public key and enables the switch only when the response reports
`healthy: true`. Health means the sandbox can reach `10.8.255.254:1080`.

There is no connect DELETE endpoint; a later POST replaces the registered peer.
The client private key must never leave the device.

## Windows

Use the graphical [WireGuard for Windows](https://www.wireguard.com/install/)
application. No command line is required on Windows.

### Install

1. Download and run the WireGuard Windows installer.
2. Download the matching `x64`, `arm64`, or `x86` archive from
   [3proxy releases](https://github.com/3proxy/3proxy/releases).
3. In File Explorer, extract it to `C:\Program Files\3proxy`.

### Configure WireGuard

1. Open WireGuard.
2. Click **Add Tunnel -> Add empty tunnel**.
3. Name it `hc-egress`. Keep the generated `PrivateKey` line.
4. Paste the remaining configuration:

   ```ini
   [Interface]
   PrivateKey = <KEEP_THE_GENERATED_VALUE>
   Address = 10.8.255.254/32

   [Peer]
   PublicKey = <SANDBOX_WG_PUBLIC_KEY>
   Endpoint = <SANDBOX_WG_ENDPOINT>
   AllowedIPs = 10.8.0.0/16
   PersistentKeepalive = 25
   ```

5. Copy the public key shown by WireGuard.
6. Click **Activate**. A recent handshake means the tunnel is connected.

### Start 3proxy

1. Open Notepad and paste:

   ```text
   maxconn 256
   auth iponly
   allow * 10.8.0.0/16
   socks -i10.8.255.254 -p1080
   ```

2. Select **File -> Save As**. Set **Save as type** to **All files** and save
   the file as `3proxy.cfg` beside `3proxy.exe`.
3. Double-click `3proxy.exe`. For x64 and ARM64 it is normally in `bin64`; for
   x86 it is in `bin`.
4. If Windows Firewall asks, click **Allow access**.
5. Return to the Egress Proxy dialog, paste the client public key,
   and turn on the switch. Keep the 3proxy window open.

Turn off the Egress Proxy switch before closing 3proxy or deactivating WireGuard.

## macOS

Use the graphical [official WireGuard app](https://apps.apple.com/app/wireguard/id1451685025?mt=12)
from the Mac App Store.

WireGuard configuration needs no command line. 3proxy has no ready-made macOS
GUI or official macOS binary, so its one-time test setup requires Terminal. A
production client should bundle 3proxy so customers never see Terminal.

### Configure WireGuard

1. Install and open WireGuard from the App Store.
2. Click **Add Empty Tunnel**.
3. Name it `hc-egress`. Keep the generated `PrivateKey` line.
4. Paste the same WireGuard configuration shown in the Windows section.
5. Copy the displayed public key.
6. Click **Activate** and approve **Add VPN Configuration** if macOS asks.

### Build and start 3proxy for testing

Open Terminal using either method:

- Press **Command + Space**, type `Terminal`, and press **Return**; or
- Open **Finder -> Applications -> Utilities -> Terminal**.

In Terminal:

1. Install Apple's build tools. A graphical installer will open:

   ```bash
   xcode-select --install
   ```

2. Install [Homebrew](https://brew.sh/) using the installation command shown on
   its home page, then install CMake:

   ```bash
   brew install cmake
   ```

3. Download, build, and install 3proxy:

   ```bash
   git clone https://github.com/3proxy/3proxy.git
   cd 3proxy
   cmake -S . -B build
   cmake --build build
   sudo "$(brew --prefix)/bin/cmake" --install build
   ```

4. Open its configuration in the Terminal editor:

   ```bash
   sudo nano /usr/local/etc/3proxy/3proxy.cfg
   ```

   Replace the file with the four-line 3proxy configuration from the Windows
   section. Press **Control + O**, **Return**, then **Control + X** to save and
   exit.

5. With WireGuard active, start 3proxy:

   ```bash
   sudo /usr/local/bin/3proxy /usr/local/etc/3proxy/3proxy.cfg
   ```

6. Return to the Egress Proxy dialog, paste the client public key,
   and turn on the switch. Keep Terminal open.

After turning off the Egress Proxy switch, press **Control + C** in Terminal to
stop 3proxy, then click **Deactivate** in WireGuard.

## Linux (Arch Linux)

Install the tools:

```bash
sudo pacman -S --needed wireguard-tools microsocks
```

Generate a keypair and create `/etc/wireguard/hc-egress.conf` using the same
address, peer, endpoint, and allowed IPs shown above. Copy the client public key,
then run:

```bash
sudo wg-quick up hc-egress
microsocks -i 10.8.255.254 -p 1080
```

Paste the client public key into the Egress Proxy dialog and turn on
the switch.
