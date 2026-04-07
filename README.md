## Setup and Tricks
Copy and fill in `./secrets` from `./templates`.

Modify `config.env`, and run Portainer (modify DOCKER_SOCK as needed):
```sh
source config.env
DOCKER_SOCK=$XDG_RUNTIME_DIR/docker.sock docker compose -f portainer.yml up --remove-orphans
```

Some commonly-used docker tricks and oneliners:
```sh
# nice print containers
docker ps --format 'table {{.Names}} \t {{.Status}}'
# rebuild
docker compose -f my_compose.yml build
# docker-compose way to build, start, or update container(s)
docker compose -f my_compose.yml -p my_project up --build
docker compose -f my_compose.yml -p my_project up --force-recreate my_container
# docker-swarm way to start services or update a service
docker stack deploy --prune --compose-file my_compose.yml my_project --detach=false
docker service update --force my_project_my_container
```

For debugging, it is useful to convert an existing declaration into a noop service:
```yml
entrypoint: ["tail", "-f", "/dev/null"]
```

And for logging:
```sh
# service level logs
docker service logs -ft my_project_my_container
# inspect an immediately crashed service
docker service ps my_project_my_container --no-trunc
# alternative, container level logs:
docker logs -ft $(docker ps -q --filter "name=gateway")
```

## Client Services (Storage Providers)
Before hosting a client service, double check if an existing one is running.
All client services will share a host disk mount point at `./mnt`.

To nuke an existing host, assuming all running containers are targeted:
```sh
docker stop $(docker ps -q)
docker rm -f $(docker ps -aq)
docker container prune -f
docker volume prune -f
docker network prune -f
sudo rm -rf ./mnt
# more completely:
docker swarm leave --force
sudo systemctl restart docker
# much more completely:
docker system prune -a --volumes -f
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

To test DB locally:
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

(Optional) Set the S3 credentials:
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
The server requires docker swarm to be installed:
```sh
docker swarm init
```

### Proxy-only service
Create the g-namespace sandbox service with only WireGuard proxy services:
```sh
WG_SERVER_ID=50 \
WG_DB_IP=10.8.0.1 \
docker compose -f sandbox_server.yml -p g up --build --remove-orphans \
wireguard_server proxy
```
this is used to set up an overlay `g_proxy_net` for a swarm service to talk to client services.

On the client service side, manually establish WireGuard connections via:
```sh
./app/wg_customized/connect.sh REMOTE_USER REMOTE_IP g-wireguard_server-1 db_1-wireguard_client-1
./app/wg_customized/connect.sh REMOTE_USER REMOTE_IP g-wireguard_server-1 s3_2-wireguard_client-1
```
(REMOTE_IP should be not be `localhost`, nor a hostname if both endpoints are at the same host)

Back to the server side, check the `wg show` and connections:
```sh
docker exec $(docker ps -qf "name=wireguard_server") wg show
docker exec $(docker ps -qf "name=wireguard_server") ping -c 1 10.8.0.1
docker exec $(docker ps -qf "name=wireguard_server") ping -c 1 10.8.0.2
```

One can further test the actual S3 and DB ports:
```sh
docker exec $(docker ps -qf "name=wireguard_server") curl 10.8.0.2:8333   # S3
docker exec $(docker ps -qf "name=wireguard_server") nc -zv 10.8.0.1 5432 # DB
```

### Full sandbox service
(Only for testing. Skip this section if running a bootstrap)

> [!NOTE]
> If using rootless docker, add `net.ipv4.ip_unprivileged_port_start=0` to
> `/etc/sysctl.conf` and run `sudo sysctl --system`, so that gateway can
> expose port 80. In addition, find out your real `docker.sock` path via
> `docker context inspect | grep Host` and modify `sandbox_server.yml` relevant
> volumes, e.g., to bind `${XDG_RUNTIME_DIR}/docker.sock:/var/run/docker.sock`.

A sandbox service should be a namespaced combo of multiple containers: file browser,
web browser, agent CLI, and a search engine.
Creating standalone sandbox services is a great way to test them without relying on
necessary tokens or remote services. But prior to testing, you may need to:
* manually change the 2nd argument passed to `gateway` entrypoint to `barebone` to
  avoid relying on a remote CA.
* change disable WOPI service SSL termination, i.e., set `--o:ssl.termination=false`.
* comment out `jfs_mount` and any service "depends_on" it, if JFS is not connected
  to any S3 endpoint.
* to test `web-browser`, expose the https port and visit `https://${HOSTNAME}:3001/web-browser/`.

