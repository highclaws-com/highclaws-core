import hashlib
from typing import Any


def _required(key: dict[str, Any], field: str) -> str:
    value = key.get(field)
    if not value:
        raise ValueError(f"Missing {field}")
    return str(value)


def _fingerprint(value: str) -> str:
    return f"sha256:{hashlib.sha256(str(value).encode('utf-8')).hexdigest()}"


def fingerprint_exclusive_key(provider: str, auth_method: str, key: dict[str, Any]) -> str:
    if provider == "Discord":
        return _fingerprint(f"{provider}:{_required(key, 'bot_token')}")

    if provider == "Weixin":
        return _fingerprint(f"{provider}:{_required(key, 'home_channel')}")

    raise NotImplementedError(f"Provider {provider} not implemented")


def connector_redacted_value(provider: str, auth_method: str, key: dict[str, Any]) -> str:
    if provider == "Discord":
        return _required(key, "bot_token")

    if provider == "Weixin":
        return _required(key, "token")

    raise NotImplementedError(f"Provider {provider} not implemented")
