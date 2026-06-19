# Billing TODO

## Subscription Lifecycle

- Bootstrap every user with a free-plan `BillingSubs` row.
- Seed free and paid plans deterministically.

## Payment Provider

- Add payment provider callback/webhook handlers.
- Make webhook processing idempotent.
- Store enough provider identifiers/events to safely retry and audit callbacks.

## Quota Enforcement

- Ensure the VPS provision service compares returned `vps_unit` against current active VPS count.
- Add resource-kill logic when closed usage shows a user is over quota.
- Increment `used_quota__trial_hours` as VPS/runtime is consumed.
