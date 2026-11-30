from __future__ import annotations

from anno117_tools.core.feedback.actor_timeline import ActorTimeline
from anno117_tools.core.feedback.lane_layout import DEFAULT_COLOR, kind_color, lane_blocks, round_ticks
from anno117_tools.core.feedback.segment import Segment
from anno117_tools.core.feedback.sim_result import SimResult

Z = (0.0, 0.0, 0.0)


def _seg(a: float, b: float, key: int, kind: int) -> Segment:
    return Segment(a, b, key, kind, -1, Z, Z, 0.0, 0.0, label=f"s{key}")


def _result() -> SimResult:
    t0 = ActorTimeline(0, 1, 1, "", (_seg(0, 2, 10, 0), _seg(2, 5, 11, 1)), (5.0,))
    t1 = ActorTimeline(1, 1, 2, "", (_seg(0, 4, 20, 7),))
    t2 = ActorTimeline(1, 2, 3, "", (_seg(0, 1, 21, 1),))
    return SimResult((t0, t1, t2), 5.0, (0, 1))


def test_rows_and_frames() -> None:
    blocks = lane_blocks(_result(), -1, 24.0, 1.0)
    assert [b.row for b in blocks] == [0, 0, 1, 2]
    assert blocks[0].frame_start == 1.0 and blocks[0].frame_end == 49.0
    assert blocks[1].label == "s11" and blocks[3].actor == 2


def test_filter_renumbers_rows() -> None:
    blocks = lane_blocks(_result(), 1, 10.0, 0.0)
    assert [(b.row, b.config_key) for b in blocks] == [(0, 1), (1, 1)]
    assert lane_blocks(_result(), 9, 10.0, 0.0) == ()


def test_ticks() -> None:
    assert round_ticks(_result(), 0, 10.0, 1.0) == (1.0, 21.0, 51.0)
    assert round_ticks(_result(), 5) == ()


def test_color_default() -> None:
    assert kind_color(999) == DEFAULT_COLOR
    assert kind_color(0) != DEFAULT_COLOR
