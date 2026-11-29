"""AssetMapper: the ASSET root object of an imported asset (not in MAPPERS; called by the services)."""

from __future__ import annotations

import dataclasses
import logging
from typing import TYPE_CHECKING

import bpy

from ...core.domain.asset_document import AssetDocument, FileType, FloatStyle, ModelAsset
from ...core.domain.data_path import DataPath
from ...core.domain.element import Element
from ...core.errors import WriteError
from ...core.geometry.coordinate_system import COORD_VERSION
from ...core.infra.text_escape import escape, unescape
from ...core.validation.issue import Severity
from .. import kinds
from .bone_link import apply_bone_link, find_bone_link
from .bounds_inputs import bounds_inputs_hash
from .condition_state import apply_color, element_objects
from .new_elements import new_main_element

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

log = logging.getLogger(__name__)

SCHEMA_VERSION: int = 1


class AssetMapper:
    MAIN_OBJECT_LISTS: tuple[str, ...] = (
        "Models",
        "Clothes",
        "Files",
        "Particles",
        "Lights",
        "Decals",
        "Collisions",
    )

    def build_asset(self, asset: ModelAsset, ctx: BuildContext) -> bpy.types.Object:
        """Create the ASSET root, its part objects and the Info / Feedback groups."""
        cfg = asset.graphics.root
        items = cfg.items("Config")
        root = bpy.data.objects.new(ctx.unique_name(asset.data_path.stem), None)
        root.empty_display_type = "PLAIN_AXES"
        ctx.link(root)
        root.anno.kind = kinds.ASSET
        props = root.anno.asset
        props.data_path = asset.data_path.text
        props.float_style = asset.graphics.float_style.value
        props.preamble = escape(asset.graphics.preamble)
        props.schema_version = SCHEMA_VERSION
        props.coord_version = COORD_VERSION
        props.export_cfg = True
        props.export_ifo = asset.info is not None
        props.export_fc = asset.feedback is not None

        if items:
            main = items[0]
        else:
            main = new_main_element(ctx.registry)
            ctx.add_issue(Severity.WARNING, "asset.no_main", "The cfg has no MAIN config; created an empty one")
        if len(items) > 1:
            ctx.store(cfg.with_items("Config", items[1:]), props.cfg_root)
        else:
            ctx.store(cfg, props.cfg_root, skip_lists=("Config",))
        lists = tuple(key for key in self.MAIN_OBJECT_LISTS if main.has_list(key))
        props.source_hash = bounds_inputs_hash(main)
        ctx.store(main, root.anno.element, skip_lists=self.MAIN_OBJECT_LISTS)
        ctx.objects_by_uid[main.uid] = root
        ctx.build_children(main, root, lists)
        self._link_bones(main, lists, ctx)
        for obj in element_objects(root):  # the base state's viewport colours (14 §3.2)
            apply_color(obj, 0)

        if asset.info is not None:
            props.info_float_style = asset.info.float_style.value
            ctx.mappers.get("IFO_FILE").build(asset.info.root, root, ctx)
        if asset.feedback is not None:
            props.fc_float_style = asset.feedback.float_style.value
            ctx.mappers.get("FC_FILE").build(asset.feedback.root, root, ctx)
        return root

    @staticmethod
    def _link_bones(main: Element, lists: tuple[str, ...], ctx: BuildContext) -> None:
        """Post-build hook (T28): parent every part with a BONELINK_TRANSFORM to its bone."""
        models = [ctx.objects_by_uid.get(item.uid) for item in main.items("Models")]
        for key in lists:
            for item in main.items(key):
                obj = ctx.objects_by_uid.get(item.uid)
                if obj is None or find_bone_link(item) is None:
                    continue
                try:
                    apply_bone_link(obj, item, models, ctx)
                except Exception:
                    log.exception("bone link of %s failed", item.uid)
                    ctx.add_issue(Severity.WARNING, "bonelink.failed", f"Bone link of {obj.name} failed", uid=item.uid)

    def extract_asset(self, root: bpy.types.Object, ctx: ExtractContext) -> ModelAsset:
        """Rebuild the ModelAsset from the scene tree below ``root``. Failures raise (export is blocked)."""
        props = root.anno.asset
        main = ctx.load(root.anno.element)
        main = ctx.extract_children(root, main, self.MAIN_OBJECT_LISTS)
        main = dataclasses.replace(main, uid=ctx.uid_of(root))
        cfg_root = ctx.load(props.cfg_root)
        others = cfg_root.items("Config")
        cfg_root = cfg_root.with_items("Config", (main, *others))
        graphics = AssetDocument(FileType.CFG, cfg_root, FloatStyle(props.float_style), unescape(str(props.preamble)))
        info = self._extract_group(root, ctx, kinds.INFO_GROUP, "IFO_FILE", bool(props.export_ifo))
        feedback = self._extract_group(root, ctx, kinds.FEEDBACK_GROUP, "FC_FILE", bool(props.export_fc))
        return ModelAsset(
            data_path=DataPath.of(str(props.data_path)),
            graphics=graphics,
            info=None if info is None else AssetDocument(FileType.IFO, info, FloatStyle(props.info_float_style)),
            feedback=None
            if feedback is None
            else AssetDocument(FileType.FC, feedback, FloatStyle(props.fc_float_style)),
        )

    @staticmethod
    def _extract_group(
        root: bpy.types.Object, ctx: ExtractContext, kind: str, spec: str, enabled: bool
    ) -> Element | None:
        if not enabled:
            return None
        group = next((child for child in root.children if child.anno.kind == kind), None)
        if group is None:
            return None
        try:
            element = ctx.mappers.get(spec).extract(group, ctx)
        except WriteError:
            raise
        except Exception as exc:
            log.exception("extracting %s of %s failed", spec, root.name)
            raise WriteError(f"cannot extract {spec}: {exc}", uid=str(group.anno.element.uid)) from exc
        return dataclasses.replace(element, uid=ctx.uid_of(group))
