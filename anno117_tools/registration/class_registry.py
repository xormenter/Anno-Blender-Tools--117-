"""Ordered discovery and (un)registration of bpy classes (docs/architecture.md)."""

from __future__ import annotations

import atexit
import importlib
import importlib.util
import logging
from types import ModuleType

from .discovery import discover_attribute, walk_modules

log = logging.getLogger(__name__)

_ROOT = __package__.rsplit(".", 1)[0]  # "anno117_tools" (or "bl_ext.<repo>.anno117_tools")
_SUBPACKAGES = ("bridge", "ui")
_INSTALLER = f"{_ROOT}.bridge.properties.property_installer"


def discover_modules() -> list[ModuleType]:
    """Import every module below the bridge and ui subpackages, sorted by (REGISTER_PRIORITY, name)."""
    modules: list[ModuleType] = []
    for sub in _SUBPACKAGES:
        modules.extend(walk_modules(importlib.import_module(f"{_ROOT}.{sub}")))
    return sorted(modules, key=lambda m: (getattr(m, "REGISTER_PRIORITY", 50), m.__name__))


def _installer() -> ModuleType | None:
    if importlib.util.find_spec(_INSTALLER) is None:
        return None
    return importlib.import_module(_INSTALLER)


def _session_module() -> ModuleType | None:
    try:
        return importlib.import_module(f"{_ROOT}.bridge.session_state")
    except Exception:
        log.exception("session_state could not be imported during unregister")
        return None


def _stop_workers_at_exit() -> None:
    """Stop worker processes when Blender quits without unregistering. Never raises."""
    try:
        session = _session_module()
        state = session.peek_session() if session is not None else None
        if state is not None:
            state.stop_workers()
    except Exception:
        log.exception("stopping the workers at exit failed")


def register() -> None:
    """Register all discovered classes in priority order, run register_extra(), then install properties."""
    import bpy

    atexit.unregister(_stop_workers_at_exit)  # idempotent: one hook however often register runs
    atexit.register(_stop_workers_at_exit)
    for module in discover_modules():
        for cls in getattr(module, "BPY_CLASSES", ()):
            bpy.utils.register_class(cls)
        extra = getattr(module, "register_extra", None)
        if extra is not None:
            extra()
    installer = _installer()
    if installer is not None:
        installer.install()
    log.info("anno117_tools registered")


def unregister() -> None:
    """Reverse of register(). Tolerates modules that fail to import and classes already unregistered."""
    import bpy

    atexit.unregister(_stop_workers_at_exit)
    session = _session_module()
    if session is not None:
        try:
            state = session.peek_session()
            if state is not None:
                state.stop_workers()  # while the classes their callbacks use are still registered
        except Exception:
            log.exception("stopping the workers failed")

    installer = None
    try:
        installer = _installer()
    except Exception:
        log.exception("property_installer could not be imported during unregister")
    if installer is not None:
        try:
            installer.uninstall()
        except Exception:
            log.exception("property_installer.uninstall failed")

    modules: list[ModuleType] = []
    for sub in _SUBPACKAGES:
        try:
            modules.extend(walk_modules(importlib.import_module(f"{_ROOT}.{sub}")))
        except Exception:
            log.exception("package %s could not be fully imported during unregister", sub)
    modules.sort(key=lambda m: (getattr(m, "REGISTER_PRIORITY", 50), m.__name__))

    for module in reversed(modules):
        extra = getattr(module, "unregister_extra", None)
        if extra is not None:
            try:
                extra()
            except Exception:
                log.exception("unregister_extra failed in %s", module.__name__)
        for cls in reversed(getattr(module, "BPY_CLASSES", ())):
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                log.exception("unregister_class failed for %s", cls)
    if session is not None:
        try:
            session.end_session()
        except Exception:
            log.exception("tearing the session state down failed")
    log.info("anno117_tools unregistered")


__all__ = ["discover_attribute", "discover_modules", "register", "unregister"]
