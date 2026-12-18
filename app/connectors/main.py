import os
import re
import json
import hashlib
import secrets
import tomllib
import urllib.error
import urllib.request
from contextlib import asynccontextmanager
from typing import Dict, Any

import uvicorn
from fastapi import FastAPI, HTTPException, Header, Query, Response
from pydantic import BaseModel, Field

import psycopg
from psycopg.rows import dict_row

import adaptors
import buzz_plugin
import oauth_plugin
import schema
from oauth_plugin import MODEL_TEST_PROMPT, USER_AGENT, router as oauth_router
from weixin_plugin import router as weixin_router

DB_URL = os.environ.get("DB_URL")
MAX_PERSONA_PROMPTS_PER_USER = int(os.environ.get("MAX_PERSONA_PROMPTS_PER_USER", "10"))
MAX_FREE_MODELS_TO_OFFER = int(os.environ.get("MAX_FREE_MODELS_TO_OFFER", "5"))
MODELS_CONTEXT_FILE = os.environ.get("MODELS_CONTEXT_PATH", "/models/context.json")
SMOKESCREEN_URL = os.environ["SMOKESCREEN_URL"]

with open("clawshell.toml", "rb") as f:
    CLAWSHELL_CONFIG = tomllib.load(f)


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
                        custom_base_url TEXT,
                        api_mode TEXT NOT NULL DEFAULT 'chat_completions',
                        auth_method TEXT DEFAULT 'token',
                        key JSONB,
                        exclusive_key TEXT NOT NULL,
                        redacted_token TEXT,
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
                        auth_method TEXT DEFAULT 'token',
                        key JSONB,
                        exclusive_key TEXT NOT NULL,
                        redacted_token TEXT,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (user_uid, exclusive_key)
                    )
                ''')
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "Passwords" (
                        id SERIAL PRIMARY KEY,
                        user_uid INTEGER NOT NULL,
                        name TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        auth_method TEXT DEFAULT 'token',
                        key JSONB,
                        exclusive_key TEXT NOT NULL,
                        redacted_token TEXT,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (user_uid, exclusive_key)
                    )
                ''')
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS "Persona" (
                        id SERIAL PRIMARY KEY,
                        user_uid INTEGER NOT NULL,
                        prompt TEXT NOT NULL,
                        prompt_hash BYTEA NOT NULL,
                        modified_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (user_uid, prompt_hash)
                    )
                ''')
                cur.execute('''
                    CREATE INDEX IF NOT EXISTS "idx_Persona_user_modified"
                    ON "Persona" (user_uid, modified_at DESC)
                ''')

    except Exception as e:
        print(f"Failed to initialize database tables: {e}")
        raise


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(oauth_router)
app.include_router(weixin_router)


class ModelPayload(BaseModel):
    name: str
    provider: str
    model_id: str
    custom_base_url: str | None = None
    api_mode: str = "chat_completions"
    auth_method: str = "token"
    key: Dict[str, Any]


class ModelIdsPayload(BaseModel):
    provider: str
    custom_base_url: str | None = None
    api_key: str


class ModelTestPayload(ModelIdsPayload):
    model_id: str
    api_mode: str = "chat_completions"


class ConnectorPayload(BaseModel):
    name: str
    provider: str
    auth_method: str = "token"
    key: Dict[str, Any]


class NamePayload(BaseModel):
    name: str


class PersonaPromptPayload(BaseModel):
    prompt: str = Field(max_length=10_000)


def validate_name(name):
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    if len(name) > 128:
        raise HTTPException(status_code=400, detail="Name must be 128 characters or fewer")
    if not all(c.isalnum() or c in "-_/.:" for c in name):
        raise HTTPException(status_code=400, detail="Name can only contain letters, numbers, hyphens, underscores, slashes, dots, and colons")


def sort_clause(table_alias, sort_field, sort_order, provider_columns):
    field = sort_field or "created_at"
    direction = "ASC" if sort_order == 1 else "DESC"
    id_direction = "ASC" if sort_order == 1 and field == "created_at" else "DESC"

    if field == "name":
        return f"{table_alias}.name {direction}, {table_alias}.created_at DESC, {table_alias}.id DESC"
    if field == "provider":
        columns = ", ".join(f"{table_alias}.{col} {direction}" for col in provider_columns)
        return f"{columns}, {table_alias}.created_at DESC, {table_alias}.id DESC"
    if field == "created_at":
        return f"{table_alias}.created_at {direction}, {table_alias}.id {id_direction}"
    if field == "used_by_total":
        return f"used_by_total {direction}, {table_alias}.created_at DESC, {table_alias}.id DESC"
    raise HTTPException(status_code=400, detail="Unsupported sort field")


def used_by_clause(table_alias, ref_table):
    refs_sql = f'''
        FROM "SandboxReload" sr
        JOIN "Sandbox" s
            ON s.user_uid = sr.user_uid
            AND s.provision_id = sr.provision_id
        WHERE sr.ref_table = '{ref_table}'
            AND sr.ref_rid = {table_alias}.id
            AND s.name IS NOT NULL
    '''
    return f'''
        ARRAY(
            SELECT json_build_object('name', ref.name, 'user_uid', ref.user_uid)
            FROM (
                SELECT s.name, sr.user_uid
                {refs_sql}
                ORDER BY sr.init_timestamp DESC, sr.id DESC
                LIMIT 3
            ) ref
        ) AS used_by,
        (
            SELECT COUNT(*)
            {refs_sql}
        ) AS used_by_total
    '''


@app.post("/api/v1/prompts/persona")
def update_persona_prompt(payload: PersonaPromptPayload, uid: int = Header(alias="X-User-Uid")):
    prompt = payload.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Prompt is required")

    cleanup_query = f'''
        DELETE FROM "Persona"
        WHERE id IN (
            SELECT id FROM "Persona"
            WHERE user_uid = %s
            ORDER BY modified_at DESC, id DESC
            OFFSET {MAX_PERSONA_PROMPTS_PER_USER}
        )
    '''
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    '''
                    INSERT INTO "Persona" (user_uid, prompt, prompt_hash, modified_at)
                    VALUES (%s, %s, %s, clock_timestamp())
                    ON CONFLICT (user_uid, prompt_hash)
                    DO UPDATE SET modified_at = clock_timestamp()
                    RETURNING id
                    ''',
                    (uid, prompt, hashlib.sha256(prompt.encode('utf-8')).digest())
                )
                row_id = cur.fetchone()[0]
                cur.execute(cleanup_query, (uid,))
                conn.commit()
                return {"status": "ok", "id": row_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/prompts/persona")
def get_persona_prompts(
    uid: int = Header(alias="X-User-Uid"),
    limit: int = Query(default=3, ge=1, le=10)
):
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    '''SELECT id, prompt, modified_at
                        FROM "Persona"
                        WHERE user_uid = %s
                        ORDER BY modified_at DESC, id DESC
                        LIMIT %s''',
                    (uid, limit)
                )
                return {"items": cur.fetchall()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/api/v1/rename/{table}/{row_id}/name")
def rename_table_record(
    table: str,
    row_id: int,
    payload: NamePayload,
    uid: int = Header(alias="X-User-Uid")
):
    table_map = {
        "models": "Models",
        "connectors": "Connectors",
        "passwords": "Passwords",
    }
    db_table = table_map.get(table.lower())
    if db_table is None:
        raise HTTPException(status_code=404, detail="Unsupported table")

    validate_name(payload.name)
    query = f'UPDATE "{db_table}" SET name = %s WHERE id = %s AND user_uid = %s'
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(query, (payload.name, row_id, uid))
                if cur.rowcount == 0:
                    raise HTTPException(
                        status_code=404,
                        detail="Record not found or not authorized",
                    )
                conn.commit()
                return {"status": "ok", "id": row_id, "name": payload.name}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/models")
def add_model(payload: ModelPayload, uid: int = Header(alias="X-User-Uid")):
    validate_name(payload.name)
    payload.key = adaptors.normalize_model_key(payload.auth_method, payload.key)

    try:
        exclusive_key, redacted_token = adaptors.model_keys(
            payload.provider,
            payload.model_id,
            payload.auth_method,
            payload.key,
            payload.custom_base_url,
            payload.api_mode,
        )
    except NotImplementedError as e:
        raise HTTPException(status_code=501, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    query = """
        INSERT INTO "Models"
        (user_uid, name, provider, model_id, custom_base_url, api_mode,
            auth_method, key, exclusive_key, redacted_token)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
                    payload.custom_base_url,
                    payload.api_mode,
                    payload.auth_method,
                    json.dumps(payload.key),
                    exclusive_key,
                    redacted_token
                ))
                row_id = cur.fetchone()[0]
                conn.commit()
                return {"status": "ok", "id": row_id}
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="A model configuration with this key already exists.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/models")
def get_models(
    uid: int = Header(alias="X-User-Uid"),
    limit: int = Query(50, ge=1),
    offset: int = Query(0, ge=0),
    sort_field: str = Query("created_at"),
    sort_order: int = Query(-1, ge=-1, le=1)
):
    limit = min(limit, 50)
    order_by = sort_clause("m", sort_field, sort_order, ["provider", "model_id"])
    used_by_sql = used_by_clause("m", "Models")
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                query = f"""
                    SELECT m.id, m.name, m.provider, m.model_id,
                        m.custom_base_url,
                        m.auth_method,
                        m.redacted_token, m.exclusive_key, m.created_at,
                        COUNT(*) OVER() AS total_count,
                        {used_by_sql}
                    FROM "Models" m
                    WHERE m.user_uid = %s
                    ORDER BY {order_by}
                    LIMIT %s OFFSET %s
                """
                cur.execute(query, (uid, limit, offset))
                rows = cur.fetchall()
                total_records = rows[0]['total_count'] if rows else 0
                return {"items": rows, "total_records": total_records, "your_uid": uid}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/free_models")
def get_free_models(
    offset: int = Query(0, ge=0),
):
    used_by_sql = used_by_clause("m", "Models")
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                query = f"""
                    SELECT m.id, m.name, m.provider, m.model_id,
                        m.custom_base_url,
                        m.auth_method,
                        m.redacted_token, m.exclusive_key, m.created_at,
                        COUNT(*) OVER() AS total_count,
                        {used_by_sql}
                    FROM "Models" m
                    WHERE m.user_uid = 1
                      -- Admin rows named with a "_" prefix (e.g. "_foo") are hidden.
                      AND NOT starts_with(m.name, '_')
                    ORDER BY used_by_total ASC, m.created_at DESC
                    LIMIT %s OFFSET %s
                """
                cur.execute(query, (MAX_FREE_MODELS_TO_OFFER, offset))
                rows = cur.fetchall()
                total_records = rows[0]['total_count'] if rows else 0
                return {"items": rows, "total_records": total_records}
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


def model_provider_base_url(provider):
    templates = {key["virtual_key"]: key for key in CLAWSHELL_CONFIG["keys"]}
    _, url_key = templates[f"vk-{provider}"]["provider"].split(":", 1)
    return CLAWSHELL_CONFIG["upstream"][url_key].replace(
        "__model_pool_domain__", os.environ["MODEL_POOL_DOMAIN"]
    )


def request_model_provider(payload: ModelIdsPayload, path: str, body: dict | None = None):
    base_url = payload.custom_base_url or model_provider_base_url(payload.provider)
    url = re.sub(r"/*(/v1)?/*$", "", base_url.strip()) + path
    session_id = secrets.token_hex(16)
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        headers={
            "Authorization": f"Bearer {payload.api_key}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "x-opencode-session": session_id,
            "CommandCode-Session-Id": session_id,
        },
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({
        "http": SMOKESCREEN_URL,
        "https": SMOKESCREEN_URL,
    }))
    try:
        with opener.open(request, timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"HTTP {e.code}: {detail}")
    except (urllib.error.URLError, ValueError) as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/api/v1/models/ids")
def list_model_ids(payload: ModelIdsPayload):
    models = request_model_provider(payload, "/v1/models")["data"]
    return sorted(model["id"] for model in models)


@app.get("/api/v1/models/{row_id}/ids")
def list_saved_model_ids(row_id: int, uid: int = Header(alias="X-User-Uid")):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''SELECT provider, custom_base_url, auth_method, key
                    FROM "Models" WHERE id = %s AND user_uid = %s''',
                (row_id, uid),
            )
            row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Record not found or not authorized")
    if row["auth_method"] == "token":
        return list_model_ids(ModelIdsPayload(
            provider=row["provider"],
            custom_base_url=row["custom_base_url"],
            api_key=row["key"]["key"],
        ))
    else:
        return oauth_plugin.list_model_ids(oauth_plugin.ModelIdsPayload(
            provider=row["provider"],
            access_token=row["key"]["access_token"],
        ))


