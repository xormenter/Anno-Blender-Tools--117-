"""SchemaRegistry: element specs, root names and enums of the schema data files, read-only once loaded."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path

from ..domain.asset_document import FileType
from ..errors import SchemaError
from .element_spec import RAW_SPEC_NAME, ElementSpec
from .field_spec import FieldKind, FieldSpec, VectorStyle
from .schema_loader import load_enums, merge_overlay, parse_document, read_json

EnumRows = tuple[tuple[int | str, str, str], ...]

DATA_DIR = Path(__file__).parent / "data"
DEFAULT_BASE_FILES: tuple[str, ...] = ("graphics.json", "info.json", "feedback.json")
DEFAULT_ENUMS_FILE = "enums.json"


class SchemaRegistry:
    """All element specs of the loaded schema, the root element per file type and the enums.

    Create with load_default() or load_files(); keep the instance, nothing is cached globally.
    """

    def __init__(
        self,
        specs: Mapping[str, ElementSpec],
        roots: Mapping[FileType, str],
        enums: Mapping[str, EnumRows],
    ) -> None:
        table: dict[str, ElementSpec] = dict(specs)
        table.setdefault(RAW_SPEC_NAME, ElementSpec(name=RAW_SPEC_NAME, tag="", config_type=None))
        self._specs = table
        self._roots: dict[FileType, str] = dict(roots)
        self._enums: dict[str, EnumRows] = dict(enums)

    @staticmethod
    def load_default() -> SchemaRegistry:
        """Load every base file present in core/schema/data/ (missing files are skipped)."""
        paths = [DATA_DIR / name for name in DEFAULT_BASE_FILES if (DATA_DIR / name).exists()]
        return SchemaRegistry.load_files(paths, enums_path=DATA_DIR / DEFAULT_ENUMS_FILE)

    @staticmethod
    def load_files(paths: Sequence[Path], enums_path: Path | None = None) -> SchemaRegistry:
        """Load base schema files; each <stem>_overlay.json next to a base file is merged onto it.

        Raises SchemaError when a file is invalid, an element is defined twice, a file type has two
        roots, or a file redefines RAW.
        """
        specs: dict[str, ElementSpec] = {}
        roots: dict[FileType, str] = {}
        for path in paths:
            doc = read_json(path)
            overlay_path = path.with_name(f"{path.stem}_overlay.json")
            if overlay_path.exists():
                doc = merge_overlay(doc, read_json(overlay_path), overlay_path)
            file_type, root, file_specs = parse_document(doc, path)
            if file_type in roots:
                raise SchemaError(f"file type {file_type.value} has two schema files", path=str(path))
            for name, spec in file_specs.items():
                if name == RAW_SPEC_NAME:
                    raise SchemaError(f"element {name} is built in and cannot be defined", path=str(path))
                if name in specs:
                    raise SchemaError(f"element {name} is defined twice", path=str(path))
                specs[name] = spec
            roots[file_type] = root
        return SchemaRegistry(specs, roots, load_enums(enums_path))

    def spec(self, name: str) -> ElementSpec:
        """Return the element spec called name. Raises SchemaError when unknown."""
        found = self._specs.get(name)
        if found is None:
            raise SchemaError(f"unknown element spec {name!r}")
        return found

    def has_spec(self, name: str) -> bool:
        """True when an element spec called name exists (RAW always exists)."""
        return name in self._specs

    def spec_for_config_type(self, config_type: str, candidates: Sequence[str] | None = None) -> ElementSpec | None:
        """Return the first spec whose config_type equals config_type, or None.

        With candidates, only those spec names are searched, in the given order.
        """
        names: Iterable[str] = candidates if candidates is not None else tuple(self._specs)
        for name in names:
            found = self._specs.get(name)
            if found is not None and found.config_type == config_type:
                return found
        return None

    def root_spec(self, file_type: FileType) -> ElementSpec:
        """Return the root element spec of a file type. Raises SchemaError when none is defined."""
        root = self._roots.get(file_type)
        if root is None:
            raise SchemaError(f"no root element defined for {file_type.value}")
        return self.spec(root)

    def enum(self, name: str) -> EnumRows:
        """Return the rows (value, label, description) of an enum. Raises SchemaError when unknown."""
        rows = self._enums.get(name)
        if rows is None:
            raise SchemaError(f"unknown enum {name!r}")
        return rows

    def specs(self) -> Iterable[ElementSpec]:
        """All element specs, RAW included."""
        return tuple(self._specs.values())

    def validate(self) -> list[str]:
        """Return human-readable consistency problems; an empty list means the schema is consistent."""
        problems: list[str] = []
        for spec in self._specs.values():
            problems.extend(_element_problems(spec, self._specs.keys(), self._enums.keys()))
        problems.extend(_config_type_problems(self._specs.values()))
        for file_type, root in self._roots.items():
            if root not in self._specs:
                problems.append(f"root {root!r} of {file_type.value} names no element spec")
        return problems


def _element_problems(spec: ElementSpec, known_specs: Collection[str], enum_names: Collection[str]) -> list[str]:
    name = spec.name
    problems: list[str] = []
    field_keys = [field.key for field in spec.fields]
    list_keys = [item.key for item in spec.lists]
    for key in _duplicates(field_keys):
        problems.append(f"{name}: duplicate field key {key!r}")
    for key in _duplicates(list_keys):
        problems.append(f"{name}: duplicate list key {key!r}")
    for key in sorted(set(field_keys) & set(list_keys)):
        problems.append(f"{name}: {key!r} is both a field and a list")
    problems.extend(_order_problems(spec, field_keys + list_keys))
    if spec.tag == "Config" and not spec.config_type:
        problems.append(f"{name}: Config element has no config_type")
    for field in spec.fields:
        problems.extend(_field_problems(name, field, enum_names))
    for item in spec.lists:
        if not item.item_tag:
            problems.append(f"{name}: list {item.key!r} has an empty item_tag")
        if not item.item_specs:
            problems.append(f"{name}: list {item.key!r} names no item spec")
        for candidate in item.item_specs:
            if candidate != RAW_SPEC_NAME and candidate not in known_specs:
                problems.append(f"{name}: list {item.key!r} uses unknown item spec {candidate!r}")
    return problems


def _order_problems(spec: ElementSpec, keys: Sequence[str]) -> list[str]:
    counts = Counter(spec.order)
    problems: list[str] = []
    for key in keys:
        if counts[key] == 0:
            problems.append(f"{spec.name}: order misses {key!r}")
    for key, count in counts.items():
        if key not in keys:
            problems.append(f"{spec.name}: order names unknown entry {key!r}")
        elif count > 1:
            problems.append(f"{spec.name}: order repeats {key!r}")
    return problems


def _field_problems(element: str, field: FieldSpec, enum_names: Collection[str]) -> list[str]:
    label = f"{element}: field {field.key!r}"
    problems: list[str] = []
    if field.kind is FieldKind.VECTOR:
        if not field.components:
            problems.append(f"{label} is VECTOR without components")
        if field.vector_style is VectorStyle.NONE:
            problems.append(f"{label} is VECTOR without a style")
    if field.kind in (FieldKind.REF, FieldKind.NAME_REF) and not field.ref_list:
        problems.append(f"{label} is {field.kind.value} without ref_list")
    if field.enum is not None and field.enum not in enum_names:
        problems.append(f"{label} uses unknown enum {field.enum!r}")
    return problems


def _config_type_problems(specs: Iterable[ElementSpec]) -> list[str]:
    seen: dict[tuple[str, str], str] = {}
    problems: list[str] = []
    for spec in specs:
        if spec.config_type is None:
            continue
        key = (spec.config_type, spec.tag)
        other = seen.get(key)
        if other is not None:
            problems.append(f"{spec.name} and {other} share config_type {spec.config_type!r} with tag {spec.tag!r}")
        else:
            seen[key] = spec.name
    return problems


def _duplicates(keys: Sequence[str]) -> list[str]:
    counts = Counter(keys)
    return sorted(key for key, count in counts.items() if count > 1)
