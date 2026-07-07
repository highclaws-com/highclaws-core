import os
import time
import json
import urllib.request

from proxmoxer import ProxmoxAPI

import psycopg
from psycopg.rows import dict_row

DB_URL = os.environ["DB_URL"]
WORKER_INTERVAL_SECONDS = int(os.environ.get("WORKER_INTERVAL_SECONDS", "30"))
HOST_CAPACITY_SPARE_GIB = int(os.environ.get("HOST_CAPACITY_SPARE_GIB", "10"))
CODE_EXPIRY_HOURS = int(os.environ.get("CODE_EXPIRY_HOURS", "24"))

GIB = 1024 ** 3
PVE_TOKEN_DIR = os.getenv("PVE_TOKEN_DIR", "/secrets/pve")
PVE_STORAGE = os.getenv("PVE_STORAGE", "local-lvm")

_POLL_FN = {}
_CAPACITY_SYNCED = set()


def register_poll_fn(provider_name):
    def decorator(fn):
        _POLL_FN[provider_name] = fn
        return fn
    return decorator


def _connect_pve(pve_ip):
    token_path = os.path.join(PVE_TOKEN_DIR, f"{pve_ip}.token")
    with open(token_path) as fh:
        token = json.load(fh)

    return ProxmoxAPI(
        pve_ip,
        user="sandboxer@pve",
        token_name="sandboxer_token",
        token_value=token["value"],
        verify_ssl=False,
        timeout=30,
    )


def sync_capacity_once(host_ip, capacity_data):
    if host_ip in _CAPACITY_SYNCED:
        return

    cap_json = json.dumps(capacity_data)
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                '''
                UPDATE "AdmissionHost"
                SET capacity = %s::jsonb
                WHERE host = %s
                ''',
                (cap_json, host_ip)
            )
    _CAPACITY_SYNCED.add(host_ip)


@register_poll_fn("selfhost")
def _poll_selfhost(host_ip):
    prox = _connect_pve(host_ip)
    node = prox.nodes.get()[0]["node"]
    node_status = prox.nodes(node).status.get()
    storage_status = prox.nodes(node).storage(PVE_STORAGE).status.get()

    raw_ram = node_status.get("memory", {}).get("total", 0) / GIB
    raw_disk = storage_status.get("total", 0) / GIB
    capacity_data = {
        "ram": max(0.0, raw_ram - HOST_CAPACITY_SPARE_GIB),
        "disk": max(0.0, raw_disk - HOST_CAPACITY_SPARE_GIB)
    }

    return {
        "capacity": capacity_data,
        "usage": {
            "ram": node_status.get("memory", {}).get("used", 0) / GIB,
            "disk": storage_status.get("used", 0) / GIB,
            "cpu": node_status.get("cpu", 0.0)
        }
    }


def fetch_host_state():
    req = urllib.request.Request(
        "http://admission:8000/api/v1/host/state",
        headers={"X-User-Uid": "1"},
        method="GET"
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode())


def calc_free_units(state, usage):
    total_free_units = 0
    vps_unit_memory_gib = state["vps_unit_memory_gib"]
    vps_unit_disk_gib = state["vps_unit_disk_gib"]

    for host_ip, entry in state["capacity"].items():
        if state["status"].get(host_ip) != "online":
            continue

        cap = entry.get("capacity") or {}
        use = usage.get(host_ip, {})

        capacity_ram_units = int(cap.get("ram", 0) / vps_unit_memory_gib)
        capacity_disk_units = int(cap.get("disk", 0) / vps_unit_disk_gib)
        capacity_units = min(capacity_ram_units, capacity_disk_units)

        used_ram_units = int(use.get("ram", 0) / vps_unit_memory_gib)
        used_disk_units = int(use.get("disk", 0) / vps_unit_disk_gib)
        used_units = max(used_ram_units, used_disk_units)

        total_free_units += max(0, capacity_units - used_units)

    return total_free_units


def sync_usage(state):
    usage = {}
    for host_ip, entry in state["capacity"].items():
        if state["status"].get(host_ip) != "online":
            usage[host_ip] = {}
            continue

        poll_fn = _POLL_FN[entry["provider"]]
        res = poll_fn(host_ip)
        usage[host_ip] = res["usage"]
        sync_capacity_once(host_ip, res["capacity"])
        entry["capacity"] = res["capacity"]

    free_units = calc_free_units(state, usage)

    req = urllib.request.Request(
        "http://admission:8000/internal/sync-usage",
        data=json.dumps({
            "capacity": state["capacity"],
            "usage": usage,
            "free_units": free_units,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return free_units


def get_top_waitlist_users(queue_list: list, limit: int):
    raise NotImplementedError("Waitlist sorter to be implemented")


def process_queue(free_units):
    if free_units <= 0:
        return

    with psycopg.connect(DB_URL, autocommit=True) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                'SELECT COUNT(*) as count '
                'FROM "AdmissionCode" WHERE expires_at > now()'
            )
            if cur.fetchone()["count"] > 0:
                print("Skip admission: Active batch running.", flush=True)
                return

            cur.execute('SELECT * FROM "AdmissionQueue"')
            queue_list = cur.fetchall()
            queue_users = get_top_waitlist_users(queue_list, free_units)

            if not queue_users:
                return

            for user in queue_users:
                uid = user["uid"]
                try:
                    payload = json.dumps({
                        "uid": uid,
                        "max_uses": 1,
                        "expiry_hours": CODE_EXPIRY_HOURS
                    }).encode("utf-8")
                    req = urllib.request.Request(
                        "http://admission:8000/api/v1/code/generate",
                        data=payload,
                        headers={
                            "Content-Type": "application/json",
                            "X-User-Uid": "1"
                        }
                    )
                    with urllib.request.urlopen(req) as resp:
                        if resp.status != 200:
                            raise RuntimeError(f"API Error: {resp.status}")

                    # TODO: send the email here!

                    cur.execute(
                        'UPDATE "AdmissionQueue" '
                        'SET reachout_cnt = reachout_cnt + 1 '
                        'WHERE uid = %s',
                        (uid,)
                    )
                except Exception as e:
                    print(f"Admission fail {uid}: {e}", flush=True)

            print(f"Admitted {len(queue_users)} users.", flush=True)


def main():
    while True:
        try:
            state = fetch_host_state()
            free_units = sync_usage(state)
            process_queue(free_units)

        except Exception as e:
            print(f"Worker crash: {e}", flush=True)

        time.sleep(WORKER_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
