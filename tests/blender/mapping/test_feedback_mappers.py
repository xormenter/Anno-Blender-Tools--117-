"""Feedback mappers: fc build -> extract -> write round trips."""

from __future__ import annotations

import os
import random
import time
from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge import kinds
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
from anno117_tools.core.domain.element import Element, ElementRef
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem

MAX_CORPUS_BYTES = 500_000  # keeps the 50-file sample fast (~4 s per file)
REGISTRY = SchemaRegistry.load_default()
CODEC = DocumentCodec(REGISTRY)


def dummy(name: str, ident: int, pos: tuple[str, str, str], yaw: str) -> str:
    return (
        f"<i><hasValue>1</hasValue>\r\n<Name>{name}</Name>\r\n"
        f"<Position><x>{pos[0]}</x>\r\n<y>{pos[1]}</y>\r\n<z>{pos[2]}</z>\r\n</Position>\r\n"
        "<Orientation><w>1</w>\r\n<x>0</x>\r\n<y>0</y>\r\n<z>0</z>\r\n</Orientation>\r\n"
        "<Extents><x>0.1</x>\r\n<y>0.1</y>\r\n<z>0.1</z>\r\n</Extents>\r\n"
        f"<RotationY>{yaw}</RotationY>\r\n<Id>{ident}</Id>\r\n<HeightAdaptationMode>1</HeightAdaptationMode>\r\n</i>\r\n"
    )


def group(name: str, ident: int, groups: str, dummies: str) -> str:
    return (
        f"<i><hasValue>1</hasValue>\r\n<Name>{name}</Name>\r\n<Groups>{groups}</Groups>\r\n"
        f"<Dummies>{dummies}</Dummies>\r\n<Id>{ident}</Id>\r\n</i>\r\n"
    )


def fc_bytes() -> bytes:
    inner = group("inner", 6, "", dummy("inner_0", 5, ("1", "0", "2"), "0.5"))
    outer = group(
        "outer",
        7,
        inner,
        dummy("outer_0", 1, ("0", "0", "0"), "0")
        + dummy("outer_1", 2, ("1.5", "0.25", "-2"), "1.25")
        + dummy("outer_2", 3, ("3", "0", "1"), "0"),
    )
    step = (
        "<i><hasValue>1</hasValue>\r\n<elementType>0</elementType>\r\n<WalkSequence>7</WalkSequence>\r\n"
        "<StartDummyId>1</StartDummyId>\r\n<TargetDummyId>2</TargetDummyId>\r\n"
        "<StartDummy>outer_0</StartDummy>\r\n<TargetDummy>outer_1</TargetDummy>\r\n"
        "<StartDummyId>1</StartDummyId>\r\n<TargetDummyId>2</TargetDummyId>\r\n</i>\r\n"
    )
    config = (
        "<i><hasValue>1</hasValue>\r\n<MainObject>0</MainObject>\r\n<SequenceDefinitions><i><hasValue>1</hasValue>\r\n"
        f"<Loop0><hasValue>1</hasValue>\r\n<ElementContainer><Elements>{step}</Elements>\r\n</ElementContainer>\r\n"
        "</Loop0>\r\n</i>\r\n</SequenceDefinitions>\r\n</i>\r\n"
    )
    body = (
        f"<DummyRoot><hasValue>1</hasValue>\r\n<Name></Name>\r\n<Groups>{outer}</Groups>\r\n<Id>8</Id>\r\n</DummyRoot>\r\n"
        f"<IdCounter>9</IdCounter>\r\n<FeedbackDefinition><FeedbackConfigs>{config}</FeedbackConfigs>\r\n"
        "</FeedbackDefinition>\r\n"
    )
    return body.encode("latin-1")


def new_ctx() -> Iterator[BuildContext]:
    collection = bpy.data.collections.new("T25")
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


def extract_element(ctx: BuildContext, fb: bpy.types.Object) -> Element:
    ectx = ExtractContext(registry=ctx.registry, mappers=ctx.mappers, settings=ctx.settings, depsgraph=None)
    return ctx.mappers.get("FC_FILE").extract(fb, ectx)


def extract(ctx: BuildContext, fb: bpy.types.Object, doc: AssetDocument) -> bytes:
    root = extract_element(ctx, fb)
    return CODEC.write(AssetDocument(FileType.FC, root, doc.float_style, doc.preamble))


def find(fb: bpy.types.Object, name: str) -> bpy.types.Object:
    stack = list(fb.children)
    while stack:
        o = stack.pop()
        if o.name == name:
            return o
        stack.extend(o.children)
    raise AssertionError(name)


def walk(e: Element) -> Iterator[Element]:
    yield e
    for cl in e.lists:
        for i in cl.items:
            yield from walk(i)


def test_round_trip_and_tree(ctx: BuildContext) -> None:
    data = fc_bytes()
    fb, doc = build_fc(ctx, data)
    assert fb.anno.kind == kinds.FEEDBACK_GROUP and fb.name == "Feedback"
    d = find(fb, "outer_1")
    assert d.anno.kind == kinds.DUMMY and d.empty_display_type == "PLAIN_AXES"
    assert tuple(d.lock_rotation) == (True, True, False)
    assert find(fb, "inner").parent.name == "outer"
    assert find(fb, "DummyRoot").anno.kind == kinds.DUMMY_GROUP
    assert extract(ctx, fb, doc) == data


