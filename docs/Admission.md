# Admission Service

## Capacity policy

Billing makes a best effort to avoid overselling, but does not guarantee
capacity to every paid user. Provisioning must strictly protect physical host
capacity so that a new VM can fail without affecting existing VMs.

Checkout uses `general_availability` as an approximate gate and does not create
a durable capacity hold. A paid user may therefore see a temporary provisioning
error and retry later.

### Capacity trade-offs

At Checkout, Billing calls `general_availability` with `quick_check=false` and
compares requested units with approximate availability. This reduces ordinary
overselling but does not reserve capacity until the Stripe webhook updates
`BillingSubs`.

Billing counts units; hosts count GiB. The two are not kept in sync on purpose:
Billing only needs to be right most of the time, and wrongly refusing a buyer
is acceptable. If Billing says yes and a host says no, the host wins.

We intentionally avoid Checkout holds because they require a TTL. Unpaid or
abandoned sessions could occupy scarce capacity that should remain available to
paying customers, while a short TTL could expire during a legitimate payment.
The accepted trade-off is that a paid user may temporarily receive
`host_capacity_unavailable` and retry later.

Provisioning provides the hard guarantee. A short per-host PostgreSQL
transaction checks live capacity and records in-flight memory and disk GiB,
e.g. a 9 GiB VM fits when 90 GiB free minus 9 GiB in flight leaves 81. The
lock is released before Proxmox creates the VM, so provisioning remains
parallel. If projected capacity is insufficient, only the new VM fails;
existing VMs are not affected.

Admission owns waitlist state, invite-code state, host capacity snapshots, and
availability decisions. Billing owns plan checkout and subscription state, but
uses Admission APIs to validate and redeem invite codes.

Implementation lives in `app/admission/`:

- `main.py`: FastAPI API, schema initialization, host state cache.
- `worker.py`: host polling, capacity sync, waitlist batch release.

## Database Tables

### `AdmissionHost`

Tracks configured hosts and admin state. Runtime capacity is polled by the
worker and cached in memory, not stored here.

| Column | Type | Notes |
|---|---|---|
| `id` | SERIAL PK | |
| `host` | TEXT UNIQUE | IP or hostname |
| `provider` | TEXT | e.g. `selfhost` |
| `status` | TEXT | `online` or `draining` |

At API startup, token-backed hosts from `PVE_TOKEN_DIR` are inserted or updated
as `online`. Hosts not present in the token directory are left unchanged. The
token/IP files are the startup configuration of usable hosts, so an
administrator must only keep usable hosts there. Restarting Admission therefore
intentionally restores every configured host to `online`, including a host that
was temporarily marked `draining` at runtime.

With `CLOUD_INIT_SPEC_PROVIDER_VPS=localhost` (local tests), these hosts get
provider `localhost`, whose capacity is the fake `LOCALHOST_CAPACITY_RAM_GIB`
and `LOCALHOST_CAPACITY_DISK_GIB` from `config.local.env`, with zero usage.
Set both to `0` to simulate a full server.

### `AdmissionQueue`

Tracks waitlist state. One row per user.

| Column | Type | Notes |
|---|---|---|
| `uid` | INT PK | one entry per user |
| `email` | TEXT | destination address for waitlist reachout |
| `invite_code` | TEXT nullable | validated code supplied when joining |
| `priority` | INT DEFAULT 5 | higher priority wins within the same reachout count |
| `reachout_cnt` | INT DEFAULT 0 | invite reachout attempts already made |
| `reachout_timestamp` | TIMESTAMPTZ nullable | last invite reachout attempt time |
| `created_at` | TIMESTAMPTZ | waitlist entry time |

Batch ranking is:

```sql
ORDER BY reachout_cnt ASC, priority DESC, created_at ASC
```

Batch release excludes users whose `reachout_timestamp` is within the
`REACHOUT_COOLDOWN_DAYS` cooldown window. This avoids repeatedly emailing users
who ignored recent invitations, while still preserving priority and FIFO
fairness inside each reachout bucket.

Batch release also excludes users whose `reachout_cnt` is greater than or equal
to `REACHOUT_MAX_COUNT`, which defaults to `5`.

### `AdmissionCode`

Stores admin-created marketing codes and system-generated waitlist access codes.

