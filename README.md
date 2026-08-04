## Setup
```sh
git config --global url."https://GITHUB_USER:GITHUB_PAT@github.com/".insteadOf "git@github.com:"
git submodule update --init --recursive
```

Copy and fill in `./secrets` from `./templates`.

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

For UI layout, dev mode is obviously more convenient:
```sh
cd app/ui_login
VITE_CDN_PREFIX= VITE_UI_LAYOUT_DEBUG=true VITE_AUTH_BASE_URL=/auth npm run dev

cd app/ui_console
VITE_CDN_PREFIX= \
VITE_UI_BASE="/" \
VITE_UI_LAYOUT_DEBUG=true \
VITE_PROVISION_API_PREFIX="/" \
npm run dev
# Add `VITE_GET_STARTED_DEBUG=true` for the unchecked Get Started layout.
# Leave it unset or set it to false for the checked layout. Get Started API
# requests still run in both modes so request-failure messages can be tested.

cd app/ui_file_browser
VITE_UI_LAYOUT_DEBUG=true \
VITE_HERMES_API_BASE=http://localhost/openai-endpoint \
npm run dev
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
export S3_ENDPOINT=http://${HOSTNAME}:8333
S3="docker run \
    -e AWS_DEFAULT_REGION=auto \
    -e AWS_ACCESS_KEY_ID=$S3_ACCESS_KEY_ID \
    -e AWS_SECRET_ACCESS_KEY=$S3_SECRET_ACCESS_KEY \
    -it amazon/aws-cli s3 \
    --endpoint-url $S3_ENDPOINT"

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

Note: Since wireguard-server is not the endpoint where services actually use
(they proxy the requests via a `g-proxy-1` container), you should test the
end-to-end connections using the test method in the following Testing section.

### Full sandbox service
(Only for testing. Skip this section if running a bootstrap)

A sandbox service should be a namespaced combo of multiple containers: file browser,
web browser, agent CLI, and a search engine.
Creating standalone sandbox services is a great way to test them without relying on
necessary tokens or remote services. But prior to testing, you may need to:
* Open port 80 on sandbox gateway.
* Change the 2nd argument passed to `gateway` entrypoint to `barebone` to
  avoid relying on a remote CA.
* Change disable WOPI service SSL termination, i.e., set `--o:ssl.termination=false`.
* Manually comment out `jfs_mount` and any service "depends_on" it, if JFS is not connected
  to any S3 endpoint.
* Use `hostname` to visit `http://${HOSTNAME}/file-browser`
  so that WOPI can call back and locate the host again.
* User `localhost` and add a trailing slash when visiting `http://localhost/web-browser/`
  so that copy&paste would work (browsers consider localhost to be secure).

Many above configurations are extracted to `sandbox.debug.env` and can be sourced conveniently:
```sh
source sandbox.debug.env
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
sudo umount ./mnt/jfs*
sudo rm -rf mnt/jfs*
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
source sandbox.debug.env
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
source sandbox.debug.env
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
(Note: set bootstrap `User-Uid` to a *special zero value* for swarm provision.
For `User-Uid=1`, it will be used as a prebuilt provision node, and will be claimed when
a new on-demand node is requested to be created)

On success, set your domain name DNS A record to point to this IP (assuming it is `$IP`), including:
* (control node only!) an A type `ca` hostname **without a proxy**;
* optionally, an CNAME type `www` hostname.
* an A type `@` root;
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

### Testing
Listing gateway routes:
```sh
docker exec $(docker ps -q --filter "name=gateway") \
    curl -H "X-API-KEY: $GATEWAY_ADMIN_KEY" \
    http://127.0.0.1:9180/apisix/admin/routes/swarm-1_admission | jq
```

Testing gateway rate limits:
```sh
for i in {1..3}; do curl -sI http://localhost/test_conn_limit & done
for i in {1..3}; do curl -sI http://localhost/test_rate_limit & done
```

To inspect CA volume:
```sh
docker volume inspect --format '{{ .Mountpoint }}' swarm-1_step_data
```

Testing login/logout via `http://localhost/auth-test/login`, and test gateway route protection:
```sh
curl -sI http://localhost/test_route_protect/internal/peek
curl -sI http://localhost/test_route_protect/protected/peek
curl -sI http://localhost/test_route_protect/private
```

Testing CloudFlare-Gateway Spoof:
```sh
curl -k --resolve your_domain.com:your_ip \
    -H "X-Real-IP: 2.2.2.2" \
    -H "CF-Connecting-IP: 1.1.1.1" \
    https://your_domain.com
```

