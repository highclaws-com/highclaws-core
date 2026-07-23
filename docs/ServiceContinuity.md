# Service Continuity

This document describes the high-level flow for:

- planned blue/green deployment of the central Swarm services; and
- disaster recovery after the central Swarm servers and their local state are
  lost.

These scenarios share most of the same recovery path. In both cases, a new
central cluster must reconnect to the production database, preserve the
production Step CA identity, rebuild APISIX state, and resume access to
surviving sandboxes.

This is not a deployment command book. It defines ordering, safety boundaries,
and readiness gates intended to prevent accidental data corruption or loss of
sandbox connectivity.

Related documents:

- [Private Step CA](CA.md)
- [Certificate Inventory](CERTS.md)
- [Sandbox Provisioning](SandboxProvision.md)

## State Model

The system intentionally separates durable state from replaceable central
infrastructure.

### Durable State

The following state must survive a central-cluster replacement:

```text
Production database
  user and authentication state
  sandbox ownership and lifecycle state
  ProvisionVPS results
  ProvisionProxy results
  WOPI tokens and routing inputs

Production Step CA backup
  CA configuration
  root and intermediate certificates
  CA and provisioner private keys

Surviving sandbox servers
  sandbox application state
  sandbox-local etcd
  sandbox APISIX configuration
  sandbox leaf certificate and private key
  trusted Step CA roots
```

The production database may remain on its existing WireGuard-connected
database server, or it may be restored from a database backup. The important
property is that the replacement cluster sees the same durable production
state.

The Step CA backup is produced by `ca_bkup.sh` and restored by
`ca_restore.sh`.

### Replaceable State

The following central state may be rebuilt:

```text
Swarm nodes
Swarm services
central etcd
central APISIX configuration
central gateway leaf certificates
Redis queues
service-discovery output
public TLS certificate storage
```

Central etcd is not the authoritative record of live sandboxes. The production
database is the authoritative source from which central sandbox proxy routes
can be replayed.

## Safety Invariants

Every planned deployment and disaster recovery must preserve these invariants.

### Only One Central Cluster May Write to the Production Database

The blue and green clusters must never run database-writing services
concurrently.

Stopping application traffic is not sufficient. The old cluster must be
fenced from the production database, and its database or connection-pool
sessions must be drained or terminated before the replacement cluster is
allowed to connect.

This is the main cutover boundary. Before it, rollback is simple. After it, the
green cluster owns production database access.

### The Production CA Identity Must Not Change

Existing sandboxes trust the production Step CA. A replacement cluster must
restore that CA rather than initialize a new production CA.

A new central gateway leaf certificate is safe because it is signed by the
same restored CA. A leaf certificate signed by a newly initialized CA would be
rejected by every existing sandbox.

The production CA volume must be restored before deploying
`swarm_service.yml`, because `ca_restore.sh` intentionally refuses to overwrite
an existing volume.

### External Test Resources Must Be Removed Before Test Records

Test sandboxes, Proxmox VMs, buckets, and other externally provisioned
resources must be torn down before clearing the test database.

The database contains the information required to find and delete those
resources. Clearing it first can leave orphaned infrastructure.

### Traffic Moves Last

Public traffic must not move to the green cluster until:

- production database access is working;
- the central gateway is healthy;
- its Step CA client certificate is registered in APISIX;
- existing sandbox proxy routes have been replayed; and
- representative existing sandboxes pass end-to-end checks.

DNS or Cloudflare origin changes are the final activation step, not a mechanism
for discovering whether green is ready.

## Shared Replacement Flow

Both blue/green deployment and disaster recovery converge on the following
sequence:

```text
Prepare replacement servers
        |
Restore the production Step CA
        |
Deploy swarm_service.yml with production configuration
        |
Fence the old cluster from the production database
        |
Connect the replacement cluster to the production database
        |
Allow production services to initialize
        |
Rebuild central mTLS and sandbox proxy state
        |
Validate existing users and sandboxes
        |
Move public traffic
```

The planned and disaster paths differ mainly in how much validation can happen
before the database ownership transfer.

