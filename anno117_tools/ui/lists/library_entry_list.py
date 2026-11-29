"""UIList of the library browser rows: folder or entry, name, tags and build status."""

from __future__ import annotations

from typing import Any

import bpy

REGISTER_PRIORITY = 50
STATUS_ICONS: dict[str, str] = {
    "NOT_BUILT": "TIME",
    "BUILT": "CHECKMARK",
    "STALE": "ERROR",
    "FAILED": "CANCEL",
}


def status_icon(status: str) -> str:
    """Blender icon for a library build status name."""
    return STATUS_ICONS.get(status, "BLANK1")


class ANNO_UL_library_entries(bpy.types.UIList):
    bl_idname = "ANNO_UL_library_entries"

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
        """Draw ``<icon> name  tags  <status icon>``; folders show a folder icon."""
        if bool(item.is_folder):
            # Blender UILists cannot detect double clicks; a flat button makes one click open the folder.
            op = layout.operator("anno.library_browse", text=str(item.name), icon="FILE_FOLDER", emboss=False)
            op.folder = str(item.data_path)
            return
        row = layout.row(align=True)
        row.label(text=str(item.name), icon="FILE_BLEND")
        row.label(text=str(item.tags))
        row.label(text="", icon=status_icon(str(item.status)))


BPY_CLASSES = (ANNO_UL_library_entries,)
