import base64
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from embit import bech32, ec

from oauth_plugin import USER_AGENT

opener = urllib.request.build_opener(urllib.request.ProxyHandler({
    "http": os.environ["SMOKESCREEN_URL"],
    "https": os.environ["SMOKESCREEN_URL"],
}))


def _request(url: str, body: bytes | None = None, headers: dict[str, str] | None = None) -> Any:
    request = urllib.request.Request(url, data=body, headers={
        "User-Agent": USER_AGENT,
        "Content-Type": "application/json",
        **(headers or {}),
    })
    try:
        with opener.open(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        raise ValueError(f"Buzz relay rejected {urlsplit(url).path}: {e.read().decode()}")


def _nip98(private_key: ec.PrivateKey, url: str, body: bytes) -> str:
    pubkey = private_key.xonly().hex()
    tags = [["u", url], ["method", "POST"], ["payload", hashlib.sha256(body).hexdigest()]]
    created_at = int(time.time())
    serialized = json.dumps([0, pubkey, created_at, 27235, tags, ""], separators=(",", ":"))
    event_id = hashlib.sha256(serialized.encode()).digest()
    event = {
        "id": event_id.hex(),
        "pubkey": pubkey,
        "created_at": created_at,
        "kind": 27235,
        "tags": tags,
        "content": "",
        "sig": private_key.schnorr_sign(event_id).serialize().hex(),
    }
    return "Nostr " + base64.b64encode(json.dumps(event).encode()).decode()


def prepare_key(key: dict[str, Any]) -> None:
    if not key.get("private_key"):
        data = bech32.convertbits(os.urandom(32), 8, 5)
        key["private_key"] = bech32.bech32_encode(bech32.Encoding.BECH32, "nsec", data)
    invite = urlsplit(key["invite_url"])
    relay_url = f"https://{invite.netloc}"
    code = invite.path.removeprefix("/invite/")
    _, _, data = bech32.bech32_decode(key["private_key"])
    private_key = ec.PrivateKey(bytes(bech32.convertbits(data, 5, 8, False)))

    claim: dict[str, Any] = {"code": code}
    policy = _request(f"{relay_url}/api/join-policy").get("policy")
    if policy:
        acceptance = {"code": code, "policy_version": policy["version"], "age_confirmed": True}
        claim["policy_receipt"] = _request(
            f"{relay_url}/api/invites/accept-policy",
            json.dumps(acceptance).encode(),
        )["receipt"]

    claim_url = f"{relay_url}/api/invites/claim"
    body = json.dumps(claim).encode()
    _request(claim_url, body, {"Authorization": _nip98(private_key, claim_url, body)})
    key["relay_url"] = relay_url
