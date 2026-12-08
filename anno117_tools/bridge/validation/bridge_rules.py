"""Validation rules that need Blender data: materials, mesh attributes, images, LODs, ifo polygons (T35).

``run_bridge_rules(root, ctx)`` inspects the objects of one asset and returns ``Issue``s. Every issue's
``element_uid`` is the uid of the *object's* element, so Select and the fix-its find the object.
A crashing rule becomes an ERROR ``validation.rule_crashed`` (01 section 12a); the other rules still run.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import bpy

from ...core.errors import UnsupportedError
from ...core.geometry.vertex_format import VertexFormat
from ...core.infra.text_escape import unescape_text
from ...core.validation.issue import Issue, Severity
from ...core.vfs.path_resolver import is_inside
from .. import kinds
from ..mapping.model_mesh_flow import is_placeholder_mesh
from ..materials.image_loader import is_placeholder
from ..properties.field_access import find_field
from .feedback_sequence_rule import check_feedback_sequences
from .particle_edit_rule import check_unsaved_particles

if TYPE_CHECKING:
    from bpy.types import Material, Mesh, Object

log = logging.getLogger(__name__)

MAX_WEIGHTS = 4
FLAT_TOLERANCE = 1e-5
MATERIAL_KINDS: frozenset[str] = frozenset({kinds.MODEL, kinds.DECAL, kinds.CLOTH})


class RuleContext(Protocol):
    """What the rules need from the caller (``ProjectService`` satisfies it)."""

    @property
    def mod_root(self) -> Path | None: ...

    @property
    def game_dir(self) -> Path | None: ...


Rule = Callable[["Object", "list[Object]", RuleContext], Iterable[Issue]]


def uid_of(obj: Object) -> str | None:
    """The element uid of ``obj`` for an issue (None when it has none)."""
    return str(obj.anno.element.uid) or None


def asset_objects(root: Object) -> list[Object]:
    """Every object below ``root`` that carries an Anno element."""
    return [o for o in root.children_recursive if str(o.anno.kind) != kinds.NONE]


def lod_meshes(obj: Object) -> list[Mesh]:
    """The distinct meshes of a model: its LOD items plus the current data."""
    out: list[Mesh] = []
    candidates = [item.mesh for item in obj.anno.model.lods] + [obj.data]
    for mesh in candidates:
        if isinstance(mesh, bpy.types.Mesh) and mesh not in out and not is_placeholder_mesh(mesh):
            out.append(mesh)
    return out


def slot_materials(obj: Object) -> list[Material]:
    """The filled material slots of ``obj``."""
    return [s.material for s in obj.material_slots if s.material is not None]


def has_anno_material(mat: Material) -> bool:
    """True when ``mat`` carries a MATERIAL element."""
    return str(mat.anno.element.spec) == "MATERIAL"


def _material_objects(objects: list[Object]) -> list[Object]:
    return [o for o in objects if str(o.anno.kind) in MATERIAL_KINDS and o.type == "MESH"]


def check_plain_materials(root: Object, objects: list[Object], ctx: RuleContext) -> Iterable[Issue]:
    """``material.plain``: a slot holds a plain Blender material."""
    for obj in _material_objects(objects):
        plain = sorted({m.name for m in slot_materials(obj) if not has_anno_material(m)})
        if plain:
            yield Issue(
                Severity.ERROR,
                "material.plain",
                f"{obj.name}: plain Blender material(s) {', '.join(plain)} are not Anno materials.",
                element_uid=uid_of(obj),
                fix_id="material.convert_pbr",
            )


def _needs_colors(mesh: Mesh) -> bool:
    name = str(mesh.anno.vertex_format)
    if not name or len(mesh.color_attributes) > 0:
        return False
    try:
        return VertexFormat.parse(name).has("C")
    except UnsupportedError:
        return False


def check_needs_colors(root: Object, objects: list[Object], ctx: RuleContext) -> Iterable[Issue]:
    """``mesh.needs_colors``: the vertex format has a colour element but the mesh has no colour attribute."""
    for obj in objects:
        if str(obj.anno.kind) != kinds.MODEL or obj.type != "MESH":
            continue
        bad = [m.name for m in lod_meshes(obj) if _needs_colors(m)]
        if bad:
            yield Issue(
                Severity.ERROR,
                "mesh.needs_colors",
                f"{obj.name}: vertex format needs colours but {', '.join(bad)} has no colour attribute.",
                element_uid=uid_of(obj),
                fix_id="mesh.add_white_colors",
            )


def count_overweight(obj: Object) -> int:
    """Number of vertices of ``obj`` influenced by more than ``MAX_WEIGHTS`` groups (weight above 0)."""
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh) or len(obj.vertex_groups) == 0:
        return 0
    return sum(1 for v in mesh.vertices if sum(1 for g in v.groups if g.weight > 0.0) > MAX_WEIGHTS)


def check_too_many_weights(root: Object, objects: list[Object], ctx: RuleContext) -> Iterable[Issue]:
    """``mesh.too_many_weights``: vertices with more than 4 bone weights."""
    for obj in objects:
        if str(obj.anno.kind) != kinds.MODEL or obj.type != "MESH":
            continue
        count = count_overweight(obj)
        if count:
            yield Issue(
                Severity.WARNING,
                "mesh.too_many_weights",
                f"{obj.name}: {count} vertices have more than {MAX_WEIGHTS} bone weights.",
                element_uid=uid_of(obj),
                fix_id="mesh.limit_weights",
            )


def image_file(image: bpy.types.Image) -> Path | None:
    """The absolute path of the file behind ``image`` (None for generated, packed or file-less images)."""
    if image.source != "FILE" or image.packed_file is not None or not image.filepath:
        return None
    return Path(bpy.path.abspath(image.filepath))


def _outside(path: Path, ctx: RuleContext) -> bool:
    if ctx.mod_root is not None and is_inside(path, ctx.mod_root):
        return False
    return not (ctx.game_dir is not None and is_inside(path, ctx.game_dir))


def check_texture_outside_mod(root: Object, objects: list[Object], ctx: RuleContext) -> Iterable[Issue]:
    """``texture.outside_mod``: a texture that has a game path but whose file is neither vanilla nor in the mod.

    New images (no ``anno.data_path``) are not flagged: the export encodes them into the mod itself.
    """
    for obj in _material_objects(objects):
        names: set[str] = set()
        for mat in slot_materials(obj):
            for item in mat.anno.element.fields:
                image = item.image
                if image is None or is_placeholder(image) or not str(image.anno.data_path):
                    continue
                path = image_file(image)
                if path is not None and _outside(path, ctx):
                    names.add(image.name)
        if names:
            yield Issue(
                Severity.ERROR,
                "texture.outside_mod",
                f"{obj.name}: texture file(s) {', '.join(sorted(names))} are neither in the game nor in the mod.",
                element_uid=uid_of(obj),
                fix_id="texture.copy_into_mod",
            )


def _signature(mat: Material) -> tuple[object, ...]:
    return tuple(
        (str(f.name), str(f.string_value), int(f.int_value), round(float(f.float_value), 6), tuple(f.vector_value))
        for f in mat.anno.element.fields
    )


def _game_name(mat: Material) -> str:
    item = find_field(mat.anno.element.fields, "Name")
    return unescape_text(str(item.string_value)) if item is not None else ""


def check_duplicate_names(root: Object, objects: list[Object], ctx: RuleContext) -> Iterable[Issue]:
    """``material.duplicate_name``: two materials with the same game name but different parameters."""
    seen: dict[str, Material] = {}
    reported: set[str] = set()
    for obj in _material_objects(objects):
        for mat in slot_materials(obj):
            if not has_anno_material(mat):
                continue
            name = _game_name(mat)
            first = seen.setdefault(name, mat)
            if first is not mat and name not in reported and _signature(first) != _signature(mat):
                reported.add(name)
                yield Issue(
                    Severity.WARNING,
                    "material.duplicate_name",
                    f"Materials {first.name} and {mat.name} share the game name '{name}' but differ.",
                    element_uid=uid_of(obj),
                )


def polygon_height(root: Object, obj: Object) -> float:
    """Largest absolute Z of the polygon's vertices relative to the asset root."""
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh) or len(mesh.vertices) == 0:
        return 0.0
    rel = root.matrix_world.inverted() @ obj.matrix_world
    return max(abs((rel @ v.co).z) for v in mesh.vertices)


