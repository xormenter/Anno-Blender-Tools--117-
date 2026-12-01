"""ANNO_PT_animations: the ANIMATION clips of the active skinned model, each with Play (14 §3.3)."""

from __future__ import annotations

import logging
from pathlib import PurePosixPath
from typing import Any, ClassVar

import bpy

from ...bridge.animation.animation_loader import DURATION, clip_action, scene_fps
from ...bridge.animation.preview_driver import has_preview
from ...bridge.animation.sequence_rows import model_clips
from ...bridge.error_log import report_error
from .panel_helpers import draw_operator, find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


def _model(context: Any) -> Any:
    obj = getattr(context, "active_object", None)
    if obj is None or obj.type != "ARMATURE" or find_asset_root(obj) is None:
        return None
    return obj


def clip_row_text(file: str, scale: float, loops: int, duration: float | None) -> str:
    """``"work_push_loop_01  2.3 s  x1.5"``: name, length when loaded, Scale and LoopCount when not default."""
    parts = [PurePosixPath(file).stem or "(no file)"]
    if duration is not None:
        parts.append(f"{duration:.1f} s")
    if abs(scale - 1.0) > 1e-6:
        parts.append(f"x{scale:g}")
    if loops > 0:
        parts.append(f"{loops}x loop")
    return "   ".join(parts)


class ANNO_PT_animations(bpy.types.Panel):
    bl_idname = "ANNO_PT_animations"
    bl_label = "Animations"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Preview"
    bl_order = 2
    bl_options: ClassVar[set[str]] = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Visible for a skinned model of an asset that has ANIMATION configs."""
        try:
            model = _model(context)
            if model is None:
                return False
            data = model.animation_data
            return bool(model_clips(model)) or (data is not None and data.action is not None)
        except Exception:
            log.exception("animations panel poll failed")
            return False

    def draw(self, context: Any) -> None:
        """One row per clip: Play, name, length, Scale; then Load all / Stop."""
        layout = self.layout
        try:
            model = _model(context)
            if model is None:
                return
            fps = scene_fps(context.scene)
            column = layout.column(align=True)
            for position, (file, scale, loops) in enumerate(model_clips(model)):
                action = clip_action(model, position, fps)
                duration = float(action.get(DURATION, 0.0)) if action is not None else None
                row = column.row(align=True)
                draw_operator(row, "anno.play_clip", text="", icon="PLAY", object_name=model.name, position=position)
                row.label(text=f"{position}  {clip_row_text(file, scale, loops, duration)}")
            if model.animation_data is not None and model.animation_data.action is not None:
                draw_operator(layout, "anno.add_anno_animation", text="Add as Anno animation", icon="ACTION")
            row = layout.row(align=True)
            draw_operator(
                row, "anno.load_animations", text="Load all", icon="IMPORT", object_name=model.name, whole_asset=True
            )
            if has_preview(model):
                draw_operator(row, "anno.stop_clip", text="Bind pose", icon="ARMATURE_DATA", object_name=model.name)
        except Exception:
            report_error("animations panel failed to draw", once=True, logger=log)
            layout.label(text="Animations panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_animations,)
