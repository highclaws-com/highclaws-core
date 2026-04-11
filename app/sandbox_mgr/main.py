import os
import re
import uuid
import subprocess
import uvicorn
import secrets
import threading
import time
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException

JFS_MNT = os.environ["JFS_MNT"]
INIT_DISK_NAME = os.environ["INIT_DISK_NAME"]
DISKS_DIR = os.path.join(JFS_MNT, os.environ["DISKS_FOLDER_NAME"])
CUR_DISK_LINK = os.path.join(JFS_MNT, os.environ["CUR_DISK_LINK"])
JFS_MOUNT_CONTAINER = os.environ["JFS_MOUNT_CONTAINER"]
# Regex for valid disk names: ASCII alphabets, numbers, dash, underscore
VALID_NAME_REGEX = re.compile(r"^[a-zA-Z0-9_-]+$")
RSYNC_SECRETS_FILE = os.environ["RSYNC_SECRETS_FILE"]

disk_accesses = {}
disk_access_lock = threading.Lock()
shutdown_event = threading.Event()
longrun_process = None


def monitor_disk_activity():
    global longrun_process
    disks_inode = None
    while not disks_inode and not shutdown_event.is_set():
        try:
            cmd = ["docker", "exec", JFS_MOUNT_CONTAINER, "stat", "-c", "%i", DISKS_DIR]
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            disks_inode = res.stdout.strip()
            if not disks_inode.isdigit():
                disks_inode = None
                time.sleep(2)
        except Exception:
            time.sleep(2)

    lookup_pattern = re.compile(rf"lookup \({disks_inode},([^)]+)\)")
    accesslog_path = os.path.join(JFS_MNT, ".accesslog")

    while not shutdown_event.is_set():
        try:
            cmd = ["docker", "exec", JFS_MOUNT_CONTAINER, "cat", accesslog_path]
            longrun_process = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, errors="replace")
            for line in longrun_process.stdout: # forever streaming here
                if "lookup" in line:
                    match = lookup_pattern.search(line)
                    if match:
                        disk_name = match.group(1)
                        timestamp = datetime.fromtimestamp(
                            time.time(), tz=timezone.utc
                        ).isoformat()
                        if is_valid_disk_name(disk_name):
                            with disk_access_lock:
                                disk_accesses[disk_name] = timestamp
        except Exception:
            pass
        finally:
            if longrun_process and longrun_process.poll() is None:
                longrun_process.terminate()
        time.sleep(2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    thread = threading.Thread(target=monitor_disk_activity, daemon=True)
    thread.start()
    yield
    shutdown_event.set()
    if longrun_process and longrun_process.poll() is None:
        longrun_process.terminate()
    thread.join(timeout=5)


app = FastAPI(lifespan=lifespan)


def is_valid_disk_name(name: str) -> bool:
    return bool(VALID_NAME_REGEX.match(name))


def _check_jfs_mounted() -> bool:
    try:
        with open("/proc/mounts", "r") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 3:
                    mount_point = parts[1]
                    fstype = parts[2]
                    if (mount_point == JFS_MNT) and ("juicefs" in fstype):
                        return True
    except Exception:
        pass
    return False


@app.get("/api/v1/ready")
def is_ready():
    if not _check_jfs_mounted():
        raise HTTPException(status_code=503, detail="JFS mount point not found!")
    else:
        return {"status": "ready"}


@app.get("/api/v1/disks")
def list_disks():
    if not _check_jfs_mounted():
        raise HTTPException(status_code=503, detail="JFS mount point not found!")

    with disk_access_lock:
        accesses = dict(disk_accesses)

    disks = []
    for item in os.listdir(DISKS_DIR):
        full_path = os.path.join(DISKS_DIR, item)
        if os.path.isdir(full_path) and is_valid_disk_name(item):
            disk_info = {
                "name": item,
                "created_at": datetime.fromtimestamp(
                    os.path.getctime(full_path), tz=timezone.utc
                ).isoformat()
            }
            if item in accesses:
                disk_info["last_accessed_at"] = accesses[item]
            else:
                disk_info["last_accessed_at"] = disk_info["created_at"]
            disks.append(disk_info)

    active_disk = None
    if os.path.islink(CUR_DISK_LINK):
        try:
            target_path = os.readlink(CUR_DISK_LINK)
            disk_name = os.path.basename(target_path.rstrip("/"))
            if is_valid_disk_name(disk_name):
                active_disk = disk_name
        except Exception:
            pass

    return {"status": "ready", "disks": disks, "active": active_disk}


@app.post("/api/v1/disk/{name}")
def create_disk(name: str):
    if not is_valid_disk_name(name):
        raise HTTPException(status_code=400, detail="Invalid disk name.")

    full_path = os.path.join(DISKS_DIR, name)
    if os.path.exists(full_path):
        raise HTTPException(status_code=409, detail="Disk exists")

    try:
        os.makedirs(full_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {"status": "ok", "name": name}


@app.post("/api/v1/clone/{old}/{new}")
def clone_disk(old: str, new: str):
    if not is_valid_disk_name(old) or not is_valid_disk_name(new):
        raise HTTPException(status_code=400, detail="Invalid disk name.")

    old_path = os.path.join(DISKS_DIR, old)
    new_path = os.path.join(DISKS_DIR, new)

    if not os.path.exists(old_path):
        raise HTTPException(status_code=404, detail="Source disk does not exist")
    if os.path.exists(new_path):
        raise HTTPException(status_code=409, detail="Disk exists")

    try:
        # Run juicefs clone
        cmd_clone = ["docker", "exec", JFS_MOUNT_CONTAINER, "juicefs", "clone", old_path, new_path]
        # blocking, but juicefs clone command is fast, metadata-only operation.
        res_clone = subprocess.run(cmd_clone, capture_output=True, text=True, check=True)

    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=500, detail=f"Clone failed: {e.stderr}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {"status": "ok", "old": old, "new": new}


@app.post("/api/v1/rename/{old}/{new}")
def rename_disk(old: str, new: str):
    if not is_valid_disk_name(old) or not is_valid_disk_name(new):
        raise HTTPException(status_code=400, detail="Invalid disk name.")

    old_path = os.path.join(DISKS_DIR, old)
    new_path = os.path.join(DISKS_DIR, new)

    if not os.path.exists(old_path):
        raise HTTPException(status_code=404, detail="Source disk does not exist")
    if os.path.exists(new_path):
        raise HTTPException(status_code=409, detail="Name exists")

    try:
        os.rename(old_path, new_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    switched = False
    if os.path.islink(CUR_DISK_LINK) and os.readlink(CUR_DISK_LINK) == old_path:
        switch_disk(new)
        switched = True

    return {"status": "ok", "old": old, "new": new, "switched": switched}


@app.delete("/api/v1/disk/{name}")
def delete_disk(name: str):
    if not is_valid_disk_name(name):
        raise HTTPException(status_code=400, detail="Invalid disk name.")

    target_path = os.path.join(DISKS_DIR, name)
    if not os.path.exists(target_path):
        raise HTTPException(status_code=404, detail="Disk does not exist.")

    if os.path.islink(CUR_DISK_LINK) and os.readlink(CUR_DISK_LINK) == target_path:
        raise HTTPException(status_code=400, detail="Cannot delete active disk.")

    try:
        tmp_path = os.path.join(DISKS_DIR, f".deleting_{uuid.uuid4().hex}")
        os.rename(target_path, tmp_path)
        subprocess.Popen(["rm", "-rf", tmp_path]) # non-blocking
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {"status": "ok", "deleted": name}


@app.post("/api/v1/switch/{name}")
def switch_disk(name: str):
    if not is_valid_disk_name(name):
        raise HTTPException(status_code=400, detail="Invalid disk name.")

    target_path = os.path.join(DISKS_DIR, name)
    if not os.path.exists(target_path):
        raise HTTPException(status_code=404, detail="Disk does not exist.")

    symlink_path = CUR_DISK_LINK
    try:
        # Atomically update the symlink
        tmp_symlink = symlink_path + ".tmp"
        if os.path.lexists(tmp_symlink):
            os.remove(tmp_symlink)
        os.symlink(target_path, tmp_symlink)
        os.rename(tmp_symlink, symlink_path) # rename is atomic on POSIX
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {"status": "ok", "switched_to": name}


@app.get("/api/v1/rsync/token")
def get_rsync_token():
    if not os.path.exists(RSYNC_SECRETS_FILE):
        raise HTTPException(status_code=404, detail="Secrets file not found.")

    try:
        with open(RSYNC_SECRETS_FILE, "r") as f:
            for line in f:
                if line.startswith("rsync:"):
                    return {"status": "ok", "token": line.strip().split(":", 1)[1]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    raise HTTPException(status_code=404, detail="rsync token not found in file.")


@app.post("/api/v1/rsync/token")
def generate_rsync_token():
    new_token = secrets.token_hex(16)
    try:
        with open(RSYNC_SECRETS_FILE, "r") as f:
            content = f.read()
        old_token = get_rsync_token()["token"]
        content = content.replace(f"rsync:{old_token}", f"rsync:{new_token}")

        tmp_file = RSYNC_SECRETS_FILE + ".tmp"
        with open(tmp_file, "w") as f:
            f.write(content)
        os.chmod(tmp_file, 0o600)
        os.rename(tmp_file, RSYNC_SECRETS_FILE)

        return {"status": "ok", "token": new_token}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    assert _check_jfs_mounted()
    os.makedirs(DISKS_DIR, exist_ok=True)
    if not os.path.lexists(CUR_DISK_LINK):
        create_disk(INIT_DISK_NAME)
        switch_disk(INIT_DISK_NAME)

    uvicorn.run("main:app", host="0.0.0.0", port=8000)
