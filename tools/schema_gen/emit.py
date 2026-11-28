"""Merged scanner statistics -> schema JSON document (format: anno117_tools/core/schema/data/README.md)."""

from __future__ import annotations

import heapq
import json
from collections import Counter, defaultdict
from fractions import Fraction
from typing import Any

from .classifier import Classifier
from .scanner import CONTAINER, ELEM, EMPTY, LEAF, LEAF_REP, STRUCT, STRUCT_REP, SpecStats, StatsTable

Entry = dict[str, Any]
Report = dict[str, Any]

# Component families of NESTED vectors; a vector may use any subset of one family (ifo omits zeros, H2).
_NESTED_FAMILIES: tuple[tuple[str, ...], ...] = (
    ("x", "y", "z", "w"),
    ("xf", "yf", "zf", "wf"),
    ("r", "g", "b", "a"),
    # old ifo files carry fixed-point x/y/z/w (and Direction) next to the float xf/yf/zf/wf in one node
    ("x", "y", "z", "w", "Direction", "xf", "yf", "zf", "wf"),
)


def emit_schema(table: StatsTable, classifier: Classifier) -> tuple[dict[str, Any], Report]:
    """Build the schema document from merged statistics.

    Only element specs reachable from the root through lists are emitted. Returns the document and a
    report: ``{"raw": {"SPEC.tag": [count, shapes]}, "fields": {spec: n}, "lists": {spec: n}}``.
    """
    root = classifier.root_name
    elements: dict[str, Entry] = {}
    report: Report = {"raw": {}, "fields": {}, "lists": {}}
    queue = [root]
    while queue:
        name = queue.pop()
        if name in elements:
            continue
        stats = table.get(name, SpecStats())
        entries, children = _entries(name, stats, classifier, report)
        is_root = name == root
        elements[name] = {
            "tag": "" if is_root else stats.tag,
            "config_type": None if is_root else stats.config_type,
            "keep_order": classifier.keep_order(name),
            "help": "",
            "entries": entries,
        }
        report["fields"][name] = sum(1 for entry in entries if "field" in entry)
        report["lists"][name] = sum(1 for entry in entries if "list" in entry)
        queue.extend(child for child in children if child not in elements)
    document = {
        "schema_version": 1,
        "file_type": classifier.file_type,
        "root": root,
        "elements": {name: elements[name] for name in sorted(elements)},
    }
    report["raw"] = dict(sorted(report["raw"].items()))
    return document, report


