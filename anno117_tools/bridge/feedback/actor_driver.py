"""Drive the feedback actors: NLA clips, frame handler, preview range, debounced re-sim (16 §3.5, §4).

Per frame the handler is O(actors): a binary search into the actor's cached start array, one location / rotation /
scale write and the visibility. No ``bpy.ops``. The state lives in ``bpy.app.driver_namespace``.
"""

from __future__ import annotations

import logging
import math
import random
from bisect import bisect_right
from collections.abc import Callable
from typing import Any

import bpy
from bpy.app.handlers import persistent

from ...core.feedback.sim_result import SimResult
from ...core.game_data.condition_catalog import ConditionCatalog
from ...core.sequences.playback_plan import PlaybackPlan
from .. import kinds
from ..animation import preview_driver
from ..animation.animation_loader import DURATION, clip_action, load_clip, scene_fps
from ..animation.preview_driver import FIRST_FRAME, plan_of
from ..animation.sequence_rows import asset_sequences, model_clips
from ..mapping.condition_state import unsigned
from ..timer_registry import add_timer, cancel_timers
from . import actor_builder
from .feedback_model import read_configs
from .feedback_nodes import find_feedback_group
from .feedback_services import cached_result, clear_cache, simulate

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 62
TRACK = "anno_feedback"
DEBOUNCE = 0.15
_STATE_KEY = "anno117_feedback_driver"
_MARK = "_anno_feedback_handler"
_KINDS = frozenset({kinds.DUMMY, kinds.DUMMY_GROUP, kinds.FEEDBACK_GROUP, kinds.FEEDBACK_SPLINE})


def _states() -> dict[str, dict[str, Any]]:
    namespace = bpy.app.driver_namespace
    states = namespace.get(_STATE_KEY)
    if not isinstance(states, dict):
        states = {}
        namespace[_STATE_KEY] = states
    return states  # type: ignore[no-any-return]


def _state(root_name: str) -> dict[str, Any]:
    return _states().setdefault(root_name, {"entries": [], "shown": False, "pending": False, "result": None})  # type: ignore[no-any-return]


def _root(name: str) -> Any:
    root = bpy.data.objects.get(name)
    return root if root is not None and str(root.anno.kind) == kinds.ASSET else None


# --------------------------------------------------------------------------------------------- preview range
def _window_seconds(root: Any, result: SimResult) -> float:
    seconds = result.window
    if str(root.anno.asset.active_sequence_uid):
        plan = plan_of(root)
        if plan is not None:
            seconds = max(seconds, plan.cycle)
    return seconds


def _sync_range(root: Any, scene: Any, seconds: float) -> None:
    props = root.anno_feedback_preview
    if not props.range_saved:
        props.range_use = bool(scene.use_preview_range)
        props.range_start = int(scene.frame_preview_start)
        props.range_end = int(scene.frame_preview_end)
        props.range_saved = True
        props.range_synced = True
        props.range_last_start = props.range_last_end = 0
    if props.range_last_end and (
        not scene.use_preview_range
        or scene.frame_preview_start != props.range_last_start
        or scene.frame_preview_end != props.range_last_end
    ):
        props.range_synced = False  # the user took the range over; "Fit range" gives it back
    if not props.range_synced:
        return
    start, end = FIRST_FRAME, FIRST_FRAME + max(round(seconds * scene_fps(scene)), 1)
    scene.use_preview_range = True
    scene.frame_preview_start = start
    scene.frame_preview_end = end
    props.range_last_start, props.range_last_end = start, end


def _restore_range(root: Any, scene: Any) -> None:
    props = root.anno_feedback_preview
    if not props.range_saved:
        return
    scene.use_preview_range = True  # the start / end only read back (and stick) while the range is in use
    scene.frame_preview_end = int(props.range_end)
    scene.frame_preview_start = int(props.range_start)
    scene.use_preview_range = bool(props.range_use)
    props.range_saved = False
    props.range_last_start = props.range_last_end = 0


