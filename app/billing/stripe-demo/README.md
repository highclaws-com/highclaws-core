# Stripe Checkout Demo

Edit test keys and prices in `docker-compose.yml`.

Run:

```bash
docker compose up --build
```

Open:

```text
https://localhost:8443/pay/checkout.html
```

Customer lookup:

```text
https://localhost:8443/pay/portal.html
```

Testing webhook using CLI:

```sh
stripe_cli="docker run --net host -v /tmp/stripe-temp-config:/root/.config -it stripe/stripe-cli:latest"
$stripe_cli login
$stripe_cli listen --forward-to http://localhost:4242/pay/webhook/stripe
# in another Shell session:
$stripe_cli trigger payment_intent.succeeded
```
