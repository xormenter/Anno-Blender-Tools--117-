"""Thin adapter kept for the workers (no index, no build service): a LibraryLinker that only links."""

from __future__ import annotations

from pathlib import Path

from .library_linker import LibraryLinker, cache_blend_path

__all__ = ["CacheSubFileProvider", "cache_blend_path"]


class CacheSubFileProvider(LibraryLinker):
    """Links already built cache blends below ``cache_root``; missing ones give None (never builds)."""

    def __init__(self, cache_root: Path) -> None:
        super().__init__(None, None, None, cache_root=cache_root)
