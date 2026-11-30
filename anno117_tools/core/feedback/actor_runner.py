"""Interprets the step script of one actor as a generator; the scheduler in ``FeedbackSim`` drives it."""

from __future__ import annotations

import itertools
import logging
import math
import random
from collections.abc import Iterator, Mapping

from . import sim_rules
from . import step as st
from .feedback_config import FeedbackConfig
from .feedback_loop import FeedbackLoop
from .segment import Segment, Vec3
from .sim_world import SimWorld

log = logging.getLogger(__name__)

EVENT_BARRIER = 0
EVENT_ROUND_END = 1
Event = tuple[int, int, float]  # (kind, barrier id, offset seconds)
_ORIGIN: Vec3 = (0.0, 0.0, 0.0)


def _num(fields: Mapping[str, object], key: str, default: float = 0.0) -> float:
    value = fields.get(key, default)
    if isinstance(value, (bool, int, float)):
        return float(value)
    try:
        return float(str(value))
    except ValueError:
        return default


def _flag(fields: Mapping[str, object], key: str, default: bool = False) -> bool:
    value = fields.get(key, default)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true")
    return bool(value)


def _ids(value: object) -> list[int]:
    if isinstance(value, (list, tuple)):
        return [int(float(str(v))) for v in value]
    text = str(value).replace(";", ",").replace(" ", ",")
    return [int(float(p)) for p in text.split(",") if p.strip()]


def _heading(a: Vec3, b: Vec3, fallback: float) -> float:
    dx, dz = b[0] - a[0], b[2] - a[2]
    return math.atan2(dz, dx) if abs(dx) + abs(dz) > 1e-9 else fallback


