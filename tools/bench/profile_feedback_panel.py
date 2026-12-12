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
    parser.add_argument("--all-panels", action="store_true", help="time every ANNO_PT_* panel per active object")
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
    if args.all_panels:
        _all_panels(bpy, root, group, args)
        return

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


def _all_panels(bpy: Any, root: Any, group: Any, args: argparse.Namespace) -> None:
    """Time each ANNO_PT_* panel (poll + draw, every sub-section open) with root, feedback group and a mesh active."""
    ours = (c for c in bpy.types.Panel.__subclasses__() if c.__name__.startswith("ANNO_PT_"))
    panels = sorted(ours, key=lambda c: c.__name__)
    mesh = next((o for o in root.children_recursive if o.type == "MESH"), None)
    actives = {"root": root, "feedback": group, "mesh": mesh}
    worst: list[tuple[float, str]] = []
    for label, active in actives.items():
        if active is None:
            continue
        context = _Context(bpy.context, active)
        for o in bpy.context.view_layer.objects:
            o.select_set(o == active)
        bpy.context.view_layer.objects.active = active
        total = 0.0
        for cls in panels:
            holder = _holder(cls)

            def once(cls: Any = cls, holder: Any = holder, context: Any = context) -> bool:
                poll = getattr(cls, "poll", None)
                if poll is not None and not poll(context):
                    return False
                if hasattr(cls, "draw_header"):
                    cls.draw_header(holder, context)
                cls.draw(holder, context)
                return True

            try:
                for _ in range(3):
                    shown = once()
                t = time.perf_counter()
                for _ in range(args.draws):
                    once()
                ms = (time.perf_counter() - t) * 1000.0 / args.draws
            except Exception as exc:
                print(f"[{label}] {cls.__name__}: error {exc!r}")
                continue
            total += ms
            worst.append((ms, f"{label}:{cls.__name__}"))
            print(f"[{label}] {cls.__name__:28s} {'shown' if shown else 'hidden'} {ms:8.3f} ms")
        print(f"[{label}] TOTAL {total:.3f} ms/redraw")
    worst.sort(reverse=True)
    for _ms, name in [w for w in worst if "ANNO_PT_element" not in w[1]][:3]:
        label, cname = name.split(":")
        context = _Context(bpy.context, actives[label])
        cls = getattr(bpy.types, cname)
        holder = _holder(cls)
        print(f"===== {name}")
        profiler = cProfile.Profile()
        profiler.enable()
        for _ in range(args.draws):
            cls.draw(holder, context)
        profiler.disable()
        out = io.StringIO()
        pstats.Stats(profiler, stream=out).sort_stats("cumulative").print_stats(args.top)
        print(out.getvalue())


def _holder(cls: Any) -> Any:
    """A stand-in ``self`` for a Panel: layout is the stub, anything else resolves on the panel class."""

    class _H:
        layout = _Stub()
        bl_idname = cls.__name__

        def __getattr__(self, name: str) -> Any:
            value = getattr(cls, name)
            return value.__get__(self) if hasattr(value, "__get__") and callable(value) else value

    return _H()


main()
