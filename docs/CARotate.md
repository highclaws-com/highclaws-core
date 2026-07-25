# Root CA Rotation Runbook (Zero-Downtime)

This document outlines the step-by-step procedure to perform a zero-downtime
rotation of the internal Step CA Root Certificate across the Swarm cluster and
all external Sandboxes.

## Step 1: Create the New Root CA

**Command (Swarm):**
```sh
./scripts/ca_root_rotate.py swarm --create
```

**Verify:**
```sh
./scripts/ca_root_rotate.py swarm --list
```

Check the output for the newly created root. It should show `"active": false`
and the `expires` timestamp should be exactly 10 years (87600h) from now.

## Step 2: Distribute the Expanded Trust Bundle

Before we can begin issuing certificates with the new root, all nodes must be
updated to trust *both* the old and the new roots.

> [!TIP]
> In production, sandboxes will organically pull the new trust bundle the next
> time their certificate renewal daemon runs. The commands below are provided
> specifically to expedite a **fire drill**, bypassing the wait time.

**Command (Swarm):**
```sh
./scripts/ca_root_rotate.py swarm --force-update-trust-or-renew-certs
```

**Command (Sandbox - Fire Drill Only):**
```sh
./scripts/ca_root_rotate.py sandbox --force-update-trust-or-renew-certs
```

**Verify (Swarm):**
```sh
./scripts/ca_root_rotate.py swarm --show-trust-bundle
```

**Verify (Sandbox):**
```sh
./scripts/ca_root_rotate.py sandbox --show-trust-bundle
```

Check the output and look at the `to:` (expiry) times. You should see both
the old root's expiry time and the new root's 10-year expiry time, confirming
that the gateways now trust both roots.

## Step 3: Activate the New Root for Signing

> [!WARNING]
> You must wait until ALL gateways and sandboxes have successfully updated
> their trust bundles (Step 2) before activating the new root.
>
> In a production environment where trust bundles are updated organically via
> the background daemon, you should wait at least **24 hours** (or slightly
> longer) since the leaf certificates have a 24-hour expiry. This guarantees
> that all active nodes have run their renewal daemon at least once and pulled
> down the new trust bundle.

1. Grab the SHA256 fingerprint of the newly created root:
```sh
./scripts/ca_root_rotate.py swarm --list
```

2. Tell the CA to activate it:
```sh
./scripts/ca_root_rotate.py swarm --activate <NEW_ROOT_HASH>
```

**Verify:**
```sh
./scripts/ca_root_rotate.py swarm --list
```
Ensure the new root now shows `"active": true` and the old root shows
`"active": false`.

## Step 4: Restart Caching Services

> [!CAUTION]
> `rq_api` caches the Root CA fingerprint on boot. You must restart it so it
> can hand out the new fingerprint to booting gateways, otherwise they will fail
> verification and crash.

**Command (Swarm):**
```sh
docker service update --force --update-order stop-first swarm-1_rq_api
```

**Verify:**
```sh
docker service ps swarm-1_rq_api
```

Check that the newly spawned tasks have successfully reached the `Running`
state without errors.

## Step 5: Renew Gateway Leaf Certificates

> [!TIP]
> Just like Step 2, in a production scenario, you do not need to manually run
> this. You should simply wait for the gateways to naturally hit their
> expiration threshold, at which point the background daemon will automatically
> renew them against the new active root.

**Command (Swarm):**
```sh
./scripts/ca_root_rotate.py swarm --force-update-trust-or-renew-certs
```

**Command (Sandbox - Fire Drill Only):**
```sh
./scripts/ca_root_rotate.py sandbox --force-update-trust-or-renew-certs
```

**Verify (Anywhere):**
```sh
./scripts/inspect_cert.sh <SANDBOX_DOMAIN> <SANDBOX_DOMAIN>
```

Look for the `issuer` matching the new intermediate CA, and verify that the
`notBefore` timestamp reflects the time of the recent restart.

*(Optional) Establish a dummy mTLS connection as a final sanity check:*
```sh
./scripts/ca_root_rotate.py swarm --verify <NEW_ROOT_HASH> <SANDBOX_DOMAIN>:10004
```

## Step 6: Decommission the Old Root

> [!NOTE]
> It is safer to leave it in the trust bundle until it naturally expires.

**Command (Swarm):**
```sh
./scripts/ca_root_rotate.py swarm --remove <OLD_ROOT_HASH> --force
```