## Planned Blue/Green Deployment

### Phase 1: Validate the New Release in Isolation

Deploy the complete release on fresh servers using:

- a test domain;
- a test database;
- a test Step CA; and
- dedicated test Proxmox or other sandbox infrastructure.

Run representative integration tests across the whole lifecycle, including:

- user authentication;
- sandbox provisioning;
- central-to-sandbox mTLS;
- certificate renewal;
- background jobs;
- sandbox deletion; and
- external-resource teardown.

This phase proves that the new repository version works as a system. It does
not yet prove compatibility with live production state.

### Phase 2: Remove Test State

First delete test sandboxes and their external resources through the normal
application lifecycle.

After teardown is confirmed, remove the test database and test CA state. The
green servers may then be prepared for production without carrying test
identity or routing data into the production cutover.

### Phase 3: Prepare Green for Production

Configure green with the real production domain and production deployment
configuration.

Restore the latest production Step CA backup with `ca_restore.sh`, then deploy
`swarm_service.yml`.

Public certificates may be issued before the production A record points at
green because the repository uses DNS-based certificate validation. This
allows the public TLS layer to be prepared without exposing green to users.

Production database access must remain disabled during this preparation. Some
services will not become fully ready without the database. In particular, the
central gateway obtains its private CA token through `rq_api`, and `rq_api`
initialization requires database access. Green must therefore not be declared
ready merely because its containers have started.

Avoid CA rotation, provisioner changes, or unrelated production identity
changes while blue and green overlap.

### Phase 4: Enter the Cutover Window

Place blue into a clear maintenance state so users receive a predictable
response instead of unrelated frontend and API failures.

Stop blue database-writing services, fence blue from the production database,
and confirm that its database and connection-pool sessions are gone. Cutting a
WireGuard path alone may leave server-side sessions or transactions alive for
some time, so database-side verification is required.

Only after blue has released database ownership may green be connected.

### Phase 5: Activate Green Internally

Allow green services to initialize against the production database. If the
release requires a database migration, it must run once under controlled
ownership before normal concurrent services are released.

The central gateway will obtain a new leaf certificate from the restored Step
CA and register `gateway-mtls-client` in the new central APISIX/etcd.

Run `sandbox_proxy_restore.sh` after the central gateway and provisioning
service are ready. It reads successful live sandbox records from the production
database and recreates their central APISIX routes. It does not provision new
VMs, create new lifecycle records, or modify sandbox ownership.

Validate green directly before changing public traffic. Tests must include:

- production authentication;
- a normal API operation;
- central APISIX readiness;
- presence of the central mTLS client certificate;
- presence of replayed sandbox routes; and
- end-to-end access to representative existing sandboxes.

### Phase 6: Move Public Traffic

Update the Cloudflare origin or production DNS record only after all internal
readiness gates pass.

Keep blue available in maintenance mode during the drain period, but do not
restore its database access. Existing connections and cached DNS answers may
continue reaching blue briefly.

When green is stable and traffic has drained, retire blue.

## Disaster Recovery

The disaster path assumes:

- the central Swarm servers and their local volumes are unavailable;
- the production database is still available or has been restored;
- the production Step CA backup is available;
- Proxmox and existing sandbox servers survived; and
- the operator still has the deployment secrets and external-provider access
  needed to create a replacement cluster.

### Phase 1: Build a Replacement Central Cluster

Prepare fresh Swarm servers and reconnect the required infrastructure
networks. Do not create a new production CA.

Restore the production Step CA with `ca_restore.sh` before deploying
`swarm_service.yml`.

Reconnect the production database only after confirming that the failed
cluster can no longer write to it. If the old servers might return, fence their
WireGuard peer or database access explicitly.

### Phase 2: Rebuild Central Services

Deploy `swarm_service.yml` using the same production domain and durable
production configuration.

Normal service discovery rebuilds routes for services running inside the new
Swarm. The central gateway obtains a new leaf certificate from the restored CA
and recreates its APISIX certificate objects.

