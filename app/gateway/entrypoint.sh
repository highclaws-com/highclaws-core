#!/bin/sh

echo 'Bootstraping gateway CA ...'
curl -s http://rq_api:8000/api/v1/test_jwt_token > jwt.json
JWT=$(jq -r .token < jwt.json)
curl -s -b "JWT_Token=$JWT" http://rq_api:8000/api/v1/certs_token/gateway > tok.json
FINGERPRINT=$(jq -r .root_ca_fingerprint < tok.json)
step ca bootstrap --ca-url https://step_ca:9000 --fingerprint $FINGERPRINT

echo 'Generating gateway certificates ...'
echo $STEPCA_INIT_PASSWORD > ~/pass.txt
step ca certificate $CA_NAMES ~/gw.crt ~/gw.key --force --password-file ~/pass.txt

echo 'Starting gateway service in background...'
/docker-entrypoint.sh docker-start &

echo 'Waiting ...'
sleep 10

echo 'Uploading gateway client cert for mTLS upstreams'
jq -n --arg cert "$(cat ~/gw.crt)" --arg key "$(cat ~/gw.key)" \
   '{id: "gateway-client-cert", type: "client", cert: $cert, key: $key}' > /tmp/d.json

curl -X PUT http://127.0.0.1:9180/apisix/admin/ssls/gateway-client-cert \
     -H "X-API-KEY: $APISIX_ADMIN_KEY" \
     -H "Content-Type: application/json" \
     -d @/tmp/d.json

wait