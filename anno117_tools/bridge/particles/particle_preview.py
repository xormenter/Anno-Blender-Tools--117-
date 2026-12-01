"""The playback preview under a PARTICLE Empty (design note 17 §3.2).

The Empty keeps owning the cfg element; its child ``<name>.fx`` is a viewport-only mesh object (kind NONE, never
exported) that shows the shared cache mesh through the ``ANNO_RDP_Playback`` modifier. The child follows its
Empty: the condition state hides it with its parent (``condition_state._descendants``), ``show_hidden`` adds the
sequence-effect layer, ``apply_color`` copies the COLOR_TRANSFORM tint, and the sequence preview sets ``Start``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import bpy

from ...core.domain.data_path import DataPath
from ...core.particles.rdp_file import RdpFile
from ...core.validation.issue import Severity
from .cache_mesh import FRAME_COUNT_KEY, FRAME_TIME_KEY, LOOPED_KEY, build_cache_mesh, find_cache_mesh
from .particle_material import particle_material
from .playback_nodes import FRAME_COUNT, FRAME_TIME, LOOP, START, playback_group

if TYPE_CHECKING:
    from ..mapping.build_context import BuildContext

log = logging.getLogger(__name__)

PREVIEW_KEY = "anno117_particle_preview"
MODIFIER = "AnnoParticles"


def is_preview(obj: Any) -> bool:
    return bool(obj.get(PREVIEW_KEY))


def previews_of(obj: Any) -> list[Any]:
    return [child for child in obj.children if is_preview(child)]


def _cache(path: DataPath, ctx: BuildContext) -> bpy.types.Mesh | None:
    mesh = ctx.meshes.get(path) or find_cache_mesh(path)
    if mesh is not None:
        ctx.meshes[path] = mesh
        return mesh
    if not ctx.fs.exists(path):
        ctx.add_issue(Severity.WARNING, "particle.missing", f"Particle file not found: {path.key}", path=path.key)
        return None
    rdp = RdpFile.read(ctx.fs.read(path))
    mesh = build_cache_mesh(path, rdp)
    ctx.track(mesh)
    for index, spec in enumerate(rdp.materials()):
        mesh.materials.append(particle_material(f"RDP:{path.stem}:{index}", spec, ctx))
    ctx.meshes[path] = mesh
    return mesh


def _socket(preview: Any, name: str) -> Any:
    """The modifier's value holder of input ``name`` (Blender 5: ``properties.inputs.<identifier>.value``)."""
    modifier = preview.modifiers.get(MODIFIER)
    if modifier is None or modifier.node_group is None:
        return None
    identifier = modifier.node_group.interface.items_tree[name].identifier
    return getattr(modifier.properties.inputs, identifier, None)


def get_input(preview: Any, name: str) -> Any:
    socket = _socket(preview, name)
    return None if socket is None else socket.value


def set_input(preview: Any, name: str, value: Any) -> None:
    """Set a playback input, touching the modifier only on change (a change re-evaluates the geometry)."""
    socket = _socket(preview, name)
    if socket is not None and socket.value != value:
        socket.value = value


def build_preview(owner: bpy.types.Object, file_name: str, ctx: BuildContext) -> bpy.types.Object | None:
    """Attach the playback child to ``owner``; None (with an Issue) when the file is missing or unreadable."""
    path = DataPath.of(file_name)
    try:
        mesh = _cache(path, ctx)
    except Exception:
        log.exception("particle file %s could not be read", path.key)
        ctx.add_issue(Severity.WARNING, "particle.unreadable", f"Particle file unreadable: {path.key}", path=path.key)
        return None
    if mesh is None:
        return None
    preview = bpy.data.objects.new(ctx.unique_name(f"{owner.name}.fx"), mesh)
    ctx.link(preview)
    preview.parent = owner
    preview[PREVIEW_KEY] = True
    preview.hide_select = True
    modifier = preview.modifiers.new(MODIFIER, "NODES")
    modifier.node_group = playback_group()
    set_input(preview, FRAME_TIME, float(mesh[FRAME_TIME_KEY]))
    set_input(preview, FRAME_COUNT, int(mesh[FRAME_COUNT_KEY]))
    for slot, material in zip(preview.material_slots, mesh.materials, strict=True):
        slot.link = "OBJECT"  # the quads built by the node group carry no material list; object slots apply
        slot.material = material
    preview.color = owner.color
    return preview


def restart(owner: Any, start_seconds: float, sequence: bool) -> None:
    """Play ``owner``'s effects from ``start_seconds`` (scene time). Driven by a sequence they loop only when
    the file does, as in game; on their own they always loop so the viewport keeps showing them."""
    for preview in previews_of(owner):
        looped = bool(preview.data.get(LOOPED_KEY, True))
        set_input(preview, START, float(start_seconds))
        set_input(preview, LOOP, looped or not sequence)


def sync_visibility(owner: Any) -> None:
    """Hide the previews with their Empty (both the condition and the sequence layer)."""
    hide = bool(owner.hide_viewport)
    for preview in previews_of(owner):
        wanted = hide or bool(preview.anno.condition_hidden)
        if bool(preview.hide_viewport) != wanted:
            preview.hide_viewport = wanted
        if bool(preview.hide_render) != wanted:
            preview.hide_render = wanted


def sync_color(owner: Any) -> None:
    for preview in previews_of(owner):
        if tuple(preview.color) != tuple(owner.color):
            preview.color = owner.color
