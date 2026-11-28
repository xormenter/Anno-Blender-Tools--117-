"""Helpers over AnnoFieldItem collections (no PropertyGroups are defined here).

Items are looked up by name (the key). Setters clear ``text_override`` because the value changed.
STRING/PATH/HEADING/BINARY values are stored as given: callers escape bytes and text first.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from ...core.schema.field_spec import FieldKind

if TYPE_CHECKING:
    from .field_item import AnnoFieldItem

_INT32_MIN = -(2**31)
_INT32_MAX = 2**31 - 1
_TEXT_KINDS = frozenset({FieldKind.STRING, FieldKind.PATH, FieldKind.HEADING, FieldKind.BINARY})
MAX_VECTOR_COMPONENTS = 16  # BoundingBox/IntersectBox vectors need 6 or 9
_MAX_COMPONENTS = MAX_VECTOR_COMPONENTS


def find_field(fields: Any, key: str) -> AnnoFieldItem | None:
    """Return the field item named ``key``, or None."""
    item: AnnoFieldItem | None = fields.get(key)
    return item


def _ensure(fields: Any, key: str, kind: FieldKind) -> AnnoFieldItem:
    """Return the item for ``key`` (created if missing), with its kind set and text override cleared."""
    item = find_field(fields, key)
    if item is None:
        item = fields.add()
        item.name = key
    item.kind = kind.value
    item.text_override = ""
    return item


def get_scalar(fields: Any, key: str, default: Any = None) -> int | float | str | None:
    """Return the scalar value of ``key`` by its kind; ``default`` if absent or not a scalar kind."""
    item = find_field(fields, key)
    if item is None:
        return default
    kind = FieldKind(item.kind)
    if kind in (FieldKind.INT, FieldKind.BOOL):
        if item.int_as_text:
            return int(item.string_value)
        return int(item.int_value)
    if kind is FieldKind.FLOAT:
        return float(item.float_value)
    if kind in _TEXT_KINDS:
        return str(item.string_value)
    return default


def set_scalar(fields: Any, key: str, kind: FieldKind, value: Any) -> AnnoFieldItem:
    """Create or update the scalar field ``key``. Ints outside int32 are stored as decimal text."""
    if kind in (FieldKind.INT, FieldKind.BOOL):
        number = int(value)
        item = _ensure(fields, key, kind)
        if _INT32_MIN <= number <= _INT32_MAX:
            item.int_value = number
            item.int_as_text = False
            item.string_value = ""
        else:
            item.int_value = 0
            item.int_as_text = True
            item.string_value = str(number)
        return item
    if kind is FieldKind.FLOAT:
        item = _ensure(fields, key, kind)
        item.float_value = float(value)
        return item
    if kind in _TEXT_KINDS:
        item = _ensure(fields, key, kind)
        item.string_value = str(value)
        return item
    raise ValueError(f"set_scalar does not accept kind {kind.value} (field {key!r})")


def get_vector(fields: Any, key: str) -> tuple[float | None, ...] | None:
    """Return the components of vector ``key``; a component whose mask bit is clear is None."""
    item = find_field(fields, key)
    if item is None or FieldKind(item.kind) is not FieldKind.VECTOR:
        return None
    length = int(item.vector_len)
    mask = int(item.vector_mask)
    values = tuple(float(component) for component in item.vector_value)
    return tuple(values[i] if (mask >> i) & 1 else None for i in range(length))


def set_vector(fields: Any, key: str, values: Sequence[float | None]) -> AnnoFieldItem:
    """Create or update vector ``key``. ``None`` components are stored as absent (mask bit clear)."""
    if len(values) > _MAX_COMPONENTS:
        raise ValueError(f"vector {key!r} has {len(values)} components, at most {_MAX_COMPONENTS} allowed")
    item = _ensure(fields, key, FieldKind.VECTOR)
    stored = [0.0] * _MAX_COMPONENTS
    mask = 0
    for index, component in enumerate(values):
        if component is not None:
            stored[index] = float(component)
            mask |= 1 << index
    item.vector_value = stored
    item.vector_mask = mask
    item.vector_len = len(values)
    return item
