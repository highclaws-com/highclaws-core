#!/usr/bin/env python3
"""Fetch https://models.dev/api.json into app/sandbox_mgr/models_context.json.

Providers are matched purely by base URL: every [upstream] entry in
clawshell.toml is matched (longest first) against the `api` field of
models.dev providers.
"""
import json
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAWSHELL = ROOT / "app/sandbox_model_proxy/clawshell.toml"
OUTPUT = ROOT / "app/connectors/models_context.json"
MODELS_DEV_URL = "https://models.dev/api.json"


def norm_model_id(model_id: str) -> str:
    # "minimax/minimax-m2.5:free" -> "minimax-m2.5"
    return model_id.split(":", 1)[0].rsplit("/", 1)[-1].strip().lower()


def norm_url(url: str) -> str:
    return url.lower().rstrip("/").removesuffix("/v1").rstrip("/")


def main() -> None:
    upstream = tomllib.loads(CLAWSHELL.read_text())["upstream"]

    req = urllib.request.Request(MODELS_DEV_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        registry = json.loads(resp.read().decode("utf-8"))

    # provider name -> models.dev block, matched by base URL (longest first)
    by_url = sorted(
        ((norm_url(b.get("api", "")), b) for b in registry.values() if b.get("api")),
        key=lambda t: -len(t[0]),
    )
    out = {}
    missed = []
    for name, url in upstream.items():
        provider = name.removesuffix("_base_url").removesuffix("_url").replace("_", "-")
        url = norm_url(url)
        block = next((b for u, b in by_url if url.startswith(u)), None)
        # native providers (openai, anthropic) have no `api` URL in models.dev;
        # fall back to the upstream name itself as the models.dev provider id
        if block is None:
            block = registry.get(provider.split("-")[0], {})
        ctxs = {}
        for mid, entry in (block or {}).get("models", {}).items():
            ctx = (entry.get("limit") or {}).get("context")
            if isinstance(ctx, int) and ctx > 0:
                ctxs[mid] = ctx
                ctxs.setdefault(norm_model_id(mid), ctx)
        if ctxs:
            out[provider] = ctxs
        else:
            missed.append(provider)

    OUTPUT.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    total = sum(len(v) for v in out.values())
    print(f"wrote {total} models across {len(out)} providers -> {OUTPUT}")
    if missed:
        print("no models.dev data for:", ", ".join(missed))


if __name__ == "__main__":
    main()
