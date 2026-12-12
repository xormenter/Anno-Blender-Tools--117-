"""Build and clear the ``Feedback Preview`` collection of an asset (16 §3.5, §4.2).

Each actor gets its own armature object and mesh objects that share the Armature / Mesh / Material datablocks of the
unit library collection (objects are copied, data is not). Without a unit (no game folder, unknown cfg) an arrow
empty stands in. The actors are not children of the asset, so the export never sees them.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Callable
from typing import Any

import bpy

from ...core.domain.data_path import DataPath
from ...core.feedback.sim_result import SimResult
from .. import kinds
from ..error_log import report_error
from ..session_state import get_session
from .object_uid import ensure_uid, get_uid

log = logging.getLogger(__name__)

COLLECTION = "Feedback Preview"
SIGNATURE_KEY = "anno_feedback_signature"
OWNER_KEY = "anno_feedback_owner"
SOURCE_KEY = "anno_feedback_src"
VIS_KEY = "anno_feedback_vis"  # Conditions of the VISIBILITY transformers above a part (a tool shown by a state)
SCALE_KEY = "anno_feedback_scale"  # the part's own scale, restored when its state shows it
ACTOR_KEY = "anno_feedback_actor"  # "config.actor": object names get truncated or suffixed (.001), so find() uses this
LOD_LEVELS = {"HIGH": 0, "MEDIUM": 1, "LOW": 99}  # LOW: the lowest LOD the model has


def collection_name(root: Any) -> str:
    return f"{COLLECTION} ({root.name})"


Masks = dict[tuple[int, int], frozenset[int]]  # (config, actor) -> the condition masks its segments use


def signature(
    result: SimResult, lod: str = "HIGH", props: bool = True, masks: Masks | None = None, frozen: bool = False
) -> str:
    """Which actors were built and how: the masks decide which state-toggled parts were kept; ``frozen`` actors have
    their skinned meshes baked into one pose (no Armature modifier left), so they can't be reused animated."""
    found = masks or {}
    return repr(
        (
            lod,
            props,
            frozen,
            tuple(
                (t.config_key, t.actor, t.guid, t.unit_cfg, tuple(sorted(found.get((t.config_key, t.actor), ()))))
                for t in result.timelines
            ),
        )
    )


def collection_of(root: Any) -> Any:
    """The preview collection owned by ``root``, found by uid so that a renamed asset keeps it."""
    uid = get_uid(root)
    named = bpy.data.collections.get(collection_name(root))
    if named is not None and named.get(OWNER_KEY) in (uid or None, root.name):
        return named
    if not uid:
        return None
    return next((c for c in bpy.data.collections if c.get(OWNER_KEY) == uid), None)


def _linker(context: Any) -> Any:
    session = get_session()
    linker = session.unit_linker
    if linker is None:
        from ..library.library_linker import LibraryLinker, open_library
        from ..services.settings_provider import get_settings

        settings = get_settings(context)
        index, service = open_library(settings)
        linker = LibraryLinker(settings, index, service)
        session.unit_linker = linker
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
        report_error(f"unit library of {unit_cfg} unavailable, using an arrow", logger=log)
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


def visibility_conditions(obj: Any) -> list[int]:
    """The non-zero Conditions of every VISIBILITY_TRANSFORM on ``obj`` and its parents up to the unit asset. The part
    shows when each of them shares a bit with the active state (``condition_state.visible``)."""
    from ..mapping.condition_state import VISIBILITY, conditions_of, transformer_subs

    found: list[int] = []
    seen = 0
    while obj is not None and seen < 256 and str(obj.anno.kind) != kinds.ASSET:
        data = obj.anno.element
        if data.spec:
            found += [conditions_of(s) for s in transformer_subs(data) if s.spec == VISIBILITY]
        obj = obj.parent
        seen += 1
    return [c for c in found if c != 0]


def shown_in(conditions: Any, active: int) -> bool:
    return all(int(c) & active for c in conditions)


def _lod_items(src: Any) -> Any:
    """The LOD list of a model: a skinned model keeps it on its armature, the mesh object is its child."""
    if len(src.anno.model.lods):
        return src.anno.model.lods
    parent = src.parent
    return parent.anno.model.lods if parent is not None and parent.type == "ARMATURE" else ()


