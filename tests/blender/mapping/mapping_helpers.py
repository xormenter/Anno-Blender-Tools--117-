"""Shared fixtures and fake mappers for the mapping tests."""

from __future__ import annotations

from typing import Any

import bpy

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.extract_context import ExtractContext
from anno117_tools.core.domain.element import Element


class FakeMapper:
    """Builds an Empty of ``kind`` for the given specs; optionally fails on request."""

    def __init__(
        self,
        kind: str,
        specs: tuple[str, ...],
        object_lists: tuple[str, ...] = (),
        fail: bool = False,
    ) -> None:
        self.kind = kind
        self.spec_names = specs
        self.native_fields: frozenset[str] = frozenset()
        self.object_lists = object_lists
        self.fail = fail

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        obj = bpy.data.objects.new(ctx.unique_name(element.spec), None)
        ctx.link(obj)
        obj.parent = parent
        obj.anno.kind = self.kind
        ctx.store(element, obj.anno.element, skip_lists=self.object_lists)
        if self.fail:
            raise RuntimeError("boom")
        ctx.build_children(element, obj, self.object_lists)
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        if self.fail:
            raise RuntimeError("extract boom")
        element = ctx.load(obj.anno.element)
        return ctx.extract_children(obj, element, self.object_lists)


def make_extract_ctx(build: BuildContext) -> ExtractContext:
    return ExtractContext(registry=build.registry, mappers=build.mappers, settings=build.settings, depsgraph=None)


def new_data(ctx: BuildContext, name: str = "holder") -> Any:
    """An Object whose anno.element serves as storage."""
    obj = bpy.data.objects.new(ctx.unique_name(name), None)
    ctx.link(obj)
    obj.anno.kind = kinds.PART
    return obj