Testing the end-to-end DB connection via `g-proxy-1`:
```sh
# Optional: docker restart g-proxy-1
docker run --rm --network g_proxy_net postgres:18 psql \
    postgresql://$DB_USER:$DB_PASS@wireguard-server:5432/backend_db \
    -c "\dt"
```

Testing sandbox provisioning:
```sh
# testing Redis
docker exec $(docker ps -q --filter "name=rq_api") \
    bash -c "echo -en 'PING\r\nQUIT\r\n' | nc rq_redis 6379"
# testing prebuilt and on-demand provisioning via Web API
docker exec $(docker ps -q --filter "name=rq_api") \
    curl -H "X-User-Uid: 1" -X POST http://localhost:8000/api/v1/job/sandbox_low_tier1/prebuilt
docker exec $(docker ps -q --filter "name=rq_api") \
    curl -H "X-User-Uid: 4" -X POST http://localhost:8000/api/v1/job/sandbox_low_tier1/foo
# assuming job_id=xxx-xxx-xxx
docker exec $(docker ps -q --filter "name=rq_api") \
    curl -H "X-User-Uid: 1" -X GET http://localhost:8000/api/v1/job/xxx-xxx-xxx
# checking stdout/stderr
docker logs -t --tail 100 $(docker ps -q --filter "name=rq_worker" | tail -1)
```

For remote calling, obtain a login JWT cookie and forge an AJAX
```sh
curl -b "JWT_Token=eyJh..." -H "Accept: application/json" -X POST \
    http://$HOSTNAME/provision/api/v1/job/sandbox_low_tier1/bar
```

Testing Rsync:
```
RSYNC_PASSWORD="changeme!" rsync -r ./README.md rsync://rsync@$IP/data/${SANDBOX_INIT_DISK_NAME}
```

Testing WOPI (`ZG9jdW1lbnQuZG9jeA==` is the Base64 code for `document.docx`):
```
SANDBOX_WOPI_TOKEN=83f3bd15360ace9b63d6f4810ff20ac2
SANDBOX_URL=https://b99cd81a-20260408-031542.pandacalws.cloud
curl -H "Authorization: Bearer $SANDBOX_WOPI_TOKEN" \
    "$SANDBOX_URL/file-api/wopi/files/ZG9jdW1lbnQuZG9jeA==/contents" \
    -o document.docx
```

Testing web-browser:
Remember to also restart `devtool_proxy`, e.g.,
`... --force-recreate web_browser_test web_browser devtool_proxy`.

And to know if the streaming is P2P, either:
* on the VPS: `conntrack -L -p udp | grep -E '520[0-9]{2}'` and check if the
  `dst=` is client's public IP rather than our proxy gateway IP.
* alternatively, on the client, visit `chrome://webrtc-internals/`

Testing web-browser CDP port:
```sh
container=$(docker ps -q --filter "name=web_browser_test")
$ docker exec -it $container getent hosts web_browser
172.20.0.8      web_browser
$ docker exec -it $container curl http://172.20.0.8:9223/json/version
{
   "Browser": "Chrome/143.0.7499.169",
   "Protocol-Version": "1.3",
   "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
   "V8-Version": "14.3.127.17",
   "WebKit-Version": "537.36 (@164b20aab62509dad21fd46383951aeec084ad1e)",
   "webSocketDebuggerUrl": "ws://172.20.0.8:9223/devtools/browser/56c6e432-589c-426f-91e1-89a3e981b393"
}
```

Testing inside `sandbox_env`:
```sh
CDP=http://$(getent hosts web_browser | awk '{print $1}'):9223
agent-browser --cdp $CDP session list

AGENT_BROWSER_SESSION=agent1 agent-browser --cdp $CDP open x.com
AGENT_BROWSER_SESSION=agent2 agent-browser --cdp $CDP open news.ycombinator.com
AGENT_BROWSER_SESSION=agent2 agent-browser --cdp $CDP tab new
AGENT_BROWSER_SESSION=agent2 agent-browser --cdp $CDP open craigslist.org
AGENT_BROWSER_SESSION=agent1 agent-browser --cdp $CDP tab new
AGENT_BROWSER_SESSION=agent1 agent-browser --cdp $CDP open wikipedia.org

AGENT_BROWSER_SESSION=agent1 agent-browser --cdp $CDP tab
AGENT_BROWSER_SESSION=agent2 agent-browser --cdp $CDP tab

agent-browser --cdp $CDP close --all # close all sessions
agent-browser --cdp $CDP tab close 0 # close all but the last tab
agent-browser --cdp $CDP open about:blank # make the last tab a blank page
```

