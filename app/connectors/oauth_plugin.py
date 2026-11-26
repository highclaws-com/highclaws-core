import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel


CODEX_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
CODEX_AUTHORIZE_URL = "https://auth.openai.com/oauth/authorize"
CODEX_TOKEN_URL = "https://auth.openai.com/oauth/token"
CODEX_REDIRECT_URI = "http://localhost:1455/auth/callback"
CODEX_SCOPE = "openid profile email offline_access"
XAI_CLIENT_ID = "b1a00492-073a-47ea-816f-4c329264a828"
XAI_DISCOVERY_URL = "https://auth.x.ai/.well-known/openid-configuration"
XAI_DEVICE_CODE_URL = "https://auth.x.ai/oauth2/device/code"
XAI_SCOPE = "openid profile email offline_access grok-cli:access api:access"
CODEX_API_URL = "https://chatgpt.com/backend-api/codex"
XAI_API_URL = "https://api.x.ai/v1"
DEVICE_CODE_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:device_code"
MODEL_TEST_PROMPT = "Reply with only the word OK."
USER_AGENT = "HermesAgent/1.0"
REQUEST_TIMEOUT_SECONDS = 20
SESSION_TTL_SECONDS = 10 * 60


@dataclass
class OAuthSession:
    provider: str
    state: str = ""
    code_verifier: str = ""
    device_code: str = ""
    token_endpoint: str = ""
    created_at: float = field(default_factory=time.time)


class StartPayload(BaseModel):
    provider: str


class FinishPayload(BaseModel):
    callback_url: str | None = None


class ModelIdsPayload(BaseModel):
    provider: str
    access_token: str


class ModelTestPayload(ModelIdsPayload):
    model_id: str


router = APIRouter(prefix="/api/v1/models/oauth")
_sessions: dict[str, OAuthSession] = {}


def _cleanup_sessions() -> None:
    now = time.time()
    for sid, sess in list(_sessions.items()):
        if now - sess.created_at > SESSION_TTL_SECONDS:
            _sessions.pop(sid, None)


def _add_session(sess: OAuthSession) -> str:
    session_id = secrets.token_hex(16)
    _cleanup_sessions()
    _sessions[session_id] = sess
    return session_id


def _require_session(session_id: str) -> OAuthSession:
    _cleanup_sessions()
    sess = _sessions.get(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="OAuth session not found or expired")
    return sess


def _drop_session(session_id: str) -> None:
    _sessions.pop(session_id, None)


def _upstream_error(body: str) -> str | None:
    try:
        return json.loads(body).get("error")
    except ValueError:
        return None


def _request(
    url: str,
    form: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    access_token: str | None = None,
    accept: str = "application/json",
    extra_headers: dict[str, str] | None = None,
) -> str | None:
    headers = {
        "Accept": accept,
        "User-Agent": USER_AGENT,
        **(extra_headers or {}),
    }
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return response.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        if _upstream_error(detail) in ("authorization_pending", "slow_down"):
            return None
        raise HTTPException(status_code=502, detail=f"{url} returned {e.code}: {detail}")
    except (urllib.error.URLError, TimeoutError) as e:
        raise HTTPException(status_code=502, detail=f"{url} failed: {e}")


def _request_json(url: str, form: dict[str, str] | None = None, **kwargs) -> Any:
    text = _request(url, form, **kwargs)
    return None if text is None else json.loads(text)


def _codex_headers(access_token: str) -> dict[str, str]:
    payload = access_token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    return {"ChatGPT-Account-ID": claims["https://api.openai.com/auth"]["chatgpt_account_id"]}


def _key(tokens: dict[str, Any]) -> dict[str, str]:
    if not tokens.get("access_token") or not tokens.get("refresh_token"):
        raise HTTPException(status_code=502, detail="OAuth token response is missing tokens")
    key = {"access_token": tokens["access_token"], "refresh_token": tokens["refresh_token"]}
    if tokens.get("id_token"):
        key["id_token"] = tokens["id_token"]
    if tokens.get("expires_in"):
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tokens["expires_in"]))
        key["expires_at"] = expires_at.isoformat()
    return key


