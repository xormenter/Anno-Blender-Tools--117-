"""Tracks the ``bpy.app.timers`` an owner registered so its ``unregister_extra`` can cancel the pending ones.

Timers left registered after an add-on disable or reload would call into torn-down modules. The bookkeeping lives
in ``bpy.app.driver_namespace`` (Blender's per-session dictionary), keyed by owner.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

import bpy

log = logging.getLogger(__name__)

_KEY = "anno117_timers"


def _owners() -> dict[str, list[Callable[[], float | None]]]:
    namespace = bpy.app.driver_namespace
    owners = namespace.get(_KEY)
    if not isinstance(owners, dict):
        owners = {}
        namespace[_KEY] = owners
    return owners  # type: ignore[no-any-return]


def add_timer(owner: str, function: Callable[[], float | None], first_interval: float = 0.0) -> None:
    """Register ``function`` as a timer and remember it under ``owner`` (finished timers are pruned)."""
    owners = _owners()
    alive = [f for f in owners.get(owner, []) if bpy.app.timers.is_registered(f)]
    alive.append(function)
    owners[owner] = alive
    bpy.app.timers.register(function, first_interval=first_interval)


def cancel_timers(owner: str) -> None:
    """Unregister every still pending timer of ``owner``."""
    for function in _owners().pop(owner, []):
        try:
            if bpy.app.timers.is_registered(function):
                bpy.app.timers.unregister(function)
        except Exception:
            log.exception("could not cancel a timer of %s", owner)


def unregister_extra() -> None:
    """Add-on unregister: cancel the pending timers of every owner."""
    for owner in list(_owners()):
        cancel_timers(owner)
