import os
import re
import signal
import subprocess
import threading
from pathlib import Path
from datetime import datetime, timezone

import boto3
from fastapi import FastAPI
import uvicorn


EXCLUDES = [
    "/.accesslog",
    "/.stats",
    "/.config",
    "/.trash",
]

force_sync = threading.Event()
app = FastAPI()


@app.get("/backup/last_time")
def get_last_time():
    try:
        mtime = os.path.getmtime("/backup.timestamp")
        dt = datetime.fromtimestamp(mtime, tz=timezone.utc)
        return {"last_backup_time": dt.isoformat()}
    except FileNotFoundError:
        return {"last_backup_time": None}


@app.post("/backup/trigger")
def trigger_backup():
    force_sync.set()
    return {"message": "Backup triggered"}


def request_sync(signum, _frame):
    force_sync.set()


def rsync_cmd(src, dst, dry_run=False):
    cmd = ["rsync", "-a", "--delete", "--numeric-ids"]
    if dry_run:
        cmd += ["--dry-run", "--stats", "--itemize-changes"]
    for item in EXCLUDES:
        cmd.append(f"--exclude={item}")
    cmd += [src.rstrip("/") + "/", dst.rstrip("/") + "/"]
    return cmd


def run(cmd):
    return subprocess.run(
        cmd,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ).stdout


def extract_value(output, name):
    match = re.search(rf"^{re.escape(name)}:\s+([0-9,]+)", output, re.MULTILINE)
    if not match:
        return 0
    return int(match.group(1).replace(",", ""))


def print_billable_stats(output):
    transferred_files = extract_value(output, "Number of regular files transferred")
    transferred_bytes = extract_value(output, "Total transferred file size")
    created_files = sum(1 for line in output.splitlines() if line.startswith(">f"))
    deleted_items = sum(1 for line in output.splitlines() if "*deleting" in line)

    print("Backup dry-run billable estimate:", flush=True)
    print(f"  transferred files: {transferred_files}", flush=True)
    print(f"  transferred bytes: {transferred_bytes}", flush=True)
    print(f"  changed file entries: {created_files}", flush=True)
    print(f"  deleted entries: {deleted_items}", flush=True)


def sync_jfs_files(src, dst):
    print("Starting sandbox backup dry-run...", flush=True)
    dry_output = run(rsync_cmd(src, dst, dry_run=True))
    print(dry_output, end="", flush=True)
    print_billable_stats(dry_output)

    print("Starting sandbox backup sync...", flush=True)
    sync_output = run(rsync_cmd(src, dst))
    print(sync_output, end="", flush=True)
    print("Sandbox backup sync finished.", flush=True)


def upload_mummy_metadata():
    metadata_path = Path("/tmp/jfs_metadata.json")
    bucket_key = os.environ["JFS_S3_KEY_NAME"]
    mummy_key = f"{bucket_key}/mummy/metadata.json"

    print("Dumping backup JuiceFS metadata...", flush=True)
    run(["juicefs", "dump", os.environ["JFS_META_BKUP"], str(metadata_path)])

    print(f"Uploading mummy metadata to {mummy_key}...", flush=True)
    s3_client = boto3.client(
        "s3",
        endpoint_url=os.environ["JFS_S3_ENDPOINT"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
    )
    with metadata_path.open("rb") as f:
        s3_client.put_object(
            Bucket=os.environ["JFS_S3_BUCKET_NAME"],
            Key=mummy_key,
            Body=f,
        )
    metadata_path.unlink(missing_ok=True)
    print("Mummy metadata uploaded.", flush=True)


def backup_loop():
    src = os.environ["BKUP_SRC"]
    dst = os.environ["BKUP_DST"]
    interval_hours = int(os.environ["BKUP_INTERVAL_HOURS"])
    interval_seconds = interval_hours * 3600

    while True:
        force_sync.clear()
        sync_jfs_files(src, dst)
        upload_mummy_metadata()

        try:
            Path("/backup.timestamp").touch()
        except Exception as e:
            print(f"Failed to touch /backup.timestamp: {e}", flush=True)

        print(f"Sleeping {interval_hours}h.", flush=True)
        force_sync.wait(interval_seconds)


def main():
    signal.signal(signal.SIGUSR1, request_sync)
    print("To force a backup sync: docker kill -s USR1 <container_id>", flush=True)

    t = threading.Thread(target=backup_loop, daemon=True)
    t.start()

    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
