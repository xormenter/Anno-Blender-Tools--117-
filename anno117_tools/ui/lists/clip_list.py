"""UIList of the ANIMATION clips of a skinned model, each row with Play (18 step 2)."""

from __future__ import annotations

import logging
from pathlib import PurePosixPath
from typing import Any

import bpy

from ...bridge.animation.animation_loader import DURATION, clip_action, scene_fps
from ...bridge.animation.sequence_rows import model_clips
from ...bridge.error_log import report_error
from ...bridge.properties.field_access import get_scalar
from ...bridge.properties.list_selection import is_clip
from ..panels.panel_helpers import draw_operator

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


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


def clip_position(subs: Any, index: int) -> int:
    """The AnimationID of the clip at ``subs[index]``: how many clips come before it."""
    return sum(1 for sub in list(subs)[:index] if is_clip(sub))


def _file(sub: Any) -> str:
    return str(get_scalar(sub.fields, "FileName", "") or "")


class ANNO_UL_clips(bpy.types.UIList):
    bl_idname = "ANNO_UL_clips"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.use_filter_show = True

    def draw_item(
        self,
        context: Any,
        layout: Any,
        data: Any,
        item: Any,
        icon: int,
        active_data: Any,
        active_propname: str,
        index: int,
    ) -> None:
        """Draw Play, then ``n  name  length  xScale``."""
        try:
            model = data.id_data
            position = clip_position(data.sub_elements, index)
            clips = model_clips(model)
            file, scale, loops = clips[position] if position < len(clips) else (_file(item), 1.0, 0)
            action = clip_action(model, position, scene_fps(context.scene))
            duration = float(action.get(DURATION, 0.0)) if action is not None else None
            row = layout.row(align=True)
            draw_operator(row, "anno.play_clip", text="", icon="PLAY", object_name=model.name, position=position)
            row.label(text=f"{position}  {clip_row_text(file, scale, loops, duration)}")
        except Exception:
            report_error("clip row failed to draw", once=True, logger=log)
            layout.label(text="Clip cannot be drawn", icon="ERROR")

    def filter_items(self, context: Any, data: Any, propname: str) -> tuple[list[int], list[int]]:
        """Keep the model's top-level ANIMATION configs whose file name contains the filter text."""
        items = getattr(data, propname)
        flags = [0] * len(items)
        try:
            needle = str(self.filter_name).lower().strip("*")
            for index, sub in enumerate(items):
                if is_clip(sub) and needle in _file(sub).lower():
                    flags[index] = self.bitflag_filter_item
        except Exception:
            report_error("clip list filter failed", once=True, logger=log)
        return flags, []


BPY_CLASSES = (ANNO_UL_clips,)
