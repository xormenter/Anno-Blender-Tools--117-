from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from anno117_tools.core.schema.schema_registry import SchemaRegistry
from tools.dev_paths import REPO_ROOT

ROOT = REPO_ROOT


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_field_reference_default_schema(tmp_path: Path) -> None:
    module = _load("field_reference")
    written = module.generate(SchemaRegistry.load_default(), tmp_path)
    assert written
    model = [p for p in written if p.name == "MODEL.md"]
    assert model
    text = model[0].read_text(encoding="utf-8")
    assert text.startswith("# MODEL") and "## Fields" in text


def test_patched_manifest_inserts_wheels_before_tables() -> None:
    module = _load("build_extension")
    out = module.patched_manifest('id = "x"\n\n[permissions]\nfiles = "a"\n', [Path("a.whl")])
    assert out.index("wheels") < out.index("[permissions]")
    assert '"./wheels/a.whl"' in out
    again = module.patched_manifest(out, [Path("b.whl")])
    assert "a.whl" not in again and "b.whl" in again
