"""Small tree-walk helpers shared by the rules."""

from __future__ import annotations

from collections.abc import Iterator

from ...domain.element import Element


def walk(root: Element) -> Iterator[Element]:
    """Yield ``root`` and all descendants, depth first, in file order."""
    stack: list[Element] = [root]
    while stack:
        current = stack.pop()
        yield current
        for child_list in reversed(current.lists):
            stack.extend(reversed(child_list.items))


def find_by_spec(root: Element, *names: str) -> Iterator[Element]:
    """Yield every element in the subtree whose spec is one of ``names``."""
    wanted = set(names)
    for element in walk(root):
        if element.spec in wanted:
            yield element
