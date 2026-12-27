# Localhost Provisioning Integration Test

The entire workflow below is automated by `./scripts/bootstrap.sh`.
Always use `./scripts/bootstrap.sh` and its command-line flags rather than
running individual compose, swarm, or umount commands manually:

- `./scripts/bootstrap.sh` or `--help`: prints help without starting setup.
- `./scripts/bootstrap.sh setup`: builds and deploys/updates the
  central stack and initializes local auth and the mocked test subscription.
  The options below can be combined, e.g. `setup --billing-test --cdn-test`:
  - `--billing-test`: removes any mocked subscription so the test user can buy
    a plan through Stripe sandbox checkout, and forwards Stripe webhooks to
    local billing (see `docs/ManualTest.md`).
  - `--cdn-test`: pushes `HEAD:test` to publish CDN assets and sets up the
    central stack with CDN-backed UIs.
- `./scripts/bootstrap.sh --provision-local-sandbox`: provisions a test sandbox.
- `./scripts/bootstrap.sh --reset-local-sandbox`: tears down existing sandboxes
  and resets provision records.
- `./scripts/bootstrap.sh --reset-local-sandbox-quota`: resets the test plan
  and trial usage.
- `./scripts/bootstrap.sh --set-local-trial-remaining [SECONDS]`: sets the test
  user's remaining trial time, e.g. `--set-local-trial-remaining 30` -> 30
  seconds left.
- `./scripts/bootstrap.sh --reset-all`: nukes all containers, volumes, networks, and mounts.
- `./scripts/bootstrap.sh --prebuild-local-sandbox`: pulls and builds sandbox images.
- `./scripts/bootstrap.sh --provision-swarm-1st-node`: creates the first manager
  of a new swarm with the manager address and join token temporarily cleared.
- `./scripts/bootstrap.sh --provision-swarm-new-node <manager-address> <join-token>`:
  joins an existing swarm using the supplied address and token, injected into
  the temporary `config.env`.
- `./scripts/bootstrap.sh --delete-swarm-node <provision_id>`: queues deletion
  of the swarm node and its associated resources as user `0`.
- `./scripts/bootstrap.sh --list-swarm-nodes`: lists provisions owned by user `0`.

Both swarm provisioning commands temporarily set `config.env`
to the running local gateway's WireGuard ID plus one, refresh the worker,
and provision a remote swarm node. They wait for the VPS job to finish,
then restore the original settings and refresh the worker again on exit.
For the first manager, connect the backend peers after provisioning, following
the README's remote swarm bootstrap instructions. Repeated invocations use the
same ID while the local gateway's ID stays unchanged.

If port conflicts occur (e.g. `Bind for 0.0.0.0:8000 failed`), kill the conflicting
processes holding the ports using `sudo fuser -k <port>/tcp`.

## Local UI Assets

`swarm_service.localhost.yml` builds the UIs with local asset paths.
Local setup does not require a GitHub push or CDN publication.

To test CDN publication and CDN-backed UIs, run
`./scripts/bootstrap.sh setup --cdn-test` instead. It builds the UIs with
the CDN URLs from `swarm_service.yml`. Wait for the GitHub CDN publication
workflow to finish before checking the pages.

## Configure The Host

Label the local Swarm manager as the control node:

```bash
docker node update --label-add control=true \
  "$(sudo docker info --format '{{.Swarm.NodeID}}')"
```

Load local configuration:

```bash
source ./config.local.env
```

Create the simulated local internet: the overlay network both gateways join:

```bash
docker network create --driver overlay --attachable \
    localhost_simulated_internet
```

## Start The WireGuard Proxy Server

Start the WireGuard server and proxy network:

```bash
docker compose -f sandbox_server.yml -p g \
  up -d wireguard-server proxy
```

## Start The Local Database

Start PostgreSQL and its WireGuard client:

```bash
WG_CLIENT_IP=10.8.0.1 \
docker compose -f db_client.yml -p db_1 \
  up -d --remove-orphans
```

Connect the database client to the local WireGuard gateway:

```bash
./app/wg_customized/connect.sh \
  "$USER" "$HOSTNAME" \
  g-wireguard-server-1 \
  db_1-wireguard_client-1
```

## Start Local S3

Start SeaweedFS and its WireGuard client:

```bash
SEAWEED_HOST0="$HOSTNAME" WG_CLIENT_IP=10.8.0.2 \
docker compose -f s3_client.yml -p s3_2 \
  up -d --remove-orphans
```

Connect the S3 client to the local WireGuard gateway:

```bash
./app/wg_customized/connect.sh \
  "$USER" "$HOSTNAME" \
  g-wireguard-server-1 \
  s3_2-wireguard_client-1
```

Configure SeaweedFS S3 credentials:

```bash
docker exec -i s3_2-seaweed_filer-1 \
  weed shell -master=seaweed_master:9333 <<'EOF'
s3.configure -access_key any -secret_key any -user admin -actions Admin,Read,Write -apply
EOF
```

## Select Local Providers

Provider selection is configured in `config.local.env`.

Set the local S3 endpoint in `secrets/provision/s3.ini`:

```ini
[local]
s3_access_key=any
s3_secret_key=any
s3_endpoint_url=http://<LOCALHOST_PUBLIC_IP>:8333
```

## Prepare Sandbox Images

Authenticate to GHCR:

```bash
echo "$GITHUB_PAT" |
  docker login ghcr.io -u "$DOCKER_USER_NAME" --password-stdin
```

Pull runtime images without local build contexts:

```bash
docker compose -f sandbox_server.yml \
  pull --ignore-buildable
```

This prepares services without a local `build:` definition, such as PostgreSQL,
Redis, etcd, Collabora, JuiceFS, WireGuard, and autoheal.

