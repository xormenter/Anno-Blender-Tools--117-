"""Generic, schema-driven codec between TagNode trees and Element values (tasks/T12, tasks/01 Section 4-6)."""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from dataclasses import dataclass, field

from ..domain.element import RAW_PREFIX, ChildList, Element, ElementRef, FieldValue, RawFragment
from ..errors import WriteError
from ..schema.element_spec import RAW_SPEC_NAME, ElementSpec
from ..schema.field_spec import FieldKind, FieldSpec, VectorStyle
from ..schema.list_spec import ListSpec
from ..schema.schema_registry import SchemaRegistry
from ..tagtree.number_formatter import format_float, format_int, parse_float, parse_int
from ..tagtree.tag_node import CRLF, TagNode
from ..tagtree.tag_writer import write_tree
from .codec_context import DecodeContext, EncodeContext
from .entry_order import resolve_entry_order

log = logging.getLogger(__name__)

WHOLE_NODE = f"{RAW_PREFIX}*"  # order of a RAW element whose raw[0] holds the complete node (tag and tail included)
CONFIG_TAG = "Config"
CONFIG_TYPE_TAG = "ConfigType"
_TEXT_KINDS = frozenset({FieldKind.STRING, FieldKind.PATH, FieldKind.HEADING})
_NUMBER_KINDS = frozenset({FieldKind.INT, FieldKind.FLOAT, FieldKind.REF})


def _raw_bytes(node: TagNode) -> bytes:
    """Exact bytes of one node including its tail."""
    if node.verbatim is not None:
        return node.verbatim
    return write_tree(TagNode(name="", tail=b"", children=[node]))


def _plain(node: TagNode, tail_free: bool) -> bool:
    """True when ``node`` has exactly the shape and whitespace that ``apply_style(CFG/FC)`` produces."""
    return (
        node.verbatim is None
        and not node.empty
        and not node.short
        and node.closed
        and node.head == b""
        and node.trail == b""
        and (tail_free or node.tail == CRLF)
    )


def _same_number(a: float | int, b: float | int) -> bool:
    if a != b:
        return False
    if isinstance(a, float) or isinstance(b, float):
        return math.copysign(1.0, float(a)) == math.copysign(1.0, float(b))
    return True


def _override_or(text: str | None, value: float | int, parser: Callable[[str], float | int | None], fmt: str) -> str:
    """The override text when it still parses to ``value`` (a changed value drops it), else the formatted text."""
    if text is not None:
        parsed = parser(text)
        if parsed is not None and _same_number(parsed, value):
            return text
    return fmt


@dataclass
class _Builder:
    fields: list[FieldValue] = field(default_factory=list)
    lists: dict[str, list[Element]] = field(default_factory=dict)
    raw: list[RawFragment] = field(default_factory=list)
    order: list[str] = field(default_factory=list)

    def add_raw(self, node: TagNode, ctx: DecodeContext) -> None:
        self.order.append(f"{RAW_PREFIX}{len(self.raw)}")
        self.raw.append(RawFragment(_raw_bytes(node)))
        ctx.count("raw_fragments")

    def add_field(self, value: FieldValue, ctx: DecodeContext) -> None:
        self.fields.append(value)
        self.order.append(value.key)
        if value.text is not None:
            ctx.count("text_overrides")


