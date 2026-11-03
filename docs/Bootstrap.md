# Bootstrap

If an old cluster is still running, also do the steps marked
**(Old cluster)**. They follow the Blue/Green flow in
[ServiceContinuity.md](ServiceContinuity.md).

## Prepare Third-Party Services

Production needs all of these. Their keys go into `secrets/`.

* **Cloud VMs** for swarm nodes. Given Google Cloud as an example, see
  [GoogleCloudComputeEngine.md](GoogleCloudComputeEngine.md).
* **Proxmox VE servers** for sandboxes. Given Hetzner as an example, see
  [HetznerBareMetal.md](HetznerBareMetal.md).
* **Cloudflare** for DNS, certificates, and the notice Worker (maintenance
  notice and page), including the DNS records of the services below. See
  [Cloudflare.md](Cloudflare.md).
* **Resend** sends login codes (`app/auth/email.js`). Verify the domain
  `EMAIL_DOMAIN` and set the API key as `EMAIL_SMTP_KEY`.
* **Stripe** for payments. See "Stripe Setup" in
  [app/billing/README.md](../app/billing/README.md), and set `STRIPE_*`.
* **S3-compatible storage** for sandbox file backups. Given Cloudflare R2 as
  an example, create the bucket `JFS_S3_BUCKET_NAME` and fill in `[r2]` in
  `secrets/provision/s3.ini`.
* **CDN** for UI assets at `CDN_URL`. Given EdgeOne in front of GitHub Pages
  as an example, see [CDN.md](CDN.md).
* **Legal pages** (terms and privacy). Given GitHub Pages as an example, see
  [LegalPages.md](LegalPages.md).
* **CI pipeline** that builds images and UI assets. Given GitHub Actions as
  an example, add the repository secrets `CDN_REPO_TOKEN` and `CONFIG_ENV`
  (the content of `secrets/config.env`) to **this repository only**.
  Submodule repositories need no secrets; their workflows use the built-in
  `GITHUB_TOKEN`.

## Generate the SSH Key Pair

One key pair serves every SSH login: swarm nodes, sandbox VMs, Proxmox
hosts, and the database server. Generate it without a passphrase, because
scripts and `rq_worker` use it non-interactively:
```sh
ssh-keygen -t ed25519 -N "" -f secrets/provision/id_ed25519
```
This writes `secrets/provision/id_ed25519` and
`secrets/provision/id_ed25519.pub`:
* provisioning injects the public key into new swarm nodes and sandbox VMs;
* `./scripts/pve_setup.sh` copies it to each Proxmox host;
* add the public key to `~/.ssh/authorized_keys` of the database server's
  SSH user by hand.

Every `ssh_key` in `secrets/cli.json` points to
`secrets/provision/id_ed25519`.

## Prepare the Local Control Environment

The local test swarm provisions swarm nodes through its `swarm-1_rq_worker`:
```sh
./scripts/bootstrap.sh setup
```

Swarm nodes check out the `deploy` branch and pull its images. Push the code,
then wait for the CI pipeline to publish the images (given GitHub Actions as
an example, the `publish-images` workflow):
```sh
git push origin master:deploy
```

## Set Up the Database Server

The production database runs outside the swarm, on its own server, with
`docker compose` and [db_client.yml](../db_client.yml): PostgreSQL,
PgBouncer, pgweb, and a WireGuard client. Set it up following that file, and
list the server under `db` in `secrets/cli.json`.

The database is a singleton: one PostgreSQL instance is the only source of
truth, which keeps the data consistent. Swarm nodes can be destroyed and
rebuilt at any time; the database must not be. It holds the state a new
swarm needs to resume where the old one stopped. Given a free-tier GCE node
as an example, the database server costs nothing to keep running apart from
the swarm, so losing or rebuilding the swarm never touches the data.

## Open the Cloud Firewall

