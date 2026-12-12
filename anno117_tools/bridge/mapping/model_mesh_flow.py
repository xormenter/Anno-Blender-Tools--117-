"""Shared mesh flow of MODEL and CLOTH: rdm -> mesh on import, changed mesh -> MeshExport on export (T26)."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Protocol

import bpy
import numpy as np

from ...core.domain.data_path import DataPath
from ...core.domain.element import Element, FieldValue
from ...core.errors import ReadError
from ...core.geometry.coordinate_system import positions_to_anno
from ...core.geometry.mesh_arrays import MeshArrays, Submesh
from ...core.geometry.mesh_merge import merge_meshes
from ...core.geometry.rdm_mesh_reader import RdmContent, RdmMesh, read_rdm_meshes
from ...core.geometry.rdm_meta import RdmMeta
from ...core.geometry.vertex_format import VertexFormat
from ...core.geometry.vertex_format_rules import derive_vertex_format
from ...core.geometry.vertex_welder import weld
from ...core.infra.content_hash import hash_arrays
from ...core.infra.text_escape import escape_text, unescape_text
from ...core.validation.issue import Severity
from ...core.vfs.file_source import FileSource
from ...core.vfs.path_resolver import lod_paths, model_path_candidates
from .. import kinds
from ..mesh.mesh_builder import assign_vertex_groups, build_mesh
from ..mesh.mesh_extractor import extract_corners, skin_weights
from ..mesh.mesh_hash import mesh_content_hash
from ..mesh.rest_pose import rest_pose
from .extract_context import MeshExport
from .part_mapper import asset_root_of

if TYPE_CHECKING:
    from ...core.geometry.corner_arrays import CornerArrays
    from .build_context import BuildContext
    from .extract_context import ExtractContext

log = logging.getLogger(__name__)

PLACEHOLDER_NAME = "AnnoMissingMesh"
PLACEHOLDER_KEY = "anno_placeholder"
NO_MESH_NAME = "AnnoNoMesh"
NO_MESH_KEY = "anno_no_mesh"
MATERIAL_COUNT_KEY = "anno_material_count"
LOD_INFOS = "MaterialLODInfos"
SKIN_HASH_KEY = "anno_skin_hash"
_AABB_TOL = 1e-4
_TOKEN = re.compile(r"[^A-Za-z0-9_.-]+")
_LOD_SUFFIX = re.compile(r"_lod\d+$")


class MeshLoadContext(Protocol):
    """The part of ``BuildContext`` the mesh loading needs (so LOD operators can pass their own)."""

    fs: FileSource
    prefetched: dict[DataPath, object]
    meshes: dict[DataPath, bpy.types.Mesh]

    def track(self, datablock: bpy.types.ID) -> None: ...

    def add_issue(
        self, severity: Severity, code: str, message: str, uid: str | None = None, path: str | None = None
    ) -> None: ...


def is_placeholder_mesh(mesh: bpy.types.Mesh | None) -> bool:
    """True for a stand-in that is never exported: the ``AnnoMissingMesh`` cube, or ``AnnoNoMesh`` while empty."""
    if mesh is None:
        return False
    return bool(mesh.get(PLACEHOLDER_KEY)) or (bool(mesh.get(NO_MESH_KEY)) and not mesh.vertices)


def placeholder_mesh(ctx: MeshLoadContext) -> bpy.types.Mesh:
    """The shared 0.5 m cube standing in for a missing or unreadable rdm."""
    mesh = bpy.data.meshes.get(PLACEHOLDER_NAME)
    if mesh is not None and mesh.get(PLACEHOLDER_KEY):
        return mesh
    pos = np.array([[x, y, z] for z in (-0.25, 0.25) for y in (-0.25, 0.25) for x in (-0.25, 0.25)], np.float32)
    quads = ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))
    tris = [i for q in quads for i in (q[0], q[1], q[2], q[0], q[2], q[3])]
    arrays = MeshArrays(pos, np.array(tris, np.int32), submeshes=[Submesh(0, len(tris), 0)])
    mesh = build_mesh(arrays, PLACEHOLDER_NAME)
    mesh[PLACEHOLDER_KEY] = True
    ctx.track(mesh)
    return mesh


def no_mesh(ctx: MeshLoadContext) -> bpy.types.Mesh:
    """The shared mesh without geometry for a model whose ``FileName`` is empty: only the origin shows."""
    mesh = bpy.data.meshes.get(NO_MESH_NAME)
    if mesh is not None and mesh.get(NO_MESH_KEY):
        return mesh
    mesh = bpy.data.meshes.new(NO_MESH_NAME)
    mesh[NO_MESH_KEY] = True
    ctx.track(mesh)
    return mesh


def resolve_model_path(text: str, fs: FileSource) -> DataPath | None:
    """First existing candidate of a FileName value (B7), or None."""
    if not text:
        return None
    for candidate in model_path_candidates(text):
        if fs.exists(candidate):
            return candidate
    return None


def read_content(path: DataPath, ctx: MeshLoadContext) -> RdmContent:
    """The decoded rdm: from ``ctx.prefetched`` when the import service supplied it, else read from ``ctx.fs``."""
    pre = ctx.prefetched.get(path)
    if isinstance(pre, RdmContent):
        return pre
    return read_rdm_meshes(ctx.fs.read(path))


def change_hash(corners: CornerArrays) -> str:
    """Content hash used to detect edits. Tangents are left out: ``calc_tangents`` is not bit-deterministic
    between calls, and they are derived from positions, normals and UVs that the hash covers."""
    return mesh_content_hash(replace(corners, corner_tangents=None, corner_bitangent_signs=None))


def baseline_hash(mesh: bpy.types.Mesh) -> str:
    """Hash of what ``extract_corners`` yields for ``mesh`` as built; equal hashes on export mean "unedited"."""
    obj = bpy.data.objects.new("_anno_hash", mesh)
    scene = bpy.data.scenes.new("_anno_scratch")
    try:
        scene.collection.objects.link(obj)
        layer = scene.view_layers[0]
        layer.update()
        return change_hash(extract_corners(obj, layer.depsgraph))
    finally:
        bpy.data.objects.remove(obj)
        bpy.data.scenes.remove(scene)


def _joined_mesh(content: RdmContent) -> RdmMesh | None:
    """All meshes of ``content`` as one (the cfg's MODEL draws every one), or None when they cannot be joined."""
    return merge_meshes(content.meshes)


def get_rdm_mesh(path: DataPath, written: str, ctx: MeshLoadContext) -> bpy.types.Mesh | None:
    """The mesh of the rdm at ``path`` (one per file, cached in ``ctx.meshes``), or None with an issue.

    ``written`` is the path text as the cfg wrote it (kept in ``mesh.anno.data_path``). The meshes of a file with
    several (separate objects of the artist's scene sharing the file's materials) are joined into one; when they
    cannot be joined, the first is built and the WARNING ``mesh.multiple`` recorded.
    """
    cached = ctx.meshes.get(path)
    if cached is not None:
        return cached
    try:
        content = read_content(path, ctx)
        if not content.meshes:
            raise ReadError("rdm has no mesh")
        rdm = _joined_mesh(content)
        if rdm is None:
            ctx.add_issue(
                Severity.WARNING,
                "mesh.multiple",
                f"{path.text} holds {len(content.meshes)} meshes that cannot be joined; only the first is imported",
                path=path.text,
            )
            rdm = content.meshes[0]
        mesh = build_mesh(rdm.arrays, path.stem)
        ctx.track(mesh)
        mesh.anno.data_path = written
        mesh.anno.rdm_meta = escape_text(RdmMeta.from_content(content, 0).to_json())
        mesh.anno.vertex_format = rdm.vertex_format.name
        mesh.anno.source_hash = baseline_hash(mesh)
    except Exception as exc:
        log.exception("cannot import rdm %s", path.text)
        ctx.add_issue(Severity.ERROR, "mesh.unreadable", f"Cannot read {path.text}: {exc}", path=path.text)
        return None
    ctx.meshes[path] = mesh
    return mesh


def _resolve_mesh(element: Element, ctx: BuildContext) -> tuple[bpy.types.Mesh, DataPath | None]:
    value = element.value("FileName")
    text = value if isinstance(value, str) else ""
    if not text:
        return no_mesh(ctx), None
    path = resolve_model_path(text, ctx.fs)
    if path is None:
        ctx.add_issue(Severity.WARNING, "mesh.missing", f"Model file {text} not found", uid=element.uid, path=text)
        return placeholder_mesh(ctx), None
    mesh = get_rdm_mesh(path, text, ctx)
    if mesh is None:
        return placeholder_mesh(ctx), None
    return mesh, path


def load_model_mesh(element: Element, ctx: BuildContext) -> bpy.types.Mesh:
    """The mesh of a MODEL/CLOTH element's ``FileName`` (shared per rdm).

    The placeholder cube when missing, no geometry when empty.
    """
    return _resolve_mesh(element, ctx)[0]


def _joint_names(content: RdmContent) -> list[str]:
    index = content.meshes[0].skeleton_index
    if index is None or index >= len(content.skeletons):
        return []
    return [j.name.decode("utf-8", "replace").rstrip("\0") for j in content.skeletons[index].joints]


def _attach_skin(obj: bpy.types.Object, path: DataPath, ctx: BuildContext) -> None:
    try:
        content = read_content(path, ctx)
        rdm = _joined_mesh(content) or content.meshes[0]
        if rdm.skeleton_index is None or rdm.arrays.joint_indices is None:
            return
        obj.anno.model.skinned = True
        names = _joint_names(content)
        assign_vertex_groups(obj, rdm.arrays, names)
        if isinstance(obj.data, bpy.types.Mesh):
            obj.data[SKIN_HASH_KEY] = _skin_hash(obj, {n: i for i, n in enumerate(names)})
    except Exception as exc:
        log.exception("cannot attach skin of %s", path.text)
        ctx.add_issue(
            Severity.WARNING, "mesh.skin_failed", f"Cannot attach joints of {path.text}: {exc}", path=path.text
        )


def build_model_object(
    element: Element, parent: bpy.types.Object, ctx: BuildContext, kind: str, default_name: str
) -> bpy.types.Object:
    """Mesh object with LOD items and joints of a MODEL/CLOTH element (the mapper adds store/transform/materials)."""
    mesh, path = _resolve_mesh(element, ctx)
    name = element.value("Name")
    base = name if isinstance(name, str) and name else (path.stem if path is not None else default_name)
    obj = bpy.data.objects.new(ctx.unique_name(base), mesh)
    ctx.link(obj)
    obj.parent = parent
    obj.anno.kind = kind
    obj[MATERIAL_COUNT_KEY] = len(element.items("Materials"))
    if path is not None:
        for level, lod_path in enumerate(lod_paths(path, ctx.fs)):
            item = obj.anno.model.lods.add()
            item.lod = level
            item.data_path = lod_path.text
            item.mesh = mesh if level == 0 else None
        obj.anno.model.active_lod = 0
        _attach_skin(obj, path, ctx)
    return obj


# ---------------------------------------------------------------- export


def _without_list(element: Element, key: str) -> Element:
    return replace(
        element,
        lists=tuple(lst for lst in element.lists if lst.key != key),
        order=tuple(k for k in element.order if k != key),
    )


def _without_raw(element: Element, index: int) -> Element:
    order: list[str] = []
    for key in element.order:
        if key.startswith("~") and key[1:].isdigit():
            n = int(key[1:])
            if n == index:
                continue
            key = f"~{n - 1 if n > index else n}"
        order.append(key)
    raw = tuple(r for i, r in enumerate(element.raw) if i != index)
    return replace(element, raw=raw, order=tuple(order))


def _drop_raw_at(index: int) -> Callable[[Element], Element]:
    return lambda e: _without_raw(e, index)


def _lod_infos(element: Element) -> tuple[Callable[[Element], Element], int] | None:
    """How to drop the MaterialLODInfos fragment and how many LOD entries it holds, or None if absent."""
    if element.has_list(LOD_INFOS):
        return (lambda e: _without_list(e, LOD_INFOS)), len(element.items(LOD_INFOS))
    marker = b"<" + LOD_INFOS.encode() + b">"
    for index, fragment in enumerate(element.raw):
        if fragment.data.lstrip().startswith(marker):
            return _drop_raw_at(index), fragment.data.count(b"<i>")
    return None


def _check_material_lod_infos(obj: bpy.types.Object, element: Element, ctx: ExtractContext, lod_count: int) -> Element:
    found = _lod_infos(element)
    if found is None:
        return element
    drop, stored_lods = found
    slots = sum(1 for s in obj.material_slots if s.material is not None)
    stored_slots = obj.get(MATERIAL_COUNT_KEY)
    if (stored_slots is None or int(stored_slots) == slots) and lod_count <= max(stored_lods, 1):
        return element
    ctx.add_issue(
        Severity.WARNING,
        "model.material_lod_infos_dropped",
        f"{obj.name}: material or LOD count changed, MaterialLODInfos was dropped",
        uid=ctx.uid_of(obj),
    )
    return drop(element)


def _targets(obj: bpy.types.Object) -> list[tuple[int, bpy.types.Mesh, str]]:
    """(lod level, mesh, rdm path text or "") of every loaded LOD; the object's own mesh counts as active LOD."""
    model = obj.anno.model
    out: dict[int, tuple[bpy.types.Mesh, str]] = {}
    for item in model.lods:
        if item.mesh is not None:
            out[int(item.lod)] = (item.mesh, str(item.data_path))
    active = int(model.active_lod)
    current = obj.data
    if isinstance(current, bpy.types.Mesh) and not any(m == current for m, _ in out.values()):
        out[active] = (current, out.get(active, (current, ""))[1])
    return [(lvl, m, p) for lvl, (m, p) in sorted(out.items())]


def _corners(
    obj: bpy.types.Object, mesh: bpy.types.Mesh, ctx: ExtractContext, joint_index: dict[str, int] | None = None
) -> CornerArrays:
    depsgraph: Any = ctx.depsgraph if ctx.depsgraph is not None else bpy.context.evaluated_depsgraph_get()
    if obj.data == mesh:
        with rest_pose(obj) as changed:  # a skinned mesh is extracted in the rest pose (14 section 4.3)
            return extract_corners(
                obj, bpy.context.evaluated_depsgraph_get() if changed else depsgraph, joint_index=joint_index
            )
    previous = obj.data
    obj.data = mesh
    try:
        bpy.context.view_layer.update()
        with rest_pose(obj):
            return extract_corners(obj, bpy.context.evaluated_depsgraph_get(), joint_index=joint_index)
    finally:
        obj.data = previous
        bpy.context.view_layer.update()


def _new_path(obj: bpy.types.Object, mesh: bpy.types.Mesh, level: int) -> DataPath:
    root = asset_root_of(obj)
    path = str(root.anno.asset.data_path) if root.anno.kind == kinds.ASSET else ""
    folder = DataPath.of(path).parent.text if path else ""
    token = _TOKEN.sub("_", _LOD_SUFFIX.sub("", mesh.name)) or "mesh"
    name = f"rdm/{token}_lod{level}.rdm"
    return DataPath.of(f"{folder}/{name}" if folder else name)


def _rdm_path(text: str) -> DataPath:
    path = DataPath.of(text)
    return path if path.suffix == ".rdm" else path.with_suffix(".rdm")


def _aabb(element: Element, positions: Any) -> Element:
    anno = positions_to_anno(positions)
    lo = tuple(float(np.float32(v)) for v in anno.min(axis=0))
    hi = tuple(float(np.float32(v)) for v in anno.max(axis=0))
    for key, new in (("AABBMin", lo), ("AABBMax", hi)):
        old = element.value(key)
        if (
            isinstance(old, tuple)
            and len(old) >= 3
            and np.allclose([0.0 if c is None else c for c in old[:3]], new, atol=_AABB_TOL, rtol=0.0)
        ):
            continue
        element = element.with_field(FieldValue(key, new))
    return element


def _skin_hash(obj: bpy.types.Object, joint_index: dict[str, int]) -> str:
    """Hash of the top-4 joint indices and weights of ``obj``'s vertex groups (empty text without any)."""
    res = skin_weights(obj, obj.data, joint_index)  # type: ignore[arg-type]
    if res is None:
        return ""
    return hash_arrays(res[0], np.round(res[1] * 255.0).astype(np.uint8))


def _skeleton_joints(mesh: bpy.types.Mesh) -> tuple[RdmMeta, dict[str, int]] | None:
    """The source rdm's meta and its joint-name -> index map, or None when the mesh has no usable skeleton."""
    if not mesh.anno.rdm_meta:
        return None
    try:
        meta = RdmMeta.from_json(unescape_text(str(mesh.anno.rdm_meta)))
    except ReadError:
        return None
    index = meta.skeleton_index
    if index is None or index >= len(meta.skeletons) or not meta.skeletons[index].joints:
        return None
    names = {_joint_text(j.name): i for i, j in enumerate(meta.skeletons[index].joints)}
    return meta, names


def _joint_text(name: object) -> str:
    text = name.decode("utf-8", "replace") if isinstance(name, bytes) else str(name)
    return text.rstrip("\0")


def _changed_skinned(
    obj: bpy.types.Object, mesh: bpy.types.Mesh, ctx: ExtractContext, uid: str
) -> tuple[MeshArrays, str] | None:
    """Skinned mesh edited since import -> welded arrays with joint indices/weights, else None.

    Geometry is compared in the rest pose without skin data (the import hash); the weights are compared through the
    hash stored at import. The skeleton itself is never edited: it is written back from the stored meta.
    """
    found = _skeleton_joints(mesh)
    if found is None:
        ctx.add_issue(
            Severity.ERROR,
            "mesh.skinned_no_skeleton",
            f"{obj.name}: the source skeleton is missing, so the skinned mesh cannot be written",
            uid=uid,
        )
        return None
    meta, joint_index = found
    corners = _corners(obj, mesh, ctx, joint_index)
    geometry_same = (
        bool(mesh.anno.source_hash)
        and change_hash(replace(corners, vertex_joints=None, vertex_weights=None)) == mesh.anno.source_hash
    )
    old_skin = mesh.get(SKIN_HASH_KEY)
    skin_same = old_skin is None or old_skin == _skin_hash(obj, joint_index)
    if geometry_same and skin_same:
        return None
    if corners.vertex_joints is None or corners.vertex_weights is None:
        ctx.add_issue(
            Severity.ERROR,
            "mesh.skinned_no_weights",
            f"{obj.name}: no vertex group matches a joint of the skeleton; the original rdm is kept",
            uid=uid,
        )
        return None
    bpv = max(1, min(int(meta.bones_per_vertex or 4), 4))
    weights = corners.vertex_weights
    if bpv < 4 and bool((weights[:, bpv:] > 0).any()):
        ctx.add_issue(
            Severity.WARNING,
            "mesh.skinned_influences_truncated",
            f"{obj.name}: the skeleton allows {bpv} joint(s) per vertex; extra influences were dropped",
            uid=uid,
        )
        weights = weights.copy()
        weights[:, bpv:] = 0.0
        total = weights.sum(axis=1, keepdims=True)
        weights = np.where(total > 0, weights / np.maximum(total, 1e-12), 0.0).astype(np.float32)
        corners = replace(corners, vertex_weights=weights)
    unweighted = int((weights.sum(axis=1) <= 0).sum())
    if unweighted:
        ctx.add_issue(
            Severity.WARNING,
            "mesh.skinned_unweighted",
            f"{obj.name}: {unweighted} vertices have no joint weight",
            uid=uid,
        )
    fmt_name = derive_vertex_format(
        None, True, bpv, len(corners.corner_colors), len(corners.corner_uvs), str(mesh.anno.vertex_format) or None
    )
    return weld(corners, VertexFormat.parse(fmt_name)), fmt_name


def _changed_arrays(
    obj: bpy.types.Object, mesh: bpy.types.Mesh, level: int, skinned: bool, ctx: ExtractContext, uid: str
) -> tuple[MeshArrays, str] | None:
    """Welded arrays and vertex format of ``mesh`` when it was edited since import, else None (once per mesh)."""
    if skinned:
        return _changed_skinned(obj, mesh, ctx, uid)
    corners = _corners(obj, mesh, ctx)
    if mesh.anno.source_hash and change_hash(corners) == mesh.anno.source_hash:
        return None
    fmt_name = derive_vertex_format(
        None, False, 0, len(corners.corner_colors), len(corners.corner_uvs), str(mesh.anno.vertex_format) or None
    )
    return weld(corners, VertexFormat.parse(fmt_name)), fmt_name


def export_model_mesh(obj: bpy.types.Object, element: Element, ctx: ExtractContext) -> Element:
    """Add a ``MeshExport`` per changed LOD mesh and update ``FileName``/AABB; unchanged meshes add nothing."""
    uid = ctx.uid_of(obj)
    element = _check_material_lod_infos(obj, element, ctx, max(len(obj.anno.model.lods), 1))
    skinned = bool(obj.anno.model.skinned)
    for level, mesh, written in _targets(obj):
        if is_placeholder_mesh(mesh):
            continue
        key = mesh.as_pointer()
        if key not in ctx.mesh_cache:
            ctx.mesh_cache[key] = _changed_arrays(obj, mesh, level, skinned, ctx, uid)
        cached = ctx.mesh_cache[key]
        if cached is None:
            continue
        arrays, fmt_name = cached
        known = written or str(mesh.anno.data_path)
        path = _rdm_path(known) if known else _new_path(obj, mesh, level)
        meta = unescape_text(str(mesh.anno.rdm_meta)) if mesh.anno.rdm_meta else ""
        if not any(e.data_path == path and e.mesh == mesh for e in ctx.mesh_exports):
            ctx.mesh_exports.append(MeshExport(path, arrays, fmt_name, mesh, meta))
        if level == 0:
            if not known:
                element = element.with_field(FieldValue("FileName", path.text))
            if element.spec == "MODEL" or element.field("AABBMin") is not None:
                element = _aabb(element, arrays.positions)
    return element
