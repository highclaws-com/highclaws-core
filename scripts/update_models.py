#!/usr/bin/env python3
"""Update model context limits and HighClaws pricing from models.dev.

Provider names come from the [[keys]] virtual keys in clawshell.toml (that's
what sandbox_mgr sends as `provider`); the models.dev block for each key is
matched by the base URL of its upstream entry. --selfhost-model-alias adds
custom model aliases of the self-hosted provider named by the file's base
name (e.g. secrets/models/highclaws.json -> "highclaws"); only those are written to
billing prices.
"""
import argparse
import json
import os
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAWSHELL = ROOT / "app/sandbox_model_proxy/clawshell.toml"
# Not in git; `hc admin deploy --model-listing` uploads them to the services.
CONTEXT_OUTPUT = ROOT / "secrets/models/context.json"
PRICING_OUTPUT = ROOT / "secrets/models/pricing.json"
MODEL_REGISTRY_URL = "https://models.dev/api.json"
HINT = "you may want to run `hc admin models fetch-shared-models`"
# Monthly model quota per plan quantity, also advertised on the landing page.
try:
    MODEL_TOKENS_MONTHLY_USD = float(os.environ["MODEL_TOKENS_MONTHLY_USD"])
except KeyError:
    # The CLI passes it from config.env.
    raise SystemExit(f"MODEL_TOKENS_MONTHLY_USD is not set; {HINT}") from None


def norm_model_id(model_id: str) -> str:
    # "minimax/minimax-m2.5:free" -> "minimax-m2.5"
    return model_id.split(":", 1)[0].rsplit("/", 1)[-1].strip().lower()


def norm_url(url: str) -> str:
    return url.lower().rstrip("/").removesuffix("/v1").rstrip("/")


def configured_models(config: dict, registry: dict, remappings: dict) -> dict:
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
    for target_provider, aliases in remappings.items():
        models.setdefault(target_provider, {}).update(aliases)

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


def update_model_pricing(registry: dict, provider: str, aliases: dict) -> None:
    current = json.loads(PRICING_OUTPUT.read_text())
    monthly = round(MODEL_TOKENS_MONTHLY_USD * 1_000_000)
    pricing = {
        "quota_per_plan_quantity": {"_": monthly, "free_trial": monthly // 10},
        "_": current["_"],
    }
    for model_id, source in aliases.items():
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
        pricing[f"{provider}/{model_id}"] = model_pricing

    PRICING_OUTPUT.write_text(json.dumps(pricing, indent=2) + "\n")
    print(f"wrote {PRICING_OUTPUT}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--selfhost-model-alias",
        type=Path,
        default=ROOT / "secrets/models/highclaws.json",
        help='JSON of {"alias": "models.dev provider/model"}; '
        "its file base name is the provider (default: %(default)s)",
    )
    args = parser.parse_args()
    provider = args.selfhost_model_alias.stem
    if not args.selfhost_model_alias.exists():
        # The CLI writes it from the admin (uid=1) models.
        raise SystemExit(f"{args.selfhost_model_alias} not found; {HINT}")
    aliases = json.loads(args.selfhost_model_alias.read_text())

    config = tomllib.loads(CLAWSHELL.read_text())
    req = urllib.request.Request(MODEL_REGISTRY_URL, headers={"User-Agent": "curl/8.5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        registry = json.loads(resp.read().decode("utf-8"))

    models = configured_models(config, registry, {provider: aliases})
    update_model_contexts(models, registry)
    update_model_pricing(registry, provider, aliases)


if __name__ == "__main__":
    main()