Swarm nodes need `udp:51820` (WireGuard) and `tcp:80`/`tcp:443` (gateway).
Given GCE as an example, the rules are created once per project and apply to
all future nodes:
```sh
./scripts/gce_firewall_apply_allow_rules.sh
```
The script ends by listing the firewall rules. Check that `allow-wireguard`,
`default-allow-http`, and `default-allow-https` are there.

## Provision the Manager Node

```sh
./scripts/bootstrap.sh --provision-swarm-1st-node
```
Cloud-init runs `docker swarm init`, labels the node `control=true`, starts
the WireGuard server, and logs in to the image registry.

If provisioning fails or times out, read the error from the local
provisioning worker (e.g., a missing cloud permission):
```sh
docker service logs --tail 60 swarm-1_rq_worker
```

Find the node's public IP:
```sh
./scripts/bootstrap.sh --list-swarm-nodes
```

Add the node to `swarm` in `secrets/cli.json`. For example, for `1.2.3.4`:
```json
{
  "ip": "1.2.3.4",
  "ssh_key": "secrets/provision/id_ed25519",
  "ssh_usr": "sandbox",
  "src_path": "/opt/sandbox",
  "manager": true
}
```

Check that SSH works and the node is in the swarm:
```sh
hc admin swarm                  # nodes in secrets/cli.json
hc admin swarm fetch-node-info  # swarm NodeID, memory, disk per node
```

## Provision Worker Nodes

`hc admin swarm worker-join-info` prints `<manager-address> <join-token>`.
Run this once per worker:
```sh
./scripts/bootstrap.sh --provision-swarm-new-node \
    $(hc admin swarm worker-join-info)
```
Add each worker to `swarm` in `secrets/cli.json` with `"manager": false`,
then check that every node is `Ready`:
```sh
hc admin swarm list-nodes
```

To remove an extra node, delete it, prune it from the swarm, and remove its
entry from `secrets/cli.json`:
```sh
./scripts/bootstrap.sh --list-swarm-nodes
./scripts/bootstrap.sh --delete-swarm-node <provision_id>
hc admin swarm prune-nodes
```

## Set Up Proxmox Hosts

Sandboxes run as VMs on self-hosted Proxmox VE hosts
(`CLOUD_INIT_SPEC_PROVIDER_VPS=selfhost`). Install Proxmox VE on each server
first.

Set up networking, storage, and the sandbox API token. For example, for
`1.2.3.5`:
```sh
./scripts/pve_setup.sh 1.2.3.5
```
The sandbox storage uses the LVM volume group `SANDBOX_VG` (default `vg0`).
If your server's volume group has another name, set it, e.g.
`SANDBOX_VG=pve ./scripts/pve_setup.sh 1.2.3.5`.

Add the host to `pve` in `secrets/cli.json`:
```json
{
  "ip": "1.2.3.5",
  "ssh_key": "secrets/provision/id_ed25519",
  "ssh_usr": "root",
  "web_port": 8006,
  "web_pass": "changeme!"
}
```

Pick the Debian base image (saved as `pve_base_image` in `secrets/cli.json`),
then build the VM template on every host:
```sh
hc admin pve --base-images
hc admin deploy --pve-image
```

Check the hosts and their web UI:
```sh
hc admin pve --proxmox
```

Optionally, test a hello-world VM:
```sh
uv run --with requests --with proxmoxer -- \
    scripts/pve_test.py \
    --pve-ip 1.2.3.5 \
    --assign-ip 10.20.0.65/24 \
    --cloud-init app/rq_provision/cloud-init/selfhost-debian-trixie.hello.yml
```

`hc admin swarm post-updates` opens the Proxmox firewall to all swarm nodes,
because `rq_worker` can run on any node. For testing, whitelisting wrong swarm IPs simulates a
full Proxmox host and tests deletion of failed provisions.

## (Old cluster) Back Up the CA and Fence the Old Cluster

Back up the old Step CA. This writes `~/step-ca_<timestamp>.tar.gz`:
```sh
./scripts/ca_bkup.sh <old-manager-ip>
```

