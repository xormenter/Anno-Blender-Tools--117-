"""Tracks the ``bpy.app.timers`` an owner registered so its ``unregister_extra`` can cancel the pending ones.

Timers left registered after an add-on disable or reload would call into torn-down modules. The bookkeeping lives
in ``SessionState.timers``, keyed by owner.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

import bpy

from .session_state import get_session

log = logging.getLogger(__name__)


def add_timer(
    owner: str, function: Callable[[], float | None], first_interval: float = 0.0, persistent: bool = False
) -> None:
    """Register ``function`` as a timer and remember it under ``owner`` (finished timers are pruned).

    ``persistent`` timers survive loading another file."""
    owners = get_session().timers
    alive = [f for f in owners.get(owner, []) if bpy.app.timers.is_registered(f)]
    alive.append(function)
    owners[owner] = alive
    bpy.app.timers.register(function, first_interval=first_interval, persistent=persistent)


def cancel_timers(owner: str) -> None:
    """Unregister every still pending timer of ``owner``."""
    for function in get_session().timers.pop(owner, []):
        try:
            if bpy.app.timers.is_registered(function):
                bpy.app.timers.unregister(function)
        except Exception:
            log.exception("could not cancel a timer of %s", owner)


def unregister_extra() -> None:
    """Add-on unregister: cancel the pending timers of every owner."""
    for owner in list(get_session().timers):
        cancel_timers(owner)