# ------------------------------------------------------------------------------------------------ NLA clips
class _StripCache:
    """Lookups shared by every actor of one ``apply``: actors of the same unit share its sequences, plans, clip lists
    and Actions (the actor objects are copies of the unit's objects, so their clip configs are the same). Without it
    each actor re-parsed the unit's sequences from the element properties (seconds per building)."""

    __slots__ = ("actions", "clips", "fps", "fs", "plans", "sequences")

    def __init__(self, fs: Any, fps: float) -> None:
        self.fs = fs
        self.fps = fps
        self.sequences: dict[str, dict[int, Any]] = {}
        self.plans: dict[tuple[str, int], PlaybackPlan | None] = {}
        self.clips: dict[tuple[str, str], list[tuple[str, float, int]]] = {}
        self.actions: dict[tuple[str, str, int], Any] = {}

    def model_clips(self, cfg: str, model: Any) -> list[tuple[str, float, int]]:
        key = (cfg, str(model.get(actor_builder.SOURCE_KEY, model.name)))
        found = self.clips.get(key)
        if found is None:
            found = self.clips[key] = model_clips(model)
        return found

    def action(self, cfg: str, model: Any, position: int, load: bool) -> Any:
        """The Action of clip ``position`` of ``model`` (loaded from the game files when ``load``)."""
        key = (cfg, str(model.get(actor_builder.SOURCE_KEY, model.name)), position)
        if key in self.actions:
            return self.actions[key]
        action = clip_action(model, position, self.fps)
        if action is None and load and self.fs is not None:
            try:
                action = load_clip(model, position, self.fs, self.fps)
            except Exception as exc:
                log.warning("clip %d of %s: %s", position, model.name, exc)
        self.actions[key] = action
        return action


def _clip_info(
    cache: _StripCache, cfg: str, objects: dict[str, Any]
) -> Callable[[str, int], tuple[float, float, int] | None]:
    def info(target: str, position: int) -> tuple[float, float, int] | None:
        model = objects.get(target)
        if model is None or model.type != "ARMATURE":
            return None
        clips = cache.model_clips(cfg, model)
        if not 0 <= position < len(clips):
            return None
        action = cache.action(cfg, model, position, True)
        if action is None:
            return None
        return float(action.get(DURATION, 0.0)), clips[position][1], clips[position][2]

    return info


def _clear_strips(made: dict[str, Any]) -> None:
    for obj in made["parts"]:
        data = obj.animation_data
        if data is not None:
            for track in [t for t in data.nla_tracks if t.name.startswith(TRACK)]:
                data.nla_tracks.remove(track)


def _file_system(context: Any) -> Any:
    try:
        from ..services.project_service import ProjectService

        return ProjectService(context).file_system()
    except Exception:
        log.warning("no game folder: feedback actors are not animated", exc_info=True)
        return None


def _unit_sequences(context: Any, cache: _StripCache, cfg: str) -> dict[int, Any]:
    """The sequences of the unit library entry of ``cfg`` by sequence id (first wins), cached per apply."""
    found = cache.sequences.get(cfg)
    if found is not None:
        return found
    found = {}
    unit = actor_builder.unit_collection(context, cfg)
    unit_root = None if unit is None else next((o for o in unit.all_objects if str(o.anno.kind) == kinds.ASSET), None)
    if unit_root is not None:
        for sequence in asset_sequences(unit_root):
            found.setdefault(sequence.sequence_id, sequence)
    cache.sequences[cfg] = found
    return found


def _build_strips(context: Any, timeline: Any, made: dict[str, Any], cache: _StripCache) -> None:
    _clear_strips(made)
    if not made["src"]:
        return
    cfg = timeline.unit_cfg
    info = _clip_info(cache, cfg, made["src"])
    names = ConditionCatalog.fallback()
    fps = cache.fps
    for segment in timeline.segments:
        sid = segment.sequence_id
        if sid < 0:
            continue
        if (cfg, sid) not in cache.plans:
            sequence = _unit_sequences(context, cache, cfg).get(sid)
            cache.plans[cfg, sid] = PlaybackPlan.build(sequence, info, names.name) if sequence is not None else None
        plan = cache.plans[cfg, sid]
        if plan is None:
            continue
        for target, position, start, _end, length, playback, repeats in plan.clips:
            model = made["src"].get(target)
            action = cache.action(cfg, model, position, False) if model is not None else None
            if action is None:
                continue
            begin = segment.start + start
            end = segment.end if plan.looped else min(segment.end, begin + length * playback * repeats)
            _add_clip(model, action, begin, end, playback, fps)


