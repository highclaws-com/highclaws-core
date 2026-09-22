#!/usr/bin/env python3
"""Update model context limits and HighClaws pricing from models.dev.

Provider names come from the [[keys]] virtual keys in clawshell.toml (that's
what sandbox_mgr sends as `provider`); the models.dev block for each key is
matched by the base URL of its upstream entry. MODEL_REMAPPINGS adds
custom model aliases; only its HighClaws entries are written to billing prices.
"""
import json
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAWSHELL = ROOT / "app/sandbox_model_proxy/clawshell.toml"
CONTEXT_OUTPUT = ROOT / "app/connectors/models_context.json"
PRICING_OUTPUT = ROOT / "app/billing/model_pricing.json"
MODELS_DEV_URL = "https://models.dev/api.json"

# Models exposed by an upstream pool may use IDs that do not exist in
# models.dev. Keep those IDs exact and explicitly point each one at the
# authoritative models.dev provider/model whose metadata it inherits.
MODEL_REMAPPINGS = {
    "highclaws": {
        "claude-opus-4-6-thinking": "anthropic/claude-opus-4-6",
        "gemini-pro-agent": "google/gemini-3.1-pro-preview",
        "gemini-3.7-flash-high": "google/gemini-3.7-flash",
        "gemini-3.8-flash-high": "google/gemini-3.8-flash",
        "gpt-5.6-luna": "openai/gpt-5.6-luna",
        "gpt-5.6-sol": "openai/gpt-5.6-sol",
        "gpt-5.6-terra": "openai/gpt-5.6-terra",
        "gpt-reserve": "openai/gpt-5.6-luna",
        "glm-5.3-flash": "opencode-go/glm-5.3-flash",
        "mimo-v2.5": "opencode-go/mimo-v2.5",
        "mimo-v2.5-pro": "opencode-go/mimo-v2.5-pro",
        "deepseek-flash": "deepseek/deepseek-flash",
        "deepseek-v4-flash": "opencode-go/deepseek-v4-flash",
        "deepseek-v4-pro": "opencode-go/deepseek-v4-pro",
        "ox-alpha-free": "opencode-go/ox-alpha-free",
        "mimo-v2.5-free": "opencode/mimo-v2.5-free",
        "x-preview-f-free": "opencode/x-preview-f-free",
        "hy3-free": "opencode/hy3-preview-free",
        "mimo-v2.6-flash": "opencode-go/mimo-v2.6-flash",
        "mimo-v2.6-pro": "opencode-go/mimo-v2.6-pro",
    },
}


def norm_model_id(model_id: str) -> str:
    # "minimax/minimax-m2.5:free" -> "minimax-m2.5"
    return model_id.split(":", 1)[0].rsplit("/", 1)[-1].strip().lower()


def norm_url(url: str) -> str:
    return url.lower().rstrip("/").removesuffix("/v1").rstrip("/")


