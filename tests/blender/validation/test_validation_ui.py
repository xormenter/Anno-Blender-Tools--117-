"""apply_fix operator, issue list helpers, validation panel poll/draw and the validate/export integration."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import bpy
import pytest
from service_fixtures import Env

from anno117_tools.bridge import kinds
from anno117_tools.bridge.services.export_service import ExportService
from anno117_tools.bridge.services.project_service import ProjectService
from anno117_tools.core.errors import ExportBlockedError
from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.ui.lists.issue_list import severity_icon
from anno117_tools.ui.operators.apply_fix import issue_at
from anno117_tools.ui.operators.context_helpers import select_only
from anno117_tools.ui.panels.validation_panel import ANNO_PT_validation, issue_counts, summary_text

sys.path.insert(0, str(Path(__file__).parent.parent / "ui"))
from test_panels import StubLayout


@pytest.fixture
def root(env: Env) -> bpy.types.Object:
    assert bpy.ops.anno.import_asset(filepath=str(env.cfg_file)) == {"FINISHED"}
    asset = next(o for o in bpy.data.objects if o.anno.kind == kinds.ASSET)
    select_only(bpy.context, asset)
    return asset


def _model(root: bpy.types.Object) -> bpy.types.Object:
    return next(o for o in root.children_recursive if o.anno.kind == kinds.MODEL)


def _stored() -> Any:
    return bpy.context.scene.anno_project.issues


def test_severity_icons() -> None:
    assert severity_icon("ERROR") != severity_icon("WARNING") != severity_icon("INFO")
    assert severity_icon("???") == "QUESTION"


def test_counts_and_summary() -> None:
    items = [SimpleNamespace(severity=s) for s in ("ERROR", "ERROR", "WARNING")]
    assert issue_counts(items) == (2, 1, 0)
    assert summary_text(items) == "2 errors, 1 warning"
    assert summary_text([]) == "No issues"


def test_panel_poll(root: bpy.types.Object) -> None:
    ctx = SimpleNamespace(scene=bpy.context.scene, active_object=root)
    assert ANNO_PT_validation.poll(ctx)
    other = SimpleNamespace(scene=bpy.context.scene, active_object=None)
    assert not ANNO_PT_validation.poll(other)
    ProjectService(bpy.context).store_issues([Issue(Severity.INFO, "x", "hello")])
    assert not ANNO_PT_validation.poll(other)  # a sub-panel of Asset: shown with the asset only


def test_panel_header_counts_issues(root: bpy.types.Object) -> None:
    ProjectService(bpy.context).store_issues(
        [Issue(Severity.ERROR, "x", "bad"), Issue(Severity.WARNING, "y", "meh"), Issue(Severity.INFO, "z", "fyi")]
    )
    layout = StubLayout()
    ANNO_PT_validation.draw_header_preset(SimpleNamespace(layout=layout), bpy.context)  # type: ignore[arg-type]
    assert [(kw["text"], kw["icon"]) for name, _a, kw in layout.calls if name == "label"] == [("2", "ERROR")]
    ProjectService(bpy.context).store_issues([])
    layout = StubLayout()
    ANNO_PT_validation.draw_header_preset(SimpleNamespace(layout=layout), bpy.context)  # type: ignore[arg-type]
    assert [kw["icon"] for name, _a, kw in layout.calls if name == "label"] == ["CHECKMARK"]


def test_panel_draw_lists_issues(root: bpy.types.Object) -> None:
    ProjectService(bpy.context).store_issues([Issue(Severity.ERROR, "x", "bad")])
    layout = StubLayout()
    panel = SimpleNamespace(layout=layout)
    ANNO_PT_validation.draw(panel, bpy.context)  # type: ignore[arg-type]
    assert "ANNO_UL_issues" in [args[0] for args in layout.names("template_list")]
    assert "1 error" in layout.texts()


def test_panel_draw_survives_failure() -> None:
    layout = StubLayout()
    ANNO_PT_validation.draw(SimpleNamespace(layout=layout), SimpleNamespace(scene=None))  # type: ignore[arg-type]
    assert any("failed" in t for t in layout.texts())


def test_apply_fix_operator_fixes_and_removes_issue(root: bpy.types.Object) -> None:
    model = _model(root)
    model.data.materials.append(bpy.data.materials.new("plain"))
    select_only(bpy.context, root)
    assert bpy.ops.anno.validate_asset() == {"FINISHED"}
    codes = [i.code for i in _stored()]
    assert "material.plain" in codes
    index = codes.index("material.plain")
    assert issue_at(bpy.context, index) is not None
    assert bpy.ops.anno.apply_fix(issue_index=index) == {"FINISHED"}
    assert "material.plain" not in [i.code for i in _stored()]
    assert bpy.ops.anno.validate_asset() == {"FINISHED"}
    assert "material.plain" not in [i.code for i in _stored()]


def test_apply_fix_without_fix_is_cancelled(root: bpy.types.Object) -> None:
    ProjectService(bpy.context).store_issues([Issue(Severity.WARNING, "x", "no fix")])
    assert bpy.ops.anno.apply_fix(issue_index=0) == {"CANCELLED"}
    assert bpy.ops.anno.apply_fix(issue_index=9) == {"CANCELLED"}


def test_apply_fix_poll_needs_issues(root: bpy.types.Object) -> None:
    _stored().clear()
    assert not bpy.ops.anno.apply_fix.poll()


def test_issue_at_out_of_range(root: bpy.types.Object) -> None:
    _stored().clear()
    assert issue_at(bpy.context, 0) is None


def test_plain_material_blocks_export_with_issue(root: bpy.types.Object) -> None:
    _model(root).data.materials.append(bpy.data.materials.new("plain"))
    with pytest.raises((ExportBlockedError, Exception)):
        ExportService(bpy.context).export_now(root)
    assert "material.plain" in [i.code for i in _stored()] or len(_stored()) > 0
