from __future__ import annotations

from typing import Any

import pytest

from anno117_tools.core.tagtree.tag_node import TagNode
from anno117_tools.core.tagtree.tag_reader import read_tree
from tools.schema_gen.classifier import Classifier
from tools.schema_gen.emit import emit_schema
from tools.schema_gen.fc_classifier import FcClassifier
from tools.schema_gen.ifo_classifier import IfoClassifier, is_container_node, is_vector_node
from tools.schema_gen.scanner import StatsTable, scan_tree


def node(text: str) -> TagNode:
    """Parse ``text`` and return its first child."""
    return read_tree(text.encode("latin-1")).children[0]


def schema_of(classifier: Classifier, *texts: str) -> dict[str, Any]:
    """Scan each text (its first child is the root element) and emit the schema document."""
    table: StatsTable = {}
    for text in texts:
        scan_tree(node(text), classifier, table)
    document, _report = emit_schema(table, classifier)
    return document["elements"]  # type: ignore[no-any-return]


def entry(elements: dict[str, Any], spec: str, key: str) -> dict[str, Any]:
    return next(e for e in elements[spec]["entries"] if e.get("field", e.get("list")) == key)


def test_vector_and_container_detection() -> None:
    assert is_vector_node(node("<Position><xf>1</xf><zf>2</zf></Position>"))
    assert is_vector_node(node("<StartPos><x>1</x><y>2</y></StartPos>"))
    assert not is_vector_node(node("<Heightmap><Width>1</Width><Height>2</Height></Heightmap>"))
    assert not is_vector_node(node("<Position><x>1</x><x>2</x></Position>"))
    assert not is_vector_node(node("<Dummy><Name>a</Name></Dummy>"))
    # odd nodes of a known vector tag (legacy x/xf mix, Direction) still count
    assert is_vector_node(node("<Rotation><x>1</x><Direction>0</Direction><xf>1</xf></Rotation>"))
    assert is_container_node(node("<Map><i /><i><Height>1</Height></i></Map>"))
    assert not is_container_node(node("<Map><a>1</a></Map>"))


def test_ifo_item_specs_and_names() -> None:
    cls = IfoClassifier()
    assert cls.item_spec("IFO_FILE", node("<BuildBlocker><Position><xf>1</xf></Position></BuildBlocker>")) == (
        "IFO_BuildBlocker"
    )
    assert cls.item_spec("IFO_BuildBlocker", node("<Position><xf>1</xf></Position>")) is None  # a vector
    assert cls.item_spec("IFO_FILE", node("<VersionNumber>1</VersionNumber>")) is None
    assert cls.item_spec("IFO_FILE", node("<Empty />")) is None
    assert cls.item_spec("IFO_BoundingBox", node("<Transform><Flags>0</Flags></Transform>")) == (
        "IFO_BoundingBox_Transform"
    )
    assert cls.item_spec("IFO_X", node("<Map><i /></Map>")) is None
    assert cls.container_item_spec("IFO_MeshHeightmap_Heightmap", "Map", node("<i />")) == "IFO_HeightmapCell"
    assert cls.container_item_spec("IFO_X", "Map", node("<i>5</i>")) is None
    assert cls.container_item_spec("IFO_X", "Map", node("<j />")) is None


def test_ifo_rules() -> None:
    cls = IfoClassifier()
    assert cls.keep_raw("IFO_FeedbackArea_XZ", "Data") and cls.keep_raw("IFO_FeedbackArea_AQ", "Data")
    assert cls.keep_raw("IFO_BoundingBox_Transformer", "BBoxCenter")
    assert not cls.keep_raw("IFO_BoundingBox", "Name")
    assert cls.kind_override("IFO_MeshHeightmap_Heightmap", "Height") == "INT"
    assert cls.kind_override("IFO_HeightmapCell", "Height") == "FLOAT"
    assert cls.kind_override("IFO_BuildBlocker_Position", "xf") == "FLOAT"
    assert cls.kind_override("IFO_Dummy_Transform", "Flags") == "INT"
    assert cls.kind_override("IFO_Dummy", "Name") is None
    assert cls.keep_order("IFO_BuildBlocker_Position") and not cls.keep_order("IFO_Dummy")
    assert cls.config_type(node("<A />")) is None and not cls.is_path_tag("A", "B")
    assert cls.path_role("A", "B", "rdm") == "other"


