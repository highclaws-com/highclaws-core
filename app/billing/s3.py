import json
import os
from datetime import timezone

import boto3
import botocore.exceptions


S3_ENDPOINT = os.environ.get("S3_ENDPOINT")
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
USAGE_BUCKET_NAME = os.environ.get("USAGE_BUCKET_NAME", "sandbox-usage")


def create_usage_bucket_if_missing():
    s3_client = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    )

    status = {"ok": False, "bucket": USAGE_BUCKET_NAME, "newly_created": False}
    try:
        s3_client.create_bucket(Bucket=USAGE_BUCKET_NAME)
        status["ok"] = True
        status["newly_created"] = True
    except Exception as e:
        if isinstance(e, botocore.exceptions.ClientError) and e.response["Error"]["Code"] in (
            "BucketAlreadyOwnedByYou",
            "BucketAlreadyExists",
        ):
            status["ok"] = True
        else:
            status["error"] = f"{type(e).__name__}: {e}"

    return status


def publish_s3_quota_file(uid, sub_id, month_start, month_end, monthly_quota__s3_cents):
    s3_client = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    )

    # convert Python-favor datetime format to Canonical UTC
    start_str = month_start.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    end_str = month_end.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    # Sandbox computes actual cost from raw metrics using R2 pricing and
    # compares against this budget directly.
    quota_data = {
        "sub_id": sub_id,
        "month_start": start_str,
        "month_end": end_str,
        "monthly_quota__s3_cents": monthly_quota__s3_cents,
    }

    quota_key = f"user{uid}/quota.json"

    print(f"[publish] {quota_key}", flush=True)
    print(json.dumps(quota_data, indent=2), flush=True)

    s3_client.put_object(
        Bucket=USAGE_BUCKET_NAME,
        Key=quota_key,
        Body=json.dumps(quota_data, indent=2)
    )


def query_s3_usage_cents(uid, sub_id, month_start, month_end):
    s3_client = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    )

    start_ts = month_start.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stats_key = f"user{uid}/sub-{sub_id}_{start_ts}-stats.json"
    print(f"[fetch] {stats_key}", flush=True)

    try:
        resp = s3_client.get_object(Bucket=USAGE_BUCKET_NAME, Key=stats_key)
        stats = json.loads(resp["Body"].read().decode("utf-8"))

        print(json.dumps(stats, indent=2), flush=True)

    except botocore.exceptions.ClientError as e:
        if e.response['Error']['Code'] == 'NoSuchKey':
            return 0
        raise

    # Cost is computed by sandbox_bkup which has the actual metrics.
    return stats.get("used_s3_cents", 0)


def mock_s3_usage(uid, sub_id, month_start, used_s3_cents):
    s3_client = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    )

    start_ts = month_start.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stats_key = f"user{uid}/sub-{sub_id}_{start_ts}-stats.json"
    stats = {"used_s3_cents": used_s3_cents}

    s3_client.put_object(
        Bucket=USAGE_BUCKET_NAME,
        Key=stats_key,
        Body=json.dumps(stats, indent=2)
    )

    return stats_key
