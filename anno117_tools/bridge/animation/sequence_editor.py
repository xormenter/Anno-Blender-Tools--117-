"""Edit the asset's SEQUENCE sub-elements in place (14 §3.5): add / duplicate / remove sequences, tracks, elements.

``sub_elements`` is flat and depth first; ``parent`` is an index. Inserting shifts the parents of later subs,
removing drops a whole subtree and shifts them back. Export resolves model refs from ``ref_object``, so moving
subs around is safe. Each function takes an optional ``fs``: when given, a running preview is rebuilt.
"""

from __future__ import annotations

import logging
from typing import Any

from ...core.domain.uid import new_uid
from ...core.schema.field_spec import FieldKind
from ...core.sequences.new_sub import NewSub
from ...core.sequences.sequence_templates import new_sequence, new_track, new_track_element
from ..mapping.condition_state import FieldEditGuard
from ..properties.field_access import set_scalar
from .preview_driver import start_sequence, stop_sequence
from .sequence_rows import SEQUENCE, TRACK, TRACK_ELEMENT

log = logging.getLogger(__name__)


def _subs(root: Any) -> Any:
    return root.anno.element.sub_elements


def _descendants(subs: Any, index: int) -> list[int]:
    """``index`` and all subs below it, in collection order."""
    found = {index}
    for i, sub in enumerate(subs):
        if int(sub.parent) in found:
            found.add(i)
    return sorted(found)


def _place(subs: Any, position: int) -> int:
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


def _write(sub: Any, new: NewSub, parent: int) -> None:
    sub.spec = new.spec
    sub.uid = new_uid()
    sub.list_key = new.list_key
    sub.parent = parent
    sub.order = new.order
    sub.has_text = False
    sub.text = ""
    with FieldEditGuard():
        for key, kind, value in new.fields:
            if kind is FieldKind.REF:
                item = sub.fields.add()
                item.name = key
                item.kind = kind.value
                item.ref_object = None
            else:
                set_scalar(sub.fields, key, kind, value)


def _add(root: Any, new: NewSub, parent: int) -> int:
    subs = _subs(root)
    position = max(_descendants(subs, parent)) + 1 if parent >= 0 else len(subs)
    position = _place(subs, position)
    _write(subs[position], new, parent)
    return position


def _copy_sub(src: Any, dst: Any) -> None:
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


def _members(subs: Any, kind: str, parent: int) -> list[int]:
    return [i for i, s in enumerate(subs) if str(s.spec) == kind and int(s.parent) == parent]


def _renumber_tracks(subs: Any, sequence: int) -> None:
    with FieldEditGuard():
        for number, track in enumerate(_members(subs, TRACK, sequence)):
            set_scalar(subs[track].fields, "TrackID", FieldKind.INT, number)


def _set_active(root: Any, index: int) -> None:
    root.anno.asset.active_sequence_index = index


def _valid_active(root: Any) -> None:
    sequences = _members(_subs(root), SEQUENCE, -1)
    if int(root.anno.asset.active_sequence_index) not in sequences:
        root.anno.asset.active_sequence_index = sequences[0] if sequences else -1


def refresh_preview(root: Any, fs: Any) -> list[str]:
    """Rebuild the running preview of ``root`` after an edit (stop it when its sequence is gone)."""
    uid = str(root.anno.asset.active_sequence_uid)
    if not uid:
        return []
    if any(str(s.uid) == uid and str(s.spec) == SEQUENCE for s in _subs(root)):
        return start_sequence(root, uid, fs)
    stop_sequence(root)
    return []


def _finish(root: Any, fs: Any) -> None:
    _valid_active(root)
    if fs is not None:
        refresh_preview(root, fs)


def add_sequence(root: Any, fs: Any = None, sequence_id: int = 0) -> int:
    """A new SEQUENCE with one empty track; returns its sub index (and makes it the active list row)."""
    index = _add(root, new_sequence(sequence_id), -1)
    _add(root, new_track(0), index)
    _set_active(root, index)
    _finish(root, fs)
    return index


