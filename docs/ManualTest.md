## Manual Tests

### UI layout preview

Run the layout preview from any `app/ui_*` directory:

```sh
cd app/ui_login
npm ci
npm run preview:layout
```

#### Console plan notices

Run from `app/ui_console`:

| Preview | Command |
| --- | --- |
| Trial countdown, then trial ended | `VITE_DEBUG_PLAN_NOTICE=trial npm run preview:layout` |
| Plan ends in three days | `VITE_DEBUG_PLAN_NOTICE=plan npm run preview:layout` |
| Plan ended | `VITE_DEBUG_PLAN_NOTICE=ended npm run preview:layout` |
| Normal layout without a notice | `npm run preview:layout` |

Open `/sandbox` on the local URL printed by Vite (usually
`http://localhost:5173/sandbox`). Restart the command to change scenarios.
The preview clock advances one minute per second, so the one-hour trial ends
after one minute. These options only apply in layout-debug mode.

### Gateway

Listing gateway routes:
```sh
docker exec $(docker ps -q --filter "name=gateway") \
    curl -H "X-API-KEY: $GATEWAY_ADMIN_KEY" \
    http://127.0.0.1:9180/apisix/admin/routes/swarm-1_admission | jq
```

Testing gateway rate limits:
```sh
for i in {1..3}; do curl -sI http://localhost/test_conn_limit & done
for i in {1..3}; do curl -sI http://localhost/test_rate_limit & done
```

Testing login/logout via `http://localhost/auth-test/login`, and test gateway route protection:
```sh
curl -sI http://localhost/test_route_protect/internal/peek
curl -sI http://localhost/test_route_protect/protected/peek
curl -sI http://localhost/test_route_protect/private
```

Testing CloudFlare-Gateway Spoof:
```sh
curl -k --resolve your_domain.com:your_ip \
    -H "X-Real-IP: 2.2.2.2" \
    -H "CF-Connecting-IP: 1.1.1.1" \
    https://your_domain.com
```

Testing large file upload cap at the gateway:
```sh
$ curl -i -F "file=@test.webm" http://localhost/file-api/api/upload
HTTP/1.1 413 Request Entity Too Large
```

### CA volume

To inspect CA volume:
```sh
docker volume inspect --format '{{ .Mountpoint }}' swarm-1_step_data
```

### Database connection

Testing the end-to-end DB connection via `g-proxy-1`:
```sh
# Optional: docker restart g-proxy-1
docker run --rm --network g_proxy_net postgres:18.6-trixie psql \
    postgresql://$DB_USER:$DB_PASS@wireguard-server:5432/backend_db \
    -c "\dt"
```

### Sandbox provisioning

```sh
# testing Redis
docker exec $(docker ps -q --filter "name=rq_api") \
    bash -c "echo -en 'PING\r\nQUIT\r\n' | nc rq_redis 6379"
# testing on-demand provisioning via Web API
docker exec $(docker ps -q --filter "name=rq_api") \
    curl -H "X-User-Uid: 4" -X POST http://localhost:8000/api/v1/job/sandbox_low_tier1/foo
# assuming job_id=xxx-xxx-xxx
docker exec $(docker ps -q --filter "name=rq_api") \
    curl -H "X-User-Uid: 1" -X GET http://localhost:8000/api/v1/job/xxx-xxx-xxx
# checking stdout/stderr
docker logs -t --tail 100 $(docker ps -q --filter "name=rq_worker" | tail -1)
```

For remote calling, obtain a login JWT cookie and forge an AJAX
```sh
curl -b "JWT_Token=eyJh..." -H "Accept: application/json" -X POST \
    http://$HOSTNAME/provision/api/v1/job/sandbox_low_tier1/bar
```

### Rsync

```
RSYNC_PASSWORD="changeme!" rsync -r ./README.md rsync://rsync@$IP/data/${SANDBOX_INIT_DISK_NAME}
```

### WOPI

`ZG9jdW1lbnQuZG9jeA` is the unpadded Base64URL code for `document.docx`:
```
SANDBOX_WOPI_TOKEN=83f3bd15360ace9b63d6f4810ff20ac2
SANDBOX_URL=https://b99cd81a-20260408-031542.pandacalws.cloud
curl -H "Authorization: Bearer $SANDBOX_WOPI_TOKEN" \
    "$SANDBOX_URL/file-api/wopi/files/ZG9jdW1lbnQuZG9jeA/contents" \
    -o document.docx
```

