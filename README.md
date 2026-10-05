## Setup
```sh
git config --global url."https://GITHUB_USER:GITHUB_PAT@github.com/".insteadOf "git@github.com:"
git submodule update --init --recursive
```

Copy and fill in `./secrets` from `./templates`.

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

## Tips
Allow git-grep to search submodules:
```sh
git config --global submodule.recurse true
git grep estimate_R2_cost_cents
```

Some commonly-used docker tricks and oneliners:
```sh
# nice print containers
docker ps --format 'table {{.ID}} \t {{.Names}} \t {{.Status}}'
```

Print docker container resource usage.
```sh
docker stats --no-stream
```

Swarm cluster inspection:
```sh
# to print where is a service replicas placed on swarm nodes:
docker service ps <service_name>
# to print specific node on every container assigned to it:
docker node ls
docker node ps <node_name_or_id>
# to have a bird's-eye view:
docker stack ps <stack_name>
# sproof request to specifi gateway (bypass DNS and keeping domain SNI):
curl -v --resolve $GATEWAY_DOMAIN:443:<gateway_ip> https://$GATEWAY_DOMAIN
# trigger round-robin among replicas after scaled up
curl -Z -s "https://$GATEWAY_DOMAIN/test_route_protect?[1-10]" | grep Hostname
```

For building and updating services:
```sh
# rebuild
docker compose -f my_compose.yml build
# docker-compose way to build, start, or update container(s)
docker compose -f my_compose.yml -p my_project up --build
docker compose -f my_compose.yml -p my_project up --force-recreate my_container --no-deps
# docker-swarm way to update a service
docker service update --force my_project_my_container
```

For debugging, it is useful to convert an existing declaration into a noop service:
```yml
entrypoint: ["tail", "-f", "/dev/null"]
```

And for logging:
```sh
# service logs (add `--since` to rule out old logs from dead containers)
docker service logs -f --since 1m my_project_my_container
# inspect an immediately crashed service
docker service ps my_project_my_container --no-trunc
# alternative, container level logs:
docker logs -ft $(docker ps -q --filter "name=gateway")
```

When adding or renaming a build-time variable, check whether to update:
- project top-level yaml files
- `templates/config.env`, `config.env`, and the GitHub `CONFIG_ENV` secret;
- every workflow that runs `npm run build` directly, such as
  `publish-jsdelivr.yml`;

For `.github/workflows/publish-images.yml`, this workflow decides which
Docker images are rebuilt on a push.

## Client Services (Storage Providers)
Before hosting a client service, double check if an existing one is running.
All client services will share a host disk mount point at `./mnt`.

To nuke an existing host, assuming all running containers are targeted:
```sh
docker stack rm swarm-1
docker stop $(docker ps -q)
docker rm -f $(docker ps -aq)
docker container prune -f
docker volume rm $(docker volume ls -q)
docker network prune -f
docker image prune -f
sudo rm -rf ./mnt
# more completely:
docker swarm leave --force
sudo systemctl restart docker
# much more completely:
docker system prune -a --volumes -f
```

To drop all tables on PostgreSQL:
```sh
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
```

### Database
GCE free-tier instances have limited memory and background resources. Disable
nonessential Google agents, automatic updates, and local mail services:
```sh
sudo systemctl disable --now \
    google-cloud-ops-agent.service \
    google-osconfig-agent.service \
    unattended-upgrades.service \
    exim4.service \
    apt-daily.timer \
    apt-daily-upgrade.timer \
    exim4-base.timer
```

Add 2 GiB of persistent swap to reduce the risk of the instance becoming
unresponsive under memory pressure:
```sh
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
printf '%s\n' '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

To start a PostgreSQL database with WireGuard address `10.8.0.1`:
```sh
WG_CLIENT_IP=10.8.0.1 docker compose -f db_client.yml -p db_1 up --remove-orphans
```

```sh
docker exec $(docker ps -qf "name=wireguard_client") ip addr # check WG IP
docker exec $(docker ps -qf "name=wireguard_client") wg show # check WG stats
```

To test the pooled DB endpoint locally:
```sh
docker run --rm --network container:db_1-wireguard_client-1 \
    postgres:18 psql postgresql://$DB_USER:$DB_PASS@db:5432/backend_db -c "\dt"
