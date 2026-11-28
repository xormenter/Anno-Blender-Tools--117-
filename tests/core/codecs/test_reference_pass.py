from __future__ import annotations

from dataclasses import replace

import pytest
from codec_fixtures import REG, TWO_MAINS

from anno117_tools.core.codecs.codec_context import DecodeContext
from anno117_tools.core.codecs.element_codec import ElementCodec
from anno117_tools.core.codecs.reference_pass import make_encode_context, resolve_references
from anno117_tools.core.domain.asset_document import AssetDocument, FileType, FloatStyle
from anno117_tools.core.domain.element import Element, ElementRef, FieldValue
from anno117_tools.core.domain.views.references import iter_refs, list_uids
from anno117_tools.core.errors import WriteError
from anno117_tools.core.tagtree.tag_reader import read_tree


def decoded() -> AssetDocument:
    root = ElementCodec(REG).decode(read_tree(TWO_MAINS), REG.root_spec(FileType.CFG), DecodeContext())
    return AssetDocument(FileType.CFG, root)


def test_unresolved_before_pass() -> None:
    refs = [fv.value for _, fv in iter_refs(decoded().root)]
    assert refs == [
        ElementRef(unresolved_index=1),
        ElementRef(unresolved_index=0),
        ElementRef(unresolved_index=0),
        ElementRef(unresolved_index=0),
        ElementRef(unresolved_index=5),
    ]


def test_resolve_and_index() -> None:
    doc = resolve_references(decoded(), REG)
    first, second = doc.root.items("Config")
    resolved = [fv.value for _, fv in iter_refs(doc.root)]
    assert sum(isinstance(r, ElementRef) and r.is_resolved for r in resolved) == 4
    ctx = make_encode_context(doc)
    b_uid = list_uids(first, "Models")[1]
    assert ctx.ref_index("Models", b_uid) == 1
    assert ctx.ref_index("Particles", b_uid) is None
    assert ctx.ref_index("Models", list_uids(second, "Models")[0]) == 0
    assert ctx.float_style is FloatStyle.SHORTEST and not ctx.empty_when_blank


def test_list_uids_absent_list() -> None:
    assert list_uids(Element("MAIN", "u"), "Models") == []


def test_encode_context_options() -> None:
    doc = AssetDocument(FileType.IFO, Element("IFO_FILE", "r"))
    ctx = make_encode_context(doc, FloatStyle.FIXED6)
    assert ctx.empty_when_blank and ctx.float_style is FloatStyle.FIXED6
    assert ctx.ref_name("nope") is None


def test_ref_name_needs_string_name() -> None:
    dummy = Element("FC_DUMMY", "d", fields=(FieldValue("Id", 3),))
    named = Element("FC_DUMMY", "n", fields=(FieldValue("Name", "x"),))
    root = Element("FC_FILE", "r").with_items(
        "DummyRoot", (Element("FC_DummyRoot", "dr").with_items("Dummies", (dummy, named)),)
    )
    ctx = make_encode_context(AssetDocument(FileType.FC, root))
    assert ctx.ref_name("d") is None
    assert ctx.ref_name("n") == ("x", None)


def test_ref_outside_main_and_unknown_spec_kept() -> None:
    link = Element("BONELINK_TRANSFORM", "l", fields=(FieldValue("ModelID", ElementRef(unresolved_index=0)),))
    odd = Element("NOT_IN_SCHEMA", "o", fields=(FieldValue("X", ElementRef(unresolved_index=0)),))
    root = Element("CFG_FILE", "r").with_items("Config", (link, odd))
    doc = resolve_references(AssetDocument(FileType.CFG, root), REG)
    assert [fv.value for _, fv in iter_refs(doc.root)] == [ElementRef(unresolved_index=0)] * 2


def test_deleted_target_raises_on_write() -> None:
    from anno117_tools.core.codecs.document_codec import DocumentCodec

    codec = DocumentCodec(REG)
    doc = codec.read(TWO_MAINS, FileType.CFG)
    first = doc.root.items("Config")[0]
    trimmed = first.with_items("Models", first.items("Models")[:1])  # b removed, a's bone link now dangles
    root = doc.root.with_items("Config", (trimmed, doc.root.items("Config")[1]))
    with pytest.raises(WriteError):
        codec.write(replace(doc, root=root))
