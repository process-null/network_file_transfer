"""
orchestrator/scheduler.py — The top-level orchestrator. Builds batches,
runs up to MAX_CONCURRENT_BATCHES of them at once (each batch is a
single ansible-playbook process using --forks for in-batch
parallelism), drives retries, triggers remote log collection, writes
all local logs, and assembles the final execution report.
"""

import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import config
from orchestrator import (
    batch_manager,
    inventory_builder,
    logger_setup,
    progress,
    remote_log_collector,
    retry_manager,
    verifier,
)


def _run_single_batch(batch, source_file, source_hash, board, system_logger, iv_path = None):
    batch_logger = logger_setup.get_batch_logger(batch.name)
    start = time.time()
    batch_logger.info("Batch %s starting with %d host(s).", batch.name, batch.size)

    progress_file = os.path.join(config.BATCH_LOG_DIR, f"{batch.name}.progress")
    open(progress_file, "w").close()
    board.register_batch(batch.name, batch.size, progress_file)

    for host_entry in batch.hosts:
        method = inventory_builder.auth_method_label(host_entry)
        batch_logger.info("Host %s will authenticate via %s.", host_entry["host"], method)

    results = retry_manager.run_with_retries(
        batch_name=batch.name,
        host_entries=batch.hosts,
        source_file=source_file,
        dest_path=config.DESTINATION_PATH,
        source_hash=source_hash,
        remote_log_path=config.REMOTE_LOG_PATH,
        forks=config.ANSIBLE_FORKS,
        progress_file=progress_file,
        timeout=config.TIMEOUT,
        retry_count=config.RETRY_COUNT,
        batch_logger=batch_logger,
        iv_path = None if not iv_path else iv_path
    )

    board.mark_done(batch.name)

    # Per-host local logs + activity feed.
    successful = 0
    failed = 0
    #####
    failed_list = []
    #####
    retries_used = 0
    for host_entry in batch.hosts:
        host = host_entry["host"]
        result = results.get(host)
        host_logger = logger_setup.get_host_logger(host)
        if result is None:
            failed += 1
            failed_list.append(host)
            host_logger.error("No result returned for host %s.", host)
            continue

        retries_used += max(result.attempts - 1, 0)
        if result.transfer_status == "SUCCESS" and (
            result.verification_status == "VERIFIED" or not config.VERIFY_HASH
        ):
            successful += 1
            host_logger.info(
                "Transfer SUCCESS, verification=%s, remote_hash=%s, attempts=%d",
                result.verification_status, result.remote_hash, result.attempts,
            )
        else:
            failed += 1
            failed_list.append(host)
            host_logger.error(
                "Transfer status=%s verification=%s attempts=%d error=%s",
                result.transfer_status, result.verification_status,
                result.attempts, result.error,
            )

        board.log_activity(progress.host_activity_line(host, result))

    if config.VERIFY_HASH:
        remote_log_collector.collect_for_batch(
            batch_name=batch.name,
            host_results=results,
            host_entries=batch.hosts,
            remote_log_path=config.REMOTE_LOG_PATH,
            timeout=config.TIMEOUT,
            batch_logger=batch_logger,
        )

    elapsed = time.time() - start
    batch_logger.info(
        "Batch %s finished in %.1fs. Successful=%d Failed=%d Retries=%d",
        batch.name, elapsed, successful, failed, retries_used,
    )
    system_logger.info(
        "Batch %s complete: %d successful, %d failed, %d retries (%.1fs).",
        batch.name, successful, failed, retries_used, elapsed,
    )

    return {
        "batch_name": batch.name,
        "results": results,
        "successful": successful,
        "failed": failed,
        "retries": retries_used,
        "failed_list": failed_list
    }


def run(iv_path = None):
    start_time = time.time()
    system_logger = logger_setup.get_system_logger()
    system_logger.info("Startup. Loading configuration.")
    system_logger.info(
        "Configuration: batch_size=%d concurrent_batches=%d forks=%d retries=%d verify_hash=%s",
        config.BATCH_SIZE, config.MAX_CONCURRENT_BATCHES, config.ANSIBLE_FORKS,
        config.RETRY_COUNT, config.VERIFY_HASH,
    )

    verifier.VERIFY_HASH_ENABLED = config.VERIFY_HASH

    if not os.path.exists(config.SOURCE_FILE):
        system_logger.error("Source file not found: %s", config.SOURCE_FILE)
        raise FileNotFoundError(f"Source file not found: {config.SOURCE_FILE}")

    source_hash = verifier.sha256_of_file(config.SOURCE_FILE)
    system_logger.info("Computed source file SHA-256: %s", source_hash)

    batches = batch_manager.build_batches(config.DEVICES, config.BATCH_SIZE)
    total_hosts = len(config.DEVICES)
    system_logger.info("Built %d batch(es) for %d host(s).", len(batches), total_hosts)

    progress.print_header(total_hosts)

    board = progress.ProgressBoard()
    board.start()

    batch_outcomes = []
    try:
        with ThreadPoolExecutor(max_workers=config.MAX_CONCURRENT_BATCHES) as pool:
            futures = {
                pool.submit(
                    _run_single_batch, batch, config.SOURCE_FILE, source_hash, board, system_logger,
                ): batch
                for batch in batches
            }
            for future in as_completed(futures):
                batch = futures[future]
                try:
                    outcome = future.result()
                except Exception as exc:  # noqa: BLE001
                    system_logger.error("Batch %s crashed: %s", batch.name, exc)
                    outcome = {
                        "batch_name": batch.name,
                        "results": {},
                        "successful": 0,
                        "failed": batch.size,
                        "retries": 0,
                        "failed_list": batch['failed_list']
                    }
                batch_outcomes.append(outcome)
    finally:
        board.stop()

    # Aggregate final report.
    total_successful = 0
    total_failed = 0
    total_verified = 0
    total_mismatches = 0
    total_retries = 0
    total_failed_list = []

    for outcome in batch_outcomes:
        total_successful += outcome["successful"]
        total_failed += outcome["failed"]
        total_retries += outcome["retries"]
        total_failed_list += outcome['failed_list']
        total_failed_list = list(set(total_failed_list))
        for result in outcome["results"].values():
            if result.verification_status == "VERIFIED":
                total_verified += 1
            elif result.verification_status == "HASH MISMATCH":
                total_mismatches += 1

        progress.print_batch_summary(
            outcome["batch_name"],
            outcome["successful"] + outcome["failed"],
            outcome["successful"],
            outcome["failed"],
            outcome["retries"],
        )

    elapsed_seconds = time.time() - start_time
    mins, secs = divmod(int(elapsed_seconds), 60)
    hours, mins = divmod(mins, 60)
    elapsed_str = f"{hours:02d}:{mins:02d}:{secs:02d}"

    report = {
        "total_hosts": total_hosts,
        "successful": total_successful,
        "failed": total_failed,
        "verified": total_verified,
        "hash_mismatches": total_mismatches,
        "retries": total_retries,
        "elapsed": elapsed_str,
        "system_log": config.SYSTEM_LOG_PATH,
        "host_log_dir": config.HOST_LOG_DIR + "/",
        "remote_log_dir": config.REMOTE_LOG_ARCHIVE_DIR + "/",
        "failed_list": total_failed_list
    }

    progress.print_final_summary(report)
    system_logger.info("Shutdown. Final report: %s", report)

    return report
