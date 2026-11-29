from __future__ import annotations

import pytest

from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.sequences.sequence_templates import new_sequence, new_track, new_track_element


@pytest.mark.parametrize("kind", [0, 1, 2, 3])
def test_element_fields_are_in_schema(kind: int) -> None:
    sub = new_track_element(kind, 100, 400)
    spec = SchemaRegistry.load_default().spec(sub.spec)
    keys = [f[0] for f in sub.fields]
    assert all(spec.field(k) is not None for k in keys)
    assert sub.order.split("|") == keys
    assert dict((f[0], f[2]) for f in sub.fields)["EndTime"] == 500


def test_sequence_and_track() -> None:
    registry = SchemaRegistry.load_default()
    seq, track = new_sequence(7), new_track(2)
    assert all(registry.spec(seq.spec).field(f[0]) is not None for f in seq.fields)
    assert seq.order.endswith("|Track") and track.order == "TrackID|TrackElement"
    with pytest.raises(ValueError):
        new_track_element(9)
