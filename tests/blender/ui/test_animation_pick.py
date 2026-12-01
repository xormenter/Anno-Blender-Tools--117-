"""anno.pick_animation: a track element's AnimationID is chosen by the clip names of its target model."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.animation import sequence_editor as ed
from anno117_tools.bridge.animation.sequence_rows import clip_name
from anno117_tools.bridge.properties.field_access import set_scalar
from anno117_tools.core.schema.field_spec import FieldKind
from anno117_tools.ui.operators import fields as field_ops


@pytest.fixture
def root() -> Iterator[bpy.types.Object]:
    obj = bpy.data.objects.new("pick_root", None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kinds.ASSET
    bpy.context.view_layer.objects.active = obj
    yield obj
    bpy.data.objects.remove(obj)


def test_clip_name_is_the_stem_and_the_folder_below_animations() -> None:
    assert clip_name("data/base/graphics/library/animations/lean/work/push_02.rdm") == "push_02  (lean/work)"
    assert clip_name("a\\b\\c\\idle.rdm") == "idle  (b/c)"
    assert clip_name("idle.rdm") == "idle"
    assert clip_name("") == "(no file)"


def test_pick_without_a_model_is_cancelled(root: bpy.types.Object) -> None:
    ed.add_sequence(root)
    element = ed.add_element(root, 1, 0)
    assert bpy.ops.anno.pick_animation("INVOKE_DEFAULT", sub_index=element) == {"CANCELLED"}
    assert root.anno.element.sub_elements[element].fields["AnimationID"].int_value == 0


def test_pick_sets_the_animation_id_and_end_time_fits_the_clip(
    root: bpy.types.Object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(field_ops, "read_clip", lambda _file, _fs: SimpleNamespace(duration=2.5))
    model = bpy.data.objects.new("pick_model", None)
    try:
        for file in ("data/x/animations/lean/idle.rdm", "data/x/animations/lean/work/push.rdm"):
            clip = model.anno.element.sub_elements.add()
            clip.spec, clip.list_key, clip.parent = "ANIMATION", "Animations", -1
            set_scalar(clip.fields, "FileName", FieldKind.STRING, file)
        ed.add_sequence(root)
        element = ed.add_element(root, 1, 0)
        fields = root.anno.element.sub_elements[element].fields
        fields["ModelID"].ref_object = model
        assert bpy.ops.anno.pick_animation(sub_index=element, animation="1") == {"FINISHED"}
        assert fields["AnimationID"].int_value == 1
        fields["StartTime"].int_value = 100
        assert field_ops.fitted_end_time(bpy.context, element) == (fields["EndTime"].int_value, 2600)
        assert bpy.ops.anno.fit_end_time(sub_index=element, end_time=2600) == {"FINISHED"}
        assert fields["EndTime"].int_value == 2600
    finally:
        bpy.data.objects.remove(model)
