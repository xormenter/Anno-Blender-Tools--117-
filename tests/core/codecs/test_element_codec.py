from __future__ import annotations

import itertools
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from anno117_tools.core.codecs.codec_context import DecodeContext, EncodeContext
from anno117_tools.core.codecs.element_codec import WHOLE_NODE, ElementCodec
from anno117_tools.core.codecs.entry_order import resolve_entry_order
from anno117_tools.core.domain.asset_document import FloatStyle
from anno117_tools.core.domain.element import ChildList, Element, ElementRef, FieldValue
from anno117_tools.core.errors import WriteError
from anno117_tools.core.schema.element_spec import RAW_SPEC_NAME
from anno117_tools.core.schema.field_spec import FieldKind, FieldSpec, VectorStyle
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.tagtree.number_formatter import to_float32
from anno117_tools.core.tagtree.tag_node import TagNode
from anno117_tools.core.tagtree.tag_reader import read_tree
from anno117_tools.core.tagtree.tag_style import TagStyle, apply_style
from anno117_tools.core.tagtree.tag_writer import write_tree

SCHEMA = Path(__file__).parents[2] / "fixtures" / "schema" / "test_graphics.json"
REG = SchemaRegistry.load_files([SCHEMA])
CODEC = ElementCodec(REG)
ROOT = REG.spec("CFG_FILE")


def lines(*parts: str) -> bytes:
    return "".join(part + "\r\n" for part in parts).encode("latin-1")


def roundtrip(data: bytes, ctx: DecodeContext | None = None, enc: EncodeContext | None = None) -> tuple[Element, bytes]:
    ctx = ctx or DecodeContext()
    element = CODEC.decode(read_tree(data), ROOT, ctx)
    node = CODEC.encode(element, enc or EncodeContext(float_style=ctx.float_style))
    apply_style(node, TagStyle.CFG)
    return element, write_tree(node)


def config(*body: str) -> str:
    return "<Config>" + "\r\n".join(body)


FULL = lines(
    "<Config><ConfigType>MAIN</ConfigType>",
    "<RenderPropertyFlags>5</RenderPropertyFlags>",
    "<Center.x>1.5</Center.x>",
    "<Center.y>-0</Center.y>",
    "<Center.z>2</Center.z>",
    "<Radius>3.25</Radius>",
    "<Models><Config><ConfigType>MODEL</ConfigType>",
    "<Name>roof</Name>",
    "<FileName>data/a.rdm</FileName>",
    "<AABBMin><x>1</x>",
    "<y>2</y>",
    "<z>3</z>",
    "</AABBMin>",
    "<Transformer><Config><ConfigType>ORIENTATION_TRANSFORM</ConfigType>",
    "<Position.x>0</Position.x>",
    "<Position.y>1</Position.y>",
    "<Position.z>0</Position.z>",
    "</Config>",
    "<Config><ConfigType>BONELINK_TRANSFORM</ConfigType>",
    "<ModelID>0</ModelID>",
    "<BoneHash>-12345</BoneHash>",
    "</Config>",
    "</Transformer>",
    "<Materials><Config><ConfigType>MATERIAL</ConfigType>",
    "<cModelDiffTex>t.dds</cModelDiffTex>",
    "<Name>mat</Name>",
    "<Common [ModelCommon]></Common [ModelCommon]>",
    "<DIFFUSE_ENABLED>1</DIFFUSE_ENABLED>",
    "<cDiffuseColor.r>1</cDiffuseColor.r>",
    "<cDiffuseColor.g>0.5</cDiffuseColor.g>",
    "<cDiffuseColor.b>0.25</cDiffuseColor.b>",
    "<DistanceScaleStartDistance;>10</DistanceScaleStartDistance;>",
    "</Config>",
    "</Materials>",
    "</Config>",
    "</Models>",
    "<Files></Files>",
    "<Sequences><Config><ConfigType>SEQUENCE</ConfigType>",
    "<SequenceID>7</SequenceID>",
    "<Track><TrackID>0</TrackID>",
    "<TrackElement><Type>1</Type>",
    "<ModelID>0</ModelID>",
    "</TrackElement>",
    "<TrackElement><Type>2</Type>",
    "</TrackElement>",
    "</Track>",
    "<Track><TrackID>1</TrackID>",
    "</Track>",
    "</Config>",
    "</Sequences>",
    "</Config>",
)


