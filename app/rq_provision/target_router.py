import json
import os
import random
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from task_utils import UserFacingError


ADMISSION_URL = os.getenv("ADMISSION_URL", "http://admission:8000").rstrip("/")
MAX_TARGET_ATTEMPTS = int(os.getenv("MAX_TARGET_ATTEMPTS", "2"))


def _discover_targets(provider: str, requested_units: int, fallback_targets):
    """Find targets for the requested units, falling back if Admission is down."""
    try:
        query = urlencode({"provider": provider, "requested_units": requested_units})
        req = Request(
            f"{ADMISSION_URL}/api/v1/host/state?{query}",
            headers={"X-User-Uid": "1"},
        )
        with urlopen(req, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))["candidates"]
    except (URLError, TimeoutError, ValueError, KeyError) as exc:
        print(
            f"Admission unavailable; using {provider} fallback targets: {exc}",
            flush=True,
        )
        return fallback_targets


def try_targets(provider, requested_units, fallback_targets, allocate):
    """Route allocation through freshly discovered targets."""
    attempted = set()

    while len(attempted) < MAX_TARGET_ATTEMPTS:
        targets = [
            target
            for target in _discover_targets(provider, requested_units, fallback_targets)
            if target not in attempted
        ]
        if not targets:
            break
        target = random.choice(targets)
        attempted.add(target)
        try:
            return allocate(target)
        except Exception as exc:
            print(f"{target}: {type(exc).__name__}: {exc}", flush=True)

    raise UserFacingError(
        "host_capacity_unavailable",
        "Server capacity is temporarily unavailable. Please try again later.",
    )
