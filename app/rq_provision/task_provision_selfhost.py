import json
import os
import re
import secrets
import shlex
import subprocess
import time
from functools import partial
from pathlib import Path
from urllib.parse import quote

from proxmoxer import ProxmoxAPI

import target_router
from task_utils import (
    UserFacingError,
    update_job_meta,
    parse_spec_configs,
    get_job_meta,
    cloud_init_inject,
)


POOL = os.getenv("PVE_POOL", "sandbox-pool")
ACTIVE_TEMPLATE_TAG = "sandbox-template-active"
CIUSER = os.getenv("PVE_CIUSER", "sandbox")
CORES = int(os.getenv("PVE_VM_CORES", "2"))
CPU = os.getenv("PVE_VM_CPU", "host")
STORAGE = os.getenv("PVE_STORAGE", "local-lvm")
GUEST_NET_PREFIX = os.getenv("PVE_GUEST_NET_PREFIX", "10.20.0")
GUEST_GW_IP = os.getenv("PVE_GUEST_GW_IP", "10.20.0.1")
MAX_TASK_WAIT_SECONDS = int(os.getenv("PVE_MAX_TASK_WAIT_SECONDS", "60"))
GIB = 1024 ** 3
HOST_CAPACITY_SPARE_GIB = int(os.getenv("HOST_CAPACITY_SPARE_GIB", "10"))
# 512GiB host memory / 8GiB per sandbox = 64 sandboxes.
SANDBOX_SLOT_STOP = 66
PORT_BLOCK_BASE = 10000
PORT_BLOCK_SIZE = 256
WEBRTC_PORT_OFFSET_START = 128
WEBRTC_PORT_COUNT = PORT_BLOCK_SIZE - WEBRTC_PORT_OFFSET_START
# WireGuard uses UDP, while SANDBOX_PORTS generates TCP-only mappings.
WG_PORT_OFFSET = WEBRTC_PORT_OFFSET_START - 1
SANDBOX_PORTS = {
    22: 0,
    8912: 1,
    873: 2,
    8090: 3,
    443: 4,
    80: 5,
}
SANDBOX_DEV_PORTS = range(8000, 8081)
for port in SANDBOX_DEV_PORTS:
    SANDBOX_PORTS[port] = 10 + port - SANDBOX_DEV_PORTS.start

pve_ssh_pubkey_path = Path(os.getenv("PVE_SSH_PUBKEY_PATH", "/secrets/id_ed25519.pub"))
pve_ssh_key_path = Path(os.getenv("PVE_SSH_KEY_PATH", "/secrets/id_ed25519"))
pve_token_dir = Path(os.getenv("PVE_TOKEN_DIR", "/secrets/pve"))
spec_cfg_path = os.getenv("SPEC_CONFIGS", "/cloud-init/specs.ini")


def public_port(slot, guest_port):
    return PORT_BLOCK_BASE + ((slot - 2) * PORT_BLOCK_SIZE) + SANDBOX_PORTS[guest_port]


def public_webrtc_port_range(slot):
    start = PORT_BLOCK_BASE + ((slot - 2) * PORT_BLOCK_SIZE) + WEBRTC_PORT_OFFSET_START
    return f"{start}-{start + WEBRTC_PORT_COUNT - 1}"


def public_wg_port(slot):
    return PORT_BLOCK_BASE + ((slot - 2) * PORT_BLOCK_SIZE) + WG_PORT_OFFSET


def connect_pve(pve_ip):
    with open(pve_token_dir / f"{pve_ip}.token") as fh:
        token = json.load(fh)

    return ProxmoxAPI(
        pve_ip,
        user="sandboxer@pve",
        token_name="sandboxer_token",
        token_value=token["value"],
        verify_ssl=False,
        timeout=30,
    )


def wait_task(prox, node, upid, label):
    deadline = time.monotonic() + MAX_TASK_WAIT_SECONDS
    while True:
        status = prox.nodes(node).tasks(upid).status.get()
        if status["status"] == "stopped":
            if status.get("exitstatus") != "OK":
                raise RuntimeError(f"{label} failed: {status.get('exitstatus')}")
            return
        if time.monotonic() > deadline:
            raise TimeoutError(f"{label} did not finish in {MAX_TASK_WAIT_SECONDS} seconds")
        time.sleep(1)


def delete_vm(prox, node, vmid):
    status = prox.nodes(node).qemu(vmid).status.current.get()
    if status.get("status") == "running":
        upid = prox.nodes(node).qemu(vmid).status.stop.post()
        wait_task(prox, node, upid, "stop")

    upid = prox.nodes(node).qemu(vmid).delete(**{
        "destroy-unreferenced-disks": 1,
        "purge": 1,
    })
    wait_task(prox, node, upid, "destroy")


