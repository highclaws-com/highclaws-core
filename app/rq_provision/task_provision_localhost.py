import base64
import json
import os
import shutil
import subprocess
from pathlib import Path

from task_utils import (
    cloud_init_inject,
    get_job_meta,
    parse_spec_configs,
    update_job_meta,
)


SPEC_CFG_PATH = os.getenv("SPEC_CONFIGS", "/cloud-init/specs.ini")
HTTPS_PORT = int(os.getenv("LOCALHOST_HTTPS_PORT", "10443"))
WG_PORT = int(os.getenv("LOCALHOST_WG_PORT", "15182"))


def _compose_cmd(project, env_file, *args):
    repo_dir = Path(os.environ["LOCALHOST_REPO_DIR"])
    return [
        "docker", "compose",
        "--progress=plain",
        "-p", project,
        "-f", str(repo_dir / "sandbox_server.yml"),
        # Route the sandbox callback domains to the local central gateway.
        "-f", str(repo_dir / "sandbox_server.localhost.yml"),
        "--env-file", str(env_file),
        *args,
    ]


def _compose(project, env_file, *args, check=True):
    repo_dir = Path(os.environ["LOCALHOST_REPO_DIR"])
    result = subprocess.run(
        _compose_cmd(project, env_file, *args),
        cwd=repo_dir,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"docker compose {' '.join(args)}"
            f" returned exit status {result.returncode}"
        )
    return result


def _update_collabora_hosts(flag, node_id):
    # Add or remove "<node-id>.testbench.test:<host IP>" on the
    # swarm-1_collabora_wopi service; Swarm then restarts Collabora.
    entry = (
        f"{node_id}.{os.environ['GATEWAY_DOMAIN']}"
        f":{os.environ['LOCALHOST_PUBLIC_IP']}"
    )
    subprocess.run(
        [
            "docker", "service", "update", "--detach", flag, entry,
            os.environ["LOCALHOST_COLLABORA_SERVICE"],
        ],
        check=True,
    )


def _prepare_runtime_binds(project, env_file, sandbox_mnt_dir):
    """Create missing directory bind sources under this sandbox's mnt root."""
    repo_dir = Path(os.environ["LOCALHOST_REPO_DIR"])
    result = subprocess.run(
        _compose_cmd(project, env_file, "config", "--format", "json"),
        cwd=repo_dir,
        check=True,
        capture_output=True,
        text=True,
    )
    # The rendered config contains each service's fully expanded volume list.
    # For example, a sandbox's jfs-bkup mount becomes a bind volume whose source
    # is `/home/user/highclaws-core/mnt/<node-id>/jfs-bkup`.
    config = json.loads(result.stdout)

    for service in config.get("services", {}).values():
        for volume in service.get("volumes", []):
            # Named volumes do not refer to host paths and are created by
            # Docker, so only bind volumes need host-side preparation.
            if volume.get("type") != "bind":
                continue

            source = Path(volume["source"]).resolve()
            try:
                # Convert `/repo/mnt/<node-id>/jfs-bkup` to `jfs-bkup`. A bind
                # outside this sandbox root, such as `/repo/scripts/foo.sh`,
                # raises here.
                relative = source.relative_to(sandbox_mnt_dir.resolve())
            except ValueError:
                continue

            # Injected config files already exist, so do not call mkdir on them.
            # A runtime directory such as `/repo/mnt/<node-id>/jfs-bkup` is
            # missing on the first run, so create it before Compose starts.
            if relative.parts and not source.exists():
                source.mkdir(parents=True, exist_ok=True)


def _render_files(spec, exchange):
    inject_files = json.loads(spec["cloud_init_inject_files"])
    placeholders = [placeholder for placeholder, _ in inject_files]
    rendered = cloud_init_inject(
        "\n".join(placeholders),
        inject_files,
        json.loads(spec["cloud_init_inject_vars"]),
        exchange,
    )
    return {
        placeholder: base64.b64decode(value)
        for placeholder, value in zip(
            placeholders, rendered.splitlines(), strict=True,
        )
    }


def _evaluate_env(init_env):
    repo_dir = Path(os.environ["LOCALHOST_REPO_DIR"])
    result = subprocess.run(
        # Evaluate init.env in a clean Bash environment and print its exports.
        #
        # env [options] [NAME=VALUE ...] command [arguments ...]
        # - `env -i` clears all inherited environment variables.
        # - `HOME=...` and `PATH=...` add back the variables needed by Bash.
        # - `bash -c script name argument ...` runs `script`; here, the script
        #   sources init.env and `env -0` prints its exported variables.
        # - `evaluate-env` is the script name; `str(init_env)` is its first argument.
        [
            "env", "-i",
            "HOME=/root",
            "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "bash",
                "-c",
                'source "$1"; env -0',
                "evaluate-env",
                str(init_env),
        ],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )
    return dict(
        entry.split(b"=", 1)
        for entry in result.stdout.split(b"\0")
        if b"=" in entry
    )


