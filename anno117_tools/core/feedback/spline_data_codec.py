"""Read and write the raw ``<SplineData>`` node of an fc file (a name-keyed map of splines).

The node is not parsed by the schema (it is kept as raw bytes). Layout of one entry, CRLF after each closing tag::

    <k>Name</k> <v><hasValue>1</hasValue> <Name/> <SegmentLength/> <ControlPoints><i><x/><y/><z/></i>..</ControlPoints>
    <ApproximationPoints>..</ApproximationPoints> [<ApproximationMapping>CDATA[..]</..> <Id/> <Closed/>] </v>

The tag order differs between files (``Id`` and ``Closed`` sometimes come before ``ControlPoints``), so each entry keeps
a layout template ("extras"): its unknown tags verbatim (``hasValue``, ``ApproximationMapping``, ``Id``...) and a NUL
token where an owned tag (Name, SegmentLength, ControlPoints, ApproximationPoints, Closed) goes.
"""

from __future__ import annotations

import math
import re
import struct
from collections.abc import Sequence

from ..domain.asset_document import FloatStyle
from ..tagtree.number_formatter import format_float, parse_float
from .spline import FeedbackSpline, Vec3

_ENTRY = re.compile(rb"<k>(.*?)</k>\s*<v>(.*?)</v>\s*", re.DOTALL)
_NODE = re.compile(rb"<(\w+)>(.*?)</\1>\s*", re.DOTALL)
_POINT = re.compile(rb"<x>(.*?)</x>\s*<y>(.*?)</y>\s*<z>(.*?)</z>")
_MAPPING = re.compile(rb"<ApproximationMapping>.*?</ApproximationMapping>", re.DOTALL)
_TOKEN = re.compile(rb"\x00@(Name|SegmentLength|ControlPoints|ApproximationPoints|Closed)@\x00")
_OWNED = frozenset({b"Name", b"SegmentLength", b"ControlPoints", b"ApproximationPoints", b"Closed"})
_EOL = "\r\n"
_OPEN, _CLOSE = b"<SplineData>", b"</SplineData>"
_DEFAULT_TEMPLATE = (
    b"<hasValue>1</hasValue>\r\n"
    b"\x00@Name@\x00\r\n\x00@SegmentLength@\x00\r\n\x00@ControlPoints@\x00\r\n\x00@ApproximationPoints@\x00\r\n"
)


class _Entry:
    """Parsed ``<k>/<v>`` pair (module-private)."""

    __slots__ = ("approx", "closed", "control", "extras", "key", "name", "segment_length")

    def __init__(self, key: str, body: bytes) -> None:
        self.key = key
        self.name = key
        self.segment_length = 0.25
        self.control: tuple[Vec3, ...] = ()
        self.approx: tuple[Vec3, ...] = ()
        self.closed: bool | None = None

        def visit(match: re.Match[bytes]) -> bytes:
            tag, content = match.group(1), match.group(2)
            if tag not in _OWNED:
                return match.group(0)
            text = content.decode("latin-1")
            if tag == b"Name":
                self.name = text
            elif tag == b"SegmentLength":
                self.segment_length = parse_float(text) or 0.25
            elif tag == b"ControlPoints":
                self.control = _points(content)
            elif tag == b"ApproximationPoints":
                self.approx = _points(content)
            else:
                self.closed = content.strip() not in (b"0", b"")
            node_len = 2 * len(tag) + 5 + len(content)  # <tag>content</tag>
            return b"\x00@" + tag + b"@\x00" + match.group(0)[node_len:]

        self.extras = _NODE.sub(visit, body)


def _points(content: bytes) -> tuple[Vec3, ...]:
    out: list[Vec3] = []
    for match in _POINT.finditer(content):
        x, y, z = (parse_float(g.decode("latin-1")) for g in match.groups())
        out.append((x or 0.0, y or 0.0, z or 0.0))
    return tuple(out)


def _entries(raw: bytes) -> list[_Entry]:
    start = raw.find(_OPEN)
    body = raw[start + len(_OPEN) :] if start >= 0 else raw
    end = body.rfind(_CLOSE)
    if end >= 0:
        body = body[:end]
    return [_Entry(m.group(1).decode("latin-1"), m.group(2)) for m in _ENTRY.finditer(body)]


def _guess_closed(entry: _Entry) -> bool:
    """No ``Closed`` tag: closed when the approximation polyline ends back at (or one step short of) its start."""
    if entry.closed is not None:
        return entry.closed
    if len(entry.approx) < 3:
        return False
    return math.dist(entry.approx[0], entry.approx[-1]) <= 1.5 * entry.segment_length + 1e-3


def decode(raw: bytes) -> tuple[FeedbackSpline, ...]:
    """Splines of a ``<SplineData>`` fragment (empty node -> empty tuple). Keeps the file's own approximation."""
    return tuple(FeedbackSpline(e.name, e.segment_length, e.control, e.approx) for e in _entries(raw))


