"""Blender feedback group -> plain ``core.feedback`` data (configs, dummies, splines) for the simulation."""

from __future__ import annotations

import logging
import math
import re
import struct
from typing import TYPE_CHECKING, Any

import numpy as np
from mathutils import Vector

from ...core.feedback.dummy_pose import DummyPose
from ...core.feedback.feedback_config import FeedbackConfig
from ...core.feedback.feedback_loop import FeedbackLoop
from ...core.feedback.segment import Vec3
from ...core.feedback.spline import FeedbackSpline
from ...core.feedback.step import BranchArm, Step
from ...core.geometry.coordinate_system import positions_to_anno
from ...core.infra.text_escape import unescape, unescape_text
from ...core.schema.field_spec import FieldKind
from .. import kinds
from ..error_log import report_error
from ..mapping.part_mapper import asset_root_of
from ..properties.field_access import find_field
from .feedback_nodes import SubNode, child_nodes, config_guids, node_int, node_text, sub_nodes

if TYPE_CHECKING:
    from collections.abc import Iterator

    from bpy.types import Object

log = logging.getLogger(__name__)

_LOOP_PAIR = re.compile(rb"<k>\s*(-?\d+)\s*</k>\s*<v>\s*(-?\d+)\s*</v>")
_LOOPS_BLOCK = re.compile(rb"<FeedbackLoops>(.*?)</FeedbackLoops>", re.DOTALL)
_ID_LISTS = frozenset({"m_SequenceIds"})


def _int32s(raw: bytes) -> tuple[int, ...]:
    """Decode ``[int32 payload size][int32...]`` (or bare int32s); never raises."""
    data = raw
    if len(data) >= 4 and struct.unpack_from("<i", data, 0)[0] == len(data) - 4:
        data = data[4:]
    count = len(data) // 4
    return struct.unpack_from(f"<{count}i", data, 0) if count else ()


def _element_name(obj: Any) -> str:
    """The ``Name`` of a dummy / group object (its element field), the object name as fallback."""
    item = obj.anno.element.fields.get("Name")
    if item is not None:
        return unescape_text(str(item.string_value))
    return unescape_text(str(obj.name))


def _ref_field(node: SubNode, key: str) -> str:
    """Dummy name of the reference field ``key`` (resolved or not), empty when absent."""
    item = find_field(node.data.fields, key)
    return "" if item is None else _ref_name(item)


def _ref_name(item: Any) -> str:
    target = item.ref_object
    if target is not None:
        return _element_name(target)
    if item.ref_unresolved and str(item.ref_unresolved_name):
        return unescape_text(str(item.ref_unresolved_name))
    return unescape_text(str(item.string_value))


def _step_fields(node: SubNode) -> dict[str, object]:
    fields: dict[str, object] = {}
    for item in node.data.fields:
        key = str(item.name)
        kind = FieldKind(item.kind)
        if kind in (FieldKind.INT, FieldKind.BOOL):
            fields[key] = int(item.string_value) if item.int_as_text else int(item.int_value)
        elif kind is FieldKind.FLOAT:
            fields[key] = float(item.float_value)
        elif kind in (FieldKind.REF, FieldKind.NAME_REF):
            fields[key] = _ref_name(item)
        elif kind in (FieldKind.STRING, FieldKind.PATH):
            fields[key] = unescape_text(str(item.string_value))
        elif kind is FieldKind.BINARY and key in _ID_LISTS:
            fields[key] = _int32s(unescape(str(item.string_value)))
    return fields


def _read_step(node: SubNode, nodes: list[SubNode]) -> Step:
    arms: list[BranchArm] = []
    for item in child_nodes(nodes, node.index, "FC_BranchItem"):
        steps: list[Step] = []
        for pair in child_nodes(nodes, item.index, "FC_BranchPair"):
            steps.extend(_read_step(s, nodes) for s in child_nodes(nodes, pair.index, "FC_Step"))
        arms.append(BranchArm(node_int(item, "pair1") or 0, tuple(steps)))
    kind = node_int(node, "elementType")
    return Step(-1 if kind is None else kind, _step_fields(node), tuple(arms), node.index)


def _read_loop(loop: SubNode, nodes: list[SubNode]) -> FeedbackLoop:
    start_group, start_dummy, visible, reset = "", "", True, False
    for state in child_nodes(nodes, loop.index, "FC_DefaultState"):
        start_group = _ref_field(state, "StartDummyGroup")
        start_dummy = _ref_field(state, "DummyName")
        shown = node_int(state, "Visible")
        visible = True if shown is None else bool(shown)
        reset = bool(node_int(state, "ResetToDefaultEveryLoop") or 0)
    steps: list[Step] = []
    for container in child_nodes(nodes, loop.index, "FC_ElementContainer"):
        steps.extend(_read_step(s, nodes) for s in child_nodes(nodes, container.index, "FC_Step"))
    return FeedbackLoop(start_group, visible, reset, tuple(steps), start_dummy)