def test_fc_names_and_raw() -> None:
    cls = FcClassifier()
    assert cls.item_spec("FC_FILE", node("<DummyRoot><Id>1</Id></DummyRoot>")) == "FC_DummyRoot"
    assert cls.item_spec("FC_SequenceDefinition", node("<Loop1><hasValue>1</hasValue></Loop1>")) == "FC_Loop"
    assert cls.item_spec("FC_Dummy", node("<Transformer><Flags>8</Flags></Transformer>")) == "FC_Dummy_Transformer"
    assert cls.container_item_spec("FC_DummyGroup", "Groups", node("<i><Id>1</Id></i>")) == "FC_DummyGroup"
    assert cls.container_item_spec("FC_ElementContainer", "Elements", node("<i><Id>1</Id></i>")) == "FC_Step"
    assert cls.container_item_spec("FC_FILE", "ActorNames", node("<i>x</i>")) is None
    assert cls.keep_raw("FC_FILE", "SplineData") and cls.keep_raw("FC_FILE", "ActorNames")
    assert cls.keep_raw("FC_FeedbackConfig", "FeedbackLoops")
    assert cls.keep_raw("FC_X_Transformer", "BBoxCenter")  # inherited ifo rule
    assert cls.kind_override("FC_Step", "elementType") == "INT"
    assert cls.kind_override("FC_Step", "SpeedFactorF") == "FLOAT"
    assert cls.kind_override("FC_Step", "ShowObject") is None
    assert not cls.keep_order("FC_Step")


IFO_A = (
    "<Info><BuildBlocker><Position><xf>1.5</xf></Position><Position><zf>2</zf><xf>3</xf></Position></BuildBlocker>"
    "<Box><Position><xf>1</xf><yf>2</yf><zf>3</zf></Position><Rotation><x>0</x><w>1</w><xf>0</xf><wf>1</wf></Rotation>"
    "</Box><VersionNumber>2.0.1</VersionNumber><VersionNumber>2.0.2</VersionNumber></Info>"
)
IFO_B = (
    "<Info><BuildBlocker><Position><xf>2.5</xf><zf>-1</zf></Position></BuildBlocker>"
    "<Box><Position><zf>3</zf></Position><Rotation><xf>0</xf><yf>0</yf><zf>0</zf><wf>1</wf></Rotation></Box>"
    "<Heightmap><Map><i /><i><Height>1</Height></i></Map><Width>2</Width></Heightmap></Info>"
)


def test_emit_ifo_blockers_vectors_and_repeated_leaves() -> None:
    elements = schema_of(IfoClassifier(), IFO_A, IFO_B, "<Info><VersionNumber>2.0.3</VersionNumber></Info>")
    assert entry(elements, "IFO_FILE", "BuildBlocker")["item_specs"] == ["IFO_BuildBlocker"]
    assert entry(elements, "IFO_BuildBlocker", "Position")["container"] is False
    assert {e["field"] for e in elements["IFO_BuildBlocker_Position"]["entries"]} == {"xf", "zf"}
    assert entry(elements, "IFO_BuildBlocker_Position", "zf").get("optional", True) is True  # missing in one point
    # a leaf repeated in some elements stays a field
    assert entry(elements, "IFO_FILE", "VersionNumber")["kind"] == "STRING"
    # components of one family are unioned, absent ones stay optional
    assert entry(elements, "IFO_Box", "Position")["components"] == ["xf", "yf", "zf"]
    assert entry(elements, "IFO_Box", "Position")["style"] == "NESTED"
    # a mixed legacy/float vector gets the combined family
    rotation = entry(elements, "IFO_Box", "Rotation")
    assert rotation["components"] == ["x", "w", "xf", "yf", "zf", "wf"]


def test_emit_container_with_empty_items() -> None:
    elements = schema_of(IfoClassifier(), IFO_B)
    heightmap = elements["IFO_Heightmap"]
    assert heightmap["entries"][0]["list"] in {"Map"}
    map_entry = entry(elements, "IFO_Heightmap", "Map")
    assert map_entry["container"] is True
    assert map_entry["item_specs"] == ["IFO_HeightmapCell"]
    assert entry(elements, "IFO_HeightmapCell", "Height")["kind"] == "FLOAT"
    assert entry(elements, "IFO_Heightmap", "Width")["kind"] == "INT"


def test_emit_fc_recursion_and_bool_words() -> None:
    text = (
        "<R><DummyRoot><hasValue>1</hasValue><Groups><i><Name>a</Name><Groups><i><Name>b</Name><Groups></Groups></i>"
        "</Groups><Id>1</Id><Flag>True</Flag></i></Groups></DummyRoot><IdCounter>1</IdCounter>"
        "<ActorNames><i>x</i></ActorNames><SplineData><k>a</k></SplineData></R>"
    )
    elements = schema_of(FcClassifier(), text)
    group = elements["FC_DummyGroup"]
    assert entry(elements, "FC_DummyGroup", "Groups")["item_specs"] == ["FC_DummyGroup"]
    assert any(e.get("field") == "Flag" and e.get("bool_words") for e in group["entries"])
    assert {e.get("field", e.get("list")) for e in elements["FC_FILE"]["entries"]} == {"DummyRoot", "IdCounter"}


def test_emit_vector_with_unrelated_children_is_not_a_vector() -> None:
    elements = schema_of(IfoClassifier(), "<Info><Thing><Position><Name>a</Name></Position></Thing></Info>")
    assert entry(elements, "IFO_Thing", "Position")["item_specs"] == ["IFO_Thing_Position"]


@pytest.mark.parametrize("tag", ["Position", "Rotation", "Extents"])
def test_vector_tags_accept_partial_nodes(tag: str) -> None:
    assert is_vector_node(node(f"<{tag}><yf>1</yf></{tag}>"))