def test_full_fixture_roundtrip_and_typed() -> None:
    ctx = DecodeContext()
    element, out = roundtrip(FULL, ctx)
    assert out == FULL
    main = element.items("Config")[0]
    assert main.spec == "MAIN"
    assert main.value("Center") == (1.5, -0.0, 2.0)
    assert main.has_list("Files") and main.items("Files") == ()
    model = main.items("Models")[0]
    assert model.value("AABBMin") == (1.0, 2.0, 3.0)
    assert [t.spec for t in model.items("Transformer")] == ["ORIENTATION_TRANSFORM", "BONELINK_TRANSFORM"]
    assert model.items("Transformer")[1].value("ModelID") == ElementRef(unresolved_index=0)
    material = model.items("Materials")[0]
    assert material.order[:3] == ("ConfigType", "cModelDiffTex", "Name")
    assert material.value("Common [ModelCommon]") == ""
    seq = main.items("Sequences")[0]
    assert len(seq.items("Track")) == 2
    assert len(seq.items("Track")[0].items("TrackElement")) == 2
    assert ctx.stats.get("raw_fragments", 0) == 0


@pytest.mark.parametrize(
    "body",
    [
        "<Unknown>1</Unknown>",  # unknown tag
        "<Radius>abc</Radius>",  # unparsable number
        "<RenderPropertyFlags>1.5</RenderPropertyFlags>",
        "<Center.x>1</Center.x>\r\n<Center.y>2</Center.y>",  # partial flat vector
        "<Center.y>1</Center.y>\r\n<Center.x>2</Center.x>\r\n<Center.z>2</Center.z>",  # wrong order
        "<Radius>1</Radius>\r\n<Radius>2</Radius>",  # duplicate key
        "<Models><Junk>1</Junk>\r\n</Models>",  # non-item in container
        "<Models>text</Models>",
        "<Radius><x>1</x>\r\n</Radius>",  # non-leaf scalar
        "<Radius />",  # empty node
        "<Radius>1</>",  # short close
        "<Radius> 1 </Radius>",  # odd whitespace
        "<Radius>1</Radius>  ",  # odd tail
        "<Radius>CDATA[\x01\x00\x00\x00x]</Radius>",  # binary in a number
        "<Center.x>1</Center.x>\r\n<Center.y>2</Center.y>\r\n<Center.z>3</Center.z>\r\n<Center.x>1</Center.x>",
        "<Models></Models>\r\n<Models></Models>",
    ],
)
def test_raw_fallbacks_are_byte_exact(body: str) -> None:
    data = lines(config("<ConfigType>MAIN</ConfigType>", body, "</Config>"))
    ctx = DecodeContext()
    _, out = roundtrip(data, ctx)
    assert out == data
    assert ctx.stats.get("raw_fragments", 0) >= 1


def test_partial_flat_vector_creates_no_field() -> None:
    data = lines(
        config("<ConfigType>MAIN</ConfigType>", "<Center.x>1</Center.x>", "<Center.y>2</Center.y>", "</Config>")
    )
    element, _ = roundtrip(data)
    main = element.items("Config")[0]
    assert main.field("Center") is None and len(main.raw) == 2


def test_non_item_in_container_counts() -> None:
    data = lines(config("<ConfigType>MAIN</ConfigType>", "<Models><Junk>1</Junk>", "</Models>", "</Config>"))
    ctx = DecodeContext()
    roundtrip(data, ctx)
    assert ctx.stats["raw_containers"] == 1


def test_unknown_config_type_is_raw_element() -> None:
    data = lines(
        config(
            "<ConfigType>MAIN</ConfigType>",
            "<Models><Config><ConfigType>NOPE</ConfigType>",
            "<A>1</A>",
            "</Config>",
            "</Models>",
            "</Config>",
        )
    )
    element, out = roundtrip(data)
    assert out == data
    item = element.items("Config")[0].items("Models")[0]
    assert item.spec == RAW_SPEC_NAME and len(item.raw) == 2 and item.uid


def test_bad_shaped_item_is_whole_raw() -> None:
    data = lines(
        config(
            "<ConfigType>MAIN</ConfigType>",
            "<Models><Config><ConfigType>MODEL</ConfigType>",
            "</>",
            "</Models>",
            "</Config>",
        )
    )
    element, out = roundtrip(data)
    assert out == data
    item = element.items("Config")[0].items("Models")[0]
    assert item.order == (WHOLE_NODE,)