### Web browser

Remember to recreate `devtool_proxy` whenever `web_browser` is recreated, e.g.,
`... --force-recreate web_browser devtool_proxy`.

And to know if the streaming is P2P, either:
* on the VPS: `conntrack -L -p udp | grep -E '520[0-9]{2}'` and check if the
  `dst=` is client's public IP rather than our proxy gateway IP.
* alternatively, on the client, visit `chrome://webrtc-internals/`

Testing web-browser CDP port:
```sh
container=$(docker ps -q --filter "name=web_browser_frontend")
$ docker exec -it $container getent hosts web_browser
172.20.0.8      web_browser
$ docker exec -it $container curl http://172.20.0.8:9223/json/version
{
   "Browser": "Chrome/143.0.7499.169",
   "Protocol-Version": "1.3",
   "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
   "V8-Version": "14.3.127.17",
   "WebKit-Version": "537.36 (@164b20aab62509dad21fd46383951aeec084ad1e)",
   "webSocketDebuggerUrl": "ws://172.20.0.8:9223/devtools/browser/56c6e432-589c-426f-91e1-89a3e981b393"
}
```

Testing inside `sandbox_env`:
```sh
CDP=http://$(getent hosts web_browser | awk '{print $1}'):9223
agent-browser --cdp $CDP session list

AGENT_BROWSER_SESSION=agent1 agent-browser --cdp $CDP open x.com
AGENT_BROWSER_SESSION=agent2 agent-browser --cdp $CDP open news.ycombinator.com
AGENT_BROWSER_SESSION=agent2 agent-browser --cdp $CDP tab new
AGENT_BROWSER_SESSION=agent2 agent-browser --cdp $CDP open craigslist.org
AGENT_BROWSER_SESSION=agent1 agent-browser --cdp $CDP tab new
AGENT_BROWSER_SESSION=agent1 agent-browser --cdp $CDP open wikipedia.org

AGENT_BROWSER_SESSION=agent1 agent-browser --cdp $CDP tab
AGENT_BROWSER_SESSION=agent2 agent-browser --cdp $CDP tab

agent-browser --cdp $CDP close --all # close all sessions
agent-browser --cdp $CDP tab close 0 # close all but the last tab
agent-browser --cdp $CDP open about:blank # make the last tab a blank page
```

### Search

```sh
# test Tantivy
docker build -t tantivy-wrapper:latest app/search_engine/tantivy_wrapper
docker run --init --network host tantivy-wrapper:latest
# or run Cargo from `app/search_engine/tantivy_wrapper`
./app/search_engine/tantivy_wrapper/test.sh
# testing hybrid indexing
cd app/search_engine
docker compose -f docker-compose-test.yml down
# optionally specify the index target:
# export TEST_ROOT=/home
docker compose -f docker-compose-test.yml up --build
# testing long-doc recall
wc -l ~/shakespeare.txt # 124185 lines
tail -n +$((1 + RANDOM % 124185)) ~/shakespeare.txt | head -n 20
search-cli keyword-search --tags '[fts_chunk:2]' -- sadness
search-cli search --tags '[filename:shakespeare.txt]' -- boat
search-cli search --tags '[ext:.txt]' # tag-only search
# in the sandbox environment:
search-cli --endpoint http://search_engine:8000 status
```

### Model API proxy

```sh
virtual_key="vk-openrouter"
docker exec -it sandbox-51-sandbox_env-1 \
    curl -sS http://sandbox_model_proxy:18790/v1/chat/completions \
    -H "Authorization: Bearer ${virtual_key}" \
    -H 'Content-Type: application/json' -d \
    '{"model": "minimax/minimax-m2.5:free", "messages": [{"role": "user", "content": "hi"}]}'
```

To list `model_id` from OpenAI API:
```sh
docker exec -it sandbox-51-sandbox_env-1 \
    curl -sS  http://sandbox_model_proxy:18790/models?client_version=1.0.0 \
    -H "Authorization: Bearer ${virtual_key}"
# alternatively, for other openai-compatible endpoints:
docker exec -it sandbox-51-sandbox_env-1 \
    curl -sS http://sandbox_model_proxy:18790/v1/models \
    -H "Authorization: Bearer ${virtual_key}"
```

### IM connectors

