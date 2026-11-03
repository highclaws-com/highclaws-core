# Bootstrap

How to bootstrap the central swarm on GCE from nothing, in order.
If an old cluster exists, insert the steps marked **(Old cluster)**;
they follow the Blue/Green flow in
[ServiceContinuity.md, Section 3](ServiceContinuity.md#3-service-replacement-flow).

## 0. Prerequisites

Complete the shared setup in [README.md](../README.md#setup)
(submodules and `./secrets`).

* The GCE service account key is at
  `secrets/provision/gce_service_account.json`.
* The production database node runs `db_client.yml` and is listed under
  `db` in `secrets/cli.json`.

On Cloudflare Domain -> Get your API token:
- add Zone.DNS Edit permission
- add Account.Workers-Scripts Edit permission
- add Zone.Workers-Routes Edit permission
- select Account and Zone Resources to the right account and domain
- set `CF_*` variables in `./secrets/config.env`
- Go to domain Security -> Settings -> Disable Block AI bots (Blocks AI Bots scope: Do not block (off))

On Github core repository, go to `Repo settings` -> `Secrets and variables` -> `Actions`.
In `Repository secrets`, add
- `CDN_REPO_TOKEN` (a fine-grained PAT token, see `./docs/CDN.md`)
- `CONFIG_ENV` (essentially `./secrets/config.env`)

Start the local test swarm. Its `swarm-1_rq_worker` provisions the GCE nodes:
```sh
./scripts/bootstrap.sh setup
```

Put the code to deploy on `deploy`, and wait for the `publish-images`
workflow to finish. Swarm nodes check out `deploy` and pull its images:
```sh
git push origin master:deploy
```

## 1. Open the GCE Firewall

Swarm nodes need `udp:51820` (WireGuard) and `tcp:80`/`tcp:443` (gateway).
This creates the rules once per GCP project; they apply to all future nodes:
```sh
./scripts/gce_firewall_apply_allow_rules.sh
```
It ends by listing the project's firewall rules; check for `allow-wireguard`,
`default-allow-http`, and `default-allow-https`.

## 2. Provision the Manager Node

```sh
./scripts/bootstrap.sh --provision-swarm-1st-node
```
Cloud-init runs `docker swarm init`, labels the node `control=true`,
starts the WireGuard server, and logs in to the image registry.

If provisioning fails or times out, read the local provisioning worker's
error (e.g., a missing GCE permission):
```sh
docker service logs --tail 60 swarm-1_rq_worker
```

Find its public IP:
```sh
./scripts/bootstrap.sh --list-swarm-nodes
```

Add it to `swarm` in `secrets/cli.json`, e.g. for `1.2.3.4`:
```json
{
  "ip": "1.2.3.4",
  "ssh_key": "secrets/provision/id_ed25519",
  "ssh_usr": "sandbox",
  "src_path": "/opt/sandbox",
  "manager": true
}
```

Check that SSH works and the node joined the swarm:
```sh
hc admin swarm                  # nodes in secrets/cli.json
hc admin swarm fetch-node-info  # swarm NodeID, memory, disk per node
```

## 3. Provision Worker Nodes

`hc admin swarm worker-join-info` prints `<manager-address> <join-token>`:
```sh
./scripts/bootstrap.sh --provision-swarm-new-node \
    $(hc admin swarm worker-join-info)
```
Repeat per worker, and add each to `swarm` in `secrets/cli.json` with
`"manager": false`. Check that every node is `Ready`:
```sh
hc admin swarm list-nodes
```

To remove an extra node:
```sh
./scripts/bootstrap.sh --list-swarm-nodes
./scripts/bootstrap.sh --delete-swarm-node <provision_id>
hc admin swarm prune-nodes
```
Then remove its entry from `secrets/cli.json`.

## 4. (Old cluster) Back Up the CA and Fence the Old Cluster

* Back up the old Step CA; this writes `~/step-ca_<timestamp>.tar.gz`:
  ```sh
  ./scripts/ca_bkup.sh <old-manager-ip>
  ```
* For Blue/Green, validate the new release in isolation first
  (ServiceContinuity.md, Section 3, step 1).
* Fence the old cluster before the next step: put it in maintenance mode and
  stop its database-writing services. Only one cluster may write to the
  production database (ServiceContinuity.md, Section 2).

## 5. Connect the Database

```sh
hc admin wg-connect db-swarm
```
It peers `db_1-wireguard_client-1` with `g-wireguard-server-1` on the
manager and prints `wg show` for both. Check that the manager peer shows a
recent `latest handshake` and non-zero `received`. If it does not, the
manager's `udp:51820` is blocked (see step 1).

## 6. Restore the Step CA

Skip this for a brand-new deployment: `step_ca` then creates a new CA.
With a backup (from an old cluster or disaster recovery), restore it on the
manager **before** the first stack deploy. It refuses to run once
`swarm-1_step_data` exists:
```sh
./scripts/ca_restore.sh 1.2.3.4 ~/step-ca_<timestamp>.tar.gz
```
Check that the volume holds `certs`, `config`, and `secrets`:
```sh
ssh -i secrets/provision/id_ed25519 sandbox@1.2.3.4 \
    'sudo ls $(sudo docker volume inspect -f "{{.Mountpoint}}" swarm-1_step_data)'
```

## 7. Upload Secrets, Checkout, and Firewall

```sh
hc admin swarm post-updates
```
This uploads secrets to all swarm nodes and the db node, updates the
checkout, applies the host firewall, and restarts bind-mount services.

## 8. Label Nodes

The manager already has `control=true`. Pick a node for `model_oauth`:
```sh
hc admin swarm list-nodes
hc admin swarm label-node <node-id-or-hostname> model_oauth=1
hc admin swarm list-nodes   # check both labels
```

## 9. Deploy the Stack and Restore Sandbox Routes

```sh
hc admin deploy --stack --recover-sandbox-proxies
```
`--stack` waits until all services converge. Then
`--recover-sandbox-proxies` recreates each sandbox's gateway route from the
database and prints `Restored: <host>` per sandbox.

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
* `error from registry: unauthorized`: the manager has no registry login
  (`/root/.docker/config.json` is missing).
* `connection to server at "10.0.1.2", port 5432 failed`: the database
  tunnel is down (see step 5).

## 10. Validate and Switch DNS

Point your browser host at the new manager, then check login and a sandbox:
```sh
sudo ./scripts/update_local_hosts.sh 1.2.3.4 <domain> <sandbox-host>
```

Then point the Cloudflare A records to the manager IP.
Services do not need public DNS to converge: they reach each other over the
swarm overlay network, and `acme` verifies certificates through Cloudflare
DNS TXT records.

**(Old cluster)** When the new cluster is stable, retire the old one
(ServiceContinuity.md, Section 3, step 7).
