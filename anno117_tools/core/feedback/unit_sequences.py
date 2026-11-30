"""The sequences of a unit ``.cfg`` with their animation clips resolved."""

from __future__ import annotations

import logging
import re
from xml.etree import ElementTree

from ..errors import ReadError
from .unit_sequence import UnitSequence

log = logging.getLogger(__name__)

_ANIMATION_TYPE = 0
# Game cfgs contain tags such as <Common [Substance]>; keep only the leading name.
_ODD_TAG = re.compile(rb"<(/?)([A-Za-z_][\w.\-]*)[^\w.\-<>/][^<>/]*>")


def _simple_tag(match: re.Match[bytes]) -> bytes:
    return b"<" + match.group(1) + match.group(2) + b">"


def _text(element: ElementTree.Element, tag: str) -> str:
    child = element.find(tag)
    return (child.text or "").strip() if child is not None else ""


def _number(text: str, default: float) -> float:
    try:
        return float(text)
    except ValueError:
        return default


def _int(text: str) -> int | None:
    try:
        return int(text)
    except ValueError:
        return None


class UnitSequences:
    """All sequences of one unit ``.cfg`` by ``SequenceID``."""

    def __init__(self, sequences: tuple[UnitSequence, ...]) -> None:
        self._sequences = sequences
        self._by_id = {s.sequence_id: s for s in sequences}

    @staticmethod
    def parse(data: bytes, source: str = "") -> UnitSequences:
        """``AnimationID`` indexes the Animations of ``Models/Config[ModelID]``; its FileName is the clip."""
        try:
            root = ElementTree.fromstring(data)
        except ElementTree.ParseError:
            try:
                root = ElementTree.fromstring(_ODD_TAG.sub(_simple_tag, data))
            except ElementTree.ParseError as exc:
                raise ReadError(f"unit cfg is not valid XML: {exc}", path=source or None) from exc
        models = [
            [_text(anim, "FileName").replace("\\", "/") for anim in model.findall("Animations/Config")]
            for model in root.findall("Models/Config")
        ]
        found: list[UnitSequence] = []
        for config in root.findall("Sequences/Config"):
            sequence_id = _int(_text(config, "SequenceID"))
            if sequence_id is None:
                log.warning("sequence without SequenceID in %s", source)
                continue
            speed = _number(_text(config, "Speed"), 1.0)
            looped = _text(config, "Looped") not in ("", "0")
            clips: list[tuple[str, float, bool]] = []
            for element in config.findall("Track/TrackElement"):
                if _int(_text(element, "Type")) != _ANIMATION_TYPE:
                    continue
                model = _int(_text(element, "ModelID")) or 0
                index = _int(_text(element, "AnimationID"))
                files = models[model] if 0 <= model < len(models) else []
                if index is None or not 0 <= index < len(files) or not files[index]:
                    log.warning("sequence %d in %s: dangling AnimationID %s", sequence_id, source, index)
                    continue
                clips.append((files[index], speed, looped))
            found.append(UnitSequence(sequence_id, tuple(clips)))
        return UnitSequences(tuple(found))

    def ids(self) -> tuple[int, ...]:
        return tuple(s.sequence_id for s in self._sequences)

    def get(self, sequence_id: int) -> UnitSequence | None:
        return self._by_id.get(sequence_id)
