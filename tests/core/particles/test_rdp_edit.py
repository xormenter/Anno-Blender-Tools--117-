from __future__ import annotations

import numpy as np
import pytest

from anno117_tools.core.particles.rdp_edit import MaterialEdit, RdpEdit
from anno117_tools.core.particles.rdp_file import RdpFile
from anno117_tools.core.particles.rdp_ticks import RdpTicks

from .test_rdp import synthetic


@pytest.fixture
def rdp() -> RdpFile:
    return RdpFile.read(synthetic())


def test_identity_edit_is_byte_exact(rdp: RdpFile) -> None:
    assert RdpEdit().apply(rdp).write() == rdp.write()


def test_values_equal_to_the_file_change_nothing(rdp: RdpFile) -> None:
    specs = rdp.materials()
    edit = RdpEdit(
        frame_time_ms=rdp.frame_time_ms,
        looped=rdp.looped,
        texture="",
        materials=tuple(
            MaterialEdit(additive=s.additive, view_aligned=s.view_aligned, color_boost=s.color_boost) for s in specs
        ),
    )
    assert edit.apply(rdp).write() == rdp.write()


def test_header_values(rdp: RdpFile) -> None:
    edited = RdpFile.read(RdpEdit(frame_time_ms=50.0, looped=True, texture="data/fx/new.dds").apply(rdp).write())
    assert edited.frame_time_ms == pytest.approx(50.0)
    assert edited.looped
    assert edited.materials()[1].texture == "data/fx/new.dds"  # the material without its own texture
    assert edited.materials()[0].texture == "data\\fx\\smoke.psd"


def test_size_spread_offset_move_every_tick_exactly(rdp: RdpFile) -> None:
    before = RdpTicks.decode(rdp)
    edited = RdpFile.read(RdpEdit(size=2.0, spread=3.0, offset=(1.0, 0.0, -1.0)).apply(rdp).write())
    after = RdpTicks.decode(edited)
    centre = np.asarray(rdp.center, dtype=np.float32)
    expected = centre + (before.position - centre) * 3.0 + np.array([1.0, 0.0, -1.0], dtype=np.float32)
    np.testing.assert_allclose(after.position, expected, atol=1e-4)
    np.testing.assert_allclose(after.scale, before.scale * 2.0, rtol=1e-5)


def test_tint_requantises_colours(rdp: RdpFile) -> None:
    before = RdpTicks.decode(rdp)
    after = RdpTicks.decode(RdpFile.read(RdpEdit(tint=(0.5, 1.0, 2.0, 0.0)).apply(rdp).write()))
    np.testing.assert_allclose(after.color[:, 0], before.color[:, 0] * 0.5, atol=1 / 255)
    np.testing.assert_allclose(after.color[:, 2], np.minimum(before.color[:, 2] * 2.0, 1.0), atol=1 / 255)
    assert not after.color[:, 3].any()


def test_material_edits(rdp: RdpFile) -> None:
    edit = RdpEdit(
        materials=(
            MaterialEdit(additive=False, color_boost=2.5, texture="data/fx/fire.dds"),
            MaterialEdit(view_aligned=1, texture=None),
        )
    )
    first, second = RdpFile.read(edit.apply(rdp).write()).materials()
    assert (first.additive, first.color_boost, first.texture) == (False, 2.5, "data/fx/fire.dds")
    assert second.view_aligned == 1