def dumps_schema(document: dict[str, Any]) -> str:
    """Deterministic JSON text: one element attribute and one entry per line."""
    lines = ["{"]
    lines.append(f'  "schema_version": {json.dumps(document["schema_version"])},')
    lines.append(f'  "file_type": {json.dumps(document["file_type"])},')
    lines.append(f'  "root": {json.dumps(document["root"])},')
    lines.append('  "elements": {')
    names = list(document["elements"])
    for index, name in enumerate(names):
        element = document["elements"][name]
        lines.append(f"    {json.dumps(name)}: {{")
        for attr in ("tag", "config_type", "keep_order", "help"):
            lines.append(f"      {json.dumps(attr)}: {json.dumps(element[attr])},")
        entries = element["entries"]
        if not entries:
            lines.append('      "entries": []')
        else:
            lines.append('      "entries": [')
            for pos, entry in enumerate(entries):
                comma = "," if pos < len(entries) - 1 else ""
                lines.append(f"        {json.dumps(entry, ensure_ascii=False)}{comma}")
            lines.append("      ]")
        lines.append("    }" + ("," if index < len(names) - 1 else ""))
    lines.append("  }")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _entries(name: str, stats: SpecStats, classifier: Classifier, report: Report) -> tuple[list[Entry], list[str]]:
    shapes: dict[str, set[str]] = defaultdict(set)
    for tag, shape in stats.shapes:
        shapes[tag].add(shape)
    entry_by_tag: dict[str, Entry] = {}
    key_by_tag: dict[str, str] = {}
    children: list[str] = []
    scalars: list[str] = []
    for tag in sorted(shapes):
        found = shapes[tag]
        entry: Entry | None = None
        if classifier.keep_raw(name, tag):
            entry = None
        elif CONTAINER in found and found <= {CONTAINER, EMPTY}:
            entry = _list_entry(stats, tag, container=True)
        elif found == {ELEM} or (STRUCT_REP in found and found <= {STRUCT, STRUCT_REP}):
            entry = _list_entry(stats, tag, container=False)
        elif found == {STRUCT}:
            entry = _nested_entry(stats, tag)
        elif LEAF in found and found <= {LEAF, EMPTY, LEAF_REP}:
            # a leaf that is repeated in some elements stays a field; the codec keeps the duplicates raw
            scalars.append(tag)
            continue
        if entry is None:
            report["raw"][f"{name}.{tag}"] = [stats.present[tag], sorted(found)]
            continue
        if "list" in entry:
            children.extend(entry["item_specs"])
        entry_by_tag[tag] = entry
        key_by_tag[tag] = tag
    grouped = _flat_vectors(stats, scalars, shapes)
    for tag in scalars:
        if tag in grouped:
            base = grouped[tag]
            key_by_tag[tag] = base
            if base not in entry_by_tag:
                entry_by_tag[base] = _flat_entry(stats, base)
            continue
        entry_by_tag[tag] = _scalar_entry(name, stats, tag, classifier)
        key_by_tag[tag] = tag
    order = _order(stats, list(shapes), key_by_tag, classifier.keep_order(name))
    return [entry_by_tag[key] for key in order], children


def _list_entry(stats: SpecStats, tag: str, container: bool) -> Entry | None:
    item_tags = {item_tag for (t, item_tag, _spec) in stats.items if t == tag}
    if len(item_tags) != 1:
        return None
    specs = sorted({spec for (t, _item_tag, spec) in stats.items if t == tag})
    return {"list": tag, "container": container, "item_tag": next(iter(item_tags)), "item_specs": specs}


def _nested_entry(stats: SpecStats, tag: str) -> Entry | None:
    """VECTOR/NESTED when most occurrences use components of one family; odd nodes stay raw in the codec."""
    observed = {comps: count for (t, comps), count in stats.nested.items() if t == tag}
    best: tuple[int, tuple[str, ...]] | None = None
    for family in _NESTED_FAMILIES:
        fits = {c: n for c, n in observed.items() if len(set(c)) == len(c) and set(c) <= set(family)}
        total = sum(fits.values())
        if total and (best is None or total > best[0]):  # ties keep the earlier (smaller) family
            best = (total, family)
    if best is None:
        return None
    family = best[1]
    variants = Counter({c: n for c, n in observed.items() if len(set(c)) == len(c) and set(c) <= set(family)})
    union = {c for comps in variants for c in comps}
    whole = [(count, comps) for comps, count in variants.items() if set(comps) == union]
    # the observed order of the most common variant that has every component, else the family order
    comps = max(whole, key=lambda cc: (cc[0], cc[1]))[1] if whole else tuple(c for c in family if c in union)
    entry: Entry = {"field": tag, "kind": "VECTOR", "components": list(comps), "style": "NESTED"}
    if stats.present[tag] == stats.occurrences:
        entry["optional"] = False
    return entry


def _flat_vectors(stats: SpecStats, scalars: list[str], shapes: dict[str, set[str]]) -> dict[str, str]:
    """Map component tags (``Base.x``) to their base when the FLAT vector rule holds."""
    by_base: dict[str, set[tuple[str, ...]]] = defaultdict(set)
    for base, comps in stats.flat:
        by_base[base].add(comps)
    scalar_set = set(scalars)
    grouped: dict[str, str] = {}
    for base, variants in by_base.items():
        if len(variants) != 1 or base in shapes:
            continue
        comps = next(iter(variants))
        tags = [f"{base}.{c}" for c in comps]
        if len(set(comps)) != len(comps) or not all(t in scalar_set for t in tags):
            continue
        if not all(stats.facts[(t, "float")] == stats.facts[(t, "n")] for t in tags):
            continue
        for t in tags:
            grouped[t] = base
    return grouped


