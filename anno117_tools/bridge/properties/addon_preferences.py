"""AnnoAddonPreferences: user preferences of the addon (docs/architecture.md).

The preferences UI is drawn here from a plain property list.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Operator, UILayout

from ...core.infra.logging_setup import get_log_path
from ..services.settings_provider import default_cache_dir, get_settings

log = logging.getLogger(__name__)

_LOG_LEVEL_ITEMS = (
    ("DEBUG", "Detailed (for bug reports)", "Log everything, including internal details"),
    ("INFO", "Normal", "Log what the add-on does"),
    ("WARNING", "Warnings only", "Log only problems that may need attention"),
    ("ERROR", "Errors only", "Log only failures"),
)
_PREVIEW_ENGINE_ITEMS = (
    ("EEVEE", "EEVEE", "Lit, closest to the final look"),
    ("WORKBENCH", "Workbench", "About 40% faster, flatter look"),
)
_TEXTURE_QUALITY_ITEMS = (
    ("0", "High (full size)", "Use the textures at full resolution"),
    ("1", "Medium (half size)", "Use half-resolution textures"),
    ("2", "Low (quarter size)", "Use quarter-resolution textures"),
)
_PREFS_SUFFIX = ".bridge.properties"


def default_worker_count() -> int:
    """Default worker count: one less than the CPU count, at least 1."""
    return max(1, (os.cpu_count() or 2) - 1)


class ANNO_OT_open_log(Operator):
    """Open the add-on log file in the default text editor."""

    bl_idname = "anno.open_log"
    bl_label = "Open Log File"

    def execute(self, context: bpy.types.Context) -> set[str]:
        """Open the log file, or report where it should be when it does not exist yet."""
        path = get_log_path(get_settings(context).cache_dir)
        if not path.is_file():
            self.report({"WARNING"}, f"No log file yet: {path}")
            return {"CANCELLED"}
        return bpy.ops.wm.path_open(filepath=str(path))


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
            name="Cache Folder",
            description="Where converted library assets, previews and the log are stored. Empty uses the default",
            default="",
            subtype="DIR_PATH",
        ),
        "worker_count": IntProperty(
            name="Background Processes",
            description="Number of background Blender processes used for library builds",
            default=default_worker_count(),
            min=1,
            max=64,
        ),
        "texture_quality": EnumProperty(
            name="Texture Quality",
            description="Resolution of the textures loaded from the game",
            items=_TEXTURE_QUALITY_ITEMS,
            default="0",
        ),
        "log_level": EnumProperty(
            name="Logging",
            description="How much the add-on writes to its log file",
            items=_LOG_LEVEL_ITEMS,
            default="INFO",
        ),
        "build_previews": BoolProperty(
            name="Render Library Previews",
            description="Render thumbnails for library entries (slower builds, nicer browser)",
            default=True,
        ),
        "show_particles": BoolProperty(
            name="Show Particles",
            description="Build the playable particle preview for particle parts. When off, particles are only "
            "kept as plain Empties and not represented in the viewport (faster imports)",
            default=True,
        ),
        "preview_engine": EnumProperty(
            name="Preview Renderer",
            description="Render engine used for library thumbnails",
            items=_PREVIEW_ENGINE_ITEMS,
            default="EEVEE",
        ),
        "debug_timing": BoolProperty(
            name="Time Update Handlers",
            description="Log how long each depsgraph update handler takes (for developers)",
            default=False,
        ),
    }

    def draw(self, context: bpy.types.Context) -> None:
        """Draw every preference; a failing draw shows a single error label instead."""
        layout: UILayout = self.layout
        try:
            self._draw_game(layout.box())
            self._draw_library(layout.box())
            self._draw_advanced(layout.box())
        except Exception:
            log.exception("AnnoAddonPreferences.draw failed")
            layout.label(text="Preferences could not be drawn (see log).", icon="ERROR")

    def _draw_game(self, box: UILayout) -> None:
        box.label(text="Game", icon="FILE_FOLDER")
        box.prop(self, "game_dir")
        if self.game_dir:
            found = (Path(bpy.path.abspath(self.game_dir)) / "data").is_dir()
            if found:
                box.label(text="Game data folder found", icon="CHECKMARK")
            else:
                box.label(text="No 'data' folder in this folder", icon="ERROR")

    def _draw_library(self, box: UILayout) -> None:
        box.label(text="Library", icon="ASSET_MANAGER")
        box.prop(self, "cache_dir")
        if not self.cache_dir:
            box.label(text=f"Default: {default_cache_dir()}", icon="INFO")
        box.prop(self, "worker_count")
        box.prop(self, "texture_quality")
        box.prop(self, "build_previews")
        box.prop(self, "show_particles")
        row = box.row()
        row.enabled = self.build_previews
        row.prop(self, "preview_engine")

    def _draw_advanced(self, box: UILayout) -> None:
        box.label(text="Advanced", icon="PREFERENCES")
        row = box.row(align=True)
        row.prop(self, "log_level")
        row.operator(ANNO_OT_open_log.bl_idname, icon="TEXT")
        box.prop(self, "debug_timing")


BPY_CLASSES = (ANNO_OT_open_log, AnnoAddonPreferences)
REGISTER_PRIORITY = 10
