"""
orchestrator/verifier.py — SHA-256 helpers.

The actual remote-vs-local comparison happens inside the Ansible
playbook (it has direct access to the remote filesystem). This module
computes the local source hash once per run, and provides a small
result object describing what the playbook reported back.
"""

import hashlib
from dataclasses import dataclass


def sha256_of_file(path, chunk_size=65536):
    """Compute the SHA-256 hex digest of a local file."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class HostResult:
    host: str
    transfer_status: str  # SUCCESS | FAILED | UNREACHABLE
    verification_status: str  # VERIFIED | HASH MISMATCH | NOT_VERIFIED
    remote_hash: str = "NA"
    attempts: int = 1
    error: str = ""

    @property
    def succeeded(self):
        return self.transfer_status == "SUCCESS" and (
            self.verification_status == "VERIFIED" or not VERIFY_HASH_ENABLED
        )


VERIFY_HASH_ENABLED = True  # set by scheduler from config.VERIFY_HASH
