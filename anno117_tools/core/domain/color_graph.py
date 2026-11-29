"""Sampling of a LIGHT ColorGraph: keys (t, rgba) with linear interpolation."""

from __future__ import annotations

import itertools
from collections.abc import Sequence

Rgba = tuple[float, float, float, float]


def sample_color_graph(keys: Sequence[tuple[float, Rgba]], t: float | None) -> Rgba | None:
    """Colour of the graph at ``t`` (clamped to the first/last key); ``t=None`` gives the key with the lowest t.

    Returns None for an empty graph.
    """
    if not keys:
        return None
    ordered = sorted(keys, key=lambda key: key[0])
    if t is None or t <= ordered[0][0]:
        return ordered[0][1]
    if t >= ordered[-1][0]:
        return ordered[-1][1]
    for (t0, c0), (t1, c1) in itertools.pairwise(ordered):
        if t0 <= t <= t1:
            span = t1 - t0
            f = 0.0 if span <= 0.0 else (t - t0) / span
            return (
                c0[0] + (c1[0] - c0[0]) * f,
                c0[1] + (c1[1] - c0[1]) * f,
                c0[2] + (c1[2] - c0[2]) * f,
                c0[3] + (c1[3] - c0[3]) * f,
            )
    return ordered[-1][1]
