"""Generic statistics over tag trees: per element spec, which children occur, in which shape and order.

scan_tree() walks one file; SpecStats.merge() combines files (also across processes). Decisions about
what becomes a field, list or raw child are made later by emit.py from the merged statistics.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter
from dataclasses import dataclass, field

from anno117_tools.core.tagtree.tag_node import TagNode

from .classifier import Classifier

# Child shapes recorded per occurrence of a tag inside one element.
LEAF = "leaf"  # text only, once
EMPTY = "empty"  # no text, no children, once
LEAF_REP = "leaf_rep"  # leaf tag repeated inside one element
ELEM = "elem"  # an element by itself (classifier.item_spec), directly in the element
CONTAINER = "container"  # has element children
STRUCT = "struct"  # other children, once
STRUCT_REP = "struct_rep"  # other children, tag repeated inside one element
MIXED = "mixed"  # element children next to other children

FLAT_COMPONENT = re.compile(r"^(.+)\.([xyzwrgba])$")
_INT = re.compile(r"^-?\d+$")
_FLOAT = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")
_EXT = re.compile(r"\.([A-Za-z0-9]{2,4})$")

StatsTable = dict[str, "SpecStats"]


@dataclass(slots=True)
class SpecStats:
    """Mergeable counters for one element spec (all occurrences in all scanned files)."""

    tag: str = ""
    config_type: str | None = None
    occurrences: int = 0
    present: Counter[str] = field(default_factory=Counter)  # tag -> occurrences containing it
    shapes: Counter[tuple[str, str]] = field(default_factory=Counter)  # (tag, shape)
    items: Counter[tuple[str, str, str]] = field(default_factory=Counter)  # (tag, item_tag, spec) of lists
    facts: Counter[tuple[str, str]] = field(default_factory=Counter)  # (tag, fact) over leaf values
    flat: Counter[tuple[str, tuple[str, ...]]] = field(default_factory=Counter)  # (base, components)
    nested: Counter[tuple[str, tuple[str, ...]]] = field(default_factory=Counter)  # (tag, child tags)
    pairs: Counter[tuple[str, str]] = field(default_factory=Counter)  # adjacent distinct tags (a before b)
    pos_sum: Counter[str] = field(default_factory=Counter)
    pos_n: Counter[str] = field(default_factory=Counter)
    seqs: Counter[tuple[str, ...]] = field(default_factory=Counter)  # tag sequences (keep_order specs only)

    def merge(self, other: SpecStats) -> None:
        """Add the counters of ``other`` to this one."""
        if not self.tag:
            self.tag = other.tag
        if self.config_type is None:
            self.config_type = other.config_type
        self.occurrences += other.occurrences
        self.present.update(other.present)
        self.shapes.update(other.shapes)
        self.items.update(other.items)
        self.facts.update(other.facts)
        self.flat.update(other.flat)
        self.nested.update(other.nested)
        self.pairs.update(other.pairs)
        self.pos_sum.update(other.pos_sum)
        self.pos_n.update(other.pos_n)
        self.seqs.update(other.seqs)


def merge_tables(target: StatsTable, source: StatsTable) -> StatsTable:
    """Merge ``source`` into ``target`` (in place) and return ``target``."""
    for name, stats in source.items():
        if name in target:
            target[name].merge(stats)
        else:
            target[name] = stats
    return target


def scan_tree(root: TagNode, classifier: Classifier, table: StatsTable | None = None) -> StatsTable:
    """Collect statistics of one file tree (the nameless root from read_tree) into ``table``."""
    table = {} if table is None else table
    _scan_element(root, classifier.root_name, "", None, classifier, table)
    return table


def leaf_facts(tag: str, node: TagNode) -> list[str]:
    """Facts about one leaf value: nonempty, int, float, b01, path, ext:<e>, heading, bin, bw."""
    if node.data is not None:
        return ["n", "bin"]
    text = node.text
    if not text:
        return []
    facts = ["n"]
    if _INT.match(text):
        facts.append("int")
        if text in ("0", "1"):
            facts.append("b01")
    if _FLOAT.match(text):
        facts.append("float")
    ext = _EXT.search(text)
    if "/" in text or "\\" in text or ext:
        facts.append("path")
        if ext:
            facts.append("ext:" + ext.group(1).lower())
    if text == tag and "[" in tag:
        facts.append("heading")
    if text in ("True", "False"):
        facts.append("bw")  # boolean word (fc)
    return facts


def _scan_element(
    node: TagNode, name: str, tag: str, config_type: str | None, classifier: Classifier, table: StatsTable
) -> None:
    stats = table.get(name)
    if stats is None:
        stats = table[name] = SpecStats(tag=tag, config_type=config_type)
    stats.occurrences += 1
    counts = Counter(child.name for child in node.children)
    sequence: list[str] = []
    flat: dict[str, list[str]] = {}
    for child in node.children:
        ctag = child.name
        if not sequence or sequence[-1] != ctag:
            sequence.append(ctag)
        repeated = counts[ctag] > 1
        item = classifier.item_spec(name, child)
        if item is not None:
            stats.shapes[(ctag, ELEM)] += 1
            stats.items[(ctag, ctag, item)] += 1
            _scan_element(child, item, ctag, classifier.config_type(child), classifier, table)
        elif child.children:
            _scan_structured(stats, name, child, repeated, classifier, table)
        elif child.data is None and not child.text:
            stats.shapes[(ctag, LEAF_REP if repeated else EMPTY)] += 1
        else:
            stats.shapes[(ctag, LEAF_REP if repeated else LEAF)] += 1
            for fact in leaf_facts(ctag, child):
                stats.facts[(ctag, fact)] += 1
        if not child.children:
            match = FLAT_COMPONENT.match(ctag)
            if match:
                flat.setdefault(match.group(1), []).append(match.group(2))
    for ctag in counts:
        stats.present[ctag] += 1
    for base, comps in flat.items():
        stats.flat[(base, tuple(comps))] += 1
    first: dict[str, int] = {}
    for index, ctag in enumerate(sequence):
        first.setdefault(ctag, index)
    for ctag, index in first.items():
        stats.pos_sum[ctag] += index
        stats.pos_n[ctag] += 1
    for a, b in itertools.pairwise(sequence):
        if a != b:
            stats.pairs[(a, b)] += 1
    if classifier.keep_order(name):
        stats.seqs[tuple(first)] += 1


def _scan_structured(
    stats: SpecStats, name: str, child: TagNode, repeated: bool, classifier: Classifier, table: StatsTable
) -> None:
    ctag = child.name
    in_container = getattr(classifier, "container_item_spec", None)
    if callable(in_container):  # optional hook: the spec of a container item may depend on the container tag
        elements = [(grand, in_container(name, ctag, grand)) for grand in child.children]
    else:
        elements = [(grand, classifier.item_spec(name, grand)) for grand in child.children]
    specs = [(grand.name, spec) for grand, spec in elements if spec is not None]
    if specs:
        stats.shapes[(ctag, CONTAINER if len(specs) == len(elements) and not repeated else MIXED)] += 1
        for grand, spec in elements:
            if spec is not None:
                stats.items[(ctag, grand.name.rstrip(), spec)] += 1
                _scan_element(grand, spec, grand.name, classifier.config_type(grand), classifier, table)
        return
    stats.shapes[(ctag, STRUCT_REP if repeated else STRUCT)] += 1
    leaves = all(not grand.children for grand in child.children)
    stats.nested[(ctag, tuple(grand.name for grand in child.children) if leaves else ("<struct>",))] += 1
    sub = f"{name}_{ctag}"
    stats.items[(ctag, ctag, sub)] += 1
    _scan_element(child, sub, ctag, None, classifier, table)
