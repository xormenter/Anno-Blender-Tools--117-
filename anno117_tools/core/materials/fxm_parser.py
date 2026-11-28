"""Parser for ``.fxm`` material descriptions (``material``, ``[option:]``, ``section``, ``define``, typed params)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..errors import ReadError
from .material_schema import ParamKind, ParamSpec, SectionSpec

_TOKEN = re.compile(
    r"""(?P<ws>\s+|//[^\n]*|/\*.*?\*/)
      |(?P<str>"(?:[^"\\]|\\.)*")
      |(?P<word>[A-Za-z0-9_.+\-]+)
      |(?P<punct>[{}\[\](),=:;])""",
    re.S | re.X,
)

_TEXTURE_TYPES = frozenset({"Texture2D", "Texture2DArray", "TextureCube", "Texture3D"})
_VECTOR_KINDS = {"float2": (ParamKind.VECTOR2, 2), "float3": (ParamKind.VECTOR3, 3), "float4": (ParamKind.VECTOR4, 4)}

_Value = str | float | bool | tuple[float, ...]
_Token = tuple[str, str]


@dataclass(frozen=True, slots=True)
class FxmMaterial:
    """Result of :func:`parse_fxm`."""

    name: str
    options: tuple[str, ...]
    sections: tuple[SectionSpec, ...]


def _tokenize(text: str) -> list[_Token]:
    tokens: list[_Token] = []
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m is None:
            raise ReadError(f"unexpected character {text[pos]!r} at offset {pos}")
        pos = m.end()
        kind = m.lastgroup
        if kind is not None and kind != "ws":
            tokens.append((kind, m.group()))
    return tokens


def _to_number(word: str) -> float | None:
    try:
        return float(word)
    except ValueError:
        return None


class _Parser:
    def __init__(self, tokens: list[_Token]) -> None:
        self.t = tokens
        self.i = 0

    def peek(self) -> _Token | None:
        return self.t[self.i] if self.i < len(self.t) else None

    def next(self) -> _Token:
        tok = self.peek()
        if tok is None:
            raise ReadError("unexpected end of file")
        self.i += 1
        return tok

    def at_punct(self, ch: str) -> bool:
        return self.peek() == ("punct", ch)

    def expect_punct(self, ch: str) -> None:
        tok = self.next()
        if tok != ("punct", ch):
            raise ReadError(f"expected {ch!r}, found {tok[1]!r}")

    def word(self) -> str:
        tok = self.next()
        if tok[0] != "word":
            raise ReadError(f"expected a name, found {tok[1]!r}")
        return tok[1]

    def bracket(self) -> tuple[str, list[str]]:
        """``[key: a, b]`` -> (key, [a, b])."""
        self.expect_punct("[")
        key = self.word().lower()
        values: list[str] = []
        if self.at_punct(":"):
            self.next()
        while not self.at_punct("]"):
            tok = self.next()
            if tok[0] == "word":
                values.append(tok[1])
        self.expect_punct("]")
        return key, values

    def value(self) -> _Value:
        toks: list[_Token] = []
        depth = 0
        while True:
            tok = self.peek()
            if tok is None:
                raise ReadError("unexpected end of file in value")
            if tok[0] == "punct":
                if tok[1] == "(":
                    depth += 1
                elif tok[1] == ")":
                    depth -= 1
                elif depth == 0 and tok[1] in ",}":
                    break
            toks.append(self.next())
        if len(toks) == 1:
            kind, text = toks[0]
            if kind == "str":
                return text[1:-1]
            low = text.lower()
            if low in ("true", "false"):
                return low == "true"
            num = _to_number(text)
            return num if num is not None else text
        if len(toks) > 1 and toks[1] == ("punct", "("):
            return tuple(n for k, w in toks if k == "word" and (n := _to_number(w)) is not None)
        return " ".join(w for _, w in toks)

    def props(self) -> dict[str, _Value]:
        self.expect_punct("{")
        out: dict[str, _Value] = {}
        while not self.at_punct("}"):
            if self.at_punct(","):
                self.next()
                continue
            key = self.word().lower()
            self.expect_punct("=")
            out[key] = self.value()
        self.expect_punct("}")
        return out


def _scalar(v: _Value | None) -> float | None:
    if isinstance(v, tuple):
        return v[0] if v else None
    if isinstance(v, bool):
        return float(v)
    return v if isinstance(v, float) else None


def _vector(v: _Value | None, n: int) -> tuple[float, ...] | None:
    """A vector default; ``color(0.6)`` broadcasts to all components."""
    if not isinstance(v, tuple) or not v:
        return None
    return tuple(v[i] if i < len(v) else v[-1] for i in range(n))


def _text(v: _Value | None) -> str:
    return v if isinstance(v, str) else ""


def _build_param(kind_word: str, name: str, props: dict[str, _Value]) -> ParamSpec | None:
    label = _text(props.get("name")) or name
    desc = _text(props.get("desc"))
    lo, hi = _scalar(props.get("min")), _scalar(props.get("max"))
    default = props.get("default")
    num = _scalar(default)

    def make(
        kind: ParamKind, value: tuple[float, ...] | float | int | bool | None, define: str | None = None
    ) -> ParamSpec:
        return ParamSpec(name, kind, value, define, lo, hi, label, desc)

    if kind_word == "define":
        if _text(props.get("type")).lower() == "int":
            return make(ParamKind.INT_DEFINE, int(num) if num is not None else 0)
        return make(ParamKind.BOOL_DEFINE, bool(default))
    if kind_word in _TEXTURE_TYPES:
        define = props.get("define")
        return make(ParamKind.TEXTURE, None, define if isinstance(define, str) else None)
    if kind_word == "color":
        return make(ParamKind.COLOR, _vector(default, 3))
    if kind_word in _VECTOR_KINDS:
        kind, n = _VECTOR_KINDS[kind_word]
        return make(kind, _vector(default, n))
    if kind_word == "float":
        return make(ParamKind.FLOAT, num)
    if kind_word in ("int", "uint"):
        return make(ParamKind.INT, int(num) if num is not None else None)
    if kind_word == "bool":
        return make(ParamKind.BOOL_DEFINE, bool(default))
    return None


def _parse_items(p: _Parser) -> tuple[ParamSpec, ...]:
    params: list[ParamSpec] = []
    p.expect_punct("{")
    while not p.at_punct("}"):
        kind_word = p.word()
        name = p.word()
        while p.at_punct("["):
            p.bracket()
        spec = _build_param(kind_word, name, p.props())
        if spec is not None:
            params.append(spec)
    p.expect_punct("}")
    return tuple(params)


def parse_fxm(text: str) -> FxmMaterial:
    """Parse the text of one ``.fxm`` file. Raises :class:`ReadError` on malformed input."""
    p = _Parser(_tokenize(text))
    if p.word() != "material":
        raise ReadError("no 'material' header")
    name = p.word()
    options: list[str] = []
    while p.at_punct("["):
        key, values = p.bracket()
        if key == "option":
            options.extend(values)
    p.expect_punct("{")
    sections: list[SectionSpec] = []
    loose: list[ParamSpec] = []
    while not p.at_punct("}"):
        if p.peek() == ("word", "section"):
            p.next()
            sec_name = p.word()
            required: list[str] = []
            while p.at_punct("["):
                key, values = p.bracket()
                if key == "required":
                    required.extend(values)
            sections.append(SectionSpec(sec_name, tuple(required), _parse_items(p)))
        else:
            kind_word = p.word()
            item_name = p.word()
            while p.at_punct("["):
                p.bracket()
            spec = _build_param(kind_word, item_name, p.props())
            if spec is not None:
                loose.append(spec)
    p.expect_punct("}")
    if loose:
        sections.insert(0, SectionSpec("", (), tuple(loose)))
    return FxmMaterial(name, tuple(options), tuple(sections))
