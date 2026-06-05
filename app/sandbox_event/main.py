import json
import os
import re
from urllib import error, parse, request

import psycopg
import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from psycopg.types.json import Jsonb


DB_CONN_INFO = os.environ["DB_CONN_INFO"]
HERMES_API_BASE_URL = os.environ["HERMES_API_BASE_URL"].rstrip("/")
HERMES_API_KEY = os.environ.get("HERMES_API_KEY", "")
JOB_ID_RE = re.compile(r"^[a-f0-9]{12}$")
MAX_BODY_BYTES = 256 * 1024

app = FastAPI(title="Sandbox Event Service")


def check_job_id(job_id: str) -> None:
    if not JOB_ID_RE.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="invalid job_id")


def hermes_api_relay(path: str, params: dict) -> dict:
    query = parse.urlencode(params)
    url = f"{HERMES_API_BASE_URL}{path}"
    if query:
        url = f"{url}?{query}"

    req = request.Request(
        url,
        headers={"Authorization": f"Bearer {HERMES_API_KEY}"},
        method="GET",
    )
    try:
        with request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise HTTPException(status_code=exc.code, detail=detail)
    except (error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502, detail=f"Hermes API request failed: {exc}")


def create_tables() -> None:
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS "EventCronJobWatch" (
                job_id TEXT PRIMARY KEY,
                watching BOOLEAN NOT NULL DEFAULT FALSE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS "EventGroupMsg" (
                target_id TEXT PRIMARY KEY,
                target_type TEXT NOT NULL,
                unread BOOLEAN NOT NULL DEFAULT TRUE,
                read_state_updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS "EventPayload" (
                id SERIAL PRIMARY KEY,
                target_id TEXT NOT NULL REFERENCES "EventGroupMsg"(target_id) ON DELETE CASCADE,
                payload JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )


@app.post("/api/v1/watch/job/toggle/{job_id}")
def toggle_watch_job(job_id: str):
    check_job_id(job_id)

    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        updated = conn.execute(
            """
            UPDATE "EventCronJobWatch"
            SET watching = NOT watching
            WHERE job_id = %s
            RETURNING watching
            """,
            (job_id,),
        ).fetchone()
        if updated is not None:
            return {"watching": updated[0]}

        row = conn.execute(
            """
            INSERT INTO "EventCronJobWatch" (job_id, watching)
            VALUES (%s, TRUE)
            RETURNING watching
            """,
            (job_id,),
        ).fetchone()
    return {"watching": row[0]}


@app.get("/api/v1/cronjobs")
def list_cronjobs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    include_disabled: bool = Query(False),
):
    response = hermes_api_relay(
        "/api/jobs",
        {"include_disabled": str(include_disabled).lower()},
    )
    jobs = response["jobs"]

    page = jobs[offset : offset + limit]
    job_ids = [item["id"] for item in page]
    if job_ids:
        with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
            rows = conn.execute(
                """
                SELECT job_id, watching
                FROM "EventCronJobWatch"
                WHERE job_id = ANY(%s)
                """,
                (job_ids,),
            ).fetchall()
        watched = dict(rows)
        for item in page:
            item["watching"] = watched.get(item["id"], False)
    return {
        "data": page,
        "limit": limit,
        "offset": offset,
        "has_more": offset + limit < len(jobs),
    }


@app.post("/api/v1/event")
async def record_event(request: Request):
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="request body too large")
    event = json.loads(body)
    ev_type = event["event_type"]
    context = event["context"]

    if ev_type not in ("job:end", "job:thinking"):
        return {"inserted": 0, "errmsg": f"unsupported event_type: {ev_type}"}

    if ev_type == "job:thinking":
        session_id = context.get("session_id", "")
        parts = session_id.split("_")
        if len(parts) < 2:
            return {"inserted": 0, "errmsg": f"invalid session_id format: {session_id}"}
        job_id = parts[1]
    elif ev_type == "job:end":
        job_id = context["job_id"]
    else:
        raise NotImplementedError(f"Unsupported ev_type that bypassed check: {ev_type}")

    check_job_id(job_id)

    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        row = conn.execute(
            """
            SELECT watching
            FROM "EventCronJobWatch"
            WHERE job_id = %s
            """,
            (job_id,),
        ).fetchone()
        watching = row[0] if row is not None else False
        if not watching:
            # Silently drop event payloads for unwatched jobs
            return {"inserted": 0}

        conn.execute(
            """
            INSERT INTO "EventGroupMsg" (target_id, target_type, unread)
            VALUES (%s, %s, TRUE)
            ON CONFLICT (target_id) DO UPDATE
            SET target_type = EXCLUDED.target_type,
                unread = TRUE
            """,
            (job_id, "cronjob"),
        )
        conn.execute(
            """
            INSERT INTO "EventPayload" (target_id, payload)
            VALUES (%s, %s)
            """,
            (job_id, Jsonb(event)),
        )
        conn.execute(
            """
            DELETE FROM "EventPayload"
            WHERE target_id = %s
              AND id NOT IN (
                SELECT id
                FROM "EventPayload"
                WHERE target_id = %s
                ORDER BY created_at DESC, id DESC
                LIMIT 3
              )
            """,
            (job_id, job_id),
        )

    return {"inserted": 1}


