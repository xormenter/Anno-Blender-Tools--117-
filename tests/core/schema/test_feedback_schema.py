from __future__ import annotations

import collections
import os
import random
import re
from pathlib import Path

import pytest

from anno117_tools.core.codecs.codec_context import DecodeContext, EncodeContext
from anno117_tools.core.codecs.element_codec import ElementCodec
from anno117_tools.core.domain.asset_document import FileType, FloatStyle
from anno117_tools.core.domain.element import Element, ElementRef
from anno117_tools.core.schema.field_spec import FieldKind, VectorStyle
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.tagtree.tag_reader import read_tree
from anno117_tools.core.tagtree.tag_style import TagStyle, apply_style
from anno117_tools.core.tagtree.tag_writer import write_tree

REG = SchemaRegistry.load_default()
CODEC = ElementCodec(REG)


def lines(*parts: str) -> bytes:
    return "".join(part + "\r\n" for part in parts).encode("latin-1")


DUMMY = [
    "<i><hasValue>1</hasValue>",
    "<Name>sit_0</Name>",
    "<Position><x>-0.5</x>",
    "<y>0</y>",
    "<z>0.25</z>",
    "</Position>",
    "<Orientation><w>0.5</w>",
    "<x>-0</x>",
    "<y>0.5</y>",
    "<z>0</z>",
    "</Orientation>",
    "<Extents><x>0.1</x>",
    "<y>0.1</y>",
    "<z>0.1</z>",
    "</Extents>",
    "<RotationY>4.5</RotationY>",
    "<Id>2</Id>",
    "<HeightAdaptationMode>1</HeightAdaptationMode>",
    "<Transformer><Flags>8</Flags>",
    "<Pivot><x>0</x>",
    "<y>0</y>",
    "<z>0</z>",
    "</Pivot>",
    "</Transformer>",
    "</i>",
]
SAMPLE = lines(
    "<DummyRoot><hasValue>1</hasValue>",
    "<Name></Name>",
    "<Groups><i><hasValue>1</hasValue>",
    "<Name>outer</Name>",
    "<Groups><i><hasValue>1</hasValue>",
    "<Name>inner</Name>",
    "<Groups></Groups>",
    "<Dummies></Dummies>",
    "<Id>5</Id>",
    "</i>",
    "</Groups>",
    "<Dummies>" + DUMMY[0],
    *DUMMY[1:],
    "</Dummies>",
    "<Id>1</Id>",
    "</i>",
    "</Groups>",
    "<Dummies></Dummies>",
    "<Id>0</Id>",
    "</DummyRoot>",
    "<IdCounter>7</IdCounter>",
    "<SplineData></SplineData>",
    "<FeedbackDefinition><FeedbackConfigs><i><hasValue>1</hasValue>",
    "<AssetVariationList><GuidVariationList>CDATA[\x08\x00\x00\x007K\x00\x00\xff\xff\xff\xff]</GuidVariationList>",
    "<AssetGroupNames></AssetGroupNames>",
    "</AssetVariationList>",
    "<MainObject>0</MainObject>",
    "<FeedbackLoops><k>0</k>",
    "<v>0</v>",
    "</FeedbackLoops>",
    "<SequenceDefinitions><i><hasValue>1</hasValue>",
    "<Loop0><hasValue>1</hasValue>",
    "<DefaultState><DummyName>sit_0</DummyName>",
    "<DummyId>2</DummyId>",
    "<SequenceID>251733507</SequenceID>",
    "<ForceSequenceRestart>0</ForceSequenceRestart>",
    "<Visible>1</Visible>",
    "<FadeVisibility>0</FadeVisibility>",
    "<ResetToDefaultEveryLoop>1</ResetToDefaultEveryLoop>",
    "<StartDummyGroup>outer</StartDummyGroup>",
    "</DefaultState>",
    "<ElementContainer><Elements><i><hasValue>1</hasValue>",
    "<elementType>3</elementType>",
    "<BranchList><i><pair1>60</pair1>",
    "<pair2><hasValue>1</hasValue>",
    "<Elements><i><hasValue>1</hasValue>",
    "<elementType>6</elementType>",
    "<ShowObject>1</ShowObject>",
    "<FadingMode>2</FadingMode>",
    "<TimeOffset>20</TimeOffset>",
    "</i>",
    "</Elements>",
    "</pair2>",
    "</i>",
    "</BranchList>",
    "</i>",
    "<i><hasValue>1</hasValue>",
    "<elementType>0</elementType>",
    "<WalkSequence>100694785</WalkSequence>",
    "<SpeedFactorF>0.22</SpeedFactorF>",
    "<StartDummyId>2</StartDummyId>",
    "<TargetDummyId>2</TargetDummyId>",
    "<StartDummy>sit_0</StartDummy>",
    "<TargetDummy>sit_0</TargetDummy>",
    "<WalkFromCurrentPosition>1</WalkFromCurrentPosition>",
    "<UseTargetDummyDirection>0</UseTargetDummyDirection>",
    "<DummyGroup>CDATA[\x04\x00\x00\x00\xff\xff\xff\xff]</DummyGroup>",
    "</i>",
    "</Elements>",
    "</ElementContainer>",
    "</Loop0>",
    "</i>",
    "</SequenceDefinitions>",
    "<IgnoreRootObjectXZRotation>0</IgnoreRootObjectXZRotation>",
    "<IsAlwaysVisibleActor>0</IsAlwaysVisibleActor>",
    "<ApplyScaleToMovementSpeed>0</ApplyScaleToMovementSpeed>",
    "<ActorCount>1</ActorCount>",
    "<BoneLink>NoLink</BoneLink>",
    "<RenderFlags>0</RenderFlags>",
    "<MultiplyActorByDummyCount>outer</MultiplyActorByDummyCount>",
    "<Description></Description>",
    "</i>",
    "</FeedbackConfigs>",
    "</FeedbackDefinition>",
    "<ActorNames><i>[Root Object]</i>",
    "</ActorNames>",
)


