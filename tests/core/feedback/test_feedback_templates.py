from __future__ import annotations

import pytest

from anno117_tools.core.feedback import feedback_templates as tpl
from anno117_tools.core.schema.field_spec import FieldKind
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.sequences.new_sub import NewSub

REGISTRY = SchemaRegistry.load_default()


def _all() -> list[NewSub]:
    subs = [
        tpl.new_feedback_definition(),
        tpl.new_config(),
        tpl.new_asset_variation_list(),
        tpl.new_sequence_definition(),
        tpl.new_default_state(),
        tpl.new_container(),
        tpl.new_branch_item(50),
        tpl.new_branch_pair(),
        *(tpl.new_loop(n) for n in range(tpl.MAX_LOOPS)),
        *(tpl.new_step(k) for k in tpl.STEP_KINDS),
    ]
    return subs


@pytest.mark.parametrize("sub", _all(), ids=lambda s: f"{s.spec}-{s.list_key}")
def test_fields_and_order_match_schema(sub: NewSub) -> None:
    spec = REGISTRY.spec(sub.spec)
    for key, kind, _value in sub.fields:
        field = spec.field(key)
        assert field is not None, key
        assert field.kind is kind
    order = sub.order.split("|")
    assert [f[0] for f in sub.fields if f[1] is not FieldKind.REF] == [
        k for k in order if k in {f[0] for f in sub.fields}
    ]
    keys = {f.key for f in spec.fields}
    lists = {entry for entry in order if entry not in keys}
    assert lists <= {"AssetVariationList", "SequenceDefinitions", "AssetVariations", "Loop0", "Loop1", "Loop2"} | {
        "DefaultState",
        "ElementContainer",
        "Elements",
        "BranchList",
        "pair2",
        "FeedbackConfigs",
    }


def test_step_type_and_branch() -> None:
    walk = dict((f[0], f[2]) for f in tpl.new_step(0).fields)
    assert walk["elementType"] == 0 and walk["hasValue"] == 1
    assert tpl.new_step(3).order.endswith("|BranchList")
    assert tpl.new_branch_item(100).fields == (("pair1", FieldKind.INT, 100),)
    with pytest.raises(ValueError):
        tpl.new_step(5)
    with pytest.raises(ValueError):
        tpl.new_loop(3)
