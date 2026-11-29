import json
import os
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

import psycopg

DB_URL = os.environ["DB_URL"]


# Reads the database once per container; force update the service to
# reload after changing the "Models" table.
@lru_cache(maxsize=1)
def list_models():
    with psycopg.connect(DB_URL) as conn:
        rows = conn.execute('''
            SELECT DISTINCT model_id
            FROM "Models"
            WHERE user_uid = 1
              -- Admin rows named with a "_" prefix (e.g. "_foo") are hidden.
              AND NOT starts_with(name, '_')
            ORDER BY model_id
        ''').fetchall()
    return [row[0] for row in rows]


def openai_model(model_id):
    return {"id": model_id, "object": "model", "created": 0, "owned_by": "system"}


def gemini_model(model_id):
    return {"name": f"models/{model_id}", "displayName": model_id}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        # e.g. "/v1beta/models/gemini-3-pro/" -> "/v1beta/models/gemini-3-pro"
        path = unquote(urlsplit(self.path).path).rstrip("/")
        # e.g. "/v1beta/models/gemini-3-pro" -> ("/v1beta", "gemini-3-pro")
        prefix, _, model_id = path.partition("/models/")
        models = list_models()
        status = 200
        if path == "/v1/models":
            body = {"object": "list", "data": [openai_model(m) for m in models]}
        elif path == "/v1beta/models":
            body = {"models": [gemini_model(m) for m in models]}
        elif prefix == "/v1" and model_id in models:
            body = openai_model(model_id)
        elif prefix == "/v1beta" and model_id in models:
            body = gemini_model(model_id)
        else:
            status = 404
            body = {"error": {"code": 404, "message": "model not found"}}

        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
