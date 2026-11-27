import os
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
import psycopg

from task_utils import (
    DB_URL,
    UserFacingError,
    get_all_s3_tiers,
    update_job_meta,
    parse_spec_configs,
)

SPEC_CFG_PATH = os.getenv('SPEC_CONFIGS', "/cloud-init/specs.ini")
S3_SECRETS_INI_PATH = os.getenv('S3_SECRET_INI', "/secrets/s3.ini")
PROJECT_BUCKET_NAME = os.getenv("PROJECT_BUCKET_NAME", "test-bucket")
S3_CLEANUP_OBJ_LIMIT = int(os.getenv("S3_CLEANUP_OBJ_LIMIT", "1000"))
S3_CLEANUP_DB_ROWS_LIMIT = int(os.getenv("S3_CLEANUP_DB_ROWS_LIMIT", "100"))
S3_CLEANUP_IDLE_INTERVAL = int(os.getenv("S3_CLEANUP_IDLE_INTERVAL", "60"))
S3_CLEANUP_ACTIVE_INTERVAL = float(os.getenv("S3_CLEANUP_ACTIVE_INTERVAL", "1"))


def connect_bucket(tier, provider):
    s3_secrets = parse_spec_configs(S3_SECRETS_INI_PATH, provider)
    s3_specs = parse_spec_configs(SPEC_CFG_PATH, f'{provider}.{tier}')
    s3_resource = boto3.resource(
        service_name='s3',
        aws_access_key_id=s3_secrets['s3_access_key'],
        aws_secret_access_key=s3_secrets['s3_secret_key'],
        endpoint_url=s3_secrets['s3_endpoint_url'],
        region_name=s3_specs['region'],
        config=Config(signature_version=s3_specs['signature_ver'])
    )
    return s3_resource, s3_specs, s3_secrets


def read_mummy_snapshot(tier, provider, bucket_name, bucket_key):
    s3_resource, _, _ = connect_bucket(tier, provider)
    try:
        resp = s3_resource.meta.client.head_object(
            Bucket=bucket_name,
            Key=f"{bucket_key}/mummy/metadata.json",
        )
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            return None
        else:
            raise
    return dict(
        etag=resp["ETag"],
        bkup_bytes=int(resp["Metadata"].get("bkup-bytes", 0)),
    )


def guard_snapshot_size(snapshot, tier_storage_gib):
    if snapshot is None:
        raise UserFacingError(
            "backup_snapshot_missing", "This storage has no completed backup."
        )
    if (bkup_bytes := snapshot["bkup_bytes"]) > tier_storage_gib * (1024 ** 3):
        raise UserFacingError(
            "backup_exceeds_tier_storage",
            f"Backup size ({bkup_bytes} bytes) exceeds "
            f"tier storage ({tier_storage_gib} GiB).",
        )
    return snapshot


def task_attach_s3_bucket(bucket_key, tier, provider='r2', **_vars):
    update_job_meta("progress", f"Attaching storage {bucket_key}")

    s3_resource, s3_specs, s3_secrets = connect_bucket(tier, provider)

    # Generate presigned URL for the metadata snapshot
    s3_client = s3_resource.meta.client
    mummy_metadata_key = f"{bucket_key}/mummy/metadata.json"
    mummy_metadata_url = s3_client.generate_presigned_url(
        ClientMethod='get_object',
        Params={'Bucket': PROJECT_BUCKET_NAME, 'Key': mummy_metadata_key},
        ExpiresIn=3600
    )

    update_job_meta("progress", "Attached storage successfully")
    return dict(
        bucket_name=PROJECT_BUCKET_NAME,
        bucket_key=bucket_key,
        provider=provider,
        tier=tier,
        mummy_metadata_url=mummy_metadata_url,
        **s3_specs,
        **s3_secrets
    )


