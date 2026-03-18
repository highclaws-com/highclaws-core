import os
import boto3
from botocore.config import Config

from task_utils import update_job_meta, parse_spec_configs, new_node_name

spec_cfg_path = os.getenv('SPEC_CONFIGS', "/cloud-init/specs.ini")
s3_secrets_ini_path = os.getenv('S3_SECRET_INI', "/secrets/s3.ini")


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
    return s3_resource, s3_specs


def task_provision_s3_bucket(tier, provider='r2'):
    update_job_meta("progress", "Connecting S3")
    try:
        s3_resource, s3_specs = connect_bucket(tier, provider)

        update_job_meta("progress", "Creating bucket")
        while True:
            bucket_name = new_node_name('sandbox-')
            bucket = s3_resource.Bucket(bucket_name)
            try:
                bucket.create()
                break
            except Exception:
                # Bucket might already exist
                pass

        return dict(
            bucket_name=bucket_name,
            provider=provider,
            tier=tier,
            **s3_specs
        )

    except Exception as e:
        update_job_meta("progress", str(e))


def task_teardown_s3_bucket(provider, bucket_name, **kwargs):
    update_job_meta("progress", "Connecting S3")
    try:
        s3_resource, _ = connect_bucket(kwargs.get('tier'), provider)
        bucket = s3_resource.Bucket(bucket_name)

        update_job_meta("progress", "Deleting bucket files")
        # filter().delete() handles batching and pagination automatically
        folder_name = bucket_name + "/"
        bucket.objects.filter(Prefix=folder_name).delete()

        update_job_meta("progress", "Deleting bucket")
        bucket.delete()

        return {"status": "destroyed", "name": bucket_name}

    except Exception as e:
        update_job_meta("progress", str(e))


if __name__ == "__main__":
    import time
    bucket = task_provision_s3_bucket('storage_low_tier1')
    if bucket:
        print('deleting in 5 sec...')
        time.sleep(5)
        task_teardown_s3_bucket(**bucket)
