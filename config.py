"""
config.py — Single source of truth for all configurable values.

Nothing in the rest of the application should hardcode values that belong
here. Edit this file (or override it with environment-specific config) to
control how the transfer system behaves.
"""

import os

# ---------------------------------------------------------------------------
# Transfer settings
# ---------------------------------------------------------------------------

SOURCE_FILE = "./files/test.txt"
DESTINATION_PATH = "~/test"

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
# Credential priority (highest to lowest):
#   1. Per-host "username"/"password" (or "key_file") in DEVICES
#   2. GLOBAL_USERNAME / GLOBAL_PASSWORD below
#   3. SSH keys (default agent / ~/.ssh/id_*), used when no
#      username/password is available at all.

GLOBAL_USERNAME = "ubuntu"
GLOBAL_PASSWORD = "root@3e4r5"

# Optional global default private key. Leave as None to rely on the SSH
# agent / default key discovery.
GLOBAL_SSH_KEY_FILE = None

# ---------------------------------------------------------------------------
# Batching / concurrency
# ---------------------------------------------------------------------------

BATCH_SIZE = 25
MAX_CONCURRENT_BATCHES = 3
ANSIBLE_FORKS = 10

# ---------------------------------------------------------------------------
# Retry behaviour
# ---------------------------------------------------------------------------

RETRY_COUNT = 2
TIMEOUT = 30  # seconds, passed to Ansible as connection timeout

# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

VERIFY_HASH = True

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOG_DIR = "logs"
SYSTEM_LOG_PATH = os.path.join(LOG_DIR, "system.log")
BATCH_LOG_DIR = os.path.join(LOG_DIR, "batches")
HOST_LOG_DIR = os.path.join(LOG_DIR, "hosts")
REMOTE_LOG_ARCHIVE_DIR = os.path.join(LOG_DIR, "remote")

REMOTE_LOG_PATH = "~/var/log/file_transfer/transfer.log"

# ---------------------------------------------------------------------------
# Ansible paths
# ---------------------------------------------------------------------------

ANSIBLE_DIR = "ansible"
INVENTORY_DIR = os.path.join(ANSIBLE_DIR, "inventories")
PLAYBOOK_TRANSFER = os.path.join(ANSIBLE_DIR, "playbooks", "transfer.yml")
PLAYBOOK_FETCH_LOGS = os.path.join(ANSIBLE_DIR, "playbooks", "fetch_logs.yml")
ANSIBLE_CFG_PATH = os.path.join(ANSIBLE_DIR, "ansible.cfg")

# ---------------------------------------------------------------------------
# Devices
# ---------------------------------------------------------------------------
# Each entry must define "host". "username"/"password" are optional
# per-host overrides. "key_file" is an optional per-host SSH private key.

DEVICES = [
    {"host": "192.168.1.16"},
    {"host": "192.168.1.11"},
    {"host": "192.168.1.12", "username": "root", "password": "cisco"},
]
