import os
import configparser
import uvicorn
import psycopg
from psycopg.rows import dict_row
from fastapi import Body, FastAPI, Header, HTTPException, Query
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST
from pydantic import BaseModel, Field

from metrics import generate_metrics
from utils import (
    LIKELY_ACTIVE_STATUSES,
    get_host_candidates,
    get_inviting_units,
    get_reserved_sandbox_units,
    insert_admission_code,
    reconcile_hosts,
    upsert_waitlist_user,
    validated_code,
)

CODE_EXPIRY_HOURS = int(os.environ.get("CODE_EXPIRY_HOURS", "24"))

# Database connection settings
DB_URL = os.environ["DB_URL"]

SPECS_INI_PATH = os.getenv("SPECS_INI_PATH", "/cloud-init/specs.ini")
PVE_TOKEN_DIR = os.getenv("PVE_TOKEN_DIR", "/secrets/pve")
CLOUD_INIT_SPEC_PROVIDER_VPS = os.environ["CLOUD_INIT_SPEC_PROVIDER_VPS"]
FREE_MEMORY_GIB_PER_VPS_UNIT = int(os.environ["FREE_MEMORY_GIB_PER_VPS_UNIT"])
STORAGE_GIB_PER_VPS_UNIT = int(os.environ["STORAGE_GIB_PER_VPS_UNIT"])
SYSTEM_RESERVED_DISK_GIB = int(os.environ["SYSTEM_RESERVED_DISK_GIB"])
JFS_BKUP_LOOP_SIZE_MB = int(os.environ["JFS_BKUP_LOOP_SIZE_MB"])

_hosts = {
    "total_free_units": 0,
    "total_units": 0,
    "max_host_free_units": 0,
    "capacity": {},
    "status": {},
    "usage": {}
}
VPS_UNIT_MEMORY_GIB = 0
VPS_UNIT_DISK_GIB = 0
MAX_PUBLIC_VPS_UNIT = 0


def _read_spec_section(config, section):
    # Same "extends" rule as rq_provision's read_spec_section().
    fields = dict(config[section])
    if parent := fields.pop("extends", None):
        fields = {**_read_spec_section(config, parent), **fields}
    return fields


def _eval_spec_fields(fields):
    # Same "=" rule as rq_provision's eval_spec_fields().
    names = {}
    for key, value in fields.items():
        if value.startswith("="):
            names[key] = eval(value[1:], globals(), names)
            fields[key] = str(names[key])
    return fields


def _parse_vps_specs_unit():
    global VPS_UNIT_MEMORY_GIB, VPS_UNIT_DISK_GIB, MAX_PUBLIC_VPS_UNIT
    config = configparser.ConfigParser()
    config.read(SPECS_INI_PATH)

    max_ram = 0.0
    max_disk = 0.0
    for section in config.sections():
        if section.startswith(f"{CLOUD_INIT_SPEC_PROVIDER_VPS}."):
            spec = _eval_spec_fields(_read_spec_section(config, section))
            vps_unit = float(spec["vps_unit"])
            req_mem = float(spec["required_memory"])
            req_disk = float(spec["required_disk_size"])
            max_ram = max(max_ram, req_mem / vps_unit)
            max_disk = max(max_disk, req_disk / vps_unit)
            if spec.get("public") == "true":
                MAX_PUBLIC_VPS_UNIT = max(MAX_PUBLIC_VPS_UNIT, int(vps_unit))

    if max_ram <= 0 or max_disk <= 0:
        raise ValueError("VPS spec max_ram and max_disk must be > 0")

    VPS_UNIT_MEMORY_GIB = max_ram
    VPS_UNIT_DISK_GIB = max_disk


