from __future__ import annotations

from typing import Any

from anno117_tools.core.tagtree.tag_reader import read_tree
from tools.schema_gen.cfg_classifier import CfgClassifier
from tools.schema_gen.emit import dumps_schema, emit_schema
from tools.schema_gen.scanner import SpecStats, StatsTable, leaf_facts, merge_tables, scan_tree


def _tags(text: str) -> bytes:
    return text.replace("\n", "\r\n").encode("latin-1")


def _scan(*files: str) -> StatsTable:
    table: StatsTable = {}
    for text in files:
        scan_tree(read_tree(_tags(text)), CfgClassifier(), table)
    return table


def _schema(*files: str) -> tuple[dict[str, Any], dict[str, Any]]:
    return emit_schema(_scan(*files), CfgClassifier())


def _entries(doc: dict[str, Any], spec: str) -> dict[str, dict[str, Any]]:
    return {e.get("field") or e["list"]: e for e in doc["elements"][spec]["entries"]}


def _keys(doc: dict[str, Any], spec: str) -> list[str]:
    return [e.get("field") or e["list"] for e in doc["elements"][spec]["entries"]]


MAIN_A = """<Config>
<ConfigType>MAIN</ConfigType>
<RenderPropertyFlags>130000000</RenderPropertyFlags>
<Center.x>1</Center.x>
<Center.y>2.5</Center.y>
<Center.z>-0</Center.z>
<AABBMin>
<x>1</x>
<y>2</y>
<z>3</z>
</AABBMin>
<Models>
<Config>
<ConfigType>MODEL</ConfigType>
<Name>roof</Name>
<FileName>data/a/roof.rdm</FileName>
<Flag>1</Flag>
<Odd.x>1</Odd.x>
<Odd.y>2</Odd.y>
</Config>
</Models>
<Sequences>
<Config>
<ConfigType>SEQUENCE</ConfigType>
<Track>
<TrackID>0</TrackID>
<TrackElement>
<Type>0</Type>
</TrackElement>
</Track>
<Track>
<TrackID>1</TrackID>
</Track>
</Config>
</Sequences>
<Colors>
<Count>1</Count>
<Color0.r>1</Color0.r>
</Colors>
</Config>
"""

MAIN_B = """<Config>
<ConfigType>MAIN</ConfigType>
<Center.x>1</Center.x>
<Center.y>2</Center.y>
<Center.z>3</Center.z>
<Models>
<Config>
<ConfigType>MODEL</ConfigType>
<Name>wall</Name>
<Flag>0</Flag>
<Odd.x>1</Odd.x>
</Config>
</Models>
</Config>
"""


def test_root_lists_main() -> None:
    doc, _ = _schema(MAIN_A)
    root = doc["elements"]["CFG_FILE"]
    assert root["tag"] == "" and root["config_type"] is None
    assert root["entries"] == [{"list": "Config", "container": False, "item_tag": "Config", "item_specs": ["MAIN"]}]


def test_flat_vector_grouping() -> None:
    doc, _ = _schema(MAIN_A, MAIN_B)
    center = _entries(doc, "MAIN")["Center"]
    assert center == {
        "field": "Center",
        "kind": "VECTOR",
        "components": ["x", "y", "z"],
        "style": "FLAT",
        "optional": False,
    }


def test_flat_vector_inconsistent_components_stay_scalars() -> None:
    doc, _ = _schema(MAIN_A, MAIN_B)
    model = _entries(doc, "MODEL")
    assert "Odd" not in model
    assert model["Odd.x"]["kind"] == "BOOL"
    assert model["Odd.y"]["kind"] == "INT"


def test_nested_vector() -> None:
    doc, _ = _schema(MAIN_A)
    assert _entries(doc, "MAIN")["AABBMin"] == {
        "field": "AABBMin",
        "kind": "VECTOR",
        "components": ["x", "y", "z"],
        "style": "NESTED",
        "optional": False,
    }


def test_structured_child_left_raw() -> None:
    doc, report = _schema(MAIN_A)
    assert "Colors" not in _entries(doc, "MAIN")
    assert report["raw"]["MAIN.Colors"][0] == 1


