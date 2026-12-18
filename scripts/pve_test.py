import json
import secrets
import time
import argparse
import shlex
import subprocess
from pathlib import Path
from urllib.parse import quote

from proxmoxer import ProxmoxAPI


POOL = "sandbox-pool"
MEMORY = 8192
CORES = 2
CPU = "host"
CIUSER = "sandbox"
CIPASSWORD = "test"
ACTIVE_TEMPLATE_TAG = "sandbox-template-active"
SSH_KEY_FILE = Path("./secrets/provision/id_rsa")
SSH_PUBKEY_FILE = Path("./secrets/provision/id_rsa.pub")
STORAGE = "local-lvm"
PORT_BLOCK_SIZE = 256


def wait_task(prox, node, upid, label):
    if not upid:
        return
    print(f"⏳ Waiting for {label}")
    while True:
        status = prox.nodes(node).tasks(upid).status.get()
        if status["status"] == "stopped":
            if status.get("exitstatus") != "OK":
                raise RuntimeError(f"{label} failed: {status.get('exitstatus')}")
            return
        time.sleep(1)


def ssh_write(user, host, remote_path, content):
    cmd = [
        "ssh",
        "-F", "/dev/null",
        "-i", str(SSH_KEY_FILE),
        "-o", "StrictHostKeyChecking=no",
        f"{user}@{host}",
        f"cat > {shlex.quote(remote_path)}",
    ]
    subprocess.run(cmd, input=content, text=True, check=True)


def make_cloud_init(script, user_name, ssh_pubkey, hostname):
    return (
        script
        .replace("{CIUSER}", user_name)
        .replace("{SSH_PUBKEY}", ssh_pubkey)
        .replace("{HOSTNAME}", hostname)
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


def print_capacity(prox, node, storage_name):
    node_status = prox.nodes(node).status.get()
    memory = node_status.get("memory", {})
    total_mem = memory.get("total", 0)
    used_mem = memory.get("used", 0)

    storage_status = prox.nodes(node).storage(storage_name).status.get()
    total_space = storage_status.get("total", 0)
    used_space = storage_status.get("used", 0)

    gib = 1024 ** 3
    print(f"node: {node}")
    print(f"memory:  used={used_mem / gib:.1f}GiB total={total_mem / gib:.1f}GiB")
    print(f"storage: {storage_name}")
    print(f"disk:    used={used_space / gib:.1f}GiB total={total_space / gib:.1f}GiB")


if __name__ == "__main__":
    usage = '''
    uv run --with requests --with proxmoxer -- scripts/pve_test.py \\
        --pve-ip 1.2.3.4 --assign-ip 10.20.0.2/24
    '''
    parser = argparse.ArgumentParser(usage=usage)
    parser.add_argument("--pve-ip", type=str, required=True)
    parser.add_argument("--assign-ip", type=str)
    parser.add_argument("--gw-ip", type=str, default="10.20.0.1")
    parser.add_argument("--cloud-init", type=Path)
    parser.add_argument("--show-capacity", action="store_true")
    args = parser.parse_args()

    with open(f"./secrets/provision/pve/{args.pve_ip}.token") as fh:
        token = json.load(fh)

    prox = ProxmoxAPI(
        args.pve_ip,
        user="sandboxer@pve",
        token_name="sandboxer_token",
        token_value=token["value"],
        verify_ssl=False,
        timeout=30
    )

    node = prox.nodes.get()[0]["node"]
    if args.show_capacity:
        print_capacity(prox, node, STORAGE)
        raise SystemExit(0)

    if not args.assign_ip:
        parser.error("--assign-ip is required unless --show-capacity is used")

    template_vmid = find_active_template(prox, node)

    print(f"🧬 Cloning template {template_vmid}")
    vmid = int(prox.cluster.nextid.get())
    name = f"sandbox-{vmid}"
    upid = prox.nodes(node).qemu(template_vmid).clone.post(
        target=node,
        newid=vmid,
        name=name,
        full=0, # linked/soft clone
        pool=POOL,
    )
    wait_task(prox, node, upid, "clone")
    # IMPORTANT: Do not let the user sandbox VM inherit template tags.
    prox.nodes(node).qemu(vmid).config.post(delete="tags")

    print(f"⚙️ Configuring VM {vmid}")
    ssh_pubkey = SSH_PUBKEY_FILE.expanduser().read_text().strip()
    config = {
        "cores": CORES,
        "cpu": CPU,
        "memory": MEMORY,
        "ciuser": CIUSER,
        # Debian cloud images often disable password SSH login even if cipassword is set
        "cipassword": CIPASSWORD,
        "ipconfig0": f"ip={args.assign_ip},gw={args.gw_ip}",
        "sshkeys": quote(ssh_pubkey, safe=""),
    }

    if args.cloud_init:
        print(f"☁️ Uploading cloud-init script for VM {vmid}")
        hostname = f"{secrets.token_hex(4)}-vm{vmid}"
        cloud_init = make_cloud_init(args.cloud_init.read_text(), CIUSER, ssh_pubkey, hostname)
        snippet_name = f"cloud-init-for-vm-{vmid}.yml"
        ssh_write('root', args.pve_ip, f"/var/lib/vz/snippets/{snippet_name}", cloud_init)
        config["cicustom"] = f"user=local:snippets/{snippet_name}"

    prox.nodes(node).qemu(vmid).config.post(**config)

    print(f"🚀 Starting VM {vmid}")
    upid = prox.nodes(node).qemu(vmid).status.start.post()
    wait_task(prox, node, upid, "start")

    print(f"🎉 VM ready: {vmid} ({name})")

    slot = int(args.assign_ip.split("/")[0].split(".")[-1])
    ssh_port = 10000 + ((slot - 2) * PORT_BLOCK_SIZE)
    print(f'ssh-keygen -R "[{args.pve_ip}]:{ssh_port}"')
    print(f"ssh -p {ssh_port} -i {SSH_KEY_FILE} {CIUSER}@{args.pve_ip}")
