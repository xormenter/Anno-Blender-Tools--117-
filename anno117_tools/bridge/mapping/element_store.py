"""Element <-> AnnoElementData conversion (docs/architecture.md). The only place that does it."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from ...core.domain.element import RAW_PREFIX, ChildList, Element, ElementRef, FieldValue, RawFragment, Value
from ...core.errors import SchemaError, WriteError
from ...core.infra.text_escape import escape, escape_text, unescape, unescape_text
from ...core.schema.field_spec import FieldKind
from ..properties.field_access import get_scalar, get_vector, set_scalar, set_vector
from .condition_state import FieldEditGuard

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

log = logging.getLogger(__name__)

_STRING_KINDS = (FieldKind.STRING, FieldKind.PATH, FieldKind.HEADING)
_ORDER_SEP = "|"


def store_element(element: Element, data: Any, ctx: BuildContext, skip_lists: Iterable[str] = ()) -> None:
    """Write ``element`` into ``data`` (an AnnoElementData), replacing its content.

    Lists in ``skip_lists`` are not flattened (their items become objects) but keep their entry in ``order``.
    """
    with FieldEditGuard():
        _store_element(element, data, ctx, frozenset(skip_lists))


def _store_element(element: Element, data: Any, ctx: BuildContext, skip: frozenset[str]) -> None:
    data.fields.clear()
    data.raw.clear()
    data.sub_elements.clear()
    data.spec = element.spec
    data.uid = element.uid
    base_path = data.path_from_id()
    _store_body(element, data, ctx, base_path)
    for child_list in element.lists:
        if child_list.key not in skip:
            _flatten(child_list, -1, data, ctx, base_path)


def _store_body(element: Element, node: Any, ctx: BuildContext, node_path: str) -> None:
    """Fields, raw, order and text of one element into ``node`` (element data or sub-element).

    ``node_path`` is the data path of ``node`` from its ID (used to avoid the linear ``path_from_id``).
    """
    spec_fields = _spec_kinds(element.spec, ctx)
    for value in element.fields:
        item = _store_field(node.fields, value, spec_fields.get(value.key))
        if isinstance(value.value, ElementRef) and value.value.target_uid is not None:
            position = len(node.fields) - 1
            path = f"{node_path}.fields[{position}]" if node.fields[position].name == value.key else None
            ctx.defer_ref(item, value.value.target_uid, path)
    for fragment in element.raw:
        node.raw.add().data = escape(fragment.data)
    node.order = _ORDER_SEP.join(element.order)
    node.has_text = element.text is not None
    node.text = escape_text(element.text) if element.text is not None else ""


def _flatten(child_list: ChildList, parent: int, data: Any, ctx: BuildContext, base_path: str) -> None:
    """Depth-first: each item is added (parent before children), then its own lists."""
    for item in child_list.items:
        index = len(data.sub_elements)
        sub = data.sub_elements.add()
        sub.spec = item.spec
        sub.uid = item.uid
        sub.list_key = child_list.key
        sub.parent = parent
        _store_body(item, sub, ctx, f"{base_path}.sub_elements[{index}]")
        for nested in item.lists:
            _flatten(nested, index, data, ctx, base_path)


def _spec_kinds(spec_name: str, ctx: BuildContext) -> dict[str, FieldKind]:
    try:
        return {f.key: f.kind for f in ctx.registry.spec(spec_name).fields}
    except SchemaError:
        return {}


def _kind_for(value: Value, declared: FieldKind | None) -> FieldKind:
    """Field kind to store: the schema kind when it fits the value type, else inferred from the type."""
    if isinstance(value, ElementRef):
        if declared in (FieldKind.REF, FieldKind.NAME_REF):
            return declared
        return FieldKind.NAME_REF if value.unresolved_name is not None else FieldKind.REF
    if isinstance(value, bytes):
        return FieldKind.BINARY
    if isinstance(value, str):
        return declared if declared in _STRING_KINDS and declared is not None else FieldKind.STRING
    if isinstance(value, tuple):
        return FieldKind.VECTOR
    if isinstance(value, float):
        return FieldKind.FLOAT
    if isinstance(value, int):
        return declared if declared in (FieldKind.INT, FieldKind.BOOL) and declared is not None else FieldKind.INT
    raise WriteError(f"cannot store a field value of type {type(value).__name__}")


def _store_field(fields: Any, field: FieldValue, declared: FieldKind | None) -> Any:
    value = field.value
    try:
        kind = _kind_for(value, declared)
    except WriteError as exc:
        raise WriteError(f"field {field.key!r}: {exc.message}") from exc
    if kind is FieldKind.VECTOR:
        item = set_vector(fields, field.key, value)  # type: ignore[arg-type]
    elif kind in (FieldKind.REF, FieldKind.NAME_REF):
        item = _store_ref(fields, field.key, kind, value)  # type: ignore[arg-type]
    elif kind is FieldKind.BINARY:
        item = set_scalar(fields, field.key, kind, escape(value))  # type: ignore[arg-type]
    elif kind in _STRING_KINDS:
        item = set_scalar(fields, field.key, kind, escape_text(value))  # type: ignore[arg-type]
    else:
        item = set_scalar(fields, field.key, kind, value)
    item.text_override = json.dumps(list(field.text)) if field.text is not None else ""
    return item


def _store_ref(fields: Any, key: str, kind: FieldKind, ref: ElementRef) -> Any:
    item = fields.get(key)
    if item is None:
        item = fields.add()
        item.name = key
    item.kind = kind.value
    item.ref_object = None
    item.ref_unresolved = False
    item.ref_unresolved_index = 0
    item.ref_unresolved_name = ""
    if ref.target_uid is None:
        if ref.unresolved_index is not None:
            item.ref_unresolved = True
            item.ref_unresolved_index = ref.unresolved_index
        elif ref.unresolved_name is not None:
            item.ref_unresolved = True
            item.ref_unresolved_name = ref.unresolved_name
    return item


def load_element(data: Any, ctx: ExtractContext) -> Element:
    """Rebuild the Element stored in ``data``.

    Object lists are not part of the result except as empty lists for keys that are in ``order`` but have no
    stored sub-elements; ``ExtractContext.extract_children`` replaces those with the real items.
    """
    children: dict[int, list[Any]] = {}
    for index, sub in enumerate(data.sub_elements):
        children.setdefault(int(sub.parent), []).append((index, sub))
    return _load_node(data, str(data.spec), str(data.uid), -1, data, children, ctx)


def _load_node(
    node: Any,
    spec: str,
    uid: str,
    index: int,
    data: Any,
    children: dict[int, list[Any]],
    ctx: ExtractContext,
) -> Element:
    fields = tuple(_load_field(item, ctx) for item in node.fields)
    raw = tuple(RawFragment(unescape(str(r.data))) for r in node.raw)
    order = tuple(str(node.order).split(_ORDER_SEP)) if node.order else ()
    own: dict[str, list[Element]] = {}
    for sub_index, sub in children.get(index, []):
        element = _load_node(sub, str(sub.spec), str(sub.uid), sub_index, data, children, ctx)
        own.setdefault(str(sub.list_key), []).append(element)
    field_keys = {f.key for f in fields}
    list_keys = [k for k in order if k in own]
    list_keys += [k for k in order if k not in own and k not in field_keys and not k.startswith(RAW_PREFIX)]
    list_keys = _in_order(list_keys, order) + [k for k in own if k not in order]
    lists = tuple(ChildList(key, tuple(own.get(key, ()))) for key in list_keys)
    text = unescape_text(str(node.text)) if node.has_text else None
    return Element(spec=spec, uid=uid, fields=fields, lists=lists, raw=raw, order=order, text=text)


def _in_order(keys: list[str], order: tuple[str, ...]) -> list[str]:
    """``keys`` (unique) sorted by their position in ``order``."""
    position = {key: i for i, key in enumerate(order)}
    return sorted(dict.fromkeys(keys), key=lambda k: position[k])


def _load_field(item: Any, ctx: ExtractContext) -> FieldValue:
    kind = FieldKind(item.kind)
    key = str(item.name)
    value: Value
    if kind is FieldKind.VECTOR:
        value = get_vector(_single(item), key) or ()
    elif kind in (FieldKind.REF, FieldKind.NAME_REF):
        value = _load_ref(item, kind, ctx)
    elif kind is FieldKind.BINARY:
        value = unescape(str(item.string_value))
    elif kind in _STRING_KINDS:
        value = unescape_text(str(item.string_value))
    elif kind is FieldKind.FLOAT:
        value = float(item.float_value)
    else:
        scalar = get_scalar(_single(item), key)
        value = int(scalar) if scalar is not None else 0
    text = _load_text(item)
    return FieldValue(key, value, text)


class _SingleField:
    """Adapter so the field_access getters (which look up by name) can read one given item."""

    def __init__(self, item: Any) -> None:
        self._item = item

    def get(self, key: str) -> Any:
        return self._item


def _single(item: Any) -> _SingleField:
    return _SingleField(item)


def _load_ref(item: Any, kind: FieldKind, ctx: ExtractContext) -> ElementRef:
    target = item.ref_object
    if target is not None:
        return ElementRef(target_uid=ctx.uid_of(target))
    if item.ref_unresolved:
        if kind is FieldKind.NAME_REF:
            return ElementRef(unresolved_name=str(item.ref_unresolved_name))
        return ElementRef(unresolved_index=int(item.ref_unresolved_index))
    return ElementRef()


def _load_text(item: Any) -> tuple[str | None, ...] | None:
    raw = str(item.text_override)
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except ValueError:
        log.exception("invalid text override on field %s", item.name)
        return None
    return tuple(None if entry is None else str(entry) for entry in parsed)
