from __future__ import annotations

import math
import random

from anno117_tools.core.feedback import sim_rules
from anno117_tools.core.feedback.clip_info import ClipInfo


def test_walk_speed() -> None:
    assert sim_rules.walk_speed(None, 1.0) == sim_rules.DEFAULT_WALK_SPEED
    assert sim_rules.walk_speed(ClipInfo("c", 1.0, 2.0), 1.5) == 3.0
    assert sim_rules.walk_speed(ClipInfo("c", 1.0, 0.0), 0.0) == sim_rules.DEFAULT_WALK_SPEED


def test_play_duration_time_and_count() -> None:
    rng = random.Random(1)
    assert 1.0 <= sim_rules.play_duration(1000, 2000, 0, 0, 5.0, rng) <= 2.0
    assert sim_rules.play_duration(0, 0, 3, 0, 2.0, rng) == 6.0  # max count 0 -> min count
    assert sim_rules.play_duration(0, 0, 0, 0, 2.0, rng) == 2.0  # one play


def test_branch_pick_cumulative() -> None:
    rng = random.Random(0)
    picks = [sim_rules.branch_pick([30, 100], rng) for _ in range(2000)]
    assert 0.2 < picks.count(0) / 2000 < 0.4
    assert sim_rules.branch_pick([], rng) == -1


def test_branch_pick_normalises() -> None:
    rng = random.Random(0)
    assert {sim_rules.branch_pick([50, 20, 10], rng) for _ in range(200)} == {0}
    assert {sim_rules.branch_pick([25, 50], rng) for _ in range(200)} == {0, 1}
    assert {sim_rules.branch_pick([0, 0], rng) for _ in range(200)} == {0, 1}


def test_default_loop_index() -> None:
    assert sim_rules.default_loop_index(((1, 2), (0, 1))) == 1
    assert sim_rules.default_loop_index(((5, 2),)) == 2
    assert sim_rules.default_loop_index(()) == 0


def test_turn_duration() -> None:
    assert abs(sim_rules.turn_duration(math.pi, 180.0) - 1.0) < 1e-9
    assert sim_rules.turn_duration(math.pi, 0.0) > 0