def task_provision_s3_bucket(tier, provider='r2', **_vars):
    update_job_meta("progress", "Connecting S3")
    try:
        s3_resource, s3_specs, s3_secrets = connect_bucket(tier, provider)

        update_job_meta("progress", "Creating bucket")
        bucket_name = PROJECT_BUCKET_NAME
        try:
            bucket = s3_resource.Bucket(bucket_name)
            bucket.create()
        except ClientError as e:
            error_code = e.response['Error']['Code']
            update_job_meta("progress", f"Bucket creation: {error_code}")
            if error_code not in ("BucketAlreadyExists", "BucketAlreadyOwnedByYou"):
                raise

        update_job_meta("progress", "Creating key")
        user_uid = _vars['meta']['user_uid']
        provision_id = _vars['meta']['provision_id']
        # jfs does not support "/" in a key, also, only alphabet, number and dash
        # are allowed, and the length should be 3 to 63 characters.
        bucket_key = f'user{user_uid}-{provision_id}'
        bucket.put_object(Key=bucket_key + '/')

        return dict(
            bucket_name=bucket_name,
            bucket_key=bucket_key,
            provider=provider,
            tier=tier,
            **s3_specs,
            **s3_secrets
        )

    except Exception as e:
        errmsg = f"{type(e).__name__}: {str(e)}"
        update_job_meta("progress", errmsg)
        raise


def delete_s3_prefix_up_to_limit(s3_client, bucket_name, bucket_key, limit):
    prefix = bucket_key.rstrip("/") + "/"
    page = s3_client.list_objects_v2(
        Bucket=bucket_name,
        Prefix=prefix,
        MaxKeys=limit,
    )
    objects = page.get("Contents", [])

    if objects:
        response = s3_client.delete_objects(
            Bucket=bucket_name,
            Delete={"Objects": [{"Key": obj["Key"]} for obj in objects]},
        )
        if response.get("Errors"):
            return True

    return page.get("IsTruncated", False)


def task_teardown_s3_bucket(tier, provider, bucket_name, bucket_key, **kwargs):
    update_job_meta("progress", "Connecting S3")
    status = "cleanup"
    try:
        s3_resource, _, _ = connect_bucket(tier, provider)
        update_job_meta("progress", "Deleting bucket files")
        has_more = delete_s3_prefix_up_to_limit(
            s3_resource.meta.client, bucket_name, bucket_key, S3_CLEANUP_OBJ_LIMIT
        )
        status = "cleanup" if has_more else "deleted"

    except Exception as e:
        update_job_meta("progress", f"{type(e).__name__}: {e}")

    return {"status": status, "name": bucket_key}


def cleanup_s3(client):
    with psycopg.connect(DB_URL, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute('''
                SELECT id, result->>'bucket_name', result->>'bucket_key'
                FROM "ProvisionBkt"
                WHERE status = 'cleanup'
                LIMIT %s
            ''', (S3_CLEANUP_DB_ROWS_LIMIT,))

        rows = cur.fetchall()
        if rows:
            print(f"S3 cleanup candidates found: count={len(rows)}", flush=True)

        for rid, bucket_name, bucket_key in rows:
            try:
                has_more = delete_s3_prefix_up_to_limit(
                    client, bucket_name, bucket_key, S3_CLEANUP_OBJ_LIMIT
                )
                if not has_more:
                    cur.execute('''
                        UPDATE "ProvisionBkt" SET status = 'deleted'
                        WHERE id = %s AND status = 'cleanup'
                    ''', (rid,))
                print(f"S3 cleanup: key={bucket_key}, has_more={has_more}", flush=True)
            except Exception as e:
                print(f"S3 cleanup failed: key={bucket_key}, error={e}", flush=True)

        return bool(rows)


if __name__ == "__main__":
    provider = os.environ["CLOUD_INIT_SPEC_PROVIDER_S3"]
    tiers = get_all_s3_tiers(SPEC_CFG_PATH, provider)
    print(f"S3 cleanup patrol started: provider={provider}, tiers={tiers}", flush=True)
    while True:
        has_cleanup_rows = False
        for tier in tiers:
            try:
                s3_resource, _, _ = connect_bucket(tier, provider)
                has_cleanup_rows = cleanup_s3(s3_resource.meta.client) or has_cleanup_rows
            except Exception as e:
                print(f"S3 cleanup patrol failed: tier={tier}, error={e}", flush=True)
        interval = (
            S3_CLEANUP_ACTIVE_INTERVAL
            if has_cleanup_rows
            else S3_CLEANUP_IDLE_INTERVAL
        )
        time.sleep(interval)
