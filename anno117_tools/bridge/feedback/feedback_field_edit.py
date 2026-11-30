"""Write single fields of feedback sub-elements: values, name references, id lists and the GUID list (16 §8.3)."""

from __future__ import annotations

import struct
from typing import Any

from ...core.feedback import feedback_templates as tpl
from ...core.infra.text_escape import escape, unescape
from ...core.schema.field_spec import FieldKind
from ...core.validation.rules.guids import decode_guid_variations
from ..mapping.condition_state import FieldEditGuard
from ..mapping.sub_tree import add_sub, descendants, subs_of
from ..properties.field_access import find_field, set_scalar

GUID_KEY = "GuidVariationList"
_SCALARS = (FieldKind.INT, FieldKind.BOOL, FieldKind.FLOAT, FieldKind.STRING, FieldKind.PATH)


def set_value(group: Any, index: int, key: str, value: Any) -> bool:
    """Set the existing scalar field ``key`` of sub ``index`` by its own kind; False when it is missing."""
    subs = subs_of(group)
    if not 0 <= index < len(subs):
        return False
    item = find_field(subs[index].fields, key)
    if item is None or FieldKind(item.kind) not in _SCALARS:
        return False
    with FieldEditGuard():
        set_scalar(subs[index].fields, key, FieldKind(item.kind), value)
    return True


def set_ref(group: Any, index: int, key: str, target: Any | None) -> bool:
    """Point the name reference ``key`` of sub ``index`` at the object ``target`` (None clears it)."""
    subs = subs_of(group)
    if not 0 <= index < len(subs):
        return False
    with FieldEditGuard():
        item = find_field(subs[index].fields, key)
        if item is None:
            item = subs[index].fields.add()
            item.name = key
            item.kind = FieldKind.NAME_REF.value
        item.ref_object = target
        item.ref_unresolved = False
        item.ref_unresolved_name = ""
        item.string_value = ""
    return True


def _read_int32s(raw: bytes) -> list[int]:
    data = raw
    if len(data) >= 4 and struct.unpack_from("<i", data, 0)[0] == len(data) - 4:
        data = data[4:]
    count = len(data) // 4
    return list(struct.unpack_from(f"<{count}i", data, 0)) if count else []


def int_list(group: Any, index: int, key: str) -> list[int]:
    """The int32 list stored in the BINARY field ``key`` (``[payload size][int32...]``)."""
    subs = subs_of(group)
    item = find_field(subs[index].fields, key) if 0 <= index < len(subs) else None
    return [] if item is None else _read_int32s(unescape(str(item.string_value)))


def set_int_list(group: Any, index: int, key: str, values: list[int]) -> None:
    """Replace the int32 list of the BINARY field ``key``."""
    body = struct.pack(f"<{len(values)}i", *values)
    with FieldEditGuard():
        set_scalar(subs_of(group)[index].fields, key, FieldKind.BINARY, escape(struct.pack("<i", len(body)) + body))


def _find_owner(group: Any, config: int) -> int:
    subs = subs_of(group)
    for i in descendants(subs, config):
        if str(subs[i].spec) == tpl.ASSET_VARIATION_LIST:
            return i
    return -1


def _guid_owner(group: Any, config: int) -> int:
    found = _find_owner(group, config)
    return found if found >= 0 else add_sub(group, tpl.new_asset_variation_list(), config)


def read_guid_pairs(group: Any, config: int) -> list[tuple[int, int]]:
    """``(guid, variation)`` pairs of ``config``."""
    owner = _find_owner(group, config)
    item = None if owner < 0 else find_field(subs_of(group)[owner].fields, GUID_KEY)
    return [] if item is None else list(decode_guid_variations(unescape(str(item.string_value))))


def _write_pairs(group: Any, config: int, pairs: list[tuple[int, int]]) -> None:
    body = b"".join(struct.pack("<ii", guid, variation) for guid, variation in pairs)
    owner = _guid_owner(group, config)
    with FieldEditGuard():
        set_scalar(
            subs_of(group)[owner].fields, GUID_KEY, FieldKind.BINARY, escape(struct.pack("<i", len(body)) + body)
        )


def add_guid(group: Any, config: int, guid: int, variation: int = -1) -> None:
    """Append ``(guid, variation)`` to the GUID list of ``config``."""
    _write_pairs(group, config, [*read_guid_pairs(group, config), (guid, variation)])


def remove_guid(group: Any, config: int, position: int) -> None:
    """Remove the GUID at ``position`` of the GUID list of ``config``."""
    pairs = read_guid_pairs(group, config)
    if 0 <= position < len(pairs):
        del pairs[position]
        _write_pairs(group, config, pairs)
