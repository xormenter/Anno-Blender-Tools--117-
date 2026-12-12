"""Mapper protocol: one element type <-> one kind of Blender object (docs/architecture.md)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from ...core.domain.element import Element

if TYPE_CHECKING:
    import bpy

    from .build_context import BuildContext
    from .extract_context import ExtractContext


class Mapper(Protocol):
    kind: str
    spec_names: tuple[str, ...]
    native_fields: frozenset[str]
    object_lists: tuple[str, ...]

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object: ...

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element: ...
