# Billing And Quota

This document describes how billing state is stored and how the system
maintains quota for storage and compute.

## Two Independent Storage Limits

Storage has two limits that must not be confused:

| Limit | What it controls | Renews monthly? |
|---|---|---|
| S3 dollar budget (`monthly_quota__s3_cents`) | Backup storage and operation cost within one billing period | Yes |
| Storage slots (`total_vps_units`) | How many backups a user may keep: running sandbox units + orphan backups | No; follows the current subscription |

**S3 dollar budget.** Each billing period starts with a fresh budget and fresh
usage counters. Cost incurred in October belongs to October; it is not carried
into November. A user who has used up the budget can still keep existing
backups; new backups are skipped until the next period.

**Storage slots.** A running sandbox uses its tier's `vps_unit` slots, and
each orphan backup uses one slot:

```text
running sandbox units + orphan backups <= total_vps_units
```

With `total_vps_units = 3` and 1-unit sandboxes, valid states include
3 running + 0 orphan, 2 running + 1 orphan, and 0 running + 3 orphan. A
2-unit sandbox uses 2 slots while running and leaves a 1-slot orphan backup
when deleted with its backup preserved.

**Dead users.** After a user's VPS resources are deleted, their orphan backups
are the only remaining ongoing sandbox cost. Orphan backups are deleted when
the user loses entitlement: `total_vps_units` is `0` (no `active` or `trialing`
subscription) or the free trial is exhausted. The S3 dollar budget is never
used to decide whether a backup may be retained.

## Enforcement Goal And Accepted Gaps

**Goal: the S3 bound is not a mathematically exact bound. It only prevents
massive abuse.** Every entitled user's R2 cost must stay within a small,
fixed multiple of what they pay. Gaps that exceed the budget by at most such
a multiple are accepted to keep the code simple. Gaps that allow unbounded
growth are not.

The following gaps are known and accepted under this goal. The examples use
a user with 2 slots, so their S3 budget is $2.00 per month.

### 1. Orphan backups are not counted after renewal

Each billing period's stats file starts empty, and only a running sandbox
writes its own bucket's stored size. An orphan backup has no running sandbox,
so from the next period on it counts as $0, although R2 still bills it.

| Month | In R2 | R2 bills | Budget check counts |
|---|---|---|---|
| October | A running | $1.90 | $1.90 |
| November | A orphan + B running | $3.80 | $1.90 (B only) |

**Why accepted:** an orphan cannot grow after its sandbox is deleted, and it
was within budget at its last backup. The number of orphans is capped by
paid slots. Worst case is about `slots × budget`, the same multiple as the
VPS units the user pays for. Orphans are deleted once the user loses
entitlement, so the cost ends when payment ends.

### 2. Deleted buckets keep counting until renewal

A bucket's stored size stays in the period's stats file after the bucket is
deleted. For example, deleting sandbox A ($1.50) without preserving its
backup and creating sandbox B ($1.00) counts $2.50, so B's backups are
skipped until the next period although R2 now bills only $1.00.

**Why accepted:** this only overcounts, so it cannot increase R2 cost. The
worst case is skipped backups for the rest of the period; no data is lost.

### 3. Downgrades do not remove excess orphan backups

Slots are enforced only when creating a sandbox. A user who downgrades from
3 units to 1 keeps 3 orphan backups until they lose entitlement, but cannot
create a sandbox until running sandbox units plus orphan backups fit within 1.

**Why accepted:** the excess is bounded by slots the user previously paid
for, cannot grow, and is deleted when entitlement ends.

### 4. A deleting sandbox briefly frees its slot

While a sandbox is `deleting`, it no longer counts as running, and its
preserved bucket does not count as an orphan until deletion finishes. A user
can create one extra sandbox during that window and end up one backup over
their slots.

**Why accepted:** each deletion allows at most one extra backup, the window
is short, and it never repeats without the user paying for the sandboxes
involved.

