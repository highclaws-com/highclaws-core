import re
from typing import Any


ALLOW_ALL_USERS = {"type": "checkbox", "default": True, "validator": r"^(true|false)$"}
SEPARATOR = {"type": "separator"}


def _token_model(provider: str, label: str, model_id: str) -> dict[str, Any]:
    return {
        "provider": provider,
        "label": label,
        "auth_method": "token",
        "fields": {"model_id": {"required": True, "validator": model_id}},
        "key": {"key": {"required": True, "validator": r"^.+$"}},
    }


# Every provider this service accepts, per connector table, with the fields
# of a create request. The console and the CLI read it from
# /public/schema/{kind}, and create requests are validated against it.
#
# An entry has:
#   provider, label: the stored provider value and its display name
#   fields: request fields beside "key" (models only)
#   key: the fields of the request's "key" object
#   identity: key fields that make one account; two connectors of the same
#     provider with equal identity values are the same account
#   redacted: the key field shown, redacted, in lists
#
# A field has:
#   required, validator (a regex), default, placeholder
#   type: "checkbox" or "select" (with options); a text input otherwise
#   secret: how a form should render a text input
#   disabled_when: the checkbox field that, when checked, disables this one
SCHEMA: dict[str, list[dict[str, Any]]] = {
    "models": [
        _token_model("openrouter", "OpenRouter", r"^.+/.+$"),
        _token_model("opencode-go", "OpenCode Go", r"^.+$"),
        _token_model("commandcode", "Command Code", r"^.+$"),
        {
            "provider": "openai-codex",
            "label": "OpenAI Codex (OAuth)",
            "auth_method": "oauth_codex",
            "fields": {"model_id": {"required": True, "validator": r"^.+/.+$"}},
            # At least one of them; see adaptors.model_keys.
            "key": {
                "refresh_token": {"required": False},
                "id_token": {"required": False},
                "access_token": {"required": False},
            },
        },
        {
            "provider": "xai-oauth",
            "label": "xAI Grok (OAuth)",
            "auth_method": "oauth_xai",
            "fields": {"model_id": {"required": True, "validator": r"^grok-\S+$"}},
            "key": {
                "refresh_token": {"required": True},
                "access_token": {"required": True},
            },
        },
        {
            **_token_model("custom-openai", "OpenAI-compatible", r"^.+$"),
            "fields": {
                "custom_base_url": {"required": True, "validator": r"^https?://\S+$"},
                "model_id": {"required": True, "validator": r"^.+$"},
                "advanced_options": SEPARATOR,
                "api_mode": {
                    "type": "select",
                    "required": True,
                    "default": "chat_completions",
                    "validator": r"^(chat_completions|codex_responses)$",
                    "options": [
                        {"label": "Chat Completions", "value": "chat_completions"},
                        {"label": "Responses", "value": "codex_responses"},
                    ],
                },
            },
        },
        _token_model("highclaws", "HighClaws", r"^.+$"),
        _token_model("nous", "Nous Research", r"^.+/.+$"),
        _token_model("opencode-zen", "OpenCode Zen", r"^.+$"),
        _token_model("mimo-tokenplan", "Mimo (Token Plan)", r"^.+$"),
    ],
    "connectors": [
        {
            "provider": "Discord",
            "label": "Discord",
            "recommended": True,
            "identity": ["bot_token"],
            "redacted": "bot_token",
            "key": {
                "bot_token": {
                    "required": True,
                    "validator": r"^.+$",
                    "placeholder": "MTIzNDU2Nzg5.Gxxxxx.xxxx",
                },
                "advanced_options": SEPARATOR,
                "allow_all_users": ALLOW_ALL_USERS,
                "allowed_users": {
                    "required": False,
                    "validator": r"^\d+(,\d+)*$",
                    "disabled_when": "allow_all_users",
                },
                "allowed_roles": {
                    "required": False,
                    "validator": r"^\d+(,\d+)*$",
                    "disabled_when": "allow_all_users",
                },
                "allowed_channels": {"required": False, "validator": r"^\d+(,\d+)*$"},
                "home_channel": {"required": False, "validator": r"^\d*$"},
                "home_channel_name": {"required": False, "validator": r"^.*$"},
            },
        },
        {
            "provider": "Buzz",
            "label": "Buzz",
            "recommended": True,
            "identity": ["relay_url", "private_key"],
            "redacted": "private_key",
            "key": {
                "invite_url": {
                    "required": True,
                    "validator": r"^https://[^\s/]+/invite/\S+$",
                    "placeholder": "https://foo.communities.buzz.xyz/invite/xxxx",
                },
                "advanced_options": SEPARATOR,
                "private_key": {"required": False, "validator": r"^nsec1\S+$"},
                "allow_all_users": ALLOW_ALL_USERS,
                "allowed_users": {"required": False, "disabled_when": "allow_all_users"},
                "watched_channels": {"required": False},
                "home_channel": {"required": False},
            },
        },
        {
            "provider": "Telegram",
            "label": "Telegram",
            "identity": ["bot_token"],
            "redacted": "bot_token",
            "key": {
                "bot_token": {
                    "required": True,
                    "validator": r"^\d+:[A-Za-z0-9_-]+$",
                    "placeholder": "123456789:AAxxxx",
                },
                "advanced_options": SEPARATOR,
                "allow_all_users": ALLOW_ALL_USERS,
                "allowed_users": {
                    "required": False,
                    "validator": r"^\d+(,\d+)*$",
                    "disabled_when": "allow_all_users",
                },
                "home_channel": {"required": False, "validator": r"^\d*$"},
                "home_channel_name": {"required": False, "validator": r"^.*$"},
            },
        },
        {
            "provider": "Slack",
            "label": "Slack",
            "identity": ["bot_token"],
            "redacted": "bot_token",
            "key": {
                "bot_token": {
                    "required": True,
                    "validator": r"^xoxb-.+$",
                    "placeholder": "xoxb-xxxx",
                },
                "app_token": {
                    "required": True,
                    "validator": r"^xapp-.+$",
                    "placeholder": "xapp-xxxx",
                },
                "advanced_options": SEPARATOR,
                "allow_all_users": ALLOW_ALL_USERS,
                "allowed_users": {
                    "required": False,
                    "validator": r"^[UW][A-Z0-9]+(,[UW][A-Z0-9]+)*$",
                    "disabled_when": "allow_all_users",
                },
                "home_channel": {"required": False, "validator": r"^[CGD][A-Z0-9]*$"},
                "home_channel_name": {"required": False, "validator": r"^.*$"},
            },
        },
        {
            "provider": "Feishu",
            "label": "飞书/Lark",
            "identity": ["app_id"],
            "redacted": "app_id",
            "key": {
                "domain": {
                    "type": "select",
                    "required": True,
                    "default": "feishu",
                    "validator": r"^(feishu|lark)$",
                    "options": [
                        {"label": "飞书", "value": "feishu"},
                        {"label": "Lark", "value": "lark"},
                    ],
                },
                "app_id": {
                    "required": True,
                    "validator": r"^cli_[A-Za-z0-9]+$",
                    "placeholder": "cli_xxxx",
                },
                "app_secret": {"required": True, "validator": r"^.+$", "placeholder": "xxxx"},
                "advanced_options": SEPARATOR,
                "allow_all_users": ALLOW_ALL_USERS,
                "allowed_users": {
                    "required": False,
                    "validator": r"^ou_[A-Za-z0-9]+(,ou_[A-Za-z0-9]+)*$",
                    "disabled_when": "allow_all_users",
                },
                "home_channel": {"required": False, "validator": r"^oc_[A-Za-z0-9]+$"},
            },
        },
        {
            "provider": "Weixin",
            "label": "Weixin (微信)",
            # The key is not typed in: it is the result of the QR login
            # served under /api/v1/connectors/weixin/qr.
            "qr_login": True,
            "identity": ["home_channel"],
            "redacted": "token",
            "key": {
                "home_channel": {"required": True},
                "token": {"required": True},
            },
        },
        {
            "provider": "Line",
            "label": "LINE",
            "identity": ["channel_access_token"],
            "redacted": "channel_access_token",
            "key": {
                "channel_access_token": {"required": True, "validator": r"^.+$"},
                "channel_secret": {"required": True, "validator": r"^.+$"},
                "advanced_options": SEPARATOR,
                "allow_all_users": ALLOW_ALL_USERS,
                "allowed_users": {
                    "required": False,
                    "validator": r"^U[A-Za-z0-9]+(,U[A-Za-z0-9]+)*$",
                    "disabled_when": "allow_all_users",
                },
                "home_channel": {"required": False, "validator": r"^U[A-Za-z0-9]*$"},
            },
        },
        {
            "provider": "Photon",
            "label": "Photon (iMessage)",
            "identity": ["project_id"],
            "redacted": "project_id",
            "key": {
                "project_id": {"required": True, "validator": r"^.+$"},
                "project_secret": {"required": True, "validator": r"^.+$"},
                "advanced_options": SEPARATOR,
                "allow_all_users": ALLOW_ALL_USERS,
                "allowed_users": {
                    "required": False,
                    "validator": r"^\+[1-9]\d{6,14}(,\+[1-9]\d{6,14})*$",
                    "disabled_when": "allow_all_users",
                },
                "home_channel": {"required": False, "validator": r"^.*$"},
                "home_channel_name": {"required": False, "validator": r"^.*$"},
            },
        },
        # {
        #     "provider": "NaoNao",
        #     "label": "NaoNao (闹闹)",
        #     "identity": ["bot_token"],
        #     "redacted": "bot_token",
        #     "key": {
        #         "bot_token": {"required": True, "validator": r"^nn_bot_[A-Za-z0-9_-]+$"},
        #         "allow_all_users": ALLOW_ALL_USERS,
        #         "allowed_users": {
        #             "required": False,
        #             "validator": r"^[^,\s]+(,[^,\s]+)*$",
        #             "disabled_when": "allow_all_users",
        #         },
        #     },
        # },
    ],
    "passwords": [
        {
            "provider": "Bitwarden",
            "label": "Bitwarden",
            "identity": ["server_url", "client_id"],
            "redacted": "client_id",
            "key": {
                "client_id": {"required": True, "validator": r"^user\.[0-9a-fA-F-]+$"},
                "client_secret": {"required": True, "validator": r"^\S+$", "secret": True},
                "master_password": {
                    "required": True,
                    "validator": r"^[\s\S]+$",
                    "secret": True,
                },
                "advanced_options": SEPARATOR,
                "server_url": {
                    "required": False,
                    "validator": r"^https://[^\s/]+(?:/[^\s]*)?$",
                    "default": "https://vault.bitwarden.com",
                },
            },
        },
        {
            "provider": "OnePassword",
            "label": "1Password",
            "identity": ["service_account_token"],
            "redacted": "service_account_token",
            "key": {
                "service_account_token": {
                    "required": True,
                    "validator": r"^ops_\S+$",
                    "secret": True,
                },
            },
        },
    ],
}


def provider_entry(kind: str, provider: str) -> dict[str, Any]:
    for entry in SCHEMA[kind]:
        if entry["provider"] == provider:
            return entry
    raise NotImplementedError(f"Provider {provider} not implemented")


def validate_fields(fields: dict[str, dict[str, Any]], values: dict[str, Any]) -> None:
    for name, field in fields.items():
        value = str(values.get(name) or "").strip()
        if not value:
            if field.get("required"):
                raise ValueError(f"Missing {name}")
        elif "validator" in field and not re.search(field["validator"], value):
            raise ValueError(f"Invalid {name}")
