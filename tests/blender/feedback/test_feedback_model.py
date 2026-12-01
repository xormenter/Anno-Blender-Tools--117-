"""Feedback model reader and clip-info cache."""

from __future__ import annotations

import os
import random
import struct
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import bpy
import numpy as np
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.feedback import feedback_services
from anno117_tools.bridge.feedback.feedback_model import read_configs, read_dummies, read_splines
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.dummy_group_mapper import DummyGroupMapper
from anno117_tools.bridge.mapping.dummy_mapper import DummyMapper
from anno117_tools.bridge.mapping.feedback_group_mapper import FeedbackGroupMapper
from anno117_tools.bridge.mapping.group_mapper import GenericGroupMapper
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.bridge.mapping.part_mapper import PartMapper
from anno117_tools.bridge.properties.field_access import set_scalar
from anno117_tools.bridge.session_state import get_session
from anno117_tools.core.codecs.document_codec import DocumentCodec
from anno117_tools.core.domain.asset_document import FileType
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.geometry.animation_clip import AnimationClip
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.infra.text_escape import escape
from anno117_tools.core.schema.field_spec import FieldKind
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem

REGISTRY = SchemaRegistry.load_default()
CODEC = DocumentCodec(REGISTRY)
CRLF = "\r\n"


def dummy(name: str, ident: int, pos: tuple[str, str, str], yaw: str) -> str:
    return (
        f"<i><hasValue>1</hasValue>{CRLF}<Name>{name}</Name>{CRLF}"
        f"<Position><x>{pos[0]}</x>{CRLF}<y>{pos[1]}</y>{CRLF}<z>{pos[2]}</z>{CRLF}</Position>{CRLF}"
        f"<Orientation><w>1</w>{CRLF}<x>0</x>{CRLF}<y>0</y>{CRLF}<z>0</z>{CRLF}</Orientation>{CRLF}"
        f"<Extents><x>0.1</x>{CRLF}<y>0.1</y>{CRLF}<z>0.1</z>{CRLF}</Extents>{CRLF}"
        f"<RotationY>{yaw}</RotationY>{CRLF}<Id>{ident}</Id>{CRLF}<HeightAdaptationMode>1</HeightAdaptationMode>{CRLF}</i>{CRLF}"
    )


def fc_bytes() -> bytes:
    inner = (
        f"<i><hasValue>1</hasValue>{CRLF}<Name>spots</Name>{CRLF}<Groups></Groups>{CRLF}<Dummies>"
        + dummy("spot_0", 5, ("1", "0", "2"), "0.5")
        + dummy("spot_1", 6, ("3", "0", "1"), "0")
        + f"</Dummies>{CRLF}<Id>7</Id>{CRLF}</i>{CRLF}"
    )
    step_walk = (
        f"<i><hasValue>1</hasValue>{CRLF}<elementType>0</elementType>{CRLF}<WalkSequence>7</WalkSequence>{CRLF}"
        f"<StartDummyId>5</StartDummyId>{CRLF}<TargetDummyId>6</TargetDummyId>{CRLF}"
        f"<StartDummy>spot_0</StartDummy>{CRLF}<TargetDummy>spot_1</TargetDummy>{CRLF}</i>{CRLF}"
    )
    step_wait = (
        f"<i><hasValue>1</hasValue>{CRLF}<elementType>2</elementType>{CRLF}<MinTime>500</MinTime>{CRLF}</i>{CRLF}"
    )
    branch = (
        f"<i><hasValue>1</hasValue>{CRLF}<elementType>3</elementType>{CRLF}<BranchList>"
        f"<i><pair1>60</pair1><pair2><hasValue>1</hasValue><Elements>{step_wait}</Elements></pair2></i>"
        f"<i><pair1>100</pair1><pair2><hasValue>1</hasValue><Elements></Elements></pair2></i>"
        f"</BranchList></i>{CRLF}"
    )
    loop = (
        f"<hasValue>1</hasValue>{CRLF}<DefaultState><DummyName>spot_0</DummyName>{CRLF}<DummyId>5</DummyId>{CRLF}"
        f"<SequenceID>1</SequenceID>{CRLF}<ForceSequenceRestart>0</ForceSequenceRestart>{CRLF}<Visible>1</Visible>{CRLF}"
        f"<FadeVisibility>0</FadeVisibility>{CRLF}<ResetToDefaultEveryLoop>1</ResetToDefaultEveryLoop>{CRLF}"
        f"<StartDummyGroup>spots</StartDummyGroup>{CRLF}</DefaultState>{CRLF}"
        f"<ElementContainer><Elements>{step_walk}{branch}</Elements></ElementContainer>{CRLF}"
    )
    config = (
        f"<i><hasValue>1</hasValue>{CRLF}<AssetVariationList><GuidVariationList>CDATA["
        "\x08\x00\x00\x007K\x00\x00\xff\xff\xff\xff]</GuidVariationList><AssetGroupNames></AssetGroupNames></AssetVariationList>"
        f"<MainObject>0</MainObject>{CRLF}<FeedbackLoops><k>1</k>{CRLF}<v>0</v>{CRLF}</FeedbackLoops>"
        f"<SequenceDefinitions><i><hasValue>1</hasValue>{CRLF}<Loop0>{loop}</Loop0>{CRLF}</i>{CRLF}</SequenceDefinitions>"
        f"<IgnoreRootObjectXZRotation>1</IgnoreRootObjectXZRotation>{CRLF}<IsAlwaysVisibleActor>0</IsAlwaysVisibleActor>{CRLF}"
        f"<ApplyScaleToMovementSpeed>1</ApplyScaleToMovementSpeed>{CRLF}<ActorCount>3</ActorCount>{CRLF}"
        f"<MaxActorCount>3</MaxActorCount>{CRLF}<CreateChance>40</CreateChance>{CRLF}<BoneLink>NoLink</BoneLink>{CRLF}"
        f"<RenderFlags>0</RenderFlags>{CRLF}<MultiplyActorByDummyCount>spots</MultiplyActorByDummyCount>{CRLF}"
        f"<IgnoreForceActorVariation>0</IgnoreForceActorVariation>{CRLF}<IgnoreDistanceScale>0</IgnoreDistanceScale>{CRLF}<Description></Description>{CRLF}"
        f"</i>{CRLF}"
    )
    body = (
        f"<DummyRoot><hasValue>1</hasValue>{CRLF}<Name></Name>{CRLF}<Groups>{inner}</Groups>{CRLF}<Id>8</Id>{CRLF}</DummyRoot>{CRLF}"
        f"<IdCounter>9</IdCounter>{CRLF}<FeedbackDefinition><FeedbackConfigs>{config}</FeedbackConfigs>{CRLF}"
        "<ValidSequenceIDs>CDATA[\x00\x00\x00\x00]</ValidSequenceIDs></FeedbackDefinition>" + CRLF
    )
    return body.encode("latin-1")


