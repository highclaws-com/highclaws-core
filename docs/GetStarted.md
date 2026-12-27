# Get Started

> **Internationalization requirement:** Every user-visible string on this
> page must be i18n-aware and available in every supported console locale.
> This includes headings, instructions, checklist labels, buttons, statuses,
> loading and empty states, errors, and accessibility text. Dynamic values
> must be interpolated through translation keys.

The onboarding view is implemented in
`app/ui_console/src/GetStartedView.vue` and registered at `/get-started`.
Its compact drawer and toolbar label is localized as **Guide** (`导览`).

The page is primarily a progress guide. Sandbox creation is the exception: the
first incomplete sandbox item opens the shared `CreateSandboxDialog` directly.
Model, connector, persona, and binding changes remain owned by `SandboxView.vue`
and `ConnectorsView.vue`; Get Started does not duplicate those controls.
Incomplete configuration checks replace
their completed-state copy with a localized, link-styled action that opens
the owning workflow in a new tab. Do not render separate route-action buttons
above the checklist. These anchors use the production console paths
`/console/sandbox` and `/console/connectors?...`.

The vertical PrimeVue Stepper resumes at the first incomplete step. Completed
steps use semantic PrimeVue theme tokens so their state remains visible in
both light and dark mode.

Every checklist row in a step is always visible, including while its
prerequisites are incomplete. Completion state may change the checkbox, copy,
or action, but must never control whether the row is rendered. Exercises and
controls may remain unavailable until their prerequisites are ready.

When an action links to an existing workflow, reuse that workflow's i18n key
instead of defining onboarding-specific action copy. The current shared keys
include `create_first_sandbox`, `configure_agents`, `create_first_connector`, and
`connect_to_im`.

For Sandbox actions hidden in the row action menu, preserve the exact
`configure_agents` or `connect_to_im` label as the link, then show a localized hint
that identifies the square, boxed vertical ellipsis as the dropdown menu.

The model-binding instruction tells the user to wait for the sandbox's shared
`status_ready` status before using `configure_agents`.

The console root route initially opens `/get-started`. Once Step 4 is reached,
the page stores a local completion marker without navigating away. Later
visits to the console root open `/console/sandbox`; `/console/get-started`
remains directly available. Layout Debug never writes this marker.

Set `VITE_UI_LAYOUT_DEBUG=true` to use local mock subscription, sandbox,
model, connector, browser, and tutorial state. Debug mode renders the exact
production layout, adds no preview badge, and builds sandbox links from the
local browser host. Get Started API requests still run so failed-request toasts
can be tested, but their responses do not overwrite the mock layout state.

With layout debug enabled, leave `VITE_GET_STARTED_DEBUG` unset or set it to
`false` to render every step and checklist item as checked. Set it to `true` to
render every step and checklist item as unchecked. Layout debug permits moving
between all steps without satisfying their completion gates and never writes
the local completion marker.

## Step 1: Activate a plan

Show an onboarding-specific plan card containing the same subscription data
as the Plan card in `AccountView.vue`:

- translated plan name;
- translated subscription status;
- trial-hours or subscribed-quantity note;
- link to `/pricing` to subscribe or change plan.

`AccountView.vue` remains unchanged and no shared `PlanSummary.vue` component
is introduced. Its existing plan translation keys are reused, so all plan
card text is already available in every supported locale.

**Primary action:** Link to `/pricing`.

**Completion condition:** `GET /billing/api/v1/subscription` returns a
non-null `subscription` whose `paygate_status` is `active`, `trialing`, or
`past_due`.

The fields are interpreted as follows:

```js
const planName =
  data.intended_plan?.price_internal_key ||
  data.plan?.price_internal_key

const subscriptionStatus = data.subscription?.paygate_status
const trialHours = data.plan?.monthly_quota__trial_hours
const quantity = data.subscription?.quantity || 1
```

A request failure produces an unknown/retry state and must not be treated as
proof that the user has no subscription. No backend change is required.

## Step 2: Create a sandbox and bind a model

Show three checklist items:

- **Sandbox created**
- **{Model name} bound to {sandbox name} sandbox**
- **Model endpoint working**

