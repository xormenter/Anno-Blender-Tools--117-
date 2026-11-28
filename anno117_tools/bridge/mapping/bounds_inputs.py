"""Change detection for MAIN bounds: a hash of everything the bounds are computed from."""

from __future__ import annotations

import hashlib

from ...core.domain.element import Element
from .transform_binding import driving_index, transform_of

_LISTS: tuple[str, ...] = ("Models", "Files", "Lights", "Decals", "Particles")


def _r(value: object) -> str:
    if isinstance(value, (tuple, list)):
        return ",".join(_r(v) for v in value)
    if isinstance(value, (int, float)):
        return f"{float(value):.4g}"
    return "-" if value is None else str(value)


def bounds_inputs_hash(main: Element) -> str:
    """Hash of the model AABBs and part transforms of ``MAIN`` (rounded to 4 digits, so float noise is ignored)."""
    parts: list[str] = []
    for key in _LISTS:
        for item in main.items(key):
            index = driving_index(item)
            t = transform_of(item.items("Transformer")[index]) if index >= 0 else None
            row = [key, _r(item.value("AABBMin")), _r(item.value("AABBMax"))]
            if t is not None:
                row += [_r(t.position), _r(t.rotation), _r(t.scale), _r(t.non_uniform_scale)]
            parts.append("|".join(row))
    return hashlib.sha1("\n".join(parts).encode()).hexdigest()
