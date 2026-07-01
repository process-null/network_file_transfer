"""
orchestrator/ansible_runner.py — Executes exactly one `ansible-playbook`
process per batch (never one process per host) and parses its JSON
output into per-host results.

Native Ansible parallelism is achieved purely through the `--forks`
flag; Python performs no per-host threading here.
"""

import json
import os
import re
import subprocess

import config
from orchestrator.verifier import HostResult

RESULT_TASK_NAME = "Report final host result"
RESULT_PATTERN = re.compile(
    r"RESULT host=(?P<host>\S+) transfer=(?P<transfer>\S+) "
    r"verification=(?P<verification>[A-Z ]+?) remote_hash=(?P<hash>\S+)$"
)


def _build_env(progress_file):
    env = os.environ.copy()
    env["ANSIBLE_CONFIG"] = os.path.abspath(config.ANSIBLE_CFG_PATH)
    env["ANSIBLE_STDOUT_CALLBACK"] = "json"
    env["PROGRESS_LOG_FILE"] = progress_file
    # Required when password auth is used (ansible_password) instead of keys.
    env.setdefault("ANSIBLE_HOST_KEY_CHECKING", "False")
    return env


def run_playbook(inventory_path, source_file, dest_path, source_hash,
                  remote_log_path, forks, progress_file, timeout):
    """Run the transfer playbook against `inventory_path`.

    Returns (host_results: dict[str, HostResult], raw_stdout: str,
    raw_stderr: str, returncode: int).
    """
    cmd = [
        "ansible-playbook",
        "-i", inventory_path,
        config.PLAYBOOK_TRANSFER,
        "--forks", str(forks),
        "-e", f"source_file={os.path.abspath(source_file)}",
        "-e", f"dest_path={dest_path}",
        "-e", f"source_hash={source_hash}",
        "-e", f"remote_log_path={remote_log_path}",
        "-e", f"ansible_connect_timeout={timeout}",
    ]

    proc = subprocess.run(
        cmd,
        env=_build_env(progress_file),
        capture_output=True,
        text=True,
    )

    host_results = _parse_results(proc.stdout)
    # print(proc.stdout)
    return host_results, proc.stdout, proc.stderr, proc.returncode


def fetch_remote_logs(inventory_path, remote_log_path, local_log_dir, timeout):
    """Run the log-collection playbook. Failures to fetch an individual
    host's log are recorded but never raise — log collection must never
    fail the overall job."""
    cmd = [
        "ansible-playbook",
        "-i", inventory_path,
        config.PLAYBOOK_FETCH_LOGS,
        "-e", f"remote_log_path={remote_log_path}",
        "-e", f"local_log_dir={os.path.abspath(local_log_dir)}",
        "-e", f"ansible_connect_timeout={timeout}",
    ]
    env = os.environ.copy()
    env["ANSIBLE_CONFIG"] = os.path.abspath(config.ANSIBLE_CFG_PATH)
    env["ANSIBLE_STDOUT_CALLBACK"] = "json"
    env.setdefault("ANSIBLE_HOST_KEY_CHECKING", "False")

    try:
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout * 10 + 30)
        return proc.returncode == 0, proc.stdout, proc.stderr
    except Exception as exc:  # noqa: BLE001 - log collection must never raise
        return False, "", str(exc)


def _parse_results(stdout):
    """Parse the `json` stdout callback output into HostResult objects.
    Falls back gracefully if parsing fails (e.g. all hosts unreachable
    and the playbook produced no usable JSON)."""
    results = {}

    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, ValueError):
        return results

    # Pull authoritative reachability/failure info from the stats block.
    stats = data.get("stats", {})
    for host, host_stats in stats.items():
        if host_stats.get("unreachable"):
            results[host] = HostResult(
                host=host,
                transfer_status="UNREACHABLE",
                verification_status="NOT_VERIFIED",
                error="Host unreachable",
            )
        elif host_stats.get("failures"):
            results[host] = HostResult(
                host=host,
                transfer_status="FAILED",
                verification_status="NOT_VERIFIED",
                error="One or more tasks failed",
            )

    # Pull the structured RESULT line emitted by the final debug task for
    # every host that reached it (overrides the default FAILED guess
    # above with the real transfer/verification outcome).
    for play in data.get("plays", []):
        for task in play.get("tasks", []):
            task_name = task.get("task", {}).get("name", "")
            if task_name != RESULT_TASK_NAME:
                continue
            for host, host_result in task.get("hosts", {}).items():
                msg = host_result.get("msg", "")
                match = RESULT_PATTERN.search(msg)
                if not match:
                    continue
                results[host] = HostResult(
                    host=host,
                    transfer_status=(
                        "SUCCESS" if match.group("transfer") == "SUCCESS" else "FAILED"
                    ),
                    verification_status=match.group("verification").strip(),
                    remote_hash=match.group("hash"),
                )

    return results
