# Production Service Maintenance

- "Put on maintenance" or "put a maintenance notice on" means the full
  maintenance page, `MODE = 'maintenance'` in
  `app/ui_notice/notice.config.js`. Use `MODE = 'notice'` (toast only) only
  when the user announces future maintenance, e.g. "we will do maintenance in
  3 days, put a notice on first".
- Never touch `master` for this: commit and push only on `deploy`.
- To turn maintenance off, drop the maintenance commit from `deploy` (move
  `deploy` back to its parent with a force push) instead of adding an "off"
  commit.

# Working Preferences

- Other agents may be working on different tasks in this same tree and its
  submodules. Never touch changes you did not make: do not run
  `git reset --hard`, `git checkout -- .`, `git restore`, `git clean`,
  `git stash`, or any other command that discards or moves local changes.
- This project is designed to be easy to maintain: prioritize simplicity over optimization or defensive complexity.
- Do not defensively catch unlikely failures; let them surface early and clearly.
- Prefer failing fast, showing the error, and letting the user retry over adding
  automatic recovery code. Keep the patch small while preserving required behavior.
- When explaining, use concrete step-by-step examples with specific file paths and names; never use abstract descriptions.
- Correctness comes before simplicity. Prefer the simplest solution only among solutions that are fully correct.
- Assume there are no existing users and nothing running: no database, no
  deployed container, no already-created copy of a template file (e.g. a
  config copied into each agent profile). Change only the source: code,
  templates, and images. Do not add backward compatibility or migration
  code, do not write scripts that patch existing instances, and do not test
  or discuss how existing instances would pick up a change. Prioritize the
  cleanest correct design.
- Never create a commit without the user's explicit approval and without first satisfying every condition the user specified for that commit.
- For readable duration labels across top-level code and submodules, prefer
  Day.js `duration(value, unit).humanize()` over custom Intl formatting.
  Accept its rounding and locale wording.
- Never write the project name in code, including comments, docstrings, and identifiers; use concrete functional descriptions instead.
- Keep branding separate from implementation. Renaming the project must not require edits throughout the codebase; centralize necessary user-facing branding.
- For mutually exclusive branches, prefer explicit `if`/`else`; do not use an
  early `return` merely to avoid the `else`.
- Avoid long lines; format complex code, queries, and commands across readable lines.
- Never use sub-agents.
- Prefer the smallest, cleanest correct solution.
- After every change, check references and remove everything that the change makes unused or obsolete.
- Proactively recommend cleaner solutions, even when they require adjusting
  the stated requirements. If following an instruction would introduce
  unnecessary complexity or poor code, explain the tradeoff and propose
  the better alternative before implementing. Do not silently override
  the requirement or blindly implement it.
- Do not add complexity when it can be avoided.
- Avoid giving one thing a second name. Unless a new name is required,
  every assignment, argument, copy, or install keeps the existing name:
  no alias variable, no renamed file or command, no added or stripped
  extension.
  - Bad: `baz = bar`. Good: use `bar` directly.
  - Bad: `sandbox_files = read_hermes_configs()`.
    Good: `configs = read_hermes_configs()`.
  - Bad: `COPY overwrite-agent-init.sh /usr/local/bin/overwrite-agent-init`.
    Good: `COPY overwrite-agent-init.sh /usr/local/bin/overwrite-agent-init.sh`.
- State each fact in one place only. Do not copy what the source already says
  (versions, installed packages, file lists, what a script does) into docs,
  comments, or other files; point to the owning file instead. Every copy is
  one more place to find and fix on the next change.
- Fix the direct cause in its owning layer with the smallest clean change; broaden the change only when it simplifies architecture and reduces total complexity, never to add workarounds or fallbacks.

- Do not modify or remove existing comments or logging statements without a strong reason discussed with the user; silently deleting either is a violation.
- Write comments that directly state what a variable or block records and its scope; do not make readers infer the meaning from implementation details.
- In comments, prefer concrete before-and-after examples such as
  `/folder/item` -> `/folder/` over abstract descriptions of behavior.
- In comments and docs, do not number headings or sections, and never refer
  to a step or section by number (e.g. "see step 4", "Section 3"); refer to
  it by name. Numbers break whenever steps are inserted.
- Before editing, identify the canonical data model and remove obsolete abstractions instead of adapting them.
- Do not expand a focused fix into API, schema, or frontend changes without explicit approval.
- Prefer reading authoritative data directly; do not add derived metadata or compatibility layers without a concrete need.
- After a design correction, reassess from first principles instead of incrementally patching the previous approach.
- Backend should generally accept the input it receives. It may add special handling for errors or inputs that could make the backend insecure; other correctness enforcement belongs at the UI.
- Local tests should mimic production. Keep any divergence minimal, so the
  test-only code cannot add bugs of its own.
- Keep implementations concise.
- Stay focused on one issue at a time.
- Answer exactly what was asked, in concise and non-verbose language:
  - Report only the outcome of the task you were given. Leave out side
    findings, explanations, and next steps unless the user asks.
  - Never mention git or rollout state: what is staged, unstaged,
    uncommitted, or unpushed; submodule pointers; changes made by others;
    or whether to rebuild images, recreate containers, or restart services.
    When the user asks for a commit, report only the commit you made.
  - In assessments, state only problems and required changes. Do not list
    what is already correct unless explicitly asked.