@app.post("/api/v1/models/test")
def test_model(payload: ModelTestPayload):
    if payload.api_mode == "codex_responses":
        request_model_provider(payload, "/v1/responses", {
            "model": payload.model_id,
            "input": MODEL_TEST_PROMPT,
            "max_output_tokens": 16,
        })
    elif payload.api_mode == "chat_completions":
        request_model_provider(payload, "/v1/chat/completions", {
            "model": payload.model_id,
            "messages": [{"role": "user", "content": MODEL_TEST_PROMPT}],
            "max_tokens": 16,
        })
    else:
        raise HTTPException(status_code=400, detail="Invalid api_mode")
    return {"status": "ok"}


@app.post("/api/v1/connectors")
def add_connector(payload: ConnectorPayload, uid: int = Header(alias="X-User-Uid")):
    validate_name(payload.name)

    try:
        if payload.provider == "Buzz":
            buzz_plugin.prepare_key(payload.key)
        exclusive_key, redacted_token = adaptors.connector_keys(
            "connectors",
            payload.provider,
            payload.key,
        )
    except NotImplementedError as e:
        raise HTTPException(status_code=501, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    query = """
        INSERT INTO "Connectors"
        (user_uid, name, provider, auth_method, key, exclusive_key, redacted_token)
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
                    payload.auth_method,
                    json.dumps(payload.key),
                    exclusive_key,
                    redacted_token
                ))
                row_id = cur.fetchone()[0]
                conn.commit()
                return {"status": "ok", "id": row_id}
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="A connector with this key already exists.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/connectors")
def get_connectors(
    uid: int = Header(alias="X-User-Uid"),
    limit: int = Query(50, ge=1),
    offset: int = Query(0, ge=0),
    sort_field: str = Query("created_at"),
    sort_order: int = Query(-1, ge=-1, le=1)
):
    limit = min(limit, 50)
    order_by = sort_clause("c", sort_field, sort_order, ["provider"])
    used_by_sql = used_by_clause("c", "Connectors")
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                query = f"""
                    SELECT c.id, c.name, c.provider, c.auth_method,
                        c.redacted_token, c.exclusive_key, c.created_at,
                        COUNT(*) OVER() AS total_count,
                        {used_by_sql}
                    FROM "Connectors" c
                    WHERE c.user_uid = %s
                    ORDER BY {order_by}
                    LIMIT %s OFFSET %s
                """
                cur.execute(query, (uid, limit, offset))
                rows = cur.fetchall()
                total_records = rows[0]['total_count'] if rows else 0
                return {"items": rows, "total_records": total_records, "your_uid": uid}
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


@app.post("/api/v1/passwords")
def add_password(payload: ConnectorPayload, uid: int = Header(alias="X-User-Uid")):
    validate_name(payload.name)

    try:
        exclusive_key, redacted_token = adaptors.connector_keys(
            "passwords",
            payload.provider,
            payload.key,
        )
    except NotImplementedError as e:
        raise HTTPException(status_code=501, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    query = """
        INSERT INTO "Passwords"
        (user_uid, name, provider, auth_method, key, exclusive_key, redacted_token)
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
                    payload.auth_method,
                    json.dumps(payload.key),
                    exclusive_key,
                    redacted_token
                ))
                row_id = cur.fetchone()[0]
                conn.commit()
                return {"status": "ok", "id": row_id}
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="A password manager with this key already exists.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/passwords")
def get_passwords(
    uid: int = Header(alias="X-User-Uid"),
    limit: int = Query(50, ge=1),
    offset: int = Query(0, ge=0),
    sort_field: str = Query("created_at"),
    sort_order: int = Query(-1, ge=-1, le=1)
):
    limit = min(limit, 50)
    order_by = sort_clause("p", sort_field, sort_order, ["provider"])
    used_by_sql = used_by_clause("p", "Passwords")
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                query = f"""
                    SELECT p.id, p.name, p.provider, p.auth_method,
                        p.redacted_token, p.exclusive_key, p.created_at,
                        COUNT(*) OVER() AS total_count,
                        {used_by_sql}
                    FROM "Passwords" p
                    WHERE p.user_uid = %s
                    ORDER BY {order_by}
                    LIMIT %s OFFSET %s
                """
                cur.execute(query, (uid, limit, offset))
                rows = cur.fetchall()
                total_records = rows[0]['total_count'] if rows else 0
                return {"items": rows, "total_records": total_records, "your_uid": uid}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/v1/passwords/{row_id}")
def delete_password(row_id: int, uid: int = Header(alias="X-User-Uid")):
    query = 'DELETE FROM "Passwords" WHERE id = %s AND user_uid = %s'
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


@app.get("/public/model-context")
def get_model_context(response: Response):
    response.headers["Cache-Control"] = "public, max-age=300"
    with open(MODELS_CONTEXT_FILE) as f:
        return json.load(f)


@app.get("/public/schema/{kind}")
def get_schema(kind: str, response: Response):
    if kind not in schema.SCHEMA:
        raise HTTPException(status_code=404, detail="Unsupported kind")
    # The schema only changes with a deployment, so let clients keep it.
    response.headers["Cache-Control"] = "public, max-age=3600"
    return schema.SCHEMA[kind]


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000)