def _freeze(made: dict[str, Any]) -> None:
    """Statue mode: pose each armature once with the first frame of its first clip and drop its strips. A posed
    armature without animation is evaluated once, not every frame; the actor still walks its path."""
    for obj in made["parts"]:
        data = obj.animation_data
        if obj.type != "ARMATURE" or data is None:
            continue
        track = next((t for t in data.nla_tracks if t.name == TRACK), None)
        strip = min(track.strips, key=lambda st: st.frame_start, default=None) if track is not None else None
        if strip is not None and strip.action is not None:
            data.action = strip.action
            if strip.action_slot is not None:
                data.action_slot = strip.action_slot
            obj.pose.apply_pose_from_action(strip.action, evaluation_time=strip.action_frame_start)
            data.action = None
    _clear_strips(made)


def _add_clip(armature: Any, action: Any, begin: float, end: float, playback: float, fps: float) -> None:
    """Play ``action`` from ``begin`` to ``end`` seconds on the actor's single feedback track.

    Unlike the sequence preview's ``add_strip`` a strip may end mid-clip, so strips never overlap and never stack into
    a second track (whose held last frame would freeze everything below it). Every strip holds its last frame until
    the next one starts: a Wait keeps the last clip.
    """
    data = armature.animation_data or armature.animation_data_create()
    track = next((t for t in data.nla_tracks if t.name == TRACK), None)
    if track is None:
        track = data.nla_tracks.new()
        track.name = TRACK
    previous_end = max((st.frame_end for st in track.strips), default=0.0)
    first = max(round(FIRST_FRAME + begin * fps), math.ceil(previous_end))  # strips come in time order
    last = round(FIRST_FRAME + end * fps)
    if last <= first:
        return
    strip = track.strips.new(action.name, first, action)
    if len(action.slots):
        strip.action_slot = action.slots[0]
    span = max(action.frame_range[1] - action.frame_range[0], 1.0)
    strip.scale = max(playback, 1e-3)
    strip.repeat = max((last - first) / (span * strip.scale), 1e-3)
    strip.extrapolation = "HOLD_FORWARD"


# ------------------------------------------------------------------------------------------- per frame work


def _segment_masks(context: Any, cache: _StripCache, timeline: Any) -> list[int]:
    """Per segment, the condition bits the State tracks of its unit sequence set (0 without a sequence)."""
    sequences = _unit_sequences(context, cache, timeline.unit_cfg) if timeline.unit_cfg else {}
    masks = []
    for segment in timeline.segments:
        sequence = sequences.get(segment.sequence_id) if segment.sequence_id >= 0 else None
        masks.append(unsigned(sequence.state_mask()) if sequence is not None else 0)
    return masks


def _toggles(parts: list[Any]) -> list[tuple[Any, list[int], tuple[float, ...]]]:
    """(object, its VISIBILITY conditions, its own scale) of the parts a unit state shows (tools in a hand)."""
    found = []
    for part in parts:
        conditions = part.get(actor_builder.VIS_KEY)
        if conditions:
            found.append(
                (part, [int(c) for c in conditions], tuple(part.get(actor_builder.SCALE_KEY, (1.0, 1.0, 1.0))))
            )
    return found


def _entry(
    key: tuple[int, int], timeline: Any, made: dict[str, Any], hidden: bool, masks: list[int] | None = None
) -> dict[str, Any]:
    segments = timeline.segments
    return {
        "toggles": _toggles(made["parts"]),
        "masks": masks if masks is not None else [0] * len(segments),
        "mask": None,
        "key": key,
        "config": key[0],
        "holder": made["holder"],
        "parts": made["parts"],
        "segments": segments,
        "starts": [s.start for s in segments],
        "hidden": hidden,
        "visible": None,
    }


