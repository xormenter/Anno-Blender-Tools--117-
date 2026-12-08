"""Live editing of the ``.rdp`` a particle Empty plays (``Object.anno.particle``).

``init_edit`` fills the values from the source file; ``refresh`` applies them (``RdpEdit``) and swaps the preview
child onto a mesh of its own built from the edited file, so the viewport shows each change at once while other
Empties playing the same file keep the shared cache. ``edited_bytes`` is what Export .rdp writes.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

import bpy

from ...core.domain.data_path import DataPath
from ...core.particles.rdp_edit import MaterialEdit, RdpEdit
from ...core.particles.rdp_file import RdpFile
from ...core.vfs.directory_source import DirectorySource
from ...core.vfs.layered_file_system import LayeredFileSystem
from .cache_mesh import FRAME_COUNT_KEY, FRAME_TIME_KEY, build_cache_mesh
from .particle_material import particle_material
from .particle_preview import previews_of, set_input
from .playback_nodes import FRAME_COUNT, FRAME_TIME

if TYPE_CHECKING:
    from ..mapping.build_context import BuildContext

log = logging.getLogger(__name__)

EDIT_KEY = "anno117_rdp_edit_owner"  # on an edited mesh: the Empty it belongs to
SIGNATURE_KEY = "anno117_rdp_edit_materials"  # on an edited mesh: the material specs its materials were built from
_SOURCE_LIMIT = 16


def _sources() -> dict[tuple[str, str], Any]:
    from ..session_state import get_session

    return get_session().rdp_sources


def _remember(key: tuple[str, str], rdp: RdpFile) -> RdpFile:
    sources = _sources()
    sources.pop(key, None)
    sources[key] = rdp  # dicts keep insertion order: the first key is the least recently used
    while len(sources) > _SOURCE_LIMIT:
        del sources[next(iter(sources))]
    return rdp


def forget_source(path: DataPath) -> None:
    """Drop the cached parse of ``path`` (after it was overwritten)."""
    sources = _sources()
    for key in [k for k in sources if DataPath.of(k[0]) == path]:
        del sources[key]


def file_system(context: Any, source_dir: str) -> LayeredFileSystem:
    from ..services.project_service import ProjectService

    base = ProjectService(context).file_system()
    if source_dir and Path(source_dir).is_dir():
        return LayeredFileSystem([DirectorySource(Path(source_dir), "file"), *base.sources])
    return base


def read_source(path: DataPath, fs: LayeredFileSystem, source_dir: str = "") -> RdpFile:
    key = (path.key, source_dir)
    cached = _sources().get(key)
    if isinstance(cached, RdpFile):
        return _remember(key, cached)
    return _remember(key, RdpFile.read(fs.read(path)))


def init_edit(owner: Any, file_name: str, fs: LayeredFileSystem, source_dir: str = "") -> None:
    """Fill ``owner.anno.particle`` from the file, without running the update callbacks."""
    path = DataPath.of(file_name)
    rdp = read_source(path, fs, source_dir)
    edit = owner.anno.particle
    edit["source"] = file_name
    edit["source_dir"] = source_dir
    edit["frame_time"] = rdp.frame_time_ms
    edit["looped"] = rdp.looped
    texture = rdp.node("TexturePath")
    edit["texture"] = texture.text.strip() if texture is not None and texture.text else ""
    edit["size"] = 1.0
    edit["spread"] = 1.0
    edit["offset"] = (0.0, 0.0, 0.0)
    edit["tint"] = (1.0, 1.0, 1.0, 1.0)
    edit.materials.clear()
    box = rdp.node("Materials")
    for node in box.children if box is not None else ():
        if node.tag != "Material":
            continue
        item = edit.materials.add()
        own = node.child("MovieTexPath")
        spec = rdp.materials()[len(edit.materials) - 1]
        item["additive"] = spec.additive
        item["view_aligned"] = 0 if spec.view_aligned else 1  # enum item index: "1" (camera) first, then "0"
        item["view_aligned_raw"] = spec.view_aligned
        item["color_boost"] = spec.color_boost
        item["has_texture"] = own is not None
        item["texture"] = own.text.strip() if own is not None and own.text else ""
    edit["initialized"] = True


def _view_aligned(item: Any) -> int:
    """The file's own value while the choice still matches it (it is not always 0 or 1), else the choice."""
    raw = int(item.view_aligned_raw)
    return raw if (raw != 0) == (item.view_aligned == "1") else int(item.view_aligned)


