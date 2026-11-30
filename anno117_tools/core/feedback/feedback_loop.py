"""One loop (``SequenceDefinitions`` entry) of a feedback config."""

from __future__ import annotations

from dataclasses import dataclass

from .step import Step


@dataclass(frozen=True, slots=True)
class FeedbackLoop:
    """Default state plus the step script, in file order. The actor starts at ``start_dummy``, else at a dummy of
    ``start_group``."""

    start_group: str  # StartDummyGroup name, "" when unset
    visible: bool
    reset_every_loop: bool  # ResetToDefaultEveryLoop
    steps: tuple[Step, ...]
    start_dummy: str = ""  # DefaultState/DummyName, "" when unset
