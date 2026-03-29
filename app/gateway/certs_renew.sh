#!/bin/sh
mode=${1:-gateway}
echo "Uploading mTLS certs to APISIX... ($mode mode)"
set -x

if [ "$mode" = "gateway" ]; then
    jq -n --arg cert "$(cat ~/${mode}.crt)" --arg key "$(cat ~/${mode}.key)" \
       '{id: "gateway-mtls-client", type: "client", cert: $cert, key: $key}' \
       > /tmp/d.json

    curl -X PUT http://127.0.0.1:9180/apisix/admin/ssls/gateway-mtls-client \
         -H "X-API-KEY: $APISIX_ADMIN_KEY" \
         -H "Content-Type: application/json" \
        --fail --retry 10 --retry-delay 10 --retry-all-errors \
        -d @/tmp/d.json

    jq -n --arg cert "$(cat "$(ls -t ~/${mode}.crt | head -n1)")" \
        --arg key "$(cat "$(ls -t ~/${mode}.key | head -n1)")" \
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
    sni="${BOOTSTRAP_NODE_ID}.${SANDBOX_CA_DOMAIN}"

    jq -n --arg cert "$(cat ~/${mode}.crt)" --arg key "$(cat ~/${mode}.key)" \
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

set +x