@pytest.fixture
def ctx() -> Iterator[BuildContext]:
    collection = bpy.data.collections.new("T_fbmodel")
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


def build_fc(ctx: BuildContext, data: bytes) -> bpy.types.Object:
    doc = CODEC.read(data, FileType.FC)
    root = bpy.data.objects.new("asset", None)
    ctx.link(root)
    root.anno.kind = kinds.ASSET
    group = ctx.mappers.get("FC_FILE").build(doc.root, root, ctx)
    ctx.resolve_refs()
    bpy.context.view_layer.update()
    return group


def _sub(obj: bpy.types.Object, spec: str, list_key: str, parent: int, ints: dict[str, int] | None = None) -> Any:
    sub = obj.anno.element.sub_elements.add()
    sub.spec, sub.list_key, sub.parent = spec, list_key, parent
    sub.uid = f"{spec}{len(obj.anno.element.sub_elements)}"
    for key, value in (ints or {}).items():
        set_scalar(sub.fields, key, FieldKind.INT, value)
    return sub


def test_read_configs() -> None:
    obj = bpy.data.objects.new("fb", None)
    obj.anno.kind = kinds.FEEDBACK_GROUP
    config = _sub(obj, "FC_FeedbackConfig", "FeedbackConfigs", -1, {"ActorCount": 3, "CreateChance": 40})  # 0
    config.raw.add().data = escape(b"<FeedbackLoops><k>1</k>\r\n<v>0</v>\r\n</FeedbackLoops>")
    set_scalar(config.fields, "MultiplyActorByDummyCount", FieldKind.STRING, "spots")
    owner = _sub(obj, "FC_AssetVariationList", "AssetVariationList", 0)  # 1
    body = struct.pack("<ii", 52026, -1)
    item = owner.fields.add()
    item.name, item.kind = "GuidVariationList", "BINARY"
    item.string_value = escape(struct.pack("<i", len(body)) + body)
    _sub(obj, "FC_SequenceDefinition", "SequenceDefinitions", 0)  # 2
    _sub(obj, "FC_Loop", "Loop0", 2)  # 3
    state = _sub(obj, "FC_DefaultState", "DefaultState", 3, {"Visible": 0, "ResetToDefaultEveryLoop": 1})  # 4
    set_scalar(state.fields, "StartDummyGroup", FieldKind.STRING, "spots")
    _sub(obj, "FC_ElementContainer", "ElementContainer", 3)  # 5
    walk = _sub(obj, "FC_Step", "Elements", 5, {"elementType": 0, "WalkSequence": 7})  # 6
    set_scalar(walk.fields, "TargetDummy", FieldKind.STRING, "spot_1")
    _sub(obj, "FC_Step", "Elements", 5, {"elementType": 3})  # 7
    _sub(obj, "FC_BranchItem", "BranchList", 7, {"pair1": 60})  # 8
    _sub(obj, "FC_BranchPair", "pair2", 8)  # 9
    _sub(obj, "FC_Step", "Elements", 9, {"elementType": 2, "MinTime": 500})  # 10
    _sub(obj, "FC_BranchItem", "BranchList", 7, {"pair1": 100})  # 11
    _sub(obj, "FC_BranchPair", "pair2", 11)  # 12
    (cfg,) = read_configs(obj)
    assert (cfg.key, cfg.guids) == (0, ((52026, -1),))
    assert (cfg.actor_count, cfg.create_chance, cfg.per_dummy_group) == (3, 40, "spots")
    assert cfg.loop_keys == ((1, 0),)
    (loop,) = cfg.loops
    assert (loop.start_group, loop.visible, loop.reset_every_loop) == ("spots", False, True)
    first, branch = loop.steps
    assert first.kind == 0 and first.key == 6
    assert first.fields["TargetDummy"] == "spot_1" and first.fields["WalkSequence"] == 7
    assert branch.kind == 3 and [a.threshold for a in branch.arms] == [60, 100]
    assert [s.kind for s in branch.arms[0].steps] == [2] and branch.arms[0].steps[0].fields["MinTime"] == 500
    assert branch.arms[1].steps == ()


