#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path


parser = argparse.ArgumentParser()
subparsers = parser.add_subparsers(dest="subcommand", required=True)

swarm_parser = subparsers.add_parser("swarm")
swarm_parser.add_argument("--stack", default="swarm-1")
swarm_parser.add_argument("--volume")
swarm_op = swarm_parser.add_mutually_exclusive_group(required=True)
swarm_op.add_argument("--list", action="store_true")
swarm_op.add_argument("--create", nargs="?", const="87600h", metavar="DURATION")
swarm_op.add_argument("--activate", metavar="CERT_SHA256")
swarm_op.add_argument("--remove", metavar="CERT_SHA256")
swarm_op.add_argument("--verify", nargs=4, metavar=("CERT_SHA256", "SANDBOX_DOMAIN", "SANDBOX_IP", "SANDBOX_PORT"))
swarm_op.add_argument("--force-update-trust-or-renew-certs", action="store_true")
swarm_parser.add_argument("--force", action="store_true")

sandbox_parser = subparsers.add_parser("sandbox")
sandbox_op = sandbox_parser.add_mutually_exclusive_group(required=True)
sandbox_op.add_argument("--force-update-trust-or-renew-certs", action="store_true")
sandbox_op.add_argument("--show-trust-bundle", action="store_true")

args = parser.parse_args()

