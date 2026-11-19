# Billing

FastAPI billing service for Stripe-backed plans, subscriptions, usage periods, and quota checks.

## Important Environment Variables

- `DB_URL`: Postgres connection string.
- `JFS_S3_ENDPOINT`: S3-compatible endpoint URL.
- `AWS_ACCESS_KEY_ID`: S3 access key.
- `AWS_SECRET_ACCESS_KEY`: S3 secret key.
- `STRIPE_SECRET_KEY`: Stripe secret key.
- `STRIPE_WEBHOOK_SECRET`: Stripe webhook signing secret.
- `STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY`: Stripe product metadata key for trial-hours quota.
- `STRIPE_METADATA_S3_CENTS_QUOTA_KEY`: Stripe product metadata key for S3 cents quota.
- `STRIPE_METADATA_VPS_UNIT_QUOTA_KEY`: Stripe product metadata key for VPS unit quota.
- `MODEL_POOL_PROVIDER`: provider prefix of `pricing.json` keys (e.g. `highclaws` for `highclaws/foo`).
- `MODEL_PRICING_PATH`: model price file, default `/models/pricing.json` (`secrets/models/` mounted read-only).
- `MODEL_PACKAGE_MULTIPLIER`: model quota dollars granted per dollar paid for an extra model package, e.g. `1.2`.

## Main APIs

- `POST /api/v1/plan/{plan_id}`: select, upgrade, downgrade, or checkout a plan.
- `POST /api/v1/model-package`: checkout extra model quota for the current billing period (see `docs/BillingAndQuota.md`).
- `POST /webhook/stripe`: Stripe webhook endpoint.
- `GET /api/v1/subscription`: current subscription, plan, usage, and cached Stripe subscription.
- `GET /api/v1/quota/vps`: total VPS units available for a user.
- `GET /api/v1/quota/vps/free-trial-usage`: rolling 30-day wall-clock free-trial VPS usage for a user.
- `POST /internal/vps/trial-heartbeat/{uid}`: starts the user's trial timer when a VPS is actively used, unless the rolling trial is exhausted.
- `GET /api/v1/quota/storage`: total S3 quota cents and current usage for a user. This monthly dollar budget renews each billing period; it does not limit how many backups a user may keep (see `docs/BillingAndQuota.md`).

User-facing API calls identify the user with the `X-User-Uid` header.

## One-Time Payment Model

The unusual part of this service is that one-time Stripe payments are converted into non-renewing Stripe subscriptions.

`_equivalent_recurring_plan()` is the key function for this flow. When a user completes Checkout in `payment` mode, the webhook handler:

1. Takes the selected one-time `BillingPlans.id` from Stripe Checkout metadata.
2. Finds a recurring `BillingPlans` row with the same price and quota entitlements.
3. Credits the one-time payment amount to the Stripe customer balance.
4. Creates a Stripe subscription for the equivalent recurring price.
5. Sets `cancel_at_period_end=True` so the subscription behaves like a one-cycle, non-renewing purchase.
6. Saves the subscription locally and assigns quota for the billing period.

The recurring match uses these fields:

- `price_cents`
- `monthly_quota__trial_hours`
- `monthly_quota__s3_cents`
- `active_usage_bar__vps_unit`

The Stripe catalog should contain only one recurring price for each one-time
price/quota combination.

When a lookup key moves to a new Stripe Price, billing clears the old
`BillingPlans.price_internal_key` and inserts the new row under the lookup key.
Existing subscriptions continue to reference the old row.
`BillingPlans.name` also stores the lookup key so historical plans retain their
display name.

## Stripe Setup
1. Create a Stripe sandbox for testing, or directly set the production account up.
2. Settings -> Business -> business-details tab -> ensure business website is ready for review
3. Settings -> Payments -> payment-methods tab -> enable [cards, Alipay, Apple Pay, Google Pay]
4. Product catalog -> Add the products and prices:
    * Free Trial, one-off (user-facing) and monthly (under hood), 0$
    * One Month Trial, one-off, flat rate, X$ per unit
    * Sandbox Go, unit label "sandbox", recurring monthly, X$ per unit
    * Under Sandbox Go, add another pricing: recurring yearly, Y$ per unit
5. For each product, add quota to the product metadata:
    * `quota_hours: 4` (free trial)
    * `capacity_vps_units: 1`
    * `quota_s3_cents: 100`
6. For each price, set a stable `lookup_key`:
    * one of `free_trial`, `standard`, `one_month_trial`, `yearly`
    * use one-off Stripe price for `free_trial`, as it does not require entering payment info
   When the amount or quota changes, create a new Stripe Price, archive the old
   Price, and move its lookup key to the new active Price before redeploying
   billing.
7. Developers -> Webhook -> point the following events to `https://DOMAIN/billing/webhook/stripe`:
    * `checkout.session.completed`
    * `checkout.session.async_payment_succeeded`
    * `checkout.session.async_payment_failed`
    * `customer.subscription.updated`
    * `customer.subscription.deleted`
    * `customer.updated`
    * `invoice.created`
8. Settings -> Billing -> Customer portal
    * Enable next generation portal experience
    * In Subscription: allow customer to switch plans, and to change quantity; and select plans
    * at the same page, When customers change plans or quantities: "Prorate charges and credits"
    * Products: click "Find a product…" and pick the product of every paid recurring plan.
    * Under each product's name, click the small "Quantity min of 1 and max of 5" text and set max to `MAX_COMPUTE_UNITS`.

> [!IMPORTANT]
> Do this again whenever you change `MAX_COMPUTE_UNITS` or a plan's Stripe price.
> Otherwise "Change quantity" on the pricing page fails with "request failed".

## Test
```sh
export STRIPE_WEBHOOK_SECRET=whsec_xxx
docker compose up --build
```

and visit `https://localhost:8443/test/checkout.html`

To test webhook events:
```sh
stripe_cli="docker run --net host -v /tmp/stripe-temp-config:/root/.config -it stripe/stripe-cli:latest"
$stripe_cli login
$stripe_cli listen --skip-verify --forward-to https://localhost:8443/webhook/stripe -e \
  checkout.session.completed,customer.subscription.updated,customer.subscription.deleted,customer.updated
# run docker compose with updated STRIPE_WEBHOOK_SECRET and manually checkout or use CLI to trigger:
$stripe_cli trigger checkout.session.completed
```

To test querying quota (the only APIs not covered by html tests):
```sh
curl -k https://localhost:8443/api/v1/quota/vps
curl -k https://localhost:8443/api/v1/quota/storage
```

To mock S3 usage:
```sh
docker exec -it billing-test_billing-1 \
    python quota.py --uid 123 --used-s3-cents 99
```

To delete a test user billing data, first go to Stripe Dashboard -> Customers -> Delete that customer.
And then use pgweb to delete associated database data rows:
```sql
DELETE FROM "BillingSubs" WHERE uid = xxx;
```

To nuke all billing tables,
```sql
DROP TABLE IF EXISTS
  "BillingPlans",
  "BillingSubs",
  "BillingUsage",
  "ModelKeys",
  "BillingBlockedEmail"
CASCADE;
```
and then you have to re-deploy and create tables:
```sh
git pull && \
docker compose -f swarm_service.yml build && \
docker service update --force swarm-1_billing
```
