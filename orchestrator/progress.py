"""
orchestrator/progress.py — Renders the clean, continuously-updated
terminal interface: a header, a live progress bar per running batch
(sourced from the per-batch progress file written by the Ansible
callback plugin), a rolling feed of recent host activity, and the
final summary report.
"""

import os
import shutil
import threading
import time

# Each host moves through this many tracked task events in transfer.yml.
TASKS_PER_HOST = 7


def _term_width():
    return shutil.get_terminal_size(fallback=(80, 24)).columns


def print_header(total_hosts):
    import config

    width = max(_term_width(), 60)
    print("=" * width)
    print("ASYNCHRONOUS FILE TRANSFER SYSTEM".center(width))
    print("=" * width)
    print(f"Source File              : {config.SOURCE_FILE}")
    print(f"Destination              : {config.DESTINATION_PATH}")
    print(f"Total Hosts              : {total_hosts}")
    print(f"Batch Size               : {config.BATCH_SIZE}")
    print(f"Concurrent Batches       : {config.MAX_CONCURRENT_BATCHES}")
    print(f"Ansible Forks            : {config.ANSIBLE_FORKS}")
    print(f"Retry Count              : {config.RETRY_COUNT}")
    print("=" * width)
    print("Starting Transfer...")
    print("=" * width)


def _bar(percent, width=20):
    filled = int(width * percent / 100)
    return "[" + ("█" * filled) + ("-" * (width - filled)) + f"] {percent:3d}%"


class ProgressBoard:
    """Thread-safe tracker for live per-batch percentages, used by a
    background renderer thread while batches run concurrently."""

    def __init__(self):
        self._lock = threading.Lock()
        self._batch_totals = {}      # batch_name -> total expected events
        self._progress_files = {}    # batch_name -> path
        self._done = set()
        self._stop = threading.Event()
        self._thread = None
        self._recent_activity = []   # list of formatted strings, newest last

    def register_batch(self, batch_name, host_count, progress_file):
        with self._lock:
            self._batch_totals[batch_name] = max(host_count * TASKS_PER_HOST, 1)
            self._progress_files[batch_name] = progress_file

    def mark_done(self, batch_name):
        with self._lock:
            self._done.add(batch_name)

    def log_activity(self, line):
        with self._lock:
            self._recent_activity.append(line)
            self._recent_activity = self._recent_activity[-6:]

    def _count_events(self, path):
        if not os.path.exists(path):
            return 0
        count = 0
        try:
            with open(path) as f:
                for _ in f:
                    count += 1
        except OSError:
            return 0
        return count

    def _render_once(self):
        with self._lock:
            batches = dict(self._batch_totals)
            files = dict(self._progress_files)
            done = set(self._done)
            activity = list(self._recent_activity)

        lines = ["Running Batches", ""]
        for name in sorted(batches):
            total = batches[name]
            seen = self._count_events(files[name])
            percent = 100 if name in done else min(99, int(seen / total * 100))
            lines.append(f"{name}  {_bar(percent)}")

        lines.append("")
        lines.append("-" * max(_term_width(), 60))
        lines.append("Recent Host Activity")
        lines.append("")
        if activity:
            lines.extend(activity[-6:])
        else:
            lines.append("(waiting for results...)")

        return lines

    def _loop(self, refresh_interval):
        prev_line_count = 0
        while not self._stop.is_set():
            lines = self._render_once()
            if prev_line_count:
                print(f"\x1b[{prev_line_count}A\x1b[J", end="")
            print("\n".join(lines))
            prev_line_count = len(lines)
            time.sleep(refresh_interval)

    def start(self, refresh_interval=1.0):
        self._thread = threading.Thread(target=self._loop, args=(refresh_interval,), daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)


def host_activity_line(host, result):
    mark = "\u2714" if result.transfer_status == "SUCCESS" and result.verification_status == "VERIFIED" else "\u2716"
    status = result.transfer_status
    extra = result.verification_status if result.transfer_status == "SUCCESS" else f"attempt {result.attempts}"
    return f"{mark} {host:<18}{status:<12}{extra}"


def print_batch_summary(batch_name, total, successful, failed, retries):
    width = max(_term_width(), 60)
    print("-" * width)
    print("Batch Summary")
    print()
    print(batch_name)
    print()
    print(f"Successful : {successful}")
    print(f"Failed     : {failed}")
    print(f"Retries    : {retries}")


def print_final_summary(report):
    width = max(_term_width(), 60)
    print()
    print("=" * width)
    print("FINAL SUMMARY".center(width))
    print("=" * width)
    print(f"Total Hosts              : {report['total_hosts']}")
    print()
    print(f"Successful               : {report['successful']}")
    print()
    print(f"Failed                   : {report['failed']}")
    print()
    print(f"Verified                 : {report['verified']}")
    print()
    print(f"Hash Mismatches          : {report['hash_mismatches']}")
    print()
    print(f"Retries                  : {report['retries']}")
    print()
    print(f"Elapsed Time             : {report['elapsed']}")
    print()
    print(f"System Log               : {report['system_log']}")
    print()
    print(f"Host Logs                : {report['host_log_dir']}")
    print()
    print(f"Remote Logs              : {report['remote_log_dir']}")
    print()
    print(f"Failed List              : {report['failed_list']}")
    print("=" * width)
