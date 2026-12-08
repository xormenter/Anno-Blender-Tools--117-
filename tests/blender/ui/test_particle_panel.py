"""Particle panel (Element > Particle): poll, sections, unsaved note, error guard; the unsaved-.rdp rule and jumps."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import bpy

from anno117_tools.bridge.particles.particle_editing import unsaved_edits
from anno117_tools.bridge.validation.bridge_rules import CODES
from anno117_tools.bridge.validation.particle_edit_rule import CODE, check_unsaved_particles
from anno117_tools.ui.operators.context_helpers import select_only
from anno117_tools.ui.operators.sidebar_tab import show_sidebar_tab
from anno117_tools.ui.panels.particle_panel import ANNO_PT_particle

from .test_feedback_panels import Stub
from .test_particle_files import _import


def _draw(owner: Any) -> Stub:
    panel = SimpleNamespace(layout=Stub())
    context = SimpleNamespace(active_object=owner, scene=bpy.context.scene, preferences=bpy.context.preferences)
    ANNO_PT_particle.draw(panel, context)  # type: ignore[arg-type]
    return panel.layout


def test_poll_only_for_a_loaded_effect(tmp_path: Path) -> None:
    owner = _import(tmp_path)
    assert ANNO_PT_particle.poll(SimpleNamespace(active_object=owner))  # type: ignore[arg-type]
    assert not ANNO_PT_particle.poll(SimpleNamespace(active_object=None))  # type: ignore[arg-type]
    plain = bpy.data.objects.new("not_a_particle", None)
    assert not ANNO_PT_particle.poll(SimpleNamespace(active_object=plain))  # type: ignore[arg-type]
    assert ANNO_PT_particle.bl_parent_id == "ANNO_PT_element" and ANNO_PT_particle.bl_label == "Particle"
    bpy.data.objects.remove(plain)


def test_draw_sections_and_buttons(tmp_path: Path) -> None:
    owner = _import(tmp_path)
    layout = _draw(owner)
    texts = layout.texts()
    assert {"Timing", "Whole Effect", "Texture", "Particle Material 1", "Save .rdp", "Revert"} <= set(texts)
    assert "Playback" not in texts and not any("Export" in t for t in texts)
    assert not any(t.startswith("Unsaved") for t in texts)
    assert [name for name, _kw in layout.calls].count("panel") == len(owner.anno.particle.materials)


def test_draw_says_unsaved_after_an_edit(tmp_path: Path) -> None:
    owner = _import(tmp_path)
    owner.anno.particle.size = 2.0
    assert "Unsaved: Save .rdp to keep the changes" in _draw(owner).texts()


def test_draw_survives_a_broken_context() -> None:
    panel = SimpleNamespace(layout=Stub())
    ANNO_PT_particle.draw(panel, SimpleNamespace(active_object=None))  # type: ignore[arg-type]
    assert "Particle panel failed, see the log" in panel.layout.texts()


def test_unsaved_rule_and_export_helper(tmp_path: Path) -> None:
    owner = _import(tmp_path)
    ctx = SimpleNamespace(context=bpy.context)
    assert CODE in CODES
    assert not list(check_unsaved_particles(owner, [owner], ctx)) and not unsaved_edits([owner], bpy.context)
    owner.anno.particle.spread = 3.0
    issues = list(check_unsaved_particles(owner, [owner], ctx))
    assert [i.code for i in issues] == [CODE] and owner.name in issues[0].message
    assert unsaved_edits([owner], bpy.context) == [owner]
    assert not list(check_unsaved_particles(owner, [owner], SimpleNamespace()))  # no context: silent


def test_show_element_selects_and_falls_back_without_a_sidebar(tmp_path: Path) -> None:
    owner = _import(tmp_path)
    other = bpy.data.objects.new("other_for_jump", None)
    bpy.context.scene.collection.objects.link(other)
    select_only(bpy.context, other)
    assert not show_sidebar_tab(SimpleNamespace(screen=None), "Anno")
    assert bpy.ops.anno.show_element(name=owner.name, tab="Anno") == {"FINISHED"}
    assert bpy.context.view_layer.objects.active is owner and not other.select_get()
    assert bpy.ops.anno.show_element(name="no such object") == {"CANCELLED"}
    bpy.data.objects.remove(other)