For Blue/Green, validate the new release in isolation first, with a test
database and a test CA.

Then fence the old cluster: put it in maintenance mode and stop its
database-writing services. Only one cluster may write to the production
database.

## Connect the Database

Connect the database server to the manager over WireGuard:
```sh
hc admin wg-connect db-swarm
```
This peers `db_1-wireguard_client-1` with `g-wireguard-server-1` and prints
`wg show` for both. Check that the manager peer has a recent
`latest handshake` and non-zero `received`. If not, `udp:51820` is blocked
in the cloud firewall.

## Restore the Step CA

For a brand-new deployment, skip this step; `step_ca` creates a new CA.

With a CA backup (from an old cluster or for disaster recovery), restore it
on the manager **before** the first stack deploy. The script refuses to run
once `swarm-1_step_data` exists:
```sh
./scripts/ca_restore.sh 1.2.3.4 ~/step-ca_<timestamp>.tar.gz
```

Check that the volume holds `certs`, `config`, and `secrets`:
```sh
ssh -i secrets/provision/id_ed25519 sandbox@1.2.3.4 \
    'sudo ls $(sudo docker volume inspect -f "{{.Mountpoint}}" swarm-1_step_data)'
```

## Upload Secrets and Update Nodes

```sh
hc admin swarm post-updates
```
This command:
* opens the Proxmox firewall to all swarm nodes;
* saves each Proxmox host's CA and API token into `secrets/provision/pve/`;
* uploads secrets to all swarm nodes and the db node;
* updates the checkout on all swarm nodes;
* applies the swarm host firewall;
* restarts services that use bind mounts.

## Label Nodes

The manager already has `control=true`. Pick one node for `model_oauth`, then
check both labels:
```sh
hc admin swarm list-nodes
hc admin swarm label-node <node-id-or-hostname> model_oauth=1
hc admin swarm list-nodes
```

## Deploy the Stack

```sh
hc admin deploy --stack --recover-sandbox-proxies
```
`--stack` waits until all services converge. Then `--recover-sandbox-proxies`
recreates each sandbox's gateway route from the database and prints
`Restored: <host>` per sandbox.

Check the services:
```sh
hc admin swarm list-stack
hc admin swarm print-service swarm-1_rq_api
```

If a service does not converge, read its task errors and logs on the manager:
```sh
ssh -i secrets/provision/id_ed25519 sandbox@1.2.3.4 \
    'sudo docker service ps --no-trunc swarm-1_rq_api;
     sudo docker service logs --tail 30 swarm-1_rq_api'
```

Common errors:
* `error from registry: unauthorized`: the manager has no registry login
  (`/root/.docker/config.json` is missing).
* `connection to server at "10.0.1.2", port 5432 failed`: the database
  tunnel is down.

## Validate and Switch DNS

Point your browser host at the new manager, then check login and a sandbox:
```sh
sudo ./scripts/update_local_hosts.sh 1.2.3.4 <domain> <sandbox-host>
```

Then point the Cloudflare A records to the manager IP.

Public DNS is not needed for the services to converge. They reach each other
over the swarm overlay network, and `acme` verifies certificates through
Cloudflare DNS TXT records.

**(Old cluster)** When the new cluster is stable, retire the old one.

## Set Up Models

Skip this step if the production database already has the admin models.
See [ModelPool.md](ModelPool.md) for details.

Log in to the CPA management pages with `GATEWAY_ADMIN_KEY`:
* `https://model-oauth-1.example.com/management.html`: replace the `unset`
  API key, then log in to each OAuth account.
* `https://model-pool.example.com/management.html`: add the upstream
  providers, including `http://model_oauth_1:8317` with that key.

Then log your browser in as the admin (UID `1`):
```sh
hc admin jwt --uid 1
```
In the console, add each model under its provider. Within 10 seconds,
`service_discovery` reads the admin's models (`"Models" WHERE user_uid = 1`)
and updates the gateway's model allowlist.
