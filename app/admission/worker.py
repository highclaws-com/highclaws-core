import os
import time
import json
import urllib.error
import urllib.request

from proxmoxer import ProxmoxAPI

import psycopg
from psycopg.rows import dict_row

from utils import (
    get_inviting_units,
    get_reserved_sandbox_units,
    insert_admission_code,
    validated_code,
)

DB_URL = os.environ["DB_URL"]
WORKER_INTERVAL_SECONDS = int(os.environ.get("WORKER_INTERVAL_SECONDS", "30"))
HOST_MEMORY_SPARE_GIB = int(os.environ["HOST_MEMORY_SPARE_GIB"])
HOST_DISK_SPARE_GIB = int(os.environ["HOST_DISK_SPARE_GIB"])
CODE_EXPIRY_HOURS = int(os.environ.get("CODE_EXPIRY_HOURS", "24"))
REACHOUT_COOLDOWN_DAYS = int(os.environ.get("REACHOUT_COOLDOWN_DAYS", "7"))
REACHOUT_MAX_COUNT = int(os.environ.get("REACHOUT_MAX_COUNT", "5"))
GENERAL_ADMISSION_RESERVE_UNITS = int(os.environ.get("GENERAL_ADMISSION_RESERVE_UNITS", "0"))
ADMISSION_URL = os.environ.get("ADMISSION_URL", "http://admission:8000")
AUTH_URL = os.environ.get("AUTH_URL", "http://auth:19721")

GIB = 1024 ** 3
PVE_TOKEN_DIR = os.getenv("PVE_TOKEN_DIR", "/secrets/pve")
PVE_STORAGE = os.getenv("PVE_STORAGE", "local-lvm")

_POLL_FN = {}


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


@register_poll_fn("selfhost")
def _poll_selfhost(host_ip):
    prox = _connect_pve(host_ip)
    node = prox.nodes.get()[0]["node"]
    node_status = prox.nodes(node).status.get()
    storage_status = prox.nodes(node).storage(PVE_STORAGE).status.get()
    guests = prox.nodes(node).qemu.get() + prox.nodes(node).lxc.get()
    allocated_memory = sum(
        guest["maxmem"] for guest in guests if not guest.get("template")
    )
    # Count each volume's full size, including templates and stopped guests.
    allocated_disk = sum(
        volume["size"]
        for volume in prox.nodes(node).storage(PVE_STORAGE).content.get()
    )

    raw_ram = node_status.get("memory", {}).get("total", 0) / GIB
    raw_disk = storage_status.get("total", 0) / GIB
    capacity_data = {
        "ram": max(0.0, raw_ram - HOST_MEMORY_SPARE_GIB),
        "disk": max(0.0, raw_disk - HOST_DISK_SPARE_GIB)
    }

    return {
        "capacity": capacity_data,
        "usage": {
            "ram": max(node_status["memory"]["used"], allocated_memory) / GIB,
            "disk": max(storage_status["used"], allocated_disk) / GIB,
            "cpu": node_status.get("cpu", 0.0)
        }
    }


@register_poll_fn("localhost")
def _poll_localhost(host_ip):
    # Local test: fake capacity, e.g. set both to 0 to simulate a full server.
    return {
        "capacity": {
            "ram": float(os.environ["LOCALHOST_CAPACITY_RAM_GIB"]),
            "disk": float(os.environ["LOCALHOST_CAPACITY_DISK_GIB"]),
        },
        "usage": {"ram": 0.0, "disk": 0.0, "cpu": 0.0},
    }


def fetch_host_state():
    req = urllib.request.Request(
        f"{ADMISSION_URL}/internal/host/state",
        headers={"X-User-Uid": "1"},
        method="GET"
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode())


def refresh_usage(state):
    state["usage"] = {}
    total_units = 0
    total_free_units = 0
    max_host_free_units = 0

    for host_ip, entry in state["capacity"].items():
        if state["status"].get(host_ip) != "online":
            state["usage"][host_ip] = {}
            continue

        try:
            res = _POLL_FN[entry["provider"]](host_ip)
        except Exception as e:
            entry["capacity"] = None
            state["usage"][host_ip] = {}
            print(
                f"Host poll failed: host={host_ip}, error={type(e).__name__}: {e}",
                flush=True,
            )
            continue

        cap, use = res["capacity"], res["usage"]
        entry["capacity"], state["usage"][host_ip] = cap, use

        total_units += min(
            int(cap.get("ram", 0) / state["vps_unit_memory_gib"]),
            int(cap.get("disk", 0) / state["vps_unit_disk_gib"]),
        )
        host_free_units = max(0, min(
            int((cap.get("ram", 0) - use.get("ram", 0)) / state["vps_unit_memory_gib"]),
            int((cap.get("disk", 0) - use.get("disk", 0)) / state["vps_unit_disk_gib"]),
        ))
        total_free_units += host_free_units
        max_host_free_units = max(max_host_free_units, host_free_units)

    state["total_units"] = total_units
    state["total_free_units"] = total_free_units
    state["max_host_free_units"] = max_host_free_units


