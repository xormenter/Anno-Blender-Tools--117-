"""Stable content hashes (blake2b, 16-byte digest, hex) for bytes, files and numpy arrays."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

_DIGEST_SIZE: int = 16
_CHUNK_SIZE: int = 1024 * 1024


def hash_bytes(data: bytes) -> str:
    """Hex digest of `data`."""
    return hashlib.blake2b(data, digest_size=_DIGEST_SIZE).hexdigest()


def hash_file(path: Path) -> str:
    """Hex digest of a file, read in chunks. Raises OSError if the file cannot be read."""
    hasher = hashlib.blake2b(digest_size=_DIGEST_SIZE)
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK_SIZE):
            hasher.update(chunk)
    return hasher.hexdigest()


def hash_arrays(*arrays: np.ndarray) -> str:
    """Hex digest over dtype, shape and raw bytes of each array, in order."""
    hasher = hashlib.blake2b(digest_size=_DIGEST_SIZE)
    for array in arrays:
        contiguous = np.ascontiguousarray(array)
        raw = contiguous.tobytes()
        header = f"{contiguous.dtype.str}|{contiguous.shape}|{len(raw)}|".encode("ascii")
        hasher.update(header)
        hasher.update(raw)
    return hasher.hexdigest()


def combine(*hashes: str) -> str:
    """Hex digest of a sequence of hashes (order-sensitive)."""
    return hash_bytes("|".join(hashes).encode("ascii"))