def test_rename_updates_reference(ctx: BuildContext) -> None:
    fb, doc = build_fc(ctx, fc_bytes())
    find(fb, "outer_1").anno.element.fields["Name"].string_value = "renamed"
    out = extract(ctx, fb, doc)
    assert b"<TargetDummy>renamed</TargetDummy>" in out
    assert b"<TargetDummy>outer_1" not in out


def test_move_only_changes_position(ctx: BuildContext) -> None:
    data = fc_bytes()
    fb, doc = build_fc(ctx, data)
    d = find(fb, "outer_2")
    d.location = (d.location.x + 1.0, d.location.y, d.location.z)
    bpy.context.view_layer.update()
    out = extract(ctx, fb, doc)
    assert out != data
    assert out.replace(b"<x>4</x>", b"<x>3</x>") == data


def test_delete_referenced_dummy(ctx: BuildContext) -> None:
    fb, _doc = build_fc(ctx, fc_bytes())
    bpy.data.objects.remove(find(fb, "outer_1"))
    step = next(e for e in walk(extract_element(ctx, fb)) if e.spec == "FC_Step")
    assert step.value("TargetDummy") == ElementRef()


def test_id_counter_and_raw_copies(ctx: BuildContext) -> None:
    fb, doc = build_fc(ctx, fc_bytes())
    find(fb, "outer_0").anno.element.fields["Id"].int_value = 20
    out = extract(ctx, fb, doc)
    assert b"<IdCounter>20</IdCounter>" in out
    assert out.count(b"<StartDummyId>20</StartDummyId>") == 2


@pytest.mark.corpus
def test_corpus_sample(corpus_sample) -> None:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    files = list((game / "data" / "base" / "graphics").rglob("*.fc"))
    random.Random(25).shuffle(files)
    files = [f for f in files if f.stat().st_size <= MAX_CORPUS_BYTES]
    sample = corpus_sample(files, light=4, full=30)
    same = 0
    for f in sample:
        data = f.read_bytes()
        gen = new_ctx()
        one = next(gen)
        fb, doc = build_fc(one, data)
        out = extract(one, fb, doc)
        gen.close()
        bpy.data.orphans_purge(do_recursive=True)
        same += out == data
        if out != data:
            print("CORPUS_DIFF", f.name, flush=True)
    print(f"CORPUS fc identical {same}/{len(sample)}")
    assert same == len(sample)


def large_fc_bytes(dummies: int) -> bytes:
    """A synthetic fc with many dummies and as many walk steps referencing them (stresses defer_ref)."""
    items = "".join(dummy(f"d{i}", i + 1, ("1", "0", "2"), "0.5") for i in range(dummies))
    steps = "".join(
        "<i><hasValue>1</hasValue>\r\n<elementType>0</elementType>\r\n<WalkSequence>7</WalkSequence>\r\n"
        f"<StartDummyId>{i + 1}</StartDummyId>\r\n<TargetDummyId>{(i + 1) % dummies + 1}</TargetDummyId>\r\n"
        f"<StartDummy>d{i}</StartDummy>\r\n<TargetDummy>d{(i + 1) % dummies}</TargetDummy>\r\n"
        f"<StartDummyId>{i + 1}</StartDummyId>\r\n<TargetDummyId>{(i + 1) % dummies + 1}</TargetDummyId>\r\n</i>\r\n"
        for i in range(dummies)
    )
    config = (
        "<i><hasValue>1</hasValue>\r\n<MainObject>0</MainObject>\r\n<SequenceDefinitions><i><hasValue>1</hasValue>\r\n"
        f"<Loop0><hasValue>1</hasValue>\r\n<ElementContainer><Elements>{steps}</Elements>\r\n</ElementContainer>\r\n"
        "</Loop0>\r\n</i>\r\n</SequenceDefinitions>\r\n</i>\r\n"
    )
    body = (
        f"<DummyRoot><hasValue>1</hasValue>\r\n<Name></Name>\r\n<Groups></Groups>\r\n<Dummies>{items}</Dummies>\r\n"
        f"<Id>{dummies + 1}</Id>\r\n</DummyRoot>\r\n<IdCounter>{dummies + 2}</IdCounter>\r\n"
        f"<FeedbackDefinition><FeedbackConfigs>{config}</FeedbackConfigs>\r\n</FeedbackDefinition>\r\n"
    )
    return body.encode("latin-1")


def test_large_fc_builds_in_seconds(ctx: BuildContext) -> None:
    data = large_fc_bytes(1500)
    start = time.perf_counter()
    fb, doc = build_fc(ctx, data)
    elapsed = time.perf_counter() - start
    assert elapsed < 30, f"build of a large fc took {elapsed:.1f}s (quadratic?)"
    assert extract(ctx, fb, doc) == data


@pytest.mark.corpus
def test_coliseum_small_builds_in_seconds(ctx: BuildContext) -> None:
    game = Path(os.environ.get("ANNO117_GAME_DIR", r"D:\Anno-Modding\Anno 117"))
    files = list((game / "data").rglob("coliseum_small.fc"))
    if not files:
        pytest.skip("coliseum_small.fc not available")
    data = files[0].read_bytes()
    start = time.perf_counter()
    fb, doc = build_fc(ctx, data)
    elapsed = time.perf_counter() - start
    assert elapsed < 30, f"coliseum_small.fc build took {elapsed:.1f}s"
    assert extract(ctx, fb, doc) == data
