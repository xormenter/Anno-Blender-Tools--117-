"""UniqueNamer: readable unique names, generated up front (docs/architecture.md)."""

from __future__ import annotations

from collections.abc import Callable

_MAX_BASE = 55  # Blender ID names hold 63 bytes; leave room for ".001"


class UniqueNamer:
    """Hands out names that are neither used by this namer nor taken according to ``is_taken``."""

    def __init__(self, is_taken: Callable[[str], bool] | None = None) -> None:
        self._is_taken = is_taken
        self._used: set[str] = set()

    def make(self, base: str) -> str:
        """Return ``base`` if free, else ``base.001``, ``base.002``..."""
        clean = (base.strip() or "Anno")[:_MAX_BASE]
        candidate = clean
        counter = 0
        while self._taken(candidate):
            counter += 1
            candidate = f"{clean}.{counter:03d}"
        self._used.add(candidate)
        return candidate

    def _taken(self, name: str) -> bool:
        return name in self._used or (self._is_taken is not None and self._is_taken(name))
