"""Operators: generate bounding boxes and build blocker from the asset's models."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import bpy
from bpy.props import BoolProperty, EnumProperty

from ...bridge import kinds
from ...bridge.services import info_generator_service as svc
from ..menus.menu_item import MenuItem

if TYPE_CHECKING:
    from bpy.types import Context, Object

log = logging.getLogger(__name__)


def _asset_root(context: Context) -> Object | None:
    obj = context.active_object
    while obj is not None and obj.anno.kind != kinds.ASSET:
        obj = obj.parent
    return obj


class ANNO_OT_generate_bounding_boxes(bpy.types.Operator):
    """Create or update the BoundingBox and MeshBoundingBox from the models"""

    bl_idname = "anno.generate_bounding_boxes"
    bl_label = "Generate Bounding Boxes"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    include_subfiles: BoolProperty(name="Include Sub-files", default=False)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: Context) -> bool:
        return _asset_root(context) is not None

    def execute(self, context: Context) -> set[str]:
        root = _asset_root(context)
        if root is None:
            return {"CANCELLED"}
        try:
            boxes = svc.generate_bounding_boxes(root, self.include_subfiles)
        except Exception as exc:
            log.exception("generate bounding boxes failed for %s", root.name)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Generated {len(boxes)} bounding boxes")
        return {"FINISHED"}


class ANNO_OT_generate_build_blocker(bpy.types.Operator):
    """Create or update the build blocker from the footprint of the models"""

    bl_idname = "anno.generate_build_blocker"
    bl_label = "Generate Build Blocker"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    mode: EnumProperty(  # type: ignore[valid-type]
        name="Mode",
        items=(("hull", "Convex Hull", "Hull of the footprint"), ("aabb", "Bounding Box", "Rectangle around it")),
        default="hull",
    )

    @classmethod
    def poll(cls, context: Context) -> bool:
        return _asset_root(context) is not None

    def execute(self, context: Context) -> set[str]:
        root = _asset_root(context)
        if root is None:
            return {"CANCELLED"}
        try:
            obj = svc.generate_build_blocker(root, "aabb" if self.mode == "aabb" else "hull")
        except Exception as exc:
            log.exception("generate build blocker failed for %s", root.name)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Generated {obj.name}")
        return {"FINISHED"}


BPY_CLASSES: tuple[type, ...] = (ANNO_OT_generate_bounding_boxes, ANNO_OT_generate_build_blocker)
REGISTER_PRIORITY = 30
_INFO_TARGETS = (kinds.ASSET, kinds.INFO_GROUP, *sorted(kinds.INFO_KINDS))
MENU_ITEMS = (
    MenuItem(
        "OBJECT_CONTEXT",
        "anno.generate_bounding_boxes",
        "Generate Bounding Boxes",
        icon="MESH_CUBE",
        order=50,
        kinds=_INFO_TARGETS,
    ),
    MenuItem(
        "OBJECT_CONTEXT",
        "anno.generate_build_blocker",
        "Generate Build Blocker",
        icon="MESH_PLANE",
        order=51,
        kinds=_INFO_TARGETS,
    ),
)
