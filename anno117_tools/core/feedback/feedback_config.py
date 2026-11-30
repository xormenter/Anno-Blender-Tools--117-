"""One ``FeedbackConfig`` as plain data."""

from __future__ import annotations

from dataclasses import dataclass

from .feedback_loop import FeedbackLoop


@dataclass(frozen=True, slots=True)
class FeedbackConfig:
    """``guids`` are the raw ``(GUID, x)`` pairs of ``GuidVariationList``. ``loop_keys`` is ``FeedbackLoops``
    (key -> loop index). ``per_dummy_group`` is the ``MultiplyActorByDummyCount`` group name, "" when off."""

    key: int  # sub_elements index of the config, -1 in tests
    guids: tuple[tuple[int, int], ...]
    actor_count: int
    per_dummy_group: str
    create_chance: int  # percent
    loop_keys: tuple[tuple[int, int], ...]
    loops: tuple[FeedbackLoop, ...]
