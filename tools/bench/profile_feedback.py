"""Profile the feedback preview playback of a real building (default: the forum).

Run inside Blender (headless), from the repo root, with ANNO117_GAME_DIR set (the unit lookup needs assets.xml):
  blender -b --factory-startup --python-exit-code 1 -P tools/bench/profile_feedback.py -- \
      [--cfg <abs cfg>] [--frames 120] [--lod LOW|MEDIUM|HIGH] [--static] [--no-props]

Headless Blender doesn't draw, so this measures frame evaluation only (the frame handler plus the depsgraph:
armature poses, NLA and mesh deform); the viewport adds its drawing on top. Prints actor / mesh counts and ms per frame.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.dev_paths import add_game_dir_argument, bootstrap_blender

DEFAULT_CFG = "data/base/graphics/roman/buildings/public/forum/forum_01.cfg"


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cfg", default=None)
    add_game_dir_argument(parser, "--game-dir")
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--lod", default="HIGH", choices=("LOW", "MEDIUM", "HIGH"))
    parser.add_argument("--static", action="store_true", help="statue mode (Animate Units off)")
    parser.add_argument("--no-props", action="store_true", help="leave out the props units carry")
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])


def _play(scene: Any, frames: int) -> float:
    start = scene.frame_current
    t = time.perf_counter()
    for i in range(frames):
        scene.frame_set(start + 1 + i)
    return (time.perf_counter() - t) * 1000.0 / frames


def main() -> None:
    args = _args()
    bootstrap_blender()
    import bpy

    import anno117_tools

    anno117_tools.register()

    from anno117_tools.bridge.feedback import actor_builder, actor_driver
    from anno117_tools.bridge.services.import_service import ImportService

    cfg = Path(args.cfg) if args.cfg else Path(args.game_dir).joinpath(*DEFAULT_CFG.split("/"))
    root = ImportService(bpy.context).import_now(cfg)
    props = root.anno_feedback_preview
    props.unit_lod = args.lod
    props.animate = not args.static
    props.show_props = not args.no_props
    scene = bpy.context.scene
    t = time.perf_counter()
    actor_driver.show(bpy.context, root, True)
    actor_driver.show(bpy.context, root, False)  # headless the unit library builds synchronously: rebuild with units
    actor_driver.show(bpy.context, root, True)
    print(f"[prof] show {time.perf_counter() - t:.1f}s  lod={args.lod} static={args.static}")
    col = actor_builder.collection_of(root)
    objs = list(col.all_objects)
    meshes = [o for o in objs if o.type == "MESH"]
    verts = sum(len(o.data.vertices) for o in meshes)
    tools = [o for o in objs if o.get(actor_builder.VIS_KEY)]
    print(f"[prof] objects={len(objs)} meshes={len(meshes)} verts={verts} state-toggled parts={len(tools)}")
    for o in tools[:5]:
        print(f"[prof]   toggled {o.name} conditions={list(o[actor_builder.VIS_KEY])}")

    holders = [e["holder"] for s in actor_driver._states().values() for e in s["entries"]]
    scene.frame_set(1)
    print(f"[prof] units visible at frame 1: {sum(1 for h in holders if h.scale[0] > 0)}/{len(holders)}")
    _play(scene, 10)  # warm
    print(f"[prof] ms/frame: {_play(scene, args.frames):.1f}")
    shown = sum(1 for o in tools if o.scale.length > 0)
    print(f"[prof] toggled parts shown at frame {scene.frame_current}: {shown}")
    entries = [e for s in actor_driver._states().values() for e in s["entries"]]
    bits = 0
    for e in entries:
        for m in e["masks"]:
            bits |= m
    with_tool = [e for e in entries if e["toggles"] and any(m & 131072 for m in e["masks"])]
    print(f"[prof] mask bits used={bits:#x} actors with hammer state={len(with_tool)}")
    dyes = {o.get("anno_dye_variation") for o in meshes}
    with_attr = [
        m
        for m in bpy.data.materials
        if m.node_tree and any(n.bl_idname == "ShaderNodeAttribute" for n in m.node_tree.nodes)
    ]
    used = {s.material.name for o in meshes for s in o.material_slots if s.material}
    print(
        f"[prof] distinct dye values={len(dyes)} materials with dye attribute={len(with_attr)}"
        f" materials on actors={len(used)}"
    )


main()
