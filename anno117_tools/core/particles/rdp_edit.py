"""RdpEdit: simple value edits of an ``.rdp``, applied to its nodes (design note 17 §2).

The file stays a baked recording; these edits change its header values, its materials and the whole track at once:

- ``frame_time_ms`` / ``looped`` / ``texture`` replace the header values outright;
- ``size`` scales ``MaxScale`` and ``spread`` scales ``Extents`` (the quantised tracks are relative to both, so
  every sprite and every position follows exactly, without re-quantising);
- ``offset`` moves ``Center`` (Anno space);
- ``tint`` multiplies ``T_Colors`` (RGBA, re-quantised to bytes, clipped at 255);
- ``materials`` edit each ``Materials/Material`` (None keeps the material as it is).

A value equal to the file's own leaves its node untouched, so an identity edit writes the file byte for byte.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .rdp_file import RdpFile
from .rdp_node import RdpNode

Vec3 = tuple[float, float, float]
RGBA = tuple[float, float, float, float]
_AXES = ("x", "y", "z")
_EPSILON = 1e-6


@dataclass(frozen=True, slots=True)
class MaterialEdit:
    """``texture`` is the material's own ``MovieTexPath``; None keeps it (or its lack of one)."""

    additive: bool | None = None
    view_aligned: int | None = None
    color_boost: float | None = None
    texture: str | None = None


@dataclass(frozen=True, slots=True)
class RdpEdit:
    frame_time_ms: float | None = None
    looped: bool | None = None
    texture: str | None = None
    size: float = 1.0
    spread: float = 1.0
    offset: Vec3 = (0.0, 0.0, 0.0)
    tint: RGBA = (1.0, 1.0, 1.0, 1.0)
    materials: tuple[MaterialEdit | None, ...] = ()

    def apply(self, rdp: RdpFile) -> RdpFile:
        nodes = list(rdp.nodes)
        if self.frame_time_ms is not None and self.frame_time_ms > 0.0:
            _set_number(nodes, "FrameTime", rdp.number("FrameTime", -1.0), self.frame_time_ms)
        if self.looped is not None and self.looped != rdp.looped:
            _set_text(nodes, "Looped", "1" if self.looped else "0")
        if self.texture is not None and self.texture != _text_of(rdp.node("TexturePath")):
            _set_text(nodes, "TexturePath", self.texture)
        if abs(self.size - 1.0) > _EPSILON:
            _set_number(nodes, "MaxScale", rdp.max_scale, rdp.max_scale * self.size)
        if abs(self.spread - 1.0) > _EPSILON:
            _set_vector(nodes, "Extents", tuple(v * self.spread for v in rdp.extents))
        if any(abs(v) > _EPSILON for v in self.offset):
            _set_vector(nodes, "Center", tuple(c + o for c, o in zip(rdp.center, self.offset, strict=True)))
        if any(abs(v - 1.0) > _EPSILON for v in self.tint):
            _tint(nodes, rdp, self.tint)
        if any(m is not None for m in self.materials):
            _edit_materials(nodes, self.materials)
        return RdpFile(tuple(nodes))


def _text_of(node: RdpNode | None) -> str:
    return node.text.strip() if node is not None and node.text is not None else ""


def _format(value: float) -> str:
    return f"{value:.6f}"


def _index(nodes: list[RdpNode], tag: str) -> int:
    return next((i for i, n in enumerate(nodes) if n.tag == tag), -1)


def _set_text(nodes: list[RdpNode], tag: str, text: str) -> None:
    """Replace the text of top-level ``tag``; a missing tag is added before ``Materials`` (or at the end)."""
    i = _index(nodes, tag)
    if i >= 0:
        nodes[i] = replace(nodes[i], text=text)
        return
    at = _index(nodes, "Materials")
    nodes.insert(at if at >= 0 else len(nodes), RdpNode(tag, text=text))


def _set_number(nodes: list[RdpNode], tag: str, old: float, new: float) -> None:
    if abs(old - new) > _EPSILON * max(1.0, abs(old)):
        _set_text(nodes, tag, _format(new))


def _set_vector(nodes: list[RdpNode], tag: str, values: tuple[float, ...]) -> None:
    i = _index(nodes, tag)
    if i < 0:
        children = tuple(RdpNode(a, text=_format(v)) for a, v in zip(_AXES, values, strict=True))
        nodes.insert(
            _index(nodes, "Materials") if _index(nodes, "Materials") >= 0 else len(nodes),
            RdpNode(tag, children=children),
        )
        return
    wanted = dict(zip(_AXES, values, strict=True))
    present = {c.tag for c in nodes[i].children}
    children = tuple(replace(c, text=_format(wanted[c.tag])) if c.tag in wanted else c for c in nodes[i].children)
    children += tuple(RdpNode(a, text=_format(wanted[a])) for a in _AXES if a not in present)
    nodes[i] = replace(nodes[i], children=children)


def _tint(nodes: list[RdpNode], rdp: RdpFile, tint: RGBA) -> None:
    i = _index(nodes, "T_Colors")
    if i < 0 or nodes[i].data is None:
        return
    data = nodes[i].data
    assert data is not None
    usable = len(data) - len(data) % 4
    colors = np.frombuffer(data, dtype=np.uint8, count=usable).reshape(-1, 4).astype(np.float32)
    scaled = np.clip(np.rint(colors * np.asarray(tint, dtype=np.float32)), 0, 255).astype(np.uint8)
    nodes[i] = replace(nodes[i], data=scaled.tobytes() + data[usable:])


def _set_child(node: RdpNode, tag: str, text: str) -> RdpNode:
    if node.child(tag) is not None:
        return replace(node, children=tuple(replace(c, text=text) if c.tag == tag else c for c in node.children))
    return replace(node, children=(*node.children, RdpNode(tag, text=text)))


def _child_number(node: RdpNode, tag: str, default: float) -> float:
    try:
        return float(_text_of(node.child(tag)) or default)
    except ValueError:
        return default


def _edit_material(node: RdpNode, edit: MaterialEdit) -> RdpNode:
    if edit.additive is not None and edit.additive != (_child_number(node, "Additive", 0.0) != 0.0):
        node = _set_child(node, "Additive", "1" if edit.additive else "0")
    if edit.view_aligned is not None and edit.view_aligned != int(_child_number(node, "ViewAligned", 1.0)):
        node = _set_child(node, "ViewAligned", str(int(edit.view_aligned)))
    if edit.color_boost is not None and abs(edit.color_boost - _child_number(node, "ColorBoost", 0.0)) > _EPSILON:
        boost = edit.color_boost
        node = _set_child(node, "ColorBoost", str(int(boost)) if float(boost).is_integer() else _format(boost))
    if edit.texture is not None and edit.texture != _text_of(node.child("MovieTexPath")):
        node = _set_child(node, "MovieTexPath", edit.texture)
    return node


def _edit_materials(nodes: list[RdpNode], edits: tuple[MaterialEdit | None, ...]) -> None:
    i = _index(nodes, "Materials")
    if i < 0:
        return
    children: list[RdpNode] = []
    index = 0
    for child in nodes[i].children:
        if child.tag == "Material":
            edit = edits[index] if index < len(edits) else None
            children.append(_edit_material(child, edit) if edit is not None else child)
            index += 1
        else:
            children.append(child)
    nodes[i] = replace(nodes[i], children=tuple(children))
