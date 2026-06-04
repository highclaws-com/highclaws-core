import json
import os
import re

import psycopg
import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from psycopg.types.json import Jsonb


DB_CONN_INFO = os.environ["DB_CONN_INFO"]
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


def create_tables() -> None:
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS "EventSessionWatch" (
                id SERIAL PRIMARY KEY,
                session_id TEXT NOT NULL UNIQUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS "EventCronJobWatch" (
                id SERIAL PRIMARY KEY,
                job_id TEXT NOT NULL UNIQUE,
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


@app.post("/api/v1/watch/toggle/session/{session_id}")
def toggle_watch_session(session_id: str):
    check_session_id(session_id)

    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        deleted = conn.execute(
            """
            DELETE FROM "EventSessionWatch"
            WHERE session_id = %s
            RETURNING id
            """,
            (session_id,),
        ).fetchone()
        if deleted is not None:
            return {"watching": False}

        conn.execute(
            """
            INSERT INTO "EventSessionWatch" (session_id)
            VALUES (%s)
            """,
            (session_id,),
        )
    return {"watching": True}


@app.post("/api/v1/watch/toggle/job/{job_id}")
def toggle_watch_job(job_id: str):
    check_job_id(job_id)

    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        deleted = conn.execute(
            """
            DELETE FROM "EventCronJobWatch"
            WHERE job_id = %s
            RETURNING id
            """,
            (job_id,),
        ).fetchone()
        if deleted is not None:
            return {"watching": False}

        conn.execute(
            """
            INSERT INTO "EventCronJobWatch" (job_id)
            VALUES (%s)
            """,
            (job_id,),
        )
    return {"watching": True}


@app.get("/api/v1/watch/sessions")
def list_watch_sessions(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            SELECT id, session_id, created_at
            FROM "EventSessionWatch"
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()
    return {
        "data": [
            {"id": row[0], "session_id": row[1], "created_at": row[2]}
            for row in rows
        ],
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/v1/watch/jobs")
def list_watch_jobs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            SELECT id, job_id, created_at
            FROM "EventCronJobWatch"
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()
    return {
        "data": [
            {"id": row[0], "job_id": row[1], "created_at": row[2]}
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
    try:
        event = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="invalid json")

    if not isinstance(event, dict) or not isinstance(event.get("context"), dict):
        raise HTTPException(status_code=400, detail="invalid event")

    ev_type = event.get("event_type")
    context = event["context"]
    if not isinstance(ev_type, str):
        raise HTTPException(status_code=400, detail="invalid event_type")

    if ev_type == "agent:end":
        watch_table = "EventSessionWatch"
        watch_column = "session_id"
        watch_value = context.get("session_id")
        if not isinstance(watch_value, str):
            raise HTTPException(status_code=400, detail="invalid session_id")
        check_session_id(watch_value)
    elif ev_type == "cronjob:news":
        watch_table = "EventCronJobWatch"
        watch_column = "job_id"
        watch_value = context.get("job_id")
        if not isinstance(watch_value, str):
            raise HTTPException(status_code=400, detail="invalid job_id")
        check_job_id(watch_value)
    else:
        return {"inserted": 0, "errmsg": f"unsupported event_type: {ev_type}"}

    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            f"""
            INSERT INTO "EventMsg" (target_id, ev_type, unread, payload)
            SELECT %s, %s, TRUE, %s
            FROM "{watch_table}"
            WHERE {watch_column} = %s
            RETURNING id
            """,
            (watch_value, ev_type, Jsonb(event), watch_value),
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
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()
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
    }


if __name__ == "__main__":
    create_tables()
    uvicorn.run(app, host="0.0.0.0", port=8000)
