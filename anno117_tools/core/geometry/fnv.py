"""FNV-1a 32-bit hash (117 names a joint by the hash of its name in a BONELINK's ``BoneHash``).

Ported from anno-toolbox ``formats/fnv.py`` / ``models/configtree.py fnv1a32`` (MIT).
"""

from __future__ import annotations

_OFFSET: int = 0x811C9DC5
_PRIME: int = 0x01000193
_MASK: int = 0xFFFFFFFF


def fnv1a32(name: bytes) -> int:
    """FNV-1a (xor, then multiply) 32-bit hash of ``name``."""
    value = _OFFSET
    for byte in name:
        value = ((value ^ byte) * _PRIME) & _MASK
    return value
