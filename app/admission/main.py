import os
import configparser
import uvicorn
import secrets
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from fastapi import Body, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

CODE_EXPIRY_HOURS = int(os.environ.get("CODE_EXPIRY_HOURS", "24"))
DEAD_STATUS_SQL = "('deleted', 'deleting', 'failure')"
LIKELY_ACTIVE_STATUSES = ["active", "trialing", "past_due"]

# Database connection settings
DB_URL = os.environ["DB_URL"]

SPECS_INI_PATH = os.getenv("SPECS_INI_PATH", "/cloud-init/specs.ini")
PVE_TOKEN_DIR = os.getenv("PVE_TOKEN_DIR", "/secrets/pve")

_hosts = {
    "total_free_units": 0,
    "total_units": 0,
    "capacity": {},
    "status": {},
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


def reconcile_hosts(cur):
    ext = ".token"
    host_ips = sorted(
        fname[:-len(ext)]
        for fname in os.listdir(PVE_TOKEN_DIR)
        if fname.endswith(ext)
    )
    for host_ip in host_ips:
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


def get_active_sandbox_units():
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(f'''
                SELECT COALESCE(SUM(def.vps_unit), 0)
                FROM "Sandbox" def
                JOIN "ProvisionVPS" vps ON def.provision_id = vps.provision_id
                WHERE def.status NOT IN {DEAD_STATUS_SQL}
                  AND vps.status NOT IN {DEAD_STATUS_SQL}
            ''')
            return cur.fetchone()[0]


def insert_admission_code(
    cur,
    uid: int | None,
    max_uses: int,
    expiry_hours: int,
    bonus: dict | None = None,
):
    code = secrets.token_hex(4).upper()
    cur.execute(
        '''
        INSERT INTO "AdmissionCode" (code, uid, bonus, max_uses, expires_at)
        VALUES (%s, %s, %s, %s, now() + (%s * interval '1 hour'))
        ''',
        (
            code,
            uid,
            Jsonb(bonus) if bonus is not None else None,
            max_uses,
            expiry_hours,
        )
    )
    return code


def _validated_code(cur, code: str, uid: int, for_update: bool = False):
    # SELECT ... FOR UPDATE takes an exclusive row lock on each returned row
    # until this transaction commits or rolls back. A concurrent SELECT ...
    # FOR UPDATE targeting the same row waits for that lock, then evaluates
    # the WHERE clause to avoid double-spending.
    lock_clause = " FOR UPDATE" if for_update else ""
    cur.execute(
        f'''
        SELECT code, bonus
        FROM "AdmissionCode"
        WHERE code = %s
          AND (uid IS NULL OR uid = %s)
          AND used_count < max_uses
          AND (expires_at IS NULL OR expires_at > now())
        {lock_clause}
        ''',
        (code, uid)
    )
    return cur.fetchone()


with psycopg.connect(DB_URL, autocommit=True) as conn:
    with conn.cursor() as cur:
        cur.execute('''
            CREATE TABLE IF NOT EXISTS "AdmissionHost" (
                id SERIAL PRIMARY KEY,
                host TEXT NOT NULL UNIQUE,
                provider TEXT NOT NULL,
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
        reconcile_hosts(cur)
        cur.execute('SELECT host, provider, status FROM "AdmissionHost"')
        for row in cur.fetchall():
            host = row["host"]
            _hosts["capacity"][host] = {
                "provider": row["provider"],
                "capacity": None,
            }
            _hosts["status"][host] = row["status"]



app = FastAPI()


@app.post("/api/v1/host/toggle-status/{host}")
def toggle_host_status(host: str, uid: int = Header(alias="X-User-Uid")):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin only")

    with psycopg.connect(DB_URL) as conn:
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
            if host in _hosts["status"]:
                _hosts["status"][host] = new_status

            return {"host": host, "status": new_status}


@app.delete("/api/v1/host/{host}")
def delete_host(host: str, uid: int = Header(alias="X-User-Uid")):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin only")

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute('DELETE FROM "AdmissionHost" WHERE host = %s', (host,))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Host not found")

            _hosts["capacity"].pop(host, None)
            _hosts["status"].pop(host, None)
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


class AdmissionCodeGenerateRequest(BaseModel):
    uid: int | None = None
    max_uses: int = Field(default=1, ge=1)
    expiry_hours: int = Field(default=CODE_EXPIRY_HOURS, ge=0)
    trial_hours_addition: int | None = Field(default=None, ge=0)


@app.post("/api/v1/code/generate")
def generate_admission_code(
    payload: AdmissionCodeGenerateRequest,
    uid: int = Header(alias="X-User-Uid")
):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin only")

    bonus = None
    if payload.trial_hours_addition is not None:
        bonus = {"trial_hours_addition": payload.trial_hours_addition}

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            code = insert_admission_code(
                cur,
                uid=payload.uid,
                max_uses=payload.max_uses,
                expiry_hours=payload.expiry_hours,
                bonus=bonus,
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
            valid = _validated_code(cur, code, uid) is not None

    return {"valid": valid}


@app.post("/api/v1/code/redeem")
def redeem_admission_code(
    invite_code: str = Body(embed=True),
    uid: int = Header(alias="X-User-Uid")
):
    code = invite_code.strip()
    if not code:
        raise HTTPException(status_code=400, detail="invalid_code")

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            admission_code = _validated_code(cur, code, uid, for_update=True)
            if not admission_code:
                raise HTTPException(status_code=400, detail="invalid_code")

            bonus = admission_code["bonus"] or {}
            cur.execute(
                '''
                UPDATE "BillingSubs"
                SET bonus = bonus || %s::jsonb
                WHERE uid = %s
                  AND paygate_status = ANY(%s)
                RETURNING bonus
                ''',
                (Jsonb(bonus), uid, LIKELY_ACTIVE_STATUSES)
            )
            sub = cur.fetchone()
            if not sub:
                raise HTTPException(
                    status_code=404,
                    detail="active_subscription_required"
                )

            cur.execute(
                '''
                UPDATE "AdmissionCode"
                SET used_count = used_count + 1
                WHERE code = %s
                RETURNING used_count, max_uses
                ''',
                (code,)
            )
            usage = cur.fetchone()
            cur.execute('DELETE FROM "AdmissionQueue" WHERE uid = %s', (uid,))

    return {
        "status": "ok",
        "bonus": sub["bonus"],
        "used_count": usage["used_count"],
        "max_uses": usage["max_uses"],
    }


@app.get("/api/v1/availability")
def get_availability(
    quick_check: bool = True,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT COUNT(*) FROM "AdmissionCode" WHERE expires_at > now()')
            pending = cur.fetchone()[0]

            cur.execute('SELECT 1 FROM "AdmissionQueue" WHERE uid = %s', (uid,))
            on_waitlist = cur.fetchone() is not None

    total_free_units = _hosts["total_free_units"] if quick_check else min(
        _hosts["total_free_units"],
        max(0, _hosts["total_units"] - get_active_sandbox_units()),
    )

    return {
        "general_avail": max(0, total_free_units - pending),
        "total_free_units": total_free_units,
        "pending": pending,
        "on_waitlist": on_waitlist
    }


@app.put("/api/v1/waitlist")
def join_waitlist(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute('''
                INSERT INTO "AdmissionQueue" (uid) VALUES (%s)
                ON CONFLICT (uid) DO NOTHING
            ''', (uid,))
    return {"status": "ok"}


@app.delete("/api/v1/waitlist")
def quit_waitlist(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute('DELETE FROM "AdmissionQueue" WHERE uid = %s', (uid,))
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