def _start_codex() -> dict[str, str]:
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = base64.urlsafe_b64encode(
        hashlib.sha256(code_verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    state = secrets.token_urlsafe(32)
    session_id = _add_session(OAuthSession(
        provider="openai-codex", state=state, code_verifier=code_verifier,
    ))
    url = f"{CODEX_AUTHORIZE_URL}?" + urllib.parse.urlencode({
        "response_type": "code",
        "client_id": CODEX_CLIENT_ID,
        "redirect_uri": CODEX_REDIRECT_URI,
        "scope": CODEX_SCOPE,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "id_token_add_organizations": "true",
        "state": state,
    })
    return {"session_id": session_id, "url": url}


def _start_xai() -> dict[str, str]:
    token_endpoint = _request_json(XAI_DISCOVERY_URL)["token_endpoint"]
    device = _request_json(XAI_DEVICE_CODE_URL, {"client_id": XAI_CLIENT_ID, "scope": XAI_SCOPE})
    session_id = _add_session(OAuthSession(
        provider="xai-oauth",
        device_code=device["device_code"],
        token_endpoint=token_endpoint,
    ))
    return {
        "session_id": session_id,
        "url": device["verification_uri_complete"],
        "user_code": device["user_code"],
    }


def _finish_codex(sess: OAuthSession, callback_url: str | None) -> dict[str, Any]:
    query = urllib.parse.parse_qs(urllib.parse.urlparse(callback_url or "").query)
    if query.get("state", [""])[0] != sess.state or not query.get("code"):
        raise HTTPException(status_code=400, detail="Invalid OAuth callback URL")
    tokens = _request_json(CODEX_TOKEN_URL, {
        "grant_type": "authorization_code",
        "code": query["code"][0],
        "redirect_uri": CODEX_REDIRECT_URI,
        "client_id": CODEX_CLIENT_ID,
        "code_verifier": sess.code_verifier,
    })
    return {"status": "confirmed", "key": _key(tokens)}


def _finish_xai(sess: OAuthSession) -> dict[str, Any]:
    tokens = _request_json(sess.token_endpoint, {
        "grant_type": DEVICE_CODE_GRANT_TYPE,
        "client_id": XAI_CLIENT_ID,
        "device_code": sess.device_code,
    })
    if tokens is None:
        return {"status": "pending"}
    return {"status": "confirmed", "key": _key(tokens)}


@router.post("/start")
def start_oauth(payload: StartPayload) -> dict[str, str]:
    if payload.provider == "openai-codex":
        return _start_codex()
    elif payload.provider == "xai-oauth":
        return _start_xai()
    else:
        raise HTTPException(status_code=400, detail=f"No OAuth login for {payload.provider}")


@router.post("/ids")
def list_model_ids(payload: ModelIdsPayload) -> list[str]:
    if payload.provider == "openai-codex":
        models = _request_json(
            f"{CODEX_API_URL}/models?client_version=1.0.0",
            access_token=payload.access_token,
            extra_headers=_codex_headers(payload.access_token),
        )["models"]
        return sorted(f"openai/{model['slug']}" for model in models)
    elif payload.provider == "xai-oauth":
        models = _request_json(
            f"{XAI_API_URL}/models", access_token=payload.access_token
        )["data"]
        return sorted(model["id"] for model in models)
    else:
        raise HTTPException(status_code=400, detail=f"No OAuth login for {payload.provider}")


@router.post("/test")
def test_model(payload: ModelTestPayload) -> dict[str, str]:
    if payload.provider == "openai-codex":
        events = _request(
            f"{CODEX_API_URL}/responses",
            body={
                "model": payload.model_id.removeprefix("openai/"),
                "instructions": "",
                "input": [{
                    "role": "user",
                    "content": [{"type": "input_text", "text": MODEL_TEST_PROMPT}],
                }],
                "store": False,
                "stream": True,
            },
            access_token=payload.access_token,
            accept="text/event-stream",
            extra_headers=_codex_headers(payload.access_token),
        )
        if "response.completed" not in events:
            raise HTTPException(status_code=502, detail=events[-500:])
    elif payload.provider == "xai-oauth":
        _request_json(
            f"{XAI_API_URL}/chat/completions",
            body={
                "model": payload.model_id,
                "messages": [{"role": "user", "content": MODEL_TEST_PROMPT}],
                "max_tokens": 16,
            },
            access_token=payload.access_token,
        )
    else:
        raise HTTPException(status_code=400, detail=f"No OAuth login for {payload.provider}")
    return {"status": "ok"}


@router.post("/{session_id}/finish")
def finish_oauth(session_id: str, payload: FinishPayload) -> dict[str, Any]:
    sess = _require_session(session_id)
    if sess.provider == "openai-codex":
        result = _finish_codex(sess, payload.callback_url)
    else:
        result = _finish_xai(sess)
    if result["status"] == "confirmed":
        _drop_session(session_id)
    return result
