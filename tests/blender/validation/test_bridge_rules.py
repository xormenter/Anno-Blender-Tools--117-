"""Bridge rules and fix-its: each rule produces its issue, its fix makes it disappear on re-validation."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import bpy
import pytest
from service_fixtures import Env

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.model_mesh_flow import is_placeholder_mesh
from anno117_tools.bridge.properties.field_access import set_vector
from anno117_tools.bridge.services.project_service import ProjectService
from anno117_tools.bridge.validation import bridge_rules
from anno117_tools.bridge.validation.bridge_rules import run_bridge_rules
from anno117_tools.bridge.validation.fix_registry import discover_fixes, find_fix
from anno117_tools.bridge.validation.fixes.material_fixes import convert_material
from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.ui.operators.context_helpers import select_only


@pytest.fixture
def root(env: Env) -> bpy.types.Object:
    assert bpy.ops.anno.import_asset(filepath=str(env.cfg_file)) == {"FINISHED"}
    asset = next(o for o in bpy.data.objects if o.anno.kind == kinds.ASSET)
    select_only(bpy.context, asset)
    return asset


@pytest.fixture
def model(root: bpy.types.Object) -> bpy.types.Object:
    return _first_model(root)


def _issues(root: bpy.types.Object, code: str) -> list[Issue]:
    """Issues of ``code`` for the first MODEL (the synthetic asset has two models; non-model issues pass too)."""
    uid = str(_first_model(root).anno.element.uid)
    return [
        i
        for i in run_bridge_rules(root, ProjectService(bpy.context))
        if i.code == code and i.element_uid in (uid, "poly-uid", "box-uid")
    ]


def _first_model(root: bpy.types.Object) -> bpy.types.Object:
    models = sorted((o for o in root.children_recursive if o.anno.kind == kinds.MODEL), key=lambda o: o.name)
    return next(o for o in models if not is_placeholder_mesh(o.data))


def _fix(issue: Issue) -> None:
    fix = find_fix(issue.fix_id or "")
    assert fix is not None
    fix(bpy.context, issue)


def _check_and_fix(root: bpy.types.Object, code: str) -> Issue:
    found = _issues(root, code)
    assert len(found) == 1
    _fix(found[0])
    assert _issues(root, code) == []
    return found[0]


def _plain_material(model: bpy.types.Object, name: str = "plain") -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    model.data.materials.append(mat)
    return mat


def test_clean_asset_has_no_bridge_issues(root: bpy.types.Object) -> None:
    assert run_bridge_rules(root, ProjectService(bpy.context)) == []


def test_fix_registry_has_every_fix_id() -> None:
    expected = {
        "material.convert_pbr",
        "mesh.add_white_colors",
        "mesh.limit_weights",
        "texture.copy_into_mod",
        "ifo.abs_extents",
        "ifo.snap_to_grid",
        "ifo.flatten_polygon",
    }
    assert expected <= set(discover_fixes())
    assert find_fix("nope") is None


def test_plain_material_is_converted(root: bpy.types.Object, model: bpy.types.Object) -> None:
    mat = _plain_material(model)
    issue = _check_and_fix(root, "material.plain")
    assert issue.severity == Severity.ERROR and issue.fix_id == "material.convert_pbr"
    assert mat.anno.element.spec == "MATERIAL"


def test_converted_material_exports(root: bpy.types.Object, model: bpy.types.Object, env: Env) -> None:
    from anno117_tools.bridge.services.export_service import ExportService

    _plain_material(model)
    _fix(_issues(root, "material.plain")[0])
    ExportService(bpy.context).export_now(root)
    assert b"<ShaderID>8</ShaderID>" in next(env.mod.rglob("asset.cfg")).read_bytes()


def test_convert_keeps_base_color_image(model: bpy.types.Object) -> None:
    mat = _plain_material(model)
    mat.use_nodes = True
    image = bpy.data.images.new("albedo", 4, 4)
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    principled = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    mat.node_tree.links.new(tex.outputs["Color"], principled.inputs["Base Color"])
    convert_material(mat, ProjectService(bpy.context).registry())
    assert mat.anno.element.fields["cModelDiffTex"].image == image


def test_needs_colors_adds_white_attribute(root: bpy.types.Object, model: bpy.types.Object) -> None:
    mesh = model.data
    mesh.anno.vertex_format = "P4h_N4b_G4b_B4b_T2h_C4b"
    while len(mesh.color_attributes):
        mesh.color_attributes.remove(mesh.color_attributes[0])
    _check_and_fix(root, "mesh.needs_colors")
    assert len(mesh.color_attributes) == 1
    assert tuple(mesh.color_attributes[0].data[0].color) == (1.0, 1.0, 1.0, 1.0)


def test_format_without_colors_is_fine(root: bpy.types.Object, model: bpy.types.Object) -> None:
    model.data.anno.vertex_format = "P4h_N4b_G4b_B4b_T2h"
    assert _issues(root, "mesh.needs_colors") == []


def test_too_many_weights_are_limited(root: bpy.types.Object, model: bpy.types.Object) -> None:
    groups = [model.vertex_groups.new(name=f"b{i}") for i in range(6)]
    for i, g in enumerate(groups):
        g.add([0], 1.0 + i, "REPLACE")
    issue = _check_and_fix(root, "mesh.too_many_weights")
    assert issue.severity == Severity.WARNING
    weights = [g.weight for g in model.data.vertices[0].groups]
    assert len(weights) == 4 and sum(weights) == pytest.approx(1.0)


def _outside_image(tmp_path: Path, model: bpy.types.Object, env: Env) -> bpy.types.Image:
    mat = _plain_material(model)
    mat.use_nodes = True
    source = tmp_path / "elsewhere" / "tex.png"
    source.parent.mkdir()
    image = bpy.data.images.new("tex", 4, 4)
    image.filepath_raw = str(source)
    image.file_format = "PNG"
    image.save()
    image = bpy.data.images.load(str(source))
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    principled = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    mat.node_tree.links.new(tex.outputs["Color"], principled.inputs["Base Color"])
    convert_material(mat, ProjectService(bpy.context).registry())
    image.anno.data_path = "data/base/test/maps/tex.png"
    return image


def test_outside_texture_is_copied_into_mod(
    root: bpy.types.Object, model: bpy.types.Object, env: Env, tmp_path: Path
) -> None:
    image = _outside_image(tmp_path, model, env)
    issue = _check_and_fix(root, "texture.outside_mod")
    assert issue.severity == Severity.ERROR
    assert (env.mod / "data" / "base" / "test" / "maps" / "tex.png").is_file()
    assert Path(bpy.path.abspath(image.filepath)).is_relative_to(env.mod)


def test_new_images_are_not_flagged(root: bpy.types.Object, model: bpy.types.Object, env: Env, tmp_path: Path) -> None:
    image = _outside_image(tmp_path, model, env)
    image.anno.data_path = ""
    assert _issues(root, "texture.outside_mod") == []


def test_duplicate_game_names_warn(root: bpy.types.Object, model: bpy.types.Object) -> None:
    registry = ProjectService(bpy.context).registry()
    a, b = _plain_material(model, "a"), _plain_material(model, "b")
    convert_material(a, registry)
    convert_material(b, registry)
    assert _issues(root, "material.duplicate_name") == []
    from anno117_tools.bridge.properties.field_access import find_field

    find_field(b.anno.element.fields, "Name").string_value = find_field(a.anno.element.fields, "Name").string_value
    set_vector(b.anno.element.fields, "cDiffuseColor", [0.1, 0.2, 0.3])
    found = _issues(root, "material.duplicate_name")
    assert len(found) == 1 and found[0].severity == Severity.WARNING


def _polygon(root: bpy.types.Object, z: float, xy: float = 0.0) -> bpy.types.Object:
    mesh = bpy.data.meshes.new("poly")
    mesh.from_pydata([(xy, xy, z), (4 + xy, xy, z), (4 + xy, 4 + xy, z)], [], [(0, 1, 2)])
    obj = bpy.data.objects.new("poly", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = root
    obj.anno.kind = kinds.IFO_POLYGON
    obj.anno.element.uid = "poly-uid"
    return obj


def test_polygon_not_flat_is_flattened(root: bpy.types.Object) -> None:
    obj = _polygon(root, 1.5)
    _check_and_fix(root, "ifo.polygon_not_flat")
    assert max(abs(v.co.z) for v in obj.data.vertices) == pytest.approx(0.0)


def test_flat_polygon_is_fine(root: bpy.types.Object) -> None:
    _polygon(root, 0.0)
    assert _issues(root, "ifo.polygon_not_flat") == []


def test_snap_to_grid_fix(root: bpy.types.Object) -> None:
    obj = _polygon(root, 0.0, xy=0.13)
    _fix(Issue(Severity.INFO, "ifo.off_grid", "x", element_uid="poly-uid", fix_id="ifo.snap_to_grid"))
    for v in obj.data.vertices:
        assert v.co.x / 0.5 == pytest.approx(round(v.co.x / 0.5))


def test_abs_extents_fix(root: bpy.types.Object) -> None:
    box = bpy.data.objects.new("box", None)
    bpy.context.scene.collection.objects.link(box)
    box.parent = root
    box.anno.kind = kinds.IFO_BOX
    box.anno.element.uid = "box-uid"
    box.scale = (-1.0, 2.0, 3.0)
    set_vector(box.anno.element.fields, "Extents", [-1.0, 2.0, 3.0])
    _fix(Issue(Severity.ERROR, "ifo.box_negative_extent", "x", element_uid="box-uid", fix_id="ifo.abs_extents"))
    assert tuple(box.scale) == (1.0, 2.0, 3.0)
    from anno117_tools.bridge.properties.field_access import get_vector

    assert get_vector(box.anno.element.fields, "Extents") == (1.0, 2.0, 3.0)


def test_lod_slot_mismatch_warns(root: bpy.types.Object, model: bpy.types.Object) -> None:
    first = model.data
    other = bpy.data.meshes.new("lod1")
    other.materials.append(bpy.data.materials.new("x"))
    other.materials.append(bpy.data.materials.new("y"))
    for level, mesh in enumerate((first, other)):
        item = model.anno.model.lods.add()
        item.mesh = mesh
        item.lod = level
    found = _issues(root, "lod.slot_mismatch")
    assert len(found) == 1 and found[0].severity == Severity.WARNING and found[0].fix_id is None


def test_crashing_rule_becomes_an_issue(root: bpy.types.Object, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args: object) -> list[Issue]:
        raise RuntimeError("kaput")

    monkeypatch.setattr(bridge_rules, "RULES", (boom, *bridge_rules.RULES))
    issues = run_bridge_rules(root, ProjectService(bpy.context))
    assert [i.code for i in issues if i.code == "validation.rule_crashed"] == ["validation.rule_crashed"]


def test_missing_object_raises_clean_error(root: bpy.types.Object) -> None:
    from anno117_tools.core.errors import AnnoError

    fix: Callable[[bpy.types.Context, Issue], None] | None = find_fix("mesh.limit_weights")
    assert fix is not None
    with pytest.raises(AnnoError):
        fix(bpy.context, Issue(Severity.WARNING, "x", "x", element_uid="nope", fix_id="mesh.limit_weights"))


def test_feedback_sequence_not_on_unit(root: bpy.types.Object, monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from anno117_tools.bridge.validation import feedback_sequence_rule as rule
    from anno117_tools.core.feedback.feedback_config import FeedbackConfig
    from anno117_tools.core.feedback.feedback_loop import FeedbackLoop
    from anno117_tools.core.feedback.step import BranchArm, Step

    cfg = b"<Config><Sequences><Config><SequenceID>7</SequenceID></Config></Sequences></Config>"
    reads: list[str] = []

    class _Fs:
        def read(self, path: object) -> bytes:
            reads.append(str(path))
            return cfg

    steps = (
        Step(0, {"WalkSequence": 7}),
        Step(1, {"m_IdleSequenceID": 99}),
        Step(4, {"WalkSequence": -1}),
        Step(10, {"TurnSequence": -2147483000}),
        Step(3, {}, (BranchArm(100, (Step(12, {"m_SequenceIds": (7, 8)}),)),)),
    )
    config = FeedbackConfig(-1, ((5, 0), (6, 0)), 1, "", 100, (), (FeedbackLoop("", True, False, steps),))
    group = SimpleNamespace(anno=SimpleNamespace(element=SimpleNamespace(uid="g")))
    resolver = SimpleNamespace(unit_cfgs=lambda _guid: ("data/unit.cfg",))
    monkeypatch.setattr(rule, "find_feedback_group", lambda _o: group)
    monkeypatch.setattr(rule, "read_configs", lambda _g: (config,))
    monkeypatch.setattr(rule, "unit_resolver", lambda _c: resolver)
    monkeypatch.setattr(ProjectService, "file_system", lambda _self: _Fs())
    found = [i for i in run_bridge_rules(root, ProjectService(bpy.context)) if i.code == "fc.sequence_not_on_unit"]
    assert sorted(i.message for i in found) == [
        "Sequence -2147483000 is not a sequence of the config's unit(s).",
        "Sequence 8 is not a sequence of the config's unit(s).",
        "Sequence 99 is not a sequence of the config's unit(s).",
    ]
    assert all(i.severity == Severity.WARNING and i.element_uid == "g" for i in found)
    assert reads == ["data/unit.cfg"]