| Column | Type | Notes |
|---|---|---|
| `code` | TEXT PK | generated uppercase token |
| `uid` | INT nullable | if set, only this user may redeem the code |
| `bonus` | JSONB nullable | trial-hour and model-quota additions |
| `priority_boost` | INT DEFAULT 1 | optional waitlist priority boost when joining with this code |
| `max_uses` | INT DEFAULT 1 | total allowed uses |
| `used_count` | INT DEFAULT 0 | consumed uses |
| `expires_at` | TIMESTAMPTZ nullable | expiry deadline |
| `created_at` | TIMESTAMPTZ | creation time |

## Admission APIs

### Host State

- `GET /api/v1/host/state`: admin-only host/capacity state snapshot. With
  `provider`, `memory_gib` and `disk_gib`, it also returns `candidates`: online
  hosts of that provider with room for one VM of that size, e.g.
  `?provider=selfhost&memory_gib=9&disk_gib=32`.
- `POST /api/v1/host/toggle-status/{host}`: admin-only `online`/`draining` toggle.
- `DELETE /api/v1/host/{host}`: admin-only host removal.
- `POST /internal/sync-usage`: worker updates runtime capacity and usage cache.

### General Availability

`GET /api/v1/general_availability?quick_check=true`

Returns:

- `general_avail = max(0, available_units - inviting)`
- `max_host_free_units`: most free units on any single online host
- `max_public_vps_unit`: largest `vps_unit` of a `public = true` tier in
  `specs.ini` for the current VPS provider
- `on_waitlist`
- `details.available_units`: capacity used before subtracting inviting users
- `details.capacity_units`: total worker-synced host capacity units
- `details.cached_free_units`: current worker-synced free host capacity units
- `details.reserved`: active-like Billing subscription reservations
- `details.inviting`: reached-out waitlist users with a usable uid-bound invite
  code who do not already have an active-like Billing subscription

When `quick_check=true`, `total_free_units` comes from the worker-synced runtime
free-capacity snapshot. This is intended for pricing-page/UI advisory checks.

When `quick_check=false`, Admission uses stricter availability:

```text
min(total_free_units, total_units - reserved_sandbox_units)
```

where `reserved_sandbox_units` comes from active-like Billing subscriptions.
Paid subscriptions reserve their entitled VPS units. Free-trial subscriptions
reserve nothing, so a free-trial user cannot create a sandbox while the hosts
are full. Billing uses this strict check during organic checkout gating.

For strict availability, Admission first subtracts Billing reservations from
total host capacity, bounds that by current runtime free capacity, then subtracts
`inviting` reachout reservations. This keeps `inviting` complementary to
`reserved_sandbox_units`: active-like subscriptions are counted by Billing
reservations, while recently reached-out waitlist users without active-like
subscriptions are counted by `inviting`.

### Waitlist

- `GET /api/v1/waitlist/emails`: list the authenticated user's verified email
  destinations from `AuthUsedEmail`, for waitlist contact selection.
- `PUT /api/v1/waitlist`: add the authenticated user to `AdmissionQueue` with
  the submitted email destination.
- `DELETE /api/v1/waitlist`: remove the authenticated user from `AdmissionQueue`.

Both endpoints identify the user via `X-User-Uid`. Join requests include
`email`, which must match one of the user's `AuthUsedEmail` rows after trimming
and lowercasing. Admission stores that email on the queue row and uses it for
invite delivery.

Join payload:

```json
{"email": "user@example.com", "invite_code": "CODE"}
```

`invite_code` is optional.

If `invite_code` is present, Admission validates the code but does not consume it.
A valid code applies `AdmissionCode.priority_boost` to the queue priority as
`5 + priority_boost`. Existing queue priority is only increased, never lowered.
Admission also stores the canonical code on the queue row so later reachout
emails preserve any code-specific benefits. An upsert without a new code keeps
the previously stored code.
Leaving the waitlist does not invalidate or consume the code.

### Code Generation

`POST /api/v1/code/generate` is admin-only.

Payload:

```json
{
  "uid": 123,
  "max_uses": 1,
  "expiry_hours": 24,
  "trial_hours_addition": 164,
  "model_quota_dollars_addition": 10,
  "priority_boost": 1
}
```

`uid` is optional. Both bonus values default to `0`; model quota is measured in
dollars. Admission stores the two additions in `AdmissionCode.bonus`:

```json
{
  "trial_hours_addition": 164,
  "model_quota_dollars_addition": 10
}
```

### Code Validation

`GET /api/v1/code/validate/{invite_code}`

Validation checks:

- code exists
- code is global or assigned to the authenticated user
- `used_count < max_uses`
- `expires_at IS NULL OR expires_at > now()`

