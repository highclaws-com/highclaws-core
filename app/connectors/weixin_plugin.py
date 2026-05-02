import json
import time
import uuid
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response


ILINK_BASE_URL = "https://ilinkai.weixin.qq.com"
WEIXIN_CDN_BASE_URL = "https://novac2c.cdn.weixin.qq.com/c2c"
ILINK_APP_ID = "bot"
ILINK_APP_CLIENT_VERSION = (2 << 16) | (2 << 8) | 0
EP_GET_BOT_QR = "ilink/bot/get_bot_qrcode"
EP_GET_QR_STATUS = "ilink/bot/get_qrcode_status"
QR_TIMEOUT_SECONDS = 35
SESSION_TTL_SECONDS = 10 * 60


@dataclass
class QRSession:
    qrcode_value: str
    qrcode_url: str
    current_base_url: str = ILINK_BASE_URL
    created_at: float = field(default_factory=time.time)
    key: dict[str, str] | None = None


router = APIRouter(prefix="/api/v1/connectors/weixin/qr")
_sessions: dict[str, QRSession] = {}


def _cleanup_sessions() -> None:
    now = time.time()
    expired = [sid for sid, sess in _sessions.items() if now - sess.created_at > SESSION_TTL_SECONDS]
    for sid in expired:
        _sessions.pop(sid, None)


def _require_session(session_id: str) -> QRSession:
    _cleanup_sessions()
    sess = _sessions.get(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="QR session not found or expired")
    return sess


def _ilink_get(base_url: str, endpoint: str) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/{endpoint}"
    request = urllib.request.Request(
        url,
        headers={
            "iLink-App-Id": ILINK_APP_ID,
            "iLink-App-ClientVersion": str(ILINK_APP_CLIENT_VERSION),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=QR_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"iLink request failed: {e}")


@router.post("/start")
def start_qr() -> dict[str, str]:
    _cleanup_sessions()
    qr_resp = _ilink_get(ILINK_BASE_URL, f"{EP_GET_BOT_QR}?bot_type=3")
    qrcode_value = str(qr_resp.get("qrcode") or "")
    qrcode_url = str(qr_resp.get("qrcode_img_content") or "")
    if not qrcode_value:
        raise HTTPException(status_code=502, detail="iLink QR response did not include qrcode")

    session_id = uuid.uuid4().hex
    _sessions[session_id] = QRSession(
        qrcode_value=qrcode_value,
        qrcode_url=qrcode_url or qrcode_value,
    )
    return {
        "session_id": session_id,
        "image_url": f"/api/v1/connectors/weixin/qr/{session_id}.svg",
        "status_url": f"/api/v1/connectors/weixin/qr/{session_id}/status",
    }


@router.get("/{session_id}.svg")
def qr_svg(session_id: str) -> Response:
    sess = _require_session(session_id)
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError as e:
        raise HTTPException(status_code=500, detail="Install qrcode to render QR SVG") from e

    img = qrcode.make(sess.qrcode_url, image_factory=qrcode.image.svg.SvgImage)
    return Response(content=img.to_string(encoding="unicode"), media_type="image/svg+xml")


@router.get("/{session_id}/status")
def qr_status(session_id: str) -> dict[str, Any]:
    sess = _require_session(session_id)
    if sess.key:
        return {"status": "confirmed", "key": _public_key(sess.key)}

    status_resp = _ilink_get(
        sess.current_base_url,
        f"{EP_GET_QR_STATUS}?qrcode={sess.qrcode_value}",
    )
    status = str(status_resp.get("status") or "wait")
    if status == "scaned_but_redirect":
        redirect_host = str(status_resp.get("redirect_host") or "")
        if redirect_host:
            sess.current_base_url = f"https://{redirect_host}"
    elif status == "confirmed":
        account_id = str(status_resp.get("ilink_bot_id") or "")
        token = str(status_resp.get("bot_token") or "")
        if not account_id or not token:
            raise HTTPException(status_code=502, detail="iLink confirmed but returned incomplete credentials")
        sess.key = {
            "account_id": account_id,
            "token": token,
            "base_url": str(status_resp.get("baseurl") or ILINK_BASE_URL).rstrip("/"),
            "cdn_base_url": WEIXIN_CDN_BASE_URL,
            "dm_policy": "pairing",
            "allow_all_users": "false",
            "allowed_users": "",
            "group_policy": "disabled",
            "group_allowed_users": "",
            "home_channel": str(status_resp.get("ilink_user_id") or ""),
        }
        return {"status": "confirmed", "key": _public_key(sess.key)}

    return {"status": status}


@router.get("/{session_id}/key")
def qr_key(session_id: str) -> dict[str, Any]:
    sess = _require_session(session_id)
    if not sess.key:
        raise HTTPException(status_code=409, detail="QR login is not confirmed yet")
    return {"key": sess.key}


def _public_key(key: dict[str, str]) -> dict[str, str]:
    token = key.get("token", "")
    return {
        "account_id": key.get("account_id", ""),
        "home_channel": key.get("home_channel", ""),
        "base_url": key.get("base_url", ""),
        "token": f"{token[:6]}...{token[-4:]}" if len(token) > 12 else "<redacted>",
    }
