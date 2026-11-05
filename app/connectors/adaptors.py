import hashlib
from typing import Any


def _required(key: dict[str, Any], field: str) -> str:
    value = key.get(field)
    if not value:
        raise ValueError(f"Missing {field}")
    return str(value)


def _fingerprint(value: str) -> str:
    return f"sha256:{hashlib.sha256(str(value).encode('utf-8')).hexdigest()}"


def _redact_token(token: str) -> str:
    token = str(token)
    return f"{token[:6]}...{token[-6:]}"


def model_keys(
    provider: str,
    model_id: str,
    auth_method: str,
    key: dict[str, Any],
    upstream_overwrite: str | None = None,
) -> tuple[str, str]:
    model_key = None
    if auth_method == "token":
        model_key = key.get("key")
    elif auth_method == "oauth_codex":
        for key_field in ("refresh_token", "id_token", "access_token"):
            model_key = key.get(key_field)
            if model_key:
                break

    if not model_key:
        raise ValueError("Could not derive model key from payload.key")

    # Include the endpoint in the model uniqueness hash; "@" is never parsed.
    model_identity = f"{provider}/{model_id}@{upstream_overwrite or 'preset'}"
    exclusive_key = _fingerprint(f"{model_identity}:{model_key}")
    redacted_token = _redact_token(model_key)
    return exclusive_key, redacted_token


def connector_keys(provider: str, auth_method: str, key: dict[str, Any]) -> tuple[str, str]:
    if provider in {"Discord", "NaoNao"}:
        raw_token = _required(key, "bot_token")
        return _fingerprint(f"{provider}:{raw_token}"), _redact_token(raw_token)

    if provider == "Telegram":
        raw_token = _required(key, "bot_token")
        return _fingerprint(f"{provider}:{raw_token}"), _redact_token(raw_token)

    if provider == "Slack":
        raw_token = _required(key, "bot_token")
        _required(key, "app_token")
        return _fingerprint(f"{provider}:{raw_token}"), _redact_token(raw_token)

    if provider == "Feishu":
        app_id = _required(key, "app_id")
        _required(key, "app_secret")
        domain = _required(key, "domain")
        if domain not in {"feishu", "lark"}:
            raise ValueError("Invalid domain")
        return _fingerprint(f"{provider}:{app_id}"), _redact_token(app_id)

    if provider == "Line":
        raw_token = _required(key, "channel_access_token")
        _required(key, "channel_secret")
        return _fingerprint(f"{provider}:{raw_token}"), _redact_token(raw_token)

    if provider == "Weixin":
        raw_token = _required(key, "home_channel")
        redacted = _required(key, "token")
        return _fingerprint(f"{provider}:{raw_token}"), _redact_token(redacted)

    if provider == "Photon":
        project_id = _required(key, "project_id")
        _required(key, "project_secret")
        return _fingerprint(f"{provider}:{project_id}"), _redact_token(project_id)

    if provider == "Buzz":
        relay_url = _required(key, "relay_url")
        private_key = _required(key, "private_key")
        # Reserve the supplied private key per provider and relay.
        return (
            _fingerprint(f"{provider}:{relay_url}:{private_key}"),
            _redact_token(private_key),
        )

    raise NotImplementedError(f"Provider {provider} not implemented")


def password_keys(provider: str, auth_method: str, key: dict[str, Any]) -> tuple[str, str]:
    if provider == "Bitwarden":
        client_id = _required(key, "client_id")
        _required(key, "client_secret")
        _required(key, "master_password")
        server_url = str(key.get("server_url") or "").strip()
        if server_url and not server_url.startswith("https://"):
            raise ValueError("Invalid server_url")
        return _fingerprint(f"{provider}:{server_url}:{client_id}"), _redact_token(client_id)

    if provider == "OnePassword":
        raw_token = _required(key, "service_account_token")
        if not raw_token.startswith("ops_"):
            raise ValueError("Invalid service_account_token")
        return _fingerprint(f"{provider}:{raw_token}"), _redact_token(raw_token)

    raise NotImplementedError(f"Provider {provider} not implemented")
