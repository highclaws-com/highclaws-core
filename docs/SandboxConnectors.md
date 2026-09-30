# Sandbox Connectors

This document describes how to add a new IM connector provider to the sandbox connector flow.

## Runtime Flow

1. `app/ui_console` collects connector credentials and creates a connector record through `VITE_CONNECTORS_API_PREFIX`.
2. `app/connectors` validates the provider payload, stores the key JSON in PostgreSQL, and derives an `exclusive_key` used to prevent conflicting sandbox bindings.
3. `app/ui_console` attaches connector row IDs to a sandbox, and deletes connectors, through `VITE_PROVISION_API_PREFIX`.
4. `app/rq_provision` validates ownership and reserves connector keys, then sends all requested profiles to the sandbox manager in one job.
5. `app/sandbox_mgr` replaces connectors in each requested profile's `.env` and restarts the Hermes gateway supervisor program once, not the container.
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

Add the provider key schema to the provider's `keys` field in `connectorProviderOptions`. The create dialog is provider-first: it initially shows only the provider selector, then renders all required and optional fields from the selected provider's key definition.

Example:

```js
Telegram: {
  bot_token: { required: true, validator: '^\\d+:[A-Za-z0-9_-]+$' },
  allowed_users: { required: true, validator: '^\\d+(,\\d+)*$' },
  home_channel: { required: false, validator: '^\\d*$' },
  home_channel_name: { required: false, validator: '^.*$' }
}
```

Field definition rules:

- `required: true` means the Connect button stays disabled until the field is non-empty.
- `required: false` means the field is optional, but a non-empty value must still pass its validator.
- `validator` is a JavaScript regex string used by the UI before submitting.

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

Also update `get_configured_connectors()` so configured credentials can be read and cleared for each profile.

`sandbox_mgr` restarts the shared Hermes gateway once after applying all requested profiles, so no extra restart wiring is normally required.

## Sandbox Default Env

Update `app/sandbox_env_default/hermes/env` with commented placeholders for the provider.

Example:

```env
# TELEGRAM_BOT_TOKEN=
# TELEGRAM_ALLOWED_USERS=
# TELEGRAM_HOME_CHANNEL=
# TELEGRAM_HOME_CHANNEL_NAME=
```

These placeholders document the expected Hermes env format and give `reload_hermes_env()` existing config context to replace or append from.

## Attach And Reload Behavior

Sandbox attachment is provider-agnostic.

The provisioning API accepts an array of profile assignments. In the examples
below, `12` is the `Connectors` row ID of a Discord connector:

```text
POST /api/v1/sandbox/connectors/{provision_id}
```

```json
[
  {"profile_id": "profile-A", "rids": [12]},
  {"profile_id": "profile-B", "rids": []}
]
```

`app/rq_provision` then:

1. Validates each row belongs to the user or is globally available,
   and rejects a connector key requested more than once with `reload_duplicate_binding`
   (connector `12` in both `profile-A` and `profile-B`).
2. Queues one job, which acquires the same per-user advisory lock as agent updates.
3. In one transaction, releases every key held by the requested profiles, then reserves the requested keys. A key held by another sandbox or by a profile outside the request is rejected with `reload_conflicting_binding`.
4. Calls `POST /mgr/api/v1/reload/connectors` once with an array of `{profile_id, rows}` objects containing full connector records.
5. The manager clears and replaces each requested profile's connectors, then restarts the gateway once. It shares a lock with agent, persona, and timezone updates.
6. After success, replaces `SandboxReload` bindings in the same transaction. The binding table's unique constraint rejects duplicate connector bindings.

An empty `rids` array clears ONLY that profile; omitted profiles remain unchanged.
A top-level empty array is rejected. There is no separate reset relay.
Reservation, the manager request, and the binding update run in one transaction:
if the manager fails or times out, old bindings and reservations remain.
Moves and swaps between requested profiles work in one request:
`[{"profile_id": "profile-A", "rids": []}, {"profile_id": "profile-B", "rids": [12]}]`.

## Deleting Models And Connectors

Deleting a model or connector goes through `app/rq_provision`, the same service
that applies bindings, so sandboxes using it are updated:

Both endpoints read the row's bindings, delete the row in `app/connectors`
(its trigger drops the bindings), then queue one push per binding:

- `DELETE /provision/api/v1/connectors/{rid}`: for each profile bound to the
  connector, queue `sandbox_reload_relay` with that profile's remaining
  connectors. Example: a profile bound to Discord (row ID `12`) and Telegram
  (row ID `15`); deleting Discord pushes `[12, 15]` -> `[15]`.
- `DELETE /provision/api/v1/models/{rid}`: for each sandbox using the model,
  queue `sandbox_agents_resync_task`. It reads the sandbox's agents, sets
  `model_rid` to `null` on profiles whose model no longer exists, and pushes
  the full list like `PUT /sandbox/agents/{provision_id}`. Example: deleting
  `openai/gpt-4o` (row ID `12`) used by profile `default` pushes
  `default: model_rid 12 -> null` and leaves other profiles unchanged.

`app/rq_provision` only sends the update. If a sandbox is down, the push fails
and the delete still goes through; nothing blocks, retries, or rolls back.
Afterwards:

- The sandbox tree keeps showing what that sandbox really has wired up, read
  from its `/mgr/api/v1/overview`: a stale sandbox still shows `openai/gpt-4o`
  or the Telegram icon.
- The dialogs hide the stale item so the user cannot select it:
  `clear_unavailable_agent_model_rids` in `app/rq_provision` reports a deleted
  `model_rid` as `null`, and `ConnectorManagerDialog.vue` drops bound IDs
  missing from the user's connector list.
- The next Confirm of that dialog pushes the full list and removes the stale
  item from the sandbox.

Keep these dialog guards. They are the safeguard for sandboxes that missed a
delete push, including other users' sandboxes when the admin (UID 1) deletes a
shared free model, which pushes only to the admin's own sandboxes.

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
