# Service Continuity

This document describes the unified flow for planned blue/green deployment and disaster recovery of central Swarm services. Because these two scenarios share almost exactly the same recovery and cutover steps, they are unified into a single process here.

## 1. Data Requirements

Some data cannot be lost and must be backed up or preserved:
*   **Production Database**: user state, sandbox ownership, routing info.
*   **Step CA Backup**: CA configuration, root/intermediate certs, private keys.
*   **Sandbox Servers**: application state, local etcd, leaf certs, trusted Step CA roots.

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
