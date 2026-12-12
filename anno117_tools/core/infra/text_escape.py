"""Reversible escaping of arbitrary bytes into printable text for Blender string properties (docs/architecture.md).

Rules: bytes 0x20-0x7E are kept, except backslash which becomes `\\`; every other byte becomes `\\xNN`
(lowercase hex). `unescape(escape(b)) == b` for every byte string.
"""

from __future__ import annotations

import string

_BACKSLASH: int = 0x5C
_HEX_DIGITS: frozenset[str] = frozenset(string.hexdigits)


def escape(data: bytes) -> str:
    """Escape bytes into printable ASCII text."""
    parts: list[str] = []
    for byte in data:
        if byte == _BACKSLASH:
            parts.append("\\\\")
        elif 0x20 <= byte <= 0x7E:
            parts.append(chr(byte))
        else:
            parts.append(f"\\x{byte:02x}")
    return "".join(parts)


def unescape(text: str) -> bytes:
    """Reverse of `escape`. Raises ValueError on text that `escape` could not have produced."""
    out = bytearray()
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char != "\\":
            code = ord(char)
            if not 0x20 <= code <= 0x7E:
                raise ValueError(f"unescaped character {char!r} at position {index}")
            out.append(code)
            index += 1
            continue
        if index + 1 >= length:
            raise ValueError("dangling backslash at end of escaped text")
        marker = text[index + 1]
        if marker == "\\":
            out.append(_BACKSLASH)
            index += 2
        elif marker == "x":
            digits = text[index + 2 : index + 4]
            if len(digits) != 2 or not all(char in _HEX_DIGITS for char in digits):
                raise ValueError(f"invalid \\x escape at position {index}")
            out.append(int(digits, 16))
            index += 4
        else:
            raise ValueError(f"unknown escape '\\{marker}' at position {index}")
    return bytes(out)


def escape_text(text: str) -> str:
    """Escape a latin-1 `str`. Raises UnicodeEncodeError for characters outside latin-1."""
    return escape(text.encode("latin-1"))


def unescape_text(text: str) -> str:
    """Reverse of `escape_text`, returning a latin-1 `str`."""
    return unescape(text).decode("latin-1")