The sandbox-created item opens the shared creation dialog. Model configuration
links to `/console/sandbox` in a new tab. Once a check is complete, restore its
completed-state label.

The page asks the central provisioning API for one user-owned sandbox with a
loaded model and uses that sandbox for the remaining checks. There is no
sandbox or model dropdown and no client-side sandbox pagination.

### Sandbox created

**Primary action:** Open `CreateSandboxDialog`.

**Completion condition:** The non-deleted provisions response contains at
least one item:

```text
GET ${VITE_PROVISION_API_PREFIX}provisions
    ?show_deleted=false&limit=1&page=0
```

The item may be marked complete while provisioning, but model binding and
health verification wait for a proxy URL and a ready manager overview.
Failure to reach the sandbox manager overview is expected while a new sandbox
starts. Keep the sandbox in its checking state without showing the page-level
load error. The page-level error remains reserved for failed central API
requests, including billing, provisions, connectors, and binding refs.

### Model bound to sandbox

**Primary action:** When no binding is returned, link to `/console/sandbox` and
use **Configure agents**. Open the link in a new tab.

**Completion condition:** The provisioning API returns a binding:

```text
GET ${VITE_PROVISION_API_PREFIX}sandbox/binding/Models
```

The backend uses `db_get_any_live_sandbox_binding(uid, "Models")`. The helper
starts with a successful `Sandbox` owned by `X-User-Uid`, joins its successful
`SandboxReload` rows for the requested allowlisted table, and joins that table
by the loaded record ID. The IM step queries `sandbox/binding/Connectors` with
the same helper. When several sandboxes match, the most recently created one
(highest `Sandbox.id`) is returned. The same SQL also joins the sandbox's
successful `ProvisionProxy` and extracts its host, so the endpoint performs one database round trip. Model
ownership is deliberately not filtered: a loaded model may belong either to
the user or to the globally available model owner. One matching binding is returned
directly as a flat row containing the sandbox, proxy, and binding fields. The
UI interprets those fields; the endpoint returns the query result directly or
`null` and does not reshape or wrap it.

When complete, show the localized model and sandbox names in the checklist,
for example **Bound {model name} to {sandbox name} sandbox**. Get Started never
posts a sandbox reload or changes the binding.

### Model endpoint working

After a bound model is discovered, show a test container matching the Step 3
exercise layout. Its first row contains **Test model provider API** on the
left and **Send greeting** on the right. The quote block below displays the
real assistant response, or **No response yet** before a successful test.

Only clicking **Send greeting** sends the probe through the real Hermes path
used by the file-browser chat. The hidden prompt is always written in English
and asks for one brief plain-text greeting, forbids tool calls, and requests a
reply in the current console locale:

```text
Respond with one brief, plain-text greeting to the user. Do not call tools.
Reply in {locale}.
```

```text
POST {hostUrl}/openai-endpoint/v1/responses
```

The request uses `model: "hermes-agent"`, `stream: true`, `store: false`, the
fixed compatibility bearer `hermes-api-server-key`, and
`withCredentials: true` (`credentials: "include"` for `fetch`). The bearer is not the authorization boundary: the
central gateway verifies the user's login cookie, authorizes the sandbox,
and proxies the request over mTLS. Accumulate `response.output_text.delta`
events, the same contract the file-browser chat drawer uses.

**Primary action:** Click **Send greeting**. This is a health-test action, not
a model configuration action. Get Started never sends the probe
automatically and contains no model binding controls.

**Completion condition:** The stream yields non-empty accumulated
`output_text`. Display that exact text in the quote
block, then mark **Model endpoint working** complete. If Hermes returns
`X-Hermes-Session-Id`, delete that temporary health-check session as
best-effort cleanup.

This exercises provider-specific Hermes request construction, including
Codex-based models. No new backend health endpoint is required.

## Step 3: Create and bind a connector

The initial page load refreshes all three data steps so the Stepper can open at
the first incomplete one. Later refreshes reload only the active step.

Show three checklist items:

- **Connector created**
- **{Connector names} bound to {sandbox name} sandbox**
- **Google is open in the browser**