def _lod_mesh(context: Any, src: Any, lod: int) -> Any:
    """The mesh of LOD ``min(lod, lowest)`` of ``src``, loaded once per rdm; None keeps the unit's own mesh."""
    items = sorted((i for i in _lod_items(src) if i.data_path), key=lambda i: int(i.lod))
    usable = [i for i in items if int(i.lod) <= lod]
    if not usable or int(usable[-1].lod) == 0:
        return None
    item = usable[-1]
    if item.mesh is not None:
        return item.mesh
    cache = get_session().lod_meshes
    groups = tuple(g.name for g in src.vertex_groups)
    key = (str(item.data_path), groups)
    mesh = cache.get(key)
    try:
        if mesh is not None and mesh.name:
            return mesh
    except ReferenceError:
        pass
    from ..mapping.build_context import BuildContext
    from ..mapping.model_mesh_flow import get_rdm_mesh
    from ..services.project_service import ProjectService

    project = ProjectService(context)
    ctx = BuildContext(
        registry=project.registry(),
        mappers=project.mappers(),
        fs=project.file_system(),
        settings=project.settings,
        collection=context.scene.collection,
    )
    path = DataPath.of(key[0])
    mesh = get_rdm_mesh(path, key[0], ctx)
    if mesh is not None and groups:
        _skin(mesh, path, ctx, groups)
    cache[key] = mesh
    return mesh


def _skin(mesh: Any, path: Any, ctx: Any, groups: tuple[str, ...]) -> None:
    """Write the rdm's joint weights into ``mesh``, with group indices in the order of the unit mesh's vertex groups:
    the copy keeps those groups, the Armature modifier deforms by them (a bare rdm mesh has no weights at all)."""
    from ..mapping.model_mesh_flow import _joint_names, read_content
    from ..mesh.mesh_builder import assign_vertex_groups

    content = read_content(path, ctx)
    rdm = content.meshes[0]
    if rdm.skeleton_index is None or rdm.arrays.joint_indices is None:
        return
    tmp = bpy.data.objects.new("_lod_skin", mesh)
    try:
        for name in groups:
            tmp.vertex_groups.new(name=name)
        assign_vertex_groups(tmp, rdm.arrays, _joint_names(content))
    finally:
        bpy.data.objects.remove(tmp)


def use_mesh(copy: Any, mesh: Any) -> None:
    """Swap the copy's mesh, keeping its materials (object-linked: the LOD mesh has none of its own)."""
    keep = [slot.material for slot in copy.material_slots]
    copy.data = mesh
    while len(mesh.materials) < len(keep):
        mesh.materials.append(None)
    for slot, material in zip(copy.material_slots, keep, strict=False):
        slot.link = "OBJECT"
        slot.material = material


def _wanted(src: Any, props: bool, masks: frozenset[int] | None) -> bool:
    """Whether the actor needs a copy of ``src``. Each copied part costs every frame (a prop on a hand bone is
    re-evaluated with its armature: the forum's ~4000 props took more than half of the frame), so props are left out
    when switched off, and so is every part that no state of this actor's segments ever shows."""
    is_prop = src.type not in ("ARMATURE", "MESH")
    if is_prop and not props:
        return False
    if masks is None or src.type == "ARMATURE":  # an armature deforms the meshes even while its own state hides it
        return True
    conditions = visibility_conditions(src)
    return not conditions or any(shown_in(conditions, m) for m in masks)


def _copy_unit(
    name: str,
    unit: Any,
    collection: Any,
    context: Any = None,
    lod: int = 0,
    props: bool = True,
    masks: frozenset[int] | None = None,
) -> dict[str, Any] | None:
    # Props from their own file (tools, baskets) are empties instancing a library collection, held by a hand bone.
    # A particle's playback mesh (``<emitter>.fx``) is left out: its emitter Empty is not copied, so the copy would
    # lose the emitter transform and play on its own clock instead of the unit's sequence.
    from ..particles.particle_preview import is_preview

    candidates = [
        o
        for o in unit.all_objects
        if (o.type in ("ARMATURE", "MESH") and not is_preview(o))
        or (o.instance_type == "COLLECTION" and o.instance_collection is not None)
    ]
    if not any(o.type in ("ARMATURE", "MESH") for o in candidates):
        return None
    sources = [o for o in candidates if _wanted(o, props, masks)]
    if not any(o.type in ("ARMATURE", "MESH") for o in sources):
        return None
    copies: dict[Any, Any] = {}
    for src in sources:
        copy = src.copy()  # shares the data
        copy.name = f"{name} {src.name}"
        copy[SOURCE_KEY] = src.name
        collection.objects.link(copy)
        copies[src] = copy
        if src.type == "MESH" and context is not None and lod > 0:
            try:
                mesh = _lod_mesh(context, src, lod)
                if mesh is not None:
                    use_mesh(copy, mesh)
            except Exception:
                log.exception("LOD %d of %s unavailable, keeping LOD 0", lod, src.name)
    # the game rolls a palette column per unit: one shared material, the column comes from the object property
    from ..materials.preview_node_group_factory import DYE_ATTRIBUTE

    column = random.Random(name).randrange(64)
    for copy in copies.values():
        copy[DYE_ATTRIBUTE] = column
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
    # A tool held only in some states: the driver scales it to 0 in the others (hide_viewport would make Blender
    # rebuild the depsgraph on every switch). A child inherits its parent's scale, so only the topmost part toggles.
    for src, copy in copies.items():
        conditions = visibility_conditions(src)
        if conditions and not (src.parent in copies and visibility_conditions(src.parent) == conditions):
            copy[VIS_KEY] = conditions
            copy[SCALE_KEY] = tuple(copy.scale)
            copy.scale = (0.0, 0.0, 0.0)
    parts = [*copies.values(), holder]
    return {"holder": holder, "parts": parts, "src": {s.name: c for s, c in copies.items()}}


