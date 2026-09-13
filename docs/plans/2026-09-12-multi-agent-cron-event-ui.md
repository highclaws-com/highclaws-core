# Hermes Multiplex Upgrade Plan

> **Scope:** One patch: upgrade Hermes, preserve existing HighClaws behavior, enable official multiplex, and make Scheduled UI manage all profiles.

**Selected Hermes SHA:** `205645ee424163c7b6cfc032c331c3557797497b`

## Required behavior

- Preserve all Chat Completions requests sending dynamic `x-opencode-session`.
- Preserve proxied Codex main and auxiliary headers.
- Preserve per-job `delete_after` / `delete_at` semantics.
- Preserve the existing `job:end` hook event and context.
- Preserve the API `conversation` → SessionDB fallback used by current clients.
- Do not restore obsolete dependency pins.

## Multiplex runtime

- Enable `gateway.multiplex_profiles: true`.
- Run one default `hermes gateway run` process.
- Remove the old `crew-agents` Supervisor launcher.
- Provision named profiles with the existing notification hook, `cron_capture` plugin, and the shared internal API Server key.
- Do not address persistence in this patch.

## Multi-profile Scheduled UI

- Discover profiles through `sandbox_mgr /api/v1/agents`.
- Relay default cron API through `/api/jobs`.
- Relay named profile cron API through `/p/<profile>/api/jobs`.
- Identify jobs by `(profile, job_id)`.
- Store Event UI state by `(profile, target_type, target_id)`.
- Add producer `profile` to existing `job:end` and `job:thinking` envelopes without otherwise changing their schema.
- Return `profile`, `profile_display_name`, and `key=profile:id` to the UI.
- Use profile-scoped watch/read/messages/pause/resume/run/delete routes.
- Display a compact profile badge in the Scheduled UI.
- Keep partial profile failures non-blocking.

## Verification gates

- Hermes compatibility and multiplex suites pass.
- `sandbox_event` tests pass.
- `sandbox_mgr` provisioning test passes.
- `ui_event` production build passes.
- Python compile and `git diff --check` pass.
- Docker build/runtime smoke test should be run in an environment with Docker available.
- No commit is created until the user reviews the final diff.
