"""Sequence checks: animation references, duplicate ids, condition bits that nothing sets or uses, clip fit."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from ...domain.element import Element, ElementRef
from ...game_data.condition_catalog import ConditionCatalog
from ...geometry.animation_clip import AnimationClip
from ...geometry.rdm_mesh_reader import read_rdm_animations, read_rdm_meshes
from ...sequences.track_element import ANIMATION, STATE, field_int
from ...vfs.path_resolver import model_path_candidates
from ..issue import Issue, Severity
from ..validation_target import ValidationTarget

_CATALOG = ConditionCatalog.fallback()
_COMMON_MASK = sum(1 << bit for bit, name in _CATALOG.items() if name.startswith("Common"))


def _main(target: ValidationTarget) -> Element | None:
    configs = target.asset.graphics.root.items("Config")
    return configs[0] if configs else None


def _seq_name(sequence: Element) -> str:
    value = sequence.value("SequenceID")
    return f"Sequence {_int(sequence, 'SequenceID')}" if value is not None else "Sequence (no id)"


def _track_elements(sequence: Element) -> Iterable[Element]:
    for track in sequence.items("Track"):
        yield from track.items("TrackElement")


def _int(element: Element, key: str, default: int = 0) -> int:
    value = element.value(key)
    return field_int({key: value}, key, default)


def _resolve_model(models: tuple[Element, ...], ref: object) -> Element | None:
    if not isinstance(ref, ElementRef):
        return None
    if ref.target_uid is not None:
        return next((m for m in models if m.uid == ref.target_uid and m.spec == "MODEL"), None)
    index = ref.unresolved_index
    if index is not None and 0 <= index < len(models) and models[index].spec == "MODEL":
        return models[index]
    return None


class BadAnimationRefRule:
    """``seq.bad_animation_ref``: an animation element names a missing model or animation."""

    code_prefix = "seq"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield one error per animation element that points nowhere."""
        main = _main(target)
        if main is None:
            return
        path = str(target.asset.data_path)
        models = main.items("Models")
        for sequence in main.items("Sequences"):
            for element in _track_elements(sequence):
                if _int(element, "Type", -1) != ANIMATION:
                    continue
                model = _resolve_model(models, element.value("ModelID"))
                where = f"{_seq_name(sequence)}, {_int(element, 'StartTime')}-{_int(element, 'EndTime')} ms"
                if model is None:
                    message = f"{where}: the animation's model does not exist."
                else:
                    animation = _int(element, "AnimationID", -1)
                    if 0 <= animation < len(model.items("Animations")):
                        continue
                    message = f"{where}: animation {animation} does not exist on the model."
                yield Issue(Severity.ERROR, "seq.bad_animation_ref", message, element_uid=element.uid, path=path)


class DuplicateSequenceIdRule:
    """``seq.duplicate_id``: two sequences of one asset share a SequenceID."""

    code_prefix = "seq"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield one warning per repeated SequenceID."""
        main = _main(target)
        if main is None:
            return
        path = str(target.asset.data_path)
        seen: set[int] = set()
        for sequence in main.items("Sequences"):
            if sequence.value("SequenceID") is None:
                continue
            value = _int(sequence, "SequenceID")
            if value in seen:
                yield Issue(
                    Severity.WARNING,
                    "seq.duplicate_id",
                    f"SequenceID {value} is used by more than one sequence.",
                    element_uid=sequence.uid,
                    path=path,
                )
            seen.add(value)


def _bits_set(main: Element) -> int:
    mask = 0
    for sequence in main.items("Sequences"):
        for element in _track_elements(sequence):
            if _int(element, "Type", -1) == STATE:
                mask |= _int(element, "Condition") & 0xFFFFFFFF
    return mask


def _transformers(main: Element) -> Iterable[Element]:
    pending = [main]
    while pending:
        current = pending.pop()
        yield from current.items("Transformer")
        for child_list in current.lists:
            pending.extend(child_list.items)


def _names(mask: int) -> str:
    return ", ".join(name for _bit, name in _CATALOG.bits(mask))


class CondNeverSetRule:
    """``cond.never_set``: a transformer waits for a Common bit that no sequence sets."""

    code_prefix = "cond"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield one warning per transformer using Common bits no sequence sets."""
        main = _main(target)
        if main is None:
            return
        set_mask = _bits_set(main)
        if not set_mask:
            return
        path = str(target.asset.data_path)
        for transformer in _transformers(main):
            missing = _int(transformer, "Conditions") & 0xFFFFFFFF & _COMMON_MASK & ~set_mask
            if missing:
                yield Issue(
                    Severity.WARNING,
                    "cond.never_set",
                    f"Transformer uses {_names(missing)}, which no sequence sets.",
                    element_uid=transformer.uid,
                    path=path,
                )