```

Visit http://localhost:5433 for a `pgweb` WebUI.

### S3
Here is an example `.yml` to create a distributed S3 service, including vol8081, vol8082, volmeta in `./mnt`:
```sh
SEAWEED_HOST0=$HOSTNAME WG_CLIENT_IP=10.8.0.2 \
docker compose -f s3_client.yml -p s3_2 up --remove-orphans
```
where its WireGuard address is `10.8.0.2`.

Set the S3 credentials:
```sh
docker exec -i s3_2-seaweed_filer-1 weed shell -master=seaweed_master:9333 << EOF
    s3.configure -access_key any -secret_key any \
    -user admin -actions Admin,Read,Write -apply
EOF
```

Visit http://localhost:8888 for the SeaweedFS Filer WebUI.

Test local or remote S3:
```sh
export S3_ACCESS_KEY_ID=any
export S3_SECRET_ACCESS_KEY=any
export JFS_S3_ENDPOINT=http://${HOSTNAME}:8333
S3="docker run \
    -e AWS_DEFAULT_REGION=auto \
    -e AWS_ACCESS_KEY_ID=$S3_ACCESS_KEY_ID \
    -e AWS_SECRET_ACCESS_KEY=$S3_SECRET_ACCESS_KEY \
    -it amazon/aws-cli s3 \
    --endpoint-url $JFS_S3_ENDPOINT"

$S3 mb s3://test-bucket
$S3 cp --recursive /usr/lib s3://test-bucket
$S3 rm --recursive s3://test-bucket
$S3 rm s3://test-bucket/ --recursive --exclude "*" --include "user123-*"
$S3 rb s3://test-bucket
```

## Sandbox Services
Public service runs on a publicly hosted server.
The server requires docker swarm to be installed and to be labeled as the `control` node:
```sh
docker swarm init
```

### Proxy-only service
Create the g-namespace sandbox services (e.g., `g_proxy_net`) with only WireGuard proxy services:
```sh
WG_SERVER_ID=50_or_51 \
WG_DB_IP=10.8.0.1 \
docker compose -f sandbox_server.yml -p g up --build --remove-orphans \
wireguard-server proxy
```
where `WG_SERVER_ID` should be set 50 if you are bootstrapping for the first time.
However, if we are restarting a swarm proxy services, set this to 51.

On the client service side, manually establish WireGuard connections via:
```sh
./app/wg_customized/connect.sh USR HOST g-wireguard-server-1 db_1-wireguard_client-1
./app/wg_customized/connect.sh USR HOST g-wireguard-server-1 s3_2-wireguard_client-1
```
(HOST should be not be `localhost`, nor a hostname if both endpoints are at the same host)

Append command line arguments `"ssh -i ./secrets/provision/id_ed25519" "sudo docker"` if needed.

Back to the server side, check the `wg show` and connections:
```sh
docker exec $(docker ps -qf "name=wireguard-server") wg show
docker exec $(docker ps -qf "name=wireguard-server") ping -c 1 10.8.0.1 # DB
docker exec $(docker ps -qf "name=wireguard-server") ping -c 1 10.8.0.2 # S3
```

One can further test the actual S3 and DB ports:
```sh
docker exec $(docker ps -qf "name=wireguard-server") nc -zv 10.8.0.1 5432 # DB
docker exec $(docker ps -qf "name=wireguard-server") curl 10.8.0.2:8333   # S3
```

Since wireguard-server is not the endpoint where services actually use, testing
end-to-end DB connection usually requires testing their proxy container:
```sh
docker run --rm --network g_proxy_net postgres:18 psql \
    postgresql://$DB_USER:$DB_PASS@wireguard-server:5432/backend_db \
    -c "\dt"
```

### Full sandbox service
(Only for testing. Skip this section if running a bootstrap)

A sandbox service should be a namespaced combo of multiple containers: file browser,
web browser, agent CLI, and a search engine.
Creating standalone sandbox services is a great way to test them without relying on
necessary tokens or remote services. But prior to testing, you may need to:
* Open port 80 on sandbox gateway.
* Change the 2nd argument passed to `gateway` entrypoint to `barebone` to
  avoid relying on a remote CA.
* Manually comment out `jfs_mount` and any service "depends_on" it, if JFS is not connected
  to any S3 endpoint.
* Start the Swarm services and make `office.${GATEWAY_DOMAIN}` resolvable.
* User `localhost` and add a trailing slash when visiting `http://localhost/web-browser/`
  so that copy&paste would work (browsers consider localhost to be secure).

