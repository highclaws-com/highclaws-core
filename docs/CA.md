# Private Step CA

This document covers the private Step CA only. Public browser-facing TLS is
handled separately by Let's Encrypt; see `docs/CERTS.md` for the full public and
private certificate inventory.

## Mental Model

The `step_ca` service is the private certificate authority for internal trust.
It signs certificates used by the central gateway and sandbox gateways for mTLS.

```text
private Step CA
  signs:
    central gateway Step cert
    sandbox Step certs

Let's Encrypt
  signs:
    public domain.com / *.domain.com cert
```

These CA systems are independent. Step CA does not sign the Let's Encrypt cert,
and Let's Encrypt does not sign the gateway/sandbox mTLS certs.

## Step CA Service Setup

The Step CA service is defined in `swarm_service.yml`:

```yaml
step_ca:
  image: smallstep/step-ca
  volumes:
    - step_data:/home/step
  environment:
    - DOCKER_STEPCA_INIT_NAME=SmallStepCA
    - DOCKER_STEPCA_INIT_DNS_NAMES=${GATEWAY_CA_NAMES}
    - DOCKER_STEPCA_INIT_PASSWORD=${STEPCA_INIT_PASSWORD}
```

The persistent private CA state is stored in:

```text
step_data
```

Do not delete `step_data` unless you intentionally want to recreate the private
CA and reissue/rebootstrap every private gateway and sandbox certificate.

## CA Names

`GATEWAY_CA_NAMES` is the shared list of names for the private Step CA-facing
certificates:

```sh
export STEPCA_CA_SNI=ca.$GATEWAY_DOMAIN
export GATEWAY_CA_NAMES=${STEPCA_CA_SNI},localhost,step_ca,`cat /etc/hostname`
```

This list intentionally does not include `*.${GATEWAY_DOMAIN}`.

Reason:

```text
*.domain.com belongs to the public Let's Encrypt APISIX cert.
ca.domain.com belongs to the private Step CA/bootstrap path.
```

If the private Step CA gateway cert claims `*.domain.com`, APISIX can serve the
private Step cert to browsers for sandbox hostnames. Browsers do not trust the
private Step CA, so wildcard public TLS breaks.

## Bootstrap

CA clients bootstrap with two pieces of information:

```text
CA URL
Step root CA fingerprint
```

The fingerprint prevents a MITM from substituting a different private CA.

List the private roots and identify the active one:

```sh
sudo scripts/ca_root_rotate.py --list
```

Check the names configured for the Step CA server:

```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    sh -c 'cat config/ca.json | grep -A5 dnsNames'
```

## Central Gateway Private Cert

The central gateway starts in `gateway` mode and bootstraps against the internal
Docker service name:

```sh
step ca bootstrap --ca-url https://step_ca:9000 --force --fingerprint $FINGERPRINT
```

Then it asks Step CA to sign `~/gateway.crt` and `~/gateway.key` using SANs from
`CA_NAMES`, which is populated from `GATEWAY_CA_NAMES`:

```yaml
gateway:
  environment:
    - CA_NAMES=${GATEWAY_CA_NAMES}
```

Generation code:

```sh
step ca certificate $SUBJECT ~/gateway.crt ~/gateway.key \
    $SAN_ARGS --force --password-file ~/pass.txt
```

That gateway Step cert is registered into APISIX in two ways:

```text
gateway-mtls-client
  client cert used by central APISIX when connecting to sandbox APISIX

gateway-ssl-ca
  server cert used by central APISIX for private CA/bootstrap names such as ca.domain.com
```

## Sandbox Private Cert

During provisioning, the sandbox receives:

```text
Step root CA fingerprint
one-time Step CA token for <node_id>.domain.com
```

The sandbox gateway starts in `sandbox` mode, computes its SNI, bootstraps Step
CA trust through the public bootstrap name, and requests its private server cert:

```sh
sni="${BOOTSTRAP_NODE_ID}.${SANDBOX_CA_DOMAIN}"
ca_url=https://${SANDBOX_CA_CALLBK_SNI}

step ca bootstrap --ca-url $ca_url --force --fingerprint $FINGERPRINT
step ca certificate $sni ~/sandbox.crt ~/sandbox.key --force --token $CERTS_TOKEN
```