def configured_models(config: dict, registry: dict) -> dict:
    """Build project provider/model names mapped to models.dev source names.

    Example input, abbreviated::

        config = {
            "upstream": {"opencode_go_url": "https://opencode.ai/zen/go"},
            "keys": [{
                "virtual_key": "vk-opencode-go",
                "provider": "opencode:opencode_go_url",
            }],
        }
        registry = {
            "opencode-go": {
                "api": "https://opencode.ai/zen/go/v1",
                "models": {"mimo-v2.5": {...}},
            },
        }

    Example output, before explicit remappings are added::

        {
            "opencode-go": {
                "mimo-v2.5": "opencode-go/mimo-v2.5",
            },
        }

    The outer key is the provider name used by this project. The inner key is
    the model ID accepted by that provider. The value identifies the exact
    models.dev provider/model record from which context and cost are read.
    """
    # ClawShell keys refer to upstream URLs indirectly. For example,
    # provider="opencode:opencode_go_url" points at upstream.opencode_go_url.
    upstream = config["upstream"]

    # Index every models.dev provider by its normalized API URL. Sort longest
    # first so a specific endpoint such as /zen/go matches before /zen.
    # Each item remains (api_url, provider_id, provider_data), because later
    # output needs both the models.dev provider ID and its model catalog.
    by_url = sorted(
        (
            (norm_url(provider.get("api", "")), provider_id, provider)
            for provider_id, provider in registry.items()
            if provider.get("api")
        ),
        key=lambda item: -len(item[0]),
    )

    # Result shape:
    # project provider -> project model ID -> models.dev provider/model source.
    models = {}
    for key in config.get("keys", []):
        # The virtual key is what sandbox_mgr uses as the provider name:
        # "vk-opencode-go" becomes "opencode-go".
        target_provider = key.get("virtual_key", "").removeprefix("vk-")

        # Strip any protocol/dialect prefix from the ClawShell provider value:
        # "opencode:opencode_go_url" becomes "opencode_go_url".
        upstream_name = key.get("provider", "").rsplit(":", 1)[-1]

        # Resolve that name through [upstream], then normalize it to match the
        # models.dev API URLs normalized by norm_url().
        url = norm_url(upstream.get(upstream_name, ""))

        # Find the models.dev provider whose API URL is the longest prefix of
        # the configured upstream URL. This wires project providers to
        # models.dev without hardcoding provider IDs in this function.
        match = next(
            (
                (provider_id, provider)
                for api, provider_id, provider in by_url
                if url and url.startswith(api)
            ),
            None,
        )
        if match is None:
            # OAuth entries such as provider="openai" have no [upstream]
            # reference. Fall back to the leading provider name in that case.
            provider_id = upstream_name.split("_", 1)[0]
            provider = registry.get(provider_id, {})
        else:
            provider_id, provider = match

        # sandbox_mgr normalizes model IDs before looking them up, so only
        # store the normalized project-facing ID here.
        provider_models = models.setdefault(target_provider, {})
        for model_id in provider.get("models", {}):
            provider_models.setdefault(
                norm_model_id(model_id),
                f"{provider_id}/{model_id}",
            )

    # Add or override custom project aliases that cannot be discovered from a
    # ClawShell upstream. For example, the public HighClaws alias
    # "gpt-5.6-sol" explicitly inherits metadata from "openai/gpt-5.6-sol".
    # These mappings are also the sole ground truth for CPA-supported models.
    for target_provider, remappings in MODEL_REMAPPINGS.items():
        models.setdefault(target_provider, {}).update(remappings)

    return models


def source_model(registry: dict, source: str) -> dict:
    provider_id, model_id = source.split("/", 1)
    return registry[provider_id]["models"][model_id]


def update_model_contexts(models: dict, registry: dict) -> None:
    contexts = {}
    for provider, provider_models in models.items():
        values = {}
        for model_id, source in provider_models.items():
            context = (source_model(registry, source).get("limit") or {}).get("context")
            if isinstance(context, int) and context > 0:
                values[model_id] = context
        if values:
            contexts[provider] = values

    CONTEXT_OUTPUT.write_text(json.dumps(contexts, indent=2, sort_keys=True) + "\n")
    print(f"wrote {CONTEXT_OUTPUT}")


def update_model_pricing(registry: dict) -> None:
    current = json.loads(PRICING_OUTPUT.read_text())
    pricing = {
        "quota_per_plan_quantity": current["quota_per_plan_quantity"],
        "_": current["_"],
    }
    for model_id, source in MODEL_REMAPPINGS["highclaws"].items():
        cost = source_model(registry, source).get("cost") or {}
        if "input" not in cost or "output" not in cost:
            continue
        model_pricing = {
            "input_price": cost["input"],
            "output_price": cost["output"],
        }
        for source_key, target_key in (
            ("cache_read", "cache_read_price"),
            ("cache_write", "cache_write_price"),
        ):
            if source_key in cost:
                model_pricing[target_key] = cost[source_key]
        pricing[f"highclaws/{model_id}"] = model_pricing

    PRICING_OUTPUT.write_text(json.dumps(pricing, indent=2) + "\n")
    print(f"wrote {PRICING_OUTPUT}")


def main() -> None:
    config = tomllib.loads(CLAWSHELL.read_text())
    req = urllib.request.Request(MODELS_DEV_URL, headers={"User-Agent": "curl/8.5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        registry = json.loads(resp.read().decode("utf-8"))

    models = configured_models(config, registry)
    update_model_contexts(models, registry)
    update_model_pricing(registry)


if __name__ == "__main__":
    main()