### 5. Concurrent backups can briefly exceed the budget

Each sandbox checks the budget before syncing, outside the stats lock. Two
sandboxes with $0.10 left can each pass an $0.08 check and together spend
$0.16.

**Why accepted:** the overshoot is at most one backup per sandbox, and the
next backup sees the saved usage and is skipped.

### 6. A failed renewal payment deletes backups

Stripe's `past_due` status (card retries after a failed renewal) is not
entitled, so `total_vps_units` becomes `0`. Within minutes, sandboxes are
deleted and their orphan backups are deleted too, even if the user fixes
the card the next day.

**Why accepted:** this errs toward lower cost. It is a product decision,
not an abuse risk.

## Billing State

Billing state is centered around three tables created by `app/billing/main.py`.

`BillingPlans` stores Stripe-backed prices and their quota entitlements:

- `name`: stable plan name copied from the Stripe Price `lookup_key`.
- `monthly_quota__trial_hours`: free-plan VPS trial duration. `NULL` means no
free-trial hour limit applies.
- `monthly_quota__s3_cents`: monthly S3 budget in cents.
- `active_usage_bar__vps_unit`: active VPS unit quota per subscription
quantity.
- `price_internal_key`: the current Stripe lookup key used by the UI.
- `paygate_price_id`: the exact Stripe Price ID.

When a lookup key moves to a new Stripe Price, the old row remains with a
`NULL` `price_internal_key` and a new row receives the lookup key.

`BillingSubs` stores the user's current Stripe subscription state:

- `uid`: application user id.
- `plan_id`: current effective plan.
- `intended_plan_id`: plan the user selected.
- `quantity`: entitlement multiplier.
- `paygate_status`: Stripe subscription status.
- `cycle_start`, `cycle_end`: active billing cycle window.
- `paygate_cache`: cached Stripe subscription payload.
- `trial_started_at`: account trial clock, preserved across cancellation,
re-subscription, and billing-period changes.

`BillingUsage` stores per-cycle usage state:

- `sub_id`: owning subscription.
- `month_start`, `month_end`: usage period boundaries.
- `period_closed_at`: set after the period is closed.
- `used_quota__s3_cents`: last refreshed storage usage cost.
- `used_quota__model_tokens`: accumulated token counters keyed by
`provider/model_id`.
- `last_token_activity_at`: when the billing worker last added model tokens
to this period.
- `last_code_redeemed_at`: when the user last redeemed an invite code in this
period.
- `model_quota_dollars_addition`: extra model quota dollars for this period,
from invite codes and purchased model packages.

Stripe webhook handling calls `upsert_subscription()` when checkout completes
or a subscription changes. That function saves `BillingSubs`, calls
`quota_rolling()`, closes old open usage periods, upserts the current
`BillingUsage` row, and publishes the current S3 quota file.

Quota APIs consider two different status sets:

| Set | Statuses | Used by |
|---|---|---|
| `ENTITLED_STATUSES` (`app/billing/main.py`) | `active, trialing` | `GET /api/v1/quota/storage`, `GET /api/v1/quota/vps`, `GET /api/v1/quota/vps/free-trial-usage`, the trial heartbeat, and the published S3 budget |
| `LIKELY_ACTIVE_STATUSES` (`app/billing/quota.py`) | `active, trialing, past_due` | `GET /api/v1/quota/free-model`, the model key sync in `app/billing/worker.py`, and `POST /api/v1/model-package` |

For example, a `past_due` user gets `0` storage budget and `0` VPS units, but
keeps their model quota and model keys.

A `canceled` subscription is in neither set. `upsert_subscription()` then also
closes the current `BillingUsage` period and revokes all the user's model keys.

## S3 Storage Quota Maintenance

Billing and the sandbox backup service exchange quota state through the
`sandbox-usage` bucket:

```text
user{uid}/quota.json
user{uid}/sub-{sub_id}_{month_start_as_YYYYMMDDTHHMMSSZ}-stats.json
```

