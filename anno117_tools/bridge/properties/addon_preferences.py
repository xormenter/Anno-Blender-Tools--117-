"""AnnoAddonPreferences: user preferences of the addon (01 §7).

T29 owns the UI polish of ``draw``; this file keeps a plain property list for now.
"""

from __future__ import annotations

import logging
import os

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import UILayout

log = logging.getLogger(__name__)

_LOG_LEVEL_ITEMS = (
    ("DEBUG", "Debug", ""),
    ("INFO", "Info", ""),
    ("WARNING", "Warning", ""),
    ("ERROR", "Error", ""),
)
_PREVIEW_ENGINE_ITEMS = (
    ("EEVEE", "EEVEE", "Lit, closest to the final look"),
    ("WORKBENCH", "Workbench", "About 40% faster, flatter look"),
)
_PROPERTY_NAMES = (
    "game_dir",
    "cache_dir",
    "worker_count",
    "texture_quality",
    "texconv_path",
    "log_level",
    "build_previews",
    "preview_engine",
    "debug_timing",
)
_PREFS_SUFFIX = ".bridge.properties"


def default_worker_count() -> int:
    """Default worker count: one less than the CPU count, at least 1."""
    return max(1, (os.cpu_count() or 2) - 1)


class AnnoAddonPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__[: -len(_PREFS_SUFFIX)] if __package__ else "anno117_tools"

    __annotations__ = {
        "game_dir": StringProperty(name="Game Folder", default="", subtype="DIR_PATH"),
        "cache_dir": StringProperty(name="Cache Folder (empty = default)", default="", subtype="DIR_PATH"),
        "worker_count": IntProperty(name="Worker Processes", default=default_worker_count(), min=1, max=64),
        "texture_quality": IntProperty(name="Texture Quality (0 = high)", default=0, min=0, max=2),
        "texconv_path": StringProperty(name="texconv.exe", default="", subtype="FILE_PATH"),
        "log_level": EnumProperty(name="Log Level", items=_LOG_LEVEL_ITEMS, default="INFO"),
        "build_previews": BoolProperty(name="Render Library Previews", default=True),
        "preview_engine": EnumProperty(name="Preview Renderer", items=_PREVIEW_ENGINE_ITEMS, default="EEVEE"),
        "debug_timing": BoolProperty(name="Debug: Time Update Handlers", default=False),
    }

    def draw(self, context: bpy.types.Context) -> None:
        """Draw every preference; a failing draw shows a single error label instead."""
        layout: UILayout = self.layout
        try:
            for name in _PROPERTY_NAMES:
                layout.prop(self, name)
        except Exception:
            log.exception("AnnoAddonPreferences.draw failed")
            layout.label(text="Preferences could not be drawn (see log).", icon="ERROR")


BPY_CLASSES = (AnnoAddonPreferences,)
REGISTER_PRIORITY = 10
