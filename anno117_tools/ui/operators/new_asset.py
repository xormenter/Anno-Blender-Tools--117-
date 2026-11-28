"""anno.new_asset: an empty asset (root Empty) with optional Info and Feedback groups."""

import logging

import bpy
from bpy.props import BoolProperty, StringProperty

from ...bridge.mapping.asset_mapper import AssetMapper
from ...bridge.mapping.new_elements import new_main_element, new_part
from ...core.domain.asset_document import AssetDocument, FileType, FloatStyle, ModelAsset
from ...core.domain.data_path import DataPath
from ...core.domain.element import ChildList, Element
from ...core.domain.uid import new_uid
from ..menus.menu_item import MenuItem
from .context_helpers import build_context, schema_registry, select_only

log = logging.getLogger(__name__)

DEFAULT_FOLDER = "data/base/graphics"


class ANNO_OT_new_asset(bpy.types.Operator):
    bl_idname = "anno.new_asset"
    bl_label = "New Anno Asset"
    bl_description = "Create an empty Anno asset at the 3D cursor"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    asset_name: StringProperty(name="Name", default="NewAsset")
    with_info: BoolProperty(name="Info Group", default=True)
    with_feedback: BoolProperty(name="Feedback Group", default=False)

    def execute(self, context: bpy.types.Context) -> set[str]:
        ctx = None
        collection = None
        try:
            name = self.asset_name.strip() or "NewAsset"
            registry = schema_registry()
            main = new_main_element(registry)
            cfg_root = Element(
                spec=registry.root_spec(FileType.CFG).name,
                uid=new_uid(),
                lists=(ChildList("Config", (main,)),),
                order=("Config",),
            )
            info = new_part(registry, "IFO_FILE", with_transformer=False) if self.with_info else None
            feedback = new_part(registry, "FC_FILE", with_transformer=False) if self.with_feedback else None
            asset = ModelAsset(
                data_path=DataPath.of(f"{DEFAULT_FOLDER}/{name}/{name}.cfg"),
                graphics=AssetDocument(FileType.CFG, cfg_root, FloatStyle.SHORTEST),
                info=None if info is None else AssetDocument(FileType.IFO, info, FloatStyle.SHORTEST),
                feedback=None if feedback is None else AssetDocument(FileType.FC, feedback, FloatStyle.SHORTEST),
            )
            collection = bpy.data.collections.new(name)
            context.scene.collection.children.link(collection)
            ctx = build_context(context, None)
            ctx.collection = collection
            root = AssetMapper().build_asset(asset, ctx)
            ctx.resolve_refs()
            root.location = context.scene.cursor.location
            select_only(context, root)
            self.report({"INFO"}, f"Created {root.name}")
            return {"FINISHED"}
        except Exception:
            log.exception("creating a new asset failed")
            if ctx is not None:
                ctx.remove_created()
            if collection is not None:
                bpy.data.collections.remove(collection)
            self.report({"ERROR"}, "Could not create the asset (see log)")
            return {"CANCELLED"}


MENU_ITEMS = (MenuItem("ADD", "anno.new_asset", "New Asset", "OUTLINER_OB_EMPTY", 5),)
BPY_CLASSES = (ANNO_OT_new_asset,)
REGISTER_PRIORITY = 30