`SANDBOX_CA_CALLBK_SNI` points at:

```text
ca.domain.com
```

The sandbox VM uses `ca.domain.com` because it is outside the central Docker
network and cannot reach `https://step_ca:9000` directly.

The sandbox APISIX registers its cert as:

```text
sandbox-mtls-server
  snis:
    <node_id>.domain.com
  client verification:
    requires client cert signed by the private Step CA
```

## mTLS Traffic

When a user visits a sandbox hostname, public browser TLS terminates first at the
central APISIX with the Let's Encrypt cert. Then central APISIX opens a second
TLS connection to sandbox APISIX using private Step CA mTLS.

```text
browser -> central APISIX
  sees:
    Let's Encrypt gateway-ssl cert

central APISIX -> sandbox APISIX
  central presents:
    gateway-mtls-client

  sandbox presents:
    sandbox-mtls-server

  both verify:
    certificates signed by the private Step CA
```

The browser does not need to trust Step CA. Only the gateway and sandbox need to
trust Step CA.

## Token Generation

The provision API exposes token generation:

```text
/api/v1/certs_token/{subject}
```

Internally it runs:

```sh
step ca token <subject> --force --password-file /step/secrets/password
```

The password comes from the Step CA provisioner password:

```text
STEPCA_INIT_PASSWORD
/step/secrets/password
```

Manual token generation example:

```sh
docker exec -it $(docker ps -q --filter "name=step_ca") \
    step ca token sandbox-123 --password-file secrets/password
```

## Inspection Commands

Inspect a public hostname served by central APISIX:

```sh
openssl s_client -connect 34.19.249.254:443 \
    -servername foo.domain.com </dev/null 2>/dev/null \
  | openssl x509 -noout -issuer -dates -ext subjectAltName
```

Expected for `foo.domain.com`:

```text
issuer=Let's Encrypt
SAN includes *.domain.com
```

Inspect the private Step CA/bootstrap hostname:

```sh
openssl s_client -connect 34.19.249.254:443 \
    -servername ca.domain.com -showcerts </dev/null
```

Expected for `ca.domain.com`:

```text
issuer=SmallStepCA Intermediate CA
SAN includes ca.domain.com
SAN does not include *.domain.com
```

Inspect the remote Step CA endpoint using Step trust roots:

```sh
step certificate inspect https://$STEPCA_CA_SNI --bundle \
    --roots $(step path)/certs/roots.pem
```

## Testing Root Rotation

There is no need to shorten the leaf certificate lifetime. The current code can
renew immediately with `--force`:

```sh
step ca renew --force --mtls=false \
    ~/sandbox.crt ~/sandbox.key
```

In addition, `app/gateway/entrypoint.sh` already performs one forced renewal
every time the gateway starts. Therefore, the complete root rotation test
process is:

1. Create a new root without activating it:

```sh
sudo scripts/ca_root_rotate.py --create 87600h
sudo scripts/ca_root_rotate.py --list
```

2. Restart every gateway so that it runs `certs_renew.sh` and downloads
   `roots.pem` containing both the old and new roots:

```sh
docker service update --force swarm-1_gateway
```

On every sandbox:

```sh
docker compose -f sandbox_server.yml restart gateway
```

3. Activate the new root:

```sh
sudo scripts/ca_root_rotate.py --activate <NEW_FINGERPRINT>
```

4. Restart the gateways and sandbox gateways again. `--force` immediately
   issues leaf certificates signed by the new root chain, without waiting for
   the existing leaf certificates to approach expiration.

5. Verify bidirectional mTLS with the new root:

```sh
sudo scripts/ca_root_rotate.py \
    --verify <NEW_FINGERPRINT> https://<sandbox-domain>
```

The key requirement is that every sandbox must run `certs_renew.sh` once before
activation to expand its trust bundle. Otherwise, after activation, old
sandboxes will reject client certificates signed by the new root.
