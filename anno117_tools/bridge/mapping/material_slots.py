"""Material slots <-> ``Materials`` element list (shared by decals and models)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy

from ...core.domain.data_path import DataPath
from ...core.domain.element import Element
from ...core.materials.shader_catalog import ShaderCatalog
from .. import kinds
from ..materials.material_builder import MaterialBuilder
from .part_mapper import asset_root_of

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

LIST_KEY = "Materials"


def build_material_slots(
    obj: bpy.types.Object,
    element: Element,
    ctx: BuildContext,
    builder: MaterialBuilder,
    catalog: ShaderCatalog | None = None,
) -> None:
    """Assign one object-linked slot per item of ``element``'s Materials list, in list order."""
    items = element.items(LIST_KEY)
    mesh = obj.data
    if mesh is None:
        return
    while len(mesh.materials) < len(items):
        mesh.materials.append(None)
    for index, item in enumerate(items):
        slot = obj.material_slots[index]
        slot.link = "OBJECT"
        slot.material = builder.build(item, ctx, catalog)


def extract_material_slots(
    obj: bpy.types.Object, element: Element, ctx: ExtractContext, builder: MaterialBuilder
) -> Element:
    """``element`` with its Materials list rebuilt from the object's filled slots, in slot order."""
    root = asset_root_of(obj)
    path = str(root.anno.asset.data_path) if root.anno.kind == kinds.ASSET else ""
    asset_dir = DataPath.of(path).parent if path else None
    items = tuple(builder.extract(s.material, ctx, asset_dir) for s in obj.material_slots if s.material is not None)
    if not items and not element.has_list(LIST_KEY):
        return element
    return element.with_items(LIST_KEY, items)
