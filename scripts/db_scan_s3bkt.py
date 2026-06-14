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


DEFAULT_CONTAINER = "db_1-db-1"
TIMEOUT_SECONDS = 30


def psql_json_rows(container: str, sql_link: str, query: str):
    proc = subprocess.Popen(
        [
            "docker", "exec", container, "psql", "-d", sql_link,
            "-v", "ON_ERROR_STOP=1", "-X", "-q", "-t", "-A", "-c", query,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    assert proc.stdout is not None
    for line in proc.stdout:
        if line.strip():
            yield json.loads(line)

    stderr = proc.stderr.read() if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(stderr.strip() or "psql failed")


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


def delete_prefix(s3_client, bucket_name: str, prefix: str) -> int:
    deleted_count = 0
    while True:
        page = s3_client.list_objects_v2(Bucket=bucket_name, Prefix=prefix, MaxKeys=1000)
        objects = [{"Key": item["Key"]} for item in page.get("Contents", [])]
        if not objects:
            break
        s3_client.delete_objects(Bucket=bucket_name, Delete={"Objects": objects})
        deleted_count += len(objects)
    return deleted_count


def load_db_r2_bucket_keys(container: str, sql_link: str) -> tuple[dict[str, list[dict]], dict | None]:
    query = """
    COPY (
      SELECT row_to_json(t)
      FROM (
        SELECT id, provision_id, status, result
        FROM "ProvisionBkt"
        WHERE result IS NOT NULL
        ORDER BY id
      ) AS t
    ) TO STDOUT;
    """

    rows_by_bucket_key = {}
    first_r2_result = None
    for row in psql_json_rows(container, sql_link, query):
        try:
            result = parse_result(row)
        except Exception:
            continue
        if result.get("provider") != "r2" or not result.get("bucket_key"):
            continue
        if first_r2_result is None:
            first_r2_result = result
        rows_by_bucket_key.setdefault(result["bucket_key"], []).append({
            "id": row["id"],
            "provision_id": row.get("provision_id"),
            "status": row.get("status"),
            "result": result,
        })

    return rows_by_bucket_key, first_r2_result


def same_r2_bucket(result: dict, bucket_name: str, endpoint_url: str) -> bool:
    return (
        result.get("bucket_name") == bucket_name
        and result.get("s3_endpoint_url") == endpoint_url
    )


def main() -> int:
    example = (
        "Example: "
        f"UV_CACHE_DIR=/tmp/uv uv run {sys.argv[0]} "
        '"postgresql://${DB_USER}:${DB_PASS}@db:5432/backend_db"'
    )
    p = argparse.ArgumentParser(
        description='Scan R2 bucket keys against the DB "ProvisionBkt" table.',
    )
    p.add_argument("sql_link")
    p.add_argument("--container", default=DEFAULT_CONTAINER)
    p.add_argument("--s3-page-size", type=int, default=1000)
    p.add_argument("--delete-unexpected", action="store_true")
    if any(arg in ("-h", "--help") for arg in sys.argv[1:]):
        p.print_help()
        print()
        print(example)
        return 0
    args = p.parse_args()

    rows_by_bucket_key, first_r2_result = load_db_r2_bucket_keys(args.container, args.sql_link)
    if first_r2_result is None:
        raise RuntimeError("no R2 ProvisionBkt.result rows found")

    bucket_name = first_r2_result.get("bucket_name")
    endpoint_url = first_r2_result.get("s3_endpoint_url")
    if not bucket_name or not endpoint_url:
        raise RuntimeError("first R2 ProvisionBkt.result is missing bucket_name or s3_endpoint_url")

    print(f"Scanning R2 bucket: {bucket_name}", flush=True)
    print(f"endpoint: {endpoint_url}", flush=True)

    s3_client = s3_client_for(first_r2_result)
    paginator = s3_client.get_paginator("list_objects_v2")

    total_scan = 0
    untracked_keys = []
    db_deleted_keys = []
    top_level_objects = []
    pages = paginator.paginate(
        Bucket=bucket_name,
        Delimiter="/",
        PaginationConfig={"PageSize": args.s3_page_size},
    )

    for page in pages:
        for item in page.get("Contents", []):
            key = item.get("Key")
            total_scan += 1
            top_level_objects.append(key)
            print(f"UNEXPECTED TOP_LEVEL_OBJECT: {key}", flush=True)
            print("  reason: object is at bucket root instead of under a bucket_key/ prefix", flush=True)
            if args.delete_unexpected:
                print("  not_deleted: not a bucket_key/ prefix", flush=True)

        for item in page.get("CommonPrefixes", []):
            bucket_key = item["Prefix"].rstrip("/")
            total_scan += 1
            matching_rows = [
                row for row in rows_by_bucket_key.get(bucket_key, [])
                if same_r2_bucket(row["result"], bucket_name, endpoint_url)
            ]

            if not matching_rows:
                untracked_keys.append(bucket_key)
                print(f"UNEXPECTED R2_PREFIX_NOT_IN_DB: {bucket_key}", flush=True)
                print("  reason: this bucket_key exists in R2 but no ProvisionBkt row tracks it", flush=True)
                if args.delete_unexpected:
                    try:
                        deleted_count = delete_prefix(s3_client, bucket_name, item["Prefix"])
                        print(f"  deleted_objects: {deleted_count}", flush=True)
                    except Exception as exc:
                        print(f"  not_deleted: {type(exc).__name__}: {exc}", flush=True)
                continue

            deleted_rows = [row for row in matching_rows if row["status"] == "deleted"]
            if deleted_rows:
                db_deleted_keys.append(bucket_key)
                row_ids = ", ".join(str(row["id"]) for row in deleted_rows)
                print(f"UNEXPECTED DB_DELETED: {bucket_key}", flush=True)
                print("  reason: DB status is deleted but the R2 prefix still exists", flush=True)
                print(f"  provisionbkt_row_ids: {row_ids}", flush=True)
                if args.delete_unexpected:
                    try:
                        deleted_count = delete_prefix(s3_client, bucket_name, item["Prefix"])
                        print(f"  deleted_objects: {deleted_count}", flush=True)
                    except Exception as exc:
                        print(f"  not_deleted: {type(exc).__name__}: {exc}", flush=True)
                continue

    unexpected = len(untracked_keys) + len(db_deleted_keys) + len(top_level_objects)
    print(f"\nunexpected/total_scan: {unexpected}/{total_scan}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