def test_uncontained_run_broken_makes_later_items_raw() -> None:
    data = lines(
        config(
            "<ConfigType>SEQUENCE</ConfigType>",
            "<Track><TrackID>0</TrackID>",
            "</Track>",
            "<SequenceID>1</SequenceID>",
            "<Track><TrackID>1</TrackID>",
            "</Track>",
            "</Config>",
        )
    )
    data = lines("<Config><ConfigType>MAIN</ConfigType>") + b"<Sequences>" + data + lines("</Sequences>", "</Config>")
    element, out = roundtrip(data)
    assert out == data
    seq = element.items("Config")[0].items("Sequences")[0]
    assert len(seq.items("Track")) == 1 and len(seq.raw) == 1


def test_root_last_node_without_crlf_stays_typed() -> None:
    data = FULL[:-2]
    element, out = roundtrip(data)
    assert element.items("Config")[0].spec == "MAIN"
    assert out == FULL  # the document codec restores the file end; the element itself is typed


def test_fixed6_text_in_shortest_document_keeps_override() -> None:
    data = lines(config("<ConfigType>MAIN</ConfigType>", "<Radius>0.500000</Radius>", "</Config>"))
    element, out = roundtrip(data)
    assert out == data
    main = element.items("Config")[0]
    radius = main.field("Radius")
    assert radius == FieldValue("Radius", 0.5, ("0.500000",))
    changed = main.with_field(replace(radius, value=0.75))
    node = CODEC.encode_item(changed, REG.spec("CFG_FILE").lists[0], EncodeContext())
    apply_style(node, TagStyle.CFG)
    assert b"<Radius>0.75</Radius>" in write_tree(TagNode("", children=[node]))


@pytest.mark.parametrize("text", ["1.0", "01", "+2", "1e-06", "0.1000000015", "1.5000"])
def test_non_canonical_float_texts_roundtrip(text: str) -> None:
    data = lines(
        config(
            "<ConfigType>MAIN</ConfigType>",
            f"<Radius>{text}</Radius>",
            f"<Center.x>{text}</Center.x>",
            "<Center.y>1</Center.y>",
            f"<Center.z>{text}</Center.z>",
            "</Config>",
        )
    )
    for style in FloatStyle:
        _, out = roundtrip(data, DecodeContext(float_style=style))
        assert out == data


@pytest.mark.parametrize("text", ["007", "+3", "-0"])
def test_non_canonical_int_texts_roundtrip(text: str) -> None:
    data = lines(
        config("<ConfigType>MAIN</ConfigType>", f"<RenderPropertyFlags>{text}</RenderPropertyFlags>", "</Config>")
    )
    element, out = roundtrip(data)
    assert out == data
    assert element.items("Config")[0].field("RenderPropertyFlags").text == (text,)  # type: ignore[union-attr]


def test_fixed6_document() -> None:
    data = lines(
        config(
            "<ConfigType>MAIN</ConfigType>",
            "<Radius>0.500000</Radius>",
            "<Center.x>1.000000</Center.x>",
            "<Center.y>2.000000</Center.y>",
            "<Center.z>3.000000</Center.z>",
            "</Config>",
        )
    )
    element, out = roundtrip(data, DecodeContext(float_style=FloatStyle.FIXED6))
    assert out == data
    assert element.items("Config")[0].field("Radius").text is None  # type: ignore[union-attr]


def _with_ref(ref: ElementRef) -> Element:
    return Element(
        "BONELINK_TRANSFORM", "b", fields=(FieldValue("ConfigType", "BONELINK_TRANSFORM"), FieldValue("ModelID", ref))
    )


def _text_of(node: TagNode, tag: str) -> str | None:
    found = node.find(tag)
    return None if found is None else found.text


def test_ref_encode_uses_ref_index() -> None:
    calls: list[tuple[str, str]] = []

    def index(list_key: str, uid: str) -> int | None:
        calls.append((list_key, uid))
        return 4

    node = CODEC.encode(_with_ref(ElementRef(target_uid="m")), EncodeContext(ref_index=index))
    assert _text_of(node, "ModelID") == "4" and calls == [("Models", "m")]
    node = CODEC.encode(_with_ref(ElementRef(target_uid="m", unresolved_index=2)), EncodeContext())
    assert _text_of(node, "ModelID") == "2"


def test_ref_dangling_raises() -> None:
    with pytest.raises(WriteError, match="dangling reference ModelID"):
        CODEC.encode(_with_ref(ElementRef(target_uid="m")), EncodeContext())


