from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from materials_stubs import DictSource, DiskSource, fixture_text


@pytest.fixture
def stub_source() -> DictSource:
    common = fixture_text("sample_common.fxm").encode()
    cut = fixture_text("sample_cut_out.fxm").encode()
    fx = fixture_text("sample_effect.fx").encode()
    cloth = b"MaterialRef CutOutSample;\n"
    return DictSource(
        {
            "data/shaders/materials/common.fxm": common,
            "data/shaders/materials/cutout.fxm": cut,
            "data/shaders/fx/model_pbr.fx": fx,
            "data/shaders/fx/cloth.fx": cloth,
        }
    )


@pytest.fixture
def game_source(game_dir: Path) -> DiskSource:
    return DiskSource(game_dir)