Many above configurations are extracted to `config.local.env` and can be sourced conveniently:
```sh
source config.local.env
```

> [!NOTE]
> When restarting the local sandbox test, refresh the environment using the following commands:
```sh
# (1): delete the buckets on http://localhost:8888, and
export DEBUG_MUMMY_METADATA_URL=""
# or optionally (2): testing sandbox recovery:
docker kill -s USR1 sandbox-51-sandbox_bkup-1 # trigger backup
export DEBUG_MUMMY_METADATA_URL=`docker run \
    -e AWS_DEFAULT_REGION=auto -e AWS_ACCESS_KEY_ID=any -e AWS_SECRET_ACCESS_KEY=any \
    --network sandbox-51_proxy_net \
    amazon/aws-cli \
    --endpoint-url http://$HOSTNAME:8333 \
    s3 presign s3://test-bucket/sandbox-51/mummy/metadata.json --expires-in 3600`
# note: we omitted the `-it` option to avoid outputing the trailing carriage return!

curl "$DEBUG_MUMMY_METADATA_URL" # test

# simulate a fresh sandbox
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID down
sudo umount ./mnt/*/jfs*
sudo rm -rf ./mnt/*/jfs*
```

Also, `web_browser` might fail to start if it encounters a stale Chromium lock file,
resulting in an `ECONNRESET` when trying to connect to port CDP. To fix this, you can
manually remove the lock file using:

`docker exec sandbox-51-web_browser-1 rm -f /home/neko/.config/chromium/SingletonLock`

Or simply remove the volume beforehand with `docker compose down -v`.

Be sure to establish establish WireGuard connections for accessing remote S3. For example:
```sh
export WG_SERVER_ID=51
export WG_S3_IP=10.8.0.2
source config.local.env
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID up \
    --build --remove-orphans wireguard-server proxy
```

```sh
sudo ./app/wg_customized/connect.sh \
    $USER $HOSTNAME \
    sandbox-51-wireguard-server-1 \
    s3_2-wireguard_client-1
```

Make sure the S3 is working end to end (because `wireguard-server` has an underscore, aws-cli
cannot simply look up IP from its hostname, instead, we pass in its container ID):
```sh
docker run \
    -e AWS_DEFAULT_REGION=auto -e AWS_ACCESS_KEY_ID=any -e AWS_SECRET_ACCESS_KEY=any \
    --network sandbox-51_proxy_net \
    -it amazon/aws-cli \
    --endpoint-url http://$(docker ps -q --filter "name=wireguard-server"):8333 \
    s3 ls
```

Create a `sandbox-51` using self-hosted S3:
```sh
export WG_SERVER_ID=51
export WG_S3_IP=10.8.0.2
source config.local.env
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID up \
    --build --remove-orphans
```

Create a `sandbox-52` using 3rd-party S3:
```sh
export WG_SERVER_ID=52
source sandbox.local.env
export AWS_ACCESS_KEY_ID=$S3_ACCESS_KEY_ID
export AWS_SECRET_ACCESS_KEY=$S3_SECRET_ACCESS_KEY
export JFS_S3_ENDPOINT=https://XXXXXX.r2.cloudflarestorage.com
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID up \
    --build --remove-orphans
```

## Swarm Services
When `g_proxy_net` is ready, we can start swarm services, e.g., `swarm-1`:
```sh
export ENABLE_ACME=false
docker compose -f swarm_service.yml build && \
docker stack deploy --prune --compose-file swarm_service.yml swarm-1 \
    --detach=false --resolve-image never
```

### Reset users in auth database
```sh
docker exec -it $(docker ps -q --filter "name=auth\.") node database.js --reset
docker exec -it $(docker ps -q --filter "name=auth\.") node database.js \
    --bind-or-change-password admin@admin.local "changeme!"
```

### Bootstrap the remote swarm
Because `config.env` will be the template source of the provisioning `.env`, ensure:
* `WG_SERVER_ID` should be changed to a different and a greater number than the
current one, i.e., `docker exec -it g-wireguard-server-1 sh -c 'echo
$WG_SERVER_ID'`.
* `WG_DB_IP` should be the same WireGuard IP of what you have assigned for the database node.

