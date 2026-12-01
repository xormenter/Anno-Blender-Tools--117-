"""The only ``depsgraph_update_post`` handler: sorts the updates by ID type once and passes them to the subscribers.

A subscriber names the ID types it cares about and is called with ``{type: [DepsUpdate, ...]}`` only when at least
one of them was updated. With the debug timing preference on, every call is timed; the totals are logged and shown
in the Project panel.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable, Mapping
from typing import Any

import bpy
from bpy.app.handlers import persistent

from ..error_log import report_error
from ..services.settings_provider import debug_timing
from ..session_state import SessionState, get_session
from .deps_update import DepsUpdate

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 55
LOG_EVERY = 200  # dispatches between two timing reports in the log
TOTAL = "dispatch"
_MARK = "_anno_dispatcher_handler"

Buckets = Mapping[type, list[DepsUpdate]]


def subscribe(name: str, types: tuple[type, ...], function: Callable[[Buckets], None]) -> None:
    """Call ``function`` after updates of ``types``; a second subscription under ``name`` replaces the first."""
    get_session().subscribers[name] = (types, function)


def unsubscribe(name: str) -> None:
    """Drop the subscription ``name`` (safe when there is none)."""
    get_session().subscribers.pop(name, None)


def sort_updates(updates: Iterable[Any], types: Iterable[type]) -> dict[type, list[DepsUpdate]]:
    """One pass over ``updates``: those of each of the ``types``, in order."""
    wanted = tuple(types)
    buckets: dict[type, list[DepsUpdate]] = {}
    for update in updates:
        data = update.id
        for kind in wanted:
            if isinstance(data, kind):
                item = DepsUpdate(data, bool(getattr(update, "is_updated_transform", False)))
                buckets.setdefault(kind, []).append(item)
                break
    return buckets


def dispatch(updates: Iterable[Any]) -> None:
    """Sort ``updates`` and call the interested subscribers; a failing one never stops the others."""
    session = get_session()
    subscribers = list(session.subscribers.items())
    if not subscribers:
        return
    timed = debug_timing()
    started = time.perf_counter() if timed else 0.0
    buckets = sort_updates(updates, dict.fromkeys(kind for _name, (types, _f) in subscribers for kind in types))
    if not buckets:
        return
    for name, (types, function) in subscribers:
        if not any(kind in buckets for kind in types):
            continue
        before = time.perf_counter() if timed else 0.0
        try:
            function(buckets)
        except Exception:
            report_error(f"update handler {name} failed", once=True, logger=log)
        if timed:
            _record(session, name, time.perf_counter() - before)
    if timed:
        _record(session, TOTAL, time.perf_counter() - started)
        if session.timings[TOTAL][0] % LOG_EVERY == 0:
            log.info("%s", "\n".join(["update handler timings", *timing_lines(session.timings)]))


def _record(session: SessionState, name: str, seconds: float) -> None:
    calls, total = session.timings.get(name, (0, 0.0))
    session.timings[name] = (calls + 1, total + seconds)


def timing_lines(timings: Mapping[str, tuple[int, float]]) -> list[str]:
    """One ``name: calls, total, mean`` line per subscriber, the most expensive first."""
    return [
        f"{name}: {calls} calls, {seconds * 1000:.1f} ms, {seconds * 1000 / max(calls, 1):.3f} ms each"
        for name, (calls, seconds) in sorted(timings.items(), key=lambda row: -row[1][1])
    ]


def _make_handler() -> Callable[..., None]:
    @persistent  # type: ignore[untyped-decorator]
    def anno_dispatch_depsgraph(_scene: Any, depsgraph: Any = None) -> None:
        if depsgraph is None:
            return
        try:
            dispatch(depsgraph.updates)
        except Exception:
            report_error("update dispatcher failed", once=True, logger=log)

    setattr(anno_dispatch_depsgraph, _MARK, True)
    return anno_dispatch_depsgraph


def register_extra() -> None:
    """Install the handler (replacing an earlier one)."""
    unregister_extra()
    bpy.app.handlers.depsgraph_update_post.append(_make_handler())


def unregister_extra() -> None:
    """Remove the handler of :func:`register_extra`."""
    handlers = bpy.app.handlers.depsgraph_update_post
    for handler in [h for h in handlers if getattr(h, _MARK, False)]:
        handlers.remove(handler)