def render_cloud_init(spec_configs, ssh_pubkey, exchange_kwargs):
    cloud_init_file_path = os.path.join(
        os.path.dirname(spec_cfg_path), spec_configs["cloud_init_path"]
    )
    with open(cloud_init_file_path, "r") as cloud_init_file:
        cloud_init = cloud_init_file.read()

    inject_files = json.loads(spec_configs["cloud_init_inject_files"])
    inject_vars = json.loads(spec_configs["cloud_init_inject_vars"])
    cloud_init = cloud_init_inject(cloud_init, inject_files, inject_vars, exchange_kwargs)
    return (
        cloud_init
        .replace("{CIUSER}", CIUSER)
        .replace("{SSH_PUBKEY}", ssh_pubkey)
        .replace("{HOSTNAME}", exchange_kwargs['node_id'])
    )


def ensure_host_capacity(
    pve_ip, required_memory_gib, required_disk_gib, vps_units
):
    """Check capacity on the existing Proxmox host."""
    prox = connect_pve(pve_ip)
    node = prox.nodes.get()[0]["node"]
    node_status = prox.nodes(node).status.get()
    memory = node_status.get("memory", {})
    free_memory = memory.get("total", 0) - memory.get("used", 0)

    storage_status = prox.nodes(node).storage(STORAGE).status.get()
    free_disk = storage_status.get("total", 0) - storage_status.get("used", 0)

    if free_memory < (required_memory_gib + HOST_CAPACITY_SPARE_GIB) * GIB:
        raise UserFacingError(
            "host_capacity_unavailable",
            f"Not enough memory on {node}: "
            f"free={free_memory / GIB:.1f}GiB "
            f"required={required_memory_gib}GiB spare={HOST_CAPACITY_SPARE_GIB}GiB"
        )
    if free_disk < (required_disk_gib + HOST_CAPACITY_SPARE_GIB) * GIB:
        raise UserFacingError(
            "host_capacity_unavailable",
            f"Not enough {STORAGE} disk on {node}: "
            f"free={free_disk / GIB:.1f}GiB "
            f"required={required_disk_gib}GiB spare={HOST_CAPACITY_SPARE_GIB}GiB"
        )

    memory_per_unit = required_memory_gib / vps_units
    disk_per_unit = required_disk_gib / vps_units
    return min(
        int((free_memory / GIB - HOST_CAPACITY_SPARE_GIB) / memory_per_unit),
        int((free_disk / GIB - HOST_CAPACITY_SPARE_GIB) / disk_per_unit),
    )


def find_active_template(prox, node):
    for vm in prox.nodes(node).qemu.get():
        tags = set(filter(None, vm.get("tags", "").split(";")))
        if ACTIVE_TEMPLATE_TAG not in tags:
            continue

        config = prox.nodes(node).qemu(vm["vmid"]).config.get()
        if int(config.get("template", 0)) != 1:
            continue

        return int(vm["vmid"])

    raise RuntimeError(f"No template found with tag {ACTIVE_TEMPLATE_TAG}")


def find_free_slot(prox, node):
    used_slots = set()
    pattern = re.compile(rf"ip={re.escape(GUEST_NET_PREFIX)}\.(\d+)/")

    for vm in prox.nodes(node).qemu.get():
        config = prox.nodes(node).qemu(vm["vmid"]).config.get()
        match = pattern.search(config.get("ipconfig0", ""))
        if match:
            used_slots.add(int(match.group(1)))

    for slot in range(2, SANDBOX_SLOT_STOP):
        if slot not in used_slots:
            return slot

    raise UserFacingError(
        "host_capacity_unavailable", "No available selfhost sandbox IP slots"
    )


def ssh_copy(user, host, remote_path, content):
    cmd = [
        "ssh",
        "-F", "/dev/null",
        "-i", str(pve_ssh_key_path),
        "-o", "StrictHostKeyChecking=no",
        f"{user}@{host}",
        f"cat > {shlex.quote(remote_path)}",
    ]
    subprocess.run(
        cmd,
        input=content,
        text=True,
        check=True,
        timeout=MAX_TASK_WAIT_SECONDS,
    )


