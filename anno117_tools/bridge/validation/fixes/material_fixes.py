"""Material fix-it: turn plain Blender materials into Anno PBR materials."""

from __future__ import annotations

import logging
from collections.abc import Callable
from types import SimpleNamespace
from typing import TYPE_CHECKING

import bpy

from ....core.domain.element import Element, FieldValue
from ....core.schema.schema_registry import SchemaRegistry
from ...mapping.element_store import store_element
from ...mapping.new_elements import new_part
from ...materials.preview_node_group_factory import PreviewNodeGroupFactory
from ...properties.field_access import find_field
from ..bridge_rules import has_anno_material, slot_materials
from ._objects import object_of

if TYPE_CHECKING:
    from bpy.types import Context, Material

    from ....core.validation.issue import Issue

log = logging.getLogger(__name__)

PBR_SHADER_ID = 8  # model_pbr
PBR_VERTEX_FORMAT = "P4h_N4b_G4b_B4b_T2h"
DIFFUSE_KEY = "cModelDiffTex"


def base_color_image(mat: Material) -> bpy.types.Image | None:
    """The image feeding the Principled base colour, else the first image node, else None."""
    tree = mat.node_tree
    if tree is None:
        return None
    for node in tree.nodes:
        if node.type == "BSDF_PRINCIPLED" and node.inputs["Base Color"].is_linked:
            source = node.inputs["Base Color"].links[0].from_node
            if source.type == "TEX_IMAGE" and source.image is not None:
                return source.image  # type: ignore[no-any-return]
    for node in tree.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None:
            return node.image  # type: ignore[no-any-return]
    return None


def pbr_element(registry: SchemaRegistry, name: str, color: tuple[float, float, float], textured: bool) -> Element:
    """A fresh MATERIAL element for the PBR shader with a diffuse colour (and an empty diffuse texture path)."""
    overrides = [
        FieldValue("ShaderID", PBR_SHADER_ID),
        FieldValue("VertexFormat", PBR_VERTEX_FORMAT),
        FieldValue("NumBonesPerVertex", 0),
        FieldValue("Common [ModelCommon]", "Common [ModelCommon]"),
        FieldValue("DIFFUSE_ENABLED", 1),
        FieldValue("cDiffuseColor", color),
    ]
    if textured:
        overrides.append(FieldValue(DIFFUSE_KEY, ""))
    return new_part(registry, "MATERIAL", name, tuple(overrides), with_transformer=False)


def convert_material(mat: Material, registry: SchemaRegistry) -> None:
    """Replace the (plain) ``mat`` by an Anno PBR material in place; its colour and base colour image are kept."""
    image = base_color_image(mat)
    color = (float(mat.diffuse_color[0]), float(mat.diffuse_color[1]), float(mat.diffuse_color[2]))
    element = pbr_element(registry, mat.name, color, image is not None)
    store_element(element, mat.anno.element, SimpleNamespace(registry=registry, defer_ref=lambda *a, **k: None))  # type: ignore[arg-type]
    if image is not None:
        item = find_field(mat.anno.element.fields, DIFFUSE_KEY)
        if item is not None:
            item.image = image
    mat.anno.generated_tree = True
    try:
        PreviewNodeGroupFactory().rebuild(mat)
    except Exception:
        log.exception("preview tree of converted material %s failed", mat.name)


def convert_pbr(context: Context, issue: Issue) -> None:
    """Convert every plain material in the slots of the issue's object."""
    from ...services.project_service import ProjectService

    obj = object_of(context, issue)
    registry = ProjectService(context).registry()
    for mat in slot_materials(obj):
        if not has_anno_material(mat):
            convert_material(mat, registry)


FIXES: dict[str, Callable[[Context, Issue], None]] = {"material.convert_pbr": convert_pbr}
