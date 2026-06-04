import os

import psycopg
import uvicorn
from fastapi import FastAPI, Request
from psycopg.types.json import Jsonb


DB_CONN_INFO = os.environ["DB_CONN_INFO"]

app = FastAPI(title="Sandbox Event Service")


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
            CREATE TABLE IF NOT EXISTS "EventSessionMsg" (
                id SERIAL PRIMARY KEY,
                session_id TEXT NOT NULL,
                ev_type TEXT NOT NULL,
                unread BOOLEAN NOT NULL DEFAULT TRUE,
                read_state_updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                payload JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )


@app.post("/api/v1/watch/session/{session_id}")
def watch_session(session_id: str):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        row = conn.execute(
            """
            INSERT INTO "EventSessionWatch" (session_id)
            VALUES (%s)
            ON CONFLICT (session_id) DO UPDATE SET session_id = EXCLUDED.session_id
            RETURNING id, session_id, created_at
            """,
            (session_id,),
        ).fetchone()
    return {"id": row[0], "session_id": row[1], "created_at": row[2]}


@app.delete("/api/v1/watch/session/{session_id}")
def delete_watch_session(session_id: str):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            DELETE FROM "EventSessionWatch"
            WHERE session_id = %s
            RETURNING id
            """,
            (session_id,),
        ).fetchall()
    return {"deleted": len(rows)}


@app.get("/api/v1/watch/sessions")
def list_watch_sessions(limit: int = 50, offset: int = 0):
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


@app.post("/api/v1/event")
async def record_event(request: Request):
    event = await request.json()
    session_id = event["context"]["session_id"]
    ev_type = event["event_type"]

    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            INSERT INTO "EventSessionMsg" (session_id, ev_type, unread, payload)
            SELECT %s, %s, TRUE, %s
            FROM "EventSessionWatch"
            WHERE session_id = %s
            RETURNING id
            """,
            (session_id, ev_type, Jsonb(event), session_id),
        ).fetchall()

    return {"inserted": len(rows)}


@app.get("/api/v1/events")
def list_events(limit: int = 50, offset: int = 0):
    with psycopg.connect(DB_CONN_INFO, autocommit=True) as conn:
        rows = conn.execute(
            """
            SELECT
                id, session_id, ev_type, unread,
                read_state_updated_at, payload, created_at
            FROM "EventSessionMsg"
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
