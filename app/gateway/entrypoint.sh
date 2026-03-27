#!/bin/sh
mode=${1:-gateway} # or sandbox

set -e
echo "Bootstraping gateway CA ... ($mode mode)"

if [ "$mode" = "gateway" ]; then
    curl -s http://rq_api:8000/api/v1/certs_token/gateway > tok.json
    FINGERPRINT=$(jq -r .root_ca_fingerprint < tok.json)

    step ca bootstrap --ca-url https://step_ca:9000 --force --fingerprint $FINGERPRINT

    if [ ! -f "$HOME/gateway.crt" ] || [ ! -f "$HOME/gateway.key" ]; then
        echo 'Generating gateway certificates ...'
        echo $STEPCA_INIT_PASSWORD > ~/pass.txt
        step ca certificate $CA_NAMES ~/gateway.crt ~/gateway.key --password-file ~/pass.txt
    fi

elif [ "$mode" = "sandbox" ]; then
    ip=$(curl -s checkip.amazonaws.com)
    url="$SANDBOX_CA_CALLBACK_PREFIX/api/v1/certs_token/$ip/$ip"
    curl -s -b "JWT_Token=$SANDBOX_JWT" $url > ~/tok.json 2> ~/tok.err.log
    FINGERPRINT=$(jq -r .root_ca_fingerprint < ~/tok.json)

    sni=$(echo $SANDBOX_CA_CALLBACK_PREFIX | cut -d'/' -f3)
    step ca bootstrap --ca-url https://$sni --force --fingerprint $FINGERPRINT

    echo "======================================================="
    echo "DEBUG: The callback CA should have a cert matching the Step CA!"
    echo "======================================================="
    step certificate inspect https://$sni --bundle
    echo "======================================================="
    openssl x509 -in $(step path)/certs/root_ca.crt -text -noout
    echo "======================================================="

    if [ ! -f "$HOME/sandbox.crt" ] || [ ! -f "$HOME/sandbox.key" ]; then
        echo 'Generating sandbox certificates ...'
        CERTS_TOKEN=$(jq -r .token < ~/tok.json)
        step ca certificate $ip ~/sandbox.crt ~/sandbox.key --token $CERTS_TOKEN
    fi

else
    echo "bad mode: $mode"
    exit 1
fi

echo 'Starting gateway service in background...'
/docker-entrypoint.sh docker-start &

echo 'Waiting for APISIX container startup...'
sleep 10

echo 'Uploading mTLS certs to APISIX...'

if [ "$mode" = "gateway" ]; then
    jq -n --arg cert "$(cat ~/gateway.crt)" --arg key "$(cat ~/gateway.key)" \
       '{id: "gateway-mlts-client", type: "client", cert: $cert, key: $key}' > /tmp/d.json

    curl -X PUT http://127.0.0.1:9180/apisix/admin/ssls/gateway-mlts-client \
         -H "X-API-KEY: $APISIX_ADMIN_KEY" \
         -H "Content-Type: application/json" \
         -d @/tmp/d.json

    jq -n --arg cert "$(cat ~/gateway.crt)" --arg key "$(cat ~/gateway.key)" --arg snis "$sni" \
       '{id: "gateway-ssl-ca", cert: $cert, key: $key, snis: [$snis]}' > /tmp/d.json

    curl -X PUT http://127.0.0.1:9180/apisix/admin/ssls/gateway-ssl-ca \
         -H "X-API-KEY: $APISIX_ADMIN_KEY" \
         -H "Content-Type: application/json" \
         -d @/tmp/d.json

elif [ "$mode" = "sandbox" ]; then

    jq -n --arg cert "$(cat ~/sandbox.crt)" --arg key "$(cat ~/sandbox.key)" --arg snis "$ip" \
       '{id: "sandbox-mlts-server", cert: $cert, key: $key, snis: [$snis]}' > /tmp/d.json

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
    url="$SANDBOX_CA_CALLBACK_PREFIX/api/v1/ready"
    curl -s -b "JWT_Token=$SANDBOX_JWT" $url > ~/ready.json 2> ~/ready.err.log

else
    echo "bad mode: $mode"
    exit 1
fi

wait
