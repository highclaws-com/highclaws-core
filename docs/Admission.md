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
| `total_vps_unit` | INT | total compute units available |
| `active_vps_unit` | INT | sum of vps_units currently running |
| `status` | TEXT | `online`, `offline` |

### 2. `AdmissionQueue`
Tracks user admission state. One row per user.
| Column | Type | Notes |
|---|---|---|
| `uid` | INT PK | one entry per user |
| `priority` | INT DEFAULT 0 | higher priority jumps the line |
| `reach_out_count` | INT DEFAULT 0 | how many times they've been emailed |
| `created_at` | TIMESTAMPTZ | queue position |

### 3. `InviteCode`
Admin-created marketing codes OR system-generated waitlist access codes.
| Column | Type | Notes |
|---|---|---|
| `code` | TEXT PK | e.g. `EARLY-BIRD-2026` or `WTL-XYZ` |
| `uid` | INT nullable | tied to a user if it's a waitlist code |
| `bonus` | JSONB | e.g. `{"limited_plans": ["free_tier"], "trial_hours_addition": 164}` |
| `priority_boost` | INT DEFAULT 0 | if set, bumps waitlist priority |
| `max_uses` | INT DEFAULT 1 | |
| `used_count` | INT DEFAULT 0 | |
| `expires_at` | TIMESTAMPTZ | |
| `created_at` | TIMESTAMPTZ | |


## Core Flows

### Flow 1: Queue Worker
Runs every 30s. Manages both hardware polling and waitlist progression automatically.

1. **Hardware Sync**: Poll providers (Proxmox, GCE), update `AdmissionHost.active_vps_unit`.
2. **Admit New Users (Release Batch)**:
   - Check if a batch is currently active: `pending_units = COUNT(*) FROM InviteCode WHERE expires_at > now()`
   - If `pending_units > 0`: **Do nothing.** Wait for the current batch to fully resolve (expire or checkout).
   - If `pending_units == 0`: The previous batch is done.
     - `available_units = sum(total_vps_unit - active_vps_unit) - ORGANIC_RESERVE` (hyperparameter to leave spots open for organic sales)
     - If `available_units > 0`:
       - Pick top `N = available_units` users from `AdmissionQueue` (using a black-box ordering policy):
         `SELECT uid FROM AdmissionQueue ORDER BY (some black-box magic here), created_at ASC LIMIT N`
       - For each picked user:
         - Generate code, `INSERT INTO InviteCode (code, uid, expires_at = now() + 24h)`
         - `UPDATE AdmissionQueue SET reach_out_count = reach_out_count + 1 WHERE uid = user.uid`
         - Call Auth API `POST /internal/email/send` to notify them: "Your spot is ready! Use code XYZ within 24h to checkout."

### Flow 2: Global UI Status Check
User loads the plans page. UI calls `GET /admission/api/v1/status` (Unauthenticated).

- Calculate: `unreserved = (total - active) - pending_codes`
- If `unreserved > 0`:
  → Return `{ organic_open: true }`. UI shows plans ready for purchase for everyone.
- If `unreserved <= 0`:
  → Return `{ organic_open: false }`. UI hides purchase buttons. Shows "Join Waitlist" button, and underneath it a link: "Have an invite code? Click here" which reveals the code input box.

### Flow 3: Join Waitlist
User clicks "Join". UI calls `POST /admission/api/v1/waitlist`.
- UPSERT `AdmissionQueue (uid)`.
- User is now in line.

### Flow 4: Validate Invite Code (UI)
User clicks "Apply" on their code. UI calls `POST /admission/api/v1/invite/validate { code: "XYZ" }`.
- API validates expiry, uses, and `uid` match.
- Returns `{ valid: true, limited_plans: ["free_tier"] }` → UI unhides and enables checkout buttons selectively for the applicable plans.

### Flow 5: Plan Purchase
User switches plan or checks out. UI calls Billing API: `POST /api/v1/plan/switch` (optionally with `invite_code: "EARLY-BIRD-2026"`).
- **Billing API**: calls Admission internal API `POST /internal/checkin {uid, invite_code}`.
- **Admission API**:
  - If `invite_code` provided: validates it (checks `expires_at`, `max_uses`), increments `used_count`. *(Note: This validation and increment MUST be atomic to prevent double-redeeming).*
  - If NO code: blindly goes ahead and allows the organic checkout (if capacity runs out, `rq_provision` will abort as a hard stop).
  - **Crucial step**: DELETES the user from `AdmissionQueue` so they no longer hold a waitlist spot.
  - Returns `{ allowed: true, bonus: {...} }`.
- **Billing API**: Saves the `bonus` logic (e.g. extending trial hours) and completes checkout.

### Flow 6: Provisioning (rq_provision integration)
User clicks "Create Sandbox". `rq_provision` calls `GET /admission/api/v1/admit?vps_unit=1`.
- `rq_provision` already validated quota via `billing_enforcer`. However, it needs to request Admission to:
- Picks the best host: `SELECT host FROM AdmissionHost WHERE status='online' AND total_vps_unit - active_vps_unit >= 1 ORDER BY active_vps_unit ASC LIMIT 1`.
