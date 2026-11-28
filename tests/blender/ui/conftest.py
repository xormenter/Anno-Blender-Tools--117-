"""Reuses the synthetic game / mod environment of the service tests."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "services"))
sys.path.insert(0, str(Path(__file__).parent.parent / "mapping"))

from service_fixtures import env  # noqa: F401


@pytest.fixture(autouse=True)
def _clean_anno_objects() -> Iterator[None]:
    """Other test modules may leave Anno objects in the scene; these tests count on a clean one."""
    for obj in [o for o in bpy.data.objects if o.anno.kind != "NONE"]:
        bpy.data.objects.remove(obj)
    yield
