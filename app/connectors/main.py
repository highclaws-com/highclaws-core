import os
import json
from contextlib import asynccontextmanager
from typing import Optional, Dict, Any, List

import uvicorn
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel

import psycopg
from psycopg.rows import dict_row

DB_URL = os.environ.get("DB_URL")


def init_db():
    try:
        with psycopg.connect(DB_URL, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "Models" (
                        id SERIAL PRIMARY KEY,
                        user_uid INTEGER NOT NULL,
                        name TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        model_id TEXT NOT NULL,
                        auth_method TEXT DEFAULT 'token',
                        key JSONB,
                        exclusive_key TEXT NOT NULL,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (user_uid, exclusive_key)
                    )
                ''')
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "Connectors" (
                        id SERIAL PRIMARY KEY,
                        user_uid INTEGER NOT NULL,
                        name TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        token TEXT NOT NULL,
                        channel TEXT,
                        exclusive_key TEXT NOT NULL,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (user_uid, exclusive_key)
                    )
                ''')
    except Exception as e:
        print(f"Failed to initialize database tables: {e}")
        raise


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(lifespan=lifespan)


class ModelPayload(BaseModel):
    name: str
    provider: str
    model_id: str
    auth_method: str = "token"
    key: Dict[str, Any]


class ConnectorPayload(BaseModel):
    name: str
    provider: str
    token: str
    channel: Optional[str] = ""
    bot_id: str


@app.post("/api/v1/models")
def insert_model(payload: ModelPayload, uid: int = Header(alias="X-User-Uid")):
    exclusive_key = None
    if payload.auth_method == "token":
        exclusive_key = payload.key.get("key")
    elif payload.auth_method == "oauth_codex":
        exclusive_key = payload.key.get("id_token")

    if not exclusive_key:
        raise HTTPException(status_code=400, detail="Could not derive exclusive_key from payload.key")

    query = """
        INSERT INTO "Models" (user_uid, name, provider, model_id, auth_method, key, exclusive_key)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (
                    uid,
                    payload.name,
                    payload.provider,
                    payload.model_id,
                    payload.auth_method,
                    json.dumps(payload.key),
                    exclusive_key
                ))
                row_id = cur.fetchone()[0]
                conn.commit()
                return {"status": "ok", "id": row_id}
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="A model configuration with this key already exists.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/models")
def get_models(uid: int = Header(alias="X-User-Uid")):
    query = """
        SELECT id, name, provider, model_id, auth_method, key, exclusive_key, created_at
        FROM "Models"
        WHERE user_uid = %s
    """
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(query, (uid,))
                rows = cur.fetchall()
                return {"items": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/v1/models/{row_id}")
def delete_model(row_id: int, uid: int = Header(alias="X-User-Uid")):
    query = 'DELETE FROM "Models" WHERE id = %s AND user_uid = %s'
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (row_id, uid))
                if cur.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Record not found or not authorized")
                conn.commit()
                return {"status": "deleted", "id": row_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/connectors")
def insert_connector(payload: ConnectorPayload, uid: int = Header(alias="X-User-Uid")):
    if payload.provider != "discord":
        raise HTTPException(status_code=501, detail=f"Provider {payload.provider} not implemented")

    exclusive_key = payload.bot_id
    if not exclusive_key:
        raise HTTPException(status_code=400, detail="Missing bot_id for exclusive_key")

    query = """
        INSERT INTO "Connectors" (user_uid, name, provider, token, channel, exclusive_key)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
    """
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (
                    uid,
                    payload.name,
                    payload.provider,
                    payload.token,
                    payload.channel,
                    exclusive_key
                ))
                row_id = cur.fetchone()[0]
                conn.commit()
                return {"status": "ok", "id": row_id}
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="A connector configuration with this bot ID already exists.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/connectors")
def get_connectors(uid: int = Header(alias="X-User-Uid")):
    query = """
        SELECT id, name, provider, token, channel, exclusive_key, created_at
        FROM "Connectors"
        WHERE user_uid = %s
    """
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(query, (uid,))
                rows = cur.fetchall()
                return {"items": rows}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/v1/connectors/{row_id}")
def delete_connector(row_id: int, uid: int = Header(alias="X-User-Uid")):
    query = 'DELETE FROM "Connectors" WHERE id = %s AND user_uid = %s'
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (row_id, uid))
                if cur.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Record not found or not authorized")
                conn.commit()
                return {"status": "deleted", "id": row_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
