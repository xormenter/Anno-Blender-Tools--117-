from __future__ import annotations

import logging
from pathlib import Path

import pytest

from anno117_tools.core.game_data.asset_record import AssetRecord
from anno117_tools.core.game_data.modops_overlay import ModOpsOverlay

NEW_ASSET = (
    "<Asset><Template>Unit</Template><BaseAssetGUID>5</BaseAssetGUID><Values><Standard><GUID>900</GUID>"
    "<Name>new</Name></Standard><Object><Variations><Item><Filename>a.rdm</Filename></Item>"
    "<Item><Filename>b.rdm</Filename></Item></Variations></Object>"
    "<Movement><RotationSpeed>90</RotationSpeed></Movement></Values></Asset>"
)


def _vanilla(guid: int) -> AssetRecord | None:
    if guid == 1:
        return AssetRecord(1, name="van", variations=("v.rdm",), rotation_speed=10.0)
    return None


def _write(root: Path, rel: str, body: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"<ModOps>{body}</ModOps>", encoding="utf-8")
    return path


def _read(root: Path) -> ModOpsOverlay:
    return ModOpsOverlay.read(root, _vanilla)


def test_add_new_asset(tmp_path: Path) -> None:
    body = f'<ModOp Type="addNextSibling" Path="//Assets/Asset[1]">{NEW_ASSET}</ModOp>'
    _write(tmp_path, "data/config/export/main/asset/Assets.xml", body)
    rec = _read(tmp_path).records()[900]
    assert rec == AssetRecord(900, "new", "Unit", 5, ("a.rdm", "b.rdm"), 90.0, None)


def test_legacy_and_root_level(tmp_path: Path) -> None:
    _write(tmp_path, "assets_x.xml", f'<ModOp Add="//Assets">{NEW_ASSET}</ModOp>')
    assert 900 in _read(tmp_path).records()


def test_replace_add_remove_variations(tmp_path: Path) -> None:
    items = "<Variations><Item><Filename>x</Filename></Item><Item><Filename>y</Filename></Item></Variations>"
    body = (
        f'<ModOp Type="replace" GUID="1,2" Path="/Values/Object/Variations">{items}</ModOp>'
        '<ModOp Type="add" GUID="1" Path="/Values/Object/Variations"><Item><Filename>z</Filename></Item></ModOp>'
        '<ModOp Type="remove" GUID="2" Path="/Values/Object/Variations/Item[1]"/>'
    )
    _write(tmp_path, "data/assets.xml", body)
    recs = _read(tmp_path).records()
    assert recs[1].variations == ("x", "y", "z")
    assert recs[1].name == "van"
    assert recs[2].variations == ()


def test_name_and_movement(tmp_path: Path) -> None:
    body = (
        '<ModOp Type="replace" GUID="1" Path="/Values/Standard/Name">renamed</ModOp>'
        '<ModOp Type="merge" GUID="1" Path="/Values/Movement"><SpotTurnRotationSpeed>45</SpotTurnRotationSpeed></ModOp>'
    )
    _write(tmp_path, "data/assets.xml", body)
    rec = _read(tmp_path).records()[1]
    assert (rec.name, rec.rotation_speed, rec.spot_turn_speed) == ("renamed", 10.0, 45.0)


def test_unsupported_ops_are_skipped(tmp_path: Path) -> None:
    body = (
        '<ModOp Type="replace" GUID="1" Path="/Values/Other">1</ModOp>\n'
        '<ModOp Type="remove" Path="//Assets/Asset[1]"/>\n'
        '<ModOp Type="replace" GUID="1" Condition="x" Path="/Values/Standard/Name">n</ModOp>'
    )
    _write(tmp_path, "data/assets.xml", body)
    overlay = _read(tmp_path)
    assert not overlay.records()
    assert len(overlay.skipped()) == 3
    assert overlay.skipped()[0] == "data/assets.xml:1 ModOp Type=replace Path=/Values/Other"
    assert ":2 " in overlay.skipped()[1]


def test_include_and_cycle(tmp_path: Path) -> None:
    _write(tmp_path, "data/assets.xml", '<Include File="inc/a.xml"/>')
    _write(
        tmp_path, "data/inc/a.xml", f'<Include File="../assets.xml"/><ModOp Type="add" Path="/x">{NEW_ASSET}</ModOp>'
    )
    overlay = _read(tmp_path)
    assert 900 in overlay.records()
    assert set(overlay.digests()) == {"data/assets.xml", "data/inc/a.xml"}


def test_include_escape_is_refused(tmp_path: Path) -> None:
    (tmp_path / "outside.xml").write_text(f'<ModOps><ModOp Type="add" Path="/x">{NEW_ASSET}</ModOp></ModOps>')
    mod = tmp_path / "mod"
    _write(mod, "data/assets.xml", '<Include File="../../outside.xml"/>')
    overlay = _read(mod)
    assert not overlay.records()
    assert "outside mod folder" in overlay.skipped()[0]


def test_malformed_file_is_skipped_and_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    (tmp_path / "assets_bad.xml").write_text("<ModOps><ModOp")
    _write(tmp_path, "assets_ok.xml", f'<ModOp Type="add" Path="/x">{NEW_ASSET}</ModOp>')
    with caplog.at_level(logging.WARNING):
        overlay = _read(tmp_path)
    assert 900 in overlay.records()
    assert "assets_bad.xml" in caplog.text


def test_digests_and_is_current(tmp_path: Path) -> None:
    path = _write(tmp_path, "data/assets.xml", f'<ModOp Type="add" Path="/x">{NEW_ASSET}</ModOp>')
    overlay = _read(tmp_path)
    assert overlay.is_current(tmp_path)
    extra = _write(tmp_path, "data/assets_more.xml", "")
    assert not overlay.is_current(tmp_path)
    extra.unlink()
    assert overlay.is_current(tmp_path)
    path.write_text("<ModOps/>")
    assert not overlay.is_current(tmp_path)
