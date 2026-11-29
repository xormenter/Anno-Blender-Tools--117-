"""anim.joint_mismatch and seq.element_vs_clip, with the rdm readers replaced by fakes."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from anno117_tools.core.domain.element import Element
from anno117_tools.core.geometry.animation_clip import AnimationClip
from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.core.validation.rules import sequences
from anno117_tools.core.validation.rules.sequences import ElementVsClipRule, JointMismatchRule

from .helpers import el, fv, ref, target

_EMPTY = np.zeros((1,))


def _clip(duration: float, *joints: str) -> AnimationClip:
    tracks = tuple((j, _EMPTY, _EMPTY, _EMPTY) for j in joints)
    return AnimationClip("c", duration, 15, tracks)


@pytest.fixture
def fake_files(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sequences, "_read", lambda _t, text: text.encode())
    skeleton = SimpleNamespace(joints=(SimpleNamespace(name=b"root"), SimpleNamespace(name=b"hand")))
    monkeypatch.setattr(sequences, "read_rdm_meshes", lambda _d: SimpleNamespace(skeletons=[skeleton]))
    clips = {b"ok.rdm": _clip(2.0, "root", "hand"), b"bad.rdm": _clip(2.0, "root", "tail", "wing")}
    monkeypatch.setattr(sequences, "read_rdm_animations", lambda data: [clips[data]])


def _model(*files: str) -> Element:
    animations = tuple(el("ANIMATION", f"a{i}", (fv("FileName", f),)) for i, f in enumerate(files))
    return el("MODEL", "m0", (fv("FileName", "rig.rdm"),), Animations=animations)


def _element(start: int, end: int) -> Element:
    fields = {"Type": 0, "StartTime": start, "EndTime": end, "ModelID": ref(unresolved_index=0), "AnimationID": 0}
    return el("SEQUENCE_Track_TrackElement", "e", tuple(fv(k, v) for k, v in fields.items()))


def _main(model: Element, *elements: Element) -> Element:
    track = el("SEQUENCE_Track", "t", TrackElement=elements)
    sequence = el("SEQUENCE", "s", (fv("SequenceID", 5),), Track=(track,))
    return el("MAIN", "m", Models=(model,), Sequences=(sequence,))


def _check(rule: JointMismatchRule | ElementVsClipRule, main: Element) -> list[Issue]:
    return list(rule.check(target(main)))


def test_joint_mismatch(fake_files: None) -> None:
    assert _check(JointMismatchRule(), _main(_model("ok.rdm"))) == []
    issues = _check(JointMismatchRule(), _main(_model("ok.rdm", "bad.rdm")))
    assert [i.code for i in issues] == ["anim.joint_mismatch"]
    assert issues[0].severity == Severity.WARNING and issues[0].element_uid == "a1"
    assert "tail" in issues[0].message and "wing" in issues[0].message


def test_joint_mismatch_needs_files() -> None:
    assert _check(JointMismatchRule(), _main(_model("ok.rdm", "bad.rdm"))) == []


def test_element_vs_clip(fake_files: None) -> None:
    rule = ElementVsClipRule()
    assert _check(rule, _main(_model("ok.rdm"), _element(0, 2000))) == []
    assert _check(rule, _main(_model("ok.rdm"), _element(1000, 5000))) == []  # two loops of the clip
    issues = _check(rule, _main(_model("ok.rdm"), _element(0, 3000)))
    assert [i.code for i in issues] == ["seq.element_vs_clip"]
    assert issues[0].severity == Severity.INFO and "3000 ms" in issues[0].message and "2000 ms" in issues[0].message
    assert _check(rule, _main(_model("ok.rdm"), _element(0, 500)))  # shorter than the clip


def test_element_vs_clip_skips_bad_references(fake_files: None) -> None:
    broken = el("SEQUENCE_Track_TrackElement", "e", (fv("Type", 0), fv("StartTime", 0), fv("EndTime", 9)))
    assert _check(ElementVsClipRule(), _main(_model("ok.rdm"), broken)) == []
