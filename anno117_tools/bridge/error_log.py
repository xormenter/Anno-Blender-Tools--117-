"""report_error: log a failure and show it in the Project panel's error counter."""

from __future__ import annotations

import logging
import sys
import threading

import bpy

from .session_state import get_session

log = logging.getLogger(__name__)

MAX_MESSAGE = 200


def short_message(exc: BaseException | None) -> str:
    """``Type: first line`` of ``exc``, cut to a length that fits a popup."""
    if exc is None:
        return ""
    lines = str(exc).strip().splitlines()
    text = f"{type(exc).__name__}: {lines[0]}" if lines else type(exc).__name__
    return text if len(text) <= MAX_MESSAGE else text[: MAX_MESSAGE - 1] + "…"


def report_error(
    context: str,
    exc: BaseException | None = None,
    *,
    once: bool = False,
    logger: logging.Logger | None = None,
) -> None:
    """Log ``context`` (with the traceback of ``exc``, default: the exception being handled) and remember it.

    ``once`` reports a context only the first time in a session, for code that runs on every redraw.
    ``logger`` keeps the caller's logger name. Off the main thread only the log is written. Never raises.
    """
    target = logger or log
    try:
        if exc is None:
            exc = sys.exc_info()[1]
        if threading.current_thread() is not threading.main_thread():
            target.error("%s", context, exc_info=exc)
            return
        session = get_session()
        if once:
            if context in session.shown_once:
                return
            session.shown_once.add(context)
        target.error("%s", context, exc_info=exc)
        new = session.add_error(context, short_message(exc))
        if new and not once:  # redrawing for a repeat (or from a draw callback) could go on forever
            redraw()
    except Exception:
        log.exception("cannot report the error: %s", context)


def clear_errors() -> None:
    """Empty the list of recent errors; ``once`` contexts may be reported again."""
    session = get_session()
    session.errors.clear()
    session.shown_once.clear()
    redraw()


def redraw() -> None:
    """Tag every area for a redraw (nothing without a window)."""
    manager = getattr(bpy.context, "window_manager", None)
    for window in getattr(manager, "windows", ()):
        for area in window.screen.areas:
            area.tag_redraw()