class ElementCodec:
    """Decode TagNodes into Elements by schema and encode them back; anything not mapped exactly stays raw."""

    def __init__(self, registry: SchemaRegistry) -> None:
        self._registry = registry

    # ------------------------------------------------------------------ decode

    def decode(self, node: TagNode, spec: ElementSpec, ctx: DecodeContext) -> Element:
        """Decode ``node`` with ``spec``. A nameless node is a file root (its own text is the preamble, not kept)."""
        if node.name and self._needs_whole_raw(node, ctx, tail_free=True):
            return self._whole_raw(node, ctx)
        return self._decode_body(node, spec, ctx)

    def decode_item(self, node: TagNode, list_spec: ListSpec, ctx: DecodeContext) -> Element:
        """Decode one list item: the spec is picked by ConfigType (Config items), the single candidate, or RAW."""
        return self._decode_item(node, list_spec, ctx, tail_free=False)

    def _decode_item(self, node: TagNode, list_spec: ListSpec, ctx: DecodeContext, tail_free: bool) -> Element:
        try:
            if self._needs_whole_raw(node, ctx, tail_free):
                return self._whole_raw(node, ctx)
            return self._decode_body(node, self._item_spec(node, list_spec, ctx), ctx)
        except Exception:
            log.exception("could not decode a %s item of list %s; kept raw", node.name, list_spec.key)
            ctx.count("decode_errors")
            return self._whole_raw(node, ctx)

    def _item_spec(self, node: TagNode, list_spec: ListSpec, ctx: DecodeContext) -> ElementSpec:
        found: ElementSpec | None = None
        if list_spec.item_tag == CONFIG_TAG:
            type_node = node.find(CONFIG_TYPE_TAG)
            if type_node is not None and type_node.text is not None and not type_node.children:
                found = self._registry.spec_for_config_type(type_node.text, list_spec.item_specs)
        elif len(list_spec.item_specs) == 1:
            found = self._registry.spec(list_spec.item_specs[0])
        if found is None:
            ctx.count("raw_elements")
            return self._registry.spec(RAW_SPEC_NAME)
        return found

    @staticmethod
    def _needs_whole_raw(node: TagNode, ctx: DecodeContext, tail_free: bool) -> bool:
        if node.verbatim is not None or node.data is not None:
            return True
        return not ctx.lenient_shape and not _plain(node, tail_free)

    @staticmethod
    def _whole_raw(node: TagNode, ctx: DecodeContext) -> Element:
        ctx.count("raw_whole_nodes")
        return Element(
            spec=RAW_SPEC_NAME,
            uid=ctx.uid_factory(),
            raw=(RawFragment(_raw_bytes(node)),),
            order=(WHOLE_NODE,),
        )

    def _decode_body(self, node: TagNode, spec: ElementSpec, ctx: DecodeContext) -> Element:
        out = _Builder()
        is_raw = spec.name == RAW_SPEC_NAME
        flat: dict[str, tuple[FieldSpec, int]] = {}
        plain_fields: dict[str, FieldSpec] = {}
        for fspec in spec.fields:
            if fspec.kind == FieldKind.VECTOR and fspec.vector_style == VectorStyle.FLAT:
                for index, comp in enumerate(fspec.components):
                    flat[f"{fspec.key}.{comp}"] = (fspec, index)
            else:
                plain_fields[fspec.key] = fspec
        lists = {lspec.key: lspec for lspec in spec.lists}
        seen: set[str] = set()
        run: str | None = None  # uncontained list whose items are being collected
        children = node.children
        count = len(children)
        i = 0
        while i < count:
            child = children[i]
            tail_free = not node.name and i == count - 1
            name = child.name.rstrip() if child.empty else child.name
            consumed = 1
            current_run: str | None = None
            if is_raw or not (ctx.lenient_shape or _plain(child, tail_free)) or child.verbatim is not None:
                out.add_raw(child, ctx)
            elif name in flat:
                consumed = self._decode_flat(children, i, flat[name], seen, out, ctx, node)
            elif name in plain_fields and name not in seen:
                value = self._decode_field(child, plain_fields[name], ctx)
                if value is None:
                    out.add_raw(child, ctx)
                else:
                    seen.add(name)
                    out.add_field(value, ctx)
            elif name in lists and lists[name].container and name not in seen:
                items = self._decode_container(child, lists[name], ctx)
                if items is None:
                    ctx.count("raw_containers")
                    out.add_raw(child, ctx)
                else:
                    seen.add(name)
                    out.lists[name] = items
                    out.order.append(name)
            elif name in lists and not lists[name].container and (name not in seen or run == name):
                if name not in seen:
                    seen.add(name)
                    out.lists[name] = []
                    out.order.append(name)
                out.lists[name].append(self._decode_item(child, lists[name], ctx, tail_free))
                current_run = name
            else:
                out.add_raw(child, ctx)
            run = current_run
            i += consumed
        text = node.text if node.name else None
        return Element(
            spec=spec.name,
            uid=ctx.uid_factory(),
            fields=tuple(out.fields),
            lists=tuple(ChildList(key, tuple(items)) for key, items in out.lists.items()),
            raw=tuple(out.raw),
            order=tuple(out.order),
            text=text,
        )

    def _decode_flat(
        self,
        children: list[TagNode],
        start: int,
        hit: tuple[FieldSpec, int],
        seen: set[str],
        out: _Builder,
        ctx: DecodeContext,
        parent: TagNode,
    ) -> int:
        """Decode a consecutive FLAT vector at ``start`` (else keep this child raw); return the nodes used."""
        fspec, index = hit
        comps = fspec.components
        nodes = children[start : start + len(comps)]
        values: list[float] = []
        texts: list[str | None] = []
        ok = index == 0 and fspec.key not in seen and len(nodes) == len(comps)
        if ok:
            last = len(children) - 1
            for offset, (comp, child) in enumerate(zip(comps, nodes, strict=True)):
                tail_free = not parent.name and start + offset == last
                if child.name != f"{fspec.key}.{comp}" or not self._leaf_ok(child, ctx, tail_free):
                    ok = False
                    break
                number = parse_float(child.text or "")
                if number is None:
                    ok = False
                    break
                values.append(number)
                texts.append(self._float_override(child.text or "", number, ctx))
        if not ok:
            out.add_raw(children[start], ctx)
            return 1
        seen.add(fspec.key)
        out.add_field(FieldValue(fspec.key, tuple(values), self._texts(texts)), ctx)
        return len(comps)

    @staticmethod
    def _leaf_ok(node: TagNode, ctx: DecodeContext, tail_free: bool = False) -> bool:
        if node.children or node.data is not None or node.verbatim is not None:
            return False
        return ctx.lenient_shape or _plain(node, tail_free)

    @staticmethod
    def _texts(texts: list[str | None]) -> tuple[str | None, ...] | None:
        return tuple(texts) if any(text is not None for text in texts) else None

    @staticmethod
    def _float_override(text: str, value: float, ctx: DecodeContext) -> str | None:
        return None if format_float(value, ctx.float_style) == text else text

    def _decode_field(self, node: TagNode, fspec: FieldSpec, ctx: DecodeContext) -> FieldValue | None:
        """Decode one leaf (or NESTED vector) field; None means: keep the node raw."""
        kind = fspec.kind
        if kind == FieldKind.VECTOR:
            if fspec.vector_style != VectorStyle.NESTED:
                return None
            return self._decode_nested(node, fspec, ctx)
        if node.children:
            return None
        if kind == FieldKind.BINARY:
            if node.data is None or node.text is not None:
                return None
            return FieldValue(fspec.key, node.data)
        if node.data is not None:
            return None
        text = node.text if node.text is not None else ""
        if kind in _TEXT_KINDS:
            return FieldValue(fspec.key, text)
        if kind == FieldKind.NAME_REF:
            return FieldValue(fspec.key, ElementRef(unresolved_name=text))
        if kind == FieldKind.BOOL:
            words = ("False", "True") if fspec.bool_words else ("0", "1")
            if text not in words:
                return None
            return FieldValue(fspec.key, words.index(text))
        if kind == FieldKind.FLOAT:
            number = parse_float(text)
            if number is None:
                return None
            override = self._float_override(text, number, ctx)
            return FieldValue(fspec.key, number, None if override is None else (override,))
        if kind in (FieldKind.INT, FieldKind.REF):
            integer = parse_int(text)
            if integer is None:
                return None
            over = None if format_int(integer) == text else (text,)
            value = ElementRef(unresolved_index=integer) if kind == FieldKind.REF else integer
            return FieldValue(fspec.key, value, over)
        return None

    def _decode_nested(self, node: TagNode, fspec: FieldSpec, ctx: DecodeContext) -> FieldValue | None:
        if node.data is not None or node.text is not None or node.empty:
            return None  # <Name /> would not come back as an empty vector
        comps = fspec.components
        values: list[float | None] = [None] * len(comps)
        texts: list[str | None] = [None] * len(comps)
        previous = -1
        for child in node.children:
            name = child.name.rstrip() if child.empty else child.name
            if name not in comps or not self._leaf_ok(child, ctx):
                return None
            index = comps.index(name)
            if values[index] is not None:
                return None
            if index < previous:
                return None  # another component order would not come back byte-exact
            previous = index
            number = parse_float(child.text or "")
            if number is None:
                return None
            values[index] = number
            texts[index] = self._float_override(child.text or "", number, ctx)
        return FieldValue(fspec.key, tuple(values), self._texts(texts))

    def _decode_container(self, node: TagNode, list_spec: ListSpec, ctx: DecodeContext) -> list[Element] | None:
        if node.data is not None or node.text is not None:
            return None
        for child in node.children:
            name = child.name.rstrip() if child.empty else child.name
            if name != list_spec.item_tag:
                return None
        return [self._decode_item(child, list_spec, ctx, tail_free=False) for child in node.children]

    # ------------------------------------------------------------------ encode

    def encode(self, element: Element, ctx: EncodeContext) -> TagNode:
        """Encode ``element``; the node name is its spec's tag (``""`` for file roots). Raises WriteError."""
        spec = self._registry.spec(element.spec)
        return self._encode(element, spec, spec.tag, ctx)

    def encode_item(self, element: Element, list_spec: ListSpec, ctx: EncodeContext) -> TagNode:
        """Encode one list item; the node name is the list's item tag. Raises WriteError."""
        return self._encode(element, self._registry.spec(element.spec), list_spec.item_tag, ctx)

    def _encode(self, element: Element, spec: ElementSpec, tag: str, ctx: EncodeContext) -> TagNode:
        if element.order == (WHOLE_NODE,) and len(element.raw) == 1:
            return TagNode(name="", verbatim=element.raw[0].data)
        node = TagNode(name=tag, text=element.text)
        if ctx.empty_when_blank and not element.fields and not element.lists and not element.raw and not element.text:
            node.empty = True
            return node
        ids_override = self._id_overrides(element, spec, ctx)
        for entry in resolve_entry_order(element, spec):
            if entry.startswith(RAW_PREFIX):
                node.children.append(TagNode(name="", verbatim=element.raw[int(entry[1:])].data))
                continue
            fvalue = element.field(entry)
            if fvalue is not None:
                fspec = spec.field(entry)
                if fspec is None:
                    raise WriteError(f"field {entry} is not in spec {spec.name}", uid=element.uid)
                node.children.extend(self._encode_field(fvalue, fspec, element, ids_override, ctx))
                continue
            lspec = spec.list(entry)
            if lspec is None:
                raise WriteError(f"list {entry} is not in spec {spec.name}", uid=element.uid)
            items = [self.encode_item(item, lspec, ctx) for item in element.items(entry)]
            if lspec.container:
                node.children.append(TagNode(name=lspec.key, children=items))
            else:
                node.children.extend(items)
        return node

    @staticmethod
    def _id_overrides(element: Element, spec: ElementSpec, ctx: EncodeContext) -> dict[str, int]:
        result: dict[str, int] = {}
        for fspec in spec.fields:
            if fspec.kind != FieldKind.NAME_REF or fspec.ref_id_field is None:
                continue
            ref = element.value(fspec.key)
            if isinstance(ref, ElementRef) and ref.target_uid is not None:
                named = ctx.ref_name(ref.target_uid)
                if named is not None and named[1] is not None:
                    result[fspec.ref_id_field] = named[1]
        return result

    def _encode_field(
        self, fvalue: FieldValue, fspec: FieldSpec, element: Element, ids: dict[str, int], ctx: EncodeContext
    ) -> list[TagNode]:
        kind = fspec.kind
        value = fvalue.value
        over = fvalue.text[0] if fvalue.text else None
        key = fspec.key

        def fail(reason: str) -> WriteError:
            return WriteError(f"field {key}: {reason}", uid=element.uid)

        if kind == FieldKind.VECTOR:
            return self._encode_vector(fvalue, fspec, ctx, fail)
        if kind == FieldKind.BINARY:
            if not isinstance(value, bytes):
                raise fail("expected bytes")
            return [TagNode(name=key, data=value)]
        if kind in _TEXT_KINDS:
            if not isinstance(value, str):
                raise fail("expected str")
            return [TagNode(name=key, text=value)]
        if kind == FieldKind.BOOL:
            if not isinstance(value, int) or value not in (0, 1):
                raise fail("expected 0 or 1")
            words = ("False", "True") if fspec.bool_words else ("0", "1")
            return [TagNode(name=key, text=words[value])]
        if kind == FieldKind.FLOAT:
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise fail("expected a number")
            text = _override_or(over, float(value), parse_float, format_float(float(value), ctx.float_style))
            return [TagNode(name=key, text=text)]
        if kind == FieldKind.INT:
            if not isinstance(value, int):
                raise fail("expected int")
            if key in ids:
                return [TagNode(name=key, text=format_int(ids[key]))]
            return [TagNode(name=key, text=_override_or(over, value, parse_int, format_int(value)))]
        if not isinstance(value, ElementRef):
            raise fail("expected ElementRef")
        if kind == FieldKind.REF:
            index: int | None = None
            if value.target_uid is not None:
                index = ctx.ref_index(fspec.ref_list or "", value.target_uid)
            if index is None:
                index = value.unresolved_index
            if index is None:
                raise WriteError(f"dangling reference {key}", uid=element.uid)
            return [TagNode(name=key, text=_override_or(over, index, parse_int, format_int(index)))]
        name: str | None = None
        if value.target_uid is not None:
            named = ctx.ref_name(value.target_uid)
            if named is not None:
                name = named[0]
        if name is None:
            name = value.unresolved_name
        if name is None:
            raise WriteError(f"dangling reference {key}", uid=element.uid)
        return [TagNode(name=key, text=name)]

    @staticmethod
    def _encode_vector(
        fvalue: FieldValue, fspec: FieldSpec, ctx: EncodeContext, fail: Callable[[str], WriteError]
    ) -> list[TagNode]:
        value = fvalue.value
        comps = fspec.components
        if not isinstance(value, tuple) or len(value) != len(comps):
            raise fail(f"expected {len(comps)} components")
        texts = fvalue.text if fvalue.text is not None and len(fvalue.text) == len(comps) else (None,) * len(comps)
        leaves: list[TagNode] = []
        for comp, number, over in zip(comps, value, texts, strict=True):
            if number is None:
                continue
            if not isinstance(number, (int, float)):
                raise fail("components must be numbers")
            text = _override_or(over, float(number), parse_float, format_float(float(number), ctx.float_style))
            name = f"{fspec.key}.{comp}" if fspec.vector_style == VectorStyle.FLAT else comp
            leaves.append(TagNode(name=name, text=text))
        if fspec.vector_style == VectorStyle.FLAT:
            return leaves
        if fspec.vector_style == VectorStyle.NESTED:
            return [TagNode(name=fspec.key, children=leaves)]
        raise fail("vector without style")
