"""AnnoLibraryEntryItem: one row of the library browser (a folder or a library entry), see library_ui_properties."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, StringProperty

REGISTER_PRIORITY = 0


class AnnoLibraryEntryItem(bpy.types.PropertyGroup):
    """A folder or library entry shown in the browser list (filled by ``refresh_results``)."""

    data_path: StringProperty(name="Data Path")  # type: ignore[valid-type]
    name: StringProperty(name="Name")  # type: ignore[valid-type]
    is_folder: BoolProperty(name="Folder", default=False)  # type: ignore[valid-type]
    status: StringProperty(name="Status")  # type: ignore[valid-type]
    tags: StringProperty(name="Tags")  # type: ignore[valid-type]
    preview_path: StringProperty(name="Preview Path")  # type: ignore[valid-type]


BPY_CLASSES = (AnnoLibraryEntryItem,)