def _flat_entry(stats: SpecStats, base: str) -> Entry:
    variants = [(comps, count) for (b, comps), count in stats.flat.items() if b == base]
    comps, count = variants[0]
    entry: Entry = {"field": base, "kind": "VECTOR", "components": list(comps), "style": "FLAT"}
    if count == stats.occurrences:
        entry["optional"] = False
    return entry


def _scalar_entry(name: str, stats: SpecStats, tag: str, classifier: Classifier) -> Entry:
    facts = {fact: count for (t, fact), count in stats.facts.items() if t == tag}
    n = facts.get("n", 0)
    entry: Entry = {"field": tag}
    override = classifier.kind_override(name, tag)
    if override is not None:
        entry["kind"] = override
    elif n == 0:
        entry["kind"] = "STRING"
    elif facts.get("bin", 0) == n:
        entry["kind"] = "BINARY"
    elif facts.get("heading", 0) == n:
        entry["kind"] = "HEADING"
    elif classifier.is_path_tag(name, tag) and facts.get("path", 0) == n and facts.get("float", 0) < n:
        exts = Counter({fact[4:]: count for fact, count in facts.items() if fact.startswith("ext:")})
        extension = min(exts.items(), key=lambda kv: (-kv[1], kv[0]))[0] if exts else ""
        entry["kind"] = "PATH"
        entry["path_role"] = classifier.path_role(name, tag, extension)
    elif facts.get("bw", 0) == n:
        entry["kind"] = "BOOL"
        entry["bool_words"] = True
    elif facts.get("int", 0) == n:
        entry["kind"] = "BOOL" if facts.get("b01", 0) == n else "INT"
    elif facts.get("float", 0) == n:
        entry["kind"] = "FLOAT"
    else:
        entry["kind"] = "STRING"
    if stats.present[tag] == stats.occurrences:
        entry["optional"] = False
    return entry


def _order(stats: SpecStats, tags: list[str], key_by_tag: dict[str, str], keep_order: bool) -> list[str]:
    """Topological order of the adjacent-pair graph over all tags (ties and cycles by mean position)."""
    topo = _toposort(stats, tags)
    keys: list[str] = []
    seen: set[str] = set()

    def add(tag: str) -> None:
        key = key_by_tag.get(tag)
        if key is not None and key not in seen:
            seen.add(key)
            keys.append(key)

    if keep_order and stats.seqs:
        common = min(stats.seqs.items(), key=lambda kv: (-kv[1], kv[0]))[0]
        for tag in common:
            add(tag)
    for tag in topo:
        add(tag)
    return keys


def _toposort(stats: SpecStats, tags: list[str]) -> list[str]:
    def rank(tag: str) -> tuple[Fraction, str]:
        n = stats.pos_n[tag]
        return (Fraction(stats.pos_sum[tag], n) if n else Fraction(0), tag)

    tag_set = set(tags)
    succ: dict[str, set[str]] = defaultdict(set)
    indeg: Counter[str] = Counter({tag: 0 for tag in tags})
    for a, b in stats.pairs:
        if a in tag_set and b in tag_set and b not in succ[a]:
            succ[a].add(b)
            indeg[b] += 1
    ready = [(rank(tag), tag) for tag in tags if indeg[tag] == 0]
    heapq.heapify(ready)
    done: set[str] = set()
    out: list[str] = []
    while len(out) < len(tags):
        if not ready:  # cycle: release the remaining tag with the smallest mean position
            tag = min((t for t in tags if t not in done), key=rank)
            indeg[tag] = 0
            ready.append((rank(tag), tag))
        _, tag = heapq.heappop(ready)
        if tag in done:
            continue
        done.add(tag)
        out.append(tag)
        for nxt in sorted(succ[tag]):
            if nxt in done:
                continue
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(ready, (rank(nxt), nxt))
    return out
