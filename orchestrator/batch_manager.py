"""
orchestrator/batch_manager.py — Splits the configured device list into
fixed-size batches and assigns each batch a stable, zero-padded name
(batch_001, batch_002, ...).
"""

from dataclasses import dataclass, field
from typing import List, Dict


@dataclass
class Batch:
    name: str
    hosts: List[Dict] = field(default_factory=list)

    @property
    def size(self):
        return len(self.hosts)


def build_batches(devices, batch_size):
    """Split `devices` into a list of Batch objects of at most
    `batch_size` hosts each."""
    if batch_size <= 0:
        raise ValueError("BATCH_SIZE must be a positive integer")

    batches = []
    for i in range(0, len(devices), batch_size):
        chunk = devices[i : i + batch_size]
        batch_number = (i // batch_size) + 1
        name = f"batch_{batch_number:03d}"
        batches.append(Batch(name=name, hosts=chunk))
    return batches