_parse_vps_specs_unit()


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
                email TEXT NOT NULL,
                invite_code TEXT,
                priority INTEGER NOT NULL DEFAULT 5,
                reachout_cnt INTEGER NOT NULL DEFAULT 0,
                reachout_timestamp TIMESTAMP WITH TIME ZONE,
                created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS "AdmissionCode" (
                code TEXT PRIMARY KEY,
                uid INTEGER,
                bonus JSONB,
                priority_boost INTEGER NOT NULL DEFAULT 1,
                max_uses INTEGER NOT NULL DEFAULT 1,
                used_count INTEGER NOT NULL DEFAULT 0,
                expires_at TIMESTAMP WITH TIME ZONE,
                created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                CHECK (code = upper(code)),
                CHECK (max_uses >= 1),
                CHECK (used_count >= 0)
            );
            -- Supports invite-code accounting by owner uid.
            CREATE INDEX IF NOT EXISTS idx_admissioncode_uid
                ON "AdmissionCode" (uid);
        ''')

    with conn.cursor(row_factory=dict_row) as cur:
        reconcile_hosts(cur, PVE_TOKEN_DIR, CLOUD_INIT_SPEC_PROVIDER_VPS)
        cur.execute('SELECT host, provider, status FROM "AdmissionHost"')
        for row in cur.fetchall():
            host = row["host"]
            _hosts["capacity"][host] = {
                "provider": row["provider"],
                "capacity": None,
            }
            _hosts["status"][host] = row["status"]



app = FastAPI()


@app.get("/internal/metrics")
def metrics():
    content = generate_metrics(_hosts)
    return Response(content, media_type=CONTENT_TYPE_LATEST)


@app.post("/internal/host/toggle-status/{host}")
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


@app.delete("/internal/host/{host}")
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


@app.get("/internal/host/state")
def get_host_state(
    provider: str | None = None,
    memory_gib: float | None = Query(default=None, gt=0),
    disk_gib: float | None = Query(default=None, gt=0),
    uid: int = Header(alias="X-User-Uid"),
):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin only")

    result = {
        **_hosts,
        "vps_unit_memory_gib": VPS_UNIT_MEMORY_GIB,
        "vps_unit_disk_gib": VPS_UNIT_DISK_GIB,
    }
    if None not in (provider, memory_gib, disk_gib):
        result["candidates"] = get_host_candidates(
            _hosts, provider, memory_gib, disk_gib
        )
    return result


@app.post("/internal/sync-usage")
def sync_usage(payload: dict):
    _hosts.update(payload)
    return {"status": "ok"}


class AdmissionCodeGenerateRequest(BaseModel):
    uid: int | None = None
    max_uses: int = Field(default=1, ge=1)
    expiry_hours: int = Field(default=CODE_EXPIRY_HOURS, ge=0)
    trial_hours_addition: int = Field(default=0, ge=0)
    model_quota_dollars_addition: int = Field(default=0, ge=0)
    priority_boost: int = Field(default=1, ge=0)


@app.post("/internal/code/generate")
def generate_admission_code(
    payload: AdmissionCodeGenerateRequest,
    uid: int = Header(alias="X-User-Uid")
):
    if uid != 1:
        raise HTTPException(status_code=403, detail="Admin only")

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            code = insert_admission_code(
                cur,
                uid=payload.uid,
                max_uses=payload.max_uses,
                expiry_hours=payload.expiry_hours,
                priority_boost=payload.priority_boost,
                bonus={
                    "trial_hours_addition": payload.trial_hours_addition,
                    "model_quota_dollars_addition": payload.model_quota_dollars_addition,
                },
            )

    return {"code": code}


@app.get("/api/v1/code/validate/{invite_code}")
def validate_admission_code(
    invite_code: str,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            code = validated_code(cur, invite_code, uid)

    return {"valid": code is not None, "detail": code}


@app.post("/api/v1/code/redeem")
def redeem_admission_code(
    invite_code: str = Body(embed=True),
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            admission_code = validated_code(cur, invite_code, uid, for_update=True)
            if not admission_code:
                raise HTTPException(status_code=400, detail="invalid_code")

            # Apply the trial-hour bonus to the active subscription. The model
            # bonus is applied to the open usage row below.
            code_bonus = admission_code["bonus"]
            cur.execute(
                '''
                UPDATE "BillingSubs"
                SET trial_hours_addition = %s
                WHERE uid = %s
                  AND paygate_status = ANY(%s)
                ''',
                (
                    code_bonus.get("trial_hours_addition", 0),
                    uid,
                    LIKELY_ACTIVE_STATUSES,
                )
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=404,
                    detail="active_subscription_required"
                )

            # Reset trial clocks on current, canceled, and email-linked subscriptions.
            cur.execute(
                '''
                UPDATE "BillingSubs"
                SET trial_started_at = NULL
                WHERE uid IN (
                    SELECT b.uid
                    FROM "AuthUsedEmail" a
                    JOIN "AuthUsedEmail" b ON a.email = b.email
                    WHERE a.uid = %s
                    UNION
                    SELECT %s
                )
                ''',
                (uid, uid)
            )

            cur.execute(
                '''
                UPDATE "BillingUsage"
                SET model_quota_dollars_addition =
                    model_quota_dollars_addition + %s,
                    last_code_redeemed_at = now()
                WHERE uid = %s
                  AND period_closed_at IS NULL
                ''',
                (
                    code_bonus.get("model_quota_dollars_addition", 0),
                    uid,
                )
            )

            cur.execute(
                '''
                UPDATE "AdmissionCode"
                SET used_count = used_count + 1
                WHERE code = %s
                RETURNING used_count, max_uses
                ''',
                (admission_code["code"],)
            )
            usage = cur.fetchone()
            cur.execute('DELETE FROM "AdmissionQueue" WHERE uid = %s', (uid,))

    return {
        "status": "ok",
        "bonus": code_bonus,
        "used_count": usage["used_count"],
        "max_uses": usage["max_uses"],
    }


@app.get("/api/v1/general_availability")
def get_general_availability(
    quick_check: bool = True,
    uid: int = Header(alias="X-User-Uid")
):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            inviting = get_inviting_units(cur)
            reserved = get_reserved_sandbox_units()

            cur.execute('SELECT 1 FROM "AdmissionQueue" WHERE uid = %s', (uid,))
            on_waitlist = cur.fetchone() is not None

    capacity_units = _hosts["total_units"]
    cached_free_units = _hosts["total_free_units"]
    available_units = cached_free_units if quick_check else min(
        cached_free_units,
        max(0, capacity_units - reserved),
    )
    general_avail = max(0, available_units - inviting)

    return {
        "general_avail": general_avail,
        "max_host_free_units": _hosts["max_host_free_units"],
        "max_public_vps_unit": MAX_PUBLIC_VPS_UNIT,
        "on_waitlist": on_waitlist,
        "details": {
            "available_units": available_units,
            "capacity_units": capacity_units,
            "cached_free_units": cached_free_units,
            "reserved": reserved,
            "inviting": inviting,
        }
    }


class WaitlistJoinRequest(BaseModel):
    email: str
    invite_code: str | None = None


@app.get("/api/v1/waitlist/emails")
def get_waitlist_emails(uid: int = Header(alias="X-User-Uid")):
    """Return the authenticated user's verified email destinations."""
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT email
                FROM "AuthUsedEmail"
                WHERE uid = %s
                ORDER BY email ASC
                ''',
                (uid,)
            )
            emails = [row["email"] for row in cur.fetchall()]

    return {"emails": emails}


@app.put("/api/v1/waitlist")
def join_waitlist(
    payload: WaitlistJoinRequest,
    uid: int = Header(alias="X-User-Uid")
):
    email = payload.email.strip().lower()

    priority_boost = 0
    invite_code = None
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                'SELECT 1 FROM "AuthUsedEmail" WHERE uid = %s AND email = %s',
                (uid, email)
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=400, detail="email_not_verified")

            if payload.invite_code:
                admission_code = validated_code(cur, payload.invite_code, uid)
                if not admission_code:
                    raise HTTPException(status_code=400, detail="invalid_code")
                invite_code = admission_code["code"]
                priority_boost = admission_code["priority_boost"]

            upsert_waitlist_user(
                cur,
                uid,
                email,
                priority_boost,
                invite_code,
            )

    return {"status": "ok", "priority_boost": priority_boost}


@app.delete("/api/v1/waitlist")
def quit_waitlist(uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute('DELETE FROM "AdmissionQueue" WHERE uid = %s', (uid,))
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