def test_list_detection() -> None:
    doc, _ = _schema(MAIN_A)
    main = _entries(doc, "MAIN")
    assert main["Models"] == {"list": "Models", "container": True, "item_tag": "Config", "item_specs": ["MODEL"]}
    seq = _entries(doc, "SEQUENCE")
    assert seq["Track"] == {"list": "Track", "container": False, "item_tag": "Track", "item_specs": ["SEQUENCE_Track"]}
    # TrackElement occurs once per Track: not repeated, structured, not a vector -> raw
    assert "TrackElement" not in _entries(doc, "SEQUENCE_Track")
    assert doc["elements"]["SEQUENCE_Track"]["tag"] == "Track"
    assert doc["elements"]["MODEL"]["config_type"] == "MODEL"


def test_kinds_and_overrides() -> None:
    doc, _ = _schema(MAIN_A, MAIN_B)
    model = _entries(doc, "MODEL")
    assert model["Name"]["kind"] == "STRING"
    assert model["Flag"]["kind"] == "BOOL"
    assert model["FileName"] == {"field": "FileName", "kind": "PATH", "path_role": "rdm"}
    assert _entries(doc, "MAIN")["RenderPropertyFlags"]["kind"] == "INT"


def test_heading() -> None:
    doc, _ = _schema(
        """<Config>
<ConfigType>MAIN</ConfigType>
<Models>
<Config>
<ConfigType>MODEL</ConfigType>
<Materials>
<Config>
<ConfigType>MATERIAL</ConfigType>
<Common [ModelCommon]>Common [ModelCommon]</Common [ModelCommon]>
<DistanceScaleStartDistance;>1.5</DistanceScaleStartDistance;>
</Config>
</Materials>
</Config>
</Models>
</Config>
"""
    )
    mat = doc["elements"]["MATERIAL"]
    assert mat["keep_order"] is True
    fields = _entries(doc, "MATERIAL")
    assert fields["Common [ModelCommon]"]["kind"] == "HEADING"
    assert fields["DistanceScaleStartDistance;"]["kind"] == "FLOAT"


def test_order_sort_and_optional() -> None:
    a = "<Config>\n<ConfigType>MAIN</ConfigType>\n<A>1</A>\n<C>1</C>\n</Config>\n"
    b = "<Config>\n<ConfigType>MAIN</ConfigType>\n<B>1</B>\n<C>1</C>\n<D>x</D>\n</Config>\n"
    c = "<Config>\n<ConfigType>MAIN</ConfigType>\n<A>1</A>\n<B>2</B>\n</Config>\n"
    doc, _ = _schema(a, b, c)
    assert _keys(doc, "MAIN") == ["ConfigType", "A", "B", "C", "D"]
    main = _entries(doc, "MAIN")
    assert main["ConfigType"]["optional"] is False
    assert "optional" not in main["A"]
    assert main["B"]["kind"] == "INT"


def test_order_cycle_is_resolved() -> None:
    a = "<Config>\n<ConfigType>MAIN</ConfigType>\n<A>1</A>\n<B>1</B>\n</Config>\n"
    b = "<Config>\n<ConfigType>MAIN</ConfigType>\n<B>1</B>\n<A>1</A>\n</Config>\n"
    doc, _ = _schema(a, b)
    assert sorted(_keys(doc, "MAIN")) == ["A", "B", "ConfigType"]


def test_repeated_leaf_stays_raw() -> None:
    doc, report = _schema("<Config>\n<ConfigType>MAIN</ConfigType>\n<I>1</I>\n<I>2</I>\n</Config>\n")
    assert "I" not in _entries(doc, "MAIN")
    assert "MAIN.I" in report["raw"]


def test_merge_equals_single_scan() -> None:
    together = _scan(MAIN_A, MAIN_B)
    merged = merge_tables(_scan(MAIN_A), _scan(MAIN_B))
    one = dumps_schema(emit_schema(together, CfgClassifier())[0])
    two = dumps_schema(emit_schema(merged, CfgClassifier())[0])
    assert one == two
    stats = SpecStats()
    stats.merge(together["MAIN"])
    assert stats.occurrences == 2 and stats.tag == "Config"


def test_leaf_facts() -> None:
    node = read_tree(b"<X>0</X>").children[0]
    assert leaf_facts("X", node) == ["n", "int", "b01", "float"]
    assert leaf_facts("X", read_tree(b"<X></X>").children[0]) == []
    assert "path" in leaf_facts("X", read_tree(b"<X>a/b.psd</X>").children[0])