Testing search:
```sh
# test Tantivy
docker build -t tantivy-daemon:latest app/search_engine/tantivy_daemon
docker run --init --network host tantivy-daemon:latest
# or `cd ./app/search_engine/tantivy_daemon && cargo run` with a local build
./app/search_engine/tantivy_daemon/test.sh
# testing hybrid indexing
cd app/search_engine
docker compose -f docker-compose-test.yml down
# optionally specify the index target:
# export TEST_ROOT=/home
docker compose -f docker-compose-test.yml up --build
# testing long-doc recall
wc -l ~/shakespeare.txt # 124185 lines
tail -n +$((1 + RANDOM % 124185)) ~/shakespeare.txt | head -n 20
search-cli keyword-search --tags '[fts_chunk:2]' -- sadness
search-cli search --tags '[filename:shakespeare.txt]' -- boat
search-cli search --tags '[ext:.txt]' # tag-only search
# in the sandbox environment:
search-cli --endpoint http://search_engine:8000 status
```

Testing model API proxy:
```sh
virtual_key="vk-openrouter"
docker exec -it sandbox-51-sandbox_env-1 \
    curl -sS http://sandbox_model_proxy:18790/v1/chat/completions \
    -H "Authorization: Bearer ${virtual_key}" \
    -H 'Content-Type: application/json' -d \
    '{"model": "minimax/minimax-m2.5:free", "messages": [{"role": "user", "content": "hi"}]}'
```

To list `model_id` from OpenAI API:
```sh
docker exec -it sandbox-51-sandbox_env-1 \
    curl -sS  http://sandbox_model_proxy:18790/models?client_version=1.0.0 \
    -H "Authorization: Bearer ${virtual_key}"
# alternatively, for other openai-compatible endpoints:
docker exec -it sandbox-51-sandbox_env-1 \
    curl -sS http://sandbox_model_proxy:18790/v1/models \
    -H "Authorization: Bearer ${virtual_key}"
```

Testing IM connectors and AI models end to end (in a local sandbox debug mode):
```sh
TELEGRAM_BOT_TOKEN=_telegram_token_
TELEGRAM_ALLOWED_USERS=_telegram_user_id_
curl -X POST http://localhost/mgr/api/v1/reload/connectors \
    -H "Content-Type: application/json" \
    -d @- <<EOF
[
  {
    "provider": "Telegram",
    "key": {
      "bot_token": "${TELEGRAM_BOT_TOKEN}",
      "allowed_users": "${TELEGRAM_ALLOWED_USERS}"
    }
  }
]
EOF

DISCORD_BOT_TOKEN=_discord_token_
DISCORD_ALLOWED_USERS=_discord_allow_user
curl -X POST http://localhost/mgr/api/v1/reload/connectors \
    -H "Content-Type: application/json" \
    -d @- <<EOF
[
  {
    "provider": "Discord",
    "key": {
      "bot_token": "${DISCORD_BOT_TOKEN}",
      "allowed_users": "${DISCORD_ALLOWED_USERS}"
    }
  }
]
EOF

curl -X GET http://localhost/mgr/api/v1/reload/connectors
```

```sh
OPENROUTER_API_KEY=sk-xxxxxxxxx
curl -X POST http://localhost/mgr/api/v1/reload/models \
    -H "Content-Type: application/json" \
    -d @- <<EOF
[
  {
    "provider": "openrouter",
    "model_id": "minimax/minimax-m2.5:free",
    "key": {
      "key": "${OPENROUTER_API_KEY}"
    }
  }
]
EOF

curl -X GET http://localhost/mgr/api/v1/reload/models
```
(Note: some providers may have a `model_id` without a slash,
e.g., `minimax-m2.5-free` by `opencode-zen`. To get the list
of supported OAuth OpenAI models, checkout `hermes_cli/codex_models.py`)

For OpenAI codex OAuth:
```sh
jq '.tokens | {
    access_token,
    refresh_token,
    id_token,
    account_id,
}' ~/.codex/auth.json > ./secrets/codex.json

# list all model_id
ACCESS_TOKEN=$(jq -r '.access_token' ./secrets/codex.json)
curl -sS 'https://chatgpt.com/backend-api/codex/models?client_version=1.0.0' \
    -H "Authorization: Bearer ${ACCESS_TOKEN}" | jq -r '.models[] | .slug'

curl -X POST http://localhost/mgr/api/v1/reload/models \
    -H "Content-Type: application/json" \
    -d @- <<EOF
[
  {
    "provider": "openai-codex",
    "model_id": "openai/gpt-5.4-mini",
    "auth_method": "oauth_codex",
    "key": $(cat ./secrets/codex.json)
  }
]
EOF

docker exec -u agent sandbox-51-sandbox_env-1 \
    hermes chat --quiet --query 'What model are you?'
```
(Note: the host and Hermes are still sharing the same token family. Whichever
application hits the natural expiration time first -- usually a couple of
weeks -- will consume the refresh token, instantly breaking the session for the
other application)

