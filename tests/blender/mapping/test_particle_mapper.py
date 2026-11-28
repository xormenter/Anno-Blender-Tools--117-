from __future__ import annotations

from part_helpers import (
    asset_with,
    ctx,  # noqa: F401
    item,
    round_trip,
)

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.core.domain.element import FieldValue

PARTICLE = item("PARTICLE", "p0", (FieldValue("Name", "smoke"), FieldValue("FileName", "data/test/fx/chimney.rdp")))


def test_particle(ctx: BuildContext) -> None:  # noqa: F811
    asset = asset_with("Particles", PARTICLE)
    root, out = round_trip(asset, ctx)
    obj = next(o for o in root.children if o.anno.kind == kinds.PARTICLE)
    assert obj.name == "chimney"
    assert obj.empty_display_type == "SPHERE"
    assert abs(obj.empty_display_size - 0.3) < 1e-6
    assert out == asset
