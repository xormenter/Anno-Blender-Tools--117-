"""ParticleMapper: PARTICLE parts as sphere Empties with a playback preview child."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import bpy

from ...core.domain.data_path import DataPath
from ...core.domain.element import Element
from ...core.particles.emitter_settings import EmitterSettings
from .. import kinds
from ..particles.particle_editing import init_edit
from ..particles.particle_preview import build_preview
from .part_mapper import asset_root_of
from .transform_binding import apply_transform, extract_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext


log = logging.getLogger(__name__)


class ParticleMapper:
    """Empty (sphere, 0.3) named after the rdp stem; nothing native except the transform. The ``.rdp`` plays in a
    viewport-only child that extract ignores (kind NONE)."""

    kind: str = kinds.PARTICLE
    spec_names: tuple[str, ...] = ("PARTICLE",)
    native_fields: frozenset[str] = frozenset()
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        file_name = element.value("FileName")
        stem = DataPath.of(file_name).stem if isinstance(file_name, str) and file_name else ""
        name = element.value("Name")
        base = stem or (name if isinstance(name, str) and name else "PARTICLE")
        obj = bpy.data.objects.new(ctx.unique_name(base), None)
        obj.empty_display_type = "SPHERE"
        obj.empty_display_size = 0.3
        ctx.link(obj)
        obj.parent = parent
        obj.anno.kind = self.kind
        ctx.store(element, obj.anno.element)
        apply_transform(obj, element, asset_root_of(parent), ctx)
        if not ctx.settings.show_particles:
            return obj
        if stem and build_preview(obj, str(file_name), ctx, EmitterSettings.of(element)) is not None:
            try:
                init_edit(obj, str(file_name), ctx.fs)
            except Exception:
                log.exception("particle edit values of %s could not be read", file_name)
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        return extract_transform(obj, element, asset_root_of(obj), ctx)


MAPPERS: tuple[ParticleMapper, ...] = (ParticleMapper(),)
