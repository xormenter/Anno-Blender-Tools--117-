"""Feedback lanes in the Timeline (Dope Sheet in Timeline mode): one row per actor below the summary (16 §8.4).

Drawn with ``gpu`` in the dope sheet WINDOW region; the draw handle is kept in ``bpy.app.driver_namespace``.
"""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.animation.animation_loader import scene_fps
from ...bridge.animation.preview_driver import FIRST_FRAME
from ...bridge.feedback.feedback_edit_state import active_config
from ...bridge.feedback.feedback_nodes import find_feedback_group, sub_nodes
from ...bridge.feedback.feedback_services import cached_result
from ...core.feedback.lane_block import LaneBlock
from ...core.feedback.lane_layout import TICK_COLOR, kind_color, lane_blocks, round_ticks
from ...core.feedback.sim_result import SimResult
from ..panels.panel_helpers import find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 61
TOP_OFFSET = 70  # px below the region top: header scrub area and keyframe summary
ROW_HEIGHT = 20
ROW_GAP = 2
LABEL_SIZE = 11
LABEL_PAD = 4
_NAMESPACE_KEY = "anno_feedback_lanes_overlay"


def lane_context(context: Any) -> tuple[Any, SimResult] | None:
    """``(preview properties, result)`` when the lanes should show in this area, else None."""
    space = context.space_data
    if space is None or getattr(space, "ui_mode", "") != "TIMELINE":
        return None
    root = find_asset_root(context.active_object)
    preview = getattr(root, "anno_feedback_preview", None) if root is not None else None
    if preview is None or not preview.show or not preview.show_lanes:
        return None
    result = cached_result(root)
    if result is None:
        return None
    return preview, result


def _edit_config(context: Any, fallback: int) -> int:
    """The config picked in the feedback editor, ``fallback`` when none is."""
    group = find_feedback_group(context.active_object) if context.active_object is not None else None
    if group is None:
        return fallback
    nodes = sub_nodes(group.anno.element.sub_elements)
    config = active_config(group, nodes)
    return fallback if config is None else config.index


def lane_state(context: Any) -> tuple[tuple[LaneBlock, ...], tuple[float, ...]] | None:
    """Blocks and ticks of the visible lanes, None when nothing is shown."""
    found = lane_context(context)
    if found is None:
        return None
    preview, result = found
    config = int(getattr(preview, "lanes_config_filter", -1))
    fps = scene_fps(context.scene)
    active = config if config >= 0 else _edit_config(context, result.longest[0])
    return lane_blocks(result, config, fps, FIRST_FRAME), round_ticks(result, active, fps, FIRST_FRAME)


def row_y(region_height: float, row: int) -> tuple[float, float]:
    """Region pixel (bottom, top) of lane ``row``."""
    top = region_height - TOP_OFFSET - row * ROW_HEIGHT
    return top - ROW_HEIGHT + ROW_GAP, top


def draw_lanes() -> None:
    """Draw callback (POST_PIXEL). Never raises."""
    try:
        context = bpy.context
        state = lane_state(context)
        if state is None:
            return
        blocks, ticks = state
        import blf
        import gpu
        from gpu_extras.batch import batch_for_shader

        region = context.region
        view = region.view2d
        height = float(region.height)
        verts: list[tuple[float, float]] = []
        colors: list[tuple[float, float, float, float]] = []
        labels: list[tuple[float, float, str, float]] = []
        for block in blocks:
            x0 = view.view_to_region(block.frame_start, 0.0, clip=False)[0]
            x1 = view.view_to_region(block.frame_end, 0.0, clip=False)[0]
            if x1 < 0 or x0 > region.width:
                continue
            x0 = max(x0, 0.0)
            x1 = min(x1, float(region.width))
            y0, y1 = row_y(height, block.row)
            verts += [(x0, y0), (x1, y0), (x1, y1), (x0, y0), (x1, y1), (x0, y1)]
            colors += [kind_color(block.step_kind)] * 6
            if block.label and x1 - x0 > 24:
                labels.append((x0 + LABEL_PAD, y0 + 5, block.label, x1 - x0 - 2 * LABEL_PAD))
        shader = gpu.shader.from_builtin("SMOOTH_COLOR")
        gpu.state.blend_set("ALPHA")
        if verts:
            batch_for_shader(shader, "TRIS", {"pos": verts, "color": colors}).draw(shader)
        if ticks and blocks:
            bottom = row_y(height, max(b.row for b in blocks))[0]
            lines: list[tuple[float, float]] = []
            line_colors: list[tuple[float, float, float, float]] = []
            for frame in ticks:
                x = view.view_to_region(frame, 0.0, clip=False)[0]
                if 0 <= x <= region.width:
                    lines += [(x, bottom), (x, height - TOP_OFFSET)]
                    line_colors += [TICK_COLOR, TICK_COLOR]
            if lines:
                batch_for_shader(shader, "LINES", {"pos": lines, "color": line_colors}).draw(shader)
        gpu.state.blend_set("NONE")
        font = 0
        blf.size(font, LABEL_SIZE)
        blf.color(font, 1.0, 1.0, 1.0, 1.0)
        for x, y, text, width in labels:
            blf.enable(font, blf.CLIPPING)
            blf.clipping(font, x, y - 4, x + width, y + 14)
            blf.position(font, x, y, 0)
            blf.draw(font, text)
            blf.disable(font, blf.CLIPPING)
    except Exception:
        log.exception("feedback lanes draw failed")


def register_extra() -> None:
    """Install the draw handler (replacing an earlier one)."""
    unregister_extra()
    bpy.app.driver_namespace[_NAMESPACE_KEY] = bpy.types.SpaceDopeSheetEditor.draw_handler_add(
        draw_lanes, (), "WINDOW", "POST_PIXEL"
    )


def unregister_extra() -> None:
    """Remove the draw handler (safe when none is installed)."""
    handle = bpy.app.driver_namespace.pop(_NAMESPACE_KEY, None)
    if handle is not None:
        try:
            bpy.types.SpaceDopeSheetEditor.draw_handler_remove(handle, "WINDOW")
        except Exception:
            log.exception("removing the feedback lanes draw handler failed")


BPY_CLASSES: tuple[type, ...] = ()