Testing IM connectors and AI models end to end (in a local sandbox debug mode):
```sh
TELEGRAM_BOT_TOKEN=_telegram_token_
TELEGRAM_ALLOWED_USERS=_telegram_user_id_
curl -X PUT http://localhost/mgr/api/v1/reload/connectors \
    -H "Content-Type: application/json" \
    -d @- <<EOF
[
  {
    "profile_id": "default",
    "rows": [
      {
        "provider": "Telegram",
        "key": {
          "bot_token": "${TELEGRAM_BOT_TOKEN}",
          "allowed_users": "${TELEGRAM_ALLOWED_USERS}"
        }
      }
    ]
  }
]
EOF

DISCORD_BOT_TOKEN=_discord_token_
DISCORD_ALLOWED_USERS=_discord_allow_user
curl -X PUT http://localhost/mgr/api/v1/reload/connectors \
    -H "Content-Type: application/json" \
    -d @- <<EOF
[
  {
    "profile_id": "default",
    "rows": [
      {
        "provider": "Discord",
        "key": {
          "bot_token": "${DISCORD_BOT_TOKEN}",
          "allowed_users": "${DISCORD_ALLOWED_USERS}"
        }
      }
    ]
  }
]
EOF

curl -X GET http://localhost/mgr/api/v1/connectors
```

### OpenAI Codex OAuth

```sh
jq '.tokens | {
    access_token,
    refresh_token,
    id_token,
    account_id,
}' ~/.codex/auth.json > ./secrets/codex.json

# list all model_id
ACCESS_TOKEN=$(jq -r '.access_token' ./secrets/codex.json)
curl -sS 'https://chatgpt.com/backend-api/codex/models?client_version=1.0.0' \
    -H "Authorization: Bearer ${ACCESS_TOKEN}" | jq -r '.models[] | .slug'

curl -X PUT http://localhost/mgr/api/v1/reload/agents \
    -H "Content-Type: application/json" \
    -d @- <<EOF
{
  "agents": [
    {
      "id": "default",
      "display_name": null,
      "model": {
        "provider": "openai-codex",
        "model_id": "openai/gpt-5.4-mini",
        "auth_method": "oauth_codex",
        "key": $(cat ./secrets/codex.json)
      }
    }
  ]
}
EOF

docker exec -u agent sandbox-51-sandbox_env-1 \
    hermes chat --quiet --query 'What model are you?'
```
(Note: the host and Hermes are still sharing the same token family. Whichever
application hits the natural expiration time first -- usually a couple of
weeks -- will consume the refresh token, instantly breaking the session for the
other application)

### Hermes API gateway

```sh
curl -b "JWT_Token=eyJh..." -H "Accept: application/json" \
    -H 'Authorization: Bearer hermes-api-server-key' \
    https://<node_id>.${DOMAIN}/openai-endpoint/v1/models
```

```sh
curl -b "JWT_Token=eyJh..." -H "Accept: application/json" \
    -H 'Authorization: Bearer hermes-api-server-key' \
    https://<node_id>.${DOMAIN}/openai-endpoint/v1/chat/completions \
    -d '{
      "model": "hermes-agent",
      "messages": [
        {
          "role": "user",
          "content": "What is your name? And what is your pwd output?"
        }
      ]
    }' \
    | jq -r '.choices[0].message.content'
```

### Billing and admission: local host setup

Set Stripe sandbox credentials in `secrets/config.env`:

```sh
export STRIPE_TEST_PUBLIC_KEY=pk_test_...
export STRIPE_TEST_SECRET_KEY=sk_test_...
```

`config.local.env` maps these to `STRIPE_*` after loading `config.env`.
Production uses the original `STRIPE_*` values. These are real Stripe sandbox
credentials.

No webhook secret or dashboard webhook is needed locally. With
`--billing-test`, bootstrap reads the Stripe CLI's webhook secret, deploys
billing with it, and starts a `stripe-listen` container that forwards sandbox
events to `https://localhost/billing/webhook/stripe`. Check it with
`docker logs -f stripe-listen`.

`./scripts/bootstrap.sh setup` creates a mocked subscription for the test user
(uid 2, customer `cus_mock_uid_2`) for fast tests without Stripe. Stripe cannot
check out that fake customer, so to test checkout or model package purchases,
run `./scripts/bootstrap.sh setup --billing-test`. It keeps `test@test.local` but
removes any mocked subscription, so the user can buy a plan through Stripe
sandbox checkout to create a real sandbox customer.

