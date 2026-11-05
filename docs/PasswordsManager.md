# Password Manager

A user can connect a third-party password manager (Bitwarden or 1Password) to a sandbox agent. The agent can then use saved credentials to sign in to websites without the model ever seeing the password.

Supported today: website sign-in. Not supported: SSH (see [SSH to a Computer](#ssh-to-a-computer-not-supported)).

## Setup Flow

1. **Save the credentials.** `app/ui_console` (`ConnectorsView.vue`, **Passwords** tab) collects:
   - **1Password**: a service account token (`ops_...`). Grant the service account only the vaults the agent should use.
   - **Bitwarden**: API key `client_id` (`user.<uuid>`), `client_secret`, `master_password`, and an optional `server_url` (self-hosted or EU).
2. **Store them.** `app/connectors` validates the fields (`adaptors.password_keys`) and stores them in the `Passwords` table. The UI only ever gets a truncated copy of a secret back.
3. **Assign to an agent.** `app/ui_console` calls `PUT /api/v1/sandbox/passwords/{provision_id}` on `app/rq_provision`.
   - At most one manager of each kind per agent, because `.env` holds one token per kind (`error_code_reload_duplicate_password_provider`).
   - Unlike IM bot tokens, one password manager can be shared by several sandboxes.
4. **Forward to the sandbox.** An `rq_provision` job calls `app/sandbox_mgr` `PUT /api/v1/reload/passwords`.
5. **Write the agent's `.env`.** `app/sandbox_mgr` (`file_config.update_password_managers`):
   - **1Password**: writes `OP_SERVICE_ACCOUNT_TOKEN`.
   - **Bitwarden**: runs `bw login --apikey` and `bw unlock` inside the sandbox as the `agent` user (`docker_utils.bitwarden_session`), passing secrets as environment variables, never as arguments. Writes only the resulting `BW_SESSION` and `BITWARDENCLI_APPDATA_DIR`. The master password is not stored in the sandbox; it stays in the connectors database.
6. **Restart.** `app/sandbox_mgr` restarts the Hermes gateway program (not the container) so the agent picks up the new values.

The sandbox image (`app/sandbox_env_default/Dockerfile`) includes the `bw` and `op` CLIs.

## Hermes Side

Hermes reads password managers through its vault backends, `agent/vault_backends/onepassword.py` and `agent/vault_backends/bitwarden.py`. Both are enabled by default under `vault:` in `config.yaml`.

- With `OP_SERVICE_ACCOUNT_TOKEN` or `BW_SESSION` present, the backend counts as unlocked and never shows a master-password prompt. The Bitwarden part of this is the fork change `398d651`.
- `agent/redact.py` hides the `BW_SESSION` and `OP_SERVICE_ACCOUNT_TOKEN` values from everything sent to the model.

### Item IDs and Handles

Every saved item has an ID assigned by the password manager. Hermes shows it to the agent as a **handle**: the ID with a prefix naming the backend.

| Manager   | Handle             | Item ID format | Password read                                             | 2FA code read                    |
|-----------|--------------------|----------------|-----------------------------------------------------------|----------------------------------|
| Bitwarden | `bw:<item-id>`     | UUID, e.g. `2f0c5e7a-1b3d-4c9e-9a8f-0d6b7e4c1a23` | `bw get password <item-id>`                               | `bw get totp <item-id>`          |
| 1Password | `op:<item-id>`     | 26-character ID | `op item get <item-id> --vault <vault-id> --fields label=password --reveal` | `op item get <item-id> --vault <vault-id> --otp` |

Hermes removes the prefix and runs the command in the table. 1Password service accounts must name the vault, so Hermes takes the vault ID from the item list.

To find an ID by hand:

```bash
bw list items --search github | jq '.[] | {id, name, user: .login.username}'
op item list --categories Login --format json | jq '.[] | {id, title, vault: .vault.id}'
```

`bw get password` also accepts a search term (e.g. `github.com`), but fails with "More than one result was found" if several items match. Use the ID in anything automated.

All of these commands need `BW_SESSION` or `OP_SERVICE_ACCOUNT_TOKEN` set, and they print the secret to the terminal.

## Signing In to a Website

The agent uses one tool, `browser_vault` (`tools/browser_vault_tool.py`):

1. **`action=list`** returns login handles with their site(s) and username. Passwords are never included. Only items with a website URL are listed.
2. The agent opens the login page in the shared browser and types the username with the normal browser input tools.
3. **`action=fill handle=<handle>`**:
   1. Checks that the current page origin exactly matches an origin saved on the item. Otherwise it refuses with `origin_mismatch`. There is no wildcard or parent-domain matching.
   2. Inspects the page and finds the password field.
   3. Reads the password through the backend CLI, inside Hermes rather than through the model.
   4. Adds the password to the redaction list before touching the page, so any later tool output containing it shows `«redacted-vault-secret»`.
   5. Fills the field with an in-page script over the browser CDP connection. The script checks the origin again and refuses with `origin_changed` if the page navigated away.
   6. Returns only metadata: `{success, filled_fields, backend, kind, origin, next}`.
4. The agent clicks submit.
5. If the site asks for a verification code, **`action=enter_code`** generates the code from the item's one-time-password field and fills it the same way.

Payment cards need the user's approval before filling. Headless sessions cannot approve, so card fills are refused there.

## SSH to a Computer (Not Supported)

There is no SSH integration. `browser_vault` only fills browser pages.

The only route today is for the agent to run the CLIs in its terminal (`bw get password <item-id>`, `op read op://<vault>/<item>/password`) and pass the result to `sshpass`, which is installed in the image. This has known problems:

1. **The model sees the password.** General secret redaction is turned off in the fork, so a password printed in the terminal goes into the conversation and logs. Only browser-filled values and the two session tokens are redacted.
2. **The terminal may not have the tokens.** Neither variable is on Hermes's credential blocklist, so the default profile's terminal probably inherits them. Named profiles load `.env` without putting it into the process environment, and their terminals only receive explicitly allowed (passthrough) variables; neither token is on that list. The agent could still read `~/.hermes/.env` directly. Not tested.
3. **Nothing tells the agent how.** Hermes has an optional `1password` skill, but nothing installs it in the sandbox. There is no Bitwarden equivalent, and the sandbox `AGENTS.md` doesn't mention password managers.
4. **Bitwarden sessions can go stale.** `BW_SESSION` comes from a one-time unlock. If the vault locks or the session expires, nothing renews it until the user reassigns the password manager in the console. Not tested.

### Proposed Design

Mirror the browser flow: a tool that takes a handle and a target host, reads the password or key inside Hermes, and passes it to `ssh` without it entering the model context.

- **Passwords**: pass them to `sshpass` via a file descriptor or environment variable (not an argument), and add them to the redaction list.
- **Keys**: load them into an `ssh-agent` (1Password SSH Key items, Bitwarden SSH key items), so the terminal only gets the agent socket.
- **Host binding**: bind each item to its allowed hosts, the same way logins are bound to origins.
