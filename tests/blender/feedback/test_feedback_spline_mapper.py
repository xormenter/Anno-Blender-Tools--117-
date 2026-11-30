"""Feedback splines: SplineData <-> Curve objects under the Feedback group."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping import feedback_spline_mapper as fsm
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.dummy_group_mapper import DummyGroupMapper
from anno117_tools.bridge.mapping.dummy_mapper import DummyMapper
from anno117_tools.bridge.mapping.extract_context import ExtractContext
from anno117_tools.bridge.mapping.feedback_group_mapper import FeedbackGroupMapper
from anno117_tools.bridge.mapping.group_mapper import GenericGroupMapper
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.bridge.mapping.part_mapper import PartMapper
from anno117_tools.core.codecs.document_codec import DocumentCodec
from anno117_tools.core.domain.asset_document import AssetDocument, FileType
from anno117_tools.core.feedback import spline_data_codec as codec
from anno117_tools.core.feedback.spline import FeedbackSpline
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem

REGISTRY = SchemaRegistry.load_default()
CODEC = DocumentCodec(REGISTRY)
CONTROL = ((0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 0.5, 2.0), (0.0, 0.0, 2.0))
ID_TAIL = (
    b"<ApproximationMapping>CDATA[\x10\x00\x00\x00\x00\x00\x00\x00\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00]"
)
TEMPLATE = (
    b"<hasValue>1</hasValue>\r\n\x00@Name@\x00\r\n\x00@SegmentLength@\x00\r\n\x00@ControlPoints@\x00\r\n"
    b"\x00@ApproximationPoints@\x00\r\n" + ID_TAIL + b"</ApproximationMapping>\r\n<Id>7</Id>\r\n\x00@Closed@\x00\r\n"
)


def spline_node(*names: str) -> bytes:
    splines = tuple(FeedbackSpline.from_control_points(n, CONTROL, 0.25, closed=True) for n in names)
    return codec.encode(splines, (True,) * len(names), (TEMPLATE,) * len(names))


def fc_bytes(node: bytes) -> bytes:
    body = (
        b"<DummyRoot><hasValue>1</hasValue>\r\n<Name></Name>\r\n<Groups></Groups>\r\n<Id>8</Id>\r\n</DummyRoot>\r\n"
        b"<IdCounter>9</IdCounter>\r\n" + node + b"\r\n<FeedbackDefinition><FeedbackConfigs></FeedbackConfigs>\r\n"
        b"</FeedbackDefinition>\r\n"
    )
    return body


def new_ctx() -> Iterator[BuildContext]:
    collection = bpy.data.collections.new("TSpline")
    bpy.context.scene.collection.children.link(collection)
    mappers = MapperRegistry(
        [PartMapper(), GenericGroupMapper(), FeedbackGroupMapper(), DummyGroupMapper(), DummyMapper()]
    )
    build = BuildContext(
        registry=REGISTRY,
        mappers=mappers,
        fs=LayeredFileSystem([]),
        settings=Settings(game_dir=None, cache_dir=Path()),
        collection=collection,
    )
    yield build
    build.remove_created()
    bpy.data.collections.remove(collection)


@pytest.fixture
def ctx() -> Iterator[BuildContext]:
    yield from new_ctx()


def build_fc(ctx: BuildContext, data: bytes) -> tuple[bpy.types.Object, AssetDocument]:
    doc = CODEC.read(data, FileType.FC)
    root = bpy.data.objects.new("asset", None)
    ctx.link(root)
    root.anno.kind = kinds.ASSET
    fb = ctx.mappers.get("FC_FILE").build(doc.root, root, ctx)
    ctx.resolve_refs()
    bpy.context.view_layer.update()
    return fb, doc


def extract(ctx: BuildContext, fb: bpy.types.Object, doc: AssetDocument) -> bytes:
    ectx = ExtractContext(registry=ctx.registry, mappers=ctx.mappers, settings=ctx.settings, depsgraph=None)
    root = ctx.mappers.get("FC_FILE").extract(fb, ectx)
    return CODEC.write(AssetDocument(FileType.FC, root, doc.float_style, doc.preamble))


def curves(fb: bpy.types.Object) -> list[bpy.types.Object]:
    return sorted((o for o in fb.children if o.anno.kind == kinds.FEEDBACK_SPLINE), key=lambda o: o.name)


def exported_splines(out: bytes) -> tuple[FeedbackSpline, ...]:
    return codec.decode(out[out.index(b"<SplineData>") : out.index(b"</SplineData>") + 13])


def test_import_creates_closed_poly_curves(ctx: BuildContext) -> None:
    fb, _doc = build_fc(ctx, fc_bytes(spline_node("loop_a", "loop_b")))
    found = curves(fb)
    assert [o.name for o in found] == ["loop_a", "loop_b"]
    obj = found[0]
    assert obj.type == "CURVE" and obj.parent == fb
    spline = obj.data.splines[0]
    assert spline.type == "POLY" and len(spline.points) == 4 and spline.use_cyclic_u
    assert obj[fsm.SEGMENT_PROP] == pytest.approx(0.25)


def test_round_trip_is_byte_identical(ctx: BuildContext) -> None:
    data = fc_bytes(spline_node("loop_a", "loop_b"))
    fb, doc = build_fc(ctx, data)
    assert extract(ctx, fb, doc) == data


def test_empty_spline_data_round_trips(ctx: BuildContext) -> None:
    data = fc_bytes(b"<SplineData></SplineData>")
    fb, doc = build_fc(ctx, data)
    assert curves(fb) == []
    assert extract(ctx, fb, doc) == data


def test_deleting_all_curves_empties_the_node(ctx: BuildContext) -> None:
    fb, doc = build_fc(ctx, fc_bytes(spline_node("loop_a")))
    bpy.data.objects.remove(curves(fb)[0])
    out = extract(ctx, fb, doc)
    assert b"<SplineData></SplineData>" in out and b"ControlPoints" not in out


def test_edit_changes_control_and_approximation(ctx: BuildContext) -> None:
    before = exported_splines(fc_bytes(spline_node("loop_a")))[0]
    fb, doc = build_fc(ctx, fc_bytes(spline_node("loop_a")))
    obj = curves(fb)[0]
    point = obj.data.splines[0].points[1]
    point.co = (point.co.x + 1.0, point.co.y, point.co.z, 1.0)
    bpy.context.view_layer.update()
    out = extract(ctx, fb, doc)
    after = exported_splines(out)[0]
    assert len(after.control_points) == 4 and after.control_points[0] == pytest.approx(
        before.control_points[0], abs=1e-4
    )
    assert after.control_points[1] != pytest.approx(before.control_points[1], abs=1e-3)
    assert after.approximation_points != before.approximation_points
    assert b"<Id>7</Id>" in out and out.count(b"<ApproximationMapping>") == 1  # unknown tags survive
    assert codec.decode_closed(out[out.index(b"<SplineData>") :]) == (True,)


def test_segment_length_prop_resamples(ctx: BuildContext) -> None:
    fb, doc = build_fc(ctx, fc_bytes(spline_node("loop_a")))
    before = exported_splines(extract(ctx, fb, doc))[0]
    curves(fb)[0][fsm.SEGMENT_PROP] = 0.5
    after = exported_splines(extract(ctx, fb, doc))[0]
    assert after.segment_length == pytest.approx(0.5)
    assert len(after.approximation_points) < len(before.approximation_points)


@pytest.mark.corpus
def test_corpus_spline_files_round_trip(corpus_sample) -> None:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    files = [f for f in sorted((game / "data").rglob("*.fc")) if b"<ControlPoints>" in f.read_bytes()]
    for path in corpus_sample(files, light=2, full=8):
        data = path.read_bytes()
        gen = new_ctx()
        one = next(gen)
        try:
            fb, doc = build_fc(one, data)
            assert curves(fb), path
            assert extract(one, fb, doc) == data, path
        finally:
            gen.close()
