#!/usr/bin/env python3
"""Update app/connectors/models_context.json from https://models.dev/api.json.

Provider names come from the [[keys]] virtual keys in clawshell.toml (that's
what sandbox_mgr sends as `provider`); the models.dev block for each key is
matched by the base URL of its upstream entry.
"""
import json
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAWSHELL = ROOT / "app/sandbox_model_proxy/clawshell.toml"
OUTPUT = ROOT / "app/connectors/models_context.json"
MODELS_DEV_URL = "https://models.dev/api.json"

# Models exposed by an upstream pool may use IDs that do not exist in
# models.dev. Keep those IDs exact and explicitly point each one at the
# authoritative models.dev provider/model whose context limit it inherits.
MODEL_CONTEXT_REMAPPINGS = {
    "highclaws": {
        "claude-opus-4-6-thinking": "anthropic/claude-opus-4-6",
        "gemini-pro-agent": "google/gemini-3.1-pro-preview",
        "gemini-3.7-flash-high": "google/gemini-3.7-flash",
        "gpt-5.6-luna": "openai/gpt-5.6-luna",
        "gpt-5.6-sol": "openai/gpt-5.6-sol",
        "gpt-5.6-terra": "openai/gpt-5.6-terra",
    },
}


def norm_model_id(model_id: str) -> str:
    # "minimax/minimax-m2.5:free" -> "minimax-m2.5"
    return model_id.split(":", 1)[0].rsplit("/", 1)[-1].strip().lower()


def norm_url(url: str) -> str:
    return url.lower().rstrip("/").removesuffix("/v1").rstrip("/")


def apply_model_context_remappings(
    generated_contexts: dict,
    models_dev_catalog: dict,
) -> None:
    """Populate explicitly remapped model contexts from models.dev."""
    for target_provider, target_models in MODEL_CONTEXT_REMAPPINGS.items():
        provider_contexts = generated_contexts.setdefault(target_provider, {})
        for target_model, source in target_models.items():
            source_provider, source_model = source.split("/", 1)
            provider_contexts[target_model] = models_dev_catalog[source_provider][
                "models"
            ][source_model]["limit"]["context"]


def main() -> None:
    config = tomllib.loads(CLAWSHELL.read_text())
    keys = config.get("keys", [])
    upstream = config["upstream"]

    req = urllib.request.Request(MODELS_DEV_URL, headers={"User-Agent": "curl/8.5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        registry = json.loads(resp.read().decode("utf-8"))

    # models.dev providers indexed by base URL (longest first)
    by_url = sorted(
        ((norm_url(b.get("api", "")), b) for b in registry.values() if b.get("api")),
        key=lambda t: -len(t[0]),
    )

    out = {}
    for key in keys:
        provider = key.get("virtual_key", "").removeprefix("vk-")
        # "opencode:opencode_zen_base_url" -> "opencode_zen_base_url";
        # oauth keys have a bare dialect name ("openai") with no upstream ref
        upstream_name = key.get("provider", "").rsplit(":", 1)[-1]
        url = norm_url(upstream.get(upstream_name, ""))
        block = next((b for u, b in by_url if url and url.startswith(u)), None)
        if block is None:
            block = registry.get(upstream_name.split("_", 1)[0], {})
        ctxs = {}
        for mid, entry in block.get("models", {}).items():
            ctx = (entry.get("limit") or {}).get("context")
            if isinstance(ctx, int) and ctx > 0:
                ctxs[mid] = ctx
                ctxs.setdefault(norm_model_id(mid), ctx)
        if ctxs:
            out[provider] = ctxs

    apply_model_context_remappings(out, registry)

    OUTPUT.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
