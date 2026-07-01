"""
orchestrator/logger_setup.py — Creates and manages the four levels of
local logging described in the spec: system, batch, host, and the local
archive of collected remote logs.

Passwords are never passed to any logger in this module — callers must
make sure they never hand a password string to log_* functions.
"""

import logging
import os

import config


def _ensure_dirs():
    os.makedirs(config.LOG_DIR, exist_ok=True)
    os.makedirs(config.BATCH_LOG_DIR, exist_ok=True)
    os.makedirs(config.HOST_LOG_DIR, exist_ok=True)
    os.makedirs(config.REMOTE_LOG_ARCHIVE_DIR, exist_ok=True)


def _make_logger(name, path, level=logging.INFO):
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.FileHandler(path)
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        )
        logger.addHandler(handler)
    return logger


def get_system_logger():
    _ensure_dirs()
    return _make_logger("system", config.SYSTEM_LOG_PATH)


def get_batch_logger(batch_name):
    _ensure_dirs()
    path = os.path.join(config.BATCH_LOG_DIR, f"{batch_name}.log")
    return _make_logger(f"batch.{batch_name}", path)


def get_host_logger(host):
    _ensure_dirs()
    safe_name = host.replace("/", "_")
    path = os.path.join(config.HOST_LOG_DIR, f"{safe_name}.log")
    return _make_logger(f"host.{safe_name}", path)
