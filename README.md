# Phase 1 — Batch-Based File Transfer System

A modular file transfer application: **Python orchestrates**, **Ansible
transfers**. Python never opens an SSH connection itself — it generates
inventories, schedules batches, and runs one `ansible-playbook` process
per batch, relying entirely on Ansible's `forks` for in-batch
parallelism.

## How it works

```
Python Orchestrator
   ├── config.py            single source of truth for all settings
   ├── batch_manager        splits DEVICES into fixed-size batches
   ├── inventory_builder     writes one Ansible INI inventory per batch
   ├── ansible_runner       runs `ansible-playbook -i ... --forks N`
   ├── retry_manager        re-runs only failed hosts, up to RETRY_COUNT times
   ├── verifier             computes the local SHA-256 of the source file
   ├── remote_log_collector fetches & archives each remote host's log
   ├── progress             live terminal progress bars + final summary
   └── scheduler            ties it all together, runs batches concurrently
```

Each batch:
1. Gets its own temporary inventory file (`ansible/inventories/batch_NNN.ini`).
2. Runs `ansible/playbooks/transfer.yml` exactly once (never one playbook
   per host).
3. Ansible copies the file, computes the remote SHA-256, and compares it
   against the source hash Python computed up front.
4. Failed hosts are retried (only those hosts) up to `RETRY_COUNT` times.
5. `ansible/playbooks/fetch_logs.yml` pulls each reachable host's remote
   log back to `logs/remote/`.

Up to `MAX_CONCURRENT_BATCHES` batches run at the same time (Python uses
a thread pool to manage the concurrent `ansible-playbook` subprocesses;
it does not thread per-host).

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Only needed if you use password (not key) authentication:
sudo apt-get install sshpass
```

Edit `config.py`:

* `SOURCE_FILE` / `DESTINATION_PATH` — what to send and where.
* `DEVICES` — list of hosts, each optionally overriding
  `username`/`password`/`key_file`.
* `GLOBAL_USERNAME` / `GLOBAL_PASSWORD` — fallback credentials.
* `BATCH_SIZE`, `MAX_CONCURRENT_BATCHES`, `ANSIBLE_FORKS`, `RETRY_COUNT`,
  `TIMEOUT`, `VERIFY_HASH`, `REMOTE_LOG_PATH`.

Credential priority: **per-host > global > SSH key**. Passwords are
written only into per-run, 0600-permission inventory files — never into
any log file.

## Run

```bash
python3 main.py
```

Run it from the project root (`ansible.cfg`'s relative paths assume
that working directory).

## Output

* `logs/system.log` — startup, config, scheduling, shutdown.
* `logs/batches/batch_NNN.log` — per-batch timing and counts.
* `logs/hosts/<host>.log` — per-host connection, auth, transfer, retry,
  and verification history.
* `logs/remote/<host>_transfer.log` — archived copy of each remote
  host's own transfer log.

## Notes

* Ansible (not Python) performs every SSH connection and file copy.
* The custom callback plugin in `ansible/callback_plugins/progress_logger.py`
  streams per-host task events to a per-batch progress file so the
  terminal can show a live percentage bar while a batch is still
  running.
* Remote log collection failures are recorded but never fail the
  overall job.
