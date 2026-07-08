# Admission Service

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

### `AdmissionQueue`

Tracks waitlist state. One row per user.

| Column | Type | Notes |
|---|---|---|
| `uid` | INT PK | one entry per user |
| `email` | TEXT | destination address for waitlist reachout |
| `priority` | INT DEFAULT 5 | higher priority wins within the same reachout count |
| `reachout_cnt` | INT DEFAULT 0 | successful invite reachouts already sent |
| `reachout_timestamp` | TIMESTAMPTZ nullable | last successful invite reachout time |
| `created_at` | TIMESTAMPTZ | waitlist entry time |

Batch ranking is:

```sql
ORDER BY reachout_cnt ASC, priority DESC, created_at ASC
```

Batch release excludes users whose `reachout_timestamp` is within the
`REACHOUT_COOLDOWN_DAYS` cooldown window. This avoids repeatedly emailing users
who ignored recent invitations, while still preserving priority and FIFO
fairness inside each reachout bucket.

### `AdmissionCode`

Stores admin-created marketing codes and system-generated waitlist access codes.

| Column | Type | Notes |
|---|---|---|
| `code` | TEXT PK | generated uppercase token |
| `uid` | INT nullable | if set, only this user may redeem the code |
| `bonus` | JSONB nullable | e.g. `{"trial_hours_addition": 164}` |
| `priority_boost` | INT DEFAULT 1 | optional waitlist priority boost when joining with this code |
| `max_uses` | INT DEFAULT 1 | total allowed uses |
| `used_count` | INT DEFAULT 0 | consumed uses |
| `expires_at` | TIMESTAMPTZ nullable | expiry deadline |
| `created_at` | TIMESTAMPTZ | creation time |

## Admission APIs

### Host State

- `GET /api/v1/host/state`: admin-only host/capacity state snapshot.
- `POST /api/v1/host/toggle-status/{host}`: admin-only `online`/`draining` toggle.
- `DELETE /api/v1/host/{host}`: admin-only host removal.
- `POST /internal/sync-usage`: worker updates runtime capacity and usage cache.

### Availability

`GET /api/v1/availability?quick_check=true`

Returns:

- `general_avail = max(0, total_free_units - pending)`
- `total_free_units`
- `pending`
- `on_waitlist`

When `quick_check=true`, `total_free_units` comes from the worker-synced runtime
free-capacity snapshot. This is intended for pricing-page/UI advisory checks.

When `quick_check=false`, Admission uses stricter availability:

```text
min(total_free_units, total_units - reserved_sandbox_units)
```

where `reserved_sandbox_units` comes from active-like Billing subscriptions.
Paid subscriptions reserve their entitled VPS units. Free-trial subscriptions
reserve entitled VPS units until their trial is exhausted; trials that have not
started yet are treated as potentially startable and reserve capacity. Billing
uses this strict check during organic checkout gating.

### Waitlist

- `PUT /api/v1/waitlist`: add the authenticated user to `AdmissionQueue` with
  the submitted email destination.
- `DELETE /api/v1/waitlist`: remove the authenticated user from `AdmissionQueue`.

Both endpoints identify the user via `X-User-Uid`. Join requests also include
`email`, which must match one of the user's `AuthUsedEmail` rows. Admission
stores that email on the queue row and uses it for invite delivery.

Join payload is optional:

```json
{"invite_code": "CODE"}
```

If `invite_code` is present, Admission validates the code but does not consume it.
A valid code applies `AdmissionCode.priority_boost` to the queue priority as
`5 + priority_boost`. Existing queue priority is only increased, never lowered.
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
  "priority_boost": 1
}
```

`uid` is optional. If `trial_hours_addition` is provided, Admission stores it in
`AdmissionCode.bonus` as:

```json
{"trial_hours_addition": 164}
```

### Code Validation

`GET /api/v1/code/validate?invite_code=CODE`

Validation checks:

- code exists
- code is global or assigned to the authenticated user
- `used_count < max_uses`
- `expires_at IS NULL OR expires_at > now()`

This endpoint is advisory and does not lock or consume the code.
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
2. Merges `AdmissionCode.bonus` into `BillingSubs.bonus`.
3. Increments `AdmissionCode.used_count`.
4. Deletes the user from `AdmissionQueue`.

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
2. Poll each online provider host, currently Proxmox/selfhost.
3. Compute `total_units` and `total_free_units`.
4. Sync runtime capacity to `POST /internal/sync-usage`.
5. If no non-expired `AdmissionCode` exists, release a new waitlist batch.

Batch release:

1. Select up to `total_free_units` users using the ranking order above.
2. Generate one `AdmissionCode` per selected user inside the worker DB transaction.
3. Send the invite email through Auth's internal `POST /email/code`
   API using the queued email destination.
4. Increment `AdmissionQueue.reachout_cnt` and set `reachout_timestamp` in the
   same transaction.

The worker does not use `autocommit=True` for batch release. Code creation,
email send, and `reachout_cnt` updates commit together, or roll back together if
the batch fails.

Users stay in `AdmissionQueue` until they redeem a code or call
`DELETE /api/v1/waitlist`.

## Billing Integration

### `BillingSubs.bonus`

Billing has:

```sql
bonus JSONB NOT NULL DEFAULT '{}'::jsonb
```

Redeemed trial-hour benefits are stored as:

```json
{"trial_hours_addition": 164}
```

`/api/v1/quota/vps/free-trial-usage` calculates effective trial quota as:

```sql
(
  plan.monthly_quota__trial_hours
  + COALESCE((sub.bonus->>'trial_hours_addition')::integer, 0)
) * 3600
```

### Active-Plan Redeem

Existing subscribers call Admission directly:

```http
POST /admission/api/v1/code/redeem
```

Admission applies the bonus to the active-like Billing subscription and consumes
the code in one database transaction.

### Checkout-Time Redeem

Users may pass `invite_code` to Billing checkout:

```http
POST /billing/api/v1/plan/{plan_id}
```

Billing:

1. Validates the code through `GET /admission/api/v1/code/validate`.
2. Stores the code in Stripe Checkout metadata.
3. After successful Checkout webhook, calls `POST /admission/api/v1/code/redeem`.

If webhook-time redeem fails, Billing logs a warning and keeps the subscription
successful. The code is still protected against double-spend by Admission's
locked redemption transaction.

### Organic Checkout Capacity Gate

For checkout without an invite code, Billing serializes checkout capacity checks
with a Postgres advisory transaction lock:

```sql
SELECT pg_advisory_xact_lock(42001)
```

While holding the lock, Billing calls:

```http
GET /admission/api/v1/availability?quick_check=false
```

If requested VPS units exceed `general_avail`, Billing rejects checkout with:

```text
admission_capacity_unavailable
```

The lock covers the capacity decision and Stripe Checkout session creation. It
does not reserve capacity after the user leaves for Stripe Checkout.

## Remaining Work

- Consider adding an email outbox if invite delivery needs durable retries. The
  current worker sends email before committing the code transaction, which keeps
  the implementation simple but cannot roll back the external email side effect.
