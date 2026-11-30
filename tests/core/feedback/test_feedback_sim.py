from __future__ import annotations

import math

from anno117_tools.core.feedback import step as st
from anno117_tools.core.feedback.clip_info import ClipInfo
from anno117_tools.core.feedback.dummy_pose import DummyPose
from anno117_tools.core.feedback.feedback_config import FeedbackConfig
from anno117_tools.core.feedback.feedback_loop import FeedbackLoop
from anno117_tools.core.feedback.feedback_sim import FeedbackSim
from anno117_tools.core.feedback.segment import Vec3
from anno117_tools.core.feedback.sim_result import SimResult
from anno117_tools.core.feedback.sim_world import SimWorld


def dummy(name: str, x: float, z: float, group: str = "g", rot: float = 0.0) -> DummyPose:
    return DummyPose(name, group, (x, 0.0, z), rot)


def make_world(*dummies: DummyPose, splines: dict[str, tuple[Vec3, ...]] | None = None) -> SimWorld:
    """Every clip is 2 s long and walks at 1 unit/s."""
    return SimWorld(
        dummies={d.name: d for d in dummies},
        clip_info=lambda _u, seq: ClipInfo("clip", 2.0, 1.0) if seq >= 0 else None,
        pick_unit=lambda guids, _rng: (guids[0][0], "unit.cfg") if guids else (0, ""),
        spline_points=lambda n: (splines or {}).get(n, ()),
        rotation_speed=lambda _g: (180.0, 90.0),
    )


def config(*steps: st.Step, count: int = 1, group: str = "", start: str = "g", key: int = 7) -> FeedbackConfig:
    loop = FeedbackLoop(start, True, False, tuple(steps))
    return FeedbackConfig(key, ((1, 1),), count, group, 100, ((0, 0),), (loop,))


def walk(target: str, **f: object) -> st.Step:
    return st.Step(st.WALK, {"TargetDummy": target, "WalkSequence": 1, **f})


def wait(ms: int, max_ms: int | None = None) -> st.Step:
    return st.Step(st.WAIT, {"MinTime": ms, "MaxTime": ms if max_ms is None else max_ms})


def sim(cfg: FeedbackConfig, world: SimWorld, window: float | None = 1.0) -> SimResult:
    return FeedbackSim.run([cfg], world, 1, window=window)


W = make_world(dummy("a", 0, 0), dummy("b", 3, 0, rot=math.pi), dummy("c", 0, 4))


def test_walk_straight_line_and_direction() -> None:
    seg = sim(config(walk("b", UseTargetDummyDirection=True)), W).timelines[0].segments
    assert abs(seg[0].end - 3.0) < 1e-9
    assert seg[0].target == (3.0, 0.0, 0.0)
    assert abs(seg[0].yaw_to) < 1e-9  # walking along +x: units face file +x at yaw 0
    assert seg[1].label == "Turn"
    assert abs(abs(seg[1].yaw_to - seg[1].yaw_from) - math.pi) < 1e-9  # to b's RotationY


def test_idle_timed_wait_durations() -> None:
    steps = (
        st.Step(st.IDLE, {"m_IdleSequenceID": 4, "MinPlayCount": 2}),
        st.Step(st.TIMED_SEQUENCE, {"m_SequenceIds": "5,6", "MinPlayTime": 1000, "MaxPlayTime": 1000}),
        wait(500),
    )
    seg = sim(config(*steps), W).timelines[0].segments
    assert (seg[0].end, seg[0].sequence_id) == (4.0, 4)
    assert seg[1].end - seg[1].start == 1.0
    assert seg[1].sequence_id in (5, 6)
    assert seg[2].sequence_id == -1
    assert seg[2].end == 5.5


def test_fade_offset_flips_visibility_after_offset() -> None:
    steps = (st.Step(st.FADE, {"ShowObject": False, "TimeOffset": 500}), wait(1000))
    seg = sim(config(*steps), W).timelines[0].segments
    assert seg[0].visible
    assert seg[0].end == 0.5
    assert not seg[1].visible


def test_branch_inline_uses_cumulative_thresholds() -> None:
    def arm(threshold: int, ms: int) -> st.BranchArm:
        return st.BranchArm(threshold, (wait(ms),))

    cfg = config(st.Step(st.BRANCH, arms=(arm(0, 1000), arm(100, 2000))))
    assert sim(cfg, W).timelines[0].segments[0].end == 2.0  # threshold 0 never wins


def test_barrier_syncs_two_actors() -> None:
    world = make_world(dummy("a", 0, 0), dummy("b", 0, 0), dummy("near", 1, 0), dummy("far", 4, 0))
    # both actors start at dummies a/b and walk to different distances: use one step per distance via 2 configs
    fast = config(walk("near"), st.Step(st.BARRIER, {"BarrierId": 1, "TimeOffset": 500}), wait(1000), count=2)
    slow = config(walk("far"), st.Step(st.BARRIER, {"BarrierId": 1, "TimeOffset": 500}), wait(1000), key=8)
    result = FeedbackSim.run([fast, slow], world, 1, window=1.0)
    by_config: dict[int, list[float]] = {7: [], 8: []}
    for tl in result.timelines:
        barrier = next(s for s in tl.segments if s.label.startswith("Barrier"))
        by_config[tl.config_key].append(barrier.end)
    assert by_config[7] == [1.5, 1.5]  # barriers only sync actors of the same config
    assert by_config[8] == [4.5]


