# Legal Pages Deployment Reminder

## 1. Publish the legal repository

```bash
cd app/legal
git add -A
git commit -m "Update legal policies"
git push origin master
```

Open `highclaws-com/legal` on GitHub and check:

```text
Actions
-> pages build and deployment
-> Conclusion: success
```

Verify that both URLs return `200`:

```bash
curl -I https://highclaws-com.github.io/legal/terms/
curl -I https://highclaws-com.github.io/legal/privacy/
```

Always use the trailing `/`.

Record the updated submodule commit in `highclaws-core`:

```bash
cd ../..
git add app/legal
git commit -m "Update legal submodule"
git push
```

## 2. Configure the custom domain

In Cloudflare DNS, configure:

| Type | Name | Target | Proxy status |
| --- | --- | --- | --- |
| CNAME | `legal` | `highclaws-com.github.io` | DNS only |

In `highclaws-com/legal`:

```text
Settings
-> Pages
-> Custom domain
-> legal.highclaws.com
-> Save
```

Wait for the DNS check and TLS certificate, then enable **Enforce HTTPS**.

Verify:

```bash
curl -I https://legal.highclaws.com/terms/
curl -I https://legal.highclaws.com/privacy/
```

Do not use the custom URLs elsewhere until both return `200`.

## 3. Configure Stripe

Open the policy URL fields:

```text
Stripe Dashboard
-> Settings
-> Business
-> Business details tab
-> Public details
-> Edit
```

Set and save:

```text
Terms of service:
https://highclaws-com.github.io/legal/terms/

Privacy policy:
https://highclaws-com.github.io/legal/privacy/
```

Keep the trailing `/`. Return to:

```text
Settings
-> Payments
-> Store policies
-> Legal policies
```

Enable both **Display link** and **Display agreement to legal terms**, then
save.
