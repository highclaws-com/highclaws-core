#!/bin/sh
mode=${1:-gateway} # or sandbox

echo "Bootstraping CA ... ($mode mode)"

if [ "$mode" = "gateway" ]; then
    curl -s http://rq_api:8000/api/v1/certs_token/gateway \
        --fail --retry 10 --retry-delay 10 --retry-all-errors \
        --output ~/tok.json
    FINGERPRINT=$(jq -r .root_ca_fingerprint < ~/tok.json)

    step ca bootstrap --ca-url https://step_ca:9000 --force --fingerprint $FINGERPRINT

    echo "Generating gateway certificates (CA Names: $CA_NAMES) ..."
    echo $STEPCA_INIT_PASSWORD > ~/pass.txt
    SUBJECT=$(echo "$CA_NAMES" | cut -d',' -f1)
    SAN_ARGS=""
    OLD_IFS="$IFS"
    IFS=","
    for domain in $CA_NAMES; do
        SAN_ARGS="$SAN_ARGS --san $domain"
    done
    IFS="$OLD_IFS"
    # Idempotent operation, equivalent to a certificate rotation
    step ca certificate $SUBJECT ~/gateway.crt ~/gateway.key \
        $SAN_ARGS --force --password-file ~/pass.txt

elif [ "$mode" = "sandbox" ]; then
    sni="${BOOTSTRAP_NODE_ID}.${SANDBOX_CA_DOMAIN}"
    url="$SANDBOX_PROVISION_API_CALLBK_PREFIX/api/v1/certs_token/$sni"
    curl -s -b "JWT_Token=$SANDBOX_JWT" $url \
        --fail --retry 10 --retry-delay 10 --retry-all-errors \
        --output ~/tok.json
    FINGERPRINT=$(jq -r .root_ca_fingerprint < ~/tok.json)
    CERTS_TOKEN=$(jq -r .token < ~/tok.json)

    ca_url=https://${SANDBOX_CA_CALLBK_SNI}
    step ca bootstrap --ca-url $ca_url --force --fingerprint $FINGERPRINT

    echo "Generating sandbox certificates (SNI: $sni) ..."
    step ca certificate $sni ~/sandbox.crt ~/sandbox.key \
        --force --token $CERTS_TOKEN

elif [ "$mode" = "barebone" ]; then
    mkdir -p /home/apisix/.step/certs/

    step certificate create "Placeholder Root CA" \
      /home/apisix/.step/certs/root_ca.crt \
      /home/apisix/.step/certs/root_ca.key \
      --profile root-ca \
      --no-password --insecure \
      --not-after 87600h

    echo 'Barebone gateway service is on ...'
    exec /docker-entrypoint.sh docker-start

else
    echo "bad mode: $mode"
    exit 1
fi

(
    echo 'Waiting for APISIX container startup...'
    sleep 10

    echo "Uploading mTLS certs to APISIX..."
    set -x

    if [ "$mode" = "gateway" ]; then
        jq -n --arg cert "$(cat ~/gateway.crt)" --arg key "$(cat ~/gateway.key)" \
           '{id: "gateway-mtls-client", type: "client", cert: $cert, key: $key}' \
           > /tmp/d.json

        curl -X PUT http://127.0.0.1:9180/apisix/admin/ssls/gateway-mtls-client \
             -H "X-API-KEY: $APISIX_ADMIN_KEY" \
             -H "Content-Type: application/json" \
            --fail --retry 10 --retry-delay 10 --retry-all-errors \
            -d @/tmp/d.json

        jq -n --arg cert "$(cat ~/gateway.crt)" --arg key "$(cat ~/gateway.key)" \
            --arg snis "$CA_NAMES" \
           '{
               id: "gateway-ssl-ca",
               cert: $cert, key: $key,
               snis: ($snis | split(","))
            }' > /tmp/d.json

        curl -X PUT http://127.0.0.1:9180/apisix/admin/ssls/gateway-ssl-ca \
             -H "X-API-KEY: $APISIX_ADMIN_KEY" \
             -H "Content-Type: application/json" \
            --fail --retry 10 --retry-delay 10 --retry-all-errors \
            -d @/tmp/d.json

    elif [ "$mode" = "sandbox" ]; then

        jq -n --arg cert "$(cat ~/sandbox.crt)" --arg key "$(cat ~/sandbox.key)" \
          --arg ca "$(cat ~/.step/certs/root_ca.crt)" \
          --arg sni "$sni" \
          '{
             id: "sandbox-mtls-server",
             cert: $cert,
             key: $key,
             snis: [$sni],
             client: {
                 ca: $ca,
                 depth: 2
             }
          }' > /tmp/d.json

        curl -s -X PUT http://127.0.0.1:9180/apisix/admin/ssls/sandbox-mtls-server \
            -H "X-API-KEY: $APISIX_ADMIN_KEY" \
            -H "Content-Type: application/json" \
            --fail --retry 10 --retry-delay 10 --retry-all-errors \
            -d @/tmp/d.json

        echo 'Notifying gateway that sandbox is ready'
        url="$SANDBOX_PROVISION_API_CALLBK_PREFIX/api/v1/ready"
        curl -s -b "JWT_Token=$SANDBOX_JWT" $url \
            --fail --retry 10 --retry-delay 10 --retry-all-errors \
            --output ~/ready.json

    else
        echo "bad mode: $mode"
        exit 1
    fi
) &

echo 'Starting gateway service in foreground...'
exec /docker-entrypoint.sh docker-start
