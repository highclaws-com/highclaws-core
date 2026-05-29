import json
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import quote

import requests
from proxmoxer import ProxmoxAPI

from task_utils import (
    update_job_meta,
    parse_spec_configs,
    get_job_meta,
    new_uuid,
    cloud_init_inject,
)


POOL = os.getenv("PVE_POOL", "sandbox-pool")
ACTIVE_TEMPLATE_TAG = "sandbox-template-active"
CIUSER = os.getenv("PVE_CIUSER", "sandbox")
CORES = int(os.getenv("PVE_VM_CORES", "2"))
STORAGE = os.getenv("PVE_STORAGE", "local-lvm")
GUEST_NET_PREFIX = os.getenv("PVE_GUEST_NET_PREFIX", "10.20.0")
GUEST_GW_IP = os.getenv("PVE_GUEST_GW_IP", "10.20.0.1")
MAX_TASK_WAIT_SECONDS = int(os.getenv("PVE_MAX_TASK_WAIT_SECONDS", "60"))
GIB = 1024 ** 3
PORT_BLOCK_BASE = 10000
PORT_BLOCK_SIZE = 50
SANDBOX_PORTS = {
    22: 0,
    8912: 1,
    873: 2,
    8079: 3,
    443: 4,
    80: 5,
    8000: 10,
    8080: 11,
}

pubkey_path = Path(os.getenv("PUBKEY_PATH", "/secrets/id_ed25519.pub"))
pve_token_dir = Path(os.getenv("PVE_TOKEN_DIR", "/secrets/pve"))
spec_cfg_path = os.getenv("SPEC_CONFIGS", "/cloud-init/specs.ini")


def public_port(slot, guest_port):
    return PORT_BLOCK_BASE + ((slot - 2) * PORT_BLOCK_SIZE) + SANDBOX_PORTS[guest_port]


def load_pve_token(pve_ip):
    with open(pve_token_dir / f"{pve_ip}.token") as fh:
        return json.load(fh)


def connect_pve(pve_ip):
    token = load_pve_token(pve_ip)
    return ProxmoxAPI(
        pve_ip,
        user="sandboxer@pve",
        token_name="sandboxer_token",
        token_value=token["value"],
        verify_ssl=False,
        timeout=30,
    )


def pve_auth_headers(pve_ip):
    token = load_pve_token(pve_ip)
    return {
        "Authorization": f"PVEAPIToken=sandboxer@pve!sandboxer_token={token['value']}"
    }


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


def render_cloud_init(tier, exchange_kwargs):
    spec_configs = parse_spec_configs(spec_cfg_path, f"selfhost.{tier}")
    cloud_init_file_path = os.path.join(
        os.path.dirname(spec_cfg_path), spec_configs["cloud_init_path"]
    )
    with open(cloud_init_file_path, "r") as cloud_init_file:
        cloud_init = cloud_init_file.read()

    inject_files = json.loads(spec_configs["cloud_init_inject_files"])
    inject_vars = json.loads(spec_configs["cloud_init_inject_vars"])
    cloud_init = cloud_init_inject(cloud_init, inject_files, inject_vars, exchange_kwargs)

    ssh_pubkey = pubkey_path.read_text().strip()
    hostname = f"{secrets.token_hex(4)}-vm-{exchange_kwargs['node_id']}"
    return (
        cloud_init
        .replace("{CIUSER}", CIUSER)
        .replace("{SSH_PUBKEY}", ssh_pubkey)
        .replace("{HOSTNAME}", hostname)
    ), ssh_pubkey


