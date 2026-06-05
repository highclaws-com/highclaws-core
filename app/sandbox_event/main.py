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
MAX_ID_LENGTH = 200

app = FastAPI(title="Sandbox Event Service")


def check_session_id(session_id: str) -> None:
    if not session_id or len(session_id) > MAX_ID_LENGTH:
        raise HTTPException(status_code=400, detail="invalid session_id")


def check_job_id(job_id: str) -> None:
    if not JOB_ID_RE.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="invalid job_id")


def cron_job_id_from_session_id(session_id: str) -> str | None:
    parts = session_id.split("_", 3)
    if len(parts) == 4 and parts[0] == "cron":
        return parts[1]
    return None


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
            CREATE TABLE IF NOT EXISTS "EventSessionWatch" (
                id SERIAL PRIMARY KEY,
                session_id TEXT NOT NULL UNIQUE,
                watching BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS "EventCronJobWatch" (
                id SERIAL PRIMARY KEY,
                job_id TEXT NOT NULL UNIQUE,
                watching BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS "EventMsg" (
                id SERIAL PRIMARY KEY,
                target_id TEXT NOT NULL,
                ev_type TEXT NOT NULL,
                unread BOOLEAN NOT NULL DEFAULT TRUE,
                read_state_updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                payload JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )


@app.post("/api/v1/watch/session/toggle/{session_id}")
def toggle_watch_session(session_id: str):
    check_session_id(session_id)
    job_id = cron_job_id_from_session_id(session_id)
    if job_id is not None:
        return toggle_watch_job(job_id)

    implied_watching = session_id.startswith("cron_")

    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        updated = conn.execute(
            """
            UPDATE "EventSessionWatch"
            SET watching = NOT watching
            WHERE session_id = %s
            RETURNING watching
            """,
            (session_id,),
        ).fetchone()
        if updated is not None:
            return {"watching": updated[0]}

        row = conn.execute(
            """
            INSERT INTO "EventSessionWatch" (session_id, watching)
            VALUES (%s, %s)
            RETURNING watching
            """,
            (session_id, not implied_watching),
        ).fetchone()
    return {"watching": row[0]}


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
            VALUES (%s, FALSE)
            RETURNING watching
            """,
            (job_id,),
        ).fetchone()
    return {"watching": row[0]}


@app.get("/api/v1/sessions")
def list_sessions(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    response = hermes_api_relay(
        "/api/sessions",
        {
            "limit": limit,
            "offset": offset,
            "exclude_source": "cron,api_server",
            "include_children": "false",
        },
    )
    sessions = response["data"]
    session_ids = [item["id"] for item in sessions]
    if session_ids:
        with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
            rows = conn.execute(
                """
                SELECT session_id, watching
                FROM "EventSessionWatch"
                WHERE session_id = ANY(%s)
                """,
                (session_ids,),
        ).fetchall()
        watched = dict(rows)
        for item in sessions:
            item["watching"] = watched.get(item["id"], False)
    return response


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
            item["watching"] = watched.get(item["id"], True)
    return {
        "object": "list",
        "data": page,
        "jobs": page,
        "limit": limit,
        "offset": offset,
        "has_more": offset + limit < len(jobs),
    }


@app.get("/api/v1/watch/sessions")
def list_watch_sessions(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            SELECT id, session_id, watching, created_at
            FROM "EventSessionWatch"
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()
    return {
        "data": [
            {
                "id": row[0],
                "session_id": row[1],
                "watching": row[2],
                "created_at": row[3],
            }
            for row in rows
        ],
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/v1/watch/cronjobs")
def list_watch_cronjobs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            SELECT id, job_id, watching, created_at
            FROM "EventCronJobWatch"
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()
    return {
        "data": [
            {
                "id": row[0],
                "job_id": row[1],
                "watching": row[2],
                "created_at": row[3],
            }
            for row in rows
        ],
        "limit": limit,
        "offset": offset,
    }


@app.post("/api/v1/event")
async def record_event(request: Request):
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="request body too large")
    event = json.loads(body)
    ev_type = event["event_type"]
    context = event["context"]

    if ev_type == "agent:end":
        session_id = context["session_id"]
        check_session_id(session_id)
        job_id = cron_job_id_from_session_id(session_id)
        if job_id is not None:
            watch_table = "EventCronJobWatch"
            watch_column = "job_id"
            watch_value = job_id
            target_id = watch_value
            implied_watching = True
        else:
            watch_table = "EventSessionWatch"
            watch_column = "session_id"
            watch_value = session_id
            target_id = str(context["chat_id"])
            implied_watching = False
    elif ev_type == "cronjob:news":
        watch_table = "EventCronJobWatch"
        watch_column = "job_id"
        watch_value = context["job_id"]
        check_job_id(watch_value)
        target_id = watch_value
        implied_watching = True
    else:
        return {"inserted": 0, "errmsg": f"unsupported event_type: {ev_type}"}

    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        row = conn.execute(
            f"""
            SELECT watching
            FROM "{watch_table}"
            WHERE {watch_column} = %s
            """,
            (watch_value,),
        ).fetchone()
        should_insert = row[0] if row is not None else implied_watching
        if not should_insert:
            return {"inserted": 0}

        rows = conn.execute(
            f"""
            INSERT INTO "EventMsg" (target_id, ev_type, unread, payload)
            VALUES (%s, %s, TRUE, %s)
            RETURNING id
            """,
            (target_id, ev_type, Jsonb(event)),
        ).fetchall()

    return {"inserted": len(rows)}


@app.get("/api/v1/events")
def list_events(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            SELECT
                id, target_id, ev_type, unread, read_state_updated_at,
                payload, created_at
            FROM "EventMsg"
            WHERE target_id IN (
                SELECT target_id
                FROM "EventMsg"
                GROUP BY target_id
                ORDER BY MAX(created_at) DESC, target_id DESC
                LIMIT 3
            )
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()
        unread_total = conn.execute(
            """
            SELECT COUNT(*)
            FROM "EventMsg"
            WHERE unread
              AND target_id IN (
                SELECT target_id
                FROM "EventMsg"
                GROUP BY target_id
                ORDER BY MAX(created_at) DESC, target_id DESC
                LIMIT 3
              )
            """
        ).fetchone()[0]
    return {
        "data": [
            {
                "id": row[0],
                "target_id": row[1],
                "ev_type": row[2],
                "unread": row[3],
                "read_state_updated_at": row[4],
                "payload": row[5],
                "created_at": row[6],
            }
            for row in rows
        ],
        "limit": limit,
        "offset": offset,
        "unread_total": unread_total,
    }


@app.post("/api/v1/event/read/toggle/{event_id}")
def toggle_event_read(event_id: int):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        row = conn.execute(
            """
            UPDATE "EventMsg"
            SET unread = NOT unread,
                read_state_updated_at = now()
            WHERE id = %s
            RETURNING id, unread, read_state_updated_at
            """,
            (event_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="event not found")
    return {
        "id": row[0],
        "unread": row[1],
        "read_state_updated_at": row[2],
    }


@app.post("/api/v1/event/read/all")
def mark_all_events_read():
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            UPDATE "EventMsg"
            SET unread = FALSE,
                read_state_updated_at = now()
            WHERE unread
            RETURNING id
            """
        ).fetchall()
    return {"updated": len(rows), "unread_total": 0}


if __name__ == "__main__":
    create_tables()
    uvicorn.run(app, host="0.0.0.0", port=8000)
