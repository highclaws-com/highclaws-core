# Bootstrap

To replace an old cluster or restore from backups, follow
[ServiceContinuity.md](ServiceContinuity.md) alongside this guide.

## Prepare Third-Party Services

Production needs all of these. Their keys go into `secrets/`.

* **Cloud VMs** for swarm nodes. Given a Google Cloud free trial as an
  example, it provides the service account key at
  `secrets/provision/gce_service_account.json`; see
  [GoogleCloudFreeTrial.md](GoogleCloudFreeTrial.md).
* **Proxmox VE servers** for sandboxes. Given Hetzner as an example, see
  [HetznerBareMetal.md](HetznerBareMetal.md).
* **DNS provider** for the domain, certificates, and the maintenance notice,
  including the DNS records of the services below. Given Cloudflare as an
  example, see [Cloudflare.md](Cloudflare.md).
* **Resend** sends login codes. Verify the domain `EMAIL_DOMAIN` and set
  the API key as `EMAIL_SMTP_KEY`.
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

You need at least one SSH key pair, at `secrets/provision/id_rsa`.
Provisioning injects its public key into new swarm nodes and sandbox VMs.
Generate it without a passphrase, because scripts and provisioning use it
non-interactively:
```sh
ssh-keygen -t rsa -b 3072 -N "" -f secrets/provision/id_rsa
```

The same key pair can also serve the Proxmox hosts (`./scripts/pve_setup.sh`
copies it there) and the database server (add the public key to its
`~/.ssh/authorized_keys` by hand). To use other keys, set them per host with
`ssh_key` in `secrets/cli.json`.

## Prepare the Local Control Environment

Build and link the `hc` CLI, which later steps use. After a code change,
`npm run build` updates the linked `hc`:
```sh
(cd cli && npm ci && npm run build && sudo npm link)
```

The local test swarm provisions the swarm nodes:
```sh
./scripts/bootstrap.sh setup
```

## Publish Images and CDN Assets

The CI pipeline publishes the service images and the UI assets on the CDN,
and deploys the notice Worker. Swarm nodes pull those images, and the UI loads
its assets from the CDN. Trigger the pipeline by pushing to `deploy`, then
wait for it to finish. Given GitHub Actions as an example, watch the runs on
the repository's Actions page:
```sh
git push origin master:deploy
```

To publish without CI, run the same script locally. It publishes from the
local `deploy` branch, so move that branch first. For example, to publish the
`ui_console` image and CDN assets, and the `ui_event` image:
```sh
git branch -f deploy HEAD
./scripts/deploy_prepare.sh --images --cdn ui_console
./scripts/deploy_prepare.sh --images --sandbox ui_event
```

## Set Up the Database Server

The production database is a singleton for data consistency, so it runs
outside the swarm on its own server. Given a free-tier GCE node as an
example, set it up following [db_client.yml](../db_client.yml), then list the
server under `db` in `secrets/cli.json`.

## Open the Cloud Firewall

Swarm nodes need `udp:51820` (WireGuard) and `tcp:80`/`tcp:443` (gateway).
Given GCE as an example, the rules are created once per project and apply to
all future nodes:
```sh
./scripts/gce_firewall_apply_allow_rules.sh
```
The script ends by listing the firewall rules; check that the new rules are
there.

## Provision the Manager Node

```sh
./scripts/bootstrap.sh --provision-swarm-1st-node
```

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
  "ssh_key": "secrets/provision/id_rsa",
  "ssh_usr": "sandbox",
  "src_path": "/opt/sandbox",
  "manager": true
}
```

This first node is the control node: it has the label `control=true`, which
runs the singleton services. Keep that label on this one node only.

Check that SSH works and the node is in the swarm:
```sh
hc admin swarm                  # nodes in secrets/cli.json
hc admin swarm fetch-node-info  # swarm NodeID, memory, disk per node
```

## Provision Worker Nodes

Workers let the stateless swarm services scale out. They are optional with a
high-end manager node.

Swarm nodes default to a medium size. Given the Google Cloud free trial as an
example, three default nodes (one manager and two workers) use up its credit
in about three months.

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

Sandboxes run as VMs on self-hosted Proxmox VE hosts. Install Proxmox VE on
each server first, then prepare it for sandboxes. For example, for `1.2.3.5`:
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
  "ssh_key": "secrets/provision/id_rsa",
  "ssh_usr": "root",
  "web_port": 8006,
  "web_pass": "changeme!"
}
```

Pick the base image (saved as `pve_base_image` in `secrets/cli.json`),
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

## Connect the Database

> [!WARNING]
> If an old cluster still uses this database, fence it first. Only one cluster
> may write to the production database. See
> [ServiceContinuity.md](ServiceContinuity.md).

Connect the database server to the manager over WireGuard:
```sh
hc admin wg-connect db-swarm
```
It prints `wg show` for both sides. Check that the manager peer has a recent
`latest handshake` and non-zero `received`. If not, `udp:51820` is blocked
in the cloud firewall.

## Upload Secrets and Update Nodes

Upload secrets, update the checkout, and apply the firewalls on all nodes.
This also opens each Proxmox host to all swarm nodes, because provisioning can
run on any node:
```sh
hc admin swarm post-updates
```

