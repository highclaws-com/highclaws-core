#!/usr/bin/env python3
# /// script
# dependencies = ["tomli"]
# ///
import argparse
import json
import subprocess
import sys
import tomli
import urllib.error
import urllib.request
from pathlib import Path


DEFAULT_CONTAINER = "db_1-db-1"
DEFAULT_CLAWSHELL_CONFIG = "app/sandbox_model_proxy/clawshell.toml"
TIMEOUT_SECONDS = 12


def delete_rows(ids: list[int], args: argparse.Namespace) -> list[int]:
    ids_sql = ",".join(map(str, ids))
    query = f'DELETE FROM "Models" WHERE user_uid = 1 AND id IN ({ids_sql}) RETURNING id;'
    proc = subprocess.run(
        [
            "docker", "exec", args.container, "psql", "-d", args.sql_link,
            "-v", "ON_ERROR_STOP=1", "-X", "-q", "-t", "-A", "-c", query,
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "psql failed")
    return [int(row) for row in proc.stdout.split()]


def endpoint_for(row: dict, config: dict) -> str:
    virtual_key = f"vk-{row['provider']}"
    for item in config.get("keys", []):
        if item.get("virtual_key") != virtual_key:
            continue
        provider = item.get("provider", "openai")
        _, upstream_key = provider.split(":", 1)
        return config["upstream"][upstream_key]
    raise RuntimeError(f"missing key mapping for {virtual_key}")


def test_row(
    row: dict,
    config: dict,
    api_key: str,
) -> tuple[bool, str | None, int | None, str | None]:
    endpoint = endpoint_for(row, config).rstrip("/")
    url = f"{endpoint}/v1/chat/completions"

    req = urllib.request.Request(
        url,
        data=json.dumps({
            "model": row["model_id"],
            "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 16,
        }).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "curl/7.54.1",
            "x-opencode-session": "hc-admin-model-scan",
            "CommandCode-Session-Id": "hc-admin-model-scan",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as res:
            return True, res.read().decode(errors="replace"), res.status, None
    except urllib.error.HTTPError as exc:
        return False, exc.read(4096).decode(errors="replace"), exc.code, None
    except Exception as exc:
        return False, None, None, str(exc)


def format_response_text(response_text: str) -> str:
    try:
        data = json.loads(response_text)
        lines = []
        for choice in data["choices"]:
            message = choice["message"]
            for key in ("content", "reasoning_content", "reasoning"):
                if message.get(key):
                    lines.append(str(message[key]))
            if choice.get("text"):
                lines.append(str(choice["text"]))
        return "\n".join(lines) if lines else "no text content in successful response"
    except Exception:
        return response_text


def main() -> int:
    example = (
        "Example: "
        f"UV_CACHE_DIR=/tmp/uv uv run {sys.argv[0]} "
        '"postgresql://${DB_USER}:${DB_PASS}@db:5432/backend_db"'
    )
    p = argparse.ArgumentParser(
        description='Test token rows from the DB "Models" table.',
    )
    p.add_argument("sql_link")
    p.add_argument("--container", default=DEFAULT_CONTAINER)
    p.add_argument("--clawshell-config", default=DEFAULT_CLAWSHELL_CONFIG)
    p.add_argument("--api-key", required=True)
    p.add_argument("--delete-row-ids", action="append", type=int)
    p.add_argument(
        "--prune",
        action="store_true",
        help="delete every failed row at the end of the scan (like --delete-row-ids, for all rows that fail)",
    )
    if any(arg in ("-h", "--help") for arg in sys.argv[1:]):
        p.print_help()
        print()
        print(example)
        return 0
    args = p.parse_args()

    if args.delete_row_ids:
        deleted = delete_rows(args.delete_row_ids, args)
        summary = ", ".join(map(str, deleted)) if deleted else "no matching rows"
        print(f"🗑️ deleted row(s): {summary}", flush=True)
        return 0

    config = tomli.loads(Path(args.clawshell_config).read_text())
    query = """
    COPY (
      SELECT row_to_json(t)
      FROM (
        SELECT * FROM "Models"
        WHERE user_uid = 1 AND auth_method = 'token'
        ORDER BY id
      ) AS t
    ) TO STDOUT;
    """

    proc = subprocess.Popen(
        [
            "docker", "exec", args.container, "psql", "-d", args.sql_link,
            "-v", "ON_ERROR_STOP=1", "-X", "-q", "-t", "-A", "-c", query,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    failed_ids = []
    assert proc.stdout is not None
    for line in proc.stdout:
        if not line.strip():
            continue
        row = json.loads(line)
        ok, response_text, status, error = test_row(row, config, args.api_key)
        label = "✅ PASS" if ok else "❌ FAILED"
        print(f'{label} row #{row["id"]}: {row["provider"]}/{row["model_id"]}', flush=True)
        if status:
            print(f"  http_status: {status}", flush=True)
        if response_text is not None:
            formatted_response = "_".join(format_response_text(response_text).split())
            print(f"  response_text: {formatted_response}", flush=True)
        if ok:
            continue
        failed_ids.append(row["id"])
        if error:
            print(f"  error: {error}", flush=True)
        if args.prune:
            print(f"🧹 pruning row #{row['id']}", flush=True)
            delete_rows([row["id"]], args)

    stderr = proc.stderr.read() if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(stderr.strip() or "psql failed")

    print("\n📊 === Scan summary ===", flush=True)
    print(f"❌ failed: {len(failed_ids)}", flush=True)
    if failed_ids:
        print(f"⚠️ failed_model_row_ids: {', '.join(map(str, failed_ids))}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
