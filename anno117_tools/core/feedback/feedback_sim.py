"""Simulates all actors of several feedback configs together (design doc 16 §2, §4.3).

Design: each actor is a generator (``ActorRunner``) that yields at barrier arrivals and round ends. An event loop
advances every runnable actor until it yields. A barrier group (same config, same BarrierId) is released once every
still-active actor of the config waits on it, at (latest arrival + the step's TimeOffset). If nothing can run and
actors still wait (some never reach the barrier), the earliest group is released anyway and logged.
Randomness: each actor owns a ``Random`` seeded from its config's rng at setup, so results do not depend on
scheduling order.
"""

from __future__ import annotations

import logging
import math
import random
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from . import sim_rules
from .actor_runner import EVENT_BARRIER, EVENT_ROUND_END, ActorRunner, Event
from .actor_timeline import ActorTimeline
from .feedback_config import FeedbackConfig
from .sim_result import SimResult
from .sim_world import SimWorld

log = logging.getLogger(__name__)

_RUN, _WAIT, _PARKED, _DONE = range(4)


@dataclass(slots=True)
class _Slot:
    runner: ActorRunner
    config_key: int
    events: Iterator[Event]
    status: int = _RUN
    barrier: int = 0
    offset: float = 0.0
    arrival: float = 0.0
    first_end: float = 0.0
    seen_round: bool = False


class FeedbackSim:
    """Namespace for :meth:`run`."""

    @staticmethod
    def run(
        configs: Sequence[FeedbackConfig],
        world: SimWorld,
        seed: int,
        loop_choice: Mapping[int, int] | None = None,
        window: float | None = None,
        roll_create_chance: bool = False,
    ) -> SimResult:
        slots = FeedbackSim._spawn(configs, world, seed, loop_choice or {}, roll_create_chance)
        FeedbackSim._schedule(slots, window)
        if window is None:  # auto: every actor parked after its first round
            window = float(math.ceil(max((s.first_end for s in slots), default=0.0)))
            for s in slots:
                s.status = _RUN if s.runner.t < window and s.status == _PARKED else _DONE
            FeedbackSim._schedule(slots, window)
        timelines = tuple(
            ActorTimeline(
                s.config_key,
                s.runner.actor,
                s.runner.guid,
                s.runner.unit_cfg,
                tuple(s.runner.segments),
                tuple(s.runner.round_ends),
            )
            for s in slots
        )
        longest = (-1, -1)
        if slots:
            top = max(slots, key=lambda s: s.first_end)  # first maximum wins ties
            longest = (top.config_key, top.runner.actor)
        return SimResult(timelines, window, longest)

    @staticmethod
    def _spawn(
        configs: Sequence[FeedbackConfig],
        world: SimWorld,
        seed: int,
        loop_choice: Mapping[int, int],
        roll_create_chance: bool,
    ) -> list[_Slot]:
        slots: list[_Slot] = []
        for cfg in configs:
            if not cfg.loops:
                continue
            rng = random.Random(f"{seed}:{cfg.key}")
            intro, main = sim_rules.loop_plan(len(cfg.loops), cfg.loop_keys, loop_choice.get(cfg.key))
            loop = cfg.loops[main]
            count = max(cfg.actor_count, 1)
            if cfg.per_dummy_group:
                in_group = sum(1 for d in world.dummies.values() if d.group == cfg.per_dummy_group)
                count = in_group or count
            for n in range(count):
                guid, unit_cfg = world.pick_unit(cfg.guids, rng)
                roll = rng.random() * 100.0
                actor_rng = random.Random(rng.getrandbits(64))
                if roll_create_chance and roll >= cfg.create_chance:
                    continue
                runner = ActorRunner(
                    world, cfg, loop, n, guid, unit_cfg, actor_rng, intro=None if intro is None else cfg.loops[intro]
                )
                slots.append(_Slot(runner, cfg.key, runner.run()))
        return slots

    @staticmethod
    def _schedule(slots: list[_Slot], window: float | None) -> None:
        """Runs until nothing is runnable. ``window`` None: actors park after their first round."""
        while True:
            ran = False
            for slot in slots:
                while slot.status == _RUN:
                    ran = True
                    FeedbackSim._advance(slot, window)
                    FeedbackSim._release(slots)
            if ran:
                continue
            if any(s.status == _WAIT for s in slots):
                FeedbackSim._force_release(slots)
                continue
            return

    @staticmethod
    def _advance(slot: _Slot, window: float | None) -> None:
        event = next(slot.events, None)
        runner = slot.runner
        if event is None:
            slot.status = _DONE
        elif event[0] == EVENT_BARRIER:
            slot.status, slot.barrier, slot.offset, slot.arrival = _WAIT, event[1], event[2], runner.t
        elif event[0] == EVENT_ROUND_END:
            if not slot.seen_round:
                slot.first_end, slot.seen_round = runner.t, True
            if window is None:
                slot.status = _PARKED
            elif runner.t >= window:
                slot.status = _DONE

    @staticmethod
    def _release(slots: list[_Slot]) -> None:
        """Releases every barrier group that all still-active actors of its config have reached."""
        for key in sorted({s.config_key for s in slots if s.status == _WAIT}):
            active = [s for s in slots if s.config_key == key and s.status in (_RUN, _WAIT)]
            for bid in sorted({s.barrier for s in active if s.status == _WAIT}):
                group = [s for s in active if s.status == _WAIT and s.barrier == bid]
                if len(group) == len(active):
                    FeedbackSim._open(group)

    @staticmethod
    def _force_release(slots: list[_Slot]) -> None:
        waiting = [s for s in slots if s.status == _WAIT]
        first = min(waiting, key=lambda s: (s.arrival, s.config_key, s.runner.actor))
        group = [s for s in waiting if s.config_key == first.config_key and s.barrier == first.barrier]
        log.warning(
            "barrier %d of config %d never completed, releasing %d actors", first.barrier, first.config_key, len(group)
        )
        FeedbackSim._open(group)

    @staticmethod
    def _open(group: list[_Slot]) -> None:
        latest = max(s.arrival for s in group)
        for s in group:
            s.runner.t = latest + s.offset
            s.status = _RUN
