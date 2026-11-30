"""``fc.sequence_not_on_unit``: a feedback step plays a sequence id that none of the config's units has."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from ...core.domain.data_path import DataPath
from ...core.feedback.step import Step
from ...core.feedback.unit_sequences import UnitSequences
from ...core.game_data.sequence_catalog import NO_SEQUENCE
from ...core.validation.issue import Issue, Severity
from ..feedback.feedback_model import read_configs
from ..feedback.feedback_nodes import find_feedback_group
from ..feedback.feedback_services import unit_resolver
from ..services.project_service import ProjectService

if TYPE_CHECKING:
    from bpy.types import Object

log = logging.getLogger(__name__)

# step kind -> field holding the sequence id(s): Walk, Idle, FollowSpline, Turn, RandomWalk, TimedSequence
SEQUENCE_FIELDS: dict[int, str] = {
    0: "WalkSequence",
    1: "m_IdleSequenceID",
    4: "WalkSequence",
    10: "TurnSequence",
    11: "WalkSequence",
    12: "m_SequenceIds",
}


def _walk_steps(steps: Iterable[Step]) -> Iterable[Step]:
    for step in steps:
        yield step
        for arm in step.arms:
            yield from _walk_steps(arm.steps)


def _ids(step: Step) -> tuple[int, ...]:
    value = step.fields.get(SEQUENCE_FIELDS.get(step.kind, ""))
    if isinstance(value, int) and not isinstance(value, bool):
        return (value,)
    if isinstance(value, (tuple, list)):
        return tuple(v for v in value if isinstance(v, int))
    return ()


def check_feedback_sequences(root: Object, objects: list[Object], ctx: Any) -> Iterable[Issue]:
    """Warn per step sequence id that no unit of the config has; silent without game folder or unit data."""
    if not isinstance(ctx, ProjectService) or ctx.game_dir is None:
        return
    group = find_feedback_group(root)
    if group is None:
        return
    resolver = unit_resolver(ctx.context)
    if resolver is None:
        return
    fs = ctx.file_system()
    cache: dict[str, UnitSequences | None] = {}

    def sequences(cfg: str) -> UnitSequences | None:
        if cfg not in cache:
            try:
                cache[cfg] = UnitSequences.parse(fs.read(DataPath.of(cfg)), cfg)
            except Exception:
                log.exception("unit cfg %s cannot be read", cfg)
                cache[cfg] = None
        return cache[cfg]

    uid = str(group.anno.element.uid) or None
    for config in read_configs(group):
        loaded = [
            s
            for guid, _variation in config.guids
            for cfg in resolver.unit_cfgs(guid)
            if (s := sequences(cfg)) is not None
        ]
        if not loaded:
            continue
        have = {i for s in loaded for i in s.ids()}
        for loop in config.loops:
            for step in _walk_steps(loop.steps):
                for sequence_id in _ids(step):
                    if sequence_id != NO_SEQUENCE and sequence_id not in have:
                        yield Issue(
                            Severity.WARNING,
                            "fc.sequence_not_on_unit",
                            f"Sequence {sequence_id} is not a sequence of the config's unit(s).",
                            element_uid=uid,
                        )
