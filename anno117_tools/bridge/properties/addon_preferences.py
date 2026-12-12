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
        "game_dir": StringProperty(
            name="Game Folder",
            description="Anno 117 install folder, the one that contains the 'data' folder",
            default="",
            subtype="DIR_PATH",
        ),
        "cache_dir": StringProperty(
            name="Cache Folder (empty = default)",
            description="Where converted library assets and caches are stored. Empty uses the default location",
            default="",
            subtype="DIR_PATH",
        ),
        "worker_count": IntProperty(
            name="Worker Processes",
            description="Number of background processes used for library builds and conversions",
            default=default_worker_count(),
            min=1,
            max=64,
        ),
        "texture_quality": IntProperty(
            name="Texture Quality (0 = high)",
            description="Texture resolution: 0 = full size, 1 = half, 2 = quarter",
            default=0,
            min=0,
            max=2,
        ),
        "texconv_path": StringProperty(
            name="texconv.exe",
            description="Path to texconv.exe (DirectXTex), used to convert DDS textures",
            default="",
            subtype="FILE_PATH",
        ),
        "log_level": EnumProperty(
            name="Log Level",
            description="How much the add-on writes to its log",
            items=_LOG_LEVEL_ITEMS,
            default="INFO",
        ),
        "build_previews": BoolProperty(
            name="Render Library Previews",
            description="Render thumbnails for library entries (slower builds, nicer browser)",
            default=True,
        ),
        "preview_engine": EnumProperty(
            name="Preview Renderer",
            description="Render engine used for library thumbnails",
            items=_PREVIEW_ENGINE_ITEMS,
            default="EEVEE",
        ),
        "debug_timing": BoolProperty(
            name="Debug: Time Update Handlers",
            description="Log how long each depsgraph update handler takes (for developers)",
            default=False,
        ),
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
