# Backup and Restore

This document describes the sandbox filesystem backup and restore lifecycle,
including the database ownership rules for reusable S3 storage.

## Safety invariants

The implementation must preserve these invariants:

1. A JuiceFS S3 prefix may be claimed by at most one restore attempt at a time.
2. Starting a restore must not delete or mutate the source backup.
3. If any later provisioning step fails, the source `ProvisionBkt` claim returns
   to `success` and the S3 prefix remains intact.
4. Deleting an incomplete restore provision must never run S3 teardown for the
   shared prefix.
5. A shared recovery prefix is deleted only after the restore provision is
   complete or through the explicit orphan-storage deletion endpoint.

The fourth invariant is important even though failed RQ jobs release the database
claim. Database rollback cannot restore objects that an asynchronous S3 teardown
has already deleted.

## Filesystem layout

Each sandbox uses two JuiceFS metadata databases in the local Redis service:

- Redis DB 1 is the user-facing lower filesystem.
- Redis DB 2 is the durable backup filesystem.

The user-facing `/mnt/jfs` mount uses `/lower` and the custom `--no-upload`
option. Normal sandbox writes therefore remain local and do not immediately
generate object-storage traffic.

The `/mnt/jfs-bkup` mount uses `/snapshot/bkup`, enables writeback, and is allowed to
upload to S3. Only the backup service writes through this mount.

## Initial filesystem setup

Compose starts the JuiceFS services in this order:

1. `jfs_redis` becomes healthy.
2. `jfs_format_or_recover` formats new metadata or loads a recovery snapshot.
3. `jfs_init` prepares the working and backup trees.
4. `jfs_mount` and `jfs_mount_bkup` mount the runtime filesystems.
5. `sandbox_bkup` starts after both mounts are healthy.

For a new sandbox, `format_or_recover.sh` formats DB 1 using the assigned S3
bucket and prefix and copies the empty metadata to DB 2. For a restore, it
downloads `mummy/metadata.json` once and loads the same `/bkup` tree into both
databases. If either load fails, the next attempt repeats both loads.

In DB 2, `jfs_init` moves `/bkup` to `/snapshot/bkup` and clones it to `/lower`.
This frozen copy keeps references to the restored objects as backups change.
In DB 1, it renames `/bkup` to `/lower`, so the working quota counts each file
once. A retry skips completed moves and an already published clone.

## Periodic backup

`sandbox_bkup` runs once when it starts and then waits
`SANDBOX_BKUP_INTERVAL_HOURS`, which defaults to four hours. It can also be
triggered through `POST /api/v1/trigger` or `SIGUSR1`.

Each cycle:

1. Reads the user's `quota.json` from the `sandbox-usage` bucket.
2. Runs an rsync dry-run from `/mnt/jfs` to `/mnt/jfs-bkup`.
3. Estimates storage and S3 operation usage.
4. Skips the backup if quota data is missing, invalid, or would be exceeded.
5. Runs rsync with `--delete`, making DB 2's `/snapshot/bkup` match DB 1's `/lower`.
6. Dumps only `/snapshot` from DB 2. JuiceFS makes that directory the snapshot
   root, so `/snapshot/bkup/disks` becomes `/bkup/disks` and `/lower` is excluded.
7. Uploads the dump to:

   ```text
   ${JFS_S3_KEY_NAME}/mummy/metadata.json
   ```

8. Updates the shared usage statistics under an S3 lock.

The metadata snapshot is uploaded only after the file sync succeeds. A prefix
without `mummy/metadata.json` is therefore not a usable recovery backup.

## Orphan storage and exclusive claims

Deleting a sandbox with `preserve_bkt=true` leaves its `ProvisionBkt` row in
`success` while the `Sandbox` row becomes `deleted`. The orphan-storage endpoint
lists this row as recoverable storage.

Preserving storage keeps the latest completed backup; it does not trigger a
final backup. Orphan backups are retained only while the user is entitled and
consume storage slots, not the monthly S3 dollar budget. See
[Two Independent Storage Limits](BillingAndQuota.md#two-independent-storage-limits).

Starting a restore calls `db_claim_orphan_bkt()`. Its single conditional SQL
update changes the source row from `success` to `claimed`. Concurrent requests
cannot claim the same row because only one update can match `status = 'success'`.

The provision jobs carry the claimed row in `release_claimed_on_failure`. If the
storage attach, VPS setup, or proxy setup fails, the failure callback changes the
source row from `claimed` back to `success`. Until that release occurs, the UI
does not offer the storage for another restore.

The restore provision also has its own `ProvisionBkt` row containing the same
`bucket_key` and a `mummy_metadata_url`. That URL identifies the row as a restore
attachment rather than a newly allocated prefix.

## Failed restore deletion rule

A restore can attach storage successfully and fail later. For example, the VPS
may finish Compose startup while the admission service is restarting, causing a
later provisioning step to fail.

Previously, deleting that failed provision invoked the normal
`task_teardown_s3_bucket()` function using the restore attachment row. It deleted
the shared prefix even though the source claim had been returned to `success`.
The database state still advertised an orphan backup, but its
`mummy/metadata.json` object no longer existed. A later restore then failed in
`jfs_format_or_recover` with `wget` exit code 8 and an S3 `NoSuchKey` response.

The deletion endpoint now treats a provision as incomplete when any existing
`ProvisionVPS`, `ProvisionBkt`, or `ProvisionProxy` row is not `success`. If the
incomplete provision's bucket result contains `mummy_metadata_url`, its database
row is soft-deleted without calling S3 teardown. The original prefix and snapshot
remain untouched, and the released source row can be claimed again.

This exception is deliberately narrow:

- It applies only to restore attachments.
- It applies only while the provision chain is incomplete.
- It does not change exclusive claim handling.
- It does not change teardown for newly allocated storage.
- It does not change teardown for completed sandboxes.

## Destructive operations

There are two paths that may delete S3 objects:

- normal teardown of a newly allocated prefix, or deletion of a completed
  sandbox when storage is not preserved;
- `DELETE /api/v1/orphan-bkt/{provision_id}`, which explicitly deletes orphan
  storage. The billing enforcer also calls it for users without an entitled
  subscription or with an exhausted free trial.

`task_teardown_s3_bucket()` deletes at most `S3_CLEANUP_OBJ_LIMIT` objects per
call. If more objects remain, it returns `cleanup`; the cleanup worker continues
deleting pages and finally changes the `ProvisionBkt` status to `deleted`.

Failed restore cleanup is excluded from both the initial S3 teardown and this
background cleanup path.

## Operational checks

Before relying on an orphan backup, verify:

- the source `ProvisionBkt` status is `success`, not `claimed`;
- `${bucket_key}/mummy/metadata.json` exists;
- the last backup finish timestamp is newer than the last backup start timestamp;
- the backup service did not skip the cycle because quota data was missing or
  exceeded;
- only one active restore refers to the orphan row.

Presigned recovery URLs are credentials. Logs and user-facing errors should not
print their query strings.
