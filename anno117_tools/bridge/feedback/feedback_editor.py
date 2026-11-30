"""Edit the configs, loops and steps of a FEEDBACK_GROUP in place (16 §5, §8.3).

The group's ``sub_elements`` are flat and depth first (FeedbackDefinition > FeedbackConfig > SequenceDefinition >
Loop > ElementContainer > Step; a Branch step holds BranchItem arms, each with a BranchPair holding its steps).
Same pattern as ``bridge/animation/sequence_editor.py``; every function returns the new or moved sub index.
Branch percentages are stored cumulatively (``50, 100`` is a 50/50 split); the UI edits them per arm.
"""

from __future__ import annotations

import logging
from typing import Any

from ...core.feedback import feedback_templates as tpl
from ...core.schema.field_spec import FieldKind
from ..mapping.condition_state import FieldEditGuard
from ..mapping.sub_tree import (
    add_sub,
    add_sub_at,
    descendants,
    duplicate_subtree,
    move_subtree,
    remove_subtree,
    subs_of,
)
from ..properties.field_access import set_scalar

log = logging.getLogger(__name__)

PERCENT_KEY = "pair1"
_FULL = 100


def _children(subs: Any, parent: int, spec: str) -> list[int]:
    return [i for i, s in enumerate(subs) if int(s.parent) == parent and str(s.spec) == spec]


def _is(subs: Any, index: int, *specs: str) -> bool:
    return 0 <= index < len(subs) and str(subs[index].spec) in specs


def _definition(group: Any) -> int:
    """Index of the FeedbackDefinition, created when the group has none."""
    subs = subs_of(group)
    found = _children(subs, -1, tpl.DEFINITION)
    return found[0] if found else add_sub(group, tpl.new_feedback_definition(), -1)


def _add_loop_body(group: Any, loop: int) -> None:
    add_sub(group, tpl.new_default_state(), loop)
    add_sub(group, tpl.new_container(), loop)


def _add_loop(group: Any, definition: int, number: int) -> int:
    loop = add_sub(group, tpl.new_loop(number), definition)
    _add_loop_body(group, loop)
    return loop


# -- configs -------------------------------------------------------------------------------------------------------


def add_config(group: Any) -> int:
    """A new config (empty GUID list, one empty Loop0) at the end; returns its index."""
    config = add_sub(group, tpl.new_config(), _definition(group))
    add_sub(group, tpl.new_asset_variation_list(), config)
    definition = add_sub(group, tpl.new_sequence_definition(), config)
    _add_loop(group, definition, 0)
    return config


def duplicate_config(group: Any, index: int) -> int:
    """Deep copy of config ``index`` right after it; -1 when ``index`` is no config."""
    subs = subs_of(group)
    if not _is(subs, index, tpl.CONFIG):
        return -1
    return duplicate_subtree(group, index, int(subs[index].parent))


def remove_config(group: Any, index: int) -> None:
    if _is(subs_of(group), index, tpl.CONFIG):
        remove_subtree(group, index)


def move_config(group: Any, index: int, delta: int) -> int:
    """Swap config ``index`` with the one ``delta`` places away (clamped); returns its new index."""
    return _move_sibling(group, index, delta, tpl.CONFIG)


# -- loops ---------------------------------------------------------------------------------------------------------


def add_loop(group: Any, config: int) -> int:
    """A new empty loop with the lowest free number (Loop0..Loop2) in ``config``; -1 when there is none."""
    subs = subs_of(group)
    if not _is(subs, config, tpl.CONFIG):
        return -1
    found = _children(subs, config, tpl.SEQUENCE_DEFINITION)
    definition = found[0] if found else add_sub(group, tpl.new_sequence_definition(), config)
    used = {str(subs[i].list_key) for i in _children(subs, definition, tpl.LOOP)}
    for number in range(tpl.MAX_LOOPS):
        if f"Loop{number}" not in used:
            return _add_loop(group, definition, number)
    return -1


def remove_loop(group: Any, loop: int) -> None:
    """Remove ``loop`` with its steps; the other loops keep their numbers (state keys refer to them)."""
    if _is(subs_of(group), loop, tpl.LOOP):
        remove_subtree(group, loop)


