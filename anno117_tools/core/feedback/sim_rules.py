"""Every guessed or tunable rule of the feedback simulation, as small pure functions (design doc 16 §2).

Each rule that is not settled by the game data is marked ``# (guess)`` so a game test can correct it in one place.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from .clip_info import ClipInfo

DEFAULT_WALK_SPEED = 1.4  # units/s when the clip walks in place or is unknown  (guess)
DEFAULT_TURN_SPEED = 180.0  # deg/s when the asset gives no rotation speed  (guess)
DEFAULT_PLAY_COUNT = 1  # play count when Min/MaxPlayCount are both 0  (guess)
MAX_ROUNDS = 1000  # safety cap on rounds per actor
BARRIER_SEQUENCE = -1  # barrier waits keep the last clip


def walk_speed(clip: ClipInfo | None, speed_factor: float) -> float:
    """Units/s: clip root speed (else the default) times the step's speed factor (<= 0 means 1)."""
    base = clip.root_speed if clip is not None and clip.root_speed > 0 else DEFAULT_WALK_SPEED  # (guess)
    return base * (speed_factor if speed_factor > 0 else 1.0)


def turn_duration(angle: float, deg_per_s: float) -> float:
    """Seconds to turn ``angle`` radians at ``deg_per_s`` (<= 0 falls back to the default)."""
    speed = deg_per_s if deg_per_s > 0 else DEFAULT_TURN_SPEED  # (guess)
    return abs(math.degrees(angle)) / speed


def wrap_angle(angle: float) -> float:
    """Wrap to [-pi, pi]."""
    return (angle + math.pi) % (2 * math.pi) - math.pi


def play_duration(
    min_time_ms: float,
    max_time_ms: float,
    min_count: int,
    max_count: int,
    clip_len: float,
    rng: random.Random,
) -> float:
    """Seconds an Idle/TimedSequence plays. Max time > 0: uniform in [min, max] ms. Else count * clip length with a
    count in [min, max count] (max 0 -> min count; both 0 -> 1)."""
    if max_time_ms > 0:  # (guess)
        lo, hi = sorted((max(min_time_ms, 0.0), max_time_ms))
        return rng.uniform(lo, hi) / 1000.0
    lo_c = max(min_count, 0)
    hi_c = max(max_count, lo_c)
    count = rng.randint(lo_c, hi_c) if hi_c > 0 else DEFAULT_PLAY_COUNT  # (guess)
    return count * max(clip_len, 0.0)


def wait_duration(min_ms: float, max_ms: float, rng: random.Random) -> float:
    """Seconds of a Wait: uniform in [min, max] ms."""
    lo, hi = sorted((max(min_ms, 0.0), max(max_ms, 0.0)))
    return rng.uniform(lo, hi) / 1000.0


def branch_pick(thresholds: Sequence[int], rng: random.Random) -> int:
    """Arm index for cumulative percent ``thresholds``. Non-monotonic lists are made monotonic (running max) and the
    roll is scaled to the final value, so lists not ending at 100 still work. -1 when there are no arms."""
    if not thresholds:
        return -1
    cumulative: list[float] = []
    top = 0.0
    for value in thresholds:
        top = max(top, float(value))
        cumulative.append(top)
    if top <= 0:
        cumulative = [float(i + 1) for i in range(len(thresholds))]  # (guess) equal split
        top = cumulative[-1]
    roll = rng.random() * top
    for index, limit in enumerate(cumulative):
        if roll < limit:
            return index
    return len(cumulative) - 1


def loop_plan(loop_count: int, loop_keys: Sequence[tuple[int, int]], choice: int | None) -> tuple[int | None, int]:
    """``(intro, repeated)`` loop indices. A chosen loop repeats on its own. Otherwise, with two or more loops, loop 0
    plays once as the intro (it typically fades the unit in) and loop 1 repeats; the last of three loops (the outro)
    is never reached in the preview."""
    if loop_count <= 0:
        return None, 0
    if choice is not None:
        return None, min(max(choice, 0), loop_count - 1)
    if loop_count >= 2:
        return 0, 1  # (guess) intro / main / outro, FeedbackLoops keys don't select it
    return None, min(max(default_loop_index(loop_keys), 0), loop_count - 1)


def default_loop_index(loop_keys: Sequence[tuple[int, int]]) -> int:
    """The loop of key 0, else of the first key, else 0."""
    for key, value in loop_keys:
        if key == 0:
            return value  # (guess)
    return loop_keys[0][1] if loop_keys else 0
