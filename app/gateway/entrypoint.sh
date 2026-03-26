#!/bin/sh
mode=${1:-gateway} # or sandbox

echo "Bootstraping gateway CA ... ($mode mode)"

if [ "$mode" = "gateway" ]; then
    curl -s http://rq_api:8000/api/v1/certs_token/gateway > tok.json
    FINGERPRINT=$(jq -r .root_ca_fingerprint < tok.json)

    step ca bootstrap --ca-url https://step_ca:9000 --force --fingerprint $FINGERPRINT

    echo 'Generating gateway certificates ...'
    echo $STEPCA_INIT_PASSWORD > ~/pass.txt
    step ca certificate $CA_NAMES ~/gateway.crt ~/gateway.key --force --password-file ~/pass.txt

elif [ "$mode" = "sandbox" ]; then
    ip=$(curl -s checkip.amazonaws.com)
    url="$SANDBOX_CA_CALLBACK_PREFIX/api/v1/certs_token/$ip/$ip"
    curl -s -b "JWT_Token=$SANDBOX_JWT" $url > ~/tok.json 2> ~/tok.err.log
    FINGERPRINT=$(jq -r .root_ca_fingerprint < ~/tok.json)
    CERTS_TOKEN=$(jq -r .token < ~/tok.json)

    step ca bootstrap --ca-url $SANDBOX_CA_CALLBACK_PREFIX --force --fingerprint $FINGERPRINT

    echo "======================================================="
    echo "DEBUG: The callback CA URL should have a cert matching the Step CA cert!"
    echo "======================================================="
    step certificate inspect $SANDBOX_CA_CALLBACK_PREFIX --bundle
    echo "======================================================="
    openssl x509 -in $(step path)/certs/root_ca.crt -text -noout
    echo "======================================================="

    echo 'Generating gateway certificates ...'
    step ca certificate $ip ~/sandbox.crt ~/sandbox.key --force --token $CERTS_TOKEN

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
       '{id: "gateway-client-cert", type: "client", cert: $cert, key: $key}' > /tmp/d.json

    curl -X PUT http://127.0.0.1:9180/apisix/admin/ssls/gateway-client-cert \
         -H "X-API-KEY: $APISIX_ADMIN_KEY" \
         -H "Content-Type: application/json" \
         -d @/tmp/d.json

elif [ "$mode" = "sandbox" ]; then

    jq -n --arg cert "$(cat ~/sandbox.crt)" --arg key "$(cat ~/sandbox.key)" --arg snis "$ip" \
       '{id: "sandbox-server-cert", cert: $cert, key: $key, snis: [$snis]}' > /tmp/d.json

    max_retries=10
    cnt_retries=0
    while [ $cnt_retries -lt $max_retries ]; do
      curl -s -X PUT http://127.0.0.1:9180/apisix/admin/ssls/sandbox-server-cert \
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
