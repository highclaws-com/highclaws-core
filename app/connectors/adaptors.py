import hashlib
from typing import Any

import schema


def _fingerprint(value: str) -> str:
    return f"sha256:{hashlib.sha256(str(value).encode('utf-8')).hexdigest()}"


def _redact_token(token: str) -> str:
    token = str(token)
    return f"{token[:6]}...{token[-6:]}"


def normalize_model_key(auth_method: str, key: dict[str, Any]) -> dict[str, Any]:
    """Accept a Grok CLI ~/.grok/auth.json as an xAI OAuth key.

    That file holds one entry per login, e.g.
    {"https://auth.x.ai::<client_id>": {"key": <access token>,
    "refresh_token": ..., "expires_at": ..., "email": ..., ...}};
    keep only the tokens, in the shape ClawShell's xai.json expects.
    """
    if auth_method != "oauth_xai" or "refresh_token" in key:
        return key
    entries = [v for k, v in key.items() if k.startswith("https://auth.x.ai::")]
    entry = entries[0] if entries else key
    if not isinstance(entry, dict) or "key" not in entry:
        return key
    tokens = {"access_token": entry["key"], "refresh_token": entry.get("refresh_token")}
    if entry.get("expires_at"):
        # Lets ClawShell refresh an expired access token before using it.
        tokens["expires_at"] = entry["expires_at"]
    return tokens


def model_keys(
    provider: str,
    model_id: str,
    auth_method: str,
    key: dict[str, Any],
    custom_base_url: str | None,
    api_mode: str,
) -> tuple[str, str]:
    entry = schema.provider_entry("models", provider)
    if auth_method != entry["auth_method"]:
        raise ValueError("Invalid auth_method")
    schema.validate_fields(
        entry["fields"],
        {"model_id": model_id, "custom_base_url": custom_base_url, "api_mode": api_mode},
    )
    schema.validate_fields(entry["key"], key)

    model_key = None
    if auth_method == "token":
        model_key = key.get("key")
    elif auth_method in ("oauth_codex", "oauth_xai"):
        for key_field in ("refresh_token", "id_token", "access_token"):
            model_key = key.get(key_field)
            if model_key:
                break

    if not model_key:
        raise ValueError("Could not derive model key from payload.key")

    # Include the endpoint in the model uniqueness hash; "@" is never parsed.
    model_identity = f"{provider}/{model_id}@{custom_base_url or 'preset'}#{api_mode}"
    exclusive_key = _fingerprint(f"{model_identity}:{model_key}")
    redacted_token = _redact_token(model_key)
    return exclusive_key, redacted_token


def connector_keys(kind: str, provider: str, key: dict[str, Any]) -> tuple[str, str]:
    # kind: "connectors" or "passwords"
    entry = schema.provider_entry(kind, provider)
    schema.validate_fields(entry["key"], key)
    # e.g. Buzz -> "Buzz:<relay_url>:<private_key>"
    identity = ":".join(
        [provider, *(str(key.get(field) or "").strip() for field in entry["identity"])]
    )
    return _fingerprint(identity), _redact_token(key[entry["redacted"]])