# -- steps ---------------------------------------------------------------------------------------------------------


def _add_arm(group: Any, branch: int, percent: int) -> int:
    arm = add_sub(group, tpl.new_branch_item(percent), branch)
    add_sub(group, tpl.new_branch_pair(), arm)
    return arm


def add_step(group: Any, after: int | None, kind: int, *, container: int | None = None) -> int:
    """A new step of ``kind`` after ``after`` at the same depth, or appended to ``container``; -1 on bad input.

    ``after`` may be a step, or a branch arm (the step becomes the first one of the arm).
    """
    subs = subs_of(group)
    if kind not in tpl.STEP_KINDS:
        return -1
    new = tpl.new_step(kind)
    if after is not None and _is(subs, after, tpl.STEP):
        index = add_sub_at(group, new, int(subs[after].parent), max(descendants(subs, after)) + 1)
    elif after is not None and _is(subs, after, tpl.BRANCH_ITEM):
        pairs = _children(subs, after, tpl.BRANCH_PAIR)
        if not pairs:
            return -1
        index = add_sub_at(group, new, pairs[0], pairs[0] + 1)
    elif container is not None and _is(subs, container, tpl.CONTAINER, tpl.BRANCH_PAIR):
        index = add_sub(group, new, container)
    else:
        return -1
    if kind == tpl.BRANCH:
        _add_arm(group, index, 50)
        _add_arm(group, index, _FULL)
    return index


def duplicate_step(group: Any, index: int) -> int:
    """Deep copy of a step (or branch arm) right after it; returns the copy's index, -1 on bad input."""
    subs = subs_of(group)
    if not _is(subs, index, tpl.STEP, tpl.BRANCH_ITEM):
        return -1
    parent = int(subs[index].parent)
    diffs = _arm_diffs(subs, parent) if str(subs[index].spec) == tpl.BRANCH_ITEM else None
    new = duplicate_subtree(group, index, parent)
    if diffs is not None:
        arm = _arms(subs_of(group), parent).index(new)
        _write_arms(group, parent, [*diffs[:arm], diffs[arm - 1], *diffs[arm:]])
    return new


def remove_step(group: Any, index: int) -> None:
    """Remove a step (or branch arm) with everything below it."""
    subs = subs_of(group)
    if not _is(subs, index, tpl.STEP, tpl.BRANCH_ITEM):
        return
    parent = int(subs[index].parent)
    if str(subs[index].spec) == tpl.BRANCH_ITEM:
        diffs = _arm_diffs(subs, parent)
        del diffs[_arms(subs, parent).index(index)]
        remove_subtree(group, index)
        _write_arms(group, parent, diffs)
    else:
        remove_subtree(group, index)


def move_step(group: Any, index: int, delta: int) -> int:
    """Swap a step (or arm) with its sibling ``delta`` places away (clamped), carrying subtrees."""
    subs = subs_of(group)
    if not _is(subs, index, tpl.STEP, tpl.BRANCH_ITEM):
        return -1
    spec = str(subs[index].spec)
    if spec != tpl.BRANCH_ITEM:
        return _move_sibling(group, index, delta, spec)
    parent = int(subs[index].parent)
    diffs = _arm_diffs(subs, parent)
    old = _arms(subs, parent).index(index)
    new = _move_sibling(group, index, delta, spec)
    target = _arms(subs_of(group), parent).index(new)
    diffs.insert(target, diffs.pop(old))
    _write_arms(group, parent, diffs)
    return new


def _move_sibling(group: Any, index: int, delta: int, spec: str) -> int:
    subs = subs_of(group)
    if not _is(subs, index, spec):
        return -1
    siblings = _children(subs, int(subs[index].parent), spec)
    here = siblings.index(index)
    there = max(0, min(len(siblings) - 1, here + delta))
    if there == here:
        return index
    other = siblings[there]
    target = other if there < here else max(descendants(subs, other)) + 1
    return move_subtree(group, index, target)


# -- branch arms ---------------------------------------------------------------------------------------------------


