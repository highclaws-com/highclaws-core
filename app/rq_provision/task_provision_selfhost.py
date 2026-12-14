import io
import json
import os
import re
import secrets
import time
from pathlib import Path

import pycdlib
from proxmoxer import ProxmoxAPI

import target_router
from task_utils import (
    UserFacingError,
    VCPUS_PER_VPS_UNIT,
    update_job_meta,
    parse_spec_configs,
    get_job_meta,
    cloud_init_inject,
)


POOL = os.getenv("PVE_POOL", "sandbox-pool")
ACTIVE_TEMPLATE_TAG = "sandbox-template-active"
CIUSER = os.getenv("PVE_CIUSER", "sandbox")
CPU = os.getenv("PVE_VM_CPU", "host")
STORAGE = os.getenv("PVE_STORAGE", "local-lvm")
# Directory storage that holds each VM's cloud-init seed ISO.
SEED_STORAGE = "local"
GUEST_NET_PREFIX = os.getenv("PVE_GUEST_NET_PREFIX", "10.20.0")
GUEST_GW_IP = os.getenv("PVE_GUEST_GW_IP", "10.20.0.1")
MAX_TASK_WAIT_SECONDS = int(os.getenv("PVE_MAX_TASK_WAIT_SECONDS", "60"))
GIB = 1024 ** 3
HOST_MEMORY_SPARE_GIB = int(os.environ["HOST_MEMORY_SPARE_GIB"])
HOST_DISK_SPARE_GIB = int(os.environ["HOST_DISK_SPARE_GIB"])
# 512GiB host memory / 8GiB per sandbox = 64 sandboxes.
SANDBOX_SLOT_STOP = 66
PORT_BLOCK_BASE = 10000
PORT_BLOCK_SIZE = 256
WEBRTC_PORT_OFFSET_START = 128
WEBRTC_PORT_COUNT = PORT_BLOCK_SIZE - WEBRTC_PORT_OFFSET_START
# WireGuard has a separate UDP mapping outside the system and user port offsets.
WG_PORT_OFFSET = WEBRTC_PORT_OFFSET_START - 1
SANDBOX_PORTS = {
    22: 0,
    8912: 1,
    873: 2,
    8090: 3,
    443: 4,
    80: 5,
}
SANDBOX_USR_PORTS = range(8000, 8081)
for port in SANDBOX_USR_PORTS:
    SANDBOX_PORTS[port] = 10 + port - SANDBOX_USR_PORTS.start

PVE_SSH_PUBKEY_PATH = Path(os.getenv("PVE_SSH_PUBKEY_PATH", "/secrets/id_ed25519.pub"))
PVE_TOKEN_DIR = Path(os.getenv("PVE_TOKEN_DIR", "/secrets/pve"))
SPEC_CFG_PATH = os.getenv("SPEC_CONFIGS", "/cloud-init/specs.ini")


def public_port(slot, guest_port):
    return PORT_BLOCK_BASE + ((slot - 2) * PORT_BLOCK_SIZE) + SANDBOX_PORTS[guest_port]


def public_webrtc_port_range(slot):
    start = PORT_BLOCK_BASE + ((slot - 2) * PORT_BLOCK_SIZE) + WEBRTC_PORT_OFFSET_START
    return f"{start}-{start + WEBRTC_PORT_COUNT - 1}"


def public_wg_port(slot):
    return PORT_BLOCK_BASE + ((slot - 2) * PORT_BLOCK_SIZE) + WG_PORT_OFFSET


def connect_pve(pve_ip):
    with open(PVE_TOKEN_DIR / f"{pve_ip}.token") as fh:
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


def restart_vm(pve_ip, pve_node, vmid, **kwargs):
    prox = connect_pve(pve_ip)
    vm = prox.nodes(pve_node).qemu(vmid)
    upid = vm.status.shutdown.post(timeout=20, forceStop=1)
    wait_task(prox, pve_node, upid, "shutdown")
    wait_task(prox, pve_node, vm.status.start.post(), "start")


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
        os.path.dirname(SPEC_CFG_PATH), spec_configs["cloud_init_path"]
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


