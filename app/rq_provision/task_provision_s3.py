import os
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from task_utils import update_job_meta, parse_spec_configs

spec_cfg_path = os.getenv('SPEC_CONFIGS', "/cloud-init/specs.ini")
s3_secrets_ini_path = os.getenv('S3_SECRET_INI', "/secrets/s3.ini")
project_bucket_name = os.getenv("PROJECT_BUCKET_NAME", "test-bucket")


def connect_bucket(tier, provider):
    s3_secrets = parse_spec_configs(s3_secrets_ini_path, provider)
    s3_specs = parse_spec_configs(spec_cfg_path, f'{provider}.{tier}')
    s3_resource = boto3.resource(
        service_name='s3',
        aws_access_key_id=s3_secrets['s3_access_key'],
        aws_secret_access_key=s3_secrets['s3_secret_key'],
        endpoint_url=s3_secrets['s3_endpoint_url'],
        region_name=s3_specs['region'],
        config=Config(signature_version=s3_specs['signature_ver'])
    )
    return s3_resource, s3_specs, s3_secrets


def task_attach_s3_bucket(bucket_key, tier, provider='r2', **_vars):
    update_job_meta("progress", f"Attaching storage {bucket_key}")

    s3_resource, s3_specs, s3_secrets = connect_bucket(tier, provider)

    # Generate presigned URL for the metadata snapshot
    s3_client = s3_resource.meta.client
    mummy_metadata_key = f"{bucket_key}/mummy/metadata.json"
    mummy_metadata_url = s3_client.generate_presigned_url(
        ClientMethod='get_object',
        Params={'Bucket': project_bucket_name, 'Key': mummy_metadata_key},
        ExpiresIn=3600
    )

    update_job_meta("progress", "Attached storage successfully")
    return dict(
        bucket_name=project_bucket_name,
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
        bucket_name = project_bucket_name
        try:
            bucket = s3_resource.Bucket(bucket_name)
            bucket.create()
        except ClientError as e:
            update_job_meta("progress", f"Bucket creation: {e.response['Error']['Code']}")
            pass

        update_job_meta("progress", "Creating key")
        user_uid = _vars['meta']['user_uid']
        provision_id = _vars['meta']['provision_id']
        # jfs does not support "/" in a key, also, only alphabet, number and dash
        # are allowed, and the length should be 3 to 63 characters.
        bucket_key = f'user{user_uid}-{provision_id}'
        try:
            bucket.put_object(Key=bucket_key + '/')
        except ClientError as e:
            update_job_meta("progress", f"Key creation: {e.response['Error']['Code']}")
            pass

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


def task_teardown_s3_bucket(tier, provider, bucket_name, bucket_key, **kwargs):
    update_job_meta("progress", "Connecting S3")
    try:
        s3_resource, _, _ = connect_bucket(tier, provider)
        bucket = s3_resource.Bucket(bucket_name)

        update_job_meta("progress", "Deleting bucket files")
        # filter().delete() handles batching and pagination automatically
        folder_name = bucket_key + "/"
        bucket.objects.filter(Prefix=folder_name).delete()

        return {"status": "destroyed", "name": bucket_key}

    except Exception as e:
        errmsg = f"{type(e).__name__}: {str(e)}"
        update_job_meta("progress", errmsg)


if __name__ == "__main__":
    import time
    bucket = task_provision_s3_bucket('sandbox_low_tier1')
    if bucket:
        print('deleting in 5 sec...')
        time.sleep(5)
        task_teardown_s3_bucket(**bucket)
