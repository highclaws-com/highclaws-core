# Updating Stripe Pricing

For initial Stripe catalog configuration, supported lookup keys, and quota
metadata attributes, refer to the Stripe setup documentation in
[`app/billing/README.md`](../app/billing/README.md#stripe-setup).

Stripe Price amounts are immutable. To change pricing or quota:

1. Create a new Price in Stripe.
2. Archive the old Price.
3. Move the old Price's stable `lookup_key` to the new Price.
4. Update the Stripe Product's quota metadata if needed.
5. Restart the billing service:

```sh
sudo docker service update --force swarm-1_billing
```

Billing synchronizes active Stripe products and prices into `BillingPlans` at
startup. Existing subscriptions keep their historical plan row, while the new
row receives the lookup key and becomes available for new purchases.

Every active Price under an active billing Product must have a `lookup_key`.

Verify the synchronization:

```sh
sudo docker service logs --tail 50 swarm-1_billing
```

Look for:

```text
Successfully seeded billing plans from Stripe.
```

No database changes, full stack redeploy, or billing worker restart are needed.
