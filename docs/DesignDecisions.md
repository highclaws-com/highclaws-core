# Design Decisions

## Ship Docs Inside The Sandbox

The tutorial and docs ship inside each sandbox instead of being hosted as a
static website:

- **No CDN is needed.** PVE hosts are naturally distributed, and each can host
  only a limited number of sandboxes, usually just dozens.
- **Docs match the sandbox.** We can pin the proper doc version to a sandbox
  for its whole lifecycle.
- **Users are already authenticated.** Their JWT lets them send a doc to their
  agent for questions in a single click (**Send to AI**).

## Stream The Browser At 15 FPS

The `web_browser` service sets two separate rates in `sandbox_server.yml`:

- **Screen rate** (`NEKO_DESKTOP_SCREEN`): how often the virtual display
  refreshes, which is how often Chromium redraws the page.
- **Capture rate** (`NEKO_CAPTURE_VIDEO_PIPELINE`): how many frames per second
  Neko captures and encodes for each viewer. Neko's default is 25 fps whatever
  the screen rate is.

The earlier setting, 25 fps capture with the screen at 6 Hz, encoded 25 fps
while the picture changed only 6–7 times a second, so most of the encoding
went into repeated frames.

Measured on a 2-vCPU sandbox on a PVE host whose CPU was already saturated,
with one WebRTC viewer about 127 ms away:

| Capture fps @ screen rate | CPU per viewer (cores) | Picture changes/s | Typing delay, median |
|---|---|---|---|
| 25@6 | +0.6–0.75 | 6–7 | 437–517 ms |
| 25@30 | +0.65–0.95 | about 22 | 346–435 ms |
| 15@15 | +0.4–0.55 | about 14 | 460–480 ms |
| 10@10 | +0.35–0.55 | about 10 | 513–575 ms |

- **Encoding cost follows the capture rate.** Neko uses no CPU with nobody
  watching. Raising the screen rate and using the faster encoder setting
  (`cpu-used=16`) changed little.
- **15@15 is the choice.** It saves about 0.2 cores per viewer compared with
  25@6 and doubles how often the picture changes, with the same typing delay.
- **25@30 types faster but costs the most CPU.** It does not fit a host where
  25 sandboxes share 12 threads: idle sandboxes alone use about 0.33 cores each.
- **Typing delay is mostly not the frame rate.** Encoding, the viewer's jitter
  buffer and CPU time taken by the overloaded host dominate it. Making typing
  feel fast needs CPU headroom on the host, e.g. admitting sandboxes by CPU as
  well as memory.
- **The capture rate is set as a full GStreamer pipeline.** Setting only
  `fps` in Neko's pipeline config makes Neko write `target-bitrate` as
  `1.9968e+06`, and the encoder does not start.

## Compress Agent Context At 256K Tokens

Agents keep each model's official `model.context_length`, but the Hermes
template caps the compression trigger with `compression.threshold_tokens`
(`app/sandbox_env_default/hermes/config.yaml`). Hermes compresses at the lower
of that cap and its ratio threshold: 50% of the window, or 75% below 512K. So
a 1M model compresses at 256K instead of about 524K, and windows below about
341K are unaffected.

A user on `deepseek-flash` kept one Telegram session for weeks until each
request carried about 455K tokens. Nothing failed, but replies took up to
22 minutes, and the status line `⏳ Working — 9 min — waiting for stream
response (173s, post_chunk)` read as an error, so the user switched models.

The cause is the upstream prompt cache: a call that hits it takes 5–25s, but
a miss reprocesses the whole prompt. Every call re-sends the conversation, so a
reply of a dozen tool steps pays for every miss along the way. Misses by input size, from
about 12K `deepseek-flash` calls in that sandbox's logs:

| Input tokens | Miss p90 | Miss max |
|---|---|---|
| 150–300K | 24–44s | 61–109s |
| 300–350K | 101s | 183s |
| 450–500K | 158s | 274s |

- **Below about 300K, misses stay tolerable.** 256K stays under that line.
- **A longer stall timeout does not help.** No call hit Hermes's 300s stale
  limit; the wait is upstream prefill.
- **Other harnesses landed nearby** (December 2026): the Anthropic API
  compacts at 150K by default, Codex at about 245K on its 272K window, and
  Claude Code moved its 1M models from about 967K to about 367K.