def task_provision_selfhost_node(tier, init_model_rids, node_id, **_vars):
    job = update_job_meta("progress", "0/5")
    user_uid = get_job_meta(job, "user_uid")
    provision_id = get_job_meta(job, "provision_id")

    # parsing specs
    spec_configs = parse_spec_configs(spec_cfg_path, f"selfhost.{tier}")
    zones_to_try = json.loads(spec_configs["zones_to_try"])
    vps_units = int(spec_configs["vps_unit"])
    required_memory = int(spec_configs["required_memory"])
    required_disk_size = int(spec_configs["required_disk_size"])

    ssh_pubkey = pve_ssh_pubkey_path.read_text().strip()
    exchange_kwargs = dict(
        init_model_rids=init_model_rids,
        provision_id=provision_id,
        user_uid=user_uid,
        node_id=node_id,
        **_vars
    )

    def allocate_fn(pve_ip):
        update_job_meta("progress", "1/5")
        prox = connect_pve(pve_ip)
        node = prox.nodes.get()[0]["node"]

        template_vmid = find_active_template(prox, node)
        vmid = int(prox.cluster.nextid.get())
        node_name = f"selfhost-{node_id}"

        update_job_meta("progress", "2/5")
        upid = prox.nodes(node).qemu(template_vmid).clone.post(
            target=node,
            newid=vmid,
            name=node_name,
            full=0, # linked/soft clone
            pool=POOL,
        )
        try:
            wait_task(prox, node, upid, "clone")
            # Clones inherit template tags; user VMs must not look like templates.
            prox.nodes(node).qemu(vmid).config.post(delete="tags")

            upid = prox.nodes(node).qemu(vmid).resize.put(
                disk="scsi0",
                size=f"{required_disk_size}G"
            )
            wait_task(prox, node, upid, "resize disk")

            update_job_meta("progress", "3/5")
            with target_router.lock_target("selfhost", pve_ip, "ip-slot"):
                # Without this lock, A and B can both see slot 2 as free before
                # either writes its IP config. Keep the lock until config.post()
                # makes A's slot visible, then B will choose a different slot.
                slot = find_free_slot(prox, node)
                assign_ip = f"{GUEST_NET_PREFIX}.{slot}"
                exchange_kwargs["sandbox_webrtc_epr"] = public_webrtc_port_range(slot)
                exchange_kwargs["sandbox_public_wg_port"] = public_wg_port(slot)
                exchange_kwargs["public_port_8000"] = public_port(slot, 8000)
                exchange_kwargs["public_port_8080"] = public_port(slot, 8080)
                cloud_init = render_cloud_init(spec_configs, ssh_pubkey, exchange_kwargs)
                snippet_name = f"cloud-init-for-vm{vmid}.yml"
                ssh_copy("root", pve_ip, f"/var/lib/vz/snippets/{snippet_name}", cloud_init)

                prox.nodes(node).qemu(vmid).config.post(
                    cores=CORES,
                    cpu=CPU,
                    memory=required_memory * 1024,
                    ciuser=CIUSER,
                    sshkeys=quote(ssh_pubkey),
                    ipconfig0=f"ip={assign_ip}/24,gw={GUEST_GW_IP}",
                    cicustom=f"user=local:snippets/{snippet_name}",
                )
            update_job_meta("progress", "4/5")

            upid = prox.nodes(node).qemu(vmid).status.start.post()
            wait_task(prox, node, upid, "start")
            update_job_meta("progress", "5/5")

            return dict(
                provider="selfhost",
                node_name=node_name,
                pve_ip=pve_ip, pve_node=node, vmid=vmid,
                public_ips=[pve_ip],
                private_ips=[assign_ip],
                data_center=pve_ip,
                upstream_port=public_port(slot, 443),
                progress_port=public_port(slot, 8912),
                ssh_port=public_port(slot, 22),
                webdav_port=public_port(slot, 8090),
                rsync_port=public_port(slot, 873),
                **exchange_kwargs,
            )
        except Exception:
            try:
                delete_vm(prox, node, vmid)
            except Exception as cleanup_error:
                print(f"Failed to remove VM {vmid} from {pve_ip}: {cleanup_error}", flush=True)
            raise

    get_free_units_fn = partial(
        ensure_host_capacity,
        required_memory_gib=required_memory,
        required_disk_gib=required_disk_size,
        vps_units=vps_units,
    )
    return target_router.try_targets(
        "selfhost", vps_units, zones_to_try, get_free_units_fn, allocate_fn
    )


def task_teardown_selfhost_node(pve_ip, pve_node, vmid, **kwargs):
    update_job_meta("progress", f"Tearing down Proxmox VM {vmid}")
    prox = connect_pve(pve_ip)
    try:
        delete_vm(prox, pve_node, vmid)
    except Exception as error:
        update_job_meta("progress", f"VM teardown warning: {type(error).__name__}: {error}")
        return {"error": str(error), "vmid": vmid}

    return {"status": "deleted", "vmid": vmid}
