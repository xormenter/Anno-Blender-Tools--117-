"""Fixtures for the mapping tests."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem

sys.path.insert(0, str(Path(__file__).parent))  # lets the tests import mapping_helpers

from mapping_helpers import FakeMapper


@pytest.fixture
def build_ctx() -> Iterator[BuildContext]:
    collection = bpy.data.collections.new("test")
    bpy.context.scene.collection.children.link(collection)
    mappers = MapperRegistry(
        [FakeMapper(kinds.PART, ("*PART*",)), FakeMapper(kinds.MODEL, ("MODEL",))],
    )
    ctx = BuildContext(
        registry=SchemaRegistry.load_default(),
        mappers=mappers,
        fs=LayeredFileSystem([]),
        settings=Settings(game_dir=None, cache_dir=Path()),
        collection=collection,
    )
    yield ctx
    ctx.remove_created()
    bpy.data.collections.remove(collection)
