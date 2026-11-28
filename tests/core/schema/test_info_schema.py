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
from anno117_tools.core.domain.element import Element
from anno117_tools.core.schema.field_spec import FieldKind, VectorStyle
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.tagtree.tag_reader import read_tree
from anno117_tools.core.tagtree.tag_style import TagStyle, apply_style
from anno117_tools.core.tagtree.tag_writer import write_tree
from anno117_tools.core.tagtree.tree_compare import CompareLevel, compare_bytes

REG = SchemaRegistry.load_default()
CODEC = ElementCodec(REG)

SAMPLE = """<Info>
  <BoundingBox>
    <Name>BoundingBox</Name>
    <Position>
      <yf>1.5</yf>
      <xf>0.25</xf>
      <zf>0</zf>
    </Position>
    <Rotation>
      <xf>0</xf>
      <yf>0</yf>
      <zf>0</zf>
      <wf>1</wf>
    </Rotation>
    <Extents>
      <xf>4</xf>
      <yf>2.5</yf>
      <zf>5</zf>
    </Extents>
  </BoundingBox>
  <DisableFeedbackArea>0</DisableFeedbackArea>
  <BuildBlocker>
    <Position>
      <xf>-3.5</xf>
    </Position>
    <Position>
      <zf>4.5</zf>
    </Position>
    <Position>
      <zf>-4.5</zf>
      <xf>3.5</xf>
    </Position>
  </BuildBlocker>
  <PathBlocker>
    <Position>
      <xf>1</xf>
      <zf>2</zf>
    </Position>
  </PathBlocker>
  <VersionNumber>2.0.1.2</VersionNumber>
  <MeshHeightmap>
    <StartPos>
      <x>-1</x>
      <y>-4</y>
    </StartPos>
    <StepSize>
      <x>0.125</x>
      <y>0.125</y>
    </StepSize>
    <MaxHeight>0.4</MaxHeight>
    <Heightmap>
      <Width>3</Width>
      <Height>1</Height>
      <Map>
        <i />
        <i>
          <Height>0.25</Height>
        </i>
        <i>
          <Height>0.5</Height>
          <Transform>
            <Flags>1</Flags>
            <Pivot>
              <xf>0</xf>
              <yf>1</yf>
              <zf>0</zf>
            </Pivot>
          </Transform>
        </i>
      </Map>
    </Heightmap>
  </MeshHeightmap>
  <Unknown>1</Unknown>
</Info>
""".replace("\n", "\r\n").encode("latin-1")


def roundtrip(data: bytes) -> tuple[Element, bytes]:
    """Decode the <Info> node leniently and encode it again in ifo style."""
    tree = read_tree(data)
    info = tree.find("Info")
    assert info is not None
    ctx = DecodeContext(float_style=FloatStyle.SHORTEST, lenient_shape=True)
    element = CODEC.decode(info, REG.spec("IFO_FILE"), ctx)
    node = CODEC.encode(element, EncodeContext(float_style=FloatStyle.SHORTEST, empty_when_blank=True))
    tree.children = [node]
    apply_style(tree, TagStyle.IFO)
    return element, write_tree(tree)


def test_registry_is_consistent() -> None:
    assert REG.validate() == []
    assert REG.root_spec(FileType.IFO).name == "IFO_FILE"


def test_root_lists_and_fields() -> None:
    root = REG.spec("IFO_FILE")
    assert root.tag == "Info"
    keys = {lst.key: lst for lst in root.lists}
    for tag in (
        "BoundingBox",
        "MeshBoundingBox",
        "BuildBlocker",
        "PriorityFeedbackBlocker",
        "PathBlocker",
        "CreateFeedbackBlockingAsInverseFromFeedback",
        "MeshHeightmap",
        "Sequence",
        "Dummy",
        "IntersectBox",
    ):
        assert not keys[tag].container
        assert keys[tag].item_specs == (f"IFO_{tag}",)
    assert "VersionNumber" in {f.key for f in root.fields}


def test_blocker_points_have_optional_components() -> None:
    blocker = REG.spec("IFO_BuildBlocker")
    assert blocker.lists[0].key == "Position"
    assert blocker.lists[0].item_specs == ("IFO_BuildBlocker_Position",)
    point = REG.spec("IFO_BuildBlocker_Position")
    fields = {f.key: f for f in point.fields}
    assert set(fields) == {"xf", "yf", "zf"}
    assert all(f.kind == FieldKind.FLOAT and f.optional for f in fields.values())


