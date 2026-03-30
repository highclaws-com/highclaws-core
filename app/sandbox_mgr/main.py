import os
import re
import subprocess
from fastapi import FastAPI, HTTPException

app = FastAPI()

JFS_MNT = os.environ.get("JFS_MNT")
DISKS_DIR = os.path.join(JFS_MNT, os.environ.get("DISKS_FOLDER_NAME"))

# Regex for valid disk names: ASCII alphabets, numbers, dash, underscore
VALID_NAME_REGEX = re.compile(r"^[a-zA-Z0-9_-]+$")


def is_valid_disk_name(name: str) -> bool:
    return bool(VALID_NAME_REGEX.match(name))


@app.get("/api/v1/ready")
def is_ready():
    if not os.path.exists(JFS_MNT):
        raise HTTPException(status_code=503, detail="Mount path does not exist")

    is_mounted = False
    try:
        with open("/proc/mounts", "r") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 3:
                    mount_point = parts[1]
                    fstype = parts[2]
                    if mount_point == JFS_MNT and ("fuse" in fstype or "juicefs" in fstype):
                        is_mounted = True
                        break
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    if not is_mounted:
        raise HTTPException(status_code=503, detail="Mount point is not JuiceFS")

    # Ensure disks directory exists
    os.makedirs(DISKS_DIR, exist_ok=True)

    return {"status": "ready"}


@app.get("/api/v1/disks")
def list_disks():
    if not os.path.exists(DISKS_DIR):
        return {"disks": []}

    disks = []
    for item in os.listdir(DISKS_DIR):
        full_path = os.path.join(DISKS_DIR, item)
        if os.path.isdir(full_path) and is_valid_disk_name(item):
            disks.append(item)
    return {"disks": disks}


@app.post("/api/v1/disk/{name}")
def create_disk(name: str):
    if not is_valid_disk_name(name):
        raise HTTPException(status_code=400, detail="Invalid disk name. Only alphanumeric characters, dashes, and underscores are allowed.")

    full_path = os.path.join(DISKS_DIR, name)
    if os.path.exists(full_path):
        raise HTTPException(status_code=409, detail="Disk already exists")

    try:
        os.makedirs(full_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {"status": "ok", "name": name}


# Placeholders for future APIs
@app.post("/api/v1/clone/{old}/{new}")
def clone_disk(old: str, new: str):
    if not is_valid_disk_name(old) or not is_valid_disk_name(new):
        raise HTTPException(status_code=400, detail="Invalid disk name.")

    old_path = os.path.join(DISKS_DIR, old)
    new_path = os.path.join(DISKS_DIR, new)

    if not os.path.exists(old_path):
        raise HTTPException(status_code=404, detail="Source disk does not exist")
    if os.path.exists(new_path):
        raise HTTPException(status_code=409, detail="Destination disk already exists")

    try:
        # Find jfs_mount container
        cmd_find = ["docker", "ps", "-q", "-f", "name=jfs_mount"]
        res = subprocess.run(cmd_find, capture_output=True, text=True, check=True)
        container_ids = res.stdout.strip().split('\n')
        if not container_ids or not container_ids[0]:
            raise HTTPException(status_code=500, detail="Could not find jfs_mount container")

        container_id = container_ids[0]

        # Run juicefs clone
        cmd_clone = ["docker", "exec", container_id, "juicefs", "clone", old_path, new_path]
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
        raise HTTPException(status_code=409, detail="Destination disk already exists")

    try:
        os.rename(old_path, new_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {"status": "ok", "old": old, "new": new}
