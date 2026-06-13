import os
import re
import signal
import subprocess
import threading
import time


EXCLUDES = [
    "/.accesslog",
    "/.stats",
    "/.config",
    "/.trash",
]

force_sync = threading.Event()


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


def sync_once(src, dst):
    print("Starting sandbox backup dry-run...", flush=True)
    dry_output = run(rsync_cmd(src, dst, dry_run=True))
    print(dry_output, end="", flush=True)
    print_billable_stats(dry_output)

    print("Starting sandbox backup sync...", flush=True)
    sync_output = run(rsync_cmd(src, dst))
    print(sync_output, end="", flush=True)
    print("Sandbox backup sync finished.", flush=True)


def main():
    src = os.environ["BKUP_SRC"]
    dst = os.environ["BKUP_DST"]
    interval_hours = int(os.environ["BKUP_INTERVAL_HOURS"])
    interval_seconds = interval_hours * 3600

    signal.signal(signal.SIGUSR1, request_sync)
    print("To force a backup sync: docker kill -s USR1 <container_id>", flush=True)

    while True:
        force_sync.clear()
        sync_once(src, dst)
        print(f"Sleeping {interval_hours}h.", flush=True)
        force_sync.wait(interval_seconds)


if __name__ == "__main__":
    main()
