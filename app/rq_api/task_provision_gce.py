import os, json
import datetime
from libcloud.compute.types import Provider
from libcloud.compute.providers import get_driver
from task_utils import update_job_meta

gcp_json_path = os.getenv('GCP_JSON', "/secrets/gce_service_account.json")
cloud_init_path = os.getenv('CLOUD_INIT', "/cloud-init/gcp-ubuntu-min-questing.yml")
pubkey_path = os.getenv('PUBKEY', "/secrets/id_rsa.pub")


def parse_service_account_json(path):
    with open(path, 'r') as fh:
        j = json.load(fh)
    return dict(
        user_id=j['client_email'],
        project=j['project_id'],
        key=path
    )


def task_provision_gce():
    update_job_meta("progress", "Begining")

    service_account_config = parse_service_account_json(gcp_json_path)
    with open(cloud_init_path, 'r') as cloud_init_file:
        cloud_init = cloud_init_file.read()
    with open(pubkey_path) as pub_key_file:
        pubkey_content = pub_key_file.read().strip()

    update_job_meta("progress", "Connecting to GCE")
    ComputeEngine = get_driver(Provider.GCE)
    driver = ComputeEngine(
        datacenter="northamerica-northeast2-b",
        **service_account_config
    )

    update_job_meta("progress", "Fetching images")
    images = driver.list_images()
    image = next(i for i in images if i.name.startswith("ubuntu-minimal-2510-questing-amd64"))

    update_job_meta("progress", "Fetching specs")
    sizes = driver.list_sizes()
    size = next(s for s in sizes if s.name == "e2-medium")

    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    node_name = f"sandbox-{timestamp}"
    update_job_meta("node_name", node_name)

    update_job_meta("progress", f"Creating {node_name}")
    node = driver.create_node(
        name=node_name,
        image=image,
        size=size,
        ex_metadata={
            "items": [
                {"key": "user-data", "value": cloud_init},
                {"key": "ssh-keys", "value": f"sandbox:{pubkey_content}"}
            ]
        },
        ex_tags=['http-server', 'https-server'],
        ex_disk_auto_delete=True
    )

    public_ips = node.public_ips
    private_ips = node.private_ips
    return {"name": node_name, "public_ips": public_ips, "private_ips": private_ips}


def task_teardown_gce(node_name: str):
    """
    Dedicated task to destroy a specific GCE node by name.
    """
    job = get_current_job()

    update_job_meta("progress", f"Starting teardown for node {node_name}")

    service_account_config = parse_service_account_json(gcp_json_path)
    ComputeEngine = get_driver(Provider.GCE)
    driver = ComputeEngine(
        datacenter="northamerica-northeast2-b",
        **service_account_config
    )

    update_job_meta("progress", "Finding node")
    nodes = driver.list_nodes()
    for n in nodes:
        if n.name == node_name:
            update_job_meta("progress", f"Node found, destroying {node_name}")
            n.destroy()
            return {"status": "destroyed", "name": node_name}

    return {"status": "not_found", "name": node_name}


if __name__ == "__main__":
    task_provision_gce()
