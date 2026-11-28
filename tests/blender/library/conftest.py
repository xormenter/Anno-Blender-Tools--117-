"""Makes library_fixtures importable."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

sys.path.insert(0, str(Path(__file__).parent))

from library_fixtures import lib_env  # noqa: F401


@pytest.fixture(autouse=True)
def _drop_linked_libraries() -> Iterator[None]:
    """Linked cache blends (and their objects) must not leak into the other Blender tests."""
    yield
    for library in list(bpy.data.libraries):
        bpy.data.libraries.remove(library)
