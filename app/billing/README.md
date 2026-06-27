# Billing

FastAPI billing service for Stripe-backed plans, subscriptions, usage periods, and quota checks.

## Important Environment Variables

- `DB_URL`: Postgres connection string.
- `S3_ENDPOINT`: S3-compatible endpoint URL.
- `AWS_ACCESS_KEY_ID`: S3 access key.
- `AWS_SECRET_ACCESS_KEY`: S3 secret key.
- `STRIPE_SECRET_KEY`: Stripe secret key.
- `STRIPE_WEBHOOK_SECRET`: Stripe webhook signing secret.
- `STRIPE_METADATA_TRIAL_HOURS_QUOTA_KEY`: Stripe product metadata key for trial-hours quota.
- `STRIPE_METADATA_S3_CENTS_QUOTA_KEY`: Stripe product metadata key for S3 cents quota.
- `STRIPE_METADATA_VPS_UNIT_QUOTA_KEY`: Stripe product metadata key for VPS unit quota.

## Main APIs

- `POST /api/v1/subscription/plan/{plan_id}`: select, upgrade, downgrade, or checkout a plan.
- `POST /api/v1/paygate/webhook`: Stripe webhook endpoint.
- `GET /api/v1/subscription`: current subscription, plan, usage, and cached Stripe subscription.
- `GET /api/v1/quota/vps/{uid}`: total VPS units available for a user.
- `GET /api/v1/quota/storage/{uid}`: total S3 quota cents and current usage for a user.

## Stripe Setup
1. Create a Stripe sandbox for testing, or directly set the production account up.
2. Settings -> Business -> business-details tab -> ensure business website is ready for review
3. Settings -> Payments -> payment-methods tab -> enable [cards, Alipay, Apple Pay, Google Pay]
4. Product catalog -> Add a product (Plan rows are immutable, you need to change pricing or quotas by creating a new product in the future):
    * Free Trial, one-off, 0$ (For easy program: add a monthly pseudo plan here as well)
    * One Month Trial, one-off, flat rate, 5.99 USD per unit
    * Sandbox Go, unit label "sandbox", recurring monthly, 5.99 USD per unit
    * Under Sandbox Go, add another pricing: recurring yearly, 60 USD per unit
5. For each product, add quota to the metadata:
    * `quota_hours: 4` (free trial)
    * `capacity_vps_units: 1`
    * `quota_s3_cents: 100`
6. Developers -> Webhook -> add the following events:
    * `checkout.session.completed`
    * `customer.subscription.updated`
    * `customer.subscription.deleted`
    * `customer.updated`
7. Settings -> Billing -> Customer portal
    * Enable next generation portal experience
    * In Subscription: allow customer to switch plans, and to change quantity; and select plans
    * at the same page, When customers change plans or quantities: "Prorate charges and credits"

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
$stripe_cli listen --skip-verify --forward-to https://localhost:8443/api/v1/paygate/webhook -e \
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