class CondSetUnusedRule:
    """``cond.set_unused``: a sequence sets a bit that no transformer uses."""

    code_prefix = "cond"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield one info per state element whose bits no transformer uses."""
        main = _main(target)
        if main is None:
            return
        used = 0
        for transformer in _transformers(main):
            used |= _int(transformer, "Conditions") & 0xFFFFFFFF
        path = str(target.asset.data_path)
        for sequence in main.items("Sequences"):
            for element in _track_elements(sequence):
                if _int(element, "Type", -1) != STATE:
                    continue
                unused = _int(element, "Condition") & 0xFFFFFFFF & ~used
                if unused:
                    yield Issue(
                        Severity.INFO,
                        "cond.set_unused",
                        f"{_seq_name(sequence)} sets {_names(unused)}, which no transformer uses.",
                        element_uid=element.uid,
                        path=path,
                    )


def _read(target: ValidationTarget, text: str) -> bytes | None:
    """The bytes of the game or mod file ``text`` names (unpacked folders only), None when it is not there."""
    for candidate in model_path_candidates(text):
        for root in (target.mod_root, target.game_dir):
            if root is None:
                continue
            path = Path(root) / candidate.text
            try:
                if path.is_file():
                    return path.read_bytes()
            except OSError:
                continue
    return None


def _clip_of(
    target: ValidationTarget, animation: Element, cache: dict[str, AnimationClip | None]
) -> AnimationClip | None:
    name = animation.value("FileName")
    if not isinstance(name, str) or not name:
        return None
    if name not in cache:
        data = _read(target, name)
        clips = read_rdm_animations(data) if data is not None else []
        cache[name] = clips[0] if clips else None
    return cache[name]


def _rig_joints(target: ValidationTarget, model: Element) -> frozenset[str] | None:
    name = model.value("FileName")
    data = _read(target, name) if isinstance(name, str) and name else None
    if data is None:
        return None
    skeletons = read_rdm_meshes(data).skeletons
    if not skeletons:
        return None
    return frozenset(j.name.decode("latin-1") for skeleton in skeletons for j in skeleton.joints)


class JointMismatchRule:
    """``anim.joint_mismatch``: an animation file names joints the model's skeleton does not have."""

    code_prefix = "anim"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield one warning per animation whose joints are not all in the model's rig (skipped without files)."""
        main = _main(target)
        if main is None:
            return
        path = str(target.asset.data_path)
        cache: dict[str, AnimationClip | None] = {}
        for model in main.items("Models"):
            animations = model.items("Animations")
            rig = _rig_joints(target, model) if animations else None
            if rig is None:
                continue
            for position, animation in enumerate(animations):
                clip = _clip_of(target, animation, cache)
                missing = sorted(clip.joints - rig) if clip is not None else []
                if missing:
                    shown = ", ".join(missing[:3]) + (f" and {len(missing) - 3} more" if len(missing) > 3 else "")
                    yield Issue(
                        Severity.WARNING,
                        "anim.joint_mismatch",
                        f"Animation {position} names {len(missing)} joint(s) the model's skeleton lacks: {shown}.",
                        element_uid=animation.uid,
                        path=path,
                    )


_LENGTH_TOLERANCE_MS = 50.0


class ElementVsClipRule:
    """``seq.element_vs_clip``: an animation element's span is not the clip's length (nor a whole multiple of it)."""

    code_prefix = "seq"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield one info per animation element whose span and clip length disagree."""
        main = _main(target)
        if main is None:
            return
        path = str(target.asset.data_path)
        models = main.items("Models")
        cache: dict[str, AnimationClip | None] = {}
        for sequence in main.items("Sequences"):
            for element in _track_elements(sequence):
                if _int(element, "Type", -1) != ANIMATION:
                    continue
                model = _resolve_model(models, element.value("ModelID"))
                animations = model.items("Animations") if model is not None else ()
                position = _int(element, "AnimationID", -1)
                if not 0 <= position < len(animations):
                    continue  # seq.bad_animation_ref reports it
                clip = _clip_of(target, animations[position], cache)
                if clip is None or clip.duration <= 0:
                    continue
                span = float(_int(element, "EndTime") - _int(element, "StartTime"))
                length = clip.duration * 1000.0
                repeats = round(span / length)
                if repeats >= 1 and abs(span - repeats * length) <= _LENGTH_TOLERANCE_MS:
                    continue
                yield Issue(
                    Severity.INFO,
                    "seq.element_vs_clip",
                    f"{_seq_name(sequence)}: the animation element lasts {span:.0f} ms, its clip {length:.0f} ms.",
                    element_uid=element.uid,
                    path=path,
                )


RULES: tuple[
    BadAnimationRefRule
    | DuplicateSequenceIdRule
    | CondNeverSetRule
    | CondSetUnusedRule
    | JointMismatchRule
    | ElementVsClipRule,
    ...,
] = (
    BadAnimationRefRule(),
    DuplicateSequenceIdRule(),
    CondNeverSetRule(),
    CondSetUnusedRule(),
    JointMismatchRule(),
    ElementVsClipRule(),
)
