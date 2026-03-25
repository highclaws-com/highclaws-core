import os
import requests
from task_utils import update_job_meta

gateway_admin_url = os.getenv("GATEWAY_ADMIN_URL", None)
gateway_admin_key = os.getenv("GATEWAY_ADMIN_KEY", None)


def task_provision_mtls_proxy(node_name, public_ips, **job_vars):
    update_job_meta("progress", "Setting up mTLS proxy")

    if not public_ips:
        raise ValueError(f"No public IPs provided for {node_name}")

    public_ip = public_ips[0]
    route_id = f"sandbox-{node_name}"

    data = {
        "name": f"{route_id}-route",
        "uris": [
            f"/sandbox/{node_name}",
            f"/sandbox/{node_name}/*"
        ],
        "plugins": {
            "proxy-rewrite": {
                "regex_uri": [
                    f"^/sandbox/{node_name}/(.*)", "/$1",
                    f"^/sandbox/{node_name}$", "/"
                ]
            }
        },
        "upstream": {
            "scheme": "https",
            "type": "roundrobin",
            "nodes": {
                f"{public_ip}:443": 1
            },
            "tls": {
                "client_cert_id": "gateway-client-cert"
            }
        }
    }

    headers = {
        "X-API-KEY": gateway_admin_key,
        "Content-Type": "application/json"
    }

    url = f"{gateway_admin_url}/routes/{route_id}"

    response = requests.put(url, headers=headers, json=data, timeout=10)
    response.raise_for_status()

    update_job_meta("progress", "route successfully created")
    return {
        "route_id": route_id,
        "upstream_ip": public_ip,
        "message": "mTLS proxy route established"
    }


def task_teardown_mtls_proxy(route_id, **kwargs):
    update_job_meta("progress", "Tearing down mTLS proxy")
    url = f"{gateway_admin_url}/routes/{route_id}"

    headers = {
        "X-API-KEY": gateway_admin_key
    }

    response = requests.delete(url, headers=headers, timeout=10)
    # Ignore 404s if it's already deleted
    if response.status_code != 404:
        response.raise_for_status()

    update_job_meta("progress", "route successfully deleted")
    return {"status": "deleted", "route_id": route_id}
