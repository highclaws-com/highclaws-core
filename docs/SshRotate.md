# SSH Credential Rotation

This runbook adds a “new” SSH credential while keeping the old credential
working. It applies to the administrative SSH credential used for Swarm nodes,
Proxmox hosts and the database host.

The local `secrets/` directory is the source of truth for credentials that are
distributed to hosts. Fetch generated PVE credentials separately when they
need to be refreshed locally.

## Credential model

The **old credential** is the credential currently used by administration and
already authorized on the hosts.

The **“new” credential** is the replacement credential being introduced.

Keep both credentials available during the whole rotation:

- Keep both private keys in the local provisioning directory.
- Keep both public keys authorized on every host.
- Use the old credential to install and test the “new” public key.
- Switch configuration to the “new” credential only after its access works.

The old credential is the rollback path. Removing it is a separate cleanup
operation after the rotation has been verified.

## Back up production state

Back up local secrets, the Step CA volume, PostgreSQL and the model-pool
configuration before changing credentials.

```sh
hc admin backup --all
```

Keep the generated backup files until the rotation is complete.

## Create the “new” key pair

Create the “new” private and public key files in the local provisioning
directory. Use the key type and size required by the current deployment policy.

Confirm that the public key matches the private key before installing it.

Leave the old key files unchanged.

## Authorize the “new” public key

Using the old credential, add the “new” public key alongside the old public key
on every configured:

- Swarm node
- Proxmox host
- Database host

Test the “new” credential against every host before changing the local host
configuration. A successful test must identify the remote host and must use
the “new” private key explicitly.

## Switch local host configuration

Change the `ssh_key` value for the Swarm, PVE and database entries in
`secrets/cli.json` from the old key path to the “new” key path.

Test the administrative commands that connect to each host. Keep the old
public key authorized while these tests run.

## Refresh generated PVE credentials when needed

Some PVE credentials are generated on the PVE host. To refresh those files in
the local source-of-truth directory, run:

```sh
hc admin pve --fetch-secrets
```

This operation fetches generated PVE material into the local `secrets/`
directory. It does not distribute the bundle to Swarm or the database host.

## Distribute the local bundle

Upload the local `secrets/` directory to every Swarm node and the database
host:

```sh
hc admin deploy --secrets
```

This command uses the local bundle. It does not fetch from PVE. Run the PVE
fetch separately first when those generated files need refreshing.

## Refresh services using the bundle

Force-update Swarm services that use host bind mounts so they reload the local
bundle:

```sh
hc admin deploy --bind-mount-services
```

This refreshes Swarm service containers. It does not restart sandbox VMs or
change database data or Step CA data.

## Verify the rotation

Verify all of the following:

- The “new” credential connects to every configured host.
- The old credential remains authorized.
- Swarm services using the provisioning bundle can read the “new” public key.
- A new provisioning operation uses the “new” public key.
- Existing sandboxes remain available.
- Database access remains available.
- Step CA access remains available.

## Roll back

If the “new” credential fails, change `secrets/cli.json` back to the old key
path and use the old credential for administration. Keep the “new” public key
authorized until the failure is understood.

Do not remove the old credential as part of the initial rotation.