Create a `sandbox-51` using self-hosted S3:
```sh
export WG_SERVER_ID=51
export BOOTSTRAP_NODE_ID=sandbox-${WG_SERVER_ID}
export DEBUG_SANDBOX_MODE=barebone
export WG_S3_IP=10.8.0.2
export AWS_ACCESS_KEY_ID=any
export AWS_SECRET_ACCESS_KEY=any
export JFS_S3_ENDPOINT=http://wireguard_server:8333
export JFS_S3_BUCKET_NAME=test-bucket
export JFS_S3_KEY_NAME=${BOOTSTRAP_NODE_ID}
export JFS_MOUNT_CONTAINER=${BOOTSTRAP_NODE_ID}-jfs_mount
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID up --build --remove-orphans
```

Create a `sandbox-52` using 3rd-party S3:
```sh
export WG_SERVER_ID=52
export BOOTSTRAP_NODE_ID=sandbox-${WG_SERVER_ID}
export DEBUG_SANDBOX_MODE=barebone
export AWS_ACCESS_KEY_ID=$S3_ACCESS_KEY_ID
export AWS_SECRET_ACCESS_KEY=$S3_SECRET_ACCESS_KEY
export JFS_S3_ENDPOINT=https://XXXXXX.r2.cloudflarestorage.com
export JFS_S3_BUCKET_NAME=test-bucket
export JFS_S3_KEY_NAME=${BOOTSTRAP_NODE_ID}
export JFS_MOUNT_CONTAINER=${BOOTSTRAP_NODE_ID}-jfs_mount
docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID up --build --remove-orphans
```

We can create sandbox services on demand, but be sure to establish establish WireGuard connections for accessing remote S3. For example:
```sh
./app/wg_customized/connect.sh \
    sandbox 34.130.185.253 \
    sandbox-51-wireguard_server-1 \
    s3_2-wireguard_client-1 \
    ssh \
    "sudo docker"
```

## Swarm Services
When `g_proxy_net` is ready, we can start swarm services, e.g., `swarm-1`:
```sh
docker stack rm swarm-1
docker compose -f swarm_service.yml build && \
docker stack deploy --prune --compose-file swarm_service.yml swarm-1 --detach=false
```

### Reset users in auth database
```sh
docker exec -it $(docker ps -q --filter "name=auth\.") node database.js --reset
docker exec -it $(docker ps -q --filter "name=auth\.") node database.js \
    --bind-or-change-password admin@admin.local "changeme!"
```

### Bootstrap the remote swarm
Because `config.env` will be the template source of the provisioning `.env`, ensure:
* `WG_SERVER_ID` should be changed to a different and a greater number than the current one, i.e., `docker exec -it g-wireguard_server-1 sh -c 'echo $WG_SERVER_ID'`.
* `WG_DB_IP` should be the same WireGuard IP of what you have assigned for the database node.

> [!CAUTION]
> Updating `config.env` may change the host inode of the "file", not updating the bind-mounted
> `config.env` inside the container. So make sure you force rebuild and update the `rq_workers`.

Head to `http://localhost/auth-test/login` to perform a test login as `admin`.
Now, you should be able to visit `http://localhost/rq/` to exam provision jobs.
With this, post a job to bootstrap the remote swarm manager:
```sh
docker exec $(docker ps -q --filter "name=rq_api") \
    curl -H "X-User-Uid: 1" -X POST http://localhost:8000/api/v1/job/swarm_mid_tier1/first
```

On success, set your domain name DNS A record to point to this IP (in the following, assume it is `$IP`).
And manually scp secrets and ssh to the provisioned node:
```sh
./scripts/scp_secrets.sh $IP
ssh -i secrets/provision/id_ed25519 sandbox@$IP
cd /opt/sandbox
# (to be continued)
```
In case you need to add more swarm nodes as workers, the swarm advertise address and its token
can be found via `cat docker-swarm.log`.

Back on the original bootstrap node, establish the WireGuard connection:
```sh
./app/wg_customized/connect.sh sandbox $IP \
    g-wireguard_server-1 db_1-wireguard_client-1 \
    "ssh -i ./secrets/provision/id_ed25519" \
    "sudo docker"
# Optional: test the 2-way connections to the bootstrap node and to the remote node
docker exec db_1-wireguard_client-1 ping 10.8.0.50
docker exec db_1-wireguard_client-1 ping 10.8.0.51
```

And change `config.env`:
* `BOOTSTRAP_MASTER_AD_PRIVATE_ADDR` and `BOOTSTRAP_SWARM_TOKEN` should be set according to the provisioned node cluster IP, and provision additional swarm worker(s) as you wish.

Continue to the provisioned node and finally deploy the stack:
```sh
# (continuing on the provisioned node)
sudo su
source config.env
docker compose -f swarm_service.yml build && \
docker stack deploy --prune --compose-file swarm_service.yml swarm-1
```

