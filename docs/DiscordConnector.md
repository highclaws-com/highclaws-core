# Discord Connector

This document describes the Discord connector fields and the default access
policy applied to Discord messages.

## Connector Fields

| Field | Hermes environment variable | Required | Description |
|---|---|---:|---|
| `allow_all_users` | `DISCORD_ALLOW_ALL_USERS` | No | Allows every Discord user who can reach the Bot. Enabled by default. |
| `bot_token` | `DISCORD_BOT_TOKEN` | Yes | Bot token from the Discord Developer Portal. |
| `allowed_users` | `DISCORD_ALLOWED_USERS` | No | Comma-separated Discord user IDs that may use the Bot. |
| `allowed_roles` | `DISCORD_ALLOWED_ROLES` | No | Comma-separated Discord role IDs. Members with any listed role may use the Bot in that server. |
| `allowed_channels` | `DISCORD_ALLOWED_CHANNELS` | No | Comma-separated channel IDs whose members may use the Bot in those channels. |
| `home_channel` | `DISCORD_HOME_CHANNEL` | No | Channel ID used for scheduled results, notifications, and other home-channel deliveries. |
| `home_channel_name` | `DISCORD_HOME_CHANNEL_NAME` | No | Display name for the home channel. Defaults to `Home`. |

Discord IDs are numeric. Multiple IDs must be separated with commas and no
spaces, for example:

```text
123456789012345678,987654321098765432
```

Only `bot_token` is required to connect Hermes to Discord.

## Access Policy

Connector profiles always receive:

```text
GATEWAY_ALLOW_ALL_USERS=false
```

This keeps the profile-wide allow-all gate closed. The Connector checkbox
controls only Discord through `DISCORD_ALLOW_ALL_USERS`.

The checkbox is enabled by default. Uncheck it to restrict access with
`allowed_users` or `allowed_roles`. User and role allowlists are combined with
OR semantics: a listed user or a member with any listed role is authorized.

While the checkbox is enabled, the UI disables `allowed_users` and
`allowed_roles` and clears their values at the moment the checkbox is checked,
so a stale allowlist is never submitted. That matters because a nonempty
Discord user or role allowlist takes precedence over allow-all in Hermes and
would silently narrow access. `allowed_channels` remains independently
editable.

For configurations supplied outside this UI, a nonempty `allowed_users` or
`allowed_roles` list still restricts users even when the checkbox is enabled.
A nonempty `allowed_channels` list restricts server messages to those channels
regardless of the checkbox.

| Configuration | Server message behavior |
|---|---|
| `allow_all_users=true`, user and role allowlists empty | Users can invoke the Bot in accessible channels, subject to `allowed_channels` if configured. |
| `allowed_users` is set | Listed users pass the adapter's user check; configured channel restrictions also apply. |
| `allowed_roles` is set | Members with any listed role pass the adapter's role check in that server; configured channel restrictions also apply. |
| `allow_all_users=false`, user and role allowlists empty, current channel is in `allowed_channels` | Members of that channel can invoke the Bot there. |
| `allow_all_users=false`, all access lists empty, no other Hermes authorization grant | Server messages are denied. |

## Role And Channel Control

Discord Server roles and Channel Permissions determine who can see and send
messages in each channel, and which Bot can receive them. Each Bot's Agent
profile selects its model.

For example:

| Agent | Connector access | Discord permissions |
|---|---|---|
| Guest Agent | `allow_all_users=true` | Guest Bot can access only `guest-test`; `@everyone` can access the channel. |
| Pro Agent | `allow_all_users=true` | Pro Bot can access only `pro-test`; only the Pro Role can access the channel. |

Leave `allowed_users` and `allowed_roles` empty for both Agents. Optionally set
`allowed_channels` to the corresponding channel ID to restrict where each Bot
responds.

Keeping `discord.require_mention: true` is also recommended so ordinary channel
conversation does not invoke the Agent.

## Direct Messages

Discord DMs are exclusively for pairing, never for Agent conversations or
model-token consumption. The default sandbox enables `discord_dm_pairing_only`:
at `pre_gateway_dispatch`, it skips DMs from authorized users and lets
unauthorized DMs proceed to the gateway's unauthorized-message handling.
Pairing codes do not require a model call.

| Scenario | Current behavior |
|---|---|
| Unknown user sends a DM that reaches the gateway | Eligible for a pairing code under the gateway's DM policy; no Agent invocation. |
| Paired or allowlisted user sends a DM | Skipped; no Agent invocation. |
| `allow_all_users=true` and any user sends a DM | Already authorized, so skipped; no pairing needed and no Agent invocation. |
| Authorized user sends a server message | Processed normally. |

Pairing remains an authorization option when allow-all is disabled. A Discord
Server role alone does not constitute Hermes pairing approval.

The plugin also registers a native Discord DM listener through
`register_platform_handler`. For unauthorized DMs rejected by the adapter, it
calls the gateway's existing pairing handler directly, under the message's
profile scope. This reuses Hermes pairing storage, expiry, and rate limits
without sending the message to the Agent. DMs admitted by the adapter retain
their normal gateway handling. Upstream Hermes is unchanged.

To request pairing, disable `allow_all_users`, leave `allowed_users` empty,
and DM the Bot. Give the returned code to the owner, who approves it with
`hermes -p <profile-id> pairing approve discord <code>`. After approval, use
the Agent in server channels; DMs still cannot invoke the Agent. Explicit
allowlists or an unauthorized-DM policy other than `pair` can suppress codes.

The plugin is enabled in the default profile by
`app/sandbox_env_default/hermes/config.yaml`. `_provision_profile()` in
`app/sandbox_mgr/agents.py` copies that configuration and its plugins into new
Agent profiles. The plugin must be enabled in the profile receiving the DM
to enforce pairing-only DMs without Agent execution.

## Common Configurations

### Open Guest Agent

```json
{
  "allow_all_users": "true",
  "bot_token": "<discord-bot-token>"
}
```

Use Discord Channel Permissions to make the Bot available only in the intended
guest channel.

### Pro Agent With Discord Server Role Permissions

```json
{
  "allow_all_users": "true",
  "bot_token": "<discord-bot-token>",
  "allowed_channels": "123456789012345678"
}
```

Here `123456789012345678` is the `pro-test` channel ID. In Discord Server
settings, grant access to that channel only to the Pro Role and the Pro Bot.

### Fixed User Allowlist

```json
{
  "allow_all_users": "false",
  "bot_token": "<discord-bot-token>",
  "allowed_users": "123456789012345678,987654321098765432"
}
```

## Implementation References

- Connector field schema: `app/ui_console/src/ConnectorsView.vue`
- Connector credential validation: `app/connectors/adaptors.py`
- Connector-to-Hermes environment mapping: `app/sandbox_mgr/file_config.py`
- Discord DM policy:
  `app/sandbox_env_default/hermes/plugins/discord_dm_pairing_only/__init__.py`
- Discord authorization:
  `app/sandbox_env_default/hermes/fork/plugins/platforms/discord/adapter.py`
