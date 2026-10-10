import json
import os
import random
from contextlib import contextmanager
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import psycopg

from task_utils import UserFacingError, DB_URL


ADMISSION_URL = os.getenv("ADMISSION_URL", "http://admission:8000").rstrip("/")
MAX_TARGET_ATTEMPTS = int(os.getenv("MAX_TARGET_ATTEMPTS", "2"))
RESERVATION_TTL_SECONDS = int(os.getenv("RESERVATION_TTL_SECONDS", "900"))


def create_table():
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        cur.execute('''
            CREATE TABLE IF NOT EXISTS "ProvisionReservation" (
                id SERIAL PRIMARY KEY,
                target TEXT NOT NULL,
                units INTEGER NOT NULL,
                expires_at TIMESTAMPTZ NOT NULL
            )
        ''')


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


@contextmanager
def lock_target(provider, target, resource):
    lock_key = f"{provider}:{target}:{resource}"
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        # Only one worker can allocate this resource on this target at a time.
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (lock_key,))
        yield


@contextmanager
def _reserve(provider, target, requested_units, get_free_units_fn):
    reservation_target = f"{provider}:{target}"
    # Let K = reservation_target, the advisory lock key for this provider and host.

    # This "with" transaction is essentially an atomic test-and-increment operation.
    with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
        # Acquire K. Another transaction requesting K waits here until this
        # transaction ends.
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))", (reservation_target,)
        )
        # Delete expired reservations for this host.
        cur.execute('''
            DELETE FROM "ProvisionReservation"
            WHERE target = %s AND expires_at <= now()
        ''', (reservation_target,))

        # Add up already requested units on this host.
        cur.execute('''
            SELECT COALESCE(SUM(units), 0)
            FROM "ProvisionReservation"
            WHERE target = %s
        ''', (reservation_target,))

        already_requested_units = cur.fetchone()[0]
        if get_free_units_fn(target) - already_requested_units < requested_units:
            # Raising exits the psycopg `with` block, which rolls back the
            # transaction. PostgreSQL then releases the host lock automatically.
            raise UserFacingError(
                "host_capacity_unavailable",
                "Server capacity is temporarily unavailable. Please try again later.",
            )

        cur.execute('''
            INSERT INTO "ProvisionReservation" (target, units, expires_at)
            VALUES (%s, %s, now() + make_interval(secs => %s))
            RETURNING id
        ''', (reservation_target, requested_units, RESERVATION_TTL_SECONDS))
        reservation_id = cur.fetchone()[0]

    # `with` ends! So here we commit/release(K), so provisioning can run in parallel
    try:
        # Python runs the provisioning code here until it returns or raises.
        yield
    finally:
        # Python runs finally after provisioning returns or raises. A killed
        # worker cannot run it, so its reservation is later removed by TTL.
        try:
            with psycopg.connect(DB_URL) as conn, conn.cursor() as cur:
                # On success, Proxmox live usage now must include the complete VM.
                # On failure, the request should no longer claim units.
                # Delete this row from the in-flight requests counter in either case.
                cur.execute(
                    'DELETE FROM "ProvisionReservation" WHERE id = %s',
                    (reservation_id,),
                )
        except Exception as exc:
            # Ignore cleanup DB failures. Raising here after a successful provision
            # would make try_targets() continue to another host and create a duplicate
            # VM. The leftover reservation remains counted only until its TTL expires.
            print(f"Reservation cleanup failed: {reservation_id}: {exc}", flush=True)


def try_targets(
    provider, requested_units, fallback_targets, get_free_units_fn, allocate_fn
):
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
            with _reserve(provider, target, requested_units, get_free_units_fn):
                return allocate_fn(target)
        except Exception as exc:
            print(f"{target}: {type(exc).__name__}: {exc}", flush=True)

    raise UserFacingError(
        "host_capacity_unavailable",
        "Server capacity is temporarily unavailable. Please try again later.",
    )
