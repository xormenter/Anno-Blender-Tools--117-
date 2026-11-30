"""Generic edits of the flat, depth-first ``sub_elements`` collection of an element (``parent`` is an index).

Inserting shifts the parents of later subs, removing drops a whole subtree and shifts them back.
"""

from __future__ import annotations

from typing import Any

from ...core.domain.uid import new_uid
from ...core.schema.field_spec import FieldKind
from ...core.sequences.new_sub import NewSub
from ..properties.field_access import set_scalar
from .condition_state import FieldEditGuard


def subs_of(root: Any) -> Any:
    """The ``sub_elements`` collection of the object ``root``."""
    return root.anno.element.sub_elements


def descendants(subs: Any, index: int) -> list[int]:
    """``index`` and all subs below it, in collection order."""
    found = {index}
    for i, sub in enumerate(subs):
        if int(sub.parent) in found:
            found.add(i)
    return sorted(found)


def place(subs: Any, position: int) -> int:
    """Add an empty sub and move it to ``position``; parents of the subs from there on shift by one."""
    last = len(subs)
    new = subs.add()
    new.parent = -1
    if position < last:
        subs.move(last, position)
        for i, sub in enumerate(subs):
            if i != position and int(sub.parent) >= position:
                sub.parent = int(sub.parent) + 1
    return position


def write_sub(sub: Any, new: NewSub, parent: int) -> None:
    """Fill ``sub`` from the template ``new`` below ``parent`` (fresh uid)."""
    sub.spec = new.spec
    sub.uid = new_uid()
    sub.list_key = new.list_key
    sub.parent = parent
    sub.order = new.order
    sub.has_text = False
    sub.text = ""
    with FieldEditGuard():
        for key, kind, value in new.fields:
            if kind in (FieldKind.REF, FieldKind.NAME_REF):
                item = sub.fields.add()
                item.name = key
                item.kind = kind.value
                item.ref_object = None
            else:
                set_scalar(sub.fields, key, kind, value)


def add_sub(root: Any, new: NewSub, parent: int) -> int:
    """Add ``new`` as the last child of ``parent`` (``-1``: at the end of the collection); returns its index."""
    subs = subs_of(root)
    position = max(descendants(subs, parent)) + 1 if parent >= 0 else len(subs)
    position = place(subs, position)
    write_sub(subs[position], new, parent)
    return position


def add_sub_at(root: Any, new: NewSub, parent: int, position: int) -> int:
    """Add ``new`` as a child of ``parent`` at collection index ``position``; returns its index."""
    subs = subs_of(root)
    position = place(subs, position)
    write_sub(subs[position], new, parent)
    return position


def copy_sub(src: Any, dst: Any) -> None:
    """All data of ``src`` (fields, raw, order, text, spec, list_key) into ``dst``; uid and parent are the caller's."""
    with FieldEditGuard():
        dst.fields.clear()
        dst.raw.clear()
        for item in src.fields:
            new = dst.fields.add()
            for prop in item.bl_rna.properties:
                if prop.identifier != "rna_type" and not prop.is_readonly:
                    setattr(new, prop.identifier, getattr(item, prop.identifier))
        for fragment in src.raw:
            dst.raw.add().data = str(fragment.data)
        for key in ("spec", "list_key", "order", "has_text", "text"):
            setattr(dst, key, getattr(src, key))


def duplicate_subtree(root: Any, index: int, parent: int) -> int:
    """Deep copy of ``index`` with new uids, placed right after the original's subtree; returns its index."""
    subs = subs_of(root)
    block = descendants(subs, index)
    position = block[-1] + 1  # every source index is below this and so does not shift
    new_index: dict[int, int] = {}
    for offset, old in enumerate(block):
        at = place(subs, position + offset)
        copy_sub(subs[old], subs[at])
        subs[at].uid = new_uid()
        subs[at].parent = parent if old == index else new_index[int(subs[old].parent)]
        new_index[old] = at
    return new_index[index]


def remove_subtree(root: Any, index: int) -> None:
    """Remove sub ``index`` with everything below it; parents of the later subs are fixed."""
    subs = subs_of(root)
    gone = descendants(subs, index)
    for i in reversed(gone):
        subs.remove(i)
    for sub in subs:
        parent = int(sub.parent)
        if parent >= 0:
            sub.parent = parent - sum(1 for g in gone if g < parent)


def move_subtree(root: Any, index: int, target: int) -> int:
    """Move the subtree at ``index`` before collection index ``target`` (a position outside the subtree).

    Returns the new index of the subtree root; parents of all subs are fixed.
    """
    subs = subs_of(root)
    block = descendants(subs, index)
    if block[0] <= target <= block[-1] + 1:
        return index
    inside = set(block)
    order = [i for i in range(len(subs)) if i not in inside]
    order[sum(1 for i in order if i < target) : 0] = block
    new_of = {old: new for new, old in enumerate(order)}
    parents = [int(s.parent) for s in subs]
    current = list(range(len(subs)))
    for new, old in enumerate(order):
        pos = current.index(old)
        if pos != new:
            subs.move(pos, new)
            current.insert(new, current.pop(pos))
    for old, parent in enumerate(parents):
        subs[new_of[old]].parent = new_of[parent] if parent >= 0 else -1
    return new_of[index]
