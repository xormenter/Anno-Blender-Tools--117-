"""Parse and format numbers exactly as the game writes them (float32, C++ to_chars style)."""

from __future__ import annotations

import re

import numpy as np

from ..domain.asset_document import FloatStyle

_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


def to_float32(value: float) -> float:
    """Round ``value`` to the nearest float32 (keeps -0.0, inf and nan)."""
    with np.errstate(over="ignore"):
        return float(np.float32(value))


def parse_float(text: str) -> float | None:
    """Return the float32-rounded value of ``text`` or None if it is not a finite plain number."""
    s = text.strip()
    if not _FLOAT_RE.match(s):
        return None
    result = to_float32(float(s))
    if result != result or result in (float("inf"), float("-inf")):
        return None
    return result


def parse_int(text: str) -> int | None:
    """Parse a plain decimal integer (``-0`` gives 0); None otherwise."""
    s = text.strip()
    if not _INT_RE.match(s):
        return None
    return int(s)


def format_int(value: int) -> str:
    """Format an integer as decimal text."""
    return str(value)


def _f32(text: str) -> np.float32:
    with np.errstate(over="ignore"):
        return np.float32(text)


def _shortest(value: float) -> str:
    if value == 0.0:
        return "-0" if str(value).startswith("-") else "0"
    f32 = np.float32(value)
    sign = "-" if value < 0 else ""
    f32 = abs(f32)
    mag = float(f32)
    sci = ""
    for p in range(1, 10):
        sci = f"{mag:.{p - 1}e}"
        if p == 9 or _f32(sci) == f32:
            break
    mant, exp_s = sci.split("e")
    digits = mant.replace(".", "").rstrip("0") or "0"
    exp = int(exp_s)
    sci_text = digits[0] + ("." + digits[1:] if len(digits) > 1 else "")
    sci_text += f"e{'-' if exp < 0 else '+'}{abs(exp):02d}"
    if exp >= 0:
        if len(digits) <= exp + 1:
            fixed = digits + "0" * (exp + 1 - len(digits))
        else:
            fixed = digits[: exp + 1] + "." + digits[exp + 1 :]
    else:
        fixed = "0." + "0" * (-exp - 1) + digits
    return sign + (fixed if len(fixed) <= len(sci_text) else sci_text)


def format_float(value: float, style: FloatStyle) -> str:
    """Format a float32 value in the given style (SHORTEST or FIXED6)."""
    if style == FloatStyle.FIXED6:
        return f"{value:.6f}"
    return _shortest(value)


def float_text_matches(text: str, style: FloatStyle) -> bool:
    """True if ``text`` is exactly what ``format_float`` would write for its own value."""
    value = parse_float(text)
    return value is not None and format_float(value, style) == text