def _duplicate(root: Any, index: int, parent: int) -> int:
    """Deep copy of ``index`` with new uids, placed right after the original's subtree; returns its index."""
    subs = _subs(root)
    block = _descendants(subs, index)
    position = block[-1] + 1  # every source index is below this and so does not shift
    new_index: dict[int, int] = {}
    for offset, old in enumerate(block):
        at = _place(subs, position + offset)
        _copy_sub(subs[old], subs[at])
        subs[at].uid = new_uid()
        subs[at].parent = parent if old == index else new_index[int(subs[old].parent)]
        new_index[old] = at
    return new_index[index]


def duplicate_sequence(root: Any, index: int, fs: Any = None) -> int:
    """Deep copy of sequence ``index``; returns the new index (made the active list row)."""
    subs = _subs(root)
    if not 0 <= index < len(subs) or str(subs[index].spec) != SEQUENCE:
        return -1
    first = _duplicate(root, index, -1)
    _set_active(root, first)
    _finish(root, fs)
    return first


def remove_subtree(root: Any, index: int) -> None:
    """Remove sub ``index`` with everything below it; parents of the later subs are fixed."""
    subs = _subs(root)
    gone = _descendants(subs, index)
    for i in reversed(gone):
        subs.remove(i)
    for sub in subs:
        parent = int(sub.parent)
        if parent >= 0:
            sub.parent = parent - sum(1 for g in gone if g < parent)


def remove_sequence(root: Any, index: int, fs: Any = None) -> None:
    """Remove sequence ``index``; the preview stops when it was the shown one, else it is rebuilt (with ``fs``)."""
    subs = _subs(root)
    if not 0 <= index < len(subs) or str(subs[index].spec) != SEQUENCE:
        return
    remove_subtree(root, index)
    _valid_active(root)
    uid = str(root.anno.asset.active_sequence_uid)
    if uid and not any(str(s.uid) == uid for s in _subs(root)):
        stop_sequence(root)
    elif fs is not None:
        refresh_preview(root, fs)


def add_track(root: Any, sequence: int, fs: Any = None) -> int:
    """A new empty track at the end of ``sequence``; TrackIDs are renumbered."""
    index = _add(root, new_track(len(_members(_subs(root), TRACK, sequence))), sequence)
    _renumber_tracks(_subs(root), sequence)
    _finish(root, fs)
    return index


def remove_track(root: Any, track: int, fs: Any = None) -> None:
    subs = _subs(root)
    if not 0 <= track < len(subs) or str(subs[track].spec) != TRACK:
        return
    sequence = int(subs[track].parent)
    remove_subtree(root, track)
    _renumber_tracks(_subs(root), sequence)
    _finish(root, fs)


def _end_time(sub: Any) -> int:
    item = sub.fields.get("EndTime")
    return int(item.int_value) if item is not None else 0


def add_element(root: Any, track: int, kind: int, fs: Any = None) -> int:
    """A new element of ``kind`` at the end of ``track``, starting where the track's last element ends."""
    subs = _subs(root)
    start = max((_end_time(subs[e]) for e in _members(subs, TRACK_ELEMENT, track)), default=0)
    index = _add(root, new_track_element(kind, start), track)
    _finish(root, fs)
    return index


def duplicate_element(root: Any, element: int, fs: Any = None) -> int:
    subs = _subs(root)
    if not 0 <= element < len(subs) or str(subs[element].spec) != TRACK_ELEMENT:
        return -1
    index = _duplicate(root, element, int(subs[element].parent))
    _finish(root, fs)
    return index


def remove_element(root: Any, element: int, fs: Any = None) -> None:
    subs = _subs(root)
    if not 0 <= element < len(subs) or str(subs[element].spec) != TRACK_ELEMENT:
        return
    remove_subtree(root, element)
    _finish(root, fs)
