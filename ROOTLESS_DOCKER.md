In rootless docker, `sandbox_server.yml` may not work. Here is a simple test script:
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
