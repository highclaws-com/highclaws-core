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
HTTPS_PORT = int(os.getenv("LOCALHOST_HTTPS_PORT", "9443"))
HTTP_PORT = int(os.getenv("LOCALHOST_HTTP_PORT", "9080"))
WG_PORT = int(os.getenv("LOCALHOST_WG_PORT", "15182"))


def _compose(project, env_file, *args, check=True):
    repo_dir = Path(os.environ["LOCALHOST_REPO_DIR"])
    return subprocess.run(
        [
            "docker", "compose",
            "-p", project,
            "-f", str(repo_dir / "sandbox_server.yml"),
            "--env-file", str(env_file),
            *args,
        ],
        cwd=repo_dir,
        check=check,
    )


def _render_files(spec, exchange):
    rendered = cloud_init_inject(
        "SANDBOX_ENV_IN_BASE64\nSANDBOX_AGENTS_PROMPT_IN_BASE64",
        json.loads(spec["cloud_init_inject_files"]),
        json.loads(spec["cloud_init_inject_vars"]),
        exchange,
    )
    env_b64, agents_b64 = rendered.splitlines()
    return base64.b64decode(env_b64).decode(), base64.b64decode(agents_b64).decode()


def _evaluate_env(init_env):
    repo_dir = Path(os.environ["LOCALHOST_REPO_DIR"])
    result = subprocess.run(
        [
            "env", "-i",
            "HOME=/root",
            "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "bash", "-c", 'set -a; source "$1"; env -0', "bash", str(init_env),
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
    job = update_job_meta("progress", "Starting localhost sandbox")
    exchange = dict(
        init_agents=init_agents,
        provision_id=get_job_meta(job, "provision_id"),
        user_uid=get_job_meta(job, "user_uid"),
        node_id=node_id,
        **_vars,
    )
    state_dir = repo_dir / "mnt" / "localhost" / node_id
    init_env = state_dir / "init.env"
    env_file = state_dir / ".env"
    agents_file = state_dir / "AGENTS.md"
    state_dir.mkdir(parents=True, exist_ok=True)

    rendered_env, rendered_agents = _render_files(
        parse_spec_configs(SPEC_CFG_PATH, f"localhost.{tier}"), exchange,
    )
    rendered_env = "\n".join(
        line for line in rendered_env.splitlines()
        if not line.lstrip().startswith("source ")
        and "source secrets/config.env" not in line
    )
    init_env.write_text(rendered_env + "\n")
    agents_file.write_text(rendered_agents)

    env = _evaluate_env(init_env)
    free_gib = shutil.disk_usage(repo_dir).free // (1024 ** 3)
    capacity_gib = max(1, free_gib - int(env.get(b"SANDBOX_VM_SYSTEM_DISK_GB", b"5")))
    env.update({
        b"SANDBOX_PUBLIC_IP": public_ip.encode(),
        b"SANDBOX_HTTPS_PORT": str(HTTPS_PORT).encode(),
        b"SANDBOX_HTTP_PORT": str(HTTP_PORT).encode(),
        b"SANDBOX_WG_PORT": str(WG_PORT).encode(),
        b"SANDBOX_AGENTS_FILE_PATH": str(agents_file).encode(),
        b"JFS_CAPACITY_GB": str(capacity_gib).encode(),
        b"JFS_CACHE_SIZE_MB": str(capacity_gib * 1000).encode(),
    })
    env_file.write_bytes(b"".join(key + b"=" + value + b"\n" for key, value in env.items()))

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

    args = ["up", "-d", "--remove-orphans", "--quiet-pull", "--pull", "missing"]
    if os.getenv("LOCALHOST_SANDBOX_BUILD", "false").lower() == "true":
        args.append("--build")
    try:
        _compose(node_id, env_file, *args)
    except Exception:
        _compose(node_id, env_file, "down", "-v", "--remove-orphans", check=False)
        raise

    return dict(
        provider="localhost",
        node_name=f"localhost-{node_id}",
        public_ips=[public_ip],
        private_ips=[public_ip],
        data_center="localhost",
        upstream_port=HTTPS_PORT,
        webdav_port=8090,
        rsync_port=873,
        sandbox_public_wg_port=WG_PORT,
        **exchange,
    )


def task_teardown_localhost_node(**_kwargs):
    return {"status": "skipped"}