This endpoint is advisory and does not lock or consume the code. It returns
`{"valid": true, "detail": ...}` with the matching `AdmissionCode` row when
valid, or `{"valid": false, "detail": null}` when invalid.
Admission normalizes submitted codes to uppercase before validation, so code
entry is case-insensitive. Generated codes are uppercase, and the
`AdmissionCode` table enforces `CHECK (code = upper(code))`.

### Code Redemption

`POST /api/v1/code/redeem`

Payload:

```json
{"invite_code": "CODE"}
```

Redemption is for users with an active-like Billing subscription. Admission:

1. Validates and locks the `AdmissionCode` row with `SELECT ... FOR UPDATE`.
2. Sets `BillingSubs.trial_hours_addition` to the code's
   `trial_hours_addition`, and resets trial clocks.
3. Adds the code's `model_quota_dollars_addition` to the open
   `BillingUsage` row and keeps model usage, like a model package purchase.
4. Increments `AdmissionCode.used_count`.
5. Deletes the user from `AdmissionQueue`.

Each bonus is granted once:

- **Model quota** applies to the billing period it was redeemed in. A renewal
  creates a new usage row without it.
- **Trial hours** apply to the first trial after redeem. When the trial
  heartbeat starts a later trial, it resets `trial_hours_addition` to `0`.

`SELECT ... FOR UPDATE` takes an exclusive row lock on the selected code row
until the transaction commits or rolls back. A concurrent `SELECT ... FOR UPDATE`
for the same row waits, then evaluates the WHERE clause against the latest
committed row. This prevents concurrent consumers from double-spending the last
available use.

Active-like Billing statuses are:

```python
["active", "trialing", "past_due"]
```

## Worker Flow

The worker runs every `WORKER_INTERVAL_SECONDS`.

The worker calls the Admission API through `ADMISSION_URL`, which is set to
`http://admission:8000` in the Swarm service configuration.

1. Fetch host state from Admission.
2. Poll each online provider host: Proxmox for `selfhost`, fixed values from
   env vars for `localhost`.
3. Compute `total_units`, `total_free_units` and `max_host_free_units`.
4. Sync runtime capacity to `POST /internal/sync-usage`.
5. Release a new waitlist batch only after the previous active invite batch is
   fully redeemed or expired, and only for capacity still available after
   subtracting Billing reservations and `GENERAL_ADMISSION_RESERVE_UNITS`.
6. Revalidate a stored invite code before emailing it; replace an expired or
   consumed code with a new uid-bound code.

Host polling failures are isolated per host. A failed host is synced with no
usable capacity instead of retaining its previous free-capacity snapshot, while
successfully polled hosts remain available.

Host RAM accounting counts configured memory for non-template VMs and
containers, including stopped guests. Disk accounting counts each storage
volume's full provisioned size, including template volumes. Each resource
uses the greater of allocated capacity and physical usage, then keeps the
configured host spare. Linked clones therefore each reserve their full disk
size. Existing templates count toward allocated disk. Admission and provisioning
also keep `PVE_TEMPLATE_DISK_GIB` free for the next template roll. The roll uses
the same setting from `config.env` to size the template disk.

`scripts/pve_sandboxer.sh` grants `VM.Audit` and `VM.Config.Disk` on `/vms`
through `GuestCapacityReader`, allowing both readers to list all guests and
their storage volumes through the Proxmox API.
Admission's checkout and invitation availability also uses this allocated
capacity accounting rather than physical usage alone.

RQ provisioning uses this in-memory host state only to discover online candidate
hosts, filtered by the VM's own memory and disk GiB rather than by units, so
tiers of different sizes route correctly. If Admission cannot be reached, the
provisioning request fails and the user retries later.
Provisioning still checks live provider capacity before creating the VM.
Candidate selection spreads requests across capable hosts. A short PostgreSQL
transaction reserves the VM's memory and disk GiB against live capacity before
parallel provisioning begins; the transaction lock is not held during VM
creation.
If projected capacity is insufficient, only the new provisioning request is
rejected.

CPU is oversubscribed on purpose: only memory and disk are checked. A VM gets
`VCPUS_PER_VPS_UNIT × vps_unit` cores regardless of the host's free cores,
and `cpuunits = 100 × vps_unit`, e.g. on a busy host a 3-unit VM gets 3× the
CPU time of a 1-unit VM.

Batch release:

1. If any users are still actively invited, skip the batch and check again on
   the next worker loop.
