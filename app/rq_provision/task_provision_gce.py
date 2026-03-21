import datetime
import re, os, json, base64
from libcloud.compute.types import Provider
from libcloud.compute.providers import get_driver

from task_utils import update_job_meta, parse_spec_configs, new_node_name

pubkey_path = os.getenv('PUBKEY_PATH', "/secrets/id_rsa.pub")
gcp_json_path = os.getenv('GCP_JSON', "/secrets/gce_service_account.json")
spec_cfg_path = os.getenv('SPEC_CONFIGS', "/cloud-init/specs.ini")

import secrets # for injecting random secrets
sandbox_git_remote = os.getenv('SANDBOX_GIT_REMOTE')


def parse_service_account_json(path):
    with open(path, 'r') as fh:
        j = json.load(fh)
    return dict(
        user_id=j['client_email'],
        project=j['project_id'],
        key=path
    )


def task_provision_gce_node(tier, **job_vars):
    update_job_meta("progress", "Begining")

    # parsing secrets
    with open(pubkey_path) as pub_key_file:
        pubkey_content = pub_key_file.read().strip()
    service_account_config = parse_service_account_json(gcp_json_path)

    # parsing specs
    spec_dir = os.path.dirname(spec_cfg_path)
    spec_configs = parse_spec_configs(spec_cfg_path, f"gce.{tier}")

    image_prefix = spec_configs["image_prefix"]
    node_type = spec_configs["node_type"]
    disk_size = spec_configs["disk_size"]
    zones_to_try = json.loads(spec_configs["zones_to_try"])

    cloud_init_file_path = os.path.join(spec_dir, spec_configs["cloud_init_path"])
    with open(cloud_init_file_path, 'r') as cloud_init_file:
        cloud_init = cloud_init_file.read()

    # injecting vars
    inject_files = json.loads(spec_configs['cloud_init_inject_files'])
    inject_vars = json.loads(spec_configs['cloud_init_inject_vars'])
    for inject_dst, inject_src_file_path in inject_files:
        with open(inject_src_file_path, 'r') as inject_src_file:
            text_data = inject_src_file.read()
            for dst, src in inject_vars:
                val = eval(src)
                #print(f"INJECT var: {inject_dst} => {val}")
                text_data = text_data.replace(dst, str(val) if val is not None else "")
            # then, encode to base64:
            byte_data = text_data.encode('utf-8')
            inject_b64 = base64.b64encode(byte_data).decode()
        cloud_init = cloud_init.replace(inject_dst, inject_b64)

    # provisioning...
    update_job_meta("progress", f"Connecting to GCE")
    ComputeEngine = get_driver(Provider.GCE)
    driver = ComputeEngine(
        datacenter=zones_to_try[0],
        **service_account_config
    )

    update_job_meta("progress", "Fetching images")
    images = driver.list_images()
    image = next(i for i in images if re.match(image_prefix, i.name))

    # To list all zones: driver.ex_list_zones()
    for zone in zones_to_try:
        update_job_meta("progress", f"Connecting to GCE zone: {zone}")
        try:
            driver = ComputeEngine(
                datacenter=zone,
                **service_account_config
            )

            update_job_meta("progress", "Fetching specs")
            sizes = driver.list_sizes()
            size = next(s for s in sizes if s.name == node_type)

            update_job_meta("progress", f"Trying zone {zone}")
            node_name = new_node_name('sandbox-')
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
                ex_disk_size=disk_size,
                ex_disk_auto_delete=True
            )

            update_job_meta("progress", "Successfully created.")
            break
        except Exception as e:
            errmsg = f"{type(e).__name__}: {str(e)}"
            update_job_meta("progress", errmsg)

    else:
        raise Exception("No available nodes.")

    return dict(
        node_name=node_name,
        public_ips=node.public_ips,
        private_ips=node.private_ips,
        data_center=zone
    )


def task_teardown_gce_node(node_name, data_center, **kwargs):
    service_account_config = parse_service_account_json(gcp_json_path)

    update_job_meta("progress", f"Starting teardown for node {node_name}")
    ComputeEngine = get_driver(Provider.GCE)
    driver = ComputeEngine(
        datacenter=data_center,
        **service_account_config
    )

    update_job_meta("progress", "Finding node")
    node = driver.ex_get_node(node_name)
    if node:
        update_job_meta("progress", f"Node found, destroying {node_name}")
        driver.destroy_node(node, ex_sync=True)
        return {"status": "destroyed", "name": node_name}
    else:
        return {"status": "not_found", "name": node_name}


if __name__ == "__main__":
    try:
        node = task_provision_gce_node('sandbox_low_tier1')
        task_teardown_gce_node(**node)
    except Exception as e:
        errmsg = f"{type(e).__name__}: {str(e)}"
        update_job_meta("progress", errmsg)