Always show all three checks, including before any prerequisite is complete.
Show the short instruction exercise once the connector is bound. This keeps
the full checklist visible while its completion state changes. When
configuration is incomplete, replace the affected check's completed-state
label with the relevant link-styled action. Open `/console/sandbox` or
`/console/connectors?tab=Connectors` in a new tab, and restore the
completed-state label once the check is complete.

Get Started does not name, select, open, or explain how to access a particular
communication provider. The user may access their already configured tool or
app in their normal way.

### Connector created

**Primary action:** Link to `/console/connectors?tab=Connectors`.

**Completion condition:** The authenticated connector count is greater than
zero. Request one row and use `total_records`, so pagination does not affect
the result:

```text
GET ${VITE_CONNECTORS_API_PREFIX}connectors?limit=1
```

### Connector bound to the sandbox

The page loads connector bindings from the provision API using the same
`db_get_any_live_sandbox_binding` helper as the model step. It returns the
newest live sandbox with a connector binding and aggregates that sandbox's
connector names into one result row. It never loads a paginated connector list for
this join, shows a connector dropdown, or submits a binding operation. Once
complete, show all connector names and the sandbox name in the checklist label.

**Primary action:** If no binding is found, link to `/console/sandbox`.

**Completion condition:** The provision API returns a connector binding:

```text
GET ${VITE_PROVISION_API_PREFIX}sandbox/binding/Connectors
```

### Google is open in the browser

Present one compact line asking the user to test sending an instruction to the
AI assistant. Place the localized example “Please open Google in the browser”
in a quote block immediately below it. Do not add another sending-method label.
Do not include a URL, challenge code,
`HighClaws`, provider name, or instructions for opening the user's
communication app.

Below the quote block, explain that the localized **View browser** action is
only for observing the AI assistant. Tell the user to issue the task through
their messaging tool and not to click the browser's localized **New tab**
action manually.

Refresh the page state when the user clicks **Refresh**, every 15 seconds while
the view is mounted, and immediately when the page becomes visible again. These
use the same refresh path. This includes the sandbox overview:

```text
GET {hostUrl}/mgr/api/v1/overview
```

**Primary action:** Send the short prompt through the already bound tool or
app. Whenever the exercise is shown, place **View browser** on the right side
of the exercise container's first row, opposite the short instruction. It
opens `{hostUrl}/web-browser/`. Keep the quote block on the row below. The
button must not appear as a separate action row or in Step 4.

**Completion condition:** The connector-bound sandbox reports
`browser.status: "ok"` and `browser.tab_count > 0`. This is intentionally a
beginner-friendly signal rather than strict proof of connector delivery.
`browser.status: "ok"` alone is never completion; it only confirms that the
always-running browser service is healthy. The completed checklist copy must
refer to the requested browser tab, not to opening the browser itself.

> **Implementation note:**
>
> - `app/web_browser/entrypoint.py` starts the browser at
>   `about:blank`, making a user-triggered first tab observable.
> - `https://www.google.com/?gl=us&pws=0` avoids showing the sandbox server's
>   inferred location.
>   `app/sandbox_env_default/hermes/skills/sandbox/sandbox-browser/SKILL.md`
>   instructs the agent to use this canonical URL when the user asks to open
>   Google.

No new connector or browser-state backend endpoint is required.

## Step 4: Everything is ready

Keep the final panel deliberately minimal:

- one localized, outcome-focused ready heading;
- an optional localized **Quick Start** button;
- **Previous step** navigation;
- a **Go to sandbox** action.

Do not show a large success icon, repeated completion copy, resource summary,
or browser link.

Find the localized Quick Start worktree in `disks.disks` from the sandbox
overview using the existing `tutorial:name` mapping used by `SandboxView.vue`.

**Primary action:** If the worktree exists, open:

```text
{hostUrl}/file-browser/{tutorialWorktreeName}?context=tutorial
```

Apply the current `lang` and `theme` query parameters. If the Quick Start
worktree was deleted, omit the button without showing an error or changing
completion.

**Completion condition:** Steps 1 through 3 are complete. Quick Start is
optional. No new backend endpoint is required.