2. Compute invite free slots as `min(total_free_units, total_units - reserved_sandbox_units - GENERAL_ADMISSION_RESERVE_UNITS)`.
3. If invite free slots is zero, skip the batch and check again on the next worker loop.
4. Select up to invite free slots users using the ranking order above.
5. Reuse the queue's stored `invite_code` when present; otherwise generate one
   `AdmissionCode` for the selected user inside the worker DB transaction.
6. Send the invite email through Auth's internal `POST /email/code`
   API using the queued email destination.
7. Increment `AdmissionQueue.reachout_cnt` and set `reachout_timestamp` in the
   same transaction.

If invite email delivery fails, the worker deletes a code it generated for that
attempt, but never deletes a code originally supplied by the user. It still
records the reachout attempt on `AdmissionQueue` and continues with the next
selected user. A delivery attempt counts as a reachout even when delivery fails.

Reached-out waitlist rows reserve capacity while the user has either a usable
uid-bound generated `AdmissionCode` or a usable code stored on the queue row,
and does not already have an active-like Billing subscription.
Redeeming a code deletes the user from `AdmissionQueue`, so the reachout stops
reserving capacity. Expired or used-up code rows remain in the database for
history but do not reserve capacity.

The worker does not use `autocommit=True` for batch release. Code creation,
email send, and `reachout_cnt` updates commit together, or roll back together if
the batch fails.

Users stay in `AdmissionQueue` until they redeem a code or call
`DELETE /api/v1/waitlist`.

## Billing Integration

### Redeemed Bonus Storage

The trial-hour bonus is stored on the subscription:

```sql
-- BillingSubs
trial_hours_addition INTEGER NOT NULL DEFAULT 0  -- 164
```

The model bonus is stored on the open billing-period usage row:

```sql
-- BillingUsage
model_quota_dollars_addition INTEGER NOT NULL DEFAULT 0  -- 10
```

`/api/v1/quota/vps/free-trial-usage` calculates effective trial quota as:

```sql
(
  plan.monthly_quota__trial_hours
  + sub.trial_hours_addition
) * 3600
```

The effective model quota is the plan quota multiplied by subscription quantity,
plus the open usage row's `model_quota_dollars_addition`, converted to the
quota engine's internal microdollar unit.

### Active-Plan Redeem

Existing subscribers call Admission directly:

```http
POST /admission/api/v1/code/redeem
```

Admission applies the trial-hour bonus to the active-like Billing subscription,
the model bonus to its open usage row, and consumes the code in one database
transaction.

### Checkout-Time Redeem

Users may pass `invite_code` to Billing checkout:

```http
POST /billing/api/v1/plan/{plan_id}
```

Billing:

1. Validates the code through `GET /admission/api/v1/code/validate/{invite_code}`.
2. Stores the code in Stripe Checkout metadata.
3. After a successful Checkout webhook, commits the subscription to the
   database before calling `POST /admission/api/v1/code/redeem`.

If webhook-time redeem fails, Billing logs a warning and keeps the subscription
successful so bonus handling cannot break payment synchronization. The user can
redeem the still-valid code later through the active-plan redeem flow. The code
is protected against double-spend by Admission's locked redemption transaction.

### Organic Checkout Capacity Gate

Billing checks capacity for checkout without an invite code, and for paid plan
switches that add units; downgrades and unchanged unit counts are not checked.
It calls:

```http
GET /admission/api/v1/general_availability?quick_check=false
```

Billing rejects with `admission_capacity_unavailable` if either:

- added units exceed `general_avail`, or
- `min(target subscription units, max_public_vps_unit)` exceeds
  `max_host_free_units`.

For a 1 -> 2 unit upgrade, total availability must cover the 1 added unit,
but a public 2-unit sandbox must fit on one host. Checkout checks the full
purchase as added units.

The second check exists because a sandbox cannot span hosts: 3 hosts with
1 free unit each sum to 3, but cannot fit one 2-unit sandbox. It is capped
at the largest public tier, so a 3-unit buyer of 1-unit tiers is still
allowed there.

The check takes no lock. Capacity is not reserved until the Stripe webhook,
so a lock could not stop two buyers from both passing; it would only queue
every checkout. Hosts make the final call at provision time.

## Remaining Work

- Consider adding an email outbox if invite delivery needs durable retries. The
  current worker sends email before committing the code transaction, which keeps
  the implementation simple but cannot roll back the external email side effect.