def _fc_registry() -> SchemaRegistry:
    from anno117_tools.core.schema.element_spec import ElementSpec

    fields = (
        FieldSpec("Dummy", FieldKind.NAME_REF, ref_list="FC_DUMMY", ref_id_field="DummyId"),
        FieldSpec("DummyId", FieldKind.INT),
        FieldSpec("On", FieldKind.BOOL, bool_words=True),
        FieldSpec("Blob", FieldKind.BINARY),
        FieldSpec("Box", FieldKind.VECTOR, components=("xf", "zf"), vector_style=VectorStyle.NESTED),
    )
    spec = ElementSpec("THING", "Thing", None, fields=fields, order=tuple(f.key for f in fields))
    reg = SchemaRegistry.load_files([SCHEMA])
    reg._specs["THING"] = spec  # test-only injection
    return reg


def test_name_ref_and_id_field() -> None:
    codec = ElementCodec(_fc_registry())
    element = Element("THING", "t", fields=(FieldValue("Dummy", ElementRef(target_uid="d")), FieldValue("DummyId", 1)))
    node = codec.encode(element, EncodeContext(ref_name=lambda uid: ("door", 9)))
    assert _text_of(node, "Dummy") == "door" and _text_of(node, "DummyId") == "9"
    node = codec.encode(
        replace(element, fields=(FieldValue("Dummy", ElementRef(target_uid="d", unresolved_name="old")),)),
        EncodeContext(),
    )
    assert _text_of(node, "Dummy") == "old"
    with pytest.raises(WriteError):
        codec.encode(replace(element, fields=(FieldValue("Dummy", ElementRef(target_uid="d")),)), EncodeContext())


def test_fc_bool_words_binary_and_nested_partial() -> None:
    reg = _fc_registry()
    codec = ElementCodec(reg)
    data = (
        b"<Thing><Dummy>door</Dummy>\r\n<On>True</On>\r\n<Blob>CDATA[\x02\x00\x00\x00ab]</Blob>\r\n"
        b"<Box><zf>2</zf>\r\n</Box>\r\n</Thing>\r\n"
    )
    tree = read_tree(data)
    element = codec.decode(tree.children[0], reg.spec("THING"), DecodeContext())
    assert element.value("On") == 1 and element.value("Blob") == b"ab"
    assert element.value("Box") == (None, 2.0)
    assert element.value("Dummy") == ElementRef(unresolved_name="door")
    node = codec.encode(element, EncodeContext())
    apply_style(node, TagStyle.FC)
    assert write_tree(TagNode("", children=[node])) == data
    bad = read_tree(b"<Thing><On>1</On>\r\n<Box><zf>2</zf>\r\n<xf>1</xf>\r\n</Box>\r\n</Thing>\r\n")
    ctx = DecodeContext()
    raw_el = codec.decode(bad.children[0], reg.spec("THING"), ctx)
    assert raw_el.field("On") is None and raw_el.field("Box") is None and len(raw_el.raw) == 2
    lenient = codec.decode(bad.children[0], reg.spec("THING"), DecodeContext(lenient_shape=True))
    assert lenient.value("Box") is None  # out-of-order components stay raw (byte-exact)


def test_lenient_shape_and_empty_when_blank() -> None:
    from anno117_tools.core.schema.list_spec import ListSpec

    data = b"<Config><ConfigType>FILE</ConfigType>\r\n  <AdaptTerrainHeight>1</>\r\n</Config>"
    lspec = ListSpec("Files", True, "Config", ("FILE",))
    element = CODEC.decode_item(read_tree(data).children[0], lspec, DecodeContext(lenient_shape=True))
    assert element.value("AdaptTerrainHeight") == 1 and not element.raw
    strict = CODEC.decode_item(read_tree(data).children[0], lspec, DecodeContext())
    assert strict.order == (WHOLE_NODE,)
    item_spec = ListSpec("Track", False, "Track", ("TRACK",))
    blank = CODEC.decode_item(read_tree(b"<Track />").children[0], item_spec, DecodeContext(lenient_shape=True))
    assert blank.spec == "TRACK"
    node = CODEC.encode_item(blank, item_spec, EncodeContext(empty_when_blank=True))
    root = TagNode("", children=[node])
    apply_style(root, TagStyle.IFO)
    assert write_tree(root) == b"<Track />"


def test_element_text_with_children() -> None:
    data = lines(config("<ConfigType>MAIN</ConfigType>", "</Config>"))
    data = data.replace(b"<Config>", b"<Config>hello<x/>", 1)
    _, out = roundtrip(data)
    assert out == data  # odd node shapes stay byte-exact


