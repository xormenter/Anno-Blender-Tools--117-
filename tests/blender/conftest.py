"""Shared fixtures: corpus tests run in light mode by default, `ANNO117_TESTS=full` enables larger samples."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import TypeVar

import pytest

T = TypeVar("T")


def is_full_corpus() -> bool:
    return os.environ.get("ANNO117_TESTS", "").strip().lower() == "full"


@pytest.fixture
def full_corpus() -> bool:
    return is_full_corpus()


@pytest.fixture
def corpus_sample() -> Callable[..., list[T]]:
    """`corpus_sample(items, light=N, full=M)`: first N (light) or M (full) of already-shuffled items."""

    def pick(items: Sequence[T], light: int, full: int) -> list[T]:
        return list(items)[: full if is_full_corpus() else light]

    return pick


@pytest.fixture
def light_skip(full_corpus: bool) -> Callable[[], None]:
    """Call at the start of a corpus test that only runs in full mode."""

    def skip() -> None:
        if not full_corpus:
            pytest.skip("light corpus mode (set ANNO117_TESTS=full)")

    return skip