When a subscription changes, billing rolls the `BillingUsage` period. For an
open period it publishes `quota.json` with the subscription id, UTC period
boundaries, and budget. The budget is `monthly_quota__s3_cents * quantity` for
an entitled subscription and `0` otherwise.

Each sandbox has a `JFS_S3_KEY_NAME` of
`user{uid}-{provision_id}`. `app/sandbox_bkup/backup.py` extracts `user{uid}`,
reads the shared quota, and skips the backup when the file is missing or
invalid. It runs an `rsync` dry run, adds the projected file, byte, deletion,
and stored-size metrics to the period stats, and estimates R2 storage and
write-operation cost. A projection above the budget skips the real sync.

After a successful sync, the backup service uploads JuiceFS metadata and
updates the shared period stats with an S3 lock to avoid lost updates from
concurrent sandboxes. The stats object includes the accumulated raw metrics
and their `used_s3_cents` estimate.

Counters (`transferred_files`, `transferred_bytes`, `deleted_entries`) are
summed across all sandboxes of the user. Gauges (`total_files`,
`total_bytes`) are kept per `JFS_S3_KEY_NAME`, so each backup replaces only
its own entry; storage cost sums `total_bytes` across all entries:

```json
{
  "transferred_files": 12,
  "transferred_bytes": 3400,
  "deleted_entries": 1,
  "total_files": {"user5-A": 30, "user5-B": 20},
  "total_bytes": {"user5-A": 30, "user5-B": 20},
  "used_s3_cents": 1
}
```

A deleted sandbox's gauge entry stays until the period ends, so its stored
bytes keep counting toward that period's usage.

`app/billing/worker.py` polls open current periods every
`BILLING_S3_USAGE_REFRESH_INTERVAL_SECONDS` (default `60`) in batches of
`BILLING_S3_USAGE_REFRESH_BATCH_LIMIT` (default `100`). It copies
`used_s3_cents` from each stats object into
`BillingUsage.used_quota__s3_cents`; a missing object means zero usage.

The user-facing storage quota API is `GET /api/v1/quota/storage`. It returns:

- `total_quota_s3_cents`
- `used_s3_cents`
- `quantity`

## Shared Model Quota

Usage is counted in the model pool, not in the sandbox. Every second the billing
worker pops each model pool replica's usage queue, sums the tokens per key, and
adds them under one row lock to the key's `ModelKeys.used_model_tokens` and to
the user's open `BillingUsage.used_quota__model_tokens`:

```json
{
  "provider/model_id": {
    "input_tokens": 100,
    "cache_read_tokens": 40,
    "cache_write_tokens": 10,
    "output_tokens": 20
  }
}
```

The model name is the alias the client requested, e.g. `highclaws/pool-flash`.
Deleting a sandbox keeps its usage, because the counters live in the database.

`secrets/models/pricing.json`, mounted at `/models` and applied with
`hc admin deploy --model-listing`, defines dollar-per-million-token prices; its
`_` entry is the fallback for models without an explicit entry. Cache read and
write tokens fall back to the input price when a model has no cache price.
`GET /api/v1/quota/free-model` returns the used amount and the quota; the
remaining quota is:

```text
quota_per_plan_quantity[intended plan name] × subscription quantity
  + BillingUsage.model_quota_dollars_addition × 1,000,000
  - user usage
```

`model_quota_dollars_addition` defaults to zero and is measured in dollars. It
is stored on the open `BillingUsage` row, so it applies to the billing period it
was granted in and does not repeat after renewal. An invite code and a model
package purchase both add their dollars and keep usage, e.g. a code worth 5
turns an addition of 10 into 15, and buying 7 then turns it into 22. A new
period starts with an addition of `0`, e.g. a 100-dollar code redeemed in
October gives nothing in November; November's quota is the plan part alone.

