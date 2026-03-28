import os
import requests
from task_utils import update_job_meta

gateway_domain = os.getenv("GATEWAY_DOMAIN", None)
gateway_admin_url = os.getenv("GATEWAY_ADMIN_URL", None)
gateway_admin_key = os.getenv("GATEWAY_ADMIN_KEY", None)


def task_provision_mtls_proxy(node_id, public_ips, **job_vars):
    update_job_meta("progress", "Setting up mTLS proxy")

    if not public_ips:
        raise ValueError(f"No public IPs provided for {node_id}")

    public_ip = public_ips[0]
    route_id = f"sandbox-{node_id}"
    host = f"{node_id}.{gateway_domain}"

    data = {
        "name": f"{route_id}-route",
        "hosts": [host],
        "uris": [
            "/*"
        ],
        "enable_websocket": True,
        "plugins": {
            "proxy-rewrite": {
                "headers": {
                    "set": {
                        "X-Forwarded-Host": host,
                    }
                }
            }
        },
        "upstream": {
            "scheme": "https",
            "type": "roundrobin",
            "nodes": {
                f"{public_ip}:443": 1
            },
            "pass_host": "rewrite",
            "upstream_host": f"{node_id}.sandbox.internal",
            "tls": {
                "client_cert_id": "gateway-mtls-client",
                "verify": True
            }
        }
    }

    headers = {
        "X-API-KEY": gateway_admin_key,
        "Content-Type": "application/json"
    }

    url = f"{gateway_admin_url}/routes/{route_id}"

    response = requests.put(url, headers=headers, json=data, timeout=10)

    if not response.ok: print(f"🚨 {response.text}")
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
