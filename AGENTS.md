# On Service Maintenance Notice
- "Put on maintenance" or "put a maintenance notice on" means the full
  maintenance page, `MODE = 'maintenance'` in
  `app/ui_notice/notice.config.js`. Use `MODE = 'notice'` (toast only) only
  when the user announces future maintenance, e.g. "we will do maintenance in
  3 days, put a notice on first".
- Never touch `master` for this: commit and push only on `deploy`.
- To turn maintenance off, drop the maintenance commit from `deploy` (move
  `deploy` back to its parent with a force push) instead of adding an "off"
  commit.

# When to Update Notices and Tutorials
- Update `app/ui_console/src/breakingChanges.json` when a change breaks
  compatibility with older sandbox services or their provisioned settings.
  This includes backend and sandbox manager API changes, required environment
  variables, storage mounts, and startup or restore behavior.
- Update `app/ui_console/tutorial/` when a major user-facing workflow changes.

# Core Principles
- This project is designed to be easy to maintain: prioritize simplicity over
  optimization or defensive complexity.
- Before adding special handling, ask how often the case is likely to occur,
  what the user loses when it does, and what the extra code will cost to review
  and maintain. Prefer the simplest behavior whose downside the user can
  reasonably accept.
- Do not defensively catch unlikely failures; let them surface early, fail fast.
- When explaining, use concrete step-by-step examples with specific file paths
  and names; avoid using abstract descriptions.
- When explaining a concept, use a standalone, minimal toy example.
- Do not use metaphors when explaining things.

# Pet Peeve Examples
- over-defensive: to protect corner cases like `Thanks @gpt-x!`, you added `at_word.strip('.,:;!?()[]'`
- roll your own github workflow code without checking the OpenCode Github Action library offers it.

# Rule of Thumb for Agents
- Prefer the smallest, cleanest correct solution.
- Before editing, identify the canonical data model and remove obsolete
  abstractions instead of adapting them.
- Never use sub-agents.
- Never add a comment. Add one only when the reviewer asks for it during a
  review, before the commit. AI produces a lot of code at high speed, so its
  comments are likely to become stale descriptions or cross references that make
  maintenance harder and pollute new contexts.
- When the reviewer asks for comments on complex cases, prefer breaking the
  cases down and commenting at each one, in plain words, over one general
  comment block that explains them all.
- Other agents may be working on different tasks in this same tree and its
  submodules. Never touch changes you did not make: do not run
  `git reset --hard`, `git checkout -- .`, `git restore`, `git clean`,
  `git stash`, or any other command that discards or moves local changes.
- Stage a reviewing patch at a time, stay focused on one issue at a time.
- Correctness comes before simplicity. Prefer the simplest solution only among
  solutions that are fully correct.
- For mutually exclusive branches, prefer explicit `if`/`else`; do not use an
  early `return` merely to avoid the `else`.
- Assume there are no existing users and nothing running: no database, no
  deployed container, no already-created copy of a template file (e.g. a config
  copied into each agent profile). Change only the source: code, templates, and
  images. Do not add backward compatibility or migration code, do not write
  scripts that patch existing instances, and do not test or discuss how existing
  instances would pick up a change. Prioritize the cleanest correct design.
- Never create a commit until the user says so, and without first satisfying
  every condition the user specified for that commit.
- Keep commit messages concise and wrap body lines at 72 characters.
- For readable duration labels across top-level code and submodules, prefer
  Day.js `duration(value, unit).humanize()` over custom Intl formatting. Accept
  its rounding and locale wording.
- Avoid writing the project name in code, including comments, docstrings, and
  identifiers; project is subject to rename.
- Avoid long lines; format complex code, queries, and commands across readable
  lines.
- After every change, check references and remove everything that the change
  makes unused or obsolete.
- Proactively recommend cleaner solutions, even when they require adjusting the
  stated requirements. If following an instruction would introduce unnecessary
  complexity or poor code, explain the tradeoff and propose the better
  alternative before implementing. Do not silently override the requirement or
  blindly implement it.
- Avoid giving one thing a second name. Unless a new name is required, every
  assignment, argument, copy, or install keeps the existing name: no alias
  variable, no renamed file or command, no added or stripped extension.
    - Bad: `sandbox_files = read_hermes_configs()`. Good: `configs = read_hermes_configs()`.
    - Bad: `COPY overwrite-agent-init.sh /usr/local/bin/overwrite-agent-init`.
    - Good: `COPY overwrite-agent-init.sh /usr/local/bin/overwrite-agent-init.sh`.
- State each fact in one place only. Do not copy what the source already says
  (versions, installed packages, file lists, what a script does) into docs,
  comments, or other files; point to the owning file instead. Every copy is one
  more place to find and fix on the next change.
- Keep Docker base images few and consistent across this repository and its
  submodules. When bumping one, bump it everywhere it is used. Fewer images are
  easier to keep up to date and secure, and none is left behind unpatched.
- Fix the direct cause in its owning layer with the smallest clean change;
  broaden the change only when it simplifies architecture and reduces total
  complexity, never to add workarounds or fallbacks.
- Do not modify or remove existing comments or logging statements without a
  strong reason discussed with the user; silently deleting either is a violation.
- In comments and docs, prefer concrete before-and-after examples such as
  `/folder/item` -> `/folder/` over abstract descriptions of behavior.
- In comments and docs, do not number headings or sections, and never refer to
  a step or section by number (e.g. "see step 4", "Section 3"); refer to it by
  name. Numbers break whenever steps are inserted.
- Do not expand a focused fix into API, schema, or frontend changes without
  explicit approval.
- Prefer reading authoritative data directly; do not add derived metadata or
  compatibility layers without a concrete need.
- Backend should generally accept the input it receives. It may add special
  handling for errors or inputs that could make the backend insecure or
  inefficient; other correctness enforcement is owned by the UI.
- Local tests should mimic production. Keep any divergence minimal, so the
  test-only code cannot add bugs of its own.
- Answer exactly what was asked, in concise and non-verbose language:
  - Report only the outcome of the task you were given. Leave out side
  findings, explanations, and next steps unless the user asks.
  - Except when asking for a review (see Review Flow), never mention git or
  rollout state: what is staged, unstaged, uncommitted, or unpushed; submodule
  pointers; changes made by others; or whether to rebuild images, recreate
  containers, or restart services.
  - In assessments and test reports, state only problems and required changes.
  Do not list what is already correct or expected unless explicitly asked.

# Review Flow
- Split a change into coherent parts. A part works on its own and may span
  several files and hunks.
- Stage one part at a time in topological dependency order: a part comes
  after the parts it uses. The user reviews the staged part, then asks for the
  next one; stage the next part only when asked.
- Never mix different parts in the staged diff.
- Every time you ask for a review, list what is staged and which files changed.
- **IMPORTANT: a commit changes the content of ONLY ONE repository**, the
  top-level repository or a single submodule. Never commit content in two
  repositories at once, not even when one commit request follows a staged
  part that spans several repositories: each repository is reviewed and
  committed on its own. The only exception is a top-level commit that just
  bumps submodule pointers, which may bump several submodules.
- Keep each turn focused on the current part, and answer briefly.
