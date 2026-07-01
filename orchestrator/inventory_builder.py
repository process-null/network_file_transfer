"""
orchestrator/inventory_builder.py — Dynamically generates Ansible
inventory files (INI format) for a batch or a retry subset of hosts.

Credential priority, highest to lowest:
    1. Per-host username/password (or key_file) given in DEVICES
    2. Global username/password (config.GLOBAL_USERNAME / GLOBAL_PASSWORD)
    3. SSH key (default agent/key discovery, or GLOBAL_SSH_KEY_FILE)

Inventory files are written with 0600 permissions since they may contain
plaintext passwords required by Ansible. They are never written to any
log.
"""

import os
import stat

import config


def _resolve_auth_vars(host_entry):
    """Return a dict of ansible_* inventory vars for a single host,
    following the documented credential priority."""

    host_username = host_entry.get("username")
    host_password = host_entry.get("password")
    host_key_file = host_entry.get("key_file")

    auth_vars = {}

    if host_username or host_password or host_key_file:
        # 1. Per-host credentials take precedence.
        if host_key_file:
            auth_vars["ansible_ssh_private_key_file"] = host_key_file
        if host_username:
            auth_vars["ansible_user"] = host_username
        if host_password:
            auth_vars["ansible_password"] = host_password
        return auth_vars

    if config.GLOBAL_USERNAME and config.GLOBAL_PASSWORD:
        # 2. Fall back to global credentials.
        auth_vars["ansible_user"] = config.GLOBAL_USERNAME
        auth_vars["ansible_password"] = config.GLOBAL_PASSWORD
        return auth_vars

    # 3. Fall back to SSH key authentication.
    if config.GLOBAL_SSH_KEY_FILE:
        auth_vars["ansible_ssh_private_key_file"] = config.GLOBAL_SSH_KEY_FILE
    # If nothing is set, Ansible will use the default SSH agent/key.
    return auth_vars


def auth_method_label(host_entry):
    """Human readable description of which auth method a host will use.
    Used for logging only — never includes the password itself."""
    if host_entry.get("username") or host_entry.get("password") or host_entry.get("key_file"):
        return "per-host credentials" if not host_entry.get("key_file") else "per-host SSH key"
    if config.GLOBAL_USERNAME and config.GLOBAL_PASSWORD:
        return "global credentials"
    if config.GLOBAL_SSH_KEY_FILE:
        return "global SSH key"
    return "SSH key (default)"


def write_inventory(hosts, inventory_name, inventory_dir=None):
    """Write an INI inventory file for the given list of host entries.

    Returns the path to the inventory file written.
    """
    inventory_dir = inventory_dir or config.INVENTORY_DIR
    os.makedirs(inventory_dir, exist_ok=True)

    lines = ["[batch_hosts]"]
    for host_entry in hosts:
        host = host_entry["host"]
        auth_vars = _resolve_auth_vars(host_entry)
        var_str = " ".join(f"{k}={v}" for k, v in auth_vars.items())
        line = f"{host} {var_str}".strip()
        lines.append(line)

    path = os.path.join(inventory_dir, f"{inventory_name}.ini")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")

    # Inventory files may contain plaintext passwords - restrict permissions.
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    return path
