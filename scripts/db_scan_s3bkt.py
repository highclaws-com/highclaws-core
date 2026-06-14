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


def reverse_check(args) -> int:
    rows_by_bucket_key, first_r2_result = load_db_r2_bucket_keys(args.container, args.sql_link)
    if first_r2_result is None:
        raise RuntimeError("no R2 ProvisionBkt.result rows found")

    bucket_name = first_r2_result.get("bucket_name")
    endpoint_url = first_r2_result.get("s3_endpoint_url")
    if not bucket_name or not endpoint_url:
        raise RuntimeError("first R2 ProvisionBkt.result is missing bucket_name or s3_endpoint_url")

    print(f"Reverse checking R2 bucket: {bucket_name}", flush=True)
    print(f"endpoint: {endpoint_url}", flush=True)

    s3_client = s3_client_for(first_r2_result)
    paginator = s3_client.get_paginator("list_objects_v2")

    checked_count = 0
    ok_count = 0
    untracked_keys = []
    db_deleted_keys = []
    top_level_object_count = 0
    pages = paginator.paginate(
        Bucket=bucket_name,
        Delimiter="/",
        PaginationConfig={"PageSize": args.s3_page_size},
    )

    for page in pages:
        for item in page.get("Contents", []):
            top_level_object_count += 1
            print(f'TOP_LEVEL_OBJECT: {item.get("Key")}', flush=True)

        for item in page.get("CommonPrefixes", []):
            bucket_key = item["Prefix"].rstrip("/")
            checked_count += 1
            matching_rows = [
                row for row in rows_by_bucket_key.get(bucket_key, [])
                if same_r2_bucket(row["result"], bucket_name, endpoint_url)
            ]

            if not matching_rows:
                untracked_keys.append(bucket_key)
                print(f"UNTRACKED: {bucket_key}", flush=True)
                continue

            deleted_rows = [row for row in matching_rows if row["status"] == "deleted"]
            if deleted_rows:
                db_deleted_keys.append(bucket_key)
                row_ids = ", ".join(str(row["id"]) for row in deleted_rows)
                print(f"DB_DELETED: {bucket_key}", flush=True)
                print(f"  provisionbkt_row_ids: {row_ids}", flush=True)
                continue

            ok_count += 1
            statuses = ", ".join(sorted({str(row["status"]) for row in matching_rows}))
            row_ids = ", ".join(str(row["id"]) for row in matching_rows)
            print(f"OK: {bucket_key}", flush=True)
            print(f"  statuses: {statuses}", flush=True)
            print(f"  provisionbkt_row_ids: {row_ids}", flush=True)

    print("\n=== Reverse scan summary ===", flush=True)
    print(f"r2_bucket_keys_checked: {checked_count}", flush=True)
    print(f"ok_bucket_keys: {ok_count}", flush=True)
    print(f"untracked_bucket_keys: {len(untracked_keys)}", flush=True)
    print(f"db_deleted_bucket_keys_still_on_r2: {len(db_deleted_keys)}", flush=True)
    print(f"top_level_objects: {top_level_object_count}", flush=True)
    if untracked_keys:
        print(f"untracked: {', '.join(untracked_keys)}", flush=True)
    if db_deleted_keys:
        print(f"db_deleted_still_on_r2: {', '.join(db_deleted_keys)}", flush=True)
    return 0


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
    p.add_argument("--reverse-check", action="store_true")
    p.add_argument("--s3-page-size", type=int, default=1000)
    if any(arg in ("-h", "--help") for arg in sys.argv[1:]):
        p.print_help()
        print()
        print(example)
        return 0
    args = p.parse_args()

    if args.reverse_check:
        return reverse_check(args)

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

    scanned_ids = []
    orphan_ids = []
    missing_ids = []
    error_ids = []
    skipped_ids = []
    shared_s3_client = None

    for row in psql_json_rows(args.container, args.sql_link, query):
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