def check_polygon_not_flat(root: Object, objects: list[Object], ctx: RuleContext) -> Iterable[Issue]:
    """``ifo.polygon_not_flat``: a blocker polygon has vertices off the ground plane (Z is forced to 0)."""
    for obj in objects:
        if str(obj.anno.kind) == kinds.IFO_POLYGON and polygon_height(root, obj) > FLAT_TOLERANCE:
            yield Issue(
                Severity.WARNING,
                "ifo.polygon_not_flat",
                f"{obj.name}: polygon is not flat; Z is forced to 0 on export.",
                element_uid=uid_of(obj),
                fix_id="ifo.flatten_polygon",
            )


def check_lod_slots(root: Object, objects: list[Object], ctx: RuleContext) -> Iterable[Issue]:
    """``lod.slot_mismatch``: LOD meshes of one model have different numbers of material slots."""
    for obj in objects:
        if str(obj.anno.kind) != kinds.MODEL or obj.type != "MESH":
            continue
        counts = {m.name: len(m.materials) for m in lod_meshes(obj)}
        if len(set(counts.values())) > 1:
            detail = ", ".join(f"{n}: {c}" for n, c in counts.items())
            yield Issue(
                Severity.WARNING,
                "lod.slot_mismatch",
                f"{obj.name}: LODs have different material slot counts ({detail}).",
                element_uid=uid_of(obj),
            )


CODES: frozenset[str] = frozenset(
    {
        "material.plain",
        "mesh.needs_colors",
        "mesh.too_many_weights",
        "texture.outside_mod",
        "material.duplicate_name",
        "ifo.polygon_not_flat",
        "lod.slot_mismatch",
        "fc.sequence_not_on_unit",
        "particle.unsaved_edit",
    }
)
RULES: tuple[Rule, ...] = (
    check_plain_materials,
    check_needs_colors,
    check_too_many_weights,
    check_texture_outside_mod,
    check_duplicate_names,
    check_polygon_not_flat,
    check_lod_slots,
    check_feedback_sequences,
    check_unsaved_particles,
)


def run_bridge_rules(root: Object, ctx: RuleContext) -> list[Issue]:
    """All bridge-side issues of the asset under ``root`` (errors first). Never raises."""
    try:
        objects = asset_objects(root)
    except Exception as exc:
        log.exception("bridge rules: cannot list objects of %s", root.name)
        return [Issue(Severity.ERROR, "validation.rule_crashed", f"Bridge rules failed: {exc}")]
    issues: list[Issue] = []
    for rule in RULES:
        try:
            issues.extend(rule(root, objects, ctx))
        except Exception as exc:
            log.exception("bridge rule %s crashed for %s", rule.__name__, root.name)
            issues.append(Issue(Severity.ERROR, "validation.rule_crashed", f"Rule {rule.__name__} crashed: {exc}"))
    return sorted(issues, key=lambda i: (-int(i.severity), i.code))
