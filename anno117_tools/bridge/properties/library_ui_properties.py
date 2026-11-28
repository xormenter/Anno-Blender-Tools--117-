"""Scene.anno_library: state of the library browser (search text, current folder, result rows).

EXCEPTION to "T10 owns properties" (same pattern as T36 ``overlay_settings``): this PropertyGroup is registered here
and attached to the scene in ``register_extra`` (removed in ``unregister_extra``). The result rows are a plain
collection refilled by ``refresh_results`` from the library index (``<cache_dir>/library_index.sqlite``); the index
connection is kept for the session in ``bpy.app.driver_namespace`` (main thread only), like ``panel_services``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import bpy
from bpy.props import CollectionProperty, IntProperty, StringProperty

from ...core.domain.data_path import DataPath
from ...core.library.library_index import LibraryEntry, LibraryIndex
from ..services.settings_provider import get_settings
from .library_entry_item import AnnoLibraryEntryItem

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 5
RESULT_LIMIT = 200
SESSION_KEY = "anno117_library_index"
INDEX_FILE_NAME = "library_index.sqlite"


@dataclass(frozen=True, slots=True)
class LibraryRow:
    """One browser row as computed from the index (plain data, testable without Blender state)."""

    data_path: str
    name: str
    is_folder: bool
    status: str
    tags: str
    preview_path: str


def _entry_row(entry: LibraryEntry) -> LibraryRow:
    return LibraryRow(
        data_path=entry.data_path.text,
        name=entry.data_path.name,
        is_folder=False,
        status=entry.status.value,
        tags="/".join(entry.tags),
        preview_path=entry.preview_path,
    )


def library_query(index: LibraryIndex, search_text: str, folder_text: str) -> tuple[LibraryRow, ...]:
    """Rows for the browser: search matches when ``search_text`` is set, else the folder's subfolders and entries."""
    text = search_text.strip()
    if text:
        return tuple(_entry_row(e) for e in index.search(text, limit=RESULT_LIMIT))
    folder = DataPath.of(folder_text)
    subfolders, entries = index.folder_children(folder)
    prefix = folder.text.rstrip("/")
    rows = [
        LibraryRow(
            data_path=f"{prefix}/{name}".lstrip("/"), name=name, is_folder=True, status="", tags="", preview_path=""
        )
        for name in subfolders
    ]
    rows.extend(_entry_row(e) for e in entries)
    return tuple(rows[:RESULT_LIMIT])


def session_index(context: Any) -> LibraryIndex | None:
    """The library index of the current cache dir, kept open for the session; None when it does not exist yet."""
    try:
        path = get_settings(context).cache_dir / INDEX_FILE_NAME
        namespace = bpy.app.driver_namespace
        cached = namespace.get(SESSION_KEY)
        if isinstance(cached, tuple) and len(cached) == 2 and cached[0] == str(path):
            index = cached[1]
            if isinstance(index, LibraryIndex):
                return index
        if not path.is_file():
            return None
        close_session_index()
        index = LibraryIndex(path)
        namespace[SESSION_KEY] = (str(path), index)
        return index
    except Exception:
        log.exception("cannot open the library index")
        return None


def close_session_index() -> None:
    """Close and forget the session's library index (safe when none is open)."""
    namespace = bpy.app.driver_namespace
    cached = namespace.pop(SESSION_KEY, None)
    if isinstance(cached, tuple) and len(cached) == 2 and isinstance(cached[1], LibraryIndex):
        try:
            cached[1].close()
        except Exception:
            log.exception("closing the library index failed")


def refresh_results(context: Any) -> None:
    """Refill ``scene.anno_library.results`` from the index for the current search / folder."""
    props = getattr(getattr(context, "scene", None), "anno_library", None)
    if props is None:
        return
    props.results.clear()
    index = session_index(context)
    if index is None:
        props.message = "Library index not set up yet (run Set up in the project panel)"
        return
    try:
        rows = library_query(index, props.search_text, props.folder)
    except Exception:
        log.exception("library query failed")
        props.message = "Library search failed, see the log"
        return
    for row in rows:
        item: AnnoLibraryEntryItem = props.results.add()
        item.data_path = row.data_path
        item.name = row.name
        item.is_folder = row.is_folder
        item.status = row.status
        item.tags = row.tags
        item.preview_path = row.preview_path
    props.active_index = 0
    props.message = "" if rows else "Nothing found"


def _on_query_changed(self: AnnoLibraryUIProperties, context: Any) -> None:
    refresh_results(context)


class AnnoLibraryUIProperties(bpy.types.PropertyGroup):
    """Library browser state: search, current folder, rows, selected row, message line."""

    search_text: StringProperty(name="Search", update=_on_query_changed)  # type: ignore[valid-type]
    folder: StringProperty(name="Folder", update=_on_query_changed)  # type: ignore[valid-type]
    results: CollectionProperty(type=AnnoLibraryEntryItem)  # type: ignore[valid-type]
    active_index: IntProperty(name="Active Row", default=0, min=0)  # type: ignore[valid-type]
    message: StringProperty(name="Message")  # type: ignore[valid-type]


BPY_CLASSES = (AnnoLibraryUIProperties,)


def register_extra() -> None:
    """Attach ``Scene.anno_library``."""
    bpy.types.Scene.anno_library = bpy.props.PointerProperty(type=AnnoLibraryUIProperties)  # type: ignore[attr-defined]


def unregister_extra() -> None:
    """Remove ``Scene.anno_library`` and close the session index (safe when missing)."""
    close_session_index()
    if hasattr(bpy.types.Scene, "anno_library"):
        del bpy.types.Scene.anno_library
