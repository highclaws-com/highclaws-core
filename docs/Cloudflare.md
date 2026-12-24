# Cloudflare

Cloudflare setup for the website domain.

## Cloudflare API Token

On Cloudflare Domain -> Get your API token:
- add Zone.DNS Edit permission
- add Account.Workers-Scripts Edit permission
- add Zone.Workers-Routes Edit permission
- add Account.Workers-KV-Storage Read permission (`wrangler delete` lists KV
  namespaces and fails without it)
- select Account and Zone Resources to the right account and domain
- set `CF_*` variables in `./secrets/config.env`
- Go to domain Security -> Settings -> Disable Block AI bots (Blocks AI Bots scope: Do not block (off))

## Notice Worker

The notice service runs as a Cloudflare Worker in front of the gateway and
shows the maintenance notice or page. The CI pipeline deploys it when a
notice is on and deletes it when `MODE` is `off`, so normal traffic uses no
Worker quota. It uses the API token above and `CF_ACCOUNT_ID` from
`secrets/config.env`. The Worker only runs while the apex record is proxied.

## Cloudflare DNS Records

Records the website needs, for `GATEWAY_DOMAIN=example.com`.
`<node-ip>` is a swarm node's public IP. Every node runs the gateway, so add
one record per node to spread the traffic.

| Type | Name | Content | Proxy | Purpose |
|---|---|---|---|---|
| A | `example.com` | `<node-ip>` | Proxied | gateway: landing, login, console |
| CNAME | `www` | `example.com` | Proxied | `www` alias |
| A | `office` | `<node-ip>` | Proxied | Collabora office |
| A | `model-pool` | `<node-ip>` | DNS only | model pool API and management page; see "Model Pool Bypasses the Proxy" |
| A | `model-oauth-1` | `<node-ip>` | Proxied | OAuth model proxy management page (optional) |
| A | `ca` | `<node-ip>` | DNS only | Step CA (`STEPCA_CA_SNI`); TLS must reach the gateway directly |
| A | `*` | `<node-ip>` | DNS only | sandbox hosts, e.g. `<node_id>.example.com` |

Certificates: `acme` creates the `_acme-challenge` TXT records itself
through the API token above. Do not add them by hand.

### Model Pool Bypasses the Proxy

A proxied record drops a stream after 100 seconds without data, and some
models stay silent longer while generating a large tool call. Clients then
see "socket connection was closed unexpectedly" while every hop behind
Cloudflare logs success.

A DNS-only record exposes `<node-ip>`, which serves every host without
Cloudflare, so prefer worker IPs over the control node IP.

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
