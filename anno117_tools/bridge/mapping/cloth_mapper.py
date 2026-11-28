"""ClothMapper: CLOTH parts; same flow as MODEL, other spec and no AABB fields (T26)."""

from __future__ import annotations

from .. import kinds
from .model_mapper import ModelMapper


class ClothMapper(ModelMapper):
    """Thin MODEL variant: the cloth vertex format is kept through ``mesh.anno.vertex_format``."""

    kind: str = kinds.CLOTH
    spec_names: tuple[str, ...] = ("CLOTH",)
    native_fields: frozenset[str] = frozenset()
    default_name: str = "CLOTH"


MAPPERS: tuple[ClothMapper, ...] = (ClothMapper(),)
