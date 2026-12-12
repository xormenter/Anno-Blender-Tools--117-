"""Profile the Python cost of drawing the Feedback panel (and its Simulation sub-panel) of a real building.

Run inside Blender (headless), from the repo root, with ANNO117_GAME_DIR set:
  blender -b --factory-startup --python-exit-code 1 -P tools/bench/profile_feedback_panel.py -- \
      [--cfg <abs cfg>] [--draws 200] [--step N] [--top 30]

Headless Blender has no UI, so the panels draw into a recording stub layout: this measures the add-on's own Python
work per redraw (the sidebar redraws every frame during playback), not Blender's widget layout on top of it.
"""

from __future__ import annotations

import argparse
import cProfile
import io
import pstats
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.dev_paths import add_game_dir_argument, bootstrap_blender

DEFAULT_CFG = "data/base/graphics/roman/buildings/public/forum/forum_01.cfg"


class _Stub:
    """Accepts every UILayout call; ``panel`` returns (header, body) like the real one."""

    def __getattr__(self, _name: str) -> Any:
        return self

    def __setattr__(self, _name: str, _value: Any) -> None:
        return None

    def __call__(self, *_args: Any, **_kwargs: Any) -> Any:
        return self

    def panel(self, *_args: Any, **_kwargs: Any) -> tuple[Any, Any]:
        return self, self

    def __bool__(self) -> bool:
        return True


class _Context:
    """bpy.context with the asset's feedback group as the active object and no running playback."""

    def __init__(self, base: Any, active: Any) -> None:
        self._base = base
        self.active_object = active
        self.screen = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self._base, name)


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cfg", default=None)
    add_game_dir_argument(parser, "--game-dir")
    parser.add_argument("--draws", type=int, default=200)
    parser.add_argument("--step", type=int, default=-1, help="sub_elements index of the step to edit (-1: first)")
    parser.add_argument("--top", type=int, default=30)
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])


def main() -> None:
    args = _args()
    bootstrap_blender()
    import bpy

    import anno117_tools

    anno117_tools.register()

    from anno117_tools.bridge.feedback import actor_driver
    from anno117_tools.bridge.feedback.feedback_edit_state import edit_props
    from anno117_tools.bridge.feedback.feedback_nodes import STEP, find_feedback_group
    from anno117_tools.bridge.services.import_service import ImportService
    from anno117_tools.ui.panels.feedback_panel import ANNO_PT_feedback
    from anno117_tools.ui.panels.simulation_panel import ANNO_PT_simulation

    cfg = Path(args.cfg) if args.cfg else Path(args.game_dir).joinpath(*DEFAULT_CFG.split("/"))
    root = ImportService(bpy.context).import_now(cfg)
    group = find_feedback_group(root)
    if group is None:
        raise SystemExit(f"{cfg} has no feedback group")
    subs = group.anno.element.sub_elements
    step = args.step if args.step >= 0 else next((i for i, s in enumerate(subs) if str(s.spec) == STEP), 0)
    edit_props(group).step_index = step
    actor_driver.show(bpy.context, root, True)
    print(f"[panel] sub_elements={len(subs)} step={step} ({subs[step].spec if len(subs) > step else '-'})")

    context = _Context(bpy.context, group)

    def draw_all() -> None:
        for cls in (ANNO_PT_feedback, ANNO_PT_simulation):
            holder = type("P", (), {"layout": _Stub()})()
            cls.draw(holder, context)

    for _ in range(5):  # warm caches
        draw_all()
    t = time.perf_counter()
    for _ in range(args.draws):
        draw_all()
    ms = (time.perf_counter() - t) * 1000.0 / args.draws
    print(f"[panel] ms/draw: {ms:.3f}")
    profiler = cProfile.Profile()
    profiler.enable()
    for _ in range(args.draws):
        draw_all()
    profiler.disable()
    out = io.StringIO()
    pstats.Stats(profiler, stream=out).sort_stats("cumulative").print_stats(args.top)
    print(out.getvalue())


main()