@app.get("/api/v1/events")
def list_events(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            SELECT m.target_id, m.target_type, m.unread,
                m.read_state_updated_at, m.created_at,
                (SELECT MAX(created_at) FROM "EventPayload" p WHERE p.target_id = m.target_id) as latest_payload_at
            FROM "EventGroupMsg" m
            ORDER BY latest_payload_at DESC NULLS LAST, m.target_id DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()
        target_ids = [row[0] for row in rows]
        payload_rows = []
        if target_ids:
            payload_rows = conn.execute(
                """
                SELECT id, target_id, payload, created_at
                FROM "EventPayload"
                WHERE target_id = ANY(%s)
                ORDER BY target_id, created_at DESC, id DESC
                """,
                (target_ids,),
            ).fetchall()
        unread_total = conn.execute(
            """
            SELECT COUNT(*)
            FROM "EventGroupMsg"
            WHERE unread
            """
        ).fetchone()[0]

    payloads_by_target = {target_id: [] for target_id in target_ids}
    for row in payload_rows:
        payloads_by_target[row[1]].append(
            {
                "id": row[0],
                "target_id": row[1],
                "payload": row[2],
                "created_at": row[3],
            }
        )

    return {
        "data": [
            {
                "target_id": row[0],
                "target_type": row[1],
                "unread": row[2],
                "read_state_updated_at": row[3],
                "created_at": row[4],
                "updated_at": row[5],
                "payloads": payloads_by_target[row[0]],
            }
            for row in rows
        ],
        "limit": limit,
        "offset": offset,
        "unread_total": unread_total,
    }


@app.post("/api/v1/event/read/toggle/{target_id}")
def toggle_event_read(target_id: str):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        row = conn.execute(
            """
            UPDATE "EventGroupMsg"
            SET unread = NOT unread,
                read_state_updated_at = now()
            WHERE target_id = %s
            RETURNING target_id, unread, read_state_updated_at
            """,
            (target_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="event not found")
    return {
        "target_id": row[0],
        "unread": row[1],
        "read_state_updated_at": row[2],
    }


@app.post("/api/v1/event/read/all")
def mark_all_events_read():
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            UPDATE "EventGroupMsg"
            SET unread = FALSE,
                read_state_updated_at = now()
            WHERE unread
            RETURNING target_id
            """
        ).fetchall()
    return {"updated": len(rows), "unread_total": 0}


if __name__ == "__main__":
    create_tables()
    uvicorn.run(app, host="0.0.0.0", port=8000)