def ensure_capacity(prox, node, required_memory_gib, required_disk_gib):
    node_status = prox.nodes(node).status.get()
    memory = node_status.get("memory", {})
    free_memory = memory.get("total", 0) - memory.get("used", 0)

    storage_status = prox.nodes(node).storage(STORAGE).status.get()
    free_disk = storage_status.get("total", 0) - storage_status.get("used", 0)

    if free_memory < required_memory_gib * GIB:
        raise RuntimeError(
            f"Not enough memory on {node}: "
            f"free={free_memory / GIB:.1f}GiB required={required_memory_gib}GiB"
        )
    if free_disk < required_disk_gib * GIB:
        raise RuntimeError(
            f"Not enough {STORAGE} disk on {node}: "
            f"free={free_disk / GIB:.1f}GiB required={required_disk_gib}GiB"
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

    for slot in range(2, 255):
        if slot not in used_slots:
            return slot

    raise RuntimeError("No available selfhost sandbox IP slots")


def upload_snippet(pve_ip, node, snippet_name, content):
    url = f"https://{pve_ip}:8006/api2/json/nodes/{node}/storage/local/upload"
    response = requests.post(
        url,
        headers=pve_auth_headers(pve_ip),
        data={"content": "snippets"},
        files={"filename": (snippet_name, content, "text/yaml")},
        verify=False,
        timeout=30,
    )
    response.raise_for_status()


def task_provision_selfhost_node(tier, init_model_rids, **_vars):
    job = update_job_meta("progress", "0/4")
    user_uid = get_job_meta(job, "user_uid")
    provision_id = get_job_meta(job, "provision_id")
    dep_result = _vars["dep_result"]

    spec_configs = parse_spec_configs(spec_cfg_path, f"selfhost.{tier}")
    zones_to_try = json.loads(spec_configs["zones_to_try"])
    required_memory = int(spec_configs["required_memory"])
    required_disk_size = int(spec_configs["required_disk_size"])
    node_id = new_uuid(4)
    exchange_kwargs = dict(
        init_model_rids=init_model_rids,
        provision_id=provision_id,
        user_uid=user_uid,
        node_id=node_id,
        meta=_vars["meta"],
        dep_result=dep_result,
    )
    cloud_init, ssh_pubkey = render_cloud_init(tier, exchange_kwargs)

    last_error = None
    for pve_ip in zones_to_try:
        try:
            update_job_meta("progress", f"Connecting Proxmox {pve_ip}")
            prox = connect_pve(pve_ip)
            node = prox.nodes.get()[0]["node"]
            ensure_capacity(prox, node, required_memory, required_disk_size)
            template_vmid = find_active_template(prox, node)
            vmid = int(prox.cluster.nextid.get())
            name = f"sandbox-{vmid}"

            update_job_meta("progress", f"Cloning template {template_vmid}")
            upid = prox.nodes(node).qemu(template_vmid).clone.post(
                target=node,
                newid=vmid,
                name=name,
                full=0,
                pool=POOL,
            )
            wait_task(prox, node, upid, "clone")
            # Clones inherit template tags; user VMs must not look like templates.
            prox.nodes(node).qemu(vmid).config.post(delete="tags")

            update_job_meta("progress", f"Configuring VM {vmid}")
            slot = find_free_slot(prox, node)
            assign_ip = f"{GUEST_NET_PREFIX}.{slot}/24"
            snippet_name = f"cloud-init-for-vm-{vmid}.yml"
            upload_snippet(pve_ip, node, snippet_name, cloud_init)

            prox.nodes(node).qemu(vmid).config.post(
                cores=CORES,
                memory=required_memory * 1024,
                ciuser=CIUSER,
                ipconfig0=f"ip={assign_ip},gw={GUEST_GW_IP}",
                sshkeys=quote(ssh_pubkey),
                cicustom=f"user=local:snippets/{snippet_name}",
            )

            update_job_meta("progress", f"Starting VM {vmid}")
            upid = prox.nodes(node).qemu(vmid).status.start.post()
            wait_task(prox, node, upid, "start")

            return dict(
                provider="selfhost",
                node_id=node_id,
                node_name=name,
                vmid=vmid,
                pve_ip=pve_ip,
                pve_node=node,
                data_center=pve_ip,
                public_ips=[pve_ip],
                private_ips=[assign_ip.split("/")[0]],
                assign_ip=assign_ip,
                upstream_port=public_port(slot, 443),
                progress_port=public_port(slot, 8912),
                ssh_port=public_port(slot, 22),
                **exchange_kwargs,
            )
        except Exception as e:
            last_error = e
            update_job_meta("progress", f"{type(e).__name__}: {e}")

    raise RuntimeError(f"No available selfhost nodes: {last_error}")


def task_teardown_selfhost_node(pve_ip, pve_node, vmid, **kwargs):
    update_job_meta("progress", f"Tearing down Proxmox VM {vmid}")
    prox = connect_pve(pve_ip)

    try:
        status = prox.nodes(pve_node).qemu(vmid).status.current.get()
        if status.get("status") == "running":
            upid = prox.nodes(pve_node).qemu(vmid).status.stop.post()
            wait_task(prox, pve_node, upid, "stop")

        upid = prox.nodes(pve_node).qemu(vmid).delete(**{
            "destroy-unreferenced-disks": 1,
            "purge": 1,
        })
        wait_task(prox, pve_node, upid, "destroy")
    except Exception as e:
        update_job_meta("progress", f"VM teardown warning: {type(e).__name__}: {e}")

    return {"status": "destroyed", "vmid": vmid}
