"""Read-only helpers over references in an element tree."""

from __future__ import annotations

from collections.abc import Iterator

from ..element import Element, ElementRef, FieldValue


def iter_refs(element: Element) -> Iterator[tuple[Element, FieldValue]]:
    """Yield ``(owner, field)`` for every field holding an ``ElementRef`` (REF/NAME_REF) in the subtree, depth first."""
    stack: list[Element] = [element]
    while stack:
        current = stack.pop()
        for fvalue in current.fields:
            if isinstance(fvalue.value, ElementRef):
                yield current, fvalue
        for child_list in reversed(current.lists):
            stack.extend(reversed(child_list.items))


def list_uids(main: Element, list_key: str) -> list[str]:
    """The uids of the items of ``main``'s list ``list_key`` in list order (empty when the list is absent)."""
    return [item.uid for item in main.items(list_key)]