def roundtrip(data: bytes, style: FloatStyle = FloatStyle.SHORTEST) -> tuple[Element, bytes]:
    """Decode the whole fc with the strict (byte-exact) codec and encode it again."""
    element = CODEC.decode(read_tree(data), REG.spec("FC_FILE"), DecodeContext(float_style=style))
    node = CODEC.encode(element, EncodeContext(float_style=style))
    apply_style(node, TagStyle.FC)
    return element, write_tree(node)


def test_registry_is_consistent() -> None:
    assert REG.validate() == []
    assert REG.root_spec(FileType.FC).name == "FC_FILE"


def test_root_and_element_names() -> None:
    root = REG.spec("FC_FILE")
    assert {lst.key: lst.item_specs for lst in root.lists} == {
        "DummyRoot": ("FC_DummyRoot",),
        "FeedbackDefinition": ("FC_FeedbackDefinition",),
    }
    assert "IdCounter" in {f.key for f in root.fields}
    for name in (
        "FC_DummyGroup",
        "FC_Dummy",
        "FC_FeedbackConfig",
        "FC_SequenceDefinition",
        "FC_Loop",
        "FC_DefaultState",
        "FC_Step",
        "FC_BranchItem",
    ):
        assert REG.spec(name).name == name


def test_dummy_group_is_recursive() -> None:
    lists = {lst.key: lst for lst in REG.spec("FC_DummyGroup").lists}
    assert lists["Groups"].item_specs == ("FC_DummyGroup",) and lists["Groups"].container
    assert lists["Dummies"].item_specs == ("FC_Dummy",)


def test_dummy_fields() -> None:
    fields = {f.key: f for f in REG.spec("FC_Dummy").fields}
    assert fields["Position"].components == ("x", "y", "z")
    assert fields["Orientation"].components == ("w", "x", "y", "z")
    assert fields["Orientation"].vector_style == VectorStyle.NESTED
    assert fields["Extents"].components == ("x", "y", "z")
    assert fields["RotationY"].kind == FieldKind.FLOAT
    assert fields["Id"].kind == FieldKind.INT
    assert fields["Name"].kind == FieldKind.STRING
    assert fields["HeightAdaptationMode"].enum == "HeightAdaptationMode"
    assert [row[0] for row in REG.enum("HeightAdaptationMode")] == [0, 1, 2, 3, 4]


@pytest.mark.parametrize(
    ("spec", "key", "id_field"),
    [
        ("FC_DefaultState", "DummyName", "DummyId"),
        ("FC_Step", "StartDummy", "StartDummyId"),
        ("FC_Step", "TargetDummy", "TargetDummyId"),
        ("FC_Step", "CenterDummy", "CenterDummyId"),
        ("FC_Step", "TurnToDummy", "TurnToDummyId"),
    ],
)
def test_name_ref_pairs(spec: str, key: str, id_field: str) -> None:
    fields = {f.key: f for f in REG.spec(spec).fields}
    assert fields[key].kind == FieldKind.NAME_REF
    assert fields[key].ref_list == "FC_Dummy"
    assert fields[key].ref_id_field == id_field
    assert fields[id_field].kind == FieldKind.INT


