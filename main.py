#!/usr/bin/env python3
"""
main.py — Entry point for the Phase 1 batch-based file transfer system.

Usage:
    python3 main.py
"""

import shutil
import sys


def _check_ansible_available():
    if shutil.which("ansible-playbook") is None:
        print(
            "ERROR: 'ansible-playbook' was not found on PATH.\n"
            "Install Ansible first, e.g.:\n"
            "    pip install -r requirements.txt\n",
            file=sys.stderr,
        )
        return False
    return True


def main():
    if not _check_ansible_available():
        sys.exit(1)

    from orchestrator import scheduler

    try:
        scheduler.run()
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001
        print(f"\nFatal error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
