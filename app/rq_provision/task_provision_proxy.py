import os
import requests
from task_utils import update_job_meta

GATEWAY_DOMAIN = os.getenv("GATEWAY_DOMAIN", None)
GATEWAY_ADMIN_URL = os.getenv("GATEWAY_ADMIN_URL", None)
GATEWAY_ADMIN_KEY = os.getenv("GATEWAY_ADMIN_KEY", None)
LOGIN_REDIRECT_URL = os.getenv("LOGIN_REDIRECT_URL")
LOGIN_REDIRECT_URL_ARGKEY = os.getenv("LOGIN_REDIRECT_URL_ARGKEY", "next")
login_redirect_prefix = f"{LOGIN_REDIRECT_URL}?{LOGIN_REDIRECT_URL_ARGKEY}="


# APISIX plugin flow for this route:
# 1. redirect runs first for HTTP requests and sends clients to the same URL
#    over HTTPS before any sandbox auth/upstream handling.
# 2. jwt-auth runs in the request access phase. It verifies the JWT itself and
#    stores the decoded token in ctx.jwt_auth_payload, but it does not check
#    whether the token belongs to this sandbox user.
# 3. serverless-post-function then runs in the access phase, after jwt-auth. It
#    authorizes special URIs with different auth methods, and also verifies that
#    the JWT uid matches the sandbox owner before proxying to the upstream.
# 4. If the request is allowed, APISIX proxies it to the upstream sandbox and
#    receives the upstream response.
# 5. The serverless-pre-function below is configured with phase=header_filter,
#    so it runs on response headers, after upstream response. It converts 401
#    responses into browser login redirects for non-JSON requests.
def task_provision_mtls_proxy(**_vars):
    update_job_meta("progress", "Setting up mTLS proxy")

    user_uid = _vars['meta']['user_uid']
    node_id = _vars['dep_result']['ProvisionVPS']['node_id']
    public_ip = _vars['dep_result']['ProvisionVPS']['public_ips'][0]
    upstream_port = _vars['dep_result']['ProvisionVPS'].get('upstream_port', 443)

    # wopi_token is generated on-the-flow in specs.ini for sandbox-only nodes
    wopi_token = _vars['dep_result']['ProvisionVPS'].get('wopi_token', "NA")

    # WOPI and WebDAV use their own authentication.
    auth_bypass_meta = {
        "filter": [
            ["uri", "!", "~~", "^(/file-api/wopi/|/webdav(/|$))"]
        ]
    }
    # The relay_sandbox_mgr_request and relay_sandbox_metrics_request use
    # http://gateway/... to bypass Cloudflare, so we skip http2https for /mgr
    # and /node-metrics requests. Both keep requiring JWT.
    http_bypass_meta = {
        "filter": [
            ["uri", "!", "~~", "^/(mgr|node-metrics)"]
        ]
    }
    route_id = f"sandbox-{node_id}"
    host = f"{node_id}.{GATEWAY_DOMAIN}"
    data = {
        "name": f"{route_id}-route",
        "hosts": [host],
        "uris": [
            "/*"
        ],
        "enable_websocket": True,
        "upstream": {
            "scheme": "https",
            "type": "roundrobin",
            "nodes": {
                f"{public_ip}:{upstream_port}": 1
            },
            "pass_host": "pass",
            "tls": {
                "client_cert_id": "gateway-mtls-client",
                "verify": True
            }
        },
        "plugins": {
            "redirect": {
                "http_to_https": True,
                "ret_code": 308,
                "_meta": http_bypass_meta
            },
            "cors": {
                "allow_origins": "**",
                "allow_methods": "**",
                "allow_headers": "**",
                "allow_credential": True,
                "_meta": auth_bypass_meta
            },
            "jwt-auth": {
                "cookie": os.getenv("JWT_COOKIE_NAME", "JWT_Token"),
                "header": "X-Gateway-JWT",
                "key_claim_name": "iss",
                "store_in_ctx": True,
                "_meta": auth_bypass_meta
            },
            "serverless-pre-function": {
                "phase": "header_filter",
                "functions": [
                    "return function(conf, ctx)\n"
                    "  if ngx.status == 401 then\n"
                    "    local accept = ngx.req.get_headers()['Accept'] or ''\n"
                    "    if string.find(accept, 'application/json') then\n"
                    "      return\n"
                    "    end\n"
                    "    local host = ngx.var.http_host or ngx.var.host\n"
                    "    local req_url = ngx.var.scheme .. '://' .. host .. ngx.var.request_uri\n"
                    "    local es_req_url = ngx.escape_uri(req_url)\n"
                    "    ngx.status = 302\n"
                    f"    ngx.header['Location'] = '{login_redirect_prefix}' .. es_req_url\n"
                    "  end\n"
                    "end"
                ],
                "_meta": auth_bypass_meta
            },
            "serverless-post-function": {
                "functions": [
                    "return function(conf, ctx)\n"
                    "  local uri = ctx.var.uri\n"
                    "  if string.match(uri, '^/file%-api/wopi/') then\n"
                    "    local auth = ngx.req.get_headers()['Authorization']\n"
                    f"    if auth ~= 'Bearer {wopi_token}' then\n"
                    "      return 401, { error = 'Unauthorized WOPI access' }\n"
                    "    end\n"
                    "    return\n"
                    "  end\n"
                    "  if uri == '/webdav' or string.match(uri, '^/webdav/') then\n"
                    # Make browsers download the file instead of opening it as a page.
                    # Otherwise Bob can save evil.html in his sandbox and send Alice
                    # https://bob:<token>@<bob-node>.<domain>/webdav/evil.html
                    # The login cookie covers every subdomain, so the page's script
                    # could read Alice's sandbox as Alice.
                    # Sync clients, e.g. rclone, save the file either way.
                    "    ngx.header['Content-Disposition'] = 'attachment'\n"
                    "    return\n"
                    "  end\n"
                    "  local jwt = ctx.jwt_auth_payload\n"
                    f"  if not jwt or tostring(jwt.uid) ~= '{user_uid}' then\n"
                    "    return 403, { error = 'Forbidden: Sandbox user mismatch.' }\n"
                    "  end\n"
                    "end"
                ]
            }
        }
    }

    headers = {
        "X-API-KEY": GATEWAY_ADMIN_KEY,
        "Content-Type": "application/json"
    }
    admin_url = f"{GATEWAY_ADMIN_URL}/routes/{route_id}"
    response = requests.put(admin_url, headers=headers, json=data, timeout=10)

    if not response.ok: print(f"🚨 {response.text}")
    response.raise_for_status()

    update_job_meta("progress", "route successfully created")
    return {
        "host": host,
        "route_id": route_id,
        "upstream_ip": public_ip,
        "upstream_port": upstream_port,
        "message": "mTLS proxy established"
    }


def task_teardown_mtls_proxy(route_id, **kwargs):
    update_job_meta("progress", "Tearing down mTLS proxy")

    headers = {
        "X-API-KEY": GATEWAY_ADMIN_KEY
    }
    admin_url = f"{GATEWAY_ADMIN_URL}/routes/{route_id}"
    response = requests.delete(admin_url, headers=headers, timeout=10)

    if response.status_code == 404:
        return {"error": "not_found", "route_id": route_id}
    response.raise_for_status()

    update_job_meta("progress", "route successfully deleted")
    return {"status": "deleted", "route_id": route_id}