`scripts/update_models.py` writes `quota_per_plan_quantity` from
`MODEL_TOKENS_MONTHLY_USD`, which is deployment configuration, not a fixed
value.

A one-time plan such as `free_trial` has no next period. Checkout backs it with
a Stripe subscription created with `cancel_at_period_end=True`. When that
period ends, Stripe cancels it, `upsert_subscription()` closes the period and
revokes the user's model keys, and `GET /api/v1/quota/free-model` returns a
quota of `0`. It does not fall back to the plan part.

Billing enforces this quota in the model pool: the key sync leaves out keys of
users whose usage has reached it, so the pool rejects their requests, and adds
them back once the quota has room again (see `docs/ModelPool.md`). Sandboxes
keep the same key throughout. `GET /api/v1/quota/free-model` returns the raw
model-usage JSON.

## Model Package Purchase

`POST /api/v1/model-package` with `amount_dollars` (whole dollars, at least 1)
sells extra model quota for the current billing period. Paying 10 with
`MODEL_PACKAGE_MULTIPLIER=1.2` grants 12; paying 7 grants 8.

1. Billing requires an active-like subscription with an open billing period
   that has not ended, and returns a Stripe Checkout URL for a one-time USD
   payment. The usage row id and the granted dollars are stored in the Checkout
   metadata.
2. When the payment is paid, the Checkout webhook inserts a
   `BillingModelPackages` row keyed by the Checkout session id, so a redelivered
   webhook grants the dollars only once.
3. It adds the granted dollars to that usage row's
   `model_quota_dollars_addition`. If that period has ended by then, it refunds
   the payment instead.
4. A user who had run out can use models again after the next key sync, within
   `MODEL_POOL_KEY_REFRESH_INTERVAL_SECONDS` (30 seconds).

Unused package dollars expire with the billing period.

## VPS Compute Quota Maintenance

VPS quota is enforced both when provisioning starts and by a background
reconciliation worker.

The base compute entitlement comes from
`BillingPlans.active_usage_bar__vps_unit * BillingSubs.quantity`. Billing
exposes this through `GET /api/v1/quota/vps` as `total_vps_units`.

Free-tier plans can also have a time-limited VPS trial. Billing exposes free
trial state through `GET /api/v1/quota/vps/free-trial-usage`. This endpoint
only applies to active zero-price plans with a trial-hour limit:

```sql
plan.price_cents = 0 AND plan.monthly_quota__trial_hours IS NOT NULL
```

It returns:

- `month_trial_started_at`
- `monthly_trial_seconds`
- `trial_used_seconds`
- `trial_exhausted`

If a user starts a four-hour trial at noon, it ends at 4 p.m., even if they
stop or delete the sandbox. Canceling and subscribing again does not give
them another four hours. They can start another trial 30 days after noon
on the original start date. For trials longer than 30 days, they must wait
until that trial ends.

`BillingSubs.trial_started_at` records when the trial started. If the user has
other accounts linked by email, billing checks those accounts too and uses
the earliest start that is still within the waiting period. The API returns
this time as `month_trial_started_at`.

Redeeming an admission code clears the trial start time of this user and of
every account linked to it by email. For example, if account A started
yesterday and the user redeems a code on account B with the same email, both
A's and B's start times are cleared, so B's next heartbeat starts a new trial.

Paid plans do not match that query, so paid users are not affected by
free-trial exhaustion even if they upgraded mid-cycle.

The free-trial clock is started through `POST
/internal/vps/trial-heartbeat/{uid}`. The heartbeat only applies to active
zero-price plans with a trial-hour quota. For example, if a four-hour trial
started on September 1 at noon, another heartbeat on September 2 does not
change `BillingSubs.trial_started_at` or grant more time. This also applies
if the September 1 trial was started on another account linked by email.
After October 1 at noon, a heartbeat can record a new start time. Redeeming
a code resets the start times of the redeeming account and its email-linked
accounts, as described above.

