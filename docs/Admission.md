# Admission Service — Plan and Architecture

**Planned Location**: `app/admission/` (FastAPI `main.py` + `worker.py`)

## Database Tables

### 1. `AdmissionHost`
Tracks real-time capacity per node.
| Column | Type | Notes |
|---|---|---|
| `id` | SERIAL PK | |
| `host` | TEXT UNIQUE | IP or hostname (e.g. `88.99.70.94`) |
| `provider` | TEXT | e.g. `selfhost`, `gce` |
| `capacity` | JSONB | Flat max limits (e.g. `{"ram": 30, "disk": 200}`) |
| `status` | TEXT | `online`, `draining` |

### 2. `AdmissionQueue`
Tracks user admission state. One row per user.
| Column | Type | Notes |
|---|---|---|
| `uid` | INT PK | one entry per user |
| `priority` | INT DEFAULT 5 | reserved input for the future ranking function; exact semantics are UNKNOWN |
| `reachout_cnt` | INT DEFAULT 0 | how many times they've been successfully emailed |
| `created_at` | TIMESTAMPTZ | queue position |

### 3. `AdmissionCode`
Admin-created marketing codes OR system-generated waitlist access codes.
| Column | Type | Notes |
|---|---|---|
| `code` | TEXT PK | e.g. `EARLY-BIRD-2026` or `WTL-XYZ` |
| `uid` | INT nullable | if not null, only this user can redeem the code |
| `bonus` | JSONB | e.g. `{"limited_plans": ["free_tier"], "trial_hours_addition": 164}` |
| `priority_boost` | INT DEFAULT 0 | if set, bumps waitlist priority |
| `max_uses` | INT DEFAULT 1 | |
| `used_count` | INT DEFAULT 0 | |
| `expires_at` | TIMESTAMPTZ | |
| `created_at` | TIMESTAMPTZ | |


## Core Flows

### Flow 1: Queue Worker
Runs every 30s. Manages both hardware polling and waitlist progression
automatically.

0. **Initialization**: `main.py` creates the tables, reads `specs.ini` for the VPS provider, reads token files as the ground-truth host list, reconciles `AdmissionHost`, and loads DB rows into an in-memory `_hosts` dictionary. Static host info (`provider`, `capacity`) lives under `capacity`; dynamic state lives under `status`, `usage`, and `free_units`.
1. **Hardware Sync**: `worker.py` pulls host state from `main.py`, then polls each provider (e.g. Proxmox).
    - **One-time Capacity Sync**: If a host's capacity is unrecorded, it is calculated and written to the DB exactly once. `main.py` treats capacity as a one-time DB init.
    - **Looping Runtime Sync**: On each tick, `worker.py` natively calculates `free_units` and POSTs a complete runtime snapshot to `main.py`: `{"capacity": {...}, "usage": {...}, "free_units": X}`. `main.py` is completely dumb and simply caches the payload without hitting the DB.
2. **Admit New Users (Release Batch)**:
   - Check if a batch is currently active: `pending_invitation = COUNT(*) FROM AdmissionCode WHERE expires_at > now()`
   - If `pending_invitation > 0`: **Do nothing.** Wait for the current batch to fully resolve (expire or checkout).
   - If `pending_invitation == 0`: The previous batch is done.
     - Calculate available units: `free_units = sum(capacity_units - used_units)`. Units are calculated natively via division by `vps_unit_memory_gib` and `vps_unit_disk_gib`.
     - If `free_units > 0`:
        - Pick `N = free_units` users from `AdmissionQueue` using the ranking function.
          The ranking function is intentionally **UNKNOWN/TBD** right now; do not
          assume ordering by `priority`, `created_at`, or `reachout_cnt`.
       - For each picked user:
         - Generate code via `POST /api/v1/code/generate` (`INSERT INTO AdmissionCode`).
         - **If successful**: `UPDATE AdmissionQueue SET reachout_cnt = reachout_cnt + 1 WHERE uid = user.uid`.
         - (Users are NOT deleted from the queue until they claim their purchase in Flow 4).

### Flow 2: Global UI Status Check
User loads the plans page. UI calls `GET /admission/api/v1/status` (this can be
authenticated as purchase is only open to signed-in user, otherwise the purchase
button is just a fake login/signup).

- Calculate: `pending = COUNT(*) FROM AdmissionCode WHERE expires_at > now()`
- Determine `available = max(0, free_units - pending)`.
- If `available > 0`:
  → UI shows plans ready for purchase for everyone.
- If `available <= 0`:
  → UI hides purchase buttons. Shows "Join Waitlist" button, and underneath it
a link: "Have an invite code? Click here" which reveals the code input box.
After input, the UI calls `GET /admission/api/v1/code/validate?invite_code=XXX`.
If valid, the UI can show purchase buttons for that user.
- The admission API also securely identifies the user via `X-User-Uid` Gateway header and returns a stable boolean `"on_waitlist": True/False`. Position tracking is intentionally hidden.

### Flow 3: Join Waitlist
User clicks "Join". UI calls `PUT /admission/api/v1/waitlist`.
- UPSERT `AdmissionQueue (uid)` and user is now in line.

### Flow 4: Plan Purchase
User switches plan or checks out. UI calls Admission API: `POST
/admission/api/v1/checkout` (with plan details and optional `invite_code`).
- **Admission API** (the gate):
  - If `invite_code` provided: validate expiry + `max_uses`, increment
  `used_count`, and DELETE from `AdmissionQueue` — all in a **single Postgres
  transaction** (atomic: either both succeed or neither does, no crash window).
  - If NO code: allows the organic checkout (if capacity runs out,
  `rq_provision` will abort as a hard stop).
  - Calls Billing internal API `POST /internal/plan/switch {uid, plan, bonus}`
  to complete the purchase and apply bonus (e.g. extending trial hours).
  - Relay checkout result to UI.

### Flow 5: Provisioning (rq_provision integration)
User clicks "Create Sandbox". We simplfy call `rq_provision`.
- `rq_provision` already validated quota via `billing_enforcer`. However, it
needs to request Admission to:
- Picks the best host: Consults `GET /api/v1/host/state` (or a dedicated internal endpoint) to read memory-cached usage instead of executing heavy `SELECT ... ORDER BY used` DB sweeps.
* the old `zones_to_try` acts as a fallback when Admission service is down.

## Cross-Service Changes (Billing)

## Cross-Service Changes (Billing)

### 1. New column: `bonus JSONB` on `BillingSubs`
Stores invite code perks per subscription. Billing reads it as quota overrides (e.g. `effective_trial_hours = plan.monthly_quota__trial_hours + bonus.trial_hours_addition`).

### 2. Redeem Code (existing subscribers)
User already has an active subscription and wants to apply a new invite code. UI calls `POST /billing/api/v1/redeem { invite_code }` (authenticated).
- **Billing API**: atomically validates + increments the invite code (scrubbing it if max uses is reached), and merges the `bonus` into the user's `BillingSubs.bonus` JSONB.

### 3. Plan Checkout
When a user purchases a plan, the UI directly calls `POST /billing/api/v1/plan/{plan_id}`.
- **Billing API**: validates any invite code, provisions the plan, and safely scrubs the user from the `AdmissionQueue` atomically in one SQL transaction block.
`admission` no longer hosts HTTP proxies for these operations.