def _arms(subs: Any, branch: int) -> list[int]:
    return _children(subs, branch, tpl.BRANCH_ITEM)


def _cumulative(subs: Any, arms: list[int]) -> list[int]:
    return [int(item.int_value) if (item := subs[a].fields.get(PERCENT_KEY)) is not None else 0 for a in arms]


def _arm_diffs(subs: Any, branch: int) -> list[int]:
    """Per-arm percentages of the cumulative values stored in the arms of ``branch``."""
    cumulative = _cumulative(subs, _arms(subs, branch))
    return [max(0, c - p) for c, p in zip(cumulative, [0, *cumulative], strict=False)]


def _store_cumulative(group: Any, arms: list[int], values: list[int]) -> None:
    subs = subs_of(group)
    with FieldEditGuard():
        for arm, value in zip(arms, values, strict=True):
            set_scalar(subs[arm].fields, PERCENT_KEY, FieldKind.INT, value)


def _write_arms(group: Any, branch: int, diffs: list[int]) -> None:
    """Store ``diffs`` (per-arm shares, scaled to 100 in total) as the cumulative values of the arms."""
    arms = _arms(subs_of(group), branch)
    if not arms:
        return
    if len(diffs) != len(arms):
        diffs = [1] * len(arms)
    total = sum(diffs)
    if total <= 0:
        diffs, total = [1] * len(arms), len(arms)
    running = 0
    values: list[int] = []
    for diff in diffs:
        running += diff
        values.append(round(running * _FULL / total))
    values[-1] = _FULL
    _store_cumulative(group, arms, values)


def add_branch_arm(group: Any, branch: int) -> int:
    """A new arm at the end of ``branch`` taking an equal share; the others are scaled down. -1 on bad input."""
    subs = subs_of(group)
    if not _is(subs, branch, tpl.STEP):
        return -1
    diffs = _arm_diffs(subs, branch)
    arm = _add_arm(group, branch, _FULL)
    share = max(1, _FULL // (len(diffs) + 1)) if diffs else _FULL
    _write_arms(group, branch, [*diffs, share])
    return arm


def set_arm_percent(group: Any, arm: int, percent: int) -> None:
    """Set the share of ``arm`` (0..100); later arms are rescaled to fill the rest (values stay cumulative).

    For the last arm the arm before it gives way instead (the last cumulative value is always 100).
    """
    subs = subs_of(group)
    if not _is(subs, arm, tpl.BRANCH_ITEM):
        return
    branch = int(subs[arm].parent)
    arms = _arms(subs, branch)
    diffs = _arm_diffs(subs, branch)
    at = arms.index(arm)
    percent = max(0, min(_FULL, int(percent)))
    if at == len(arms) - 1:
        if at == 0:
            return
        diffs[at] = percent
        diffs[at - 1] = max(0, _FULL - sum(diffs[: at - 1]) - percent)
        _write_exact(group, arms, diffs)
        return
    head = diffs[:at]
    percent = min(percent, _FULL - sum(head))
    rest = _FULL - sum(head) - percent
    tail = diffs[at + 1 :]
    tail_sum = sum(tail)
    scaled = [round(rest * d / tail_sum) for d in tail] if tail_sum > 0 else [rest // len(tail)] * len(tail)
    _write_exact(group, arms, [*head, percent, *scaled])


def _write_exact(group: Any, arms: list[int], diffs: list[int]) -> None:
    """Cumulative sums of ``diffs`` with the last forced to 100 (absorbs rounding)."""
    values: list[int] = []
    running = 0
    for diff in diffs:
        running += diff
        values.append(min(_FULL, running))
    values[-1] = _FULL
    _store_cumulative(group, arms, values)


def arm_percent(group: Any, arm: int) -> int:
    """The share (0..100) of branch arm ``arm``; 0 when ``arm`` is no arm."""
    subs = subs_of(group)
    if not _is(subs, arm, tpl.BRANCH_ITEM):
        return 0
    branch = int(subs[arm].parent)
    return _arm_diffs(subs, branch)[_arms(subs, branch).index(arm)]
