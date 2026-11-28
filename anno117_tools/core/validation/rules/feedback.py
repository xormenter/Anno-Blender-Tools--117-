"""Feedback (``.fc``) rules: dummy names and ids, dummy group naming, empty configs, redundant walks."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from ...domain.element import Element
from ..issue import Issue, Severity
from ..validation_target import ValidationTarget
from ._walk import find_by_spec

WALK_TYPE = 0
FIX_AUTO_NUMBER = "fc.auto_number"


def _text(element: Element, key: str) -> str:
    value = element.value(key)
    return value if isinstance(value, str) else ""


def _int(element: Element, key: str) -> int | None:
    value = element.value(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _step_lists(root: Element) -> Iterable[tuple[Element, ...]]:
    """Every ``Elements`` list of steps (loops, branch pairs) in the subtree."""
    for owner in find_by_spec(root, "FC_ElementContainer", "FC_BranchPair"):
        yield owner.items("Elements")


class FeedbackRule:
    """All ``fc.*`` rules that only need the feedback document."""

    code_prefix = "fc"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield the issues of the feedback document (nothing when the asset has none)."""
        feedback = target.asset.feedback
        if feedback is None:
            return
        root = feedback.root
        path = str(target.asset.data_path)
        dummies = list(find_by_spec(root, "FC_Dummy"))
        yield from self._duplicate_names(dummies, path)
        yield from self._duplicate_ids(dummies, path)
        yield from self._group_naming(root, path)
        yield from self._empty_configs(root, path)
        yield from self._walk_same_target(root, path)

    def _duplicate_names(self, dummies: list[Element], path: str) -> Iterable[Issue]:
        seen: set[str] = set()
        for dummy in dummies:
            name = _text(dummy, "Name")
            if not name:
                continue
            if name in seen:
                yield Issue(
                    Severity.ERROR,
                    "fc.duplicate_dummy_name",
                    f"Dummy name {name!r} is used more than once.",
                    element_uid=dummy.uid,
                    path=path,
                    fix_id=FIX_AUTO_NUMBER,
                )
            seen.add(name)

    def _duplicate_ids(self, dummies: list[Element], path: str) -> Iterable[Issue]:
        seen: set[int] = set()
        for dummy in dummies:
            number = _int(dummy, "Id")
            if number is None:
                continue
            if number in seen:
                yield Issue(
                    Severity.ERROR,
                    "fc.duplicate_dummy_id",
                    f"Dummy id {number} is used more than once.",
                    element_uid=dummy.uid,
                    path=path,
                )
            seen.add(number)

    def _group_naming(self, root: Element, path: str) -> Iterable[Issue]:
        used: set[str] = set()
        for config in find_by_spec(root, "FC_FeedbackConfig"):
            used.add(_text(config, "MultiplyActorByDummyCount"))
        for state in find_by_spec(root, "FC_DefaultState"):
            used.add(_text(state, "StartDummyGroup"))
        used.discard("")
        for group in find_by_spec(root, "FC_DummyGroup"):
            name = _text(group, "Name")
            if name not in used:
                continue
            names = [_text(d, "Name") for d in group.items("Dummies")]
            expected = [f"{name}_{i}" for i in range(len(names))]
            if Counter(names) != Counter(expected):
                yield Issue(
                    Severity.ERROR,
                    "fc.group_naming",
                    f"Dummy group {name!r} is used for actor multiplication or start positions, so its dummies "
                    f"must be named {name}_0 ... {name}_{max(len(names) - 1, 0)} without gaps.",
                    element_uid=group.uid,
                    path=path,
                )

    def _empty_configs(self, root: Element, path: str) -> Iterable[Issue]:
        for config in find_by_spec(root, "FC_FeedbackConfig"):
            if next(find_by_spec(config, "FC_Step"), None) is None:
                yield Issue(
                    Severity.WARNING,
                    "fc.empty_config",
                    "A feedback config has no steps.",
                    element_uid=config.uid,
                    path=path,
                )

    def _walk_same_target(self, root: Element, path: str) -> Iterable[Issue]:
        for steps in _step_lists(root):
            previous: str | None = None
            for step in steps:
                if _int(step, "elementType") != WALK_TYPE:
                    previous = None
                    continue
                target_name = _text(step, "TargetDummy")
                if not target_name:
                    continue
                if target_name == previous or target_name == _text(step, "StartDummy"):
                    yield Issue(
                        Severity.INFO,
                        "fc.walk_same_target",
                        f"A walk step goes to {target_name!r}, where the actor already is.",
                        element_uid=step.uid,
                        path=path,
                    )
                previous = target_name


RULES: tuple[FeedbackRule, ...] = (FeedbackRule(),)