def get_host_free_gib(pve_ip):
    """
    Unallocated GiB on the Proxmox host after the spare,
    e.g. 100 GiB free memory, 10 spare -> {"memory": 90, ...}.
    """
    prox = connect_pve(pve_ip)
    node = prox.nodes.get()[0]["node"]
    node_status = prox.nodes(node).status.get()
    memory = node_status.get("memory", {})
    guests = prox.nodes(node).qemu.get() + prox.nodes(node).lxc.get()
    allocated_memory = sum(
        guest["maxmem"] for guest in guests if not guest.get("template")
    )
    free_memory = memory["total"] - max(memory["used"], allocated_memory)

    storage_status = prox.nodes(node).storage(STORAGE).status.get()
    # Count each volume's full size, including templates and stopped guests.
    allocated_disk = sum(
        volume["size"]
        for volume in prox.nodes(node).storage(STORAGE).content.get()
    )
    free_disk = storage_status["total"] - max(
        storage_status["used"], allocated_disk
    )

    return {
        "memory": free_memory / GIB - HOST_MEMORY_SPARE_GIB,
        "disk": free_disk / GIB - HOST_DISK_SPARE_GIB,
    }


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
        "host_capacity_unavailable", "No free IP slot on host"
    )


def seed_iso_name(vmid):
    return f"cloud-init-for-vm{vmid}.iso"


def upload_seed_iso(prox, node, vmid, files):
    """
    Upload a NoCloud seed ISO through the Proxmox API, e.g.
    {"user-data": ..., "meta-data": ...} -> local:iso/cloud-init-for-vm111.iso.
    """
    iso = pycdlib.PyCdlib()
    iso.new(interchange_level=3, joliet=3, rock_ridge="1.09", vol_ident="cidata")
    for i, (name, content) in enumerate(files.items()):
        data = content.encode()
        iso.add_fp(
            io.BytesIO(data), len(data), f"/F{i}.;1",
            rr_name=name, joliet_path=f"/{name}",
        )
    buf = io.BytesIO()
    iso.write_fp(buf)
    buf.seek(0)
    # proxmoxer sends the file object's name as the uploaded filename.
    buf.name = seed_iso_name(vmid)
    upid = prox.nodes(node).storage(SEED_STORAGE).upload.post(content="iso", filename=buf)
    wait_task(prox, node, upid, "upload seed iso")


def task_provision_selfhost_node(tier, init_agents, node_id, **_vars):
    job = update_job_meta("progress", "0/5")
    user_uid = get_job_meta(job, "user_uid")
    provision_id = get_job_meta(job, "provision_id")

    # parsing specs
    spec_configs = parse_spec_configs(SPEC_CFG_PATH, f"selfhost.{tier}")
    required_memory = float(spec_configs["required_memory"])
    required_disk_size = float(spec_configs["required_disk_size"])
    browser_mem_limit = spec_configs["browser_mem_limit"]

    ssh_pubkey = PVE_SSH_PUBKEY_PATH.read_text().strip()
    exchange_kwargs = dict(
        init_agents=init_agents,
        provision_id=provision_id,
        user_uid=user_uid,
        node_id=node_id,
        browser_mem_limit=browser_mem_limit,
        vps_unit=int(spec_configs["vps_unit"]),
        **_vars
    )

    def allocate_fn(pve_ip):
        update_job_meta("progress", "1/5")
        tunnels = json.loads((PVE_TOKEN_DIR / f"{pve_ip}.singbox").read_text())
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
                size=f"{int(required_disk_size * 1024)}M"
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
                prox.nodes(node).qemu(vmid).config.post(
                    # Start the sandbox again when the Proxmox host reboots.
                    onboot=1,
                    # CPU is oversubscribed on purpose: host admission only
                    # checks memory and disk, never cores.
                    cores=VCPUS_PER_VPS_UNIT * int(spec_configs["vps_unit"]),
                    cpuunits=100 * int(spec_configs["vps_unit"]),
                    cpu=CPU,
                    memory=int(required_memory * 1024),
                    ipconfig0=f"ip={assign_ip}/24,gw={GUEST_GW_IP}",
                )

            # The seed ISO replaces the template's Proxmox cloud-init drive on ide2,
            # so it carries the network config Proxmox renders from ipconfig0.
            upload_seed_iso(prox, node, vmid, {
                "user-data": render_cloud_init(spec_configs, ssh_pubkey, exchange_kwargs),
                "meta-data": f"instance-id: {node_name}\n",
                "network-config": prox.nodes(node).qemu(vmid).cloudinit.dump.get(type="network"),
            })
            prox.nodes(node).qemu(vmid).config.post(
                ide2=f"{SEED_STORAGE}:iso/{seed_iso_name(vmid)},media=cdrom",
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
                reverse_ssh_port=tunnels[assign_ip],
                **exchange_kwargs,
            )
        except Exception:
            try:
                delete_vm(prox, node, vmid)
            except Exception as cleanup_error:
                print(f"Failed to remove VM {vmid} from {pve_ip}: {cleanup_error}", flush=True)
            raise

    return target_router.target_route(
        "selfhost",
        {"memory": required_memory, "disk": required_disk_size},
        get_host_free_gib,
        allocate_fn,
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
