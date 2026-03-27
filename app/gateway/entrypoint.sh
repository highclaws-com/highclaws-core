#!/bin/sh
mode=${1:-gateway} # or sandbox

set -e
echo "Bootstraping CA ... ($mode mode)"

if [ "$mode" = "gateway" ]; then
    curl -s http://rq_api:8000/api/v1/certs_token/gateway > tok.json
    FINGERPRINT=$(jq -r .root_ca_fingerprint < tok.json)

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
    step ca certificate $SUBJECT ~/gateway.crt ~/gateway.key \
        $SAN_ARGS --force --password-file ~/pass.txt

elif [ "$mode" = "sandbox" ]; then
    sni="${BOOTSTRAP_NODE_ID}.sandbox.internal"
    ip=$(curl -s checkip.amazonaws.com)
    url="$SANDBOX_PROVISION_API_CALLBK_PREFIX/api/v1/certs_token/$sni/$ip"
    curl -s -b "JWT_Token=$SANDBOX_JWT" $url > ~/tok.json 2> ~/tok.err.log
    FINGERPRINT=$(jq -r .root_ca_fingerprint < ~/tok.json)
    CERTS_TOKEN=$(jq -r .token < ~/tok.json)

    ca_url=https://${SANDBOX_CA_CALLBK_SNI}
    step ca bootstrap --ca-url $ca_url --force --fingerprint $FINGERPRINT

    echo "Generating sandbox certificates (SNI: $sni) ..."
    step ca certificate $sni ~/sandbox.crt ~/sandbox.key \
        --force --token $CERTS_TOKEN

    echo "===== Expected CA Certificates =========="
    openssl x509 -in $(step path)/certs/root_ca.crt -text -noout
    echo "===== The Gateway side SNI response ====="
    gateway_ip=$(getent ahostsv4 $sni | awk '{print $1}' | head -n 1)
    openssl s_client -connect $gateway_ip:443 -servername $sni -showcerts </dev/null
    echo "===== SmallStep's view of SNI ==========="
    step certificate inspect https://ca.pandacalws.cloud --bundle \
        --roots /home/apisix/.step/certs/root_ca.crt
    echo "========================================="

else
    echo "bad mode: $mode"
    exit 1
fi

echo 'Starting gateway service in background...'
/docker-entrypoint.sh docker-start &

echo 'Waiting for APISIX container startup...'
sleep 10

echo "Uploading mTLS certs to APISIX..."

if [ "$mode" = "gateway" ]; then
    jq -n --arg cert "$(cat ~/gateway.crt)" --arg key "$(cat ~/gateway.key)" \
       '{id: "gateway-mlts-client", type: "client", cert: $cert, key: $key}' > /tmp/d.json

    curl -X PUT http://127.0.0.1:9180/apisix/admin/ssls/gateway-mlts-client \
         -H "X-API-KEY: $APISIX_ADMIN_KEY" \
         -H "Content-Type: application/json" \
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
         -d @/tmp/d.json

elif [ "$mode" = "sandbox" ]; then

    INTERNAL_SNI="${BOOTSTRAP_NODE_ID}.sandbox.internal"
    jq -n --arg cert "$(cat ~/sandbox.crt)" --arg key "$(cat ~/sandbox.key)" \
      --arg ca "$(cat ~/.step/certs/root_ca.crt)" \
      --arg sni "$sni" \
      '{
         id: "sandbox-mlts-server",
         cert: $cert,
         key: $key,
         snis: [$sni],
         client: {
             ca: $ca,
             depth: 1
         }
      }' > /tmp/d.json

    max_retries=10
    cnt_retries=0
    while [ $cnt_retries -lt $max_retries ]; do
      curl -s -X PUT http://127.0.0.1:9180/apisix/admin/ssls/sandbox-mlts-server \
           -H "X-API-KEY: $APISIX_ADMIN_KEY" \
           -H "Content-Type: application/json" \
           -d @/tmp/d.json

      if [ $? -eq 0 ]; then
        echo "Successfully uploaded server cert to APISIX"
        break
      fi

      echo "Retrying... (attempt $cnt_retries/$max_retries)"
      sleep 10
      cnt_retries=$((cnt_retries+1))
    done

    echo 'Notifying gateway that sandbox is ready'
    url="$SANDBOX_PROVISION_API_CALLBK_PREFIX/api/v1/ready"
    curl -s -b "JWT_Token=$SANDBOX_JWT" $url > ~/ready.json 2> ~/ready.err.log

else
    echo "bad mode: $mode"
    exit 1
fi

wait