def _place(entry: dict[str, Any], seconds: float) -> None:
    segments = entry["segments"]
    if not segments:
        return
    i = bisect_right(entry["starts"], seconds) - 1
    i = 0 if i < 0 else min(i, len(segments) - 1)
    seg = segments[i]
    span = seg.end - seg.start
    t = (seconds - seg.start) / span if span > 1e-9 else 1.0
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    path = seg.path
    if len(path) > 1:
        f = t * (len(path) - 1)
        j = min(int(f), len(path) - 2)
        a, b, u = path[j], path[j + 1], f - j
    else:
        a, b, u = seg.origin, seg.target, t
    x = a[0] + (b[0] - a[0]) * u
    y = a[1] + (b[1] - a[1]) * u
    z = a[2] + (b[2] - a[2]) * u
    yaw = seg.yaw_from + (seg.yaw_to - seg.yaw_from) * t
    holder = entry["holder"]
    # A segment where the actor is gone (inside a building) shrinks its holder to zero: toggling hide_viewport makes
    # Blender rebuild the whole depsgraph (~100 ms with a forum full of actors, every time any actor comes or goes).
    shown = bool(seg.visible)
    scale = seg.scale if shown else 0.0
    pose = (x, z, y, yaw, scale)  # file (x, y up, z) -> Blender (x, z, y), see core.geometry.coordinate_system
    if pose != entry.get("pose"):  # an idle actor writes nothing: every write re-evaluates its unit
        entry["pose"] = pose
        holder.location = (x, z, y)
        # yaw is RotationY, which the dummy mapper also uses as the Blender Z rotation
        holder.rotation_euler = (0.0, 0.0, yaw)
        holder.scale = (scale, scale, scale)
    toggles = entry["toggles"]
    if toggles:
        mask = entry["masks"][i]
        if mask != entry["mask"]:
            entry["mask"] = mask
            for part, conditions, own in toggles:
                part.scale = own if actor_builder.shown_in(conditions, mask) else (0.0, 0.0, 0.0)
    visible = not entry["hidden"]  # only the user's per-config switch hides the objects (rare)
    if visible != entry["visible"]:
        entry["visible"] = visible
        for part in entry["parts"]:
            part.hide_viewport = not visible
            part.hide_render = not visible


def update(scene: Any) -> None:
    """Frame handler body: place every actor of every shown asset at the current time."""
    seconds = (scene.frame_current + scene.frame_subframe - FIRST_FRAME) / scene_fps(scene)
    for name, state in list(_states().items()):
        if not state["shown"]:
            continue
        root = _root(name)
        if root is None:
            continue
        try:
            for entry in state["entries"]:
                _place(entry, seconds)
        except ReferenceError:  # objects gone (undo): rebuild
            state["entries"] = []
            schedule_resim(root)
        except Exception:
            log.exception("feedback actors of %s failed at %.2f s", name, seconds)


# ------------------------------------------------------------------------------------------------ apply
def _units_ready(name: str) -> None:
    """The unit library finished building: re-apply so the arrows become units."""
    root = bpy.data.objects.get(name)
    result = _state(name)["result"]
    if root is not None and result is not None and bool(root.anno_feedback_preview.show):
        try:
            apply(root, result)
        except Exception:
            log.exception("feedback actors of %s could not be rebuilt after the unit build", name)


def apply(root: Any, result: SimResult) -> None:
    """Rebuild the actors (when the actor set changed), their NLA strips and the range; place them now."""
    context = bpy.context
    scene = context.scene
    state = _state(root.name)
    props = root.anno_feedback_preview
    lod = str(props.unit_lod)
    actors = actor_builder.find(root, result, lod) or actor_builder.build(
        context, root, result, lambda name=root.name: _units_ready(name), lod=lod
    )
    hidden = {int(h.config_key) for h in props.hidden if h.hidden}
    cache = _StripCache(_file_system(context), scene_fps(scene))
    entries = []
    for timeline in result.timelines:
        key = (timeline.config_key, timeline.actor)
        made = actors[key]
        masks = None
        try:
            _build_strips(context, timeline, made, cache)
            masks = _segment_masks(context, cache, timeline)
            if not props.animate:
                _freeze(made)
        except Exception:
            log.exception("clips of feedback actor %s failed", key)
        entries.append(_entry(key, timeline, made, timeline.config_key in hidden, masks))
    state["entries"] = entries
    state["result"] = result
    state["shown"] = True
    props.window_used = float(result.window)
    actor_builder.set_excluded(root, False)
    _sync_range(root, scene, _window_seconds(root, result))
    update(scene)


