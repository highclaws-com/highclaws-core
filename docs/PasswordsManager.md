# Password Manager

A user can connect a third-party password manager (Bitwarden or 1Password) to a sandbox agent.
The controlled `browser_vault` fill path can use saved credentials without the model seeing
the password. This guarantee does not extend to arbitrary terminal commands or API calls.

Supported today: website sign-in. Not supported: SSH (see [SSH to a Computer](#ssh-to-a-computer-not-supported)).

## Setup Flow

1. **Save the credentials.** `app/ui_console` (`ConnectorsView.vue`, the `'Passwords'` tab) collects:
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
6. **No restart.** Hermes rebuilds each profile's secrets from its `.env` on every turn, so the agent's next turn uses the new values.

The sandbox image (`app/sandbox_env_default/Dockerfile`) includes the `bw` CLI. The `op` CLI is proprietary, so each sandbox downloads it from 1Password on first use.

## Hermes Side

Hermes reads password managers through its vault backends, `agent/vault_backends/onepassword.py` and `agent/vault_backends/bitwarden.py`. Both are enabled by default under `vault:` in `config.yaml`.

- With `OP_SERVICE_ACCOUNT_TOKEN` or `BW_SESSION` present, the backend counts as unlocked and never shows a master-password prompt. The Bitwarden part of this is the fork change `398d651`.
- `agent/redact.py` masks exact `BW_SESSION` and `OP_SERVICE_ACCOUNT_TOKEN` values in text
  that passes through the redactor. This is not a global filter over every input or output.
- `app/sandbox_env_default/hermes/config.yaml` explicitly sets
  `security.redact_secrets: true`. General pattern-based redaction is also enabled by
  default in the upstream implementation. The template previously set this to `false`.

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

The password and OTP read commands print secrets to stdout. The projected item-list commands
print metadata instead. Authentication must be available to the CLI; provisioning uses
`BW_SESSION` or `OP_SERVICE_ACCOUNT_TOKEN` for non-interactive access.

## Signing In to a Website

The agent uses one tool, `browser_vault` (`tools/browser_vault_tool.py`):

1. **`action=list`** returns login handles with their site(s) and username. Passwords are never included. Only items with a website URL are listed.
2. The agent opens the login page in the shared browser and types the username with the normal browser input tools.
3. **`action=fill handle=<handle>`**:
   1. Checks that the current page origin exactly matches an origin saved on the item. Otherwise it refuses with `origin_mismatch`. There is no wildcard or parent-domain matching.
   2. Inspects the page and finds the password field.
   3. Reads the password through the backend CLI, inside Hermes rather than through the model.
    4. Adds the password to the redaction list before touching the page, so later text
       passing through the redactor replaces exact matches with `«redacted-vault-secret»`.
   5. Fills the field with an in-page script over the browser CDP connection. The script checks the origin again and refuses with `origin_changed` if the page navigated away.
   6. Returns only metadata: `{success, filled_fields, backend, kind, origin, next}`.
4. The agent clicks submit.
5. If the site asks for a verification code, **`action=enter_code`** generates the code from the item's one-time-password field and fills it the same way.

Payment cards need the user's approval before filling. Headless sessions cannot approve, so card fills are refused there.

## SSH to a Computer (Not Supported)

There is no SSH integration. `browser_vault` only fills browser pages.

The only route today is for the agent to run the CLIs in its terminal (`bw get password <item-id>`, `op read op://<vault>/<item>/password`) and pass the result to `sshpass`, which is installed in the image. This has known problems:

1. **The model may see the password.** Direct CLI retrieval does not register the returned
   password for exact-value redaction. Even with general redaction enabled, an arbitrary
   password printed as plain text may match no pattern and enter the conversation.
   Reading and using the password inside one local process, without printing it, avoids
   that particular exposure; a dedicated controlled SSH integration is still absent.
2. **The terminal never holds the tokens.** Hermes strips both from every process it starts (`OP_SERVICE_ACCOUNT_TOKEN` upstream, `BW_SESSION` by a fork patch). The sandbox's `op` and `bw` wrappers (`app/sandbox_env_default/vault-cli/`) read them from `$HERMES_HOME/.env` and pass them only to the real CLI in `/opt/vault-cli/`. Hermes's own vault backends (`vault.*.binary_path` in `hermes/config.yaml`) and the console login call the real CLIs directly. The agent can still read `~/.hermes/.env`.
3. **Skill guidance is not enforcement.** The inspected local test sandbox contains
   `credential-vault-handling`, including Bitwarden CLI guidance. Its rules and gaps are
   described below; its presence in that profile does not establish a bundled source skill.
4. **Bitwarden sessions can go stale.** `BW_SESSION` comes from a one-time unlock. If the vault locks or the session expires, nothing renews it until the user reassigns the password manager in the console. Not tested.

### Proposed Design

Mirror the browser flow: a tool that takes a handle and a target host, reads the password or key inside Hermes, and passes it to `ssh` without it entering the model context.

- **Passwords**: pass them to `sshpass` via a file descriptor or environment variable (not an argument), and add them to the redaction list.
- **Keys**: load them into an `ssh-agent` (1Password SSH Key items, Bitwarden SSH key items), so the terminal only gets the agent socket.
- **Host binding**: bind each item to its allowed hosts, the same way logins are bound to origins.

## Redaction Model

Source paths below are relative to `app/sandbox_env_default/hermes/fork/` unless stated otherwise.
There are three distinct mechanisms: exact-value masking, pattern-based masking, and
instructions telling the agent how to handle secrets. They are not interchangeable.

| Mechanism | What it knows | Effect | Main limitation |
|---|---|---|---|
| Profile `.env` exact-value masking | `BW_SESSION` and `OP_SERVICE_ACCOUNT_TOKEN` | Replaces exact occurrences with `«redacted-vault-secret»` | Does not discover secrets stored inside the vault |
| In-memory vault registry | Values explicitly passed to `register_vault_redaction_value()` | Replaces exact occurrences with `«redacted-vault-secret»` | Only registered values, in the owning process and profile |
| General redaction | Known token patterns and credential-shaped fields | Masks matching text | An arbitrary password may match nothing |
| Skill instructions | Rules read by the agent | Encourages safe command construction and reporting | Does not enforce filtering or register returned secrets |

### Password-Manager Credentials in `.env`

`agent/redact.py::_password_manager_env_values()` reads the active profile's `.env` and
caches the two supported values by file modification time. It does not scan every `.env`
entry or query the password manager for all vault contents.

The parser expects plain assignments such as `BW_SESSION=value`. It splits each line at
the first `=`, strips whitespace from the value, and compares the name literally. It is
not a full dotenv parser: quotes are not removed, and `export BW_SESSION=value` or spaces
around the variable name are not normalized. Such forms must not be assumed to provide
exact matching against the actual credential used by the CLI.

Masking the manager token protects that token in redacted text. It does not prevent a
local process from using the token to authenticate and retrieve another secret.

### Exact-Value Registry

`agent/redact.py::register_vault_redaction_value()` stores secret strings by profile home.
It also registers the form with CR/LF removed, matching text-input normalization.

- The registry is in memory, not a persisted inventory of the vault.
- It holds at most 64 registered strings per profile; older entries are evicted.
  A value and its normalized form can occupy separate entries.
- Explicit clearing and process termination remove the in-memory entries.
- Longest values are replaced first so a shorter substring does not hide a longer match.
- Registering a value after it has reached the model cannot undo that exposure.

In `redact_sensitive_text()`, exact-value masking runs **before** the general-redaction
switch is checked. It therefore remains active when `security.redact_secrets` is false,
provided the text actually passes through this function.

| Retrieval path | Automatically registers the retrieved secret? | Result |
|---|---|---|
| `browser_vault` password fill | Yes, before browser injection | Tool returns metadata rather than the password |
| `browser_vault` OTP entry | Yes, for the generated code | Does not imply registration of the underlying OTP seed |
| `browser_vault` payment fill | Yes, for the resolved payment values | Uses the controlled fill path |
| Direct `backend.resolve_password(...)` | No, not by itself | The caller must handle the secret |
| Terminal `bw get password <id>` | No | Plain output depends on other redaction rules |
| Terminal `op read ...` | No | Plain output depends on other redaction rules |
| Arbitrary HTTP/API retrieval | No general automatic registration | Depends on the particular integration and output path |

The registration for browser fills belongs to `tools/browser_vault_tool.py`, rather than
being an automatic side effect of every backend read. Not every registered value is a
vault password: `tools/mcp_tool_transport.py` also registers certain endpoint tokens.

### Pattern-Based Redaction

The current source template enables general redaction. Callers can also request
`force=True`, which applies general redaction regardless of the preference. The launch
policy is captured at import time; multiplexed profiles resolve and cache their own policy.
Changing an environment variable inside an agent shell is not a reliable way to change it.

| Input | What to expect when general redaction applies |
|---|---|
| Recognized `sk-...` or `sk_...` token | Masked if it satisfies the full pattern |
| Other recognized vendor tokens | Masked by the corresponding pattern |
| Credential-shaped assignments, JSON fields, or headers | May be masked, depending on field rules and caller mode |
| Arbitrary password alone on stdout | May remain visible if it is not registered and matches no pattern |
| Arbitrary secret merely stored in `.env` | Not automatically an exact-match secret, except the two manager tokens above |

Starting with `sk_` or `sk-` alone is insufficient. For example, the `sk_` rule requires
at least ten following ASCII letters, digits, or underscores, with matching token
boundaries. The `sk-` rule has its own body-character, length, and boundary constraints.

The representation also depends on the caller:

| Redaction mode | Representation |
|---|---|
| Exact registered value or supported manager token | `«redacted-vault-secret»` |
| General prefix match in ordinary text | Tokens shorter than 18 characters become `***`; longer ones retain the first 6 and last 4 characters |
| Prefix match with `file_read=True` | Non-reusable marker such as `«redacted:sk_…»` |
| Other credential rules | Rule-dependent; some use full masks such as `***` |

Source-code mode skips some assignment heuristics to avoid corrupting code examples.
Secret-file mode re-enables those checks. Consequently, the same secret in different
contexts need not produce identical masking. Exact-value masking remains separate from
these heuristics.

### The `security.redact_secrets` Switch

The switch only turns pattern-based redaction on or off, and only for callers that do not
pass `force=True` (`agent/redact.py::redact_sensitive_text()`). The value is read at
startup (`HERMES_REDACT_SECRETS` in the profile's `.env` takes precedence over
`config.yaml`), so changing it requires a gateway restart. An `export` in an agent shell
has no effect.

**Covered by the switch.** These are pattern-masked when it is `true` and raw when it is `false`:

| Path | Example |
|---|---|
| Hermes log files (`RedactingFormatter`, `hermes_logging.py`) | A logged error containing `sk-...` |
| Terminal tool output (`tools/terminal_tool_result.py`) | `env` or `cat .env` printing `OPENAI_API_KEY=sk-...` |
| `read_file` / `search_files` content (`tools/file_tools.py`) | Credential lines in `.env` or Hermes `config.yaml` become `«redacted-secret»` |
| `execute_code` and kernel output | `print(os.environ["GITHUB_TOKEN"])` |
| Background process output and gateway completion notices | A server that logs its API key on startup |
| Assistant replies as stored in history and `state.db` and delivered to chat | The model writes "your key is sk-..." |
| Subagent results and live progress as seen by the parent | A subagent summary quoting a token |
| Cron job script stdout/stderr before the agent reads it | A script that echoes a credential |
| Approval prompts shown in the local CLI | `curl -H 'Authorization: Bearer ...'` |
| Provider/API error summaries | A 401 body echoing the submitted key |
| `hermes config get` on credential-shaped keys | Shows `sk-o...7890`; `--raw` bypasses it |
| Plugin redaction packs | Extra patterns stop on the same paths when the switch is off |

**Not affected by the switch:**

| Case | Behavior | Example |
|---|---|---|
| Exact-value masking | Always applied wherever the redactor runs | `browser_vault` passwords, OTP codes and card values; `BW_SESSION`; `OP_SERVICE_ACCOUNT_TOKEN`; registered MCP endpoint tokens |
| Paths that leave the agent or are persisted (`force=True`) | Always pattern-masked | Cron delivery to IM, chat-platform approval and human-input prompts, memory-provider egress, compaction summaries, persisted delegation summaries, trace uploads, debug bundles, session exports, TUI/API-server previews, browser CDP and browser-use output |
| Tool-call arguments | Never redacted, even when the switch is on (`agent/chat_completion_helpers.py`, #43083) | `sshpass -p 'hunter2' ssh ...` is kept verbatim in history and `state.db` |
| Secrets that match no pattern | Not caught, whatever the setting | A plain password such as `correct-horse-42` printed on its own |
| Paths that never call the redactor | Not covered, whatever the setting | Screenshots, files the agent writes, direct API/IM sends from the terminal |

**What this means for password managers:**

- `browser_vault` fills stay protected with the switch off, because they rely on exact-value
  masking, not patterns.
- The switch matters for terminal access to the vault. `bw list items` and `bw get item`
  JSON include fields such as `"password": "..."`. Credential-shaped fields are
  pattern-masked when the switch is on and printed raw when it is off. A bare
  `bw get password <id>` or `op read ...` result is usually unprotected either way, since
  it is neither registered nor pattern-shaped.
- No setting protects a password the agent puts in a command line. Read it inside the
  command (`sshpass -e` with `SSHPASS="$(bw get password <id>)"`) instead of pasting the value.

## What the Model and User Can See

Redaction changes text at the paths that invoke it. It does not change a stored password,
remove it from process memory, or make it unusable by a local program.

```text
Password manager → raw value in local process or pipe
                 → tool-output redactor → masked result → model
                                                        → reply using masked text
```

| Location | Can the original password exist there? |
|---|---|
| Password-manager storage | Yes; redaction does not change the stored value |
| CLI process, local pipe, or receiving application | Yes; the password can be used locally |
| Text after a successful matching redaction pass | No complete original value; ordinary masks may retain some characters |
| Model receiving that redacted tool result | Receives the mask rather than the complete original |
| Chat UI displaying that same redacted result | Displays the mask rather than the complete original |
| User's independent terminal running `bw get password ...` | Can display the original; it is outside the agent-output path |
| Files, screenshots, unrelated logs, or separate API/IM sends | No universal guarantee from the text redactor |

This does not establish a global filter over every chat message, every log, or every
outbound request. A model that only received a mask cannot reconstruct the original from
that result, but this is different from proving that all chat transports filter secrets.
The text redactor does not itself redact pixels in screenshots.

For an unregistered password that matches no rule, a direct CLI read can put plaintext
into a tool result. That can reach the model provider and conversation history, and the
agent can repeat it to the user. Omitting it from the final reply does not undo exposure
in the preceding tool result. Conversely, successful redaction of one result does not
sanitize earlier copies already stored elsewhere.

## Bitwarden Lists Contain Secrets

`bw list items` returns full item JSON, not only item names and IDs. Depending on the item
type, the result can contain:

| Field or item type | Sensitive content |
|---|---|
| `login.password` | Login password |
| `login.totp` | OTP seed or configuration, not merely a temporary code |
| Secure notes | Note contents |
| Cards | Card details |
| Custom fields | Values including fields marked hidden in the UI |

`--search grafana` narrows the returned items; it does **not** remove secret fields.
Hidden in the password-manager UI does not mean omitted from CLI JSON.

### Project Metadata Before Returning Output

This pattern keeps the raw JSON inside local processes and returns selected metadata:

```bash
bw list items --search grafana | python3 -c '
import json
import sys

for item in json.load(sys.stdin):
    login = item.get("login") or {}
    print(json.dumps({
        "id": item["id"],
        "name": item.get("name"),
        "username": login.get("username"),
        "has_password": bool(login.get("password")),
    }))
'
```

```text
bw: full JSON including passwords
    → local pipe → Python: select metadata
                         → stdout: metadata only → model
```

An item ID such as `ab5abd4a-0c4b-4a08-af86-b4f9011dc95e` is a reference, not a password
or decryption key. Retrieving the secret using it still requires authenticated vault access.
Names and usernames are metadata, though they may still be private information.

This is safe with respect to keeping the password out of model-visible output only if
the command does not also print raw JSON or secrets through debugging, error handling,
stderr, or other captured output. Do not include `.fields` wholesale in a supposedly
safe projection. Metadata fields are not guaranteed harmless if someone stored a secret
in an item's name or username.

**Projection is not registration.** The pipeline does not add passwords to the redaction
registry. A later standalone `bw get password <id>` can still reveal the password.

## The Observed Credential-Handling Skill

The local test sandbox inspected during this investigation contains:

```text
/home/agent/.hermes/skills/devops/credential-vault-handling/SKILL.md
/home/agent/.hermes/skills/devops/credential-vault-handling/references/bitwarden-cli.md
```

The observed skill identifies itself as version `1.0.0`. Its name was not found in the
checked source tree. A successful `skill_view credential-vault-handling` establishes
that the runtime agent could read it, not that it is bundled in the upstream repository.

### Rules It Already States

- Use secrets without displaying them; report the outcome instead of the credential.
- Do not encode, split, or otherwise transform a secret to defeat redaction or access controls.
- Give the user a command to run in their own terminal when they need a raw value.
- Do not request the master password or a fresh session token in chat.
- Search narrowly and project Bitwarden listings to `id`, `name`, and `username`.
- Mask values when showing credential-file structure.

The metadata-only Python pipeline above follows the intent of its listing rule.

### Gaps in Its Examples

| Skill content | Gap |
|---|---|
| Standalone `bw get password`, `bw get totp`, and `bw get notes` examples | Can expose secrets in tool output before the final reply |
| Instruction to keep a secret out of the reply | Does not by itself keep it out of model context or stored tool results |
| `bw get item ...` projected to include `.fields` | Custom fields may contain passwords or API keys |
| `bw create item` and `bw edit item` examples without output filtering | Returned item JSON can echo the submitted secrets |
| General discussion of automatic redaction | Cannot guarantee masking of arbitrary, unregistered passwords |

The necessary rule is stronger than “do not repeat the password”: **read and use the
credential locally, and return only explicitly selected non-secret results to the model**.
Both stdout and stderr matter. Skills guide behavior; they do not enforce this boundary
or automatically register CLI/API results.

## Why Generic Retrieval Does Not Automatically Register Secrets

The implementation registers values at integrations that know what they represent.
The following explains the architectural tradeoff inferred from the code; it is not
a confirmed statement of upstream maintainers' reasoning.

- `bw get password` has an obvious secret result, while `bw list items` mixes metadata
  and multiple kinds of secrets.
- `op read` can read a password, a username, or another field.
- The same retrieval can happen inside Python or a direct HTTP call without a recognizable
  password-manager command in the outer shell invocation.
- Treating whole terminal outputs as secrets would mask ordinary content. Parsing every
  command and response would still miss custom scripts and transformations.
- Registration must happen before the first model-visible result, not afterward.

This is why the controlled browser fill has a stronger guarantee than general terminal
access: it resolves a known secret, registers it, uses it locally, and returns metadata.
General redaction adds protection to other paths, but it is not an exhaustive inventory
of every password the agent can access.
