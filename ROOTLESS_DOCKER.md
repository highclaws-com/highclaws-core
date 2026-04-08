> [!NOTE]
> If using rootless docker, add `net.ipv4.ip_unprivileged_port_start=0` to
> `/etc/sysctl.conf` and run `sudo sysctl --system`, so that gateway can
> expose port 80. In addition, find out your real `docker.sock` path via
> `docker context inspect | grep Host` and modify `sandbox_server.yml` relevant
> volumes, e.g., to bind `${XDG_RUNTIME_DIR}/docker.sock:/var/run/docker.sock`.

In rootless docker, swarm network may not work. Here is a simple test script:
```sh
set -x
docker swarm leave --force
docker swarm init
docker network rm my-attachable-net
docker network create -d overlay --attachable my-attachable-net
docker run --network my-attachable-net redis
```

In order to test sandbox server locally, just change overlay network to bridge network:
```diff
diff --git a/sandbox_server.yml b/sandbox_server.yml
index 341e6a3..781313a 100644
--- a/sandbox_server.yml
+++ b/sandbox_server.yml
@@ -376,7 +376,7 @@ services:
 networks:
   proxy_net:
     attachable: true
-    driver: overlay
+    driver: bridge

   sandbox_net:
     driver: bridge
```

Test it out:
```sh
HOST_DOCKER_SOCKET=${XDG_RUNTIME_DIR}/docker.sock \
    docker compose -f sandbox_server.yml -p $BOOTSTRAP_NODE_ID up \
    --build --force-recreate jfs_redis
```

If you still encounter other issues, e.g., docker refuse to bind a shared mount in rootless mode,
avoid rootless mode.
