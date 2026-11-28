import re, os, json
from libcloud.compute.types import Provider
from libcloud.compute.providers import get_driver

from task_utils import (
    update_job_meta,
    parse_spec_configs,
    get_job_meta,
    generate_jwt,
    cloud_init_inject,
)

PUBKEY_PATH = os.getenv('PUBKEY_PATH', "/secrets/id_rsa.pub")
GCP_JSON_PATH = os.getenv('GCP_JSON', "/secrets/gce_service_account.json")
SPEC_CFG_PATH = os.getenv('SPEC_CONFIGS', "/cloud-init/specs.ini")


def parse_service_account_json(path):
    with open(path, 'r') as fh:
        j = json.load(fh)
    return dict(
        user_id=j['client_email'],
        project=j['project_id'],
        key=path
    )


def task_provision_gce_node(tier, init_agents, node_id, **_vars):
    job = update_job_meta("progress", "0/4")
    user_uid = get_job_meta(job, "user_uid")
    provision_id = get_job_meta(job, "provision_id")

    # parsing secrets
    with open(PUBKEY_PATH) as pub_key_file:
        pubkey_content = pub_key_file.read().strip()
    service_account_config = parse_service_account_json(GCP_JSON_PATH)

    # parsing specs
    spec_configs = parse_spec_configs(SPEC_CFG_PATH, f"gce.{tier}")
    cloud_init_file_path = os.path.join(
        os.path.dirname(SPEC_CFG_PATH), spec_configs["cloud_init_path"]
    )
    with open(cloud_init_file_path, 'r') as cloud_init_file:
        cloud_init = cloud_init_file.read()

    image_prefix = spec_configs["image_prefix"]
    node_type = spec_configs["node_type"]
    disk_size = spec_configs["disk_size"]
    browser_mem_limit = spec_configs["browser_mem_limit"]
    zones_to_try = json.loads(spec_configs["zones_to_try"])
    inject_files = json.loads(spec_configs['cloud_init_inject_files'])
    inject_vars = json.loads(spec_configs['cloud_init_inject_vars'])

    exchange_kwargs = dict(
        init_agents=init_agents,
        provision_id=provision_id,
        user_uid=user_uid,
        node_id=node_id,
        browser_mem_limit=browser_mem_limit,
        vps_unit=int(spec_configs["vps_unit"]),
        **_vars
    )
    cloud_init = cloud_init_inject(cloud_init, inject_files, inject_vars, exchange_kwargs)

    # provisioning...
    update_job_meta("progress", "1/4")
    ComputeEngine = get_driver(Provider.GCE)
    driver = ComputeEngine(
        datacenter=zones_to_try[0],
        **service_account_config
    )

    update_job_meta("progress", "2/4")
    images = driver.list_images()
    image = next(i for i in images if re.match(image_prefix, i.name))

    # To list all zones: driver.ex_list_zones()
    for zone in zones_to_try:
        update_job_meta("progress", "3/4")
        try:
            driver = ComputeEngine(
                datacenter=zone,
                **service_account_config
            )

            sizes = driver.list_sizes()
            size = next(s for s in sizes if s.name == node_type)

            print(f"trying image={image}, zone={zone}, " +
                  f"node={size}, disk_size={disk_size}.")
            update_job_meta("progress", "4/4")
            node_name = 'gce-' + node_id # adding prefix here per GCE naming requirements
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

            break
        except Exception as e:
            errmsg = f"{type(e).__name__}: {str(e)}"
            print(errmsg)

    else:
        raise Exception("No available nodes.")

    return dict(
        provider="gce",
        node_name=node_name,
        public_ips=node.public_ips,
        private_ips=node.private_ips,
        data_center=zone,
        **exchange_kwargs
    )


def task_teardown_gce_node(node_name, data_center, **kwargs):
    service_account_config = parse_service_account_json(GCP_JSON_PATH)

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
        return {"status": "deleted", "name": node_name}
    else:
        return {"error": "not_found", "name": node_name}


if __name__ == "__main__":
    try:
        node = task_provision_gce_node('foo', 'sandbox_low_tier1')
        task_teardown_gce_node(**node)
    except Exception as e:
        errmsg = f"{type(e).__name__}: {str(e)}"
        update_job_meta("progress", errmsg)