def task_provision_localhost_node(tier, init_agents, node_id, **_vars):
    repo_dir = Path(os.environ["LOCALHOST_REPO_DIR"])
    public_ip = os.environ["LOCALHOST_PUBLIC_IP"]
    gateway_container = f"{node_id}-gateway-1"
    job = update_job_meta("progress", "Starting localhost sandbox")
    spec = parse_spec_configs(SPEC_CFG_PATH, f"localhost.{tier}")
    browser_mem_limit = spec["browser_mem_limit"]
    exchange = dict(
        init_agents=init_agents,
        provision_id=get_job_meta(job, "provision_id"),
        user_uid=get_job_meta(job, "user_uid"),
        node_id=node_id,
        browser_mem_limit=browser_mem_limit,
        vps_unit=int(spec["vps_unit"]),
        **_vars,
    )
    # Bind mounts are not isolated by the Compose project name. Keep every
    # provision under its node ID so repeated and future concurrent localhost
    # integration tests cannot share JFS data, databases, credentials, or
    # mutable agent configuration. Fixed host ports currently limit concurrent
    # startup, but the storage boundary must remain correct independently.
    sandbox_mnt_dir = repo_dir / "mnt" / node_id
    init_env = sandbox_mnt_dir / "init.env"
    env_file = sandbox_mnt_dir / ".env"
    configs_dir = sandbox_mnt_dir / "sandbox.configs"
    agents_file = configs_dir / "AGENTS.md"
    configs_dir.mkdir(parents=True, exist_ok=True)

    rendered_files = _render_files(spec, exchange)

    rendered_env = rendered_files["SANDBOX_ENV_IN_BASE64"].decode()
    rendered_env = "\n".join(
        line for line in rendered_env.splitlines()
        if "source secrets/config.env" not in line
    )
    init_env.write_text(rendered_env + "\n")
    agents_file.write_bytes(rendered_files["SANDBOX_AGENTS_PROMPT_IN_BASE64"])

    (configs_dir / "clawshell.toml").write_bytes(
        rendered_files["SANDBOX_CLAWSHELL_CONFIG_IN_BASE64"]
    )

    env = _evaluate_env(init_env)
    lower_loop_size_gib = int(env[b"JFS_LOWER_LOOP_SIZE_GB"])
    free_mib = shutil.disk_usage(sandbox_mnt_dir).free // (1024 ** 2)
    needed_mib = (
        (lower_loop_size_gib + int(env[b"SYSTEM_RESERVED_DISK_GIB"])) * 1024
        + int(env[b"JFS_BKUP_LOOP_SIZE_MB"])
    )
    if free_mib < needed_mib:
        raise RuntimeError(
            f"Disk too small: {free_mib} MiB free, {needed_mib} MiB needed"
        )
    env.update({
        b"SANDBOX_PUBLIC_IP": public_ip.encode(),
        b"LOCALHOST_PUBLIC_IP": public_ip.encode(),
        b"LOCALHOST_GATEWAY_DOMAIN": env[b"SANDBOX_CA_DOMAIN"],
        b"LOCALHOST_CA_SNI": env[b"SANDBOX_CA_CALLBK_SNI"],
        # Use a distinct interpolation name because Compose prefers the
        # rq_worker process environment over --env-file. Reusing
        # SANDBOX_PROVISION_API_CALLBK_PREFIX here would keep the worker's
        # HTTPS URL instead of this localhost HTTP URL.
        b"LOCALHOST_PROVISION_CALLBACK": env[
            b"SANDBOX_PROVISION_API_CALLBK_PREFIX"
        ].replace(b"https://", b"http://", 1),
        b"SANDBOX_MNT_ROOT": str(sandbox_mnt_dir).encode(),
        b"JFS_MOUNT_CONTAINER": f"{node_id}-jfs_mount".encode(),
        b"JFS_REDIS_CONTAINER": f"{node_id}-jfs_redis".encode(),
        b"SANDBOX_HTTPS_PORT": str(HTTPS_PORT).encode(),
        b"SANDBOX_WG_PORT": str(WG_PORT).encode(),
        b"JFS_READ_CACHE_MB": str(lower_loop_size_gib * 1024).encode(),
        # Plain HTTP so the sandbox bootstrap curl does not require public CA
        # trust; the local gateway serves /provision on port 80 and the CA
        # bootstrap pins its root via fingerprint.
        b"SANDBOX_PROVISION_API_CALLBK_PREFIX": env[
            b"SANDBOX_PROVISION_API_CALLBK_PREFIX"
        ].replace(b"https://", b"http://", 1),
    })
    env_file.write_bytes(b"".join(key + b"=" + value + b"\n" for key, value in env.items()))

    # Unlike `docker run -v`, Compose's long-form `type: bind` requires the
    # host source, such as mnt/<node-id>/jfs-bkup, to exist before `compose up`.
    _prepare_runtime_binds(node_id, env_file, sandbox_mnt_dir)

    subprocess.run(
        [
            "docker", "login", os.environ["BOOTSTRAP_DOCKER_REGISTRY"],
            "-u", os.environ["BOOTSTRAP_DOCKER_USER_NAME"],
            "--password-stdin",
        ],
        input=os.environ["BOOTSTRAP_GITHUB_PAT"],
        text=True,
        check=True,
    )

    try:
        _compose(
            node_id,
            env_file,
            "up", "-d", "--remove-orphans",
            "--no-build", "--pull", "never",
        )
    except Exception:
        _compose(node_id, env_file, "down", "-v", "--remove-orphans", check=False)
        raise

    # Collabora fetches documents from the sandbox by its public name, e.g.
    # https://<node-id>.testbench.test/file-api/wopi/..., which no DNS serves
    # locally. Resolve it to this host, where the central gateway listens.
    _update_collabora_hosts("--host-add", node_id)

    return dict(
        provider="localhost",
        node_name=f"localhost-{node_id}",
        public_ips=[gateway_container],
        private_ips=[public_ip],
        data_center="localhost",
        upstream_port=443,
        webdav_port=8090,
        rsync_port=873,
        sandbox_public_wg_port=WG_PORT,
        **exchange,
    )


def task_teardown_localhost_node(node_id, **_kwargs):
    repo_dir = Path(os.environ["LOCALHOST_REPO_DIR"])
    env_file = repo_dir / "mnt" / node_id / ".env"
    _compose(node_id, env_file, "down", "-v", "--remove-orphans")
    _update_collabora_hosts("--host-rm", node_id)
    return {"status": "deleted"}