Testing large file upload cap at the gateway:
```sh
$ curl -i -F "file=@test.webm" http://localhost/file-api/api/upload
HTTP/1.1 413 Request Entity Too Large
```

Testing Hermes API Gateway:
```sh
curl -b "JWT_Token=eyJh..." -H "Accept: application/json" \
    -H 'Authorization: Bearer hermes-api-server-key' \
    https://<node_id>.${DOMAIN}/openai-endpoint/v1/models
```

```sh
curl -b "JWT_Token=eyJh..." -H "Accept: application/json" \
    -H 'Authorization: Bearer hermes-api-server-key' \
    https://<node_id>.${DOMAIN}/openai-endpoint/v1/chat/completions \
    -d '{
      "model": "hermes-agent",
      "messages": [
        {
          "role": "user",
          "content": "What is your name? And what is your pwd output?"
        }
      ]
    }' \
    | jq -r '.choices[0].message.content'
```

Testing billing and admission:
```sh
# prepare -- ONLY IF you do local test:
PVE_IP=192.168.232.2
SSH_ADDR=root@$PVE_IP
ssh -T $SSH_ADDR < ./scripts/pve_sandboxer.sh
./scripts/pve_save_secrets.sh root "$PVE_IP"
# modify app/rq_provision/cloud-init/specs.ini `required_*`

export HOST_CAPACITY_SPARE_GIB=0
export GENERAL_ADMISSION_RESERVE_UNITS=1
# (deploy the stack) ...

# admission APIs
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -X POST -H 'X-User-Uid: 1' \
    http://localhost:8000/api/v1/host/toggle-status/$PVE_IP | jq
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -H 'X-User-Uid: 1' http://localhost:8000/api/v1/host/state | jq
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -H 'X-User-Uid: 1' http://localhost:8000/api/v1/general_availability | jq

# generate and validate invite code
source config.env
curl -s -X POST https://$GATEWAY_DOMAIN/auth/login \
    -H 'Content-Type: application/json' \
    -d '{"method": "email_and_password", "email": "admin", "password": "pass"}' \
    -c secrets/cookies.txt
curl -s -X POST https://$GATEWAY_DOMAIN/admission/api/v1/code/generate \
    -b secrets/cookies.txt -H 'Content-Type: application/json' \
    -d '{"max_uses": 1, "expiry_hours": 42, "trial_hours_addition": 300}'
curl -s -X GET https://$GATEWAY_DOMAIN/admission/api/v1/code/validate/42F2C636 \
    -b secrets/cookies.txt -H 'Content-Type: application/json' \
    -d '{"max_uses": 1, "expiry_hours": 42, "trial_hours_addition": 300}'

# join / quit the waitlist
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -s -X PUT http://localhost:8000/api/v1/waitlist \
    -H 'X-User-Uid: 3' -H 'Content-Type: application/json' \
    -d '{"email": "oauth_only_user@bind_mail.local", "invite_code": "42F2C636"}' | jq
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -s -X DELETE http://localhost:8000/api/v1/waitlist \
    -H 'X-User-Uid: 3' | jq

# query associated UIDs in terms of used Emails
docker exec $(docker ps -q --filter "name=rq_api") \
    curl -s http://billing:8000/internal/associated-uids/123
# email sending
docker exec $(docker ps -q --filter "name=auth[^_]") \
    node email.js --sendto your@email.com

# mock a plan subscription (plan-id should map to price_internal_key `free_trial`)
docker exec $(docker ps -q --filter "name=billing[^_]") \
    python test.py --uid 1 --plan-id 1

# delete locally mocked billing data for a user (does not call Stripe)
docker exec $(docker ps -q --filter "name=billing[^_]") \
    python test.py --uid 1 --delete
```

### Hetzner PVE Server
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
nicely used to test the deletion of failed provisions.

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
export SANDBOX_JWT=""
docker compose --progress=plain -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID up \
    --detach --remove-orphans --quiet-pull --pull missing
```
