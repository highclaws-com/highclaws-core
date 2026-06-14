#!/usr/bin/env python3
# /// script
# dependencies = ["boto3>=1.42.70"]
# ///
import argparse
import json
import subprocess
import sys

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


DEFAULT_CONTAINER = "db_1-db-1"
TIMEOUT_SECONDS = 30


def parse_result(row: dict) -> dict:
    result = row.get("result")
    if isinstance(result, dict):
        return result
    if isinstance(result, str) and result.strip():
        return json.loads(result)
    raise ValueError("missing ProvisionBkt.result")


def s3_client_for(result: dict):
    required = ["s3_access_key", "s3_secret_key", "s3_endpoint_url"]
    missing = [key for key in required if not result.get(key)]
    if missing:
        raise ValueError(f"missing S3 fields: {', '.join(missing)}")

    return boto3.client(
        service_name="s3",
        aws_access_key_id=result["s3_access_key"],
        aws_secret_access_key=result["s3_secret_key"],
        endpoint_url=result["s3_endpoint_url"],
        region_name=result.get("region") or "auto",
        config=Config(
            signature_version=result.get("signature_ver") or "s3v4",
            connect_timeout=TIMEOUT_SECONDS,
            read_timeout=TIMEOUT_SECONDS,
            retries={"max_attempts": 2},
        ),
    )


def bucket_key_exists(result: dict, s3_client=None) -> tuple[bool, str | None]:
    bucket_name = result.get("bucket_name")
    bucket_key = result.get("bucket_key")
    if not bucket_name or not bucket_key:
        raise ValueError("missing bucket_name or bucket_key")

    prefix = bucket_key.rstrip("/") + "/"
    try:
        if s3_client is None:
            s3_client = s3_client_for(result)
        res = s3_client.list_objects_v2(
            Bucket=bucket_name,
            Prefix=prefix,
            MaxKeys=1,
        )
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "ClientError")
        return False, code

    return bool(res.get("KeyCount", 0)), None


def main() -> int:
    example = (
        "Example: "
        f"UV_CACHE_DIR=/tmp/uv uv run {sys.argv[0]} "
        '"postgresql://${DB_USER}:${DB_PASS}@db:5432/backend_db"'
    )
    p = argparse.ArgumentParser(
        description='Scan deleted rows from the DB "ProvisionBkt" table for orphan R2 bucket keys.',
    )
    p.add_argument("sql_link")
    p.add_argument("--container", default=DEFAULT_CONTAINER)
    p.add_argument("--same-s3-credentials", action="store_true")
    if any(arg in ("-h", "--help") for arg in sys.argv[1:]):
        p.print_help()
        print()
        print(example)
        return 0
    args = p.parse_args()

    query = """
    COPY (
      SELECT row_to_json(t)
      FROM (
        SELECT id, provision_id, status, result
        FROM "ProvisionBkt"
        WHERE status = 'deleted'
        ORDER BY id
      ) AS t
    ) TO STDOUT;
    """

    proc = subprocess.Popen(
        [
            "docker", "exec", args.container, "psql", "-d", args.sql_link,
            "-v", "ON_ERROR_STOP=1", "-X", "-q", "-t", "-A", "-c", query,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    scanned_ids = []
    orphan_ids = []
    missing_ids = []
    error_ids = []
    skipped_ids = []
    shared_s3_client = None

    assert proc.stdout is not None
    for line in proc.stdout:
        if not line.strip():
            continue
        row = json.loads(line)
        row_id = row["id"]
        try:
            result = parse_result(row)
            provider = result.get("provider")
            if provider != "r2":
                skipped_ids.append(row_id)
                print(f"SKIP row #{row_id}: provider={provider!r}", flush=True)
                continue

            scanned_ids.append(row_id)
            s3_client = None
            if args.same_s3_credentials:
                if shared_s3_client is None:
                    shared_s3_client = s3_client_for(result)
                s3_client = shared_s3_client
            exists, error = bucket_key_exists(result, s3_client)
            label = "ORPHAN" if exists else "MISSING"
            print(
                f'{label} row #{row_id}: {result.get("bucket_name")}/{result.get("bucket_key")}',
                flush=True,
            )
            print(f'  provision_id: {row.get("provision_id")}', flush=True)
            print(f'  endpoint: {result.get("s3_endpoint_url")}', flush=True)
            if error:
                print(f"  s3_error: {error}", flush=True)
            if exists:
                orphan_ids.append(row_id)
            else:
                missing_ids.append(row_id)
        except Exception as exc:
            error_ids.append(row_id)
            print(f"ERROR row #{row_id}: {type(exc).__name__}: {exc}", flush=True)

    stderr = proc.stderr.read() if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(stderr.strip() or "psql failed")

    print("\n=== Scan summary ===", flush=True)
    print(f"scanned_r2_deleted_rows: {len(scanned_ids)}", flush=True)
    print(f"orphan_bucket_key_rows: {len(orphan_ids)}", flush=True)
    print(f"missing_bucket_key_rows: {len(missing_ids)}", flush=True)
    print(f"skipped_non_r2_rows: {len(skipped_ids)}", flush=True)
    print(f"error_rows: {len(error_ids)}", flush=True)
    if orphan_ids:
        print(f"orphan_provisionbkt_row_ids: {', '.join(map(str, orphan_ids))}", flush=True)
    if error_ids:
        print(f"error_provisionbkt_row_ids: {', '.join(map(str, error_ids))}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
