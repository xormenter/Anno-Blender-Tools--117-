"""Generate docs/reference/<file type>/<SPEC>.md from the schema.

Usage: python tools/field_reference.py [--out docs/reference]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anno117_tools.core.domain.asset_document import FileType  # noqa: E402
from anno117_tools.core.errors import SchemaError  # noqa: E402
from anno117_tools.core.schema.element_spec import ElementSpec  # noqa: E402
from anno117_tools.core.schema.schema_registry import SchemaRegistry  # noqa: E402


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_spec(spec: ElementSpec, registry: SchemaRegistry) -> str:
    """Return the Markdown page of one element spec (fields, lists, enum values)."""
    out = [f"# {spec.name}", ""]
    out.append(f"Tag `{spec.tag}`" + (f", ConfigType `{spec.config_type}`" if spec.config_type else "") + ".")
    if spec.help:
        out += ["", spec.help]
    if spec.fields:
        out += ["", "## Fields", "", "| Key | Kind | Optional | Default | Help |", "|---|---|---|---|---|"]
        for f in spec.fields:
            kind = f.kind.value + (f" ({','.join(f.components)})" if f.components else "")
            if f.enum:
                kind += f", enum `{f.enum}`"
            if f.ref_list or f.path_role:
                kind += f", {f.ref_list or f.path_role}"
            default = "" if f.default is None else f"`{f.default}`"
            out.append(f"| `{f.key}` | {_cell(kind)} | {'yes' if f.optional else 'no'} | {default} | {_cell(f.help)} |")
    if spec.lists:
        out += ["", "## Lists", "", "| Key | Item tag | Items | Ordered |", "|---|---|---|---|"]
        for item in spec.lists:
            names = ", ".join(f"[{n}]({n}.md)" for n in item.item_specs)
            out.append(f"| `{item.key}` | `{item.item_tag}` | {names} | {'yes' if item.ordered else 'no'} |")
    for name in sorted({f.enum for f in spec.fields if f.enum}):
        try:
            rows = registry.enum(name)
        except SchemaError:
            continue
        out += ["", f"## Enum `{name}`", "", "| Value | Label |", "|---|---|"]
        for row in rows:
            out.append(f"| {row[0]} | {_cell(str(row[1]))} |")
    return "\n".join(out) + "\n"


def generate(registry: SchemaRegistry, out_dir: Path) -> list[Path]:
    """Write one page per spec, grouped by the file type that owns it. Return the written paths."""
    owner: dict[str, str] = {}
    for file_type in FileType:
        try:
            root = registry.root_spec(file_type)
        except SchemaError:
            continue
        stack = [root.name]
        while stack:
            name = stack.pop()
            if name in owner or not registry.has_spec(name):
                continue
            owner[name] = file_type.value.lower()
            stack.extend(n for item in registry.spec(name).lists for n in item.item_specs)
    written: list[Path] = []
    for spec in registry.specs():
        path = out_dir / owner.get(spec.name, "shared") / f"{spec.name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_spec(spec, registry), encoding="utf-8")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "reference")
    args = parser.parse_args(argv)
    paths = generate(SchemaRegistry.load_default(), args.out)
    sys.stdout.write(f"{len(paths)} pages written to {args.out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