If two heartbeats arrive together, the database update checks the saved start
time again. Once the first heartbeat saves a new start, the second leaves it
unchanged.

Provision-time enforcement lives in `app/rq_provision/billing_enforcer.py` and
is called from sandbox creation in `app/rq_provision/main.py` for users other
than UID `0`.

Before creating a sandbox, provisioning:

1. Calls `GET /api/v1/quota/vps`.
2. Calls `GET /api/v1/quota/vps/free-trial-usage`.
3. Denies creation if total VPS units are `0` or the free trial is exhausted.
4. Sends a trial heartbeat after quota is accepted.
5. Uses `guard_units()` to prevent concurrent over-allocation.

`guard_units()` takes a Postgres advisory transaction lock, sums active sandbox
`vps_unit` values for the user, and rejects the request if the new sandbox
would exceed `total_vps_units`. The `Sandbox` row, including its `vps_unit`, is
inserted in the same transaction, so a concurrent request sees the real size
of a just-created sandbox rather than the column default of 1. Failed and deleting sandboxes do not count,
e.g. a user can create a new sandbox right after deleting one.
It also counts orphan buckets: running units plus orphan buckets may not
exceed `total_vps_units`, e.g. with 1 unit and 1 orphan bucket, a new sandbox
must recover that orphan (`bkt_quota_exceeded`). Deleting with
`preserve_bkt=true` keeps this total.

UID `0` (gateway bootstrap) bypasses billing checks. UID `1` (admin) is
billed like any other user; it owns the shared model pool, not sandboxes, and
is not expected to create any.

Background enforcement also lives in `app/rq_provision/billing_enforcer.py`. It
runs as a plain loop and waits `VPS_BILLING_ENFORCER_POLL_SECONDS` (default
`60`) after each cycle ends before starting the next.

Each cycle finds users other than UID `0` with active `Sandbox` and
`ProvisionVPS` rows.
For each user, it re-reads that user's sandboxes right before enforcing, sends
a free-trial heartbeat and then reconciles actual VPS usage. For example, if a
cycle starts at 12:00 and reaches uid 42 at 12:40, it uses uid 42's sandboxes
as of 12:40, not 12:00.

Reconciliation deletes sandboxes when:

- The free trial is exhausted: all sandboxes are deleted with
  `preserve_bkt=True`, so their buckets become orphan backups.
- Active VPS units exceed the user's current `total_vps_units`: excess
  sandboxes are deleted with `preserve_bkt=True`, so their buckets become
  orphan backups. The enforcer goes from the oldest sandbox to the newest. It
  keeps a sandbox if it still fits in the quota, and deletes it otherwise.
  Example: the quota is 2 and the sandboxes, from newest to oldest, use 1, 2
  and 1 units. The two 1-unit sandboxes are kept and the 2-unit sandbox is
  deleted.

Each cycle also deletes orphan backups older than `ORPHAN_BKT_RETENTION_DAYS`
(default `30`) of users who have lost entitlement: `total_vps_units` is `0` (no
`active` or `trialing` subscription) or the free trial is exhausted. A user who
still has entitlement keeps their orphan backups.

Background enforcement only inspects sandboxes whose `Sandbox` and
`ProvisionVPS` rows are both live (not `deleted`, `deleting` or `failure`),
and leaves failed or deleting sandboxes for the user to delete or retry.
Deleting a sandbox whose creation is still running returns `409`; the
enforcer logs it and retries on its next cycle.

Storage-slot enforcement is intentionally loose: it is strict only when
creating a sandbox. For example, a user who downgrades from 3 units to 1 can
keep 3 orphan backups until they lose entitlement; they cannot create a new
sandbox until running sandbox units plus orphan backups fit within 1.

If the free-trial usage API cannot be reached or returns an invalid response,
reconciliation fails open for existing sandboxes: it skips deletion for that
user until billing state can be confirmed successfully.
