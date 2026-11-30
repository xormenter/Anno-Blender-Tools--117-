from __future__ import annotations

import os
from pathlib import Path

import pytest

from anno117_tools.core.errors import ReadError
from anno117_tools.core.feedback.unit_sequences import UnitSequences

_CFG = b"""<Config><ConfigType>MAIN</ConfigType>
<Models><Config><ConfigType>MODEL</ConfigType><Animations><Config><ConfigType>ANIMATION</ConfigType>
<FileName>data/a/idle.rdm</FileName><LoopCount>0</LoopCount><Scale>1</Scale></Config>
<Config><ConfigType>ANIMATION</ConfigType>
<FileName>data\\a\\walk.rdm</FileName><LoopCount>0</LoopCount><Scale>1</Scale></Config>
</Animations></Config></Models>
<Sequences><Config><ConfigType>SEQUENCE</ConfigType>
<SequenceID>10</SequenceID><Speed>1.5</Speed><Looped>1</Looped>
<Track><TrackID>1</TrackID>
<TrackElement><Type>0</Type><StartTime>0</StartTime><EndTime>100</EndTime><ModelID>0</ModelID><AnimationID>1</AnimationID></TrackElement>
<TrackElement><Type>0</Type><StartTime>0</StartTime><EndTime>100</EndTime><ModelID>0</ModelID><AnimationID>0</AnimationID></TrackElement>
</Track></Config>
<Config><ConfigType>SEQUENCE</ConfigType>
<SequenceID>11</SequenceID><Speed>1</Speed><Looped>0</Looped>
<Track><TrackID>1</TrackID>
<TrackElement><Type>2</Type><StartTime>0</StartTime><EndTime>100</EndTime><Condition>32</Condition></TrackElement>
<TrackElement><Type>0</Type><StartTime>0</StartTime><EndTime>100</EndTime><AnimationID>7</AnimationID></TrackElement>
</Track></Config>
</Sequences></Config>"""


def test_parse_resolves_animation_ids_in_order() -> None:
    seqs = UnitSequences.parse(_CFG)
    assert seqs.ids() == (10, 11)
    seq = seqs.get(10)
    assert seq is not None
    assert seq.clips == (("data/a/walk.rdm", 1.5, True), ("data/a/idle.rdm", 1.5, True))
    assert seq.primary == ("data/a/walk.rdm", 1.5, True)


def test_non_animation_and_dangling_elements_give_no_clips() -> None:
    seqs = UnitSequences.parse(_CFG)
    seq = seqs.get(11)
    assert seq is not None
    assert seq.clips == ()
    assert seq.primary is None
    assert seqs.get(99) is None


def test_bad_xml_raises_read_error() -> None:
    with pytest.raises(ReadError):
        UnitSequences.parse(b"<Config>", "x.cfg")


@pytest.mark.corpus
def test_corpus_resident_cfgs_parse() -> None:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    root = game / "data" / "base" / "graphics" / "celtic" / "units" / "inhabitants" / "residents"
    cfgs = sorted(root.glob("*/*.cfg"))[:3]
    assert cfgs
    for path in cfgs:
        seqs = UnitSequences.parse(path.read_bytes(), str(path))
        assert seqs.ids()
        primaries = [s.primary for i in seqs.ids() if (s := seqs.get(i)) is not None]
        assert any(p is not None and p[0].endswith((".rdm", ".fbx")) for p in primaries)
