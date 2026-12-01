"""Shared helpers for the schema corpus tests."""

from __future__ import annotations

import collections
import random
import re
from pathlib import Path

from anno117_tools.core.domain.element import Element

_TAG = re.compile(rb"\s*<([^>/\s]+)")


def sample_game_files(game_dir: Path, ext: str, count: int, seed: int, max_size: int | None = None) -> list[Path]:
    """A reproducible random sample of up to `count` game files with extension `ext`."""
    files = sorted(game_dir.joinpath("data").rglob(f"*.{ext}"))
    random.Random(seed).shuffle(files)
    if max_size is not None:
        files = [f for f in files if f.stat().st_size < max_size]
    return files[:count]


def count_raw_tags(element: Element, counter: collections.Counter[str]) -> None:
    """Count the raw (unparsed) fragments below `element` as `<spec>.<tag>`, to explain round-trip failures."""
    stack = [element]
    while stack:
        current = stack.pop()
        for fragment in current.raw:
            match = _TAG.match(fragment.data)
            counter[f"{current.spec}.{match.group(1).decode('latin-1') if match else '?'}"] += 1
        stack.extend(item for child in current.lists for item in child.items)