def test_read_dummies(ctx: BuildContext) -> None:
    group = build_fc(ctx, fc_bytes())
    dummies = read_dummies(group)
    assert set(dummies) == {"spot_0", "spot_1"}
    pose = dummies["spot_0"]
    assert pose.group == "spots"
    assert pose.position == pytest.approx((1.0, 0.0, 2.0), abs=1e-4)
    assert pose.rotation_y == pytest.approx(0.5, abs=1e-4)


def test_read_splines(ctx: BuildContext) -> None:
    group = build_fc(ctx, fc_bytes())
    assert read_splines(group) == {}
    curve = bpy.data.curves.new("path", "CURVE")
    spline = curve.splines.new("POLY")
    spline.points.add(2)
    for point, xyz in zip(spline.points, [(0, 0, 0), (2, 0, 0), (4, 0, 0)], strict=True):
        point.co = (*xyz, 1.0)
    obj = bpy.data.objects.new("path", curve)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = group
    obj.anno.kind = kinds.FEEDBACK_SPLINE
    bpy.context.view_layer.update()
    try:
        points = read_splines(group)["path"]
        assert len(points) > 3
        assert points[0] == pytest.approx((0.0, 0.0, 0.0), abs=1e-4)
    finally:
        bpy.data.objects.remove(obj)
        bpy.data.curves.remove(curve)


class CountingFs:
    """In-memory file source counting reads per path."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.reads: dict[str, int] = {}

    def exists(self, path: DataPath) -> bool:
        return path.text in self.files

    def read(self, path: DataPath) -> bytes:
        self.reads[path.text] = self.reads.get(path.text, 0) + 1
        return self.files[path.text]


UNIT_CFG = b"""<Config><Models><Config><Animations><Config><FileName>data/walk.rdm</FileName></Config>
</Animations></Config></Models>
<Sequences><Config><SequenceID>5</SequenceID><Speed>2</Speed><Looped>1</Looped><Track><TrackElement><Type>0</Type>
<ModelID>0</ModelID><AnimationID>0</AnimationID></TrackElement></Track></Config></Sequences></Config>"""


def test_clip_info_caches(monkeypatch: pytest.MonkeyPatch) -> None:
    feedback_services.clear_cache()
    get_session().feedback_unit_cfgs.clear()
    get_session().feedback_clips.clear()
    times = np.array([0.0, 2.0])
    track = ("root", times, np.zeros((2, 4)), np.array([[0.0, 0.0, 0.0], [3.0, 4.0, 9.0]]))
    clip = AnimationClip("walk", 2.0, 30, (track,))
    decoded = {"calls": 0}

    def fake_read(_data: bytes) -> list[AnimationClip]:
        decoded["calls"] += 1
        return [clip]

    monkeypatch.setattr(feedback_services, "read_rdm_animations_cached", fake_read)
    fs = CountingFs({"data/unit.cfg": UNIT_CFG, "data/walk.rdm": b"x"})
    first = feedback_services.clip_info(fs, "data/unit.cfg", 5)  # type: ignore[arg-type]
    second = feedback_services.clip_info(fs, "data/unit.cfg", 5)  # type: ignore[arg-type]
    assert first == second
    assert first is not None and first.length == pytest.approx(1.0)  # 2 s clip at Speed 2
    assert first.root_speed == pytest.approx(5.0)  # 5 units of horizontal travel in 1 s
    assert fs.reads == {"data/unit.cfg": 1, "data/walk.rdm": 1} and decoded["calls"] == 1
    assert feedback_services.clip_info(fs, "data/unit.cfg", 99) == first  # type: ignore[arg-type]  # same info: fallback
    unrelated = 7 | (0x123 << 8)  # another info, no Idle to fall back to
    assert feedback_services.clip_info(fs, "data/unit.cfg", unrelated) is None  # type: ignore[arg-type]


@pytest.mark.corpus
def test_corpus_fc_reads(ctx: BuildContext, corpus_sample) -> None:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    files = [f for f in (game / "data" / "base" / "graphics").rglob("*.fc") if f.stat().st_size <= 300_000]
    random.Random(7).shuffle(files)
    read = 0
    for path in corpus_sample(files, light=3, full=15):
        group = build_fc(ctx, path.read_bytes())
        read_dummies(group)
        for config in read_configs(group):
            assert config.loops or not config.loop_keys
            read += 1
    assert read >= 0
