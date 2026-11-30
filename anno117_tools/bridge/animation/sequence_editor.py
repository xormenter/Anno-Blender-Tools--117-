"""Edit the asset's SEQUENCE sub-elements in place (14 §3.5): add / duplicate / remove sequences, tracks, elements.

``sub_elements`` is flat and depth first; ``parent`` is an index. Inserting shifts the parents of later subs,
removing drops a whole subtree and shifts them back. Export resolves model refs from ``ref_object``, so moving
subs around is safe. Each function takes an optional ``fs``: when given, a running preview is rebuilt.
"""

from __future__ import annotations

import logging
from typing import Any

from ...core.schema.field_spec import FieldKind
from ...core.sequences.sequence_templates import new_sequence, new_track, new_track_element
from ..mapping.condition_state import FieldEditGuard
from ..mapping.sub_tree import add_sub, duplicate_subtree, remove_subtree, subs_of
from ..properties.field_access import set_scalar
from .preview_driver import start_sequence, stop_sequence
from .sequence_rows import SEQUENCE, TRACK, TRACK_ELEMENT

log = logging.getLogger(__name__)


def _members(subs: Any, kind: str, parent: int) -> list[int]:
    return [i for i, s in enumerate(subs) if str(s.spec) == kind and int(s.parent) == parent]


def _renumber_tracks(subs: Any, sequence: int) -> None:
    with FieldEditGuard():
        for number, track in enumerate(_members(subs, TRACK, sequence)):
            set_scalar(subs[track].fields, "TrackID", FieldKind.INT, number)


def _set_active(root: Any, index: int) -> None:
    root.anno.asset.active_sequence_index = index


def _valid_active(root: Any) -> None:
    sequences = _members(subs_of(root), SEQUENCE, -1)
    if int(root.anno.asset.active_sequence_index) not in sequences:
        root.anno.asset.active_sequence_index = sequences[0] if sequences else -1


def refresh_preview(root: Any, fs: Any) -> list[str]:
    """Rebuild the running preview of ``root`` after an edit (stop it when its sequence is gone)."""
    uid = str(root.anno.asset.active_sequence_uid)
    if not uid:
        return []
    if any(str(s.uid) == uid and str(s.spec) == SEQUENCE for s in subs_of(root)):
        return start_sequence(root, uid, fs)
    stop_sequence(root)
    return []


def _finish(root: Any, fs: Any) -> None:
    _valid_active(root)
    if fs is not None:
        refresh_preview(root, fs)


def add_sequence(root: Any, fs: Any = None, sequence_id: int = 0) -> int:
    """A new SEQUENCE with one empty track; returns its sub index (and makes it the active list row)."""
    index = add_sub(root, new_sequence(sequence_id), -1)
    add_sub(root, new_track(0), index)
    _set_active(root, index)
    _finish(root, fs)
    return index


def duplicate_sequence(root: Any, index: int, fs: Any = None) -> int:
    """Deep copy of sequence ``index``; returns the new index (made the active list row)."""
    subs = subs_of(root)
    if not 0 <= index < len(subs) or str(subs[index].spec) != SEQUENCE:
        return -1
    first = duplicate_subtree(root, index, -1)
    _set_active(root, first)
    _finish(root, fs)
    return first


def remove_sequence(root: Any, index: int, fs: Any = None) -> None:
    """Remove sequence ``index``; the preview stops when it was the shown one, else it is rebuilt (with ``fs``)."""
    subs = subs_of(root)
    if not 0 <= index < len(subs) or str(subs[index].spec) != SEQUENCE:
        return
    remove_subtree(root, index)
    _valid_active(root)
    uid = str(root.anno.asset.active_sequence_uid)
    if uid and not any(str(s.uid) == uid for s in subs_of(root)):
        stop_sequence(root)
    elif fs is not None:
        refresh_preview(root, fs)


def add_track(root: Any, sequence: int, fs: Any = None) -> int:
    """A new empty track at the end of ``sequence``; TrackIDs are renumbered."""
    index = add_sub(root, new_track(len(_members(subs_of(root), TRACK, sequence))), sequence)
    _renumber_tracks(subs_of(root), sequence)
    _finish(root, fs)
    return index


def remove_track(root: Any, track: int, fs: Any = None) -> None:
    subs = subs_of(root)
    if not 0 <= track < len(subs) or str(subs[track].spec) != TRACK:
        return
    sequence = int(subs[track].parent)
    remove_subtree(root, track)
    _renumber_tracks(subs_of(root), sequence)
    _finish(root, fs)


def _end_time(sub: Any) -> int:
    item = sub.fields.get("EndTime")
    return int(item.int_value) if item is not None else 0


def add_element(root: Any, track: int, kind: int, fs: Any = None) -> int:
    """A new element of ``kind`` at the end of ``track``, starting where the track's last element ends."""
    subs = subs_of(root)
    start = max((_end_time(subs[e]) for e in _members(subs, TRACK_ELEMENT, track)), default=0)
    index = add_sub(root, new_track_element(kind, start), track)
    _finish(root, fs)
    return index


def duplicate_element(root: Any, element: int, fs: Any = None) -> int:
    subs = subs_of(root)
    if not 0 <= element < len(subs) or str(subs[element].spec) != TRACK_ELEMENT:
        return -1
    index = duplicate_subtree(root, element, int(subs[element].parent))
    _finish(root, fs)
    return index


def remove_element(root: Any, element: int, fs: Any = None) -> None:
    subs = subs_of(root)
    if not 0 <= element < len(subs) or str(subs[element].spec) != TRACK_ELEMENT:
        return
    remove_subtree(root, element)
    _finish(root, fs)
