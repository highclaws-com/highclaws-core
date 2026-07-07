import os
import configparser
import uvicorn
import secrets
import json
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, Header, HTTPException

CODE_EXPIRY_HOURS = int(os.environ.get("CODE_EXPIRY_HOURS", "24"))

# Database connection settings
DB_URL = os.environ["DB_URL"]

SPECS_INI_PATH = os.getenv("SPECS_INI_PATH", "/cloud-init/specs.ini")
PVE_TOKEN_DIR = os.getenv("PVE_TOKEN_DIR", "/secrets/pve")

_hosts = {
    "free_units": 0,
    "capacity": {},
    "usage": {}
}
PROVIDER_VPS = ""
VPS_UNIT_MEMORY_GIB = 0
VPS_UNIT_DISK_GIB = 0


def _parse_vps_specs_unit():
    global PROVIDER_VPS, VPS_UNIT_MEMORY_GIB, VPS_UNIT_DISK_GIB
    config = configparser.ConfigParser()
    config.read(SPECS_INI_PATH)
    PROVIDER_VPS = config.get("provider", "vps")

    max_ram = 0.0
    max_disk = 0.0
    for section in config.sections():
        if section.startswith(f"{PROVIDER_VPS}."):
            vps_unit = float(config.get(section, "vps_unit"))
            req_mem = float(config.get(section, "required_memory"))
            req_disk = float(config.get(section, "required_disk_size"))
            max_ram = max(max_ram, req_mem / vps_unit)
            max_disk = max(max_disk, req_disk / vps_unit)

    if max_ram <= 0 or max_disk <= 0:
        raise ValueError("VPS spec max_ram and max_disk must be > 0")

    VPS_UNIT_MEMORY_GIB = max_ram
    VPS_UNIT_DISK_GIB = max_disk


_parse_vps_specs_unit()


try:
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('''
                CREATE TABLE IF NOT EXISTS "AdmissionHost" (
                    id SERIAL PRIMARY KEY,
                    host TEXT NOT NULL UNIQUE,
                    provider TEXT NOT NULL,
                    capacity JSONB,
                    status TEXT NOT NULL DEFAULT 'draining',
                    CHECK (status IN ('online', 'draining'))
                );
                CREATE TABLE IF NOT EXISTS "AdmissionQueue" (
                    uid INTEGER PRIMARY KEY,
                    priority INTEGER NOT NULL DEFAULT 5,
                    reachout_cnt INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
                );
                CREATE TABLE IF NOT EXISTS "AdmissionCode" (
                    code TEXT PRIMARY KEY,
                    uid INTEGER,
                    bonus JSONB,
                    priority_boost INTEGER NOT NULL DEFAULT 0,
                    max_uses INTEGER NOT NULL DEFAULT 1,
                    used_count INTEGER NOT NULL DEFAULT 0,
                    expires_at TIMESTAMP WITH TIME ZONE,
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                    CHECK (max_uses >= 1),
                    CHECK (used_count >= 0)
                );
                CREATE INDEX IF NOT EXISTS idx_admissioncode_expires_at
                    ON "AdmissionCode" (expires_at);
            ''')

        with conn.cursor(row_factory=dict_row) as cur:
            host_ips = []
            for fname in os.listdir(PVE_TOKEN_DIR):
                ext = ".token"
                if fname.endswith(ext):
                    host_ip = fname[:-len(ext)]
                    host_ips.append(host_ip)

                    cur.execute('''
                        INSERT INTO "AdmissionHost" (host, provider)
                        VALUES (%s, %s)
                        ON CONFLICT (host) DO NOTHING
                    ''', (host_ip, PROVIDER_VPS))

            if host_ips:
                cur.execute(
                    'UPDATE "AdmissionHost" SET status = \'draining\' '
                    'WHERE host != ALL(%s)',
                    (host_ips,)
                )
            else:
                cur.execute('UPDATE "AdmissionHost" SET status = \'draining\'')

            cur.execute('SELECT * FROM "AdmissionHost"')
            _hosts["capacity"] = {
                row.pop("host"): row
                for row in cur.fetchall()
            }

except Exception as e:
    print(f"Init fail: {e}")



app = FastAPI()


@app.post("/api/v1/host/toggle-status/{host}")
def toggle_host_status(host: str, uid: int = Header(alias="X-User-Uid")):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin only")

    with psycopg.connect(DB_URL, autocommit=True) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                'SELECT status FROM "AdmissionHost" WHERE host = %s',
                (host,)
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Host not found")

            new_status = 'draining' if row['status'] == 'online' else 'online'
            cur.execute(
                'UPDATE "AdmissionHost" SET status = %s WHERE host = %s',
                (new_status, host)
            )
            if host in _hosts["capacity"]:
                _hosts["capacity"][host]['status'] = new_status

            return {"host": host, "status": new_status}


@app.delete("/api/v1/host/{host}")
def delete_host(host: str, uid: int = Header(alias="X-User-Uid")):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin only")

    with psycopg.connect(DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('DELETE FROM "AdmissionHost" WHERE host = %s', (host,))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Host not found")

    _hosts["capacity"].pop(host, None)
    _hosts["usage"].pop(host, None)

    return {"status": "ok"}


@app.get("/api/v1/host/state")
def get_host_state(uid: int = Header(alias="X-User-Uid")):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin only")

    return {
        **_hosts,
        "vps_unit_memory_gib": VPS_UNIT_MEMORY_GIB,
        "vps_unit_disk_gib": VPS_UNIT_DISK_GIB,
    }


@app.post("/internal/sync-usage")
def sync_usage(payload: dict):
    _hosts.update(payload)
    return {"status": "ok"}


@app.post("/api/v1/code/generate")
def generate_admission_code(
    payload: dict,
    uid: int = Header(alias="X-User-Uid")
):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin only")

    req_uid = payload.get("uid", None)
    max_uses = payload.get("max_uses", 1)
    expiry_hours = payload.get("expiry_hours", CODE_EXPIRY_HOURS)

    code = secrets.token_hex(4).upper()
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                '''
                INSERT INTO "AdmissionCode" (code, uid, max_uses, expires_at)
                VALUES (%s, %s, %s, now() + (%s * interval '1 hour'))
                ''',
                (code, req_uid, max_uses, expiry_hours)
            )

    return {"code": code}


@app.get("/api/v1/code/validate")
def validate_admission_code(
    invite_code: str,
    uid: int = Header(alias="X-User-Uid")
):
    code = invite_code.strip()
    if not code:
        return {"valid": False}

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                '''
                SELECT 1
                FROM "AdmissionCode"
                WHERE code = %s
                  AND (uid IS NULL OR uid = %s)
                  AND used_count < max_uses
                  AND (expires_at IS NULL OR expires_at > now())
                ''',
                (code, uid)
            )
            valid = cur.fetchone() is not None

    return {"valid": valid}


@app.get("/api/v1/status")
def get_status(
    invite_code: str | None = None,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT COUNT(*) FROM "AdmissionCode" WHERE expires_at > now()')
            pending = cur.fetchone()[0]

            cur.execute('SELECT 1 FROM "AdmissionQueue" WHERE uid = %s', (uid,))
            on_waitlist = cur.fetchone() is not None

    return {
        "available": max(0, _hosts["free_units"] - pending),
        "on_waitlist": on_waitlist
    }


@app.put("/api/v1/waitlist")
def join_waitlist(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('''
                INSERT INTO "AdmissionQueue" (uid) VALUES (%s)
                ON CONFLICT (uid) DO NOTHING
            ''', (uid,))
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
