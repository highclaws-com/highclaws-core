# Service Continuity

This document describes the unified flow for planned blue/green deployment and disaster recovery of central Swarm services. Because these two scenarios share almost exactly the same recovery and cutover steps, they are unified into a single process here.

## 1. Data Requirements

Some data cannot be lost and must be backed up or preserved:
*   **Production Database**: user state, sandbox ownership, routing info.
*   **Step CA Backup**: CA configuration, root/intermediate certs, private keys.
*   **Sandbox Servers**: application state, local etcd, leaf certs, trusted Step CA roots.
*   **CPA model keys**: model pool keys. (use `Config Panel -> Source` to save config as yaml)

All other components can be safely destroyed and rebuilt anytime, such as: Swarm nodes and services, central etcd, central APISIX, central gateway leaf certs, Redis queues, and public TLS storage.

## 2. Safety Invariants

*   **Only One Central Cluster May Write to the Production Database**: The old and new clusters must never run database-writing services concurrently. The old cluster must be fenced and its database sessions terminated before the replacement connects.
*   **Production CA Identity Must Not Change**: A replacement cluster must restore the existing Step CA rather than initialize a new one, or surviving sandboxes will reject it.

## 3. Service Replacement Flow

Both planned blue/green deployments and disaster recovery converge on the following sequence.

1.  **Prepare Replacement Cluster & Validate in Isolation**: 
    *   Deploy the complete new release on fresh servers.
    *   **(Blue/Green Only)**: You **must** validate the new release in isolation first. Point the fresh servers to a test database and test Step CA, and run full integration tests. 
    *   **(Blue/Green Only)**: After testing, you **must completely remove all test state** (delete test sandboxes, clear the test database, and remove test CA data) before proceeding. This guarantees no test routing or identity data leaks into the production cutover.
2.  **Restore Production Step CA**: Obtain a CA backup produced by `ca_bkup.sh`. Restore it using `ca_restore.sh`. This must be done **before** deploying `swarm_service.yml` to preserve identity.
3.  **Connect Database & Deploy Configuration**: 
    *   Connect the new cluster to the production database and allow services to initialize.
    *   Deploy `swarm_service.yml` using the production configuration and domain. (Note: Issuing a new public SSL certificate here via DNS validation will **not** invalidate the old cluster's active certificate. Both safely coexist).
4.  **Fence Old Cluster (Blue/Green Only)**: Place the old cluster into maintenance mode and stop its database-writing services.
5.  **Activate New Cluster Internally**: 
    *   Run `sandbox_proxy_restore.sh` to recreate sandbox APISIX routes from the production database.
6.  **Validate**: Verify production authentication, central mTLS, replayed sandbox routes, and end-to-end sandbox connectivity.
7.  **Move Public Traffic**: Only after internal validation passes, update the Cloudflare origin or DNS to point to the new cluster. When stable, retire the old cluster.

## 4. Alternative: Rolling Node Migration (Brief Downtime)

For in-place infrastructure upgrades within the same environment (e.g., replacing expiring GCE nodes), you can perform a rolling migration by joining new Swarm managers to the existing cluster. Since the production database is external, this is seamless except for two major stateful caveats: local Docker volumes and WireGuard peering.

### Migration Sequence

1.  **Provision New Node:** Spin up the replacement GCE manager and join it to the Swarm (`docker swarm join --manager`).
2.  **Parallel WireGuard Peering:** You must establish a parallel WireGuard proxy on the new node *before* scheduling services. Spin up the standalone proxy stack using a different ID (e.g., `WG_SERVER_ID=51`) to avoid IP/routing conflicts. See `README.md` (Proxy-only service) for the exact commands to spin up the proxy and authorize the new manager's public key with the external DB and S3 endpoints.
3.  **Local Volume Sync (CRITICAL):** Before allowing Docker to schedule services onto the new manager, you **must** transfer the CA data (`swarm-1_step_data`) using `scripts/ca_bkup.sh` and `scripts/ca_restore.sh`. DO NOT transfer `etcd_data` as copying a live etcd data directory causes severe split-brain and cluster identity corruption.
4.  **Transfer the Control Label (Database Safety):** To guarantee that two clusters do not write to the production database concurrently, you must strip the control label from the old node *before* adding it to the new one. This ensures a clean failover, though it incurs a brief downtime:
    *   Drain old node: `docker node update --label-rm control <OLD_NODE>`
    *   Activate new node: `docker node update --label-add control=true <NEW_NODE>`
    *   Docker will instantly schedule the central services (like `step_ca` and `gateway`) on the new node.
5.  **Restore Dynamic Routes (Brief Downtime):** Because you safely let `etcd` start fresh, the new APISIX gateway starts empty. Sandbox traffic will 404 for a brief maintenance window. Rebuild the routing table as fast as possible by running:
    ```sh
    ./scripts/sandbox_proxy_restore.sh
    ```
6.  **Update DNS & Cleanup:** Update your Cloudflare DNS records to point to the new manager's public IP. Once verified, sever the old manager's WireGuard peering on the DB side and terminate the old instance.

## 5. Migration Strategy Comparison

**Note on Downtime:** Both methods require a brief maintenance window. Strict database safety invariants mandate that the old cluster must be fenced before the new one is activated, which inherently causes a short interruption for write operations and dynamic routing.

When deciding between a Blue/Green swap and a Rolling Node migration, focus on these trade-offs:

### Blue/Green Cluster Swap (Section 3)
**Pros:**
* **Safest Cutover:** Validates the new cluster (cert issuance, mTLS, routing) in complete isolation *before* live traffic hits it.
* **Clean State:** Leaves behind old Swarm cruft, orphaned volumes, and raft consensus logs for a fresh start.

**Cons:**
* **Infrastructure Overhead:** Requires configuring and deploying a complete parallel environment.
* **DNS Routing Dependency:** You must rely entirely on external DNS propagation (e.g., Cloudflare) to cleanly move traffic over to the new isolated environment.

### Rolling Node Migration (Section 4)
**Pros:**
* **Fast & Lightweight:** Requires no parallel infrastructure; you simply add/remove nodes and transfer a label.
* **Seamless DNS Propagation:** Because Swarm Ingress routes traffic across all nodes, you can safely update Cloudflare DNS while the old node is still running. Any lagging DNS traffic hitting the old node's IP will be transparently routed to the new node's containers.
* **Preserves Swarm State:** Maintains Docker Secrets, configs, and overlay networks without manual recreation.

**Cons:**
* **Operational Danger:** High precision is required (e.g., syncing `step_data` and parallelizing WireGuard proxy). A mistake will instantly break production, with no isolated testing phase.