In case you need to add more swarm nodes as workers, the swarm advertise address and its token
can be found via `cat docker-swarm.log` or `docker swarm join-token worker` if token has expired.
And you need to further change `BOOTSTRAP_MASTER_AD_PRIVATE_ADDR` and `BOOTSTRAP_SWARM_TOKEN`.

> [!CAUTION]
> Updating `config.env` may change the host inode of the "file", not updating the bind-mounted
> `config.env` inside the container. So make sure you force rebuild and update the `rq_workers`.
> Double check whether environment variables are updated:
```sh
docker service scale swarm-1_rq_worker=1
docker compose -f swarm_service.yml build && \
docker service update --force swarm-1_rq_api && \
docker service update --force swarm-1_rq_worker && \
docker service update --force swarm-1_rq_billing_enforcer && \
docker service update --force swarm-1_rq_s3_cleanup

docker exec $(docker ps -q --filter "name=rq_worker" | head -1) cat /config.env | grep WG
```

Head to `http://localhost/auth-test/login` to perform a test login as `admin`.
Now, you should be able to visit `http://localhost/rq/` to exam provision jobs.
With this, post a job to bootstrap the remote swarm manager:
```sh
docker exec $(docker ps -q --filter "name=rq_api") \
    curl -H "X-User-Uid: 0" -X POST http://localhost:8000/api/v1/job/swarm_mid_tier1/first
```
(Note: set bootstrap `User-Uid` to a *special zero value* for swarm provision.)

On success, set your domain name DNS A record to point to this IP (assuming it is `$IP`), including:
* (control node only!) an A type `ca` hostname **without a proxy**;
* optionally, an CNAME type `www` hostname.
* an A type `@` root;
* an A type `model-pool` hostname pointing to the gateway;
* an A type `office` hostname pointing to the gateway;
* an A type `*` hostname (without a proxy as CF prohibits video streaming);
* For wildcards certificate (required for DNS-only proxy for wildcards domain):
    * Copy the following from `CF Domain Overview -> API` to `secrets/config.env`:
    * Create Token -> + Zone/Edit Permission and Include specific domain in Zone.
    * Zone ID

And manually scp secrets and ssh to the provisioned node:
```sh
./scripts/scp_secrets.sh $IP
ssh -i secrets/provision/id_ed25519 sandbox@$IP
cd /opt/sandbox
./scripts/pve_save_secrets.sh root <PVE-IP>
# (to be continued)
```

Back on the DB client node, establish the WireGuard connection (unless it is not the control node):
```sh
./app/wg_customized/connect.sh sandbox $IP \
    g-wireguard-server-1 db_1-wireguard_client-1 \
    "ssh -i ./secrets/provision/id_ed25519" \
    "sudo docker"
# test the connection from DB to the swarm node
docker exec db_1-wireguard_client-1 ping 10.8.0.51
```

And on the swarm node, double check if the database is actually connected:
```sh
docker run --rm --network container:$(docker ps -qf "name=wireguard-server") \
    postgres:18 psql postgresql://$DB_USER:$DB_PASS@$WG_DB_IP:5432/backend_db -c "\dt"
```

If remote IP is not reachable, you may need to configure remote VPS firewall
to **allow all UDP ingress** (for WireGuard and WebRTC).

In addition, ensure that the VPS firewall allows the following ports open:
* Gateway `tcp:443` and `tcp:80`, optionally `tcp:9180` for APISIX Admin API/UI;
* `tcp:8912` for sandbox bootstrap progress checking;
* `tcp:873` for sandbox rsync;
* `tcp:8079` for sandbox webdav;
* And for agent to build website, open range `tcp:8000` to `tcp:8080` by convention.
* Providers like GCE uses internal IPs globally, no ports need to be exposed for swarm.

Finally deploy the stack for the control node:
```sh
# (continuing on the provisioned node)
sudo su
source config.env
echo "$DOCKER_ACCESS_TOKEN" | docker login ghcr.io \
    --username "$DOCKER_USER_NAME" --password-stdin
docker compose -f swarm_service.yml pull --policy always
docker node update --label-add control=true \
    "$(sudo docker info --format '{{.Swarm.NodeID}}')"
docker node inspect testbench --pretty | grep -A1 Labels

# Reminder: restore CA volumes here if you are restoring a swarm
docker stack deploy --prune --compose-file swarm_service.yml swarm-1 \
    --detach=false --with-registry-auth

# test the connection from a swarm service to DB:
docker exec -it $(docker ps -q --filter "name=auth\.") \
    node database.js --lookup-user-by AuthUser.uid 1
```

