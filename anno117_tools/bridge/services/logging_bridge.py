"""Starts and stops the add-on logging (docs/architecture.md). Runs first so every other module logs to the file."""

from __future__ import annotations

import logging

import bpy

from ...core.infra.logging_setup import setup_logging, teardown_logging
from .settings_provider import get_settings

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 1
_ROOT_PACKAGE = __name__.split(".bridge.", 1)[0]


def register_extra() -> None:
    """Configure the package logger from the settings. A failure is reported to stderr and never blocks loading."""
    try:
        settings = get_settings(bpy.context)
        setup_logging(settings.cache_dir, settings.log_level, _ROOT_PACKAGE)
    except (OSError, ValueError):
        log.exception("cannot set up file logging")


def unregister_extra() -> None:
    """Remove the logging handlers."""
    teardown_logging(_ROOT_PACKAGE)
