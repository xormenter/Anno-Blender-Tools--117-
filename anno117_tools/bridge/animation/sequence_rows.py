"""The asset's SEQUENCE sub-elements and a model's ANIMATION configs, read from the Blender-side property data."""

from __future__ import annotations

from typing import Any

from ...core.schema.field_spec import FieldKind
from ...core.sequences.sequence import Sequence
from ...core.sequences.track_element import TrackElement, field_int
from ..properties.field_access import find_field, get_scalar

SEQUENCE = "SEQUENCE"
TRACK = "SEQUENCE_Track"
TRACK_ELEMENT = "SEQUENCE_Track_TrackElement"
ANIMATION = "ANIMATION"
ANIMATIONS_LIST = "Animations"
TARGET_KEYS = ("ModelID", "ParticleID")


def _fields(sub: Any) -> dict[str, object]:
    found: dict[str, object] = {}
    for item in sub.fields:
        if FieldKind(item.kind) in (FieldKind.INT, FieldKind.BOOL, FieldKind.FLOAT, FieldKind.STRING):
            found[str(item.name)] = get_scalar(sub.fields, str(item.name))
    return found


def _target(sub: Any) -> str:
    for key in TARGET_KEYS:
        item = find_field(sub.fields, key)
        if item is not None and item.ref_object is not None:
            return str(item.ref_object.name)
    return ""


def _number(value: object, default: float) -> float:
    """A float from a number or numeric text (FLOAT fields may be kept as text)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    try:
        return float(str(value).strip()) if value not in (None, "") else default
    except ValueError:
        return default


def asset_sequences(root: Any) -> tuple[Sequence, ...]:
    """Every SEQUENCE of the asset root, in file order; element targets are object names."""
    subs = list(root.anno.element.sub_elements)
    children: dict[int, list[int]] = {}
    for index, sub in enumerate(subs):
        children.setdefault(int(sub.parent), []).append(index)
    found = []
    for index, sub in enumerate(subs):
        if str(sub.spec) != SEQUENCE:
            continue
        tracks = []
        for track in children.get(index, []):
            if str(subs[track].spec) != TRACK:
                continue
            elements = [
                TrackElement.of(_fields(subs[e]), _target(subs[e]))
                for e in children.get(track, [])
                if str(subs[e].spec) == TRACK_ELEMENT
            ]
            tracks.append(elements)
        found.append(Sequence.of(str(sub.uid), _fields(sub), tracks))
    return tuple(found)


def sequence_by_uid(root: Any, uid: str) -> Sequence | None:
    return next((s for s in asset_sequences(root) if s.uid == uid), None) if uid else None


def has_clips(model: Any) -> bool:
    """True when ``model`` has an ANIMATION config (``bool(model_clips(model))`` without reading any field)."""
    return any(
        str(sub.spec) == ANIMATION and str(sub.list_key) == ANIMATIONS_LIST and int(sub.parent) == -1
        for sub in model.anno.element.sub_elements
    )


def model_clips(model: Any) -> list[tuple[str, float, int]]:
    """(FileName, Scale, LoopCount) per ANIMATION config of a model object; the position is the AnimationID."""
    clips = []
    for sub in model.anno.element.sub_elements:
        if str(sub.spec) != ANIMATION or str(sub.list_key) != ANIMATIONS_LIST or int(sub.parent) != -1:
            continue
        fields = {"Scale": get_scalar(sub.fields, "Scale"), "LoopCount": get_scalar(sub.fields, "LoopCount")}
        scale = _number(fields["Scale"], 1.0)
        clips.append(
            (
                str(get_scalar(sub.fields, "FileName", "") or ""),
                scale if scale > 0 else 1.0,
                field_int(fields, "LoopCount"),
            )
        )
    return clips


def clip_name(file: str) -> str:
    """``"work_push_loop_02  (lean/work)"``: the file stem, then its folder below ``animations``."""
    parts = [p for p in file.replace("\\", "/").split("/") if p]
    if not parts:
        return "(no file)"
    stem = parts[-1].rsplit(".", 1)[0]
    folders = parts[:-1]
    lowered = [p.lower() for p in folders]
    start = lowered.index("animations") + 1 if "animations" in lowered else max(len(folders) - 2, 0)
    folder = "/".join(folders[start:])
    return f"{stem}  ({folder})" if folder else stem