def test_element_text_is_decoded() -> None:
    tree = read_tree(b"<Track>note<TrackID>1</TrackID>\r\n</Track>\r\n")
    element = CODEC.decode(tree.children[0], REG.spec("TRACK"), DecodeContext())
    assert element.text == "note" and element.value("TrackID") == 1
    node = CODEC.encode(element, EncodeContext())
    apply_style(node, TagStyle.CFG)
    assert write_tree(TagNode("", children=[node])) == b"<Track>note<TrackID>1</TrackID>\r\n</Track>\r\n"


def test_decode_failure_keeps_item_raw(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(REG, "spec_for_config_type", boom)
    ctx = DecodeContext()
    _, out = roundtrip(FULL, ctx)
    assert out == FULL and ctx.stats["decode_errors"] >= 1


def test_encode_rejects_wrong_value_types() -> None:
    bad = Element("MAIN", "m", fields=(FieldValue("Radius", "x"),))
    with pytest.raises(WriteError):
        CODEC.encode(bad, EncodeContext())
    with pytest.raises(WriteError):
        CODEC.encode(Element("MAIN", "m", fields=(FieldValue("Center", (1.0,)),)), EncodeContext())
    with pytest.raises(WriteError):
        CODEC.encode(Element("MAIN", "m", fields=(FieldValue("Nope", 1),)), EncodeContext())


# ---------------------------------------------------------------- hypothesis

_counter = itertools.count()
_floats = st.floats(width=32, allow_nan=False, allow_infinity=False).map(to_float32)
_text = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789_/.", max_size=12)


def _value(fspec: FieldSpec) -> st.SearchStrategy[object]:
    kind = fspec.kind
    if kind == FieldKind.INT:
        return st.integers(-(2**40), 2**40)
    if kind == FieldKind.FLOAT:
        return _floats
    if kind == FieldKind.BOOL:
        return st.sampled_from([0, 1])
    if kind == FieldKind.REF:
        return st.integers(0, 50).map(lambda n: ElementRef(unresolved_index=n))
    if kind == FieldKind.VECTOR:
        if fspec.vector_style == VectorStyle.NESTED:
            return st.tuples(*[st.one_of(st.none(), _floats) for _ in fspec.components])
        return st.tuples(*[_floats for _ in fspec.components])
    if kind == FieldKind.HEADING:
        return st.just("")
    return _text


@st.composite
def _element(draw: st.DrawFn, spec_name: str, depth: int = 0) -> Element:
    spec = REG.spec(spec_name)
    fields = []
    for fspec in spec.fields:
        if fspec.key == "ConfigType":
            fields.append(FieldValue("ConfigType", spec.config_type))
        elif draw(st.booleans()):
            fields.append(FieldValue(fspec.key, draw(_value(fspec))))  # type: ignore[arg-type]
    lists = []
    for lspec in spec.lists:
        if depth < 2 and draw(st.booleans()):
            count = draw(st.integers(1 if not lspec.container else 0, 2))
            items = tuple(draw(_element(draw(st.sampled_from(lspec.item_specs)), depth + 1)) for _ in range(count))
            lists.append(ChildList(lspec.key, items))
    return Element(spec_name, str(next(_counter)), fields=tuple(fields), lists=tuple(lists), order=())


def _normal(element: Element) -> Element:
    spec = REG.spec(element.spec)
    lists = tuple(ChildList(lst.key, tuple(_normal(i) for i in lst.items)) for lst in element.lists)
    element = replace(element, uid="", lists=lists)
    order = tuple(resolve_entry_order(element, spec))
    return replace(
        element,
        order=order,
        fields=tuple(sorted(element.fields, key=lambda f: f.key)),
        lists=tuple(sorted((lst for lst in lists if lst.key in order), key=lambda lst: lst.key)),
    )


@settings(max_examples=150, suppress_health_check=[HealthCheck.too_slow])
@given(_element("MAIN"))
def test_random_elements_roundtrip(element: Element) -> None:
    for style in FloatStyle:
        node = CODEC.encode(
            Element("CFG_FILE", "r", lists=(ChildList("Config", (element,)),)), EncodeContext(float_style=style)
        )
        apply_style(node, TagStyle.CFG)
        data = write_tree(node)
        ctx = DecodeContext(float_style=style)
        back = CODEC.decode(read_tree(data), ROOT, ctx).items("Config")[0]
        if style == FloatStyle.SHORTEST:
            assert _normal(back) == _normal(element)
            assert ctx.stats.get("raw_fragments", 0) == 0
        _, again = roundtrip(data, DecodeContext(float_style=style))
        assert again == data