The central sandbox routes are different: they are not discovered from Swarm
services and are not restored automatically by APISIX. They must be replayed
from the production database with `sandbox_proxy_restore.sh`.

### Phase 3: Recover Existing Sandbox Connectivity

The proxy restore process reconstructs each live route from:

- the current sandbox owner;
- the sandbox node ID;
- its stored upstream address and port; and
- its stored routing credentials.

Every reconstructed route references the newly registered
`gateway-mtls-client`. Because that certificate is signed by the restored
production CA, surviving sandbox gateways trust it.

If a sandbox leaf certificate expired during the outage, its existing
certificate and private key can still authenticate an after-expiry renewal
because the production `admin` provisioner enables
`allowRenewalAfterExpiry`. Restarting or otherwise triggering the sandbox
gateway renewal flow allows it to renew and republish
`sandbox-mtls-server` into its surviving local etcd.

This recovery depends on the sandbox retaining its leaf certificate and
private key. A sandbox that also lost its local certificate state requires
fresh enrollment and is outside this central-cluster recovery path.

### Phase 4: Validate and Restore Traffic

Validate authentication, database operations, central APISIX state, and
multiple existing sandboxes before changing DNS or the Cloudflare origin.

Move public traffic only when the replacement cluster satisfies the same
readiness gates as a planned green deployment.

## APISIX and mTLS Reconstruction

The replacement cluster rebuilds two separate parts of central state.

### Central Gateway Certificate State

The central gateway startup and renewal flow recreates:

```text
gateway-mtls-client
gateway-ssl-ca
```

These objects are written into the new central APISIX/etcd. The old central
gateway leaf certificate does not need to be preserved.

### Existing Sandbox Route State

`sandbox_proxy_restore.sh` recreates:

```text
sandbox-<node_id> routes
host and upstream mapping
owner authorization
WOPI authorization
gateway-mtls-client reference
upstream TLS verification
```

The database contains the authoritative replay inputs. The restore script
reuses the normal provisioning route builder so recovery and new provisioning
produce the same APISIX configuration.

## Public TLS and DNS

Public browser TLS and private Step CA mTLS are separate.

DNS-based public certificate validation can complete before the production A
record points to green. This prepares green's browser-facing certificate but
does not make the application ready.

For DNS-only records, clients may continue using cached blue addresses until
the record TTL expires. For Cloudflare-proxied records, users resolve
Cloudflare addresses and the record change primarily moves Cloudflare's origin.
In both cases, blue should remain in maintenance mode during the drain period.

## Rollback Boundaries

### Before Database Ownership Transfer

Rollback is simple. Blue still owns the production database and public traffic.
Green can be discarded or returned to testing.

### After Green Connects but Before It Writes

Fence green, verify that its database sessions are gone, reconnect blue, and
leave public traffic unchanged.

### After Green Writes or Migrates the Database

Rollback is safe only if the blue application version is compatible with the
current database schema and data.

The order must be:

```text
Stop and fence green
Verify green database sessions are gone
Confirm blue/schema compatibility
Reconnect blue
Restore public traffic to blue if it had moved
```

Blue and green must never overlap as production database writers during
rollback.

## Backup Limitations

`ca_bkup.sh` archives Step CA configuration, secrets, and certificates, but not
the Step CA database.

This is sufficient to restore CA identity, signing, provisioner configuration,
root rotation state, and certificate renewal. It does not preserve issuance
history or certificate revocation records.

After a CA restore, a certificate that had previously been revoked is no
longer known to the replacement CA as revoked. This is especially important
because after-expiry renewal is enabled. The operational recovery benefit and
the loss of revocation history must be treated as an explicit design tradeoff.

## Completion Criteria

A blue/green deployment or disaster recovery is complete only when:

- exactly one central cluster has production database access;
- the production Step CA identity is unchanged;
- the central gateway mTLS certificate is present;
- live sandbox proxy routes have been replayed;
- representative existing sandboxes work in both mTLS directions;
- authentication and normal production APIs work;
- public traffic reaches the replacement cluster;
- the old cluster is fenced or retired; and
- rollback feasibility has been consciously closed or retained.
