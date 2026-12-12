"""Logging for the add-on package: a rotating file in the cache directory plus stderr (docs/architecture.md)."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_FOLDER: str = "log"
_LOG_FILE: str = "anno117_tools.log"
_MAX_BYTES: int = 1024 * 1024
_BACKUP_COUNT: int = 3
_FORMAT: str = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_MANAGED_ATTRIBUTE: str = "_anno117_managed"


def get_log_path(cache_dir: Path) -> Path:
    """Path of the rotating log file below `cache_dir`."""
    return cache_dir / _LOG_FOLDER / _LOG_FILE


def _is_managed(handler: logging.Handler) -> bool:
    return bool(getattr(handler, _MANAGED_ATTRIBUTE, False))


def setup_logging(cache_dir: Path, level: str, package_logger: str) -> None:
    """Configure `package_logger` (pass `__name__` of the caller's package root).

    Sets the level (ValueError for unknown level names), a rotating file handler (1 MB x 3) and a stderr
    handler at WARNING, and disables propagation. Idempotent: once handlers exist, later calls only
    update the level. OSError from creating the log folder propagates.
    """
    logger = logging.getLogger(package_logger)
    logger.setLevel(level.upper())
    logger.propagate = False
    if any(_is_managed(handler) for handler in logger.handlers):
        return
    log_path = get_log_path(cache_dir)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(log_path, maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter(_FORMAT))
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.WARNING)
    stream_handler.setFormatter(logging.Formatter(_FORMAT))
    for handler in (file_handler, stream_handler):
        setattr(handler, _MANAGED_ATTRIBUTE, True)
        logger.addHandler(handler)


def teardown_logging(package_logger: str) -> None:
    """Remove and close the handlers added by `setup_logging`, and re-enable propagation."""
    logger = logging.getLogger(package_logger)
    for handler in list(logger.handlers):
        if _is_managed(handler):
            logger.removeHandler(handler)
            handler.close()
    logger.propagate = True