def _loop_choice(props: Any, group: Any) -> dict[int, int] | None:
    """The forced loop per config (clamped to the config's loops); None when the loop is left to the sim."""
    if not int(props.loop) or group is None:
        return None
    return {c.key: min(int(props.loop), max(len(c.loops) - 1, 0)) for c in read_configs(group)}


def resimulate_now(context: Any, root: Any) -> None:
    state = _state(root.name)
    state["pending"] = False
    props = root.anno_feedback_preview
    window = None if props.window_auto else float(props.window_seconds)
    group = find_feedback_group(root)
    result = simulate(
        context, root, int(props.seed), _loop_choice(props, group), window, bool(props.roll_create_chance)
    )
    if result is None:
        log.warning("feedback simulation of %s gave no result", root.name)
        return
    apply(root, result)


def _refresh_sequence(context: Any, root: Any) -> None:
    """A running building sequence preview repeats over the new window: rebuild its strips."""
    uid = str(root.anno.asset.active_sequence_uid)
    if uid:
        preview_driver.start_sequence(root, uid, _file_system(context))
        result = _state(root.name)["result"]
        if result is not None:
            _sync_range(root, context.scene, _window_seconds(root, result))


def show(context: Any, root: Any, on: bool) -> None:
    """Switch the feedback preview of ``root`` on or off (idempotent)."""
    props = root.anno_feedback_preview
    if bool(props.show) != on:
        props.show = on
    state = _state(root.name)
    if on:
        if not state["shown"]:
            resimulate_now(context, root)
            _refresh_sequence(context, root)
        return
    state["shown"] = False
    actor_builder.set_excluded(root, True)
    _restore_range(root, context.scene)


def reroll(context: Any, root: Any) -> None:
    root.anno_feedback_preview.seed = random.randrange(1, 2**31 - 1)
    resimulate_now(context, root)


def extend(context: Any, root: Any) -> None:
    """Add another round to the window (switches to a custom window)."""
    props = root.anno_feedback_preview
    result = _state(root.name)["result"] or cached_result(root)
    rounds = [t.round_ends[0] for t in (result.timelines if result else ()) if t.round_ends]
    base = result.window if result else float(props.window_seconds)
    props.window_auto = False
    props.window_seconds = base + (max(rounds) if rounds else 10.0)
    resimulate_now(context, root)


def fit_range(context: Any, root: Any) -> None:
    props = root.anno_feedback_preview
    result = _state(root.name)["result"]
    props.range_synced = True
    props.range_last_start = props.range_last_end = 0
    if result is not None and props.show:
        _sync_range(root, context.scene, _window_seconds(root, result))


def clear(context: Any, root: Any) -> None:
    """Remove every actor, strip and cache of ``root`` and restore the range."""
    state = _state(root.name)
    state["shown"] = False
    state["entries"] = []
    state["result"] = None
    actor_builder.clear(root)
    _restore_range(root, context.scene)
    clear_cache(root)
    if root.anno_feedback_preview.show:
        root.anno_feedback_preview.show = False


# --------------------------------------------------------------------------------------------- scheduling
def schedule_resim(root: Any) -> None:
    """Debounce a re-sim of ``root`` (only when its preview is on)."""
    if root is None or not root.anno_feedback_preview.show:
        return
    state = _state(root.name)
    if state["pending"]:
        return
    state["pending"] = True
    name = root.name

    def run() -> None:
        target = _root(name)
        st = _state(name)
        if target is None or not st["pending"]:
            st["pending"] = False
            return
        try:
            if target.anno_feedback_preview.show:
                resimulate_now(bpy.context, target)
        except Exception:
            log.exception("feedback re-sim of %s failed", name)
        finally:
            st["pending"] = False

    add_timer(__name__, run, DEBOUNCE)


