# Google AI Ultra OAuth

**Pending Google approval as of December 18, 2026.** We submitted the
[Connect with Gemini interest form](https://forms.gle/nLFsfoBtvbQcfjB8A).
Resume implementation if Google approves this hosted service and its own
OAuth client for `generative-language.peruserquota`.

[Google's pilot rules](https://ai.dev/connect) limit access to eligible apps
and prohibit unofficial proxies. The [Hermes fork notice][fork-notice]
requires a separate client registration. We cannot reuse Nous Research's
client ID. The Google login in `app/auth/authd.js` only requests profile and
email access.

## Proposed integration

Use the [Google plugin pinned by the fork][plugin] inside the user's sandbox.
Google binds the refresh token to a signing key created during sign-in. Start
sign-in on the target sandbox so Hermes can refresh tokens there and call
`/v1beta/interactions:createPerUserQuota` directly. This puts credentials
inside Hermes and bypasses the [model proxy's](ModelProxy.md) usage counters.

- **Configure the client** according to Google's approval and current pilot
  terms. For the plugin's desktop flow, provide `GOOGLE_OAUTH_CLIENT_ID` and
  `GOOGLE_OAUTH_CLIENT_SECRET` through the Hermes managed environment and set
  `HERMES_GOOGLE_DESKTOP_CONFIG_URL=off`. Verify the plugin is available in
  the selected profile before starting sign-in.
- **Start sign-in** from `app/ui_console/src/components/AgentManagerDialog.vue`
  after the sandbox exists. Follow the [provisioning flow](HermesConfigCaseStudy.md)
  through `app/rq_provision/main.py` and `app/sandbox_mgr/agents.py`. Keep the
  PKCE session in the owning Hermes profile. Open Google's consent page in the
  user's browser and ask them to paste the full callback URL, for example
  `http://127.0.0.1:<port>/oauth2callback?code=...&state=...`. The fork's
  `hermes_cli/web_routers/oauth_pkce.py` shows how to use `start_pkce_login()`,
  `submit_code()` and `on_complete()`. The sandbox runs `hermes gateway run`,
  which does not expose those dashboard routes.
- **List models** using `fallback_models` from the plugin because the Ultra
  scope cannot list models. In `app/rq_provision/task_utils.py`, distinguish
  a local selection from an unassigned agent when `model_rid` is null. In
  `app/sandbox_mgr/file_config.py`, set `model.provider` to `google-ai-ultra`
  for that selection and restore `custom:sandbox_proxy` when switching back.
  Keep tokens and signing keys out of the console and central `Models` table.
- **Show the connected account** and applicable data terms. Offer to reconnect
  when the seven-day grant expires. Distinguish local
  sign-out from disconnecting the account at Google. Hermes profile backups
  currently include `credentials/google_accounts.json` and `auth.json`. Exclude
  the Google credentials from portable backups and require sign-in on a new host.

## Verification so far

With the sandbox configuration, a temporary profile and simulated Google
responses, the fork loaded the plugin, rejected a mismatched callback state,
saved the login, refreshed it using DPoP, resolved the native provider and
handled both streaming and non-streaming requests. Local sign-out also worked.

After approval, first run `hermes auth add google-ai-ultra` in a sandbox with
the approved client and an eligible personal account. Verify a live Gemini
turn and token refresh before wiring the console. Then check profile isolation,
model switching, reconnect, revocation and backup contents.

[fork-notice]: ../app/sandbox_env_default/hermes/fork/apps/docs/content/en/guides/google-gemini.md#forks-and-redistributions
[plugin]: ../app/sandbox_env_default/hermes/fork/plugin-catalog/google.yaml
