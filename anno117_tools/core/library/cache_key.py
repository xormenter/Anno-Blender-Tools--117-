"""Cache keys of library entries (G28: dependencies are hashed, not just the cfg mtime)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ..infra.content_hash import hash_bytes

CONVERTER_VERSION: str = "1"  # bumped by bridge tasks when the cache blend format changes


@dataclass(frozen=True, slots=True)
class CacheKey:
    """A computed cache key together with its inputs."""

    value: str
    file_hash: str
    converter_version: str


def compute_cache_key(file_hash: str, dep_hashes: Mapping[str, str], converter_version: str = CONVERTER_VERSION) -> str:
    """Key over the cfg hash, its dependency hashes (sub-cfg keys, rdm/texture file hashes) and the converter version.

    Independent of the mapping's iteration order.
    """
    parts = [f"v:{converter_version}", f"f:{file_hash}"]
    parts.extend(f"d:{path.lower()}={dep_hashes[path]}" for path in sorted(dep_hashes, key=str.lower))
    return hash_bytes("|".join(parts).encode("utf-8"))
