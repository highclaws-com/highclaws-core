# Billing TODO

## Rollover Worker

- Implement `query_s3_usage_cents` in `worker.py`.
- Implement `publish_s3_quota_file` in `worker.py`.
- Add resource-kill logic when closed usage shows a user is over quota.
- Apply `pending_plan_id` at the correct billing cycle boundary, then clear it.
- Decide how to handle failures after quota file publish but before DB commit; publishing should be idempotent.

## Subscription Lifecycle

- Bootstrap every user with a free-plan `BillingSubs` row.
- Create the initial `BillingUsage` row when a subscription is created.
- Seed free and paid plans deterministically.
- Handle subscription changes by setting `pending_plan_id` when the change should apply next cycle.
- Handle immediate plan changes if needed later.

## Payment Provider

- Add payment provider callback/webhook handlers.
- Make webhook processing idempotent.
- Store enough provider identifiers/events to safely retry and audit callbacks.

## Quota Enforcement

- Ensure the VPS provision service compares returned `vps_unit` against current active VPS count.
- Increment `used_quota__trial_hours` as VPS/runtime is consumed.
- Ensure sandbox-side S3 enforcement fails closed or refreshes quota if `quota.json` is missing or expired.
- Keep user code from modifying quota files or bypassing sandbox-side S3 enforcement.

## Operations

- Add minimal admin/manual repair tools for billing state.
- Keep audit history for plan changes, quota kills, provider events, and worker actions.
