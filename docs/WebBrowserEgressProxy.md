# Web Browser Egress Proxy

The client connects to the sandbox with WireGuard and exposes SOCKS5 at
`10.8.255.254:1080`.

Required values:

- `<SANDBOX_WG_ENDPOINT>`: public endpoint, such as `host:10127`.
- `<SANDBOX_WG_PUBLIC_KEY>`: sandbox WireGuard public key.

## Backend placeholder

The future HighClaws client will generate the client key, call
`POST /api/v1/browser/egress-connect`, start WireGuard and SOCKS5, wait for
`GET /api/v1/browser/egress-connect` to report `healthy: true`, and then call
`PUT /api/v1/browser/egress-switch`.

On disconnect it must call `DELETE /api/v1/browser/egress-switch` first. The
client private key must never leave the device.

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

5. Copy the public key shown by WireGuard and register it with the backend.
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
5. Complete the backend health check and switch. Keep the 3proxy window open.

Close the 3proxy window and deactivate WireGuard only after disabling the
backend switch.

## macOS

Use the graphical [official WireGuard app](https://apps.apple.com/app/wireguard/id1451685025?mt=12)
from the Mac App Store.

WireGuard configuration needs no command line. 3proxy has no ready-made macOS
GUI or official macOS binary, so its one-time test setup requires Terminal. A
production HighClaws app should bundle 3proxy so customers never see Terminal.

### Configure WireGuard

1. Install and open WireGuard from the App Store.
2. Click **Add Empty Tunnel**.
3. Name it `hc-egress`. Keep the generated `PrivateKey` line.
4. Paste the same WireGuard configuration shown in the Windows section.
5. Copy the displayed public key and register it with the backend.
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

6. Complete the backend health check and switch. Keep Terminal open.

After disabling the backend switch, press **Control + C** in Terminal to stop
3proxy, then click **Deactivate** in WireGuard.

## Linux (Arch Linux)

Install the tools:

```bash
sudo pacman -S --needed wireguard-tools microsocks
```

Generate a keypair and create `/etc/wireguard/hc-egress.conf` using the same
address, peer, endpoint, and allowed IPs shown above. Register the client public
key, then run:

```bash
sudo wg-quick up hc-egress
microsocks -i 10.8.255.254 -p 1080
```

Enable the backend switch only after the connection is healthy.
