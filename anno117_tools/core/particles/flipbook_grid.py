"""Flipbook layout detection for particle textures (design note 17 §2.3).

``MovieTexPath`` textures come in two animated layouts, and the ``.rdp`` does not say which:

- horizontal strips of square cells (``effects_particle_dark_smoke_01_anim``: 3072 x 256 = 12 cells);
- square n x n sheets (``smoke_medium_01_diff``: 8 x 8, ``fire_01_diff``: 4 x 4) whose cells are separated by
  transparent gutters, so n is the largest candidate whose inner cell borders are (nearly) empty in alpha.

Anything else is a single sprite (1 x 1).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

Grid = tuple[int, int]  # (columns, rows), cells read left to right, top to bottom
SINGLE: Grid = (1, 1)
CANDIDATES: tuple[int, ...] = (16, 12, 10, 8, 6, 5, 4, 3, 2)
_EMPTY = 0.02  # max mean alpha of a border line
_BAND = 0.004  # half width of the sampled border band, as a fraction of the size


def _borders_empty(profile: npt.NDArray[np.float32], n: int) -> bool:
    size = len(profile)
    band = max(int(size * _BAND), 1)
    for k in range(1, n):
        at = round(k * size / n)
        if float(profile[max(at - band, 0) : at + band].max(initial=0.0)) > _EMPTY:
            return False
    return True


def strip_grid(width: int, height: int) -> Grid | None:
    """A horizontal strip of square cells, or None."""
    if height > 0 and width > height and width % height == 0:
        return (width // height, 1)
    return None


def flipbook_grid(alpha: npt.NDArray[np.floating]) -> Grid:
    """The cell layout of the texture whose alpha (H x W, 0..1) is ``alpha``."""
    if alpha.ndim != 2:
        return SINGLE
    height, width = alpha.shape
    strip = strip_grid(width, height)
    if strip is not None:
        return strip
    if width != height or width < 16 or float(alpha.max(initial=0.0)) <= _EMPTY:
        return SINGLE
    rows = alpha.mean(axis=1).astype(np.float32)
    cols = alpha.mean(axis=0).astype(np.float32)
    for n in CANDIDATES:
        if _borders_empty(rows, n) and _borders_empty(cols, n):
            return (n, n)
    return SINGLE
