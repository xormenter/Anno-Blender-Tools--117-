from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from anno117_tools.core.domain.asset_document import FloatStyle
from anno117_tools.core.feedback import spline_data_codec as codec
from anno117_tools.core.feedback.spline import FeedbackSpline

MAPPING = b"<ApproximationMapping>CDATA[\x0c\x00\x00\x00\x00\x00\x00\x00]</ApproximationMapping>\r\n"


def _node(data: bytes) -> bytes:
    m = re.search(rb"<SplineData>.*?</SplineData>", data, re.DOTALL)
    assert m
    return m.group(0)


def test_empty_node() -> None:
    assert codec.decode(b"<SplineData></SplineData>") == ()
    assert codec.encode(()) == b"<SplineData></SplineData>"


def test_round_trip_keeps_layout_and_unknown_tags() -> None:
    spline = FeedbackSpline.from_control_points("s", [(0, 0, 0), (1, 0, 0), (1, 0, 1)], 0.25, closed=True)
    first = codec.encode((spline,), (True,))
    assert codec.decode_closed(first) == (True,) and codec.decode(first)[0].control_points == spline.control_points
    # unknown tags before ControlPoints and a mapping after the approximation
    template = (
        b"<hasValue>1</hasValue>\r\n\x00@Name@\x00\r\n<Id>9</Id>\r\n\x00@Closed@\x00\r\n\x00@SegmentLength@\x00\r\n"
        b"\x00@ControlPoints@\x00\r\n\x00@ApproximationPoints@\x00\r\n" + MAPPING
    )
    raw = codec.encode((spline,), (True,), (template,))
    assert raw.index(b"<Id>9</Id>") < raw.index(b"<ControlPoints>")
    assert codec.encode(codec.decode(raw), codec.decode_closed(raw), codec.decode_extras(raw)) == raw
    refreshed = codec.refresh_mapping(codec.decode_extras(raw)[0], spline)
    assert refreshed.count(b"<ApproximationMapping>") == 1 and refreshed.count(b"<Id>9</Id>") == 1


@pytest.mark.corpus
def test_corpus_round_trip() -> None:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    files = [f for f in sorted((game / "data").rglob("*.fc")) if b"<ControlPoints>" in f.read_bytes()]
    limit = 25 if os.environ.get("ANNO117_TESTS") == "full" else 6
    for path in files[:limit]:
        node = _node(path.read_bytes())
        splines = codec.decode(node)
        assert splines
        closed, extras = codec.decode_closed(node), codec.decode_extras(node)
        outs = [codec.encode(splines, closed, extras, style) for style in FloatStyle]
        assert node in outs, path
        for tag, guess in zip(closed, codec.guess_closed(node), strict=True):
            if tag is not None:
                assert guess == tag