def schedule_show(root: Any) -> None:
    """The ``show`` property changed: bring the preview in line with it from a timer."""
    name = root.name

    def run() -> None:
        target = _root(name)
        if target is None:
            return
        try:
            show(bpy.context, target, bool(target.anno_feedback_preview.show))
        except Exception:
            log.exception("feedback preview toggle of %s failed", name)

    add_timer(__name__, run)


def schedule_visibility(root: Any) -> None:
    """A config's eye changed: refresh the hidden flags and the frame from a timer."""
    name = root.name

    def run() -> None:
        target = _root(name)
        if target is None:
            return
        hidden = {int(h.config_key) for h in target.anno_feedback_preview.hidden if h.hidden}
        for entry in _state(name)["entries"]:
            entry["hidden"] = entry["config"] in hidden
            entry["visible"] = None
            entry["pose"] = None
            entry["mask"] = None
        scenes = target.users_scene
        update(scenes[0] if scenes else bpy.context.scene)

    add_timer(__name__, run)


# ---------------------------------------------------------------------------------------------- handlers
def _owner_of(obj: Any) -> Any:
    seen = 0
    while obj is not None and seen < 256:
        if str(obj.anno.kind) == kinds.ASSET:
            return obj
        obj = obj.parent
        seen += 1
    return None


def on_depsgraph(depsgraph: Any) -> None:
    """Only edits of this asset's dummies / spline curves / feedback groups schedule a re-sim."""
    shown = {n for n, s in _states().items() if s["shown"]}
    if not shown:
        return
    roots: set[str] = set()
    owners: list[Any] = []
    curves: set[Any] = set()
    for change in depsgraph.updates:
        data = change.id
        if isinstance(data, bpy.types.Curve):
            curves.add(data.original)
        elif isinstance(data, bpy.types.Object) and str(data.original.anno.kind) in _KINDS:
            owners.append(data.original)
    if curves:  # one scan for all changed curves instead of one per curve
        owners += [o for o in bpy.data.objects if o.data in curves and str(o.anno.kind) == kinds.FEEDBACK_SPLINE]
    for owner in owners:
        root = _owner_of(owner)
        if root is not None and root.name in shown:
            roots.add(root.name)
    for name in roots:
        schedule_resim(_root(name))


def on_load(*_args: Any) -> None:
    """After a .blend load: drop the caches and rebuild the shown previews (actors are rebuilt from the data)."""
    bpy.app.driver_namespace.pop(_STATE_KEY, None)
    for root in bpy.data.objects:
        if str(root.anno.kind) == kinds.ASSET and root.anno_feedback_preview.show:
            schedule_resim(root)


def _make(target: Callable[..., None], name: str) -> Callable[..., None]:
    @persistent  # type: ignore[untyped-decorator]
    def handler(*args: Any) -> None:
        try:
            target(*args)
        except Exception:
            log.exception("feedback %s handler failed", name)

    setattr(handler, _MARK, True)
    return handler


def _on_frame(scene: Any, *_args: Any) -> None:
    update(scene)


def _on_depsgraph_handler(_scene: Any, depsgraph: Any) -> None:
    on_depsgraph(depsgraph)


def register_extra() -> None:
    unregister_extra()
    bpy.app.handlers.frame_change_post.append(_make(_on_frame, "frame"))
    bpy.app.handlers.load_post.append(_make(on_load, "load"))
    bpy.app.handlers.depsgraph_update_post.append(_make(_on_depsgraph_handler, "depsgraph"))


def unregister_extra() -> None:
    cancel_timers(__name__)
    for handlers in (
        bpy.app.handlers.frame_change_post,
        bpy.app.handlers.load_post,
        bpy.app.handlers.depsgraph_update_post,
    ):
        for handler in [h for h in handlers if getattr(h, _MARK, False)]:
            handlers.remove(handler)