Run Portainer for easy deployment of specific services:
```sh
docker compose -f portainer.yml up --remove-orphans
```

To reduce risk, only visit `https://127.0.0.1:9443/` from forwarded HTTPS port over SSH:
```sh
ssh -i secrets/provision/id_ed25519 -N -L 9443:127.0.0.1:9443 sandbox@$SWARM_IP
```

### Sandbox config deploy
Changes to these files reach newly provisioned sandboxes without rebuilding
`service-sandbox-env-default`:

- `app/sandbox_env_default/hermes/AGENTS.md` → `/hermes/AGENTS.md`
- `app/sandbox_env_default/hermes/env` → `/hermes/env`
- `app/sandbox_env_default/hermes/config.yaml` → `/hermes/config.yaml`
- `app/sandbox_env_default/hermes/SOUL.md` → `/hermes/SOUL.md` (also baked as
  `SOUL.init.md`; rebuild if that copy matters)
- `app/sandbox_model_proxy/clawshell.toml` → `/clawshell.toml`
- `config.env` → `/config.env`
- `app/rq_provision/cloud-init/*` → `/cloud-init`

Deploy with `hc admin deploy --stack`.

Remember: After changing `config.env` or `clawshell.toml`, also force update
`rq_worker`: they are bind-mounted as single files, which keep pointing to the
old file after git replaces it. The others are inside bind-mounted folders, so
they update at once.

The same applies to single-file mounts in `gateway`, `model_pool`, and the UI
services: force update the affected service when its mounted files change.
`docker stack deploy` may leave unchanged services running.

For image-baked, rebuild required: `hermes/fork`, `hermes/hooks`, `hermes/plugins`,
`browser-cli`, `search-cli`, `supervisor/`, `sandbox-entrypoint.sh`.

### Hetzner PVE server
Panel: https://robot.hetzner.com/server

SSH and set up:
```sh
installimage
# Select "Others" -> "Proxmox VE"
# In the editor, click "10 Quit"
# Install... (~15 min)
reboot
# assuming PVE IP is $PVE_IP
./scripts/pve_setup.sh $PVE_IP
# to allow swarm access
./scripts/pve_firewall.sh root $PVE_IP <swarm-ip-1> <swarm-ip-2> ...
# test access
curl --insecure https://$PVE_IP:8006/ | head -10
```
where we have to allow **ALL swarm nodes** to access PVE because `rq_worker`
could be placed on any node. However, setting incorrect swarm IPs can be
useful in testing both the deletion of failed provisions or simulating the
full capacity of the PVE.

On the swarm nodes:
```sh
./scripts/pve_save_secrets.sh root $PVE_IP
```

(Optional) Utilize the PVE firewall setup script to secure swarm nodes as well:
```sh
./scripts/pve_firewall.sh sandbox <swarm-ip>
```

Update and pre-build a VM template
```sh
URL_PREFIX=https://cloud.debian.org/images/cloud
URL_PATH=trixie/20260623-2518
URL_IMG=debian-13-genericcloud-amd64-20260623-2518.qcow2
./scripts/pve_template_roll.sh $PVE_IP \
    ${URL_PREFIX}/${URL_PATH}/${URL_IMG}
# To test a hello-world provisioning:
uv run --with requests --with proxmoxer -- \
    scripts/pve_test.py \
    --pve-ip $PVE_IP \
    --assign-ip 10.20.0.65/24 \
    --cloud-init app/rq_provision/cloud-init/selfhost-debian-trixie.hello.yml
```

### Update sandbox service
To log in to a sandbox:
```sh
# list the port mapping offline or obtain the SSH via database:
python ./scripts/pve_netw_mapping.py
# assuming sandbox ssh port is mapped to PVE port $PORT
ssh-keygen -R "[$PVE_IP]:$PORT"
ssh -i secrets/provision/id_ed25519 -p $PORT sandbox@$PVE_IP
```

Go to `/opt/sandbox` and switch to root:
```sh
docker compose -f swarm_service.yml pull --policy always
source .env
export SANDBOX_INIT_TIME_ZONE=America/Toronto
docker compose --progress=plain -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID up \
    --detach --remove-orphans --quiet-pull --pull missing
```