def edit_of(owner: Any) -> RdpEdit:
    edit = owner.anno.particle
    materials = tuple(
        MaterialEdit(
            additive=bool(m.additive),
            view_aligned=_view_aligned(m),
            color_boost=float(m.color_boost),
            texture=str(m.texture) if m.has_texture else None,
        )
        for m in edit.materials
    )
    return RdpEdit(
        frame_time_ms=float(edit.frame_time),
        looped=bool(edit.looped),
        texture=str(edit.texture),
        size=float(edit.size),
        spread=float(edit.spread),
        offset=(float(edit.offset[0]), float(edit.offset[1]), float(edit.offset[2])),
        tint=(float(edit.tint[0]), float(edit.tint[1]), float(edit.tint[2]), float(edit.tint[3])),
        materials=materials,
    )


def source_of(owner: Any, context: Any) -> RdpFile:
    edit = owner.anno.particle
    return read_source(DataPath.of(str(edit.source)), file_system(context, str(edit.source_dir)), str(edit.source_dir))


def edited_rdp(owner: Any, context: Any) -> RdpFile:
    return edit_of(owner).apply(source_of(owner, context))


def is_modified(owner: Any, context: Any) -> bool:
    try:
        source = source_of(owner, context)
        return edit_of(owner).apply(source).write() != source.write()
    except Exception:
        return False


def unsaved_edits(objects: list[Any], context: Any) -> list[Any]:
    """The particle effects among ``objects`` whose sidebar edits are not saved to an .rdp."""
    return [o for o in objects if bool(o.anno.particle.initialized) and is_modified(o, context)]


def _build_context(context: Any, owner: Any, fs: LayeredFileSystem) -> BuildContext:
    from ..mapping.build_context import BuildContext
    from ..services.project_service import ProjectService

    project = ProjectService(context)
    collection = owner.users_collection[0] if owner.users_collection else context.scene.collection
    return BuildContext(
        registry=project.registry(),
        mappers=project.mappers(),
        fs=fs,
        settings=project.settings,
        collection=collection,
    )


def _drop(mesh: Any) -> None:
    if mesh is None or mesh.get(EDIT_KEY) is None or mesh.users > 0:
        return
    materials = [m for m in mesh.materials if m is not None]
    bpy.data.meshes.remove(mesh)
    for material in materials:
        if material.users == 0:
            bpy.data.materials.remove(material)


def refresh(owner: Any, context: Any) -> None:
    """Rebuild ``owner``'s preview from the edited file."""
    edit = owner.anno.particle
    if not edit.initialized or not edit.source:
        return
    previews = previews_of(owner)
    if not previews:
        return
    path = DataPath.of(str(edit.source))
    fs = file_system(context, str(edit.source_dir))
    rdp = edit_of(owner).apply(read_source(path, fs, str(edit.source_dir)))
    specs = rdp.materials()
    signature = repr(specs)
    old = previews[0].data
    mesh = build_cache_mesh(path, rdp)
    del mesh["anno117_rdp_path"]  # never found and shared as the cache of the source file
    mesh.name = f"RDP:{path.stem}:{owner.name}"
    mesh[EDIT_KEY] = owner.name
    mesh[SIGNATURE_KEY] = signature
    if old is not None and old.get(SIGNATURE_KEY) == signature:
        for material in old.materials:
            mesh.materials.append(material)
    else:
        ctx = _build_context(context, owner, fs)
        prefix = f"RDP:{path.stem}:{owner.name}:"
        for material in [m for m in bpy.data.materials if m.name.startswith(prefix) and m.users == 0]:
            bpy.data.materials.remove(material)
        for index, spec in enumerate(specs):
            name = f"{prefix}{index}"
            stale = bpy.data.materials.get(name)
            if stale is not None:
                stale.name = f"{name}.old"  # still used by the old mesh until the swap below
            mesh.materials.append(particle_material(name, spec, ctx, None))
    for preview in previews:
        preview.data = mesh
        for slot, material in zip(preview.material_slots, mesh.materials, strict=False):
            slot.link = "OBJECT"
            slot.material = material
        set_input(preview, FRAME_TIME, float(mesh[FRAME_TIME_KEY]))
        set_input(preview, FRAME_COUNT, int(mesh[FRAME_COUNT_KEY]))
        preview.update_tag()
    _drop(old)