if args.subcommand == "swarm":
    CA_CONTAINER = subprocess.run(
        [
            "docker", "ps", "-q", "--filter",
            f"label=com.docker.swarm.service.name={args.stack}_step_ca",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    CA_MOUNT = Path(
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
    CA_JSON = CA_MOUNT / "config/ca.json"
    DEFAULTS_JSON = CA_MOUNT / "config/defaults.json"

GATEWAY_CONTAINERS = subprocess.run(
    [
        "docker", "ps", "-q", "--filter",
        "name=gateway",
    ],
    check=True,
    capture_output=True,
    text=True,
).stdout.strip().split()


def _load_srv_config():
    srv_config = json.loads(CA_JSON.read_text())
    root_paths = srv_config.get("root", [])
    if isinstance(root_paths, str):
        srv_config["root"] = [root_paths]
    return srv_config


def _step_cli(*args, raise_error=True):
    return subprocess.run(
        ["docker", "exec", CA_CONTAINER, "step", *args],
        check=raise_error,
        capture_output=True,
        text=True,
    )


def avail_root_certs():
    srv_config = _load_srv_config()
    root_paths = srv_config["root"]

    # whichever root certs used to get the currently signing cert
    active_path = next(
        root_path
        for root_path in root_paths
        if _step_cli(
            "certificate", "verify", srv_config["crt"],
            "--roots", root_path, raise_error=False
        ).returncode
        == 0
    )

    result = {}
    for path in root_paths:
        inspected_root_info = json.loads(
            _step_cli("certificate", "inspect", path, "--format", "json").stdout
        )
        result[inspected_root_info["fingerprint_sha256"]] = {
            "path": path,
            "subject": inspected_root_info["subject_dn"],
            "subject_key_info": inspected_root_info["subject_key_info"],
            "expires": inspected_root_info["validity"]["end"],
            "active": path == active_path,
        }
    return result


def _shorten_strings(value, max_length=80):
    if isinstance(value, dict):
        return {key: _shorten_strings(item, max_length) for key, item in value.items()}
    elif isinstance(value, list):
        return [_shorten_strings(item, max_length) for item in value]
    elif isinstance(value, str) and len(value) > max_length:
        return value[:max_length - 3] + "..."
    else:
        return value


def _step_reload():
    subprocess.run(
        ["docker", "kill", "--signal", "HUP", CA_CONTAINER],
        check=True,
        capture_output=True,
    )


def new_cert_to_trust(expire_after):
    name = uuid.uuid4().hex
    root_path = f"/home/step/certs/root_{name}.crt"
    root_key_path = f"/home/step/secrets/root_{name}_key"
    intermediate_path = f"/home/step/certs/intermediate_{name}.crt"
    intermediate_key_path = f"/home/step/secrets/intermediate_{name}_key"
    password_file = "/home/step/secrets/password"

    try:
        # Generate new root cert and paired key
        _step_cli(
            "certificate", "create", "SmallStepCA Root", root_path, root_key_path,
            "--profile", "root-ca",
            "--not-after", expire_after,
            "--password-file", password_file,
        )
        new_root_info = json.loads(
            _step_cli("certificate", "inspect", root_path, "--format", "json").stdout
        )
        # Use new root key to sign a new intermediate cert
        _step_cli(
            "certificate", "create", "SmallStepCA Intermediate",
            intermediate_path, intermediate_key_path,
            "--profile", "intermediate-ca",
            "--ca", root_path, # new intermediate cert needs to know who its parent is
            "--ca-key", root_key_path,
            "--ca-password-file", password_file,
            "--password-file", password_file,
            "--not-after", new_root_info["validity"]["end"],
        )
    except Exception:
        subprocess.run(
            [
                "docker", "exec", CA_CONTAINER, "rm", "-f",
                root_path, root_key_path, intermediate_path, intermediate_key_path,
            ]
        )
        raise

    srv_config = _load_srv_config()
    srv_config["root"].append(root_path)
    CA_JSON.write_text(json.dumps(srv_config, indent=2) + "\n")
    _step_reload()

    print(f"Created: {new_root_info['fingerprint_sha256']}")


def _cert_files(root_result):
    path = Path(root_result["path"])
    name = path.stem.removeprefix("root_")
    return (
        root_result["path"],
        f"/home/step/secrets/root_{name}_key",
        f"/home/step/certs/intermediate_{name}{path.suffix}",
        f"/home/step/secrets/intermediate_{name}_key",
    )


def activate_cert_for_signing(fingerprint_sha256, activating_result, stack):
    _, _, intermediate_path, intermediate_key_path = _cert_files(activating_result)

    srv_config = _load_srv_config()
    old_root_paths = srv_config["root"]
    # Move the new root to index 0 as a practice to highlight the primary root
    reordered_root_paths = [
        activating_result["path"],
        *[path for path in old_root_paths if path != activating_result["path"]]
    ]
    srv_config.update(
        root=reordered_root_paths,
        crt=intermediate_path,
        key=intermediate_key_path,
    )
    CA_JSON.write_text(json.dumps(srv_config, indent=2) + "\n")

    cli_config = json.loads(DEFAULTS_JSON.read_text())
    cli_config.update(fingerprint=fingerprint_sha256, root=activating_result["path"])
    DEFAULTS_JSON.write_text(json.dumps(cli_config, indent=2) + "\n")

    _step_reload()
    print(f"Activated: {fingerprint_sha256}", flush=True)

    subprocess.run(
        ["docker", "service", "update", "--force", f"{stack}_rq_api"], check=True
    )
    print(f"Restarted service: {stack}_rq_api")


def show_trust_bundle():
    if not GATEWAY_CONTAINERS:
        raise RuntimeError("No gateway containers found.")

    for container in GATEWAY_CONTAINERS:
        result = subprocess.run(
            [
                "docker", "exec", container,
                "step", "certificate", "inspect",
                "/home/apisix/.step/certs/roots.pem", "--bundle", "--short"
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            print(result.stdout.strip())
        else:
            print(f"Error inspecting trust bundle: {result.stderr.strip()}")


def force_update_trust_or_renew_certs(mode, stack=None):
    if mode == "swarm":
        subprocess.run(
            [
                "docker", "service", "update", "--force",
                "--update-order", "stop-first", f"{stack}_gateway"
            ],
            check=True
        )
        print(f"Restarted swarm gateway service: {stack}_gateway")
    elif mode == "sandbox":
        if not GATEWAY_CONTAINERS:
            raise RuntimeError("No gateway containers found.")

        for container in GATEWAY_CONTAINERS:
            subprocess.run(["docker", "restart", container], check=True)
            print(f"Restarted gateway container: {container}")


def remove_cert(fingerprint_sha256, force):
    root_result = avail_root_certs()[fingerprint_sha256]
    if root_result["active"]:
        raise RuntimeError("cannot remove the active root")

    if (
        datetime.fromisoformat(root_result["expires"].replace("Z", "+00:00"))
        > datetime.now(timezone.utc)
        and not force
    ):
        raise RuntimeError("cert not expired; use --force")

    srv_config = _load_srv_config()
    srv_config["root"].remove(root_result["path"])
    CA_JSON.write_text(json.dumps(srv_config, indent=2) + "\n")
    _step_reload()

    for path in _cert_files(root_result):
        (CA_MOUNT / Path(path).relative_to("/home/step")).unlink(missing_ok=True)
    print(f"Removed: {fingerprint_sha256}")


def verify_cert(fingerprint_sha256, sandbox_domain, sandbox_ip, sandbox_port):
    root_result = avail_root_certs()[fingerprint_sha256]
    _, _, intermediate_path, intermediate_key_path = _cert_files(root_result)
    name = uuid.uuid4().hex
    client_cert_path = f"/home/step/certs/.verify-{name}.pem"
    client_key_path = f"/home/step/secrets/.verify-{name}.key"

    try:
        _step_cli(
            "certificate", "create", "ca-root-rotation-verify",
            client_cert_path, client_key_path,
            "--profile", "leaf",
            "--ca", intermediate_path,
            "--ca-key", intermediate_key_path,
            "--ca-password-file", "/home/step/secrets/password",
            "--bundle",
            "--not-after", "5m",
            "--no-password",  # generate plain private key without a password for curl to read
            "--insecure",     # Override the CA's security check that forbids unencrypted keys
        )

        url = f"https://{sandbox_domain}:{sandbox_port}"
        curl_cmd = [
            "curl", "-sS", "-o", "/dev/null",
            "--cert", str(CA_MOUNT / Path(client_cert_path).relative_to("/home/step")),
            "--key", str(CA_MOUNT / Path(client_key_path).relative_to("/home/step")),
            "--cacert", str(CA_MOUNT / Path(root_result["path"]).relative_to("/home/step")),
        ]
        curl_cmd.extend(["--resolve", f"{sandbox_domain}:{sandbox_port}:{sandbox_ip}"])
        curl_cmd.append(url)

        subprocess.run(curl_cmd, check=True)
    finally:
        subprocess.run(
            ["docker", "exec", CA_CONTAINER, "rm", "-f", client_cert_path, client_key_path]
        )

    print(f"mTLS verified in both directions: {fingerprint_sha256}")


try:
    if args.subcommand == "swarm":
        if args.list:
            print(json.dumps(_shorten_strings(avail_root_certs()), indent=2))
        elif args.create:
            new_cert_to_trust(args.create)
        elif args.activate:
            activate_cert_for_signing(
                args.activate, avail_root_certs()[args.activate], args.stack
            )
        elif args.remove:
            remove_cert(args.remove, args.force)
        elif args.verify:
            verify_cert(*args.verify)
        elif args.force_update_trust_or_renew_certs:
            force_update_trust_or_renew_certs(mode="swarm", stack=args.stack)
    elif args.subcommand == "sandbox":
        if args.force_update_trust_or_renew_certs:
            force_update_trust_or_renew_certs(mode="sandbox")
        elif args.show_trust_bundle:
            show_trust_bundle()

except (RuntimeError, subprocess.CalledProcessError, ValueError) as error:
    print(f"error: {error}", file=sys.stderr)
    raise SystemExit(1)
