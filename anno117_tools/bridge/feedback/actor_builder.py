"""Build and clear the ``Feedback Preview`` collection of an asset (16 §3.5, §4.2).

Each actor gets its own armature object and mesh objects that share the Armature / Mesh / Material datablocks of the
unit library collection (objects are copied, data is not). Without a unit (no game folder, unknown cfg) an arrow
empty stands in. The actors are not children of the asset, so the export never sees them.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import bpy

from ...core.domain.data_path import DataPath
from ...core.feedback.sim_result import SimResult
from .. import kinds

log = logging.getLogger(__name__)

COLLECTION = "Feedback Preview"
SIGNATURE_KEY = "anno_feedback_signature"
OWNER_KEY = "anno_feedback_owner"
SOURCE_KEY = "anno_feedback_src"
_LINKER_KEY = "anno117_feedback_linker"


def collection_name(root: Any) -> str:
    return f"{COLLECTION} ({root.name})"


def signature(result: SimResult) -> str:
    return repr(tuple((t.config_key, t.actor, t.guid, t.unit_cfg) for t in result.timelines))


def collection_of(root: Any) -> Any:
    return bpy.data.collections.get(collection_name(root))


def _linker(context: Any) -> Any:
    namespace = bpy.app.driver_namespace
    linker = namespace.get(_LINKER_KEY)
    if linker is None:
        from ..library.library_linker import LibraryLinker, open_library
        from ..services.settings_provider import get_settings

        settings = get_settings(context)
        index, service = open_library(settings)
        linker = LibraryLinker(settings, index, service)
        namespace[_LINKER_KEY] = linker
    return linker


def unit_collection(context: Any, unit_cfg: str) -> Any:
    if not unit_cfg:
        return None
    try:
        linker = _linker(context)
        path = DataPath.of(unit_cfg)
        if linker.index is not None and linker.index.get(path) is None:
            from ..services.project_service import ProjectService

            linker.index.index_closure(ProjectService(context).file_system(), [path])  # units aren't indexed yet
        return linker.instance_collection(path)
    except Exception:
        log.exception("unit library of %s unavailable, using an arrow", unit_cfg)
        return None


def _arrow(name: str, collection: Any) -> dict[str, Any]:
    holder = bpy.data.objects.new(name, None)
    holder.empty_display_type = "ARROWS"
    holder.empty_display_size = 1.0
    collection.objects.link(holder)
    return {"holder": holder, "parts": [holder], "src": {}}


def _unit_matrix(obj: Any) -> Any:
    """``obj``'s transform relative to its unit asset, composed from the parent chain: a linked collection that is not
    in the scene is never evaluated, so its ``matrix_world`` is stale."""
    matrix = obj.matrix_basis.copy()
    while obj.parent is not None and str(obj.parent.anno.kind) != kinds.ASSET:
        matrix = obj.parent.matrix_basis @ obj.matrix_parent_inverse @ matrix
        obj = obj.parent
    if obj.parent is not None:
        matrix = obj.matrix_parent_inverse @ matrix
    return matrix


def _copy_unit(name: str, unit: Any, collection: Any) -> dict[str, Any] | None:
    sources = [o for o in unit.all_objects if o.type in ("ARMATURE", "MESH")]
    if not sources:
        return None
    copies: dict[Any, Any] = {}
    for src in sources:
        copy = src.copy()  # shares the data
        copy.name = f"{name} {src.name}"
        copy[SOURCE_KEY] = src.name
        collection.objects.link(copy)
        copies[src] = copy
    # The driver moves and turns only this empty; the unit's objects keep their cfg transform below it (a unit model
    # is usually turned inside its cfg, e.g. +90 degrees about Z, and that turn decides where the unit looks).
    holder = bpy.data.objects.new(name, None)
    holder.empty_display_type = "PLAIN_AXES"
    holder.empty_display_size = 0.1
    collection.objects.link(holder)
    for src, copy in copies.items():
        if src.parent in copies:
            copy.parent = copies[src.parent]
            copy.matrix_parent_inverse = src.matrix_parent_inverse.copy()
        else:
            copy.parent = holder
            copy.matrix_parent_inverse.identity()
            copy.matrix_basis = _unit_matrix(src)
        for modifier in getattr(copy, "modifiers", ()):
            if modifier.type == "ARMATURE" and modifier.object in copies:
                modifier.object = copies[modifier.object]
    parts = [*copies.values(), holder]
    return {"holder": holder, "parts": parts, "src": {s.name: c for s, c in copies.items()}}


def _mark(obj: Any, root: Any) -> None:
    obj.anno.kind = kinds.FEEDBACK_ACTOR
    obj.hide_select = True
    obj[OWNER_KEY] = root.name


def _layer_collection(layer: Any, name: str) -> Any:
    if layer.name == name:
        return layer
    for child in layer.children:
        found = _layer_collection(child, name)
        if found is not None:
            return found
    return None


def set_excluded(root: Any, excluded: bool) -> None:
    """Exclude the collection from the view layers of the scene (the preview is not evaluated while hidden)."""
    collection = collection_of(root)
    if collection is None:
        return
    for scene in bpy.data.scenes:
        for layer in scene.view_layers:
            found = _layer_collection(layer.layer_collection, collection.name)
            if found is not None and found.exclude != excluded:
                found.exclude = excluded


def clear(root: Any) -> None:
    """Remove the actor objects and the collection of ``root``."""
    collection = collection_of(root)
    if collection is None:
        return
    # one batch: removing objects one by one is quadratic in Blender (20 s for ~1000 actor objects)
    bpy.data.batch_remove([*collection.objects, collection])


def build(
    context: Any, root: Any, result: SimResult, units_ready: Callable[[], None] | None = None
) -> dict[tuple[int, int], dict[str, Any]]:
    """Create the actor objects for ``result``; returns {(config_key, actor): {holder, parts, src}}.

    The caller first tries ``find`` (an up-to-date collection with the same signature is kept). Units whose library
    entry isn't built yet become arrows; their build is started and ``units_ready`` runs once it has finished.
    """
    clear(root)
    collection = bpy.data.collections.new(collection_name(root))
    collection[OWNER_KEY] = root.name
    collection[SIGNATURE_KEY] = signature(result)
    parents = root.users_collection
    (parents[0] if parents else context.scene.collection).children.link(collection)
    actors: dict[tuple[int, int], dict[str, Any]] = {}
    for timeline in result.timelines:
        name = f"Actor {timeline.config_key}.{timeline.actor}"
        unit = unit_collection(context, timeline.unit_cfg)
        made = _copy_unit(name, unit, collection) if unit is not None else None
        if made is None:
            made = _arrow(name, collection)
        for obj in made["parts"]:
            _mark(obj, root)
        actors[(timeline.config_key, timeline.actor)] = made
    _build_missing_units(context, collection, units_ready)
    try:
        stale = collection.get(SIGNATURE_KEY) is None
    except ReferenceError:  # units_ready already rebuilt the actors (and removed this collection)
        stale = True
    if units_ready is not None and stale:
        # the build finished synchronously (no window): use the units now
        return find(root, result) or build(context, root, result)
    return actors


def _build_missing_units(context: Any, collection: Any, units_ready: Callable[[], None] | None) -> None:
    """Start the library build of the units that are arrows now; when done, mark the actors stale and notify."""

    def done() -> None:
        try:
            if collection.get(SIGNATURE_KEY) is not None:
                del collection[SIGNATURE_KEY]  # the next apply rebuilds the actors with the built units
        except ReferenceError:
            return
        if units_ready is not None:
            units_ready()

    try:
        if _linker(context).start_queued_builds(context, done):
            log.info("building the unit library for the feedback preview")
    except Exception:
        log.exception("unit library build could not start, actors stay arrows")


def find(root: Any, result: SimResult) -> dict[tuple[int, int], dict[str, Any]] | None:
    """The actors of an up-to-date collection (same signature), rebuilt from its objects; None when stale."""
    collection = collection_of(root)
    if collection is None or collection.get(SIGNATURE_KEY) != signature(result):
        return None
    by_actor: dict[str, list[Any]] = {}
    for obj in collection.objects:  # "Actor 12.3" (holder / arrow) or "Actor 12.3 <source name>"
        head = obj.name.split(" ", 2)
        if len(head) >= 2:
            by_actor.setdefault(" ".join(head[:2]), []).append(obj)
    actors: dict[tuple[int, int], dict[str, Any]] = {}
    for timeline in result.timelines:
        parts = by_actor.get(f"Actor {timeline.config_key}.{timeline.actor}", [])
        if not parts:
            return None
        holder = next((o for o in parts if o.parent is None or o.parent not in parts), parts[0])
        actors[(timeline.config_key, timeline.actor)] = {
            "holder": holder,
            "parts": parts,
            "src": {str(o.get(SOURCE_KEY)): o for o in parts if o.get(SOURCE_KEY)},
        }
    return actors
