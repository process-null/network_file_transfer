"""
orchestrator/remote_log_collector.py — After a batch finishes, fetches
each reachable host's remote transfer log and archives it locally under
logs/remote/<host>_transfer.log.

Collection failures for individual hosts are logged and skipped; they
never fail the overall transfer job.
"""

import os

import config
from orchestrator import ansible_runner, inventory_builder


def collect_for_batch(batch_name, host_results, host_entries, remote_log_path,
                       timeout, batch_logger):
    """Fetch remote logs for every host that was at least reachable
    (i.e. not UNREACHABLE)."""
    by_host = {h["host"]: h for h in host_entries}
    reachable = [
        by_host[host]
        for host, result in host_results.items()
        if result.transfer_status != "UNREACHABLE" and host in by_host
    ]

    if not reachable:
        batch_logger.info("No reachable hosts to collect remote logs from.")
        return

    inventory_path = inventory_builder.write_inventory(
        reachable, f"{batch_name}_fetch"
    )

    os.makedirs(config.REMOTE_LOG_ARCHIVE_DIR, exist_ok=True)

    ok, stdout, stderr = ansible_runner.fetch_remote_logs(
        inventory_path=inventory_path,
        remote_log_path=remote_log_path,
        local_log_dir=config.REMOTE_LOG_ARCHIVE_DIR,
        timeout=timeout,
    )

    if ok:
        batch_logger.info(
            "Remote log collection completed for %d host(s).", len(reachable)
        )
    else:
        batch_logger.warning(
            "Remote log collection encountered errors: %s",
            stderr.strip() or "see fetch playbook output",
        )
