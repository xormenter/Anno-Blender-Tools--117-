"""anno.validate_asset: extract the active asset and run the validation rules (nothing is written)."""

import logging
from pathlib import Path

import bpy

from ...bridge import kinds
from ...bridge.mapping.asset_mapper import AssetMapper
from ...bridge.mapping.extract_context import ExtractContext
from ...bridge.services.project_service import ProjectService
from ...bridge.validation.bridge_rules import run_bridge_rules
from ...core.validation.issue import Severity
from ...core.validation.validation_target import ValidationTarget
from ...core.validation.validator import Validator
from ..menus.menu_item import MenuItem
from .context_helpers import active_asset

log = logging.getLogger(__name__)


class ANNO_OT_validate_asset(bpy.types.Operator):
    bl_idname = "anno.validate_asset"
    bl_label = "Validate Anno Asset"
    bl_description = "Check the active asset for problems without exporting"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if active_asset(context) is None:
            cls.poll_message_set("Select an Anno asset")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            root = active_asset(context)
            assert root is not None
            project = ProjectService(context)
            ctx = ExtractContext(
                registry=project.registry(),
                mappers=project.mappers(),
                settings=project.settings,
                depsgraph=context.evaluated_depsgraph_get(),
            )
            asset = AssetMapper().extract_asset(root, ctx)
            target = ValidationTarget(
                asset=asset,
                registry=project.registry(),
                mod_root=project.mod_root or Path(),
                game_dir=project.game_dir,
                known_guids=project.known_guids(),
            )
            issues = [*ctx.issues, *Validator.discover().run(target), *run_bridge_rules(root, project)]
            project.store_issues(issues)
            errors = sum(1 for i in issues if i.severity == Severity.ERROR)
            warnings = sum(1 for i in issues if i.severity == Severity.WARNING)
            self.report({"WARNING" if errors or warnings else "INFO"}, f"{errors} error(s), {warnings} warning(s)")
            return {"FINISHED"}
        except Exception as exc:
            log.exception("validation failed")
            self.report({"ERROR"}, f"Validation failed: {exc}")
            return {"CANCELLED"}


MENU_ITEMS = (
    MenuItem(
        "OBJECT_CONTEXT",
        "anno.validate_asset",
        "Validate Anno Asset",
        "CHECKMARK",
        20,
        tuple(k for k in kinds.ALL_KINDS if k != kinds.NONE),
    ),
)
BPY_CLASSES = (ANNO_OT_validate_asset,)
REGISTER_PRIORITY = 30