Only if you test locally:
```sh
PVE_IP=192.168.232.2
SSH_ADDR=root@$PVE_IP
ssh -T $SSH_ADDR < ./scripts/pve_sandboxer.sh
./scripts/pve_save_secrets.sh root "$PVE_IP"
# modify app/rq_provision/cloud-init/specs.ini `required_*`

export HOST_MEMORY_SPARE_GIB=0
export HOST_DISK_SPARE_GIB=$PVE_TEMPLATE_DISK_GIB
export GENERAL_ADMISSION_RESERVE_UNITS=1
# (deploy the stack) ...
```

### Admission APIs

```sh
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -X POST -H 'X-User-Uid: 1' \
    http://localhost:8000/internal/host/toggle-status/$PVE_IP | jq
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -H 'X-User-Uid: 1' http://localhost:8000/internal/host/state | jq
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -H 'X-User-Uid: 1' http://localhost:8000/api/v1/general_availability | jq
```

### Invite codes

```sh
source config.env
curl -s -X POST https://$GATEWAY_DOMAIN/auth/login \
    -H 'Content-Type: application/json' \
    -d '{"method": "email_and_password", "email": "admin", "password": "pass"}' \
    -c secrets/cookies.txt
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -s -X POST http://localhost:8000/internal/code/generate \
    -H 'X-User-Uid: 1' -H 'Content-Type: application/json' \
    -d '{"max_uses": 1, "expiry_hours": 42, "trial_hours_addition": 300, "model_quota_dollars_addition": 10}'
curl -s -X GET https://$GATEWAY_DOMAIN/admission/api/v1/code/validate/42F2C636 \
    -b secrets/cookies.txt
```

### Waitlist

```sh
# join
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -s -X PUT http://localhost:8000/api/v1/waitlist \
    -H 'X-User-Uid: 3' -H 'Content-Type: application/json' \
    -d '{"email": "oauth_only_user@bind_mail.local", "invite_code": "42F2C636"}' | jq
# quit
docker exec $(docker ps -q --filter "name=admission[^_]") \
    curl -s -X DELETE http://localhost:8000/api/v1/waitlist \
    -H 'X-User-Uid: 3' | jq
```

### Associated UIDs and email sending

```sh
# query associated UIDs in terms of used Emails
docker exec $(docker ps -q --filter "name=rq_api") \
    curl -s http://billing:8000/internal/associated-uids/123
# email sending
docker exec $(docker ps -q --filter "name=auth[^_]") \
    node email.js --sendto your@email.com
```

### Mocked billing data and trials

These commands edit only the local database and do not call Stripe.
```sh
# mock a free-trial subscription
docker exec $(docker ps -q --filter "name=billing[^_]") \
    python test.py --uid 1 --plan-name free_trial

# delete locally mocked billing data for a user
docker exec $(docker ps -q --filter "name=billing[^_]") \
    python test.py --uid 1 --delete

# backdate the trial so only 30 seconds remain, then watch the billing
# enforcer delete the sandbox on its next 60-second cycle
docker exec $(docker ps -q --filter "name=billing[^_]") \
    python test.py --uid 2 --set-trial-remaining 30
docker logs --tail 20 $(docker ps -q --filter "name=rq_billing_enforcer")
# reset the trial back to fresh when done
docker exec $(docker ps -q --filter "name=billing[^_]") \
    python test.py --uid 2 --reset-trial-usage
```

To allow a mocked user to create more sandboxes (pgweb):
```sql
UPDATE "BillingSubs" SET quantity = 2 WHERE uid = 123456;
```
For real Stripe subscriptions, webhooks overwrite this; use the Stripe
Dashboard instead (see next section).

### Long-running free-trial test account

1. Subscribe the account to the free trial plan.
2. In the Stripe dashboard, open Customers -> the test customer -> the free
   subscription, and click "Don't cancel" to remove its scheduled cancellation
   so it renews monthly.
3. To allow more sandboxes, click "Update subscription" on the same
   subscription and set the quantity (e.g. `3`) and choose "Apply immediately".
   The webhook then instantly syncs the quantity to `BillingSubs.quantity`.
4. Redeem a code with a huge `trial_hours_addition` (under ~596000; larger
   overflows an integer), and again whenever model usage gets low: each
   redeem adds the code's model quota and resets the trial. If the quota
   already ran out, model access comes back within 30 seconds, at the next
   model key sync.