def test_barrier_waits_for_slowest_actor_of_config() -> None:
    # actor n starts at dummy n of the group; actor 1 starts 4 units from the target, actor 0 on it
    world = make_world(dummy("s0", 4, 0, "s"), dummy("s1", 0, 0, "s"), dummy("t", 4, 0))
    cfg = config(
        walk("t", WalkFromCurrentPosition=True),
        st.Step(st.BARRIER, {"BarrierId": 1, "TimeOffset": 0}),
        wait(1000),
        count=2,
        start="s",
    )
    result = sim(cfg, world)
    ends = [next(s for s in tl.segments if s.label.startswith("Barrier")).end for tl in result.timelines]
    assert ends == [4.0, 4.0]


def test_barrier_never_reached_is_released() -> None:
    cfg = config(st.Step(st.BARRIER, {"BarrierId": 1}), wait(1000))
    assert sim(cfg, W).timelines[0].end >= 1.0


def test_follow_spline_backwards_with_pre_walk() -> None:
    pts: tuple[Vec3, ...] = ((0.0, 0.0, 10.0), (0.0, 0.0, 12.0), (0.0, 0.0, 14.0))
    world = make_world(dummy("a", 0, 0), splines={"s": pts})
    fields = {"SplineName": "s", "MoveToSplineStart": True, "FollowBackwards": True, "WalkSequence": 1}
    seg = sim(config(st.Step(st.FOLLOW_SPLINE, fields)), world).timelines[0].segments
    assert seg[0].target == pts[-1]
    assert seg[1].path == tuple(reversed(pts))
    assert seg[1].end - seg[1].start == 4.0


def test_random_walk_turn_scale() -> None:
    steps = (
        st.Step(st.RANDOM_WALK, {"CenterDummy": "c", "RandomRadiusF": 2.0, "WalkSequence": 1}),
        st.Step(st.TURN, {"TurnAngleF": 90.0, "TurnSequence": 3}),
        st.Step(st.RANDOM_SCALE, {"m_MinScaleFactor": 0.5, "m_MaxScaleFactor": 0.5}),
        wait(100),
    )
    seg = sim(config(*steps), W).timelines[0].segments
    assert math.dist(seg[0].target, (0.0, 0.0, 4.0)) <= 2.0 + 1e-9
    assert seg[1].sequence_id == 3
    assert abs(seg[1].end - seg[1].start - 1.0) < 1e-9  # 90 deg at 90 deg/s
    assert seg[3].scale == 0.5


def test_unknown_kind_and_missing_dummy_hold() -> None:
    seg = sim(config(st.Step(99), walk("nope"), wait(1000)), W).timelines[0].segments
    assert seg[0].end == seg[0].start
    assert seg[1].end == seg[1].start
    assert seg[1].target == seg[1].origin == seg[0].target


def test_determinism_and_auto_window() -> None:
    cfg = config(wait(1000, 3000), count=3)
    a, b = sim(cfg, W, None), sim(cfg, W, None)
    assert a == b
    first = [tl.round_ends[0] for tl in a.timelines]
    assert a.window == math.ceil(max(first))
    assert a.longest == (7, first.index(max(first)))
    assert all(tl.end >= a.window for tl in a.timelines)
    assert sim(cfg, W, 20.0).window == 20.0
    assert all(len(tl.round_ends) > 1 for tl in sim(cfg, W, 20.0).timelines)


def test_per_dummy_group_actors() -> None:
    world = make_world(dummy("w2", 5, 0, "workers"), dummy("w1", 1, 0, "workers"), dummy("w3", 9, 0, "workers"))
    cfg = config(wait(100), count=1, group="workers", start="workers")
    result = sim(cfg, world)
    assert [tl.segments[0].origin[0] for tl in result.timelines] == [1.0, 5.0, 9.0]


def test_create_chance_roll() -> None:
    base = config(wait(100), count=5)
    zero = FeedbackConfig(base.key, base.guids, 5, "", 0, base.loop_keys, base.loops)
    assert len(FeedbackSim.run([zero], W, 1, window=1.0, roll_create_chance=True).timelines) == 0
    assert len(FeedbackSim.run([zero], W, 1, window=1.0).timelines) == 5


def test_loop_plan_plays_intro_once_then_repeats_main() -> None:
    from anno117_tools.core.feedback import sim_rules

    assert sim_rules.loop_plan(3, ((0, 0),), None) == (0, 1)
    assert sim_rules.loop_plan(1, ((0, 0),), None) == (None, 0)
    assert sim_rules.loop_plan(3, ((0, 0),), 2) == (None, 2)
    assert sim_rules.loop_plan(0, (), None) == (None, 0)


def test_actor_starts_at_default_state_dummy_and_intro_runs_once() -> None:
    world = make_world(dummy("a", 0, 0), dummy("b", 5, 0, group="other"))
    intro = FeedbackLoop("", False, False, (wait(1000),), "b")
    main = FeedbackLoop("", True, True, (wait(2000),), "b")
    cfg = FeedbackConfig(7, ((1, -1),), 1, "", 100, ((0, 0),), (intro, main))
    timeline = FeedbackSim.run([cfg], world, seed=1, window=7.0).timelines[0]
    first = timeline.segments[0]
    assert first.origin == (5.0, 0.0, 0.0) and not first.visible
    assert all(s.visible for s in timeline.segments[1:])
    assert timeline.round_ends[:3] == (1.0, 3.0, 5.0)


def test_heading_matches_dummy_rotation_convention() -> None:
    """A move along file +z faces yaw pi/2: the Blender Z rotation a dummy with RotationY = pi/2 gets."""
    seg = sim(config(walk("c")), W).timelines[0].segments
    assert abs(seg[0].yaw_to - math.pi / 2) < 1e-9
