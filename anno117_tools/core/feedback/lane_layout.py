"""Pure layout of the Timeline feedback lanes: blocks per actor row, step-boundary ticks and colours (16 §8.4)."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from .lane_block import LaneBlock
from .sim_result import SimResult
from .step import (
    BARRIER,
    BRANCH,
    FADE,
    FOLLOW_SPLINE,
    IDLE,
    RANDOM_SCALE,
    RANDOM_WALK,
    TIMED_SEQUENCE,
    TURN,
    WAIT,
    WALK,
)

Color = tuple[float, float, float, float]

KIND_COLORS: Mapping[int, Color] = MappingProxyType(
    {
        WALK: (0.30, 0.60, 0.95, 0.85),
        IDLE: (0.45, 0.45, 0.50, 0.85),
        WAIT: (0.55, 0.50, 0.40, 0.85),
        BRANCH: (0.70, 0.45, 0.85, 0.85),
        FOLLOW_SPLINE: (0.25, 0.75, 0.80, 0.85),
        FADE: (0.85, 0.80, 0.35, 0.85),
        BARRIER: (0.90, 0.35, 0.30, 0.85),
        RANDOM_SCALE: (0.90, 0.60, 0.25, 0.85),
        TURN: (0.40, 0.80, 0.45, 0.85),
        RANDOM_WALK: (0.35, 0.55, 0.85, 0.85),
        TIMED_SEQUENCE: (0.80, 0.50, 0.60, 0.85),
    }
)
DEFAULT_COLOR: Color = (0.60, 0.60, 0.60, 0.85)
TICK_COLOR: Color = (1.0, 1.0, 1.0, 0.25)
ROUND_COLOR: Color = (1.0, 0.8, 0.2, 0.6)


def kind_color(step_kind: int) -> Color:
    return KIND_COLORS.get(step_kind, DEFAULT_COLOR)


def lane_blocks(result: SimResult, config_filter: int, fps: float, first_frame: float) -> tuple[LaneBlock, ...]:
    """One row per actor timeline (``config_filter`` -1 = all configs), one block per segment."""
    blocks: list[LaneBlock] = []
    row = 0
    for timeline in result.timelines:
        if config_filter >= 0 and timeline.config_key != config_filter:
            continue
        for seg in timeline.segments:
            blocks.append(
                LaneBlock(
                    row,
                    first_frame + seg.start * fps,
                    first_frame + seg.end * fps,
                    seg.step_kind,
                    seg.step_key,
                    timeline.config_key,
                    timeline.actor,
                    seg.label,
                )
            )
        row += 1
    return tuple(blocks)


def round_ticks(result: SimResult, active_config: int, fps: float = 1.0, first_frame: float = 0.0) -> tuple[float, ...]:
    """Sorted frames of the step boundaries and round ends of ``active_config`` (``fps``/``first_frame`` convert)."""
    frames: set[float] = set()
    for timeline in result.timelines:
        if timeline.config_key != active_config:
            continue
        for seg in timeline.segments:
            frames.add(first_frame + seg.start * fps)
            frames.add(first_frame + seg.end * fps)
        frames.update(first_frame + t * fps for t in timeline.round_ends)
    return tuple(sorted(frames))
