"""ANNO_PT_library: search, folder tree, selected entry details and the library actions (PLAN 04 §7).

The preview collection is owned by this module: created in ``register_extra`` and removed in ``unregister_extra``.
It is only a UI cache of preview images and holds no addon data (same kind of exception as ``overlay_settings``).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import bpy
import bpy.utils.previews  # submodule is not loaded by ``import bpy``

from ...bridge.error_log import report_error
from ...bridge.library.active_builds import build_progress, library_workers
from .panel_helpers import draw_operator

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50
_PREVIEWS: Any = None  # bpy.utils.previews collection, owned by this module


def _preview_icon(item: Any) -> int:
    """Icon id of the entry's preview image (0 when there is none or it cannot be loaded)."""
    if _PREVIEWS is None:
        return 0
    key = str(item.data_path)
    existing = _PREVIEWS.get(key)
    if existing is not None:
        return int(existing.icon_id)
    preview_path = str(item.preview_path)
    if not preview_path or not Path(preview_path).is_file():
        return 0
    try:
        return int(_PREVIEWS.load(key, preview_path, "IMAGE").icon_id)
    except Exception:
        log.exception("cannot load library preview %s", preview_path)
        return 0


def _draw_breadcrumbs(layout: Any, folder: str) -> None:
    row = layout.row(align=True)
    parts = [p for p in folder.split("/") if p]
    up = row.row(align=True)
    up.enabled = bool(parts)
    draw_operator(up, "anno.library_browse", text="", icon="SORT_DESC", folder="/".join(parts[:-1]))
    draw_operator(row, "anno.library_browse", text="Library", icon="HOME", folder="")
    for i, part in enumerate(parts):
        draw_operator(row, "anno.library_browse", text=part, folder="/".join(parts[: i + 1]))


def _draw_details(layout: Any, item: Any, context: Any = None) -> None:
    if bool(item.is_folder):
        draw_operator(layout, "anno.library_browse", text="Open folder", icon="FILE_FOLDER", folder=str(item.data_path))
        draw_operator(layout, "anno.library_build_folder", text="Build this folder", icon="FILE_REFRESH")
        return
    icon_id = _preview_icon(item)
    if icon_id:
        layout.template_icon(icon_value=icon_id, scale=6.0)
    layout.label(text=str(item.data_path))
    layout.label(text=f"Status: {item.status or 'unknown'}")
    if str(item.tags):
        layout.label(text=f"Tags: {item.tags}")
    row = layout.row(align=True)
    draw_operator(row, "anno.library_import", text="Import editable", icon="IMPORT")
    draw_operator(row, "anno.library_add_subfile", text="Add as sub-file", icon="ADD")


def _draw_build_progress(layout: Any) -> None:
    """``n/m built`` with a progress bar and Cancel while the library works in the background."""
    if not library_workers():
        return
    built, total, finished = build_progress()
    if total:
        layout.progress(factor=finished / total, text=f"{built}/{total} built")
    else:
        layout.label(text="Library build running (previews)", icon="SORTTIME")
    draw_operator(layout, "anno117.cancel_library_build", text="Cancel", icon="CANCEL")


class ANNO_PT_library(bpy.types.Panel):
    bl_idname = "ANNO_PT_library"
    bl_label = "Library"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Library"
    bl_order = 40

    def draw(self, context: Any) -> None:
        """Search field, folder breadcrumbs, result list, selected entry and the build actions."""
        layout = self.layout
        try:
            self._draw(context, layout)
        except Exception:
            report_error("library panel failed to draw", once=True, logger=log)
            layout.label(text="Library panel failed, see the log", icon="ERROR")

    def _draw(self, context: Any, layout: Any) -> None:
        props = getattr(context.scene, "anno_library", None)
        if props is None:
            layout.label(text="Library browser unavailable")
            return
        layout.prop(props, "search_text", text="", icon="VIEWZOOM")
        _draw_breadcrumbs(layout, str(props.folder))
        if str(props.message):
            layout.label(text=str(props.message), icon="INFO")
        if len(props.results) == 0:
            layout.label(text="Click Library above to browse")
        else:
            layout.template_list(
                "ANNO_UL_library_entries", "", props, "results", props, "active_index", rows=6, maxrows=10
            )
            active = int(props.active_index)
            if 0 <= active < len(props.results):
                _draw_details(layout, props.results[active], context)
        layout.separator()
        _draw_build_progress(layout)
        row = layout.row(align=True)
        draw_operator(row, "anno.library_build_folder", text="Build folder", icon="FILE_REFRESH")
        draw_operator(row, "anno.library_build_all", text="Build all", icon="WORLD")


BPY_CLASSES = (ANNO_PT_library,)


def register_extra() -> None:
    """Create the preview collection of this panel."""
    global _PREVIEWS
    unregister_extra()
    _PREVIEWS = bpy.utils.previews.new()


def unregister_extra() -> None:
    """Release the preview collection (safe when missing)."""
    global _PREVIEWS
    if _PREVIEWS is not None:
        bpy.utils.previews.remove(_PREVIEWS)
        _PREVIEWS = None
