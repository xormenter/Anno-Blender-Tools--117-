"""Settings for the services: AddonPreferences when the addon is enabled, else environment variables.

Works headless (tests, ``register()`` called by hand): then ``context`` is None and only env vars apply.
"""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

import bpy

from ...core.infra.settings import Settings

if TYPE_CHECKING:
    from bpy.types import Context

log = logging.getLogger(__name__)

ENV_GAME_DIR = "ANNO117_GAME_DIR"
ENV_CACHE_DIR = "ANNO117_CACHE_DIR"
ENV_WORKERS = "ANNO117_WORKERS"
_SERVICES_SUFFIX = ".bridge.services"
_ADDON_KEY = __package__[: -len(_SERVICES_SUFFIX)] if __package__ else "anno117_tools"
_FALLBACK_FOLDER = "blender117cache"


def get_settings(context: Context | None = None) -> Settings:
    """Return the current settings from the addon preferences, or from env vars if the addon is not enabled."""
    prefs = _addon_preferences(context)
    if prefs is not None:
        return _from_preferences(prefs)
    return _from_environment()


def debug_timing() -> bool:
    """Whether the preference to time the update handlers is on (False when the add-on is not enabled)."""
    prefs = _addon_preferences(bpy.context)
    return bool(getattr(prefs, "debug_timing", False))


def _addon_preferences(context: Context | None) -> Any:
    """Return the enabled addon's preferences object, or None (no context, or addon not enabled)."""
    if context is None:
        return None
    addon = context.preferences.addons.get(_ADDON_KEY)
    if addon is None:
        return None
    prefs: Any = addon.preferences
    return prefs


def _from_preferences(prefs: Any) -> Settings:
    """Build Settings from an AnnoAddonPreferences instance. Empty cache_dir means the default."""
    cache_text = str(prefs.cache_dir)
    cache_dir = Path(cache_text) if cache_text else default_cache_dir()
    return Settings(
        game_dir=_path_or_none(str(prefs.game_dir)),
        cache_dir=cache_dir,
        worker_count=int(prefs.worker_count),
        texture_quality=int(prefs.texture_quality),
        log_level=str(prefs.log_level),
        build_previews=bool(prefs.build_previews),
        show_particles=bool(prefs.show_particles),
        preview_engine=str(prefs.preview_engine),
    )


def _from_environment() -> Settings:
    """Build Settings from ANNO117_* environment variables, with defaults for missing ones."""
    cache_text = os.environ.get(ENV_CACHE_DIR, "")
    return Settings(
        game_dir=_path_or_none(os.environ.get(ENV_GAME_DIR, "")),
        cache_dir=Path(cache_text) if cache_text else default_cache_dir(),
        worker_count=_worker_count_from_environment(),
    )


def _worker_count_from_environment() -> int:
    """ANNO117_WORKERS as int; an unparsable value is logged and the default is used."""
    raw = os.environ.get(ENV_WORKERS, "")
    if not raw:
        return default_worker_count()
    try:
        return max(1, int(raw))
    except ValueError:
        log.warning("%s=%r is not an integer; using the default worker count", ENV_WORKERS, raw)
        return default_worker_count()


def default_worker_count() -> int:
    """One less than the CPU count, at least 1."""
    return max(1, (os.cpu_count() or 2) - 1)


def default_cache_dir() -> Path:
    """Default cache root: Blender's per-user folder of this extension (same on every PC, managed by Blender).

    Without an extension folder (headless runs, tests, legacy installs) it is ``<system drive>/blender117cache``
    (the temp folder off Windows): one obvious folder that is easy to find and to delete.
    """
    try:
        return Path(bpy.utils.extension_path_user(_ADDON_KEY, path="cache", create=True))
    except Exception:
        log.debug("no extension user folder for %r; using the shared fallback", _ADDON_KEY, exc_info=True)
        return _fallback_cache_dir()


def _fallback_cache_dir() -> Path:
    """``C:/blender117cache`` on Windows (the system drive), ``<temp>/blender117cache`` elsewhere."""
    if os.name == "nt":
        return Path(os.environ.get("SYSTEMDRIVE", "C:") + "\\") / _FALLBACK_FOLDER
    return Path(tempfile.gettempdir()) / _FALLBACK_FOLDER


def _path_or_none(text: str) -> Path | None:
    """Path for a non-empty string, None for an empty one."""
    return Path(text) if text else None