def decode_closed(raw: bytes) -> tuple[bool | None, ...]:
    """The ``Closed`` tag per spline; None when the entry has no such tag (hand it back to :func:`encode` as is)."""
    return tuple(e.closed for e in _entries(raw))


def guess_closed(raw: bytes) -> tuple[bool, ...]:
    """Closed flag per spline: the ``Closed`` tag when present, else a guess from the approximation endpoints."""
    return tuple(_guess_closed(e) for e in _entries(raw))


def decode_extras(raw: bytes) -> tuple[bytes, ...]:
    """Layout template per spline (unknown tags verbatim), to hand back to :func:`encode`."""
    return tuple(e.extras for e in _entries(raw))


def entry_texts(raw: bytes) -> tuple[bytes, ...]:
    """The verbatim ``<k>..</v>`` text of each entry (decodable on its own with :func:`decode`)."""
    start = raw.find(_OPEN)
    body = raw[start + len(_OPEN) :] if start >= 0 else raw
    end = body.rfind(_CLOSE)
    return tuple(m.group(0) for m in _ENTRY.finditer(body[:end] if end >= 0 else body))


def wrap_entries(entries: Sequence[bytes]) -> bytes:
    """A ``<SplineData>`` node from verbatim entry texts (see :func:`entry_texts`)."""
    return _OPEN + b"".join(entries) + _CLOSE


def decode_keys(raw: bytes) -> tuple[str, ...]:
    """The ``<k>`` map key per spline (equals ``Name`` in the game's files)."""
    return tuple(e.key for e in _entries(raw))


def _fmt(value: float, style: FloatStyle) -> str:
    return format_float(value, style)


def _point_xml(points: Sequence[Vec3], style: FloatStyle) -> str:
    return "".join(
        f"<i><x>{_fmt(x, style)}</x>{_EOL}<y>{_fmt(y, style)}</y>{_EOL}<z>{_fmt(z, style)}</z>{_EOL}</i>{_EOL}"
        for x, y, z in points
    )


def encode(
    splines: Sequence[FeedbackSpline],
    closed: Sequence[bool | None] = (),
    extras: Sequence[bytes] = (),
    float_style: FloatStyle = FloatStyle.SHORTEST,
) -> bytes:
    """A ``<SplineData>...</SplineData>`` node (no trailing whitespace).

    ``extras`` (per spline, from :func:`decode_extras`) is the entry's layout, so tag order and unknown tags survive;
    missing -> the default layout. ``closed`` None omits the ``Closed`` tag (as the source had it)."""
    out = bytearray(_OPEN)
    for i, spline in enumerate(splines):
        flag = closed[i] if i < len(closed) else None
        template = (extras[i] if i < len(extras) else b"") or _DEFAULT_TEMPLATE
        if flag is not None and b"\x00@Closed@\x00" not in template:
            template += b"\x00@Closed@\x00" + _EOL.encode()
        owned = {
            b"Name": f"<Name>{spline.name}</Name>",
            b"SegmentLength": f"<SegmentLength>{_fmt(spline.segment_length, float_style)}</SegmentLength>",
            b"ControlPoints": f"<ControlPoints>{_point_xml(spline.control_points, float_style)}</ControlPoints>",
            b"ApproximationPoints": (
                f"<ApproximationPoints>{_point_xml(spline.approximation_points, float_style)}</ApproximationPoints>"
            ),
            b"Closed": "" if flag is None else f"<Closed>{int(flag)}</Closed>",
        }
        parts = _TOKEN.split(template)  # text, tag, text, tag, ..., text
        body = b"".join(owned.get(piece, "").encode("latin-1") if n % 2 else piece for n, piece in enumerate(parts))
        out += f"<k>{spline.name}</k>{_EOL}<v>".encode("latin-1") + body + f"</v>{_EOL}".encode("latin-1")
    out += _CLOSE
    return bytes(out)


def refresh_mapping(extras: bytes, spline: FeedbackSpline) -> bytes:
    """Rewrite ``ApproximationMapping`` in ``extras`` (u32 byte count + one u32 per control point: the index of the
    approximation point nearest that control point, searched forward). No mapping tag -> unchanged."""
    if not extras or not spline.approximation_points or not _MAPPING.search(extras):
        return extras
    approx = spline.approximation_points
    indices: list[int] = []
    cursor = 0
    for point in spline.control_points:
        best, best_d = cursor, math.inf
        for j in range(cursor, len(approx)):
            d = math.dist(point, approx[j])
            if d < best_d:
                best, best_d = j, d
            elif d > best_d + 4.0 * spline.segment_length:
                break
        indices.append(best)
        cursor = best
    payload = struct.pack(f"<I{len(indices)}I", 4 * len(indices), *indices)
    return _MAPPING.sub(lambda _m: b"<ApproximationMapping>CDATA[" + payload + b"]</ApproximationMapping>", extras)
