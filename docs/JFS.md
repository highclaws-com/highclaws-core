# JuiceFS Backup And Restore

The sandbox gives users a normal writable filesystem at `/mnt/jfs`, but we do not
want ordinary sandbox writes to directly become R2/S3 writes. A user can create
temporary files, rewrite the same data repeatedly, or generate many tiny updates.
If that goes through a normal JuiceFS upload path, our object storage bill becomes
controlled by user write behavior.

The design is therefore split into two layers: a smooth local write layer for the
user, and a controlled durable backup layer for us.

The user-facing layer is `/mnt/jfs`. It is backed by Redis DB `/1`, uses the
JuiceFS subdir `/lower`, and is mounted with our custom `--no-upload` mode. This
is why we maintain a JuiceFS fork at `ghcr.io/highclaws-com/juicefs-fork:latest`:
upstream JuiceFS does not have a mode that allows normal local writes while
guaranteeing that newly written blocks are not uploaded to object storage.

The backup layer is `/mnt/jfs-bkup`. It is backed by Redis DB `/2`, uses the
JuiceFS subdir `/bkup`, and is the only mount that is allowed to upload to R2/S3.
Sandbox services should never write here directly.

The backup service, `sandbox_bkup`, is the bridge between those two layers. It
runs forever, normally every 4 hours, and syncs the current `/mnt/jfs` state into
`/mnt/jfs-bkup`. After the sync, it dumps the backup metadata from Redis DB `/2`
and uploads it to:

```text
${JFS_S3_KEY_NAME}/mummy/metadata.json
```

This is what saves the bill. Users can write smoothly to local `/mnt/jfs` without
an average write-rate limit. Churn that disappears before a backup cycle does not
become object-storage traffic. The only billable path is the periodic backup path,
which we control.

`sandbox_bkup` also gives us the right place to account for cost. Its rsync
dry-run stats can be accumulated into an internal per-user usage bar. Those stats
are not a user-facing bill estimate; they are our abuse-control signal. If a user
is exploiting the service and approaches the per-user R2 budget we decide, we can
stop backing up that sandbox instead of slowing every normal filesystem write.

Restore is based on the last successful backup, not on the volatile lower layer.
When a sandbox is moved to a fresh VPS, provisioning attaches the existing bucket
and passes a presigned `MUMMY_METADATA_URL` for
`${bucket_key}/mummy/metadata.json`. The new VPS loads that metadata into Redis DB
`/1`, sees the saved `/bkup` tree, clones it back to `/lower`, and then seeds
Redis DB `/2` from the same recovered state. After that, `/mnt/jfs` contains the
restored user files and future writes again go through the local no-upload layer.

The important invariants are simple:

- user-facing services use `/mnt/jfs`, not `/mnt/jfs-bkup`
- `/mnt/jfs` must stay mounted with `--no-upload`
- `/mnt/jfs-bkup` is the controlled upload-capable path
- `mummy/metadata.json` must be produced from Redis DB `/2`
- `jfs_init` must not destructively rerun while runtime mounts are live

Relevant files: `sandbox_server.yml`, `app/jfs_mount/*.sh`,
`app/sandbox_bkup/backup.py`, and `app/rq_provision/task_provision_s3.py`.
