"""Game-grid overlay (0.5 m) around an IFO_POLYGON that is in Edit Mode.

The grid lives in the asset's local space (the game grid), is drawn in the Blender XY plane at the polygon's
height and is rebuilt only when the object, its mode or its mesh changed (dirty flag set by a depsgraph handler).
All state sits on a ``BlockerGridOverlay`` instance; the instance is found again through the handler function's
``anno_overlay`` attribute, so there is no module state.
"""

from __future__ import annotations

import logging
import math
from typing import Any

import bpy
from bpy.app.handlers import persistent
from mathutils import Matrix

from ...bridge import kinds
from .overlay_settings import overlay_enabled

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
GRID_STEP = 0.5
GRID_PADDING = 2.0
MAX_LINES_PER_AXIS = 400
GRID_COLOR = (0.9, 0.3, 0.3, 0.35)
_LINE_WIDTH = 1.0


def grid_lines(
    bounds: tuple[float, float, float, float], z: float, step: float = GRID_STEP, padding: float = GRID_PADDING
) -> list[tuple[float, float, float]]:
    """Line-segment end points (pairs) of a grid covering ``bounds`` (min_x, min_y, max_x, max_y) plus padding.

    Lines lie on multiples of ``step``; each axis is capped at ``MAX_LINES_PER_AXIS`` lines (larger step).
    """
    min_x, min_y, max_x, max_y = bounds
    x0 = math.floor((min_x - padding) / step) * step
    x1 = math.ceil((max_x + padding) / step) * step
    y0 = math.floor((min_y - padding) / step) * step
    y1 = math.ceil((max_y + padding) / step) * step
    longest = max(x1 - x0, y1 - y0)
    if longest / step > MAX_LINES_PER_AXIS:
        step = math.ceil(longest / MAX_LINES_PER_AXIS / GRID_STEP) * GRID_STEP
        x0, x1 = math.floor(x0 / step) * step, math.ceil(x1 / step) * step
        y0, y1 = math.floor(y0 / step) * step, math.ceil(y1 / step) * step
    points: list[tuple[float, float, float]] = []
    x = x0
    while x <= x1 + 1e-9:
        points += [(x, y0, z), (x, y1, z)]
        x += step
    y = y0
    while y <= y1 + 1e-9:
        points += [(x0, y, z), (x1, y, z)]
        y += step
    return points


def polygon_in_edit_mode(obj: Any) -> bool:
    """True when ``obj`` is an IFO_POLYGON mesh in Edit Mode."""
    try:
        return obj is not None and obj.mode == "EDIT" and obj.type == "MESH" and obj.anno.kind == kinds.IFO_POLYGON
    except Exception:
        log.exception("blocker grid mode check failed")
        return False


def _root_of(obj: Any) -> Any:
    current = obj.parent
    while current is not None:
        if current.anno.kind == kinds.ASSET:
            return current
        current = current.parent
    return None


def local_lines_for(obj: Any) -> list[tuple[float, float, float]]:
    """World-space grid points for the polygon in Edit Mode (grid aligned to the asset root, else the object)."""
    import bmesh

    root = _root_of(obj)
    root_inverse = root.matrix_world.inverted() if root is not None else Matrix.Identity(4)
    to_local = root_inverse @ obj.matrix_world
    bm = bmesh.from_edit_mesh(obj.data)
    coords = [to_local @ v.co for v in bm.verts]
    if not coords:
        return []
    xs = [c.x for c in coords]
    ys = [c.y for c in coords]
    z = sum(c.z for c in coords) / len(coords)
    lines = grid_lines((min(xs), min(ys), max(xs), max(ys)), z)
    to_world = root.matrix_world if root is not None else Matrix.Identity(4)
    out = []
    for p in lines:
        w = to_world @ Matrix.Translation(p).translation
        out.append((w.x, w.y, w.z))
    return out


class BlockerGridOverlay:
    """Owns the draw handle, the cached batch and the dirty flag."""

    def __init__(self) -> None:
        self.dirty = True
        self.handle: Any = None
        self.shader: Any = None
        self.batch: Any = None
        self.key: tuple[str, str] | None = None

    def mark_dirty(self) -> None:
        """Rebuild the batch on the next draw."""
        self.dirty = True

    def build_batch(self, points: list[tuple[float, float, float]]) -> Any:
        """Build (and keep) the line batch for ``points``; needs a GPU context."""
        import gpu
        from gpu_extras.batch import batch_for_shader

        if self.shader is None:
            self.shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
        self.batch = batch_for_shader(self.shader, "LINES", {"pos": points}) if points else None
        self.dirty = False
        return self.batch

    def draw(self) -> None:
        """Draw callback (POST_VIEW). Never raises."""
        try:
            context = bpy.context
            obj = context.active_object
            if not polygon_in_edit_mode(obj) or not overlay_enabled(context.scene, "show_blocker_grid"):
                self.key = None
                return
            key = (obj.name, obj.mode)
            if self.dirty or key != self.key:
                self.key = key
                self.build_batch(local_lines_for(obj))
            if self.batch is None:
                return
            import gpu

            gpu.state.blend_set("ALPHA")
            self.shader.bind()
            self.shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
            self.shader.uniform_float("lineWidth", _LINE_WIDTH)
            self.shader.uniform_float("color", GRID_COLOR)
            self.batch.draw(self.shader)
            gpu.state.blend_set("NONE")
        except Exception:
            log.exception("blocker grid draw failed")

    def install(self) -> Any:
        """Add the draw handler and the depsgraph handler; returns the depsgraph handler function."""
        self.handle = bpy.types.SpaceView3D.draw_handler_add(self.draw, (), "WINDOW", "POST_VIEW")

        @persistent
        def on_depsgraph(scene: Any, depsgraph: Any) -> None:
            try:
                if polygon_in_edit_mode(bpy.context.active_object):
                    self.mark_dirty()
            except Exception:
                log.exception("blocker grid depsgraph handler failed")

        on_depsgraph.anno_overlay = self  # type: ignore[attr-defined]
        bpy.app.handlers.depsgraph_update_post.append(on_depsgraph)
        return on_depsgraph

    def uninstall(self) -> None:
        """Remove the draw handler (the depsgraph handler is removed by ``remove_installed``)."""
        if self.handle is not None:
            try:
                bpy.types.SpaceView3D.draw_handler_remove(self.handle, "WINDOW")
            except Exception:
                log.exception("removing the blocker grid draw handler failed")
            self.handle = None


def installed_overlays() -> list[tuple[Any, BlockerGridOverlay]]:
    """(handler function, overlay) pairs currently in the depsgraph handler list."""
    found = []
    for handler in bpy.app.handlers.depsgraph_update_post:
        overlay = getattr(handler, "anno_overlay", None)
        if isinstance(overlay, BlockerGridOverlay):
            found.append((handler, overlay))
    return found


def remove_installed() -> None:
    """Uninstall every installed overlay (idempotent)."""
    for handler, overlay in installed_overlays():
        overlay.uninstall()
        bpy.app.handlers.depsgraph_update_post.remove(handler)


def register_extra() -> None:
    """Install exactly one overlay (a second call replaces the first)."""
    remove_installed()
    BlockerGridOverlay().install()


def unregister_extra() -> None:
    """Remove the overlay and its handlers."""
    remove_installed()


BPY_CLASSES: tuple[type, ...] = ()
