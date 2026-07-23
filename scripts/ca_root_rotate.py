#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path


parser = argparse.ArgumentParser()
parser.add_argument("--stack", default="swarm-1")
parser.add_argument("--volume")
operation = parser.add_mutually_exclusive_group(required=True)
operation.add_argument("--list", action="store_true")
operation.add_argument("--create", metavar="DURATION")
operation.add_argument("--activate", metavar="CERT_ID")
operation.add_argument("--remove", metavar="CERT_ID")
operation.add_argument("--verify", nargs=2, metavar=("CERT_ID", "SANDBOX"))
parser.add_argument("--force", action="store_true")
args = parser.parse_args()

CONTAINER = subprocess.run(
    [
        "docker", "ps", "-q", "--filter",
        f"label=com.docker.swarm.service.name={args.stack}_step_ca",
    ],
    check=True,
    capture_output=True,
    text=True,
).stdout.strip()

MOUNT = Path(
    subprocess.run(
        [
            "docker", "volume", "inspect", "--format", "{{ .Mountpoint }}",
            args.volume or f"{args.stack}_step_data",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
)

CA_JSON = MOUNT / "config/ca.json"
DEFAULTS_JSON = MOUNT / "config/defaults.json"


def step(*args, check=True):
    return subprocess.run(
        ["docker", "exec", CONTAINER, "step", *args],
        check=check,
        capture_output=True,
        text=True,
    )


def cert_files(root):
    path = Path(root["path"])
    name = path.stem.removeprefix("root_")
    return (
        f"/home/step/secrets/root_{name}_key",
        f"/home/step/certs/intermediate_{name}{path.suffix}",
        f"/home/step/secrets/intermediate_{name}_key",
    )


def certs():
    config = json.loads(CA_JSON.read_text())
    root_paths = config["root"]
    if isinstance(root_paths, str):
        root_paths = [root_paths]
    active = next(
        root
        for root in root_paths
        if step(
            "certificate", "verify", config["crt"], "--roots", root, check=False
        ).returncode
        == 0
    )

    result = {}
    for path in root_paths:
        info = json.loads(
            step("certificate", "inspect", path, "--format", "json").stdout
        )
        result[info["fingerprint_sha256"]] = {
            "path": path,
            "subject": info["subject_dn"],
            "expires": info["validity"]["end"],
            "active": path == active,
        }
    return result


def reload():
    subprocess.run(
        ["docker", "kill", "--signal", "HUP", CONTAINER],
        check=True,
        capture_output=True,
    )


def activate(fingerprint, root):
    _, intermediate, intermediate_key = cert_files(root)
    config = json.loads(CA_JSON.read_text())
    old_roots = config["root"]
    if isinstance(old_roots, str):
        old_roots = [old_roots]
    config.update(
        root=[root["path"], *[path for path in old_roots if path != root["path"]]],
        crt=intermediate,
        key=intermediate_key,
    )
    defaults = json.loads(DEFAULTS_JSON.read_text())
    defaults.update(fingerprint=fingerprint, root=root["path"])
    CA_JSON.write_text(json.dumps(config, indent=2) + "\n")
    DEFAULTS_JSON.write_text(json.dumps(defaults, indent=2) + "\n")
    reload()
    print(f"Activated: {fingerprint}")


def publish(root):
    config = json.loads(CA_JSON.read_text())
    roots = config["root"]
    if isinstance(roots, str):
        roots = [roots]
    config["root"] = [*roots, root]
    CA_JSON.write_text(json.dumps(config, indent=2) + "\n")
    reload()


def create_cert(expire_after):
    name = uuid.uuid4().hex
    root = f"/home/step/certs/root_{name}.crt"
    root_key = f"/home/step/secrets/root_{name}_key"
    intermediate = f"/home/step/certs/intermediate_{name}.crt"
    intermediate_key = f"/home/step/secrets/intermediate_{name}_key"
    password = "/home/step/secrets/password"

    try:
        step(
            "certificate", "create", "SmallStepCA Root", root, root_key,
            "--profile", "root-ca",
            "--not-after", expire_after,
            "--password-file", password,
        )
        info = json.loads(
            step("certificate", "inspect", root, "--format", "json").stdout
        )
        step(
            "certificate", "create", "SmallStepCA Intermediate",
            intermediate, intermediate_key,
            "--profile", "intermediate-ca",
            "--ca", root,
            "--ca-key", root_key,
            "--ca-password-file", password,
            "--password-file", password,
            "--not-after", info["validity"]["end"],
        )
    except Exception:
        subprocess.run(
            [
                "docker", "exec", CONTAINER, "rm", "-f",
                root, root_key, intermediate, intermediate_key,
            ]
        )
        raise

    publish(root)
    print(f"Created: {info['fingerprint_sha256']}")


def remove_cert(fingerprint, force):
    root = certs()[fingerprint]
    if root["active"]:
        raise RuntimeError("cannot remove the active root")
    if (
        datetime.fromisoformat(root["expires"].replace("Z", "+00:00"))
        > datetime.now(timezone.utc)
        and not force
    ):
        raise RuntimeError("root has not expired; use --force")

    config = json.loads(CA_JSON.read_text())
    config["root"].remove(root["path"])
    CA_JSON.write_text(json.dumps(config, indent=2) + "\n")
    reload()

    for path in (root["path"], *cert_files(root)):
        (MOUNT / Path(path).relative_to("/home/step")).unlink(missing_ok=True)
    print(f"Removed: {fingerprint}")


def verify_cert(fingerprint, sandbox):
    root = certs()[fingerprint]
    _, intermediate, intermediate_key = cert_files(root)
    name = uuid.uuid4().hex
    client_cert = f"/home/step/certs/.verify-{name}.pem"
    client_key = f"/home/step/secrets/.verify-{name}.key"

    try:
        step(
            "certificate", "create", "ca-root-rotation-verify",
            client_cert, client_key,
            "--profile", "leaf",
            "--ca", intermediate,
            "--ca-key", intermediate_key,
            "--ca-password-file", "/home/step/secrets/password",
            "--bundle",
            "--not-after", "5m",
            "--no-password", "--insecure",
        )
        subprocess.run(
            [
                "curl", "-sS", "-o", "/dev/null",
                "--cert", str(MOUNT / Path(client_cert).relative_to("/home/step")),
                "--key", str(MOUNT / Path(client_key).relative_to("/home/step")),
                "--cacert", str(MOUNT / Path(root["path"]).relative_to("/home/step")),
                sandbox if "://" in sandbox else f"https://{sandbox}",
            ],
            check=True,
        )
    finally:
        subprocess.run(
            ["docker", "exec", CONTAINER, "rm", "-f", client_cert, client_key]
        )

    print(f"mTLS verified in both directions: {fingerprint}")


try:
    if args.list:
        print(json.dumps(certs(), indent=2))
    elif args.create:
        create_cert(args.create)
    elif args.activate:
        activate(args.activate, certs()[args.activate])
    elif args.remove:
        remove_cert(args.remove, args.force)
    else:
        verify_cert(*args.verify)
except (RuntimeError, subprocess.CalledProcessError, ValueError) as error:
    print(f"error: {error}", file=sys.stderr)
    raise SystemExit(1)