def _loop_keys(config: SubNode) -> tuple[tuple[int, int], ...]:
    raw = b"".join(unescape(str(r.data)) for r in config.data.raw)
    block = _LOOPS_BLOCK.search(raw)
    if block is None:
        return ()
    return tuple((int(k), int(v)) for k, v in _LOOP_PAIR.findall(block.group(1)))


def _read_config(config: SubNode, nodes: list[SubNode]) -> FeedbackConfig:
    count = node_int(config, "ActorCount")
    chance = node_int(config, "CreateChance")
    loops = tuple(
        _read_loop(loop, nodes)
        for definition in child_nodes(nodes, config.index, "FC_SequenceDefinition")
        for loop in child_nodes(nodes, definition.index, "FC_Loop")
    )
    return FeedbackConfig(
        key=config.index,
        guids=tuple(config_guids(nodes, config)),
        actor_count=1 if count is None else count,
        per_dummy_group=node_text(config, "MultiplyActorByDummyCount")
        or _ref_field(config, "MultiplyActorByDummyCount"),
        create_chance=100 if chance is None else chance,
        loop_keys=_loop_keys(config),
        loops=loops,
    )


def read_configs(group: Object) -> tuple[FeedbackConfig, ...]:
    """The feedback configs of ``group``; a config that cannot be read is logged and skipped."""
    nodes = sub_nodes(group.anno.element.sub_elements)
    configs: list[FeedbackConfig] = []
    for node in (n for n in nodes if n.spec == "FC_FeedbackConfig"):
        try:
            configs.append(_read_config(node, nodes))
        except Exception:
            report_error(f"feedback config {node.index} of {group.name} cannot be read", logger=log)
    return tuple(configs)


def _walk(obj: Object) -> Iterator[Object]:
    stack = list(obj.children)
    while stack:
        child = stack.pop()
        yield child
        stack.extend(child.children)


def _file_point(matrix: Any, co: Any) -> Vec3:
    p = matrix @ Vector(co)
    a = positions_to_anno(np.array([[p[0], p[1], p[2]]]))[0]
    x, y, z = float(a[0]), float(a[1]), float(a[2])
    return (x, y, z) if all(map(math.isfinite, (x, y, z))) else (0.0, 0.0, 0.0)


def read_dummies(group: Object) -> dict[str, DummyPose]:
    """Every DUMMY below ``group`` by dummy name, in file space (relative to the asset root, yaw in radians)."""
    root_inverse = asset_root_of(group).matrix_world.inverted()
    found: dict[str, DummyPose] = {}
    for obj in _walk(group):
        if str(obj.anno.kind) != kinds.DUMMY:
            continue
        try:
            local = root_inverse @ obj.matrix_world
            parent = obj.parent
            owner = _element_name(parent) if parent is not None and str(parent.anno.kind) == kinds.DUMMY_GROUP else ""
            name = _element_name(obj)
            position = _file_point(local, (0.0, 0.0, 0.0))
            found[name] = DummyPose(name, owner, position, float(local.to_euler("XYZ").z))
        except Exception:
            report_error(f"dummy {obj.name} of {group.name} cannot be read", logger=log)
    return found


def read_splines(group: Object) -> dict[str, tuple[Vec3, ...]]:
    """Approximation points (file space) of every FEEDBACK_SPLINE curve below ``group``, by spline name."""
    root_inverse = asset_root_of(group).matrix_world.inverted()
    found: dict[str, tuple[Vec3, ...]] = {}
    for obj in _walk(group):
        if str(obj.anno.kind) != kinds.FEEDBACK_SPLINE or obj.type != "CURVE" or not obj.data.splines:
            continue
        try:
            spline = obj.data.splines[0]
            if spline.type == "BEZIER":
                coords = [p.co for p in spline.bezier_points]
            else:
                coords = [p.co.xyz for p in spline.points]
            matrix = root_inverse @ obj.matrix_world
            points = tuple(_file_point(matrix, c) for c in coords)
            built = FeedbackSpline.from_control_points(obj.name, points, closed=bool(spline.use_cyclic_u))
            found[obj.name] = built.approximation_points
        except Exception:
            report_error(f"spline {obj.name} of {group.name} cannot be read", logger=log)
    return found


def loop_keys(config: SubNode) -> tuple[tuple[int, int], ...]:
    """``FeedbackLoops`` of ``config`` as ``(state key, loop number)`` pairs."""
    return _loop_keys(config)
