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

## Notice Worker

The notice service runs as the Cloudflare Worker `ui-notice`
(`app/ui_notice/worker.js`) on the route `GATEWAY_DOMAIN/*`, in front of the
gateway. It shows the maintenance notice or page set in
`app/ui_notice/notice.config.js`.

The CI pipeline deploys it with `wrangler` on every `deploy` push. It uses
the API token above (the Workers permissions) and `CF_ACCOUNT_ID` from
`secrets/config.env`. The route only applies while the apex record is
proxied.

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

Copy the exact values from the Resend domain page; they depend on the
domain's region:

| Type | Name | Content |
|---|---|---|
| MX | `send` | the feedback SMTP host |
| TXT | `send` | the SPF record |
| TXT | `resend._domainkey` | the DKIM key `p=...` |

Given a domain in `us-east-1` as an example, the MX record is
`10 feedback-smtp.us-east-1.amazonses.com` and the SPF record is
`v=spf1 include:amazonses.com ~all`.

## CDN and Legal Pages

| Type | Name | Content |
|---|---|---|
| CNAME | `assets` | your CDN's target host, DNS only |
| TXT | your CDN's verification name | your CDN's domain verification value |
| CNAME | `legal` | your legal pages host |
| TXT | your host's verification name | your host's domain verification value |

Given EdgeOne as an example CDN, `assets` points to
`assets.example.com.eo.dnse3.com`, and its verification record is the TXT
`edgeonereclaim`. Given GitHub Pages as an example legal pages host, `legal`
points to `<github-org>.github.io`, and its verification record is the TXT
`_gh-<github-org>-o`.

Optional: mailbox MX/SPF records (e.g. Lark) and search engine verification
TXT records. The website does not need them.
