"""
orchestrator/retry_manager.py — Builds the list of hosts that need to be
retried after a run, and drives up to `RETRY_COUNT` additional attempts
against only those hosts. Successful hosts are never retransmitted to.
"""

import os

import config
from orchestrator import ansible_runner, inventory_builder


def hosts_needing_retry(host_results, original_host_entries):
    """Return the subset of original host entries whose result was not
    a full success (transfer failed, unreachable, or hash mismatch)."""
    by_host = {h["host"]: h for h in original_host_entries}
    failed = []
    for host, result in host_results.items():
        if result.transfer_status != "SUCCESS" or (
            config.VERIFY_HASH and result.verification_status not in ("VERIFIED",)
        ):
            entry = by_host.get(host)
            if entry is not None:
                failed.append(entry)
    return failed


def run_with_retries(batch_name, host_entries, source_file, dest_path,
                      source_hash, remote_log_path, forks, progress_file,
                      timeout, retry_count, batch_logger, iv_path = None):
    """Run the batch, retrying only failed hosts up to `retry_count`
    times. Returns the final merged dict[host] -> HostResult."""

    final_results = {}
    pending_entries = host_entries
    attempt = 0

    while pending_entries and attempt <= retry_count:
        suffix = batch_name if attempt == 0 else f"{batch_name}_retry{attempt}"
        inventory_path = inventory_builder.write_inventory(pending_entries, suffix)

        if attempt > 0:
            batch_logger.info(
                "Retry attempt %d for %d failed host(s): %s",
                attempt, len(pending_entries),
                ", ".join(h["host"] for h in pending_entries),
            )

        results, stdout, stderr, rc = ansible_runner.run_playbook(
            inventory_path=inventory_path if not iv_path else iv_path,
            source_file=source_file,
            dest_path=dest_path,
            source_hash=source_hash,
            remote_log_path=remote_log_path,
            forks=forks,
            progress_file=progress_file,
            timeout=timeout,
        )

        for host, result in results.items():
            result.attempts = attempt + 1
            final_results[host] = result

        pending_entries = hosts_needing_retry(results, pending_entries)
        attempt += 1

    return final_results
