# Sandbox Connectors

This document describes how to add a new IM connector provider to the sandbox connector flow.

## Runtime Flow

1. `app/ui_console` collects connector credentials and creates a connector record through `VITE_CONNECTORS_API_PREFIX`.
2. `app/connectors` validates the provider payload, stores the key JSON in PostgreSQL, and derives an `exclusive_key` used to prevent conflicting sandbox bindings.
3. `app/ui_console` attaches connector row IDs to a sandbox through `VITE_PROVISION_API_PREFIX`.
4. `app/rq_provision` validates ownership, loads full connector rows from PostgreSQL, clears old remote connector config, then relays selected rows to the remote sandbox manager.
5. `app/sandbox_mgr` receives the selected connector rows, rewrites Hermes environment variables in `hermes/env`, and restarts the `sandbox_env` Docker Compose service.
6. `app/ui_console` polls the remote sandbox `/mgr/api/v1/overview` endpoint and displays configured provider icons from the reported connector provider list.

## UI Console

Update `app/ui_console/src/ConnectorsView.vue`.

Add the provider to `connectorProviderOptions` and `connectorProviderIcon`:

```js
{ label: 'Telegram', value: 'Telegram' }
```

```js
Telegram: 'pi pi-telegram'
```

Add a provider entry to `connectorProviderKeyDefs`. The create dialog is provider-first: it initially shows only the provider selector, then renders all required and optional fields from the selected provider's key definition.

Example:

```js
Telegram: {
  bot_token: { required: true, validator: '^\\d+:[A-Za-z0-9_-]+$' },
  allowed_users: { required: true, validator: '^\\d+(,\\d+)*$' },
  home_channel: { required: false, validator: '^\\d*$', default: '@allowed_users' },
  home_channel_name: { required: false, validator: '^.*$', default: 'Home' }
}
```

Field definition rules:

- `required: true` means the Connect button stays disabled until the field is non-empty.
- `required: false` means the field is optional, but a non-empty value must still pass its validator.
- `validator` is a JavaScript regex string used by the UI before submitting.
- `default: 'Home'` prefills a literal value.
- `default: '@allowed_users'` copies the value from another field and stays in sync while that source field changes.

The connector key sent to the backend uses the exact field names from the schema, without a provider prefix:

```js
{
  bot_token: botToken,
  allowed_users: allowedUsers,
  home_channel: homeChannel,
  home_channel_name: homeChannelName
}
```

Update locale files under `app/ui_console/src/locales/*/translation.json` for any new field labels or help text.

## Connector Storage Service

Update `app/connectors/adaptors.py`.

Add provider-specific validation and derive a stable `exclusive_key` from the credential that must not be used by multiple active sandboxes for the same user.

Example:

```py
if provider == "Telegram":
    raw_token = _required(key, "bot_token")
    _required(key, "allowed_users")
    return _fingerprint(f"{provider}:{raw_token}"), _redact_token(raw_token)
```

Use the bot token for the `exclusive_key` when that token represents the singleton bot connection. Use another value only when the provider's real conflict domain is different.

No schema change is usually required because `app/connectors/main.py` stores provider key payloads in the `Connectors.key` JSONB column.

## Sandbox Manager

Update `app/sandbox_mgr/file_config.py`.

Add a branch in `reload_hermes_env()` that maps the connector key payload into Hermes environment variables.

Example:

```py
elif provider == "Telegram":
    allowed_users = key.get("allowed_users", "")
    env = {
        "TELEGRAM_BOT_TOKEN": key.get("bot_token", ""),
        "TELEGRAM_ALLOWED_USERS": allowed_users,
        "TELEGRAM_HOME_CHANNEL": key.get("home_channel", "") or allowed_users,
        "TELEGRAM_HOME_CHANNEL_NAME": key.get("home_channel_name", "") or "Home",
    }
```

Also update `get_configured_connector_providers()` so `/mgr/api/v1/overview` reports the provider back to the UI:

```py
elif line.startswith("TELEGRAM_"):
    providers.append("Telegram")
```

`sandbox_mgr` restarts `sandbox_env` after applying connector changes, so no extra restart wiring is normally required.

## Sandbox Default Env

Update `app/sandbox_env_default/hermes/env` with commented placeholders for the provider.

Example:

```env
# TELEGRAM_BOT_TOKEN=
# TELEGRAM_ALLOWED_USERS=
# TELEGRAM_HOME_CHANNEL=
# TELEGRAM_HOME_CHANNEL_NAME="Home"
```

These placeholders document the expected Hermes env format and give `reload_hermes_env()` existing config context to replace or append from.

## Attach And Reload Behavior

Sandbox attachment is provider-agnostic.

The UI posts selected connector row IDs to:

```text
POST /api/v1/sandbox/reload/{provision_id}?table=Connectors&rids={connector_id}
```

`app/rq_provision` then:

1. Validates each row belongs to the user or is globally available.
2. Claims connector exclusive locks using `SandboxExclusiveKey`.
3. Calls remote `DELETE /mgr/api/v1/reload/connectors` to clear old config.
4. Calls remote `POST /mgr/api/v1/reload/connectors` with full connector rows.
5. Updates `SandboxReload` references so the UI can show usage and restore selected bindings.

When all connector IDs are removed, the provision service sends only the clear/reset operation.

## Verification

Run syntax checks for changed Python files:

```sh
python -m py_compile app/connectors/adaptors.py app/sandbox_mgr/file_config.py
```

Build the UI after changing Vue or locale files:

```sh
npm run build
```

from `app/ui_console`.

Manual smoke test:

1. Create a connector from the Connectors page.
2. Attach it to a ready sandbox from the sandbox action menu.
3. Confirm the reload job succeeds.
4. Confirm `/mgr/api/v1/overview` reports the provider in `connectors.providers`.
5. Confirm the sandbox row displays the provider icon.
