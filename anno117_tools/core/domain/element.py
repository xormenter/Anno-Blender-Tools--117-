"""Generic, schema-driven element model (docs/architecture.md)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Union

RAW_PREFIX = "~"


@dataclass(frozen=True, slots=True)
class ElementRef:
    """A reference to another element: resolved (target_uid) or kept as imported (unresolved_*)."""

    target_uid: str | None = None
    unresolved_index: int | None = None
    unresolved_name: str | None = None

    @property
    def is_resolved(self) -> bool:
        return self.target_uid is not None


Component = Union[float, None]
Value = Union[int, float, str, bytes, tuple[Component, ...], ElementRef, None]


@dataclass(frozen=True, slots=True)
class FieldValue:
    """One known field. text holds per-component on-disk text only where the formatter would differ."""

    key: str
    value: Value
    text: tuple[str | None, ...] | None = None


@dataclass(frozen=True, slots=True)
class RawFragment:
    """Exact bytes of one child node the codec did not map, including its trailing whitespace."""

    data: bytes


@dataclass(frozen=True, slots=True)
class ChildList:
    key: str
    items: tuple[Element, ...]


@dataclass(frozen=True, slots=True)
class Element:
    spec: str
    uid: str
    fields: tuple[FieldValue, ...] = ()
    lists: tuple[ChildList, ...] = ()
    raw: tuple[RawFragment, ...] = ()
    order: tuple[str, ...] = ()
    text: str | None = None

    def field(self, key: str) -> FieldValue | None:
        for item in self.fields:
            if item.key == key:
                return item
        return None

    def value(self, key: str, default: Value = None) -> Value:
        item = self.field(key)
        return default if item is None else item.value

    def items(self, list_key: str) -> tuple[Element, ...]:
        for child_list in self.lists:
            if child_list.key == list_key:
                return child_list.items
        return ()

    def has_list(self, list_key: str) -> bool:
        return any(child_list.key == list_key for child_list in self.lists)

    def with_field(self, new: FieldValue) -> Element:
        """Replace the field with the same key, or append it."""
        fields = list(self.fields)
        for index, item in enumerate(fields):
            if item.key == new.key:
                fields[index] = new
                return replace(self, fields=tuple(fields))
        return replace(self, fields=(*fields, new))

    def without_field(self, key: str) -> Element:
        return replace(self, fields=tuple(item for item in self.fields if item.key != key))

    def with_items(self, list_key: str, items: tuple[Element, ...]) -> Element:
        """Replace the list with that key, or append it."""
        lists = list(self.lists)
        for index, child_list in enumerate(lists):
            if child_list.key == list_key:
                lists[index] = ChildList(list_key, items)
                return replace(self, lists=tuple(lists))
        return replace(self, lists=(*lists, ChildList(list_key, items)))