## Deploy the Stack

`billing` and `connectors` read `secrets/models/`, which is not in git.
Create it before the first deploy, from the models.dev data alone:
```sh
mkdir -p secrets/models
echo '{}' > secrets/models/<MODEL_POOL_PROVIDER>.json
echo '{"_": {"input_price": 0.14, "output_price": 0.28}}' > secrets/models/pricing.json
MODEL_TOKENS_MONTHLY_USD=20 python3 scripts/update_models.py \
    --selfhost-model-alias secrets/models/<MODEL_POOL_PROVIDER>.json
hc admin deploy --secrets
```
In-plan models fill these in later; see [Offer In-Plan
Models](#offer-in-plan-models-optional).

> [!WARNING]
> If sandboxes from an old cluster still exist, restore its Step CA before the
> first stack deploy. Otherwise the first deploy creates a new CA, and those
> sandboxes reject it. See [ServiceContinuity.md](ServiceContinuity.md).

```sh
hc admin deploy --stack --recover-sandbox-proxies
```
`--stack` waits until all services converge. Then `--recover-sandbox-proxies`
recreates each sandbox's gateway route from the database.

Check the services, e.g. `swarm-1_rq_api`:
```sh
hc admin swarm list-stack
hc admin swarm print-service swarm-1_rq_api
```

If a service does not converge, read its task errors and logs on the manager,
e.g. for `swarm-1_rq_api`:
```sh
ssh -i secrets/provision/id_rsa sandbox@1.2.3.4 \
    'sudo docker service ps --no-trunc swarm-1_rq_api;
     sudo docker service logs --tail 30 swarm-1_rq_api'
```

## Point DNS to the Swarm

Point all the domain's DNS A records to the control node's IP (the first
node), which is the most stable.

Optionally, also point `model-pool` to the worker IPs. Every node runs the
gateway, so this spreads the traffic and egress bandwidth across nodes. DNS
does not check node health, so remove a node's records before taking it down.

## Offer In-Plan Models (Optional)

In-plan models are the models included in your users' plans, paid from the
plan's model credits. Skip this if you offer none; users can still bring
their own model providers.

In-plan models run in two services. Both have a management page; log in with
`GATEWAY_ADMIN_KEY`:
* `model-pool` is the pool that sandboxes call. It runs on every node and
  holds provider API keys.
* `model-oauth-1` (optional) holds OAuth logins (subscription accounts). It
  runs as a single copy, because each copy refreshes OAuth tokens on its own
  and several copies would end up with conflicting tokens. `model-pool`
  forwards OAuth models to it.

`model-oauth-1` starts with `secrets/model_oauth_entrypoint.sh`, copied from
`templates/`. Add any setup commands there, e.g. `magpie plugin add <package>`.
It runs only if you pick a node for it:
```sh
hc admin deploy --secrets
hc admin swarm label-node <node-id-or-hostname> model_oauth=1
```

Then at `https://model-oauth-1.example.com/`, set an API key for `model-pool` and
log in to each OAuth account.

At `https://model-pool.example.com/management.html`, add your provider API
keys. To serve the OAuth models, also add a provider with the base URL
`http://model_oauth_1:3430` and the key you just set.
Apply the [routing and cooling setup](ModelPool.md) in its management page.

`model-pool` runs one copy per node, and the gateway uses consistent hashing
on the `Authorization` header to send each key's requests to a fixed copy.
The management page's own requests go through the same hashing, so they land
on one fixed copy too. Your changes reach only that copy, and other copies
load settings only at startup. Every time you change the configuration,
restart all copies to sync them. Otherwise each user gets whatever settings
their own copy has, so different users see different configurations:
```sh
ssh -i secrets/provision/id_rsa sandbox@1.2.3.4 \
    'sudo docker service update --force swarm-1_model_pool'
```

For the same reason, the page's usage numbers count only its own copy. To
see the usage of all copies, and confirm that they are in sync:
```sh
hc admin models monitor-pool-replicas
```

Finally, publish the in-plan models to your users. Users see the models that
the admin user (UID `1`) has added, and the pool accepts only those models.
To open the console as the admin:
```sh
hc admin jwt --uid 1
```
Then, on the AI Models page, add each in-plan model you offer, with the
platform's own pool (`MODEL_POOL_PROVIDER`) as the provider. Users never see
the Token field of these models, so put the [models.dev](https://models.dev)
model it is priced as there instead, e.g. `openai/gpt-4o`. To find those
IDs by part of the model name:
```sh
hc admin models find-model-providers hy4
```

Then pull the prices of those models:
```sh
hc admin models fetch-shared-models
```
It writes the models to `secrets/models/<MODEL_POOL_PROVIDER>.json` and runs
`scripts/update_models.py`, which updates `secrets/models/pricing.json`
and `secrets/models/context.json`. Then upload them to the swarm
nodes and restart the services that read them:
```sh
hc admin deploy --model-listing
```
Run both again whenever you add or change an in-plan model. These files are
not in git, so no image is rebuilt.

See [ModelPool.md](ModelPool.md) for details.