class ActorRunner:
    """One actor. ``t`` is its clock; the scheduler sets it after a barrier release. Yields events (barrier
    arrival, round end); ``segments``/``round_ends`` fill as it goes. Yaw is a dummy's ``RotationY`` (the Blender Z
    rotation the dummy mapper gives it); units face file +x at yaw 0, so the heading of a move (dx, dz) is
    ``atan2(dz, dx)``."""

    __slots__ = (
        "_cfg",
        "_intro",
        "_loop",
        "_rng",
        "_world",
        "actor",
        "guid",
        "pos",
        "round_ends",
        "scale",
        "segments",
        "t",
        "unit_cfg",
        "visible",
        "yaw",
    )

    def __init__(
        self,
        world: SimWorld,
        config: FeedbackConfig,
        loop: FeedbackLoop,
        actor: int,
        guid: int,
        unit_cfg: str,
        rng: random.Random,
        intro: FeedbackLoop | None = None,
    ) -> None:
        self._world = world
        self._cfg = config
        self._loop = loop
        self._intro = intro
        self._rng = rng
        self.actor = actor
        self.guid = guid
        self.unit_cfg = unit_cfg
        self.t = 0.0
        self.pos: Vec3 = _ORIGIN
        self.yaw = 0.0
        self.visible = (intro or loop).visible
        self.scale = 1.0
        self.segments: list[Segment] = []
        self.round_ends: list[float] = []

    # -- setup -------------------------------------------------------------------------------------------
    def _reset(self, loop: FeedbackLoop) -> None:
        start = self._world.dummies.get(loop.start_dummy) if not self._cfg.per_dummy_group else None
        if start is not None:
            self.pos, self.yaw = start.position, start.rotation_y
            self.visible = loop.visible
            self.scale = 1.0
            return
        group = loop.start_group or self._cfg.per_dummy_group
        members = sorted((d for d in self._world.dummies.values() if d.group == group), key=lambda d: d.name)
        if members:
            d = members[self.actor % len(members)]
            self.pos, self.yaw = d.position, d.rotation_y
        else:
            log.debug("no start dummy in group %r (config %d)", group, self._cfg.key)
        self.visible = loop.visible
        self.scale = 1.0

    # -- segment helpers ---------------------------------------------------------------------------------
    def _emit(
        self,
        step: st.Step,
        dur: float,
        seq: int,
        target: Vec3,
        yaw_to: float,
        label: str = "",
        path: tuple[Vec3, ...] = (),
        visible: bool | None = None,
    ) -> None:
        end = self.t + max(dur, 0.0)
        self.segments.append(
            Segment(
                self.t,
                end,
                step.key,
                step.kind,
                seq,
                self.pos,
                target,
                self.yaw,
                yaw_to,
                self.visible if visible is None else visible,
                self.scale,
                path,
                label,
            )
        )
        self.t, self.pos, self.yaw = end, target, yaw_to

    def _hold(self, step: st.Step, dur: float = 0.0, label: str = "", seq: int = -1) -> None:
        self._emit(step, dur, seq, self.pos, self.yaw, label)

    def _turn_to(self, step: st.Step, yaw: float, seq: int, speed: float, label: str) -> None:
        delta = sim_rules.wrap_angle(yaw - self.yaw)
        self._emit(step, sim_rules.turn_duration(delta, speed), seq, self.pos, self.yaw + delta, label)

    def _walk_to(self, step: st.Step, target: Vec3, seq: int, factor: float, label: str) -> None:
        speed = sim_rules.walk_speed(self._world.clip_info(self.unit_cfg, seq), factor)
        self.yaw = _heading(self.pos, target, self.yaw)  # faces the movement direction
        self._emit(step, math.dist(self.pos, target) / speed, seq, target, self.yaw, label)

    # -- run ---------------------------------------------------------------------------------------------
    def run(self) -> Iterator[Event]:
        """The intro once, then rounds forever (the scheduler stops it); a zero-length round ends the actor."""
        if self._intro is not None:
            self._reset(self._intro)
            yield from self._steps(self._intro.steps)
            self.round_ends.append(self.t)  # a tick, not a round: the auto window waits for the first main round
        for round_no in range(sim_rules.MAX_ROUNDS):
            round_start = self.t
            if (round_no == 0 and self._intro is None) or self._loop.reset_every_loop:
                self._reset(self._loop)
            yield from self._steps(self._loop.steps)
            self.round_ends.append(self.t)
            yield (EVENT_ROUND_END, 0, 0.0)
            if self.t <= round_start:
                log.warning("config %d actor %d: zero-length round, stopping", self._cfg.key, self.actor)
                return

    def _steps(self, steps: tuple[st.Step, ...]) -> Iterator[Event]:
        for s in steps:
            yield from self._step(s)

    def _dummy_pos(self, s: st.Step, field: str) -> Vec3 | None:
        name = str(s.fields.get(field, ""))
        d = self._world.dummies.get(name)
        if d is None:
            log.debug("step %d: dummy %r (%s) missing, holding", s.key, name, field)
            return None
        return d.position

    def _step(self, s: st.Step) -> Iterator[Event]:
        kind = s.kind
        if kind == st.BRANCH:
            idx = sim_rules.branch_pick([a.threshold for a in s.arms], self._rng)
            if idx >= 0:
                yield from self._steps(s.arms[idx].steps)
        elif kind == st.BARRIER:
            arrival = self.t
            bid = int(_num(s.fields, "BarrierId"))
            yield (EVENT_BARRIER, bid, _num(s.fields, "TimeOffset") / 1000.0)
            release, self.t = self.t, arrival  # the scheduler set t to the release time
            self._emit(s, release - arrival, sim_rules.BARRIER_SEQUENCE, self.pos, self.yaw, f"Barrier {bid}")
        else:
            self._simple(s)

    def _simple(self, s: st.Step) -> None:
        f, kind, rng = s.fields, s.kind, self._rng
        seq = int(_num(f, "WalkSequence", -1))
        if kind == st.WALK:
            self._walk(s, seq)
        elif kind in (st.IDLE, st.TIMED_SEQUENCE):
            if kind == st.IDLE:
                sid = int(_num(f, "m_IdleSequenceID", -1))
            else:
                ids = _ids(f.get("m_SequenceIds", ""))
                sid = rng.choice(ids) if ids else -1
            clip = self._world.clip_info(self.unit_cfg, sid)
            dur = sim_rules.play_duration(
                _num(f, "MinPlayTime"),
                _num(f, "MaxPlayTime"),
                int(_num(f, "MinPlayCount")),
                int(_num(f, "MaxPlayCount")),
                clip.length if clip else 0.0,
                rng,
            )
            self._hold(s, dur, "Idle" if kind == st.IDLE else "Timed", sid)
        elif kind == st.WAIT:
            self._hold(s, sim_rules.wait_duration(_num(f, "MinTime"), _num(f, "MaxTime"), rng), "Wait")
        elif kind == st.FADE:
            show = _flag(f, "ShowObject", True)
            offset = _num(f, "TimeOffset") / 1000.0
            self._emit(
                s, offset, -1, self.pos, self.yaw, "Show" if show else "Hide", visible=show if offset <= 0 else None
            )
            self.visible = show
        elif kind == st.FOLLOW_SPLINE:
            self._follow_spline(s, seq)
        elif kind == st.RANDOM_SCALE:
            lo, hi = sorted((_num(f, "m_MinScaleFactor", 1.0), _num(f, "m_MaxScaleFactor", 1.0)))
            self.scale = rng.uniform(lo, hi)
            self._hold(s, label="Scale")
        elif kind == st.TURN:
            self._turn(s)
        elif kind == st.RANDOM_WALK:
            self._random_walk(s, seq)
        else:
            log.debug("unknown step kind %d (key %d)", kind, s.key)
            self._hold(s, label=f"kind {kind}")

    def _walk(self, s: st.Step, seq: int) -> None:
        f = s.fields
        target = self._dummy_pos(s, "TargetDummy")
        if target is None:
            self._hold(s, label="Walk (missing dummy)")
            return
        if not _flag(f, "WalkFromCurrentPosition", True):
            start = self._dummy_pos(s, "StartDummy")
            if start is not None:
                self.pos = start
        self._walk_to(s, target, seq, _num(f, "SpeedFactorF", 1.0), f"Walk→{f.get('TargetDummy', '')}")
        if _flag(f, "UseTargetDummyDirection"):
            rotation = self._world.dummies[str(f["TargetDummy"])].rotation_y
            self._turn_to(s, rotation, -1, self._world.rotation_speed(self.guid)[0], "Turn")

    def _turn(self, s: st.Step) -> None:
        f = s.fields
        seq = int(_num(f, "TurnSequence", -1))
        spot = self._world.rotation_speed(self.guid)[1]
        dummy = self._world.dummies.get(str(f.get("TurnToDummy", "")))
        if dummy is not None:
            self._turn_to(s, dummy.rotation_y, seq, spot, "Turn")  # (guess) the dummy's RotationY
        elif "TurnAngleF" in f:
            self._turn_to(s, self.yaw + math.radians(_num(f, "TurnAngleF")), seq, spot, "Turn")
        else:
            self._hold(s, label="Turn (missing dummy)")

    def _random_walk(self, s: st.Step, seq: int) -> None:
        f, rng = s.fields, self._rng
        center = self._dummy_pos(s, "CenterDummy")
        if center is None:
            self._hold(s, label="RandomWalk (missing dummy)")
            return
        angle = rng.uniform(0.0, 2 * math.pi)
        radius = _num(f, "RandomRadiusF") * math.sqrt(rng.random())
        target = (center[0] + radius * math.sin(angle), center[1], center[2] + radius * math.cos(angle))
        self._walk_to(s, target, seq, _num(f, "SpeedFactor", 1.0), "RandomWalk")
        if _flag(f, "UseTargetDirection"):  # (guess) TargetDirectionF is in degrees
            yaw = math.radians(_num(f, "TargetDirectionF"))
            self._turn_to(s, yaw, -1, self._world.rotation_speed(self.guid)[0], "Turn")

    def _follow_spline(self, s: st.Step, seq: int) -> None:
        f = s.fields
        pts = self._world.spline_points(str(f.get("SplineName", "")))
        if not pts:
            self._hold(s, label="Spline (unknown)")
            return
        if _flag(f, "FollowBackwards"):
            pts = tuple(reversed(pts))
        factor = _num(f, "SpeedFactorF", 1.0)
        if _flag(f, "MoveToSplineStart"):
            self._walk_to(s, pts[0], seq, factor, "To spline start")
        speed = sim_rules.walk_speed(self._world.clip_info(self.unit_cfg, seq), factor)
        length = sum(math.dist(a, b) for a, b in itertools.pairwise(pts))
        self.pos = pts[0]
        if len(pts) > 1:
            self.yaw = _heading(pts[0], pts[1], self.yaw)
        yaw_to = _heading(pts[-2], pts[-1], self.yaw) if len(pts) > 1 else self.yaw
        self._emit(s, length / speed, seq, pts[-1], yaw_to, f"Spline {f.get('SplineName', '')}", path=pts)