def _actor_id(config_key: int, actor: int) -> str:
    return f"{config_key}.{actor}"


def _mark(obj: Any, root: Any, actor_id: str) -> None:
    obj.anno.kind = kinds.FEEDBACK_ACTOR
    obj.hide_select = True
    obj[OWNER_KEY] = ensure_uid(root)
    obj[ACTOR_KEY] = actor_id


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


BAKED_KEY = "anno_feedback_baked"  # marks the meshes the driver baked, so clear() can drop them


def clear(root: Any) -> None:
    """Remove the actor objects and the collection of ``root``."""
    collection = collection_of(root)
    if collection is None:
        return
    baked = {o.data for o in collection.objects if o.type == "MESH" and o.data is not None and o.data.get(BAKED_KEY)}
    # one batch: removing objects one by one is quadratic in Blender (20 s for ~1000 actor objects)
    bpy.data.batch_remove([*collection.objects, collection])
    orphans = [m for m in baked if m.users == 0]  # the baked meshes this add-on made for the removed actors
    if orphans:
        bpy.data.batch_remove(orphans)


def build(
    context: Any,
    root: Any,
    result: SimResult,
    units_ready: Callable[[], None] | None = None,
    lod: str = "HIGH",
    props: bool = True,
    masks: Masks | None = None,
    frozen: bool = False,
) -> dict[tuple[int, int], dict[str, Any]]:
    """Create the actor objects for ``result``; returns {(config_key, actor): {holder, parts, src}}.

    The caller first tries ``find`` (an up-to-date collection with the same signature is kept). Units whose library
    entry isn't built yet become arrows; their build is started and ``units_ready`` runs once it has finished.
    """
    clear(root)
    collection = bpy.data.collections.new(collection_name(root))
    collection[OWNER_KEY] = ensure_uid(root)
    collection[SIGNATURE_KEY] = signature(result, lod, props, masks, frozen)
    parents = root.users_collection
    (parents[0] if parents else context.scene.collection).children.link(collection)
    actors: dict[tuple[int, int], dict[str, Any]] = {}
    for timeline in result.timelines:
        name = f"Actor {timeline.config_key}.{timeline.actor}"
        unit = unit_collection(context, timeline.unit_cfg)
        key = (timeline.config_key, timeline.actor)
        used = None if masks is None else masks.get(key, frozenset({0}))
        made = (
            _copy_unit(name, unit, collection, context, LOD_LEVELS.get(lod, 0), props, used)
            if unit is not None
            else None
        )
        if made is None:
            made = _arrow(name, collection)
        # paths are in the asset's space: parented to the root, the actors follow it when it is moved
        made["holder"].parent = root
        made["holder"].matrix_parent_inverse.identity()
        for obj in made["parts"]:
            _mark(obj, root, _actor_id(*key))
        actors[key] = made
    _build_missing_units(context, collection, units_ready)
    try:
        stale = collection.get(SIGNATURE_KEY) is None
    except ReferenceError:  # units_ready already rebuilt the actors (and removed this collection)
        stale = True
    if units_ready is not None and stale:
        # the build finished synchronously (no window): use the units now
        return find(root, result, lod, props, masks, frozen) or build(
            context, root, result, lod=lod, props=props, masks=masks, frozen=frozen
        )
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
        report_error("unit library build could not start, actors stay arrows", logger=log)


def find(
    root: Any,
    result: SimResult,
    lod: str = "HIGH",
    props: bool = True,
    masks: Masks | None = None,
    frozen: bool = False,
) -> dict[tuple[int, int], dict[str, Any]] | None:
    """The actors of an up-to-date collection (same signature), rebuilt from its objects; None when stale."""
    collection = collection_of(root)
    if collection is None or collection.get(SIGNATURE_KEY) != signature(result, lod, props, masks, frozen):
        return None
    by_actor: dict[str, list[Any]] = {}
    for obj in collection.objects:
        actor_id = obj.get(ACTOR_KEY)
        if actor_id:
            by_actor.setdefault(str(actor_id), []).append(obj)
    actors: dict[tuple[int, int], dict[str, Any]] = {}
    for timeline in result.timelines:
        parts = by_actor.get(_actor_id(timeline.config_key, timeline.actor), [])
        if not parts:
            return None
        holder = next((o for o in parts if o.parent is None or o.parent not in parts), parts[0])
        actors[(timeline.config_key, timeline.actor)] = {
            "holder": holder,
            "parts": parts,
            "src": {str(o.get(SOURCE_KEY)): o for o in parts if o.get(SOURCE_KEY)},
        }
    return actors
