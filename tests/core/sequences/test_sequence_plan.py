from __future__ import annotations

from anno117_tools.core.sequences.playback_plan import PlaybackPlan
from anno117_tools.core.sequences.sequence import Sequence
from anno117_tools.core.sequences.track_element import ANIMATION, STATE, TrackElement


def _clip(target: str, animation_id: int) -> tuple[float, float, int] | None:
    return (2.0, 1.0, 0) if animation_id == 1 else None


def _example() -> Sequence:
    tracks = [
        [TrackElement.of({"Type": 0, "StartTime": 0, "EndTime": 8633, "AnimationID": 1}, "m3")],
        [TrackElement.of({"Type": 0, "StartTime": 0, "EndTime": 9333, "AnimationID": 1}, "m1")],
        [TrackElement.of({"Type": 2, "StartTime": 0, "EndTime": 9333, "Condition": 32})],
    ]
    return Sequence.of("s", {"SequenceID": 100691457, "Speed": 1, "Looped": 1}, tracks)


def _partial(looped: int) -> Sequence:
    state = TrackElement.of({"Type": 2, "StartTime": 1000, "EndTime": 2000, "Condition": 64})
    end = TrackElement.of({"Type": 2, "StartTime": 0, "EndTime": 3000, "Condition": 0})
    return Sequence.of("p", {"SequenceID": 1, "Looped": looped}, [[state, end]])


def test_track_element_of() -> None:
    anim = TrackElement.of({"Type": "0", "StartTime": 5, "EndTime": 9, "AnimationID": 2}, "t")
    assert (anim.kind, anim.start_ms, anim.end_ms, anim.target, anim.animation_id) == (ANIMATION, 5, 9, "t", 2)
    state = TrackElement.of({"Type": 2, "Condition": -1})
    assert state.kind == STATE and state.condition == 0xFFFFFFFF
    assert TrackElement.of({"Type": 7}).type_name == "Type 7"
    assert TrackElement.of({"Type": 3, "GUID": 9}).sound_guid == 9


def test_sequence_of() -> None:
    seq = _example()
    assert (seq.sequence_id, seq.speed, seq.looped) == (100691457, 1.0, True)
    assert len(seq.tracks) == 3 and len(seq.elements()) == 3
    assert seq.state_mask() == 32
    assert seq.animated_targets() == ("m3", "m1")
    bad = Sequence.of("x", {"Speed": 0, "Looped": 0}, [])
    assert (bad.speed, bad.looped, bad.sequence_id) == (1.0, False, -1)


def test_plan_example() -> None:
    plan = PlaybackPlan.build(_example(), _clip)
    assert plan.cycle == 9.333 and len(plan.clips) == 2
    assert plan.clips[0][:4] == ("m3", 1, 0.0, 8.633)
    assert plan.mask_at(0) == 32 and plan.mask_at(9.0) == 32
    assert plan.mask_at(9.333 + 1) == 32  # loops
    assert plan.full_mask() == 32
    assert plan.markers == ()


def test_plan_unknown_clip_skipped() -> None:
    seq = Sequence.of("s", {}, [[TrackElement.of({"Type": 0, "EndTime": 1000, "AnimationID": 5}, "m")]])
    assert PlaybackPlan.build(seq, _clip).clips == ()


def test_partial_looped() -> None:
    plan = PlaybackPlan.build(_partial(1), _clip)
    assert plan.cycle == 3.0
    assert [plan.mask_at(t) for t in (0.5, 1.0, 1.5, 2.0, 2.5)] == [0, 64, 64, 0, 0]
    assert plan.mask_at(4.5) == 64  # 4.5 % 3 = 1.5
    assert plan.boundaries() == (0.0, 1.0, 2.0)
    assert [m[1] for m in plan.markers] == ["6 on", "6 off"]
    assert plan.local_time(7.0) == 1.0


def test_partial_held() -> None:
    plan = PlaybackPlan.build(_partial(0), _clip)
    assert plan.local_time(10.0) == 3.0 and plan.local_time(-1.0) == 0.0
    assert plan.mask_at(10.0) == 0 and plan.mask_at(1.5) == 64


def test_held_state_to_end() -> None:
    state = TrackElement.of({"Type": 2, "StartTime": 1000, "EndTime": 3000, "Condition": 64})
    plan = PlaybackPlan.build(Sequence.of("h", {"Looped": 0}, [[state]]), _clip)
    assert plan.mask_at(50.0) == 64


def test_speed_scales_and_effect_on() -> None:
    fx = TrackElement.of({"Type": 1, "StartTime": 0, "EndTime": 2000}, "fx")
    plan = PlaybackPlan.build(Sequence.of("e", {"Speed": 2}, [[fx]]), _clip)
    assert plan.cycle == 1.0
    assert plan.effect_on("fx", 0.5) is True
    assert plan.effect_on("other", 0.5) is None


def test_effect_elapsed_counts_from_the_span_start() -> None:
    early = TrackElement.of({"Type": 1, "StartTime": 0, "EndTime": 500}, "fx")
    late = TrackElement.of({"Type": 1, "StartTime": 1000, "EndTime": 2000}, "fx")
    plan = PlaybackPlan.build(Sequence.of("e", {}, [[early, late]]), _clip)
    assert plan.effect_elapsed("fx", 0.25) == 0.25
    assert plan.effect_elapsed("fx", 0.75) is None  # between the spans
    assert abs((plan.effect_elapsed("fx", 1.5) or 0.0) - 0.5) < 1e-9
    assert plan.effect_elapsed("other", 1.5) is None
