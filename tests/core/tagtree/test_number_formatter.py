import os

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from anno117_tools.core.domain.asset_document import FloatStyle
from anno117_tools.core.tagtree.number_formatter import (
    float_text_matches,
    format_float,
    format_int,
    parse_float,
    parse_int,
    to_float32,
)

S = FloatStyle.SHORTEST


def test_r6_examples() -> None:
    for text in ("0.23799658", "10", "-0", "-1.065433e-06", "1e-06", "1.3e+08"):
        value = parse_float(text)
        assert value is not None
        assert format_float(value, S) == text, text
        assert float_text_matches(text, S)


def test_negative_zero() -> None:
    nz = parse_float("-0")
    assert nz is not None and str(nz) == "-0.0"
    assert format_float(nz, S) == "-0"
    assert format_float(nz, FloatStyle.FIXED6) == "-0.000000"
    assert to_float32(-0.0) == 0.0 and str(to_float32(-0.0)) == "-0.0"


def test_fixed_vs_scientific_choice() -> None:
    assert format_float(0.001, S) == "0.001"
    assert format_float(0.0001, S) == "1e-04"
    assert format_float(10000.0, S) == "10000"
    assert format_float(1e7, S) == "1e+07"
    assert format_float(1.5, S) == "1.5"


def test_nine_digits_needed() -> None:
    v = float(np.float32(16777217.0))  # rounds to 16777216
    assert parse_float("16777217") == v
    x = float(np.nextafter(np.float32(1.0), np.float32(2.0)))
    assert format_float(x, S) == "1.0000001"
    assert parse_float(format_float(x, S)) == x


def test_fixed6_and_matches() -> None:
    assert format_float(0.5, FloatStyle.FIXED6) == "0.500000"
    assert float_text_matches("0.500000", FloatStyle.FIXED6)
    assert not float_text_matches("0.500000", S)
    assert not float_text_matches("abc", S)


def test_parse() -> None:
    assert parse_float("abc") is None
    assert parse_float("inf") is None
    assert parse_float("nan") is None
    assert parse_float("") is None
    assert parse_float("0.1") == float(np.float32(0.1))
    assert parse_int("-0") == 0
    assert parse_int("12") == 12
    assert parse_int("1.5") is None
    assert parse_int("x") is None
    assert format_int(-5) == "-5"


@settings(max_examples=10000 if os.environ.get("ANNO117_TESTS", "").lower() == "full" else 1000, deadline=None)
@given(st.floats(width=32, allow_nan=False, allow_infinity=False))
def test_shortest_property(v: float) -> None:
    text = format_float(v, S)
    back = parse_float(text)
    assert back is not None and back == v and str(back) == str(v)
    f32 = np.float32(v)
    mag = abs(float(f32))
    if mag != 0.0:
        digits = len(text.lower().split("e")[0].replace("-", "").replace(".", "").strip("0") or "0")
        if digits > 1:
            assert np.float32(f"{mag:.{digits - 2}e}") != np.float32(mag)
