"""Lenient comparison of two tag trees: identical / equivalent / different."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from .number_formatter import parse_float, to_float32
from .tag_node import TagNode

MAX_DIFFERENCES = 50


class CompareLevel(IntEnum):
    IDENTICAL = 0
    EQUIVALENT = 1
    DIFFERENT = 2


@dataclass(frozen=True, slots=True)
class Difference:
    level: CompareLevel
    path: str
    message: str


@dataclass(frozen=True, slots=True)
class CompareResult:
    level: CompareLevel
    differences: tuple[Difference, ...]


def _texts_equal(a: str, b: str) -> bool:
    if a == b:
        return True
    fa, fb = parse_float(a), parse_float(b)
    if fa is None or fb is None:
        return False
    if to_float32(fa) == to_float32(fb):
        return True
    return abs(fa - fb) <= 1e-6 * max(abs(fa), abs(fb))


class _Comparer:
    def __init__(self, unordered: frozenset[str]) -> None:
        self.unordered = unordered
        self.diffs: list[Difference] = []
        self.level = CompareLevel.IDENTICAL

    def _add(self, level: CompareLevel, path: str, message: str) -> None:
        self.level = max(self.level, level)
        if len(self.diffs) < MAX_DIFFERENCES:
            self.diffs.append(Difference(level, path, message))

    def _sub(self, a: TagNode, b: TagNode) -> CompareLevel:
        """Compare in a scratch comparer and return the level only."""
        sub = _Comparer(self.unordered)
        sub.node(a, b, "")
        return sub.level

    def node(self, a: TagNode, b: TagNode, path: str) -> None:
        if a.name != b.name:
            self._add(CompareLevel.DIFFERENT, path, f"tag name {a.name!r} != {b.name!r}")
            return
        if a.verbatim is not None or b.verbatim is not None:
            if a.verbatim != b.verbatim:
                self._add(CompareLevel.DIFFERENT, path, "verbatim fragment differs")
            return
        if a.data != b.data:
            self._add(CompareLevel.DIFFERENT, path, "CDATA bytes differ")
        if a.text != b.text:
            ta = (a.text or "").strip()
            tb = (b.text or "").strip()
            if _texts_equal(ta, tb):
                self._add(CompareLevel.EQUIVALENT, path, f"text {a.text!r} ~ {b.text!r}")
            else:
                self._add(CompareLevel.DIFFERENT, path, f"text {a.text!r} != {b.text!r}")
        elif (a.short, a.empty, a.tail, a.head, a.trail, a.closed) != (
            b.short,
            b.empty,
            b.tail,
            b.head,
            b.trail,
            b.closed,
        ):
            self._add(CompareLevel.EQUIVALENT, path, "whitespace/closing form differs")
        self._children(a, b, path)

    def _children(self, a: TagNode, b: TagNode, path: str) -> None:
        names_a = [c.name for c in a.children]
        names_b = [c.name for c in b.children]
        if names_a != names_b and sorted(names_a) == sorted(names_b):
            self._add(CompareLevel.EQUIVALENT, path, "child order differs")
        groups_a: dict[str, list[TagNode]] = {}
        groups_b: dict[str, list[TagNode]] = {}
        for c in a.children:
            groups_a.setdefault(c.name, []).append(c)
        for c in b.children:
            groups_b.setdefault(c.name, []).append(c)
        for name in groups_a.keys() | groups_b.keys():
            ga, gb = groups_a.get(name, []), groups_b.get(name, [])
            if name not in groups_b or name not in groups_a:
                self._add(CompareLevel.DIFFERENT, f"{path}/{name}", "tag missing on one side")
                continue
            if a.name in self.unordered:
                self._multiset(ga, gb, path, name)
                continue
            if len(ga) != len(gb):
                self._add(CompareLevel.DIFFERENT, f"{path}/{name}", f"count {len(ga)} != {len(gb)}")
            for i, (x, y) in enumerate(zip(ga, gb, strict=False)):
                self.node(x, y, f"{path}/{name}[{i}]" if len(ga) > 1 else f"{path}/{name}")

    def _multiset(self, ga: list[TagNode], gb: list[TagNode], path: str, name: str) -> None:
        if len(ga) != len(gb):
            self._add(CompareLevel.DIFFERENT, f"{path}/{name}", f"count {len(ga)} != {len(gb)}")
            return
        rest = list(gb)
        reordered = False
        worst = CompareLevel.IDENTICAL
        for i, x in enumerate(ga):
            levels = [self._sub(x, y) for y in rest]
            best = min(range(len(rest)), key=lambda k: levels[k])
            if levels[best] == CompareLevel.DIFFERENT:
                self._add(CompareLevel.DIFFERENT, f"{path}/{name}[{i}]", "no matching element")
                continue
            worst = max(worst, levels[best])
            reordered = reordered or best != 0
            rest.pop(best)
        if reordered or worst > CompareLevel.IDENTICAL:
            self._add(CompareLevel.EQUIVALENT, f"{path}/{name}", "unordered elements match leniently")


def compare_trees(a: TagNode, b: TagNode, *, unordered_lists: frozenset[str] = frozenset()) -> CompareResult:
    """Compare two trees leniently (whitespace, number text, field order) with a path per difference."""
    cmp = _Comparer(unordered_lists)
    cmp.node(a, b, a.name)
    return CompareResult(cmp.level, tuple(cmp.diffs))


def compare_bytes(a: bytes, b: bytes, *, unordered_lists: frozenset[str] = frozenset()) -> CompareResult:
    """Compare two serialized files; equal bytes are IDENTICAL, otherwise the parsed trees are compared."""
    if a == b:
        return CompareResult(CompareLevel.IDENTICAL, ())
    from .tag_reader import read_tree  # lazy: written by T01

    result = compare_trees(read_tree(a), read_tree(b), unordered_lists=unordered_lists)
    if result.level == CompareLevel.IDENTICAL:
        diff = Difference(CompareLevel.EQUIVALENT, "", "bytes differ")
        result = CompareResult(CompareLevel.EQUIVALENT, (diff,))
    return result