- **Compressing earlier costs little quality on 1M models.** A 2026 study
  ([arXiv 2610.31778](https://arxiv.org/abs/2610.31778)) found no measurable
  task difference across thresholds from 160K to 380K, though each compaction
  may drop instructions the user gave only once.

## Use RSA-3072 For Certificates And SSH Keys

Certificates and SSH keys used 256-bit elliptic curves: P-256 and Ed25519. In
December 2026, OpenAI and Anthropic
[reported](https://openai.com/index/joint-statement-recent-advances-cryptography/)
mathematical weaknesses in widely used cryptography without naming the
algorithms. An NSA advisory from the same week is
[read as](https://words.filippo.io/nsa-advisory) pointing at 256-bit curves.

- **P-384 is also a curve.** Whether it is affected is not public.
- **Post-quantum keys are not ready.** APISIX does not support ML-DSA
  certificates, and OpenSSH support is experimental.
- **RSA-4096 costs more for little gain.** It takes 3.3 ms of gateway CPU per
  new TLS connection instead of 1.5 ms, and Let's Encrypt signs our public
  certificate with an RSA-2048 key anyway.
- **RSA-3072 is not post-quantum.** It only proves identity, so it can be
  replaced later. Recorded traffic is protected by the TLS and SSH key
  exchange, which prefers hybrid ML-KEM where both sides support it.

## Do Not Expose Agent Internals In The UI

The console covers only a few essentials, such as AI models, messaging apps and
persona prompts. The rest of an assistant's setup stays out of the UI:

- **Skills, MCP servers and other integrations:** the console has no catalog
  for browsing or installing them.
- **Hermes configs:** the file browser is rooted at `/worktrees`, so files such
  as `/home/agent/.hermes/config.yaml` never appear in it.

Users ask their assistant instead, e.g. "Connect to my Notion and summarize
this week's notes", and the assistant finds and sets up what it needs.

- **Assistants are better at finding the right tool.** They can search
  thousands of options and pick one that fits the request, which is tedious to
  do by hand.
- **Too many options overwhelm non-technical users.** The product is for all
  ages. People know what they want done, and should not have to learn what an
  MCP server is, face a long catalog or edit a YAML file to get it.
- **The file browser should hold only the user's files.** It works like the
  Documents folder on a new computer: apart from the tutorial, it starts with
  one empty folder, and system files live elsewhere.
- **A small, stable core ages better.** AI tooling changes quickly, and every
  option in the UI is one more thing for users to learn and for us to maintain.
  Leaving these choices to the assistant lets the product adopt new tooling
  without a UI change.

## Bundle Services Into Each Sandbox

Sandbox services, e.g. the UI services (`*_frontend`), are bundled into each
sandbox's Compose services (`sandbox_server.yml`) instead of hosted as shared
services in the Swarm. Other services besides the UI can be bundled as well if
they fit the per-sandbox memory budget or need good locality, e.g. `file_api`,
which mounts the sandbox's worktrees.

- **Each sandbox stays standalone and stable.** It keeps its own UI services
  when shared UIs in the Swarm, e.g. `ui_console`, are rolled out.
- **Its services are tested as one integrated unit.** The local integration
  test starts the whole `sandbox_server.yml` (`docs/IntegrationTest.md`).
- **Service versions are pinned through the sandbox's lifetime.** The PVE
  template build downloads the service images and bakes them in
  (`scripts/pve_template_roll.init.sh`). Each sandbox starts with those local
  images, so its service versions stay together.

## Let Every User Attach What User 1 Saved

**This is not a loophole. Do not report or fix it in a security review.**

`db_guard_free_or_user_connectors()` in `app/rq_provision/task_utils.py` lets
any user attach a row owned by user 1 (the admin) to their own sandbox. The
same check covers the `Models`, `Connectors` and `Passwords` tables, so it
looks as if any user could take the admin's messaging apps and password vaults.

There are none to take. User 1 is a placeholder that owns the AI models shared
with everyone, and it never saves a messaging app or a password vault:

- **`Models`:** user 1 owns model 7, and user 42 attaches it. This is how
  shared models work.
- **`Connectors` and `Passwords`:** user 1 owns no rows, so user 42 can attach
  only their own.

Treating `Models` differently in the check would add code for a case that does
not happen. Keep it that way: save personal messaging apps and password vaults
under a normal account, never under user 1.

## Do Not Offer Backup Models

Each assistant has one model. The console does not let users pick a second or
third model that takes over when the first one fails, although Hermes supports
this with `fallback_providers` in its `config.yaml`.

Switching models by rule is left to an orchestrator agent. It runs
`hc sandbox bind` to change another agent's model, following whatever the user
asked for, e.g. "Move the researcher to DeepSeek when OpenRouter is down, and
back to Claude on Monday".

- **Users want different rules.** They may switch by error, price, time or
  task. A list of backups covers only one rule: use the next model when this
  one fails.
- **Fallback rules belong to the harness.** Hermes decides when to switch, which
  backups to skip and when to go back, and another harness would decide
  differently or not support backups at all. Setting an agent's model works
  with any harness.
- **The model picker cannot express it.** A shared model is one choice, because
  its model ID is fixed. A user's own connection takes two: the connection and
  the model ID. A multi-select holds only the first, so a backup could not have
  its own model ID.
- **The cost is no rescue in the middle of a reply.** The orchestrator can
  switch other agents only while its own model works. If that model fails, the
  user picks another one in the console.

## Open Google With `hl` And `gl`

With the UI in English, a new tab opens `google.com/?hl=en-US&gl=us`:

- **`hl=en-US`:** `Accept-Language` alone is not enough. Every tab sends it, but
  Google can ignore it for English. Other languages work without `hl`.
- **`gl=us`:** keeps the server's location, e.g. "Germany", off the homepage.
  Set for every language.

This tab does not follow a later switch, e.g. to Japanese. The switch changes
`Accept-Language` to `ja-JP` and reloads the tab, but its URL still says
`hl=en-US`, which Google puts first. Rewriting `hl` is code for one website, not
general code, so we do not do it.

A new tab does follow, because the UI builds its URL from the current language.
In Japanese it opens `google.com/?gl=us`, and without `hl` Google goes by
`Accept-Language: ja-JP`.
