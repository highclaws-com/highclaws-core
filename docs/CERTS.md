# Certificate Inventory

This document lists the active public and private certificates after the
Cloudflare DNS-only wildcard change.

Key rule:

```text
Public browser TLS for domain.com and *.domain.com is owned by gateway-ssl.
Private Step CA/mTLS is owned by gateway-ssl-ca, gateway-mtls-client, and sandbox-mtls-server.
```

`gateway-ssl-ca` must not claim `*.domain.com`; otherwise APISIX can present the
private Step CA cert to browsers for sandbox hostnames.

```text
gateway-ssl
  location:
    central APISIX

  cert:
    Let's Encrypt public cert

  signed by:
    Let's Encrypt

  signing / issuance code:
    swarm_service.yml:98-101
      passes Cloudflare DNS API env into acme.sh

    swarm_service.yml:115-116
      acme.sh --issue -d $$DOMAIN -d "*.$$DOMAIN" --dns dns_cf --server letsencrypt \
        --keylength 3072 --accountkeylength 3072

  note:
    www.domain.com is not requested as a separate ACME name because *.domain.com covers it.
    APISIX still registers www.domain.com as an SNI for explicit matching.

  cert file loaded from:
    /acme.sh/domain.com/fullchain.cer
    /acme.sh/domain.com/domain.com.key

  APISIX registration code:
    app/gateway/discovery.js:144-159
      reads fullchain/key and registers:
      snis: [gatewayDomain, www.gatewayDomain, *.gatewayDomain]

    app/gateway/discovery.js:162-164
      uploads to APISIX as id gateway-ssl

  snis:
    domain.com
    www.domain.com
    *.domain.com

  used for:
    browser/curl -> central gateway public HTTPS
```

```text
gateway-ssl-ca
  location:
    central APISIX

  cert:
    central gateway Step cert

  signed by:
    the private Step CA

  signing code:
    app/gateway/entrypoint.sh:12
      gateway bootstraps trust against Step CA

    app/gateway/entrypoint.sh:14-22
      builds SAN list from CA_NAMES

    app/gateway/entrypoint.sh:25-26
      step ca certificate $SUBJECT ~/gateway.crt ~/gateway.key ...

  config controlling names:
    config.env:90-91
      GATEWAY_CA_NAMES names the Step CA server and gateway cert
      GATEWAY_CA_NAMES must not include *.domain.com

    swarm_service.yml:74-80
      CA_NAMES=${GATEWAY_CA_NAMES}

  APISIX registration code:
    app/gateway/certs_renew.sh:19-26
      registers gateway.crt/key as id gateway-ssl-ca
      snis come from CA_NAMES

    app/gateway/certs_renew.sh:28-32
      uploads to APISIX

  snis:
    ca.domain.com
    localhost
    step_ca
    hostname

  not snis:
    *.domain.com

  used for:
    private Step CA/bootstrap-facing HTTPS names
```

```text
gateway-mtls-client
  location:
    central APISIX

  cert:
    same central gateway Step cert as gateway-ssl-ca

  signed by:
    the private Step CA

  signing code:
    app/gateway/entrypoint.sh:25-26
      step ca certificate $SUBJECT ~/gateway.crt ~/gateway.key ...

  APISIX registration code:
    app/gateway/certs_renew.sh:9-11
      registers gateway.crt/key as id gateway-mtls-client, type client

    app/gateway/certs_renew.sh:13-17
      uploads to APISIX

  snis:
    none, this is a client cert object

  used for:
    central gateway -> sandbox mTLS client authentication
```

```text
sandbox-mtls-server
  location:
    sandbox APISIX, one per sandbox

  cert:
    sandbox Step cert

  signed by:
    the private Step CA

  token generation code:
    app/rq_provision/main.py:544-552
      exposes /api/v1/certs_token/{subject}

    app/rq_provision/task_utils.py:618-625
      runs step ca token <subject>

  signing code:
    app/gateway/entrypoint.sh:29-38
      sandbox computes SNI and bootstraps Step CA

    app/gateway/entrypoint.sh:40-42
      step ca certificate $sni ~/sandbox.crt ~/sandbox.key --token ...

  APISIX registration code:
    app/gateway/certs_renew.sh:34-49
      registers sandbox.crt/key as id sandbox-mtls-server
      snis: [$sni]
      client.ca: Step root CA

    app/gateway/certs_renew.sh:51-55
      uploads to sandbox APISIX

  snis:
    <node_id>.domain.com

  client verification:
    requires client cert signed by the Step CA

  used for:
    central gateway -> sandbox HTTPS/mTLS
```

```text
step_ca root/intermediate CA certs
  location:
    step_ca service
    Docker volume: step_data

  cert:
    the private CA root/intermediate

  initialized by:
    swarm_service.yml:26-33
      smallstep/step-ca
      DOCKER_STEPCA_INIT_DNS_NAMES=${GATEWAY_CA_NAMES}
      DOCKER_STEPCA_INIT_PASSWORD=${STEPCA_INIT_PASSWORD}

  config controlling CA service names:
    config.env:90-91
      STEPCA_CA_SNI=ca.$GATEWAY_DOMAIN
      GATEWAY_CA_NAMES=ca.domain.com,localhost,step_ca,hostname

  signs:
    gateway Step cert
    sandbox Step certs

  used for:
    private mTLS signing and verification
```

## Visit Flow Summary

```text
browser -> domain.com or foo.domain.com
  sees:
    gateway-ssl

  does not see:
    gateway-ssl-ca

  why:
    domain.com matches gateway-ssl SNI domain.com
    foo.domain.com matches gateway-ssl SNI *.domain.com
    neither should match gateway-ssl-ca after GATEWAY_CA_NAMES removes *.domain.com

  verifies:
    Let's Encrypt signature
    SNI foo.domain.com matches *.domain.com
```

```text
private client/sandbox bootstrap -> ca.domain.com
  sees:
    gateway-ssl-ca

  why:
    ca.domain.com matches gateway-ssl-ca SNI ca.domain.com

  verifies:
    Step CA signature, if the client trusts the private Step CA root
```

```text
central APISIX -> sandbox APISIX
  central presents:
    gateway-mtls-client

  sandbox presents:
    sandbox-mtls-server

  both verify:
    certs signed by the private Step CA
```
