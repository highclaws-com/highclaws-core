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
| `priority` | INT DEFAULT 5 | higher priority jumps the line |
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

0. **Initialization**: `main.py` bootstraps `AdmissionHost` by reading token files and loads the DB state into an in-memory `_hosts` dictionary.
1. **Hardware Sync**: `worker.py` pulls the state from `main.py` and polls each provider (e.g. Proxmox).
   - **One-time Capacity Sync**: If a host's capacity is unrecorded in the worker's tracker, it is calculated, written to the DB exactly once, and POSTed to `main.py` during the first tick.
   - **Looping Usage Sync**: On all subsequent ticks, `worker.py` strictly POSTs flat usage data `{"ram": X, "disk": Y, "cpu": Z}` to `main.py`, completely avoiding looping DB writes.
2. **Admit New Users (Release Batch)**:
   - Check if a batch is currently active: `pending_invitation = COUNT(*) FROM AdmissionCode WHERE expires_at > now()`
   - If `pending_invitation > 0`: **Do nothing.** Wait for the current batch to fully resolve (expire or checkout).
   - If `pending_invitation == 0`: The previous batch is done.
     - Calculate available slots: `avail = sum(capacity_slots - used_slots)`. Slots are calculated natively via division by `vps_unit_memory_gib` and `vps_unit_disk_gib`.
     - If `avail > 0`:
       - Pick top `N = avail` users from `AdmissionQueue` `WHERE reachout_cnt = 0`.
       - For each picked user:
         - Generate code via `POST /api/v1/code` (`INSERT INTO AdmissionCode`).
         - **If successful**: `UPDATE AdmissionQueue SET reachout_cnt = reachout_cnt + 1 WHERE uid = user.uid`.
         - (Users are NOT deleted from the queue until they claim their purchase in Flow 4).

### Flow 2: Global UI Status Check
User loads the plans page. UI calls `GET /admission/api/v1/status` (this can be
authenticated as purchase is only open to signed-in user, otherwise the purchase
button is just a fake login/signup).

- Calculate: `unreserved = (total - active) - pending_invitation_capacity`
- If `unreserved > 0`:
  → UI shows plans ready for purchase for everyone.
- If `unreserved <= 0`:
  → UI hides purchase buttons. Shows "Join Waitlist" button, and underneath it
a link: "Have an invite code? Click here" which reveals the code input box.
After input, the UI sets `?invite_code=XXX` in the URI and re-calls `GET
/admission/api/v1/status?invite_code=XXX` with the code attached.
- The admission API may also return the current user position in the waitlist

### Flow 3: Join Waitlist
User clicks "Join". UI calls `POST /admission/api/v1/waitlist`.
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
- Picks the best host: `SELECT host FROM AdmissionHost WHERE status='online'
AND total - used >= 1 ORDER BY used ASC LIMIT 1`.
* the old `zones_to_try` acts as a fallback when Admission service is down.

## Cross-Service Changes (Billing)

### 1. New column: `bonus JSONB` on `BillingSubs` Stores invite code perks per
subscription. Billing reads it as quota overrides (e.g. `effective_trial_hours
= plan.monthly_quota__trial_hours + bonus.trial_hours_addition`).

### 2. Redeem Code (existing subscribers) User already has an active
subscription and wants to apply a new invite code. UI calls `POST
/admission/api/v1/redeem { invite_code }` (authenticated).
- **Admission API**: atomically validate + increment the invite code (same
single-query pattern as Flow 4).
- Calls Billing internal API to **merge** the bonus into the user's existing
`BillingSubs.bonus` JSONB (additive — e.g. `trial_hours_addition += 164`, not
overwrite).