def sync_usage(state):
    payload = {
        "capacity": state["capacity"],
        "usage": state["usage"],
        "total_free_units": state["total_free_units"],
        "total_units": state["total_units"],
        "max_host_free_units": state["max_host_free_units"],
    }

    req = urllib.request.Request(
        f"{ADMISSION_URL}/internal/sync-usage",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=10):
        pass


def send_invite_email(email: str, code: str):
    payload = {
        "email": email,
        "code": code,
        "subject": "HighClaws access code",
        "title": "Your access code is ready",
        "description": "Use the following access code to get started:",
        "footer": "Want to unsubscribe? Go to highclaws.com and leave the waitlist.",
    }
    req = urllib.request.Request(
        f"{AUTH_URL}/email/code",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=10):
            pass
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Auth email send failed: {e.code} {body}") from e


def rank_waitlist_users(cur, limit: int):
    cur.execute('''
        SELECT *
        FROM "AdmissionQueue"
        WHERE (
            reachout_timestamp IS NULL
            OR reachout_timestamp < now() - (%s * interval '1 day')
        )
          AND reachout_cnt < %s
        ORDER BY reachout_cnt ASC, priority DESC, created_at ASC
        LIMIT %s
    ''', (REACHOUT_COOLDOWN_DAYS, REACHOUT_MAX_COUNT, limit))
    return cur.fetchall()


def reachout_waitlist_user(
    cur,
    uid: int,
    email: str,
    invite_code: str | None,
):
    admission_code = validated_code(
        cur, invite_code, uid, for_update=True
    )
    if admission_code:
        code = admission_code["code"]
    else:
        code = insert_admission_code(
            cur, uid=uid, max_uses=1, expiry_hours=CODE_EXPIRY_HOURS,
        )

    # Make sure the emailed code can be looked up before sending it.
    cur.connection.commit()

    email_sent = True
    try:
        print(f"Sending invite email: uid={uid}, email={email}", flush=True)
        send_invite_email(email, code)
    except Exception as e:
        email_sent = False
        print(
            f"Invite email failed: uid={uid}, email={email}, error={e}",
            flush=True,
        )
        if not admission_code:
            cur.execute(
                'DELETE FROM "AdmissionCode" WHERE code = %s AND uid = %s',
                (code, uid)
            )

    cur.execute(
        'UPDATE "AdmissionQueue" '
        'SET reachout_cnt = reachout_cnt + 1, '
        'reachout_timestamp = now() '
        'WHERE uid = %s',
        (uid,)
    )
    print(
        f"Reachout recorded: uid={uid}, email_sent={email_sent}",
        flush=True,
    )


def process_queue(total_units, total_free_units):
    if total_free_units <= 0:
        print("Skip admission: no cached free units.", flush=True)
        return

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            inviting_units = get_inviting_units(cur)
            if inviting_units > 0:
                print(
                    f"Skip admission: active inviting {inviting_units}.",
                    flush=True,
                )
                return

            reserved_units = get_reserved_sandbox_units()
            invite_free_slots = max(0, min(
                total_free_units,
                total_units - reserved_units - GENERAL_ADMISSION_RESERVE_UNITS,
            ))
            print(
                "Invite capacity: "
                f"reserved_units={reserved_units}, "
                f"inviting_units={inviting_units}, "
                f"general_reserve={GENERAL_ADMISSION_RESERVE_UNITS}, "
                f"invite_free_slots={invite_free_slots}",
                flush=True,
            )
            if invite_free_slots <= 0:
                print("Skip admission: no invite free slots.", flush=True)
                return

            batch_users = rank_waitlist_users(cur, invite_free_slots)

            if not batch_users:
                print("Skip admission: no eligible waitlist users.", flush=True)
                return

            for user in batch_users:
                reachout_waitlist_user(
                    cur,
                    user["uid"],
                    user["email"],
                    user["invite_code"],
                )

            print(f"Admitted {len(batch_users)} users.", flush=True)


def main():
    print(
        "Admission worker started "
        f"(interval={WORKER_INTERVAL_SECONDS}s, "
        f"memory_spare_gib={HOST_MEMORY_SPARE_GIB}, "
        f"disk_spare_gib={HOST_DISK_SPARE_GIB}, "
        f"code_expiry_hours={CODE_EXPIRY_HOURS})",
        flush=True,
    )

    while True:
        try:
            print("Fetching admission host state...", flush=True)
            state = fetch_host_state()
            print(
                f"Fetched host state: {len(state.get('capacity', {}))} host(s)",
                flush=True,
            )

            print("Refreshing host usage...", flush=True)
            refresh_usage(state)
            print(
                "Refreshed usage: "
                f"total_units={state['total_units']}, "
                f"total_free_units={state['total_free_units']}",
                flush=True,
            )

            print("Syncing usage to admission API...", flush=True)
            sync_usage(state)
            print("Usage sync complete.", flush=True)

            print("Processing admission queue...", flush=True)
            process_queue(state["total_units"], state["total_free_units"])
            print("Admission queue processing complete.", flush=True)

        except Exception as e:
            print(f"Worker crash: {e}", flush=True)

        print(f"Sleeping for {WORKER_INTERVAL_SECONDS}s...", flush=True)
        time.sleep(WORKER_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
