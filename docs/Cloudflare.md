# Cloudflare

Cloudflare setup for the website domain.

## Cloudflare API Token

On Cloudflare Domain -> Get your API token:
- add Zone.DNS Edit permission
- add Account.Workers-Scripts Edit permission
- add Zone.Workers-Routes Edit permission
- select Account and Zone Resources to the right account and domain
- set `CF_*` variables in `./secrets/config.env`
- Go to domain Security -> Settings -> Disable Block AI bots (Blocks AI Bots scope: Do not block (off))

## Cloudflare DNS Records

Records the website needs, for `GATEWAY_DOMAIN=example.com`.
`<manager-ip>` is the swarm manager's public IP.

| Type | Name | Content | Proxy | Purpose |
|---|---|---|---|---|
| A | `example.com` | `<manager-ip>` | Proxied | gateway: landing, login, console |
| CNAME | `www` | `example.com` | Proxied | `www` alias |
| A | `office` | `<manager-ip>` | Proxied | Collabora office |
| A | `model-pool` | `<manager-ip>` | Proxied | model pool API and management page |
| A | `model-oauth-1` | `<manager-ip>` | Proxied | OAuth model proxy management page |
| A | `ca` | `<manager-ip>` | DNS only | Step CA (`STEPCA_CA_SNI`); TLS must reach the gateway directly |
| A | `*` | `<manager-ip>` | DNS only | sandbox hosts, e.g. `<node_id>.example.com` |

Certificates: `acme` creates the `_acme-challenge` TXT records itself
through the API token above. Do not add them by hand.

## Email Sending (Resend)

Copy these from the Resend domain page:

| Type | Name | Content |
|---|---|---|
| MX | `send` | `10 feedback-smtp.us-east-1.amazonses.com` |
| TXT | `send` | `v=spf1 include:amazonses.com ~all` |
| TXT | `resend._domainkey` | the DKIM key `p=...` |

## CDN and Legal Pages

| Type | Name | Content |
|---|---|---|
| CNAME | `assets` | EdgeOne target, e.g. `assets.example.com.eo.dnse3.com`, DNS only |
| TXT | `edgeonereclaim` | EdgeOne domain verification |
| CNAME | `legal` | `<github-org>.github.io` |
| TXT | `_gh-<github-org>-o` | GitHub domain verification |

Optional: mailbox MX/SPF records (e.g. Lark) and search engine verification
TXT records. The website does not need them.