Build sandbox services from the current checkout:

```bash
docker compose -f sandbox_server.yml build
```

This builds services with a local `build:` definition, including uncommitted
source changes from the current checkout.

Run both commands when setting up a new host. For later test runs, rerun the
build command after changing sandbox source code. Rerun
`pull --ignore-buildable` only when runtime image tags change or an image is
missing locally.

The localhost provision task starts the sandbox with `--no-build --pull never`,
so it only uses images prepared by these host-side commands.

By default, the sandbox gateway also publishes HTTPS on host port `10443` for
direct debugging. Set `LOCALHOST_HTTPS_PORT` before deploying the central stack
to override it. Normal requests through the central gateway use the sandbox
container's port `443` and do not depend on this host port.

> [!WARNING]
> Only one localhost sandbox can run per host, even with a multi-unit plan:
> every sandbox publishes the same host ports, e.g. `10443`, so a second
> sandbox's `docker compose up` fails and the console shows "Server capacity
> is temporarily unavailable".

## Build And Deploy The Central Swarm

Build the central services with localhost overrides:

```bash
docker compose \
  -f swarm_service.yml \
  -f swarm_service.localhost.yml \
  build
```

Deploy the central stack:

```bash
docker stack deploy \
  --prune \
  --compose-file swarm_service.yml \
  --compose-file swarm_service.localhost.yml \
  swarm-1 \
  --resolve-image never
```

## Initialize Local Auth

Initialize the auth schema and local users:

```bash
docker exec \
  "$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_auth')" \
  node database.js --reset

docker exec \
  "$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_auth')" \
  node database.js --change-email 'no_password_user@no_password_user.local' 'test@test.local'

docker exec \
  "$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_auth')" \
  node database.js --bind-or-change-password 'test@test.local' 'test'
```

## Add A Mock Subscription

Give `uid=2` one local VPS unit:

```bash
docker exec \
  "$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_billing')" \
  python test.py \
  --uid 2 \
  --plan-name free_trial
```

Reset the four-hour trial window before another test run:

```bash
docker exec \
  "$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_billing')" \
  python test.py \
  --uid 2 \
  --reset-trial-usage
```

Delete stale provisioning records after interrupted or failed test runs:

```bash
docker exec \
  "$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_billing')" \
  python test.py \
  --uid 2 \
  --reset-provisions
```

Run the reset commands separately; the options are mutually exclusive.

## Submit A Provision Request

Enqueue the full bucket, localhost VPS, and proxy chain:

```bash
node_id=$(docker exec \
  "$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_rq_api')" \
  curl -sS \
  -H 'X-User-Uid: 2' \
  -H 'Content-Type: application/json' \
  -X POST \
  'http://localhost:8000/api/v1/job/sandbox_low_tier1/local-test' \
  -d '{}' | tee /dev/stderr | jq -r '.node_id')
```

## Inspect Provisioning

Inspect worker output:

```bash
docker service logs --follow swarm-1_rq_worker
```

## Verify The Result

Check the authenticated `/mgr` route through the central gateway:

```bash
gateway=$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_gateway')
token=$(docker exec "$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_rq_api')" \
    curl -sS -H 'X-User-Uid: 1' 'http://localhost:8000/internal/jwt/2' | jq -r '.token')

docker exec "$gateway" curl -sS \
  -b "JWT_Token=$token" \
  -H "Host: ${node_id}.${GATEWAY_DOMAIN}" \
  http://localhost/mgr/api/v1/ready
```

## Web UI

After provisioning, run this on the machine where the browser runs:

```bash
sudo ./scripts/update_local_hosts.sh \
  "$LOCALHOST_PUBLIC_IP" \
  "$GATEWAY_DOMAIN" "$STEPCA_CA_SNI" "${node_id}.${GATEWAY_DOMAIN}"
```

If the browser runs on a different host, run the script there from a checkout
of this repository and set `LOCALHOST_PUBLIC_IP` to the Docker host's LAN IP.
The `/etc/hosts` entry created on the Docker host is not visible to another
machine.

Open the console and sandbox URLs, and trust the local Step CA certificate.

## Run an Updated Test

Stop the previous sandbox to free the fixed localhost ports, then reset its
database records. This keeps `mnt/$node_id/` intact.

```bash
docker compose \
  -p "$node_id" \
  -f sandbox_server.yml \
  -f sandbox_server.localhost.yml \
  --env-file "mnt/$node_id/.env" \
  down

sudo umount "mnt/$node_id"/jfs*
sudo rm -rf "mnt/$node_id"

docker exec \
  "$(docker ps -q --filter 'label=com.docker.swarm.service.name=swarm-1_billing')" \
  python test.py \
  --uid 2 \
  --reset-provisions

git push -f origin HEAD:test
curl -sf "https://assets.highclaws.com/cdn-ui-landing/sha-$(git rev-parse --short=12 HEAD)/"

source ./config.local.env

docker compose -f sandbox_server.yml build

docker compose \
  -f swarm_service.yml \
  -f swarm_service.localhost.yml \
  build

docker stack deploy \
  --prune \
  --compose-file swarm_service.yml \
  --compose-file swarm_service.localhost.yml \
  swarm-1 \
  --resolve-image never
```

Run **Submit A Provision Request** again. The next sandbox uses a new
`mnt/<node_id>/` directory.

## Tear Down The Sandbox

```bash
docker stack rm swarm-1
docker stop $(docker ps -q)
docker rm -f $(docker ps -aq)
docker container prune -f
docker volume rm $(docker volume ls -q)
docker network prune -f
sudo umount ./mnt/*/jfs*
sudo rm -rf ./mnt
```
