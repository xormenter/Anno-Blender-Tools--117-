from __future__ import annotations

import struct
from pathlib import Path

import bpy
import numpy as np

from anno117_tools.bridge.particles.particle_editing import EDIT_KEY
from anno117_tools.bridge.particles.particle_preview import previews_of
from anno117_tools.core.particles.rdp_codec import write_rdp
from anno117_tools.core.particles.rdp_file import RdpFile
from anno117_tools.core.particles.rdp_node import RdpNode
from anno117_tools.ui.operators.context_helpers import select_only


def _rdp() -> bytes:
    def value(tag: str, text: str) -> RdpNode:
        return RdpNode(tag, text=text)

    def vec(tag: str) -> RdpNode:
        return RdpNode(tag, children=(value("x", "0.0"), value("y", "0.0"), value("z", "0.0")))

    material = RdpNode("Material", children=(value("ViewAligned", "2"), value("Additive", "1")))
    return write_rdp(
        (
            value("FrameCount", "4"),
            value("FrameTime", "33.333332"),
            value("Looped", "0"),
            value("ParticleCount", "2"),
            value("MaxScale", "1.0"),
            vec("Center"),
            RdpNode("Extents", children=(value("x", "1.0"), value("y", "1.0"), value("z", "1.0"))),
            value("TexturePath", "data\\fx\\smoke.dds"),
            RdpNode("Materials", children=(material,)),
            RdpNode("P_Starts", data=struct.pack("<2H", 1, 2)),
            RdpNode("P_Ends", data=struct.pack("<2H", 2, 3)),
            RdpNode("P_Materials", data=bytes(2)),
            value("TotalTickCount", "4"),
            RdpNode("T_Positions", data=struct.pack("<12h", *([0] * 12))),
            RdpNode("T_Rotations", data=bytes(12)),
            RdpNode("T_Scales", data=bytes([255] * 12)),
            RdpNode("T_Colors", data=bytes([255] * 16)),
        )
    )


def _scales(preview: bpy.types.Object) -> np.ndarray:
    attribute = preview.data.attributes["anno_scale"]
    values = np.empty(len(attribute.data) * 3, dtype=np.float32)
    attribute.data.foreach_get("vector", values)
    return values


def _import(tmp_path: Path) -> bpy.types.Object:
    file = tmp_path / "smoke.rdp"
    file.write_bytes(_rdp())
    for obj in list(bpy.context.selected_objects):
        obj.select_set(False)
    bpy.context.view_layer.objects.active = None
    assert bpy.ops.anno.import_rdp(filepath=str(file)) == {"FINISHED"}
    return bpy.context.active_object


def test_import_without_cfg_fills_the_edit_values(tmp_path: Path) -> None:
    owner = _import(tmp_path)
    edit = owner.anno.particle
    assert owner.anno.kind == "NONE"
    assert edit.initialized and edit.source == "smoke.rdp" and Path(edit.source_dir) == tmp_path
    assert abs(edit.frame_time - 33.333332) < 1e-4
    assert edit.texture == "data\\fx\\smoke.dds"
    assert len(edit.materials) == 1 and edit.materials[0].additive
    assert len(previews_of(owner)) == 1


def test_edit_rebuilds_the_preview_and_export_writes_it(tmp_path: Path) -> None:
    owner = _import(tmp_path)
    preview = previews_of(owner)[0]
    shared = preview.data
    owner.anno.particle.size = 2.0
    assert preview.data is not shared and preview.data.get(EDIT_KEY) == owner.name
    np.testing.assert_allclose(_scales(preview), 2.0, rtol=1e-5)
    owner.anno.particle.materials[0].additive = False

    target = tmp_path / "out" / "smoke_big.rdp"
    select_only(bpy.context, owner)
    assert bpy.ops.anno.export_rdp(filepath=str(target)) == {"FINISHED"}
    written = RdpFile.read(target.read_bytes())
    assert abs(written.max_scale - 2.0) < 1e-5
    assert not written.materials()[0].additive
    assert written.materials()[0].view_aligned == 2  # untouched facing keeps its value
    # the effect now plays the exported file, with no edits left over
    assert owner.anno.particle.source == "smoke_big.rdp" and owner.anno.particle.size == 1.0
    np.testing.assert_allclose(_scales(previews_of(owner)[0]), 2.0, rtol=1e-5)


def test_reset_restores_the_file_values(tmp_path: Path) -> None:
    owner = _import(tmp_path)
    owner.anno.particle.spread = 3.0
    select_only(bpy.context, owner)
    assert bpy.ops.anno.reset_particle_edit() == {"FINISHED"}
    assert owner.anno.particle.spread == 1.0