@pytest.mark.parametrize("name", ["IFO_PriorityFeedbackBlocker", "IFO_PathBlocker", "IFO_UnevenBlocker"])
def test_other_blockers_are_point_lists(name: str) -> None:
    assert REG.spec(name).lists[0].item_specs == (f"{name}_Position",)


def test_box_vectors_are_nested_with_optional_components() -> None:
    box = REG.spec("IFO_BoundingBox")
    position = next(f for f in box.fields if f.key == "Position")
    assert position.kind == FieldKind.VECTOR and position.vector_style == VectorStyle.NESTED
    assert {"xf", "yf", "zf"} <= set(position.components)
    extents = next(f for f in REG.spec("IFO_IntersectBox").fields if f.key == "Extents")
    assert extents.components == ("xf", "yf", "zf")


def test_heightmap_schema() -> None:
    heightmap = REG.spec("IFO_MeshHeightmap")
    fields = {f.key: f for f in heightmap.fields}
    assert fields["StartPos"].components == ("x", "y") and fields["StepSize"].components == ("x", "y")
    assert fields["MaxHeight"].kind == FieldKind.FLOAT
    grid = REG.spec(heightmap.lists[0].item_specs[0])
    assert {f.key for f in grid.fields} == {"Width", "Height"}
    assert grid.lists[0].key == "Map" and grid.lists[0].container
    cell = REG.spec("IFO_HeightmapCell")
    assert cell.tag == "i"
    height = cell.fields[0]
    assert (height.key, height.kind, height.optional) == ("Height", FieldKind.FLOAT, True)
    assert cell.lists[0].item_specs == ("IFO_HeightmapCell_Transform",)
    assert {f.key for f in REG.spec("IFO_HeightmapCell_Transform").fields} == {"Flags", "Pivot"}


def test_synthetic_roundtrip_keeps_absent_components_and_unknown_tags() -> None:
    element, out = roundtrip(SAMPLE)
    assert compare_bytes(SAMPLE, out).level <= CompareLevel.EQUIVALENT
    blocker = element.items("BuildBlocker")[0]
    points = blocker.items("Position")
    assert [tuple(f.key for f in p.fields) for p in points] == [("xf",), ("zf",), ("zf", "xf")]
    assert [p.value("xf") for p in points] == [-3.5, None, 3.5]
    assert element.items("PathBlocker")[0].items("Position")[0].value("zf") == 2.0
    assert element.value("VersionNumber") == "2.0.1.2"
    assert any(b"<Unknown>" in raw.data for raw in element.raw)
    position = element.items("BoundingBox")[0].value("Position")
    assert isinstance(position, tuple) and position[-3:] == (0.25, 1.5, 0.0)  # xf, yf, zf (x/y/z are legacy)


def test_synthetic_heightmap_cells_roundtrip() -> None:
    element, out = roundtrip(SAMPLE)
    grid = element.items("MeshHeightmap")[0].items("Heightmap")[0]
    cells = grid.items("Map")
    assert [c.value("Height") for c in cells] == [None, 0.25, 0.5]
    assert cells[2].items("Transform")[0].value("Flags") == 1
    assert b"<i />" in out


def _sample_files(ext: str, count: int, seed: int) -> list[Path]:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    files = sorted(game.joinpath("data").rglob(f"*.{ext}"))
    random.Random(seed).shuffle(files)
    return [f for f in files if f.stat().st_size < 3_000_000][:count]


@pytest.mark.corpus
def test_corpus_roundtrip_ifo_equivalent() -> None:
    levels: collections.Counter[str] = collections.Counter()
    raw_tags: collections.Counter[str] = collections.Counter()
    worst: list[str] = []
    for path in _sample_files("ifo", 200, 16):
        data = path.read_bytes()
        element, out = roundtrip(data)
        level = compare_bytes(data, out).level
        levels[level.name] += 1
        if level > CompareLevel.EQUIVALENT:
            worst.append(str(path))
        stack = [element]
        while stack:
            current = stack.pop()
            for fragment in current.raw:
                match = re.match(rb"\s*<([^>/\s]+)", fragment.data)
                raw_tags[f"{current.spec}.{match.group(1).decode('latin-1') if match else '?'}"] += 1
            stack.extend(item for child in current.lists for item in child.items)
    assert not worst, (dict(levels), worst[:3], raw_tags.most_common(8))