def test_group_name_refs_and_binary_fields() -> None:
    state = {f.key: f for f in REG.spec("FC_DefaultState").fields}
    assert state["StartDummyGroup"].kind == FieldKind.NAME_REF and state["StartDummyGroup"].ref_list == "FC_DummyGroup"
    multiply = next(f for f in REG.spec("FC_FeedbackConfig").fields if f.key == "MultiplyActorByDummyCount")
    assert (multiply.kind, multiply.ref_list, multiply.ref_id_field) == (FieldKind.NAME_REF, "FC_DummyGroup", None)
    step = {f.key: f for f in REG.spec("FC_Step").fields}
    assert step["DummyGroup"].kind == FieldKind.BINARY and step["m_SequenceIds"].kind == FieldKind.BINARY
    guid = next(f for f in REG.spec("FC_AssetVariationList").fields if f.key == "GuidVariationList")
    assert guid.kind == FieldKind.BINARY


def test_sequence_ids_are_plain_ints() -> None:
    step = {f.key: f for f in REG.spec("FC_Step").fields}
    for key in ("m_IdleSequenceID", "WalkSequence", "TurnSequence"):
        assert step[key].kind == FieldKind.INT and step[key].enum is None
    state = {f.key: f for f in REG.spec("FC_DefaultState").fields}
    assert state["SequenceID"].kind == FieldKind.INT and state["SequenceID"].enum is None


def test_step_type_enum() -> None:
    step = {f.key: f for f in REG.spec("FC_Step").fields}
    assert step["elementType"].enum == "FcStepType"
    assert 12 in [row[0] for row in REG.enum("FcStepType")]
    assert all(f.optional for key, f in step.items() if key not in ("hasValue", "elementType"))


def test_synthetic_roundtrip_is_byte_exact() -> None:
    element, out = roundtrip(SAMPLE)
    assert out == SAMPLE
    root = element.items("DummyRoot")[0]
    outer = root.items("Groups")[0]
    inner = outer.items("Groups")[0]
    assert (outer.value("Name"), inner.value("Name"), inner.value("Id")) == ("outer", "inner", 5)
    dummy = outer.items("Dummies")[0]
    assert dummy.value("Orientation") == (0.5, -0.0, 0.5, 0.0)
    assert dummy.value("HeightAdaptationMode") == 1


def test_synthetic_steps_and_references() -> None:
    element, _ = roundtrip(SAMPLE)
    config = element.items("FeedbackDefinition")[0].items("FeedbackConfigs")[0]
    loop = config.items("SequenceDefinitions")[0].items("Loop0")[0]
    state = loop.items("DefaultState")[0]
    assert state.value("DummyName") == ElementRef(unresolved_name="sit_0")
    steps = loop.items("ElementContainer")[0].items("Elements")
    assert [s.value("elementType") for s in steps] == [3, 0]
    branch = steps[0].items("BranchList")[0]
    assert branch.value("pair1") == 60
    assert branch.items("pair2")[0].items("Elements")[0].value("ShowObject") == 1
    assert steps[1].value("DummyGroup") == b"\xff\xff\xff\xff"  # payload without the length prefix
    assert any(b"<ActorNames>" in raw.data for raw in element.raw)  # ActorNames and SplineData stay raw
    assert any(b"<SplineData>" in raw.data for raw in element.raw)


def _sample_files(ext: str, count: int, seed: int) -> list[Path]:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    files = sorted(game.joinpath("data").rglob(f"*.{ext}"))
    random.Random(seed).shuffle(files)
    return files[:count]


@pytest.mark.corpus
def test_corpus_roundtrip_fc_identical() -> None:
    raw_tags: collections.Counter[str] = collections.Counter()
    different: list[str] = []
    for path in _sample_files("fc", 200, 16):
        data = path.read_bytes()
        element, out = roundtrip(data)
        if out != data:
            element, out = roundtrip(data, FloatStyle.FIXED6)
        if out != data:
            different.append(str(path))
        stack = [element]
        while stack:
            current = stack.pop()
            for fragment in current.raw:
                match = re.match(rb"\s*<([^>/\s]+)", fragment.data)
                raw_tags[f"{current.spec}.{match.group(1).decode('latin-1') if match else '?'}"] += 1
            stack.extend(item for child in current.lists for item in child.items)
    assert not different, (different[:3], raw_tags.most_common(8))