### Testing
Testing gateway rate limits:
```sh
for i in {1..3}; do curl -sI http://localhost/test_conn_limit & done
for i in {1..3}; do curl -sI http://localhost/test_rate_limit & done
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

Testing end-to-end DB connection:
```sh
docker exec g-wireguard_server-1 nc -zv 10.8.0.1 5432
docker run --rm --network g_proxy_net postgres:18 psql \
    postgresql://$DB_USER:$DB_PASS@wireguard_server:5432/backend_db \
    -c "\dt"
```

Testing sandbox provisioning:
```sh
# down scale to a single replica for easy logging
docker service scale swarm-1_rq_worker=1
# if .yml file is not changed:
docker compose -f swarm_service.yml build && \
docker service update --force swarm-1_rq_api && \
docker service update --force swarm-1_rq_worker
# double check config updates:
docker exec $(docker ps -q --filter "name=rq_worker"|head -1) cat /config.env
# otherwise, re-run deploy (and then force service update):
docker compose -f swarm_service.yml build && \
docker stack deploy --prune -c swarm_service.yml swarm-1 --detach=false
```

```sh
# testing Redis
docker exec $(docker ps -q --filter "name=rq_api") \
    bash -c "echo -en 'PING\r\nQUIT\r\n' | nc rq_redis 6379"
# testing DB
docker exec $(docker ps -q --filter "name=rq_api") \
    nc -zv wireguard_server 5432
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
RSYNC_PASSWORD="changeme!" rsync -r ./README.md rsync://root@$IP/data/disk-1
```

Testing the CA:

Firstly, some concepts:
* CA sever is the center of the Public Key Infrastructure (PKI), in our case, it is the `swarm-1_step_ca` service.
The CA server is the only node that has the `ca.json` file.
* CA clients need to "bootstrap" (i.e., save the CA server URL and CA cert to their local config files) with an URL to the CA server, along with a "fingerprint" to verify the CA cert is the correct cert they are requesting (no MITM attacks).
* In our case, both gateway services and VPS sandboxes are CA clients, as they ask the CA server to generate certificates (raw pubkey + metadata + signature from the CA sever) by first verifying themselves to the CA server and then signing their pubkeys, so they can talk to each other securely over HTTPS or mTLS.
* For any two CA clients to talk to each other securely, each of them only needs 3 things: their generated private key and public key pairs where the pubkey is certificated by the CA server, and the CA server's pubkey.

The root certificate defaults to expire in 10 years:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    step certificate inspect ./certs/root_ca.crt
```

The CA's URL and root certificate's SHA256 fingerprint are all clients need to "bootstrap".
To get the FINGERPRINT:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    step certificate fingerprint certs/root_ca.crt
```

Make sure the DNS names contain the `--ca-url` hostname we are about to query:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    cat config/ca.json | grep -A5 dnsNames
```

The default mean (provisioner) to let CA trust is a JWK password which is obtained from:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    cat secrets/password
```
alternative, it is set by `$STEPCA_INIT_PASSWORD` when initializating the CA.

At the beginning of a sandbox provision, let CA generate a short-lived ONE_TIME_TOKEN:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    step ca token sandbox-123
# enter STEPCA_INIT_PASSWORD here and get ONE_TIME_TOKEN
```
or, pass in the password file directly:
```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    step ca token sandbox-123 --password-file secrets/password
```

When the client is up, first connect to the root CA (bootstrap):
```sh
sudo rm -rf mnt/test_step_ca/
docker run -u root -it --rm -v ./mnt/test_step_ca:/home/step smallstep/step-ca \
    step ca bootstrap \
    --ca-url https://${HOSTNAME}:9000 \
    --fingerprint FINGERPRINT
```
which saves CA information to `mnt/test_step_ca/config/defaults.json`.

After bootstrap, we invoke CA (e.g., from remote) to sign its identity:
```sh
docker run -u root -it --rm -v ./mnt/test_step_ca:/home/step smallstep/step-ca \
    step ca certificate \
    sandbox-123 sandbox-123.crt sandbox-123.key --token ONE_TIME_TOKEN
```
after which `mnt/test_step_ca` will contain the private key and a certificate:
`sandbox-123.key` and `./sandbox-123.csr`.

To inspect a local or a remote SNI certificate using `step` and `openssl`:
```sh
# local certificate:
openssl x509 -in $(step path)/certs/root_ca.crt -text -noout
# remote SNI:
ip=$(getent ahostsv4 $STEPCA_CA_SNI | awk '{print $1}' | head -n 1)
openssl s_client -connect $ip:443 -servername $STEPCA_CA_SNI -showcerts </dev/null
# remote SNI via step:
step certificate inspect https://$STEPCA_CA_SNI --bundle \
    --roots $(step path)/certs/root_ca.crt
```
