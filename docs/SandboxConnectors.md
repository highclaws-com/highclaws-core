# Sandbox Connectors

This document describes how to add a new IM connector provider to the sandbox connector flow.

## Runtime Flow

1. `app/ui_console` collects connector credentials and creates a connector record through `VITE_CONNECTORS_API_PREFIX`.
2. `app/connectors` validates the provider payload, stores the key JSON in PostgreSQL, and derives an `exclusive_key` used to prevent conflicting sandbox bindings.
3. `app/ui_console` applies selected connectors to a sandbox through `VITE_PROVISION_API_PREFIX`.
4. `app/rq_provision` validates ownership and reserves connector keys, then sends all requested profiles to the sandbox manager in one job.
5. `app/sandbox_mgr` replaces connectors in each requested profile's `.env` and asks the running Hermes gateway to reconcile that profile's platforms (the `reconcile-platforms` control verb), which starts, rebuilds or stops only the changed IM adapters, without a gateway restart.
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

`sandbox_mgr` asks the running Hermes gateway to reconcile each requested profile after writing its `.env`, so a new provider needs no restart wiring, as long as Hermes builds its adapter from `.env` settings.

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
PUT /api/v1/sandbox/connectors/{provision_id}
```

```json
[
  {"profile_id": "profile-A", "rids": [12]},
  {"profile_id": "profile-B", "rids": []}
]
```

`app/rq_provision` then:

1. Validates each row belongs to the user or is globally available.
2. Queues one job, which acquires the same per-user advisory lock as agent updates.
3. In one transaction, releases every key held by the requested profiles, then
   reserves the requested keys. The unique key constraint rejects duplicate
   requests and keys held by another sandbox or a profile outside the request
   with `reload_conflicting_binding`, before calling the manager.
4. Calls `PUT /mgr/api/v1/reload/connectors` once with an array of `{profile_id, rows}` objects containing full connector records.
5. The manager clears and replaces each requested profile's connectors, and the running gateway applies them without a restart. It shares a lock with agent, persona, and timezone updates.
6. After success, replaces `SandboxReload` bindings in the same transaction. The binding table's unique constraint rejects duplicate connector bindings.

The connector dialog disables connectors selected by another profile in the
dialog. To move connector `12` from `profile-A` to `profile-B`, deselect it from
`profile-A` first, then select it for `profile-B` and submit both changes.
Reservation conflicts are reported through the background job's error toast.

An empty `rids` array clears ONLY that profile; omitted profiles remain unchanged.
A top-level empty array is rejected. There is no separate reset relay.
Reservation, the manager request, and the binding update run in one transaction:
if the manager fails or times out, old bindings and reservations remain.
Moves and swaps between requested profiles work in one request:
`[{"profile_id": "profile-A", "rids": []}, {"profile_id": "profile-B", "rids": [12]}]`.

## Sandbox Deletion

Marking a sandbox `deleting` and removing its `SandboxExclusiveKey` locks and
`SandboxReload` binding records happen in one database transaction.

Deletion waits for running connector tasks, then marks the sandbox `deleting`
before freeing its locks. Waiting connector tasks stop if the sandbox is being
deleted or already deleted. Older provisioning tasks cannot change its status
back to `success` or `failure`. Deletion is refused with `409` while a
provisioning task is creating the sandbox; see
[Deleting During Creation](SandboxProvision.md#deleting-during-creation).

## Presets Are Not Live Sandbox Configuration

**ConnectorsView manages saved credentials only. It does not manage sandboxes.**
It adds, renames, and deletes rows in `Models` and `Connectors` through
`app/connectors`, and that is all. It has no `provision_id` or `profile_id`;
`used_by` supplies names for display, not targets for sandbox updates.

Model and connector presets save credentials so users do not have to enter
them again whenever they set up or configure a sandbox.

**Creating, editing, or deleting a preset must never update any sandbox.**
For example, deleting a saved GPT-4o model does not stop a sandbox using it;
editing a saved Telegram token does not replace a running sandbox's token.

Deleting a preset leaves its existing binding references and credential
reservations intact. Clear or replace the profile's connectors, remove the
profile, or delete the sandbox to release its reservations.

SandboxView owns sandbox configuration. Confirming its model or connector
dialog sends the selected configuration through `rq_provision` to that sandbox.
The tree shows what the sandbox actually runs. The dialogs hide deleted presets
so they cannot be selected again. Keep these guards.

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
