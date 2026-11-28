from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.core.domain.asset_document import AssetDocument, FileType, FloatStyle, ModelAsset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import ChildList, Element, ElementRef, FieldValue, RawFragment
from anno117_tools.core.domain.transform import Transform
from anno117_tools.core.domain.uid import new_uid
from anno117_tools.core.errors import AnnoError, ReadError, WriteError
from anno117_tools.core.geometry.mesh_arrays import MeshArrays, Submesh
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.schema.element_spec import RAW_SPEC_NAME, ElementSpec
from anno117_tools.core.schema.field_spec import FieldKind, FieldSpec, VectorStyle
from anno117_tools.core.schema.list_spec import ListSpec
from anno117_tools.core.tagtree.tag_node import TagNode
from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.core.vfs.file_source import FileStat


def test_errors() -> None:
    err = ReadError("bad", path="a/b.cfg", uid="u")
    assert isinstance(err, AnnoError)
    assert str(err) == "bad [a/b.cfg]"
    assert str(WriteError("x")) == "x"
    assert err.uid == "u"


def test_element_helpers() -> None:
    child = Element("MODEL", "c")
    el = Element("MAIN", new_uid(), fields=(FieldValue("Name", "a"),))
    el = el.with_field(FieldValue("Name", "b")).with_field(FieldValue("X", 1))
    assert el.value("Name") == "b"
    assert el.value("Missing", 5) == 5
    assert el.field("X") == FieldValue("X", 1)
    assert el.without_field("X").field("X") is None
    el = el.with_items("Models", (child,)).with_items("Models", (child, child))
    assert len(el.items("Models")) == 2
    assert el.items("Nope") == ()
    assert el.has_list("Models") and not el.has_list("Nope")
    assert isinstance(el.lists[0], ChildList)
    assert RawFragment(b"<A/>").data == b"<A/>"


def test_element_ref() -> None:
    assert ElementRef(target_uid="u").is_resolved
    assert not ElementRef(unresolved_index=3).is_resolved


def test_data_path() -> None:
    p = DataPath.of(".\\Data//Base\\x.CFG ")
    assert p.text == "Data/Base/x.CFG"
    assert p == DataPath.of("data/base/X.cfg")
    assert hash(p) == hash(DataPath.of("data/base/x.cfg"))
    assert p.name == "x.CFG" and p.suffix == ".cfg" and p.stem == "x"
    assert p.parent.text == "Data/Base"
    assert p.with_suffix(".ifo").text == "Data/Base/x.ifo"
    assert DataPath.of("/a").join("b", "c.rdm").text == "a/b/c.rdm"
    assert DataPath("").join("b").text == "b"
    assert str(p) == p.text
    assert p != "x"


def test_uid_unique() -> None:
    assert new_uid() != new_uid()
    assert len(new_uid()) == 32


def test_documents() -> None:
    root = Element("CFG_FILE", new_uid())
    doc = AssetDocument(FileType.CFG, root)
    assert doc.float_style is FloatStyle.SHORTEST
    asset = ModelAsset(DataPath.of("a.cfg"), doc)
    assert asset.info is None and asset.feedback is None


def test_transform_defaults() -> None:
    t = Transform()
    assert t.rotation == (0.0, 0.0, 0.0, 1.0) and t.scale == 1.0


def test_schema_dataclasses() -> None:
    f = FieldSpec("Position", FieldKind.VECTOR, ("x", "y", "z"), VectorStyle.FLAT)
    lst = ListSpec("Models", True, "Config", ("MODEL",))
    spec = ElementSpec("MODEL", "Config", "MODEL", (f,), (lst,), ("Position", "Models"))
    assert spec.field("Position") is f and spec.field("n") is None
    assert spec.list("Models") is lst and spec.list("n") is None
    assert RAW_SPEC_NAME == "RAW"


def test_tag_node() -> None:
    root = TagNode("A", children=[TagNode("B", text="1"), TagNode("B", text="2"), TagNode("C")])
    assert root.find("B") is root.children[0]
    assert len(root.findall("B")) == 2
    assert [n.name for n in root.iter()] == ["A", "B", "B", "C"]


def test_mesh_arrays() -> None:
    mesh = MeshArrays(np.zeros((4, 3), np.float32), np.arange(6, dtype=np.int32), submeshes=[Submesh(0, 6, 0)])
    assert mesh.vertex_count == 4 and mesh.triangle_count == 2


def test_issue_and_settings() -> None:
    assert Severity.ERROR > Severity.WARNING
    assert Issue(Severity.INFO, "a.b", "m").fix_id is None
    s = Settings(None, Path("cache"))
    assert s.worker_count == 2 and s.log_level == "INFO"
    assert FileStat(1, 2).size == 1


def test_kinds() -> None:
    assert set(kinds.ALL_KINDS) >= kinds.OWNER_KINDS
    assert set(kinds.ALL_KINDS) >= kinds.PART_KINDS
    assert kinds.MODEL == "MODEL"


def test_frozen() -> None:
    with pytest.raises(AttributeError):
        Element("A", "u").spec = "B"  # type: ignore[misc]
