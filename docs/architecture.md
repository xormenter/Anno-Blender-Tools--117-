# Architecture

The binding rules of the code base. If a change needs to break one of them, change this page in the same commit and say why.

## Layout

```
anno117_tools/              the Blender extension (only this folder is zipped)
  blender_manifest.toml
  __init__.py               register()/unregister() -> registration/
  registration/             class discovery and ordered (un)registration
  core/                     NO bpy. stdlib + numpy + vendor only
    domain/ schema/ tagtree/ codecs/ vfs/ geometry/ materials/ textures/
    game_data/ validation/ library/ infra/ sequences/ ...
  bridge/                   bpy allowed. Imports core, never ui
    properties/ mapping/ mesh/ materials/ textures/ library/ jobs/ services/ validation/ handlers/ ...
  ui/                       bpy. Imports bridge + core. No format or domain logic
    operators/ panels/ lists/ menus/ file_handlers/ gizmos/ overlays/
  vendor/annotoolbox_formats/   pinned slice of anno-toolbox (see VENDOR.md)
tests/    core/ (plain CPython, venv)   blender/ (inside Blender)   fixtures/ (synthetic files only)
tools/    dev tools: schema generator, corpus round trips, build_extension, run_blender_tests
docs/     this documentation
```

Every package folder under `core/` and `bridge/` has a short `README.md` with its contract. Keep it current when you change the folder.

## Language and import rules
- Code must run on Python 3.11 (test venv) and 3.13 (Blender 5.3): no `type X = ...`, no PEP 695 generics, no `typing.override`. Every module starts with `from __future__ import annotations`.
- Relative imports only inside `anno117_tools` (the extension is installed as `bl_ext.<repo>.anno117_tools`, so absolute imports break in Blender). Tests import absolutely.
- Layers, enforced by import-linter: `core` does not import `bridge`, `ui`, `bpy`, `mathutils`, `bmesh` or `gpu`; `bridge` does not import `ui`; `vendor` is imported only by `core/geometry/rdm_mesh_reader.py`, `rdm_mesh_writer.py` and `vertex_format.py`.
- No `print` (use `log = logging.getLogger(__name__)`), no bare `except`, no module-level mutable state (caches live in contexts and services), no `bpy.ops` in `core`/`bridge` (exceptions: armature edit mode in `armature_builder.py`, and worker scripts).
- One public class per file, file named after the class in snake_case. Small helper dataclasses used only by that class may share the file.
- Domain objects are `@dataclass(frozen=True, slots=True)`; collections are tuples.
- Type hints on every function, method, attribute and test helper. mypy is strict on `core`, normal on `bridge`/`ui` (with `fake-bpy-module`).
- `core/errors.py`, `core/domain/` and the other shared base types everything depends on: change them deliberately, with all dependants and tests in the same commit.

## The domain model: generic, schema-driven elements

There are no per-ConfigType dataclasses. Every node of a cfg/ifo/fc that the schema knows is an `Element`:

```
Element(spec="MODEL", uid="...",
        fields=(FieldValue("Name", "roof"), FieldValue("Position", (1.0, 0.0, -2.5)), ...),
        lists=(ChildList("Materials", (Element(spec="MATERIAL", ...), ...)),),
        raw=(RawFragment(b"<Unknown>1</Unknown>\r\n"),),
        order=("ConfigType", "Name", "~0", "Position", "Materials"),
        text=None)
```

- `spec` names an `ElementSpec` in the `SchemaRegistry`. Config nodes get their spec from their `<ConfigType>` text. File roots are pseudo-elements `CFG_FILE`, `IFO_FILE`, `FC_FILE`. A node whose spec cannot be determined becomes spec `RAW`: every child is a `RawFragment`, and it still occupies its index in its list.
- `fields` holds only fields that are present on disk. `FieldValue.value` by kind: INT/BOOL `int`; FLOAT `float` (rounded to float32); STRING/PATH/HEADING `str` (latin-1 text); BINARY `bytes`; VECTOR `tuple[float | None, ...]` (None = component absent); REF/NAME_REF `ElementRef`.
- `FieldValue.text` keeps the exact on-disk number text only where the number formatter would not reproduce it. Whoever changes the value drops it.
- `raw` holds every child the codec cannot map exactly (unknown tag, unexpected shape, duplicate key, partial vector...) as the exact serialized bytes. **When in doubt, keep it raw.**
- `order` stores entry ids in on-disk order (field key, list key, or `~<n>` for `raw[n]`). On encode, `core/codecs/entry_order.py` merges it with the schema order: stored ids keep their position, new entries go to their schema position, unreferenced raw fragments are appended. An element created from scratch has `order=()` and gets pure schema order.
- `uid` is a uuid4 hex set on decode and never written to files.
- `AssetDocument` is one file; `ModelAsset` is one asset (cfg + optional ifo + optional fc).

**References** (`ElementRef`): REF is an index into a list of the same file (`ModelID`, `ParticleID`), decoded as an unresolved index and resolved to a target uid by the reference pass; dangling indices stay unresolved (warning). NAME_REF (fc dummies and groups) is resolved by name. On encode the target's current position or name is written. Other index-like fields (`AnimationID`, `TargetID`, `SkeletonID`...) stay plain INT or raw.

## Schema (`core/schema/`)
- `FieldSpec.key` is the exact on-disk tag (`"DistanceScaleStartDistance;"`, `"Common [ModelCommon]"`; for flat vectors the base name of `Position.x/.y/.z`). Kinds: INT, FLOAT, BOOL, STRING, PATH, VECTOR, BINARY, REF, NAME_REF, HEADING.
- `ListSpec` describes a container list (`Models` holding `Config` items) or a repeated item tag (`Track`); for `Config` items the item's `<ConfigType>` picks the spec.
- Data lives in `core/schema/data/`: generated `graphics.json`, `info.json`, `feedback.json` (made by `tools/schema_gen/`, never hand-edited) plus hand-maintained `*_overlay.json` merged on load, and `enums.json`.
- `SchemaRegistry.load_default()` loads everything. Unknown spec names raise `SchemaError`.

## Numbers and text
- Float text is the shortest decimal that round-trips as float32, in C++ `to_chars` style; `-0` is preserved. A per-document `FloatStyle` (SHORTEST or FIXED6) is chosen on decode, whichever reproduces more of the file's float texts.
- Strings are latin-1 decoded. Anything that may hold bytes outside printable ASCII is stored escaped in Blender string properties via `core/infra/text_escape.py` (`\xNN`, `\\`). Raw fragments, `Name`/`PresetName` and BINARY values always go through it.

## Blender data layout (`bridge/properties`)
- `Object.anno` (`AnnoObjectProperties`): `kind`, `list_key`, `order`, `element` (`AnnoElementData`), `transform_index`, `model` (LODs), `asset` (data path, float styles, preamble, export switches, schema and coordinate versions, source hash).
- `AnnoElementData` stores one element: `fields` (`AnnoFieldItem` generic items), `raw` (`AnnoRawItem`), `order`, `text`, and `sub_elements`, a flattened depth-first list of child elements that are not Blender objects (transformers, sequences, tracks, feedback configs...).
- `Material.anno`, `Mesh.anno`, `Image.anno`, `Collection.anno`, `Scene.anno_project` hold the per-datablock state (data path, hashes, issues, mod folder...).
- Conversion `Element <-> AnnoElementData` happens **only** in `bridge/mapping/element_store.py` (`store_element`, `load_element`).
- Properties are generic and drawn from the schema: no dynamic PropertyGroup classes per ConfigType.

## Discovery instead of central lists
Modules declare well-known attributes and are found with `pkgutil.walk_packages`. Nobody edits a central list.

| What | Where | Attribute |
|---|---|---|
| bpy classes | any module under `bridge/` or `ui/` | `BPY_CLASSES`, `REGISTER_PRIORITY` (default 50), optional `register_extra()` / `unregister_extra()` |
| Mappers | `bridge/mapping/*_mapper.py` | `MAPPERS` |
| Validation rules | `core/validation/rules/*.py` | `RULES` |
| Fix-its | `bridge/validation/fixes/*.py` | `FIXES` (id -> callable) |
| Menu entries | any `ui/operators/*.py` | `MENU_ITEMS` (`MenuItem`) |

Priorities: 0 leaf PropertyGroups, 5 groups of groups, 10 top PropertyGroups and preferences, 30 operators, 40 menus, 50 panels, 55 child panels, 60 gizmos/overlays/handlers. Registration goes by ascending priority, unregistration in reverse.

## Object kinds and the scene tree
`bridge/kinds.py` lists the kinds: `ASSET, INFO_GROUP, FEEDBACK_GROUP, DUMMY_GROUP, MODEL, CLOTH, FILE, DECAL, LIGHT, PARTICLE, PART, IFO_BOX, IFO_POLYGON, IFO_HEIGHTMAP, DUMMY`. `PART` is any cfg part without a dedicated mapper: an Empty that holds its element so indices and data survive.

```
root Empty (ASSET)    element = MAIN (object lists: Models Clothes Files Particles Lights Decals Collisions)
 |- part objects      list_key = their list; bone-linked parts may be parented to another part
 |- Info Empty        element = IFO_FILE root; IFO_BOX / IFO_POLYGON / IFO_HEIGHTMAP
 `- Feedback Empty    element = FC_FILE root; DummyRoot groups -> DUMMY_GROUP -> DUMMY (recursive)
```
- Ownership on export: the items of an owner's object list are the descendants whose `anno.list_key` is that list key, sorted by `anno.order` then name. The walk does not descend into other owner kinds.
- Transforms: an element's transform relative to the asset is `root.matrix_world.inverted() @ obj.matrix_world` (never `matrix_basis`, so parenting with Keep Transform works).
- Native-backed fields (values shown by native Blender data: transform, light colour, decal extents, dummy position...) are recomputed from Blender on extract and keep their stored value and text when equal within tolerance.

## Mappers
A `Mapper` handles one element spec: `build(element, parent, ctx) -> Object` and `extract(obj, ctx) -> Element`, with `kind`, `spec_names`, `native_fields` and `object_lists`. `MapperRegistry.get(spec)` returns the mapper, else `PartMapper` (or the generic group mapper for `IFO_FILE`/`FC_FILE`). Two mappers for one spec is a `SchemaError` at discovery. `build` stores the element with `ctx.store(...)` and builds object-list children via `ctx.build_children(...)`; `extract` loads it with `ctx.load(...)`, updates native-backed fields and collects children with `ctx.extract_children(...)`.

## Import and export
- **Import:** resolve -> parse (pure, threadable) -> gather dependencies -> prefetch rdm/dds in a thread pool -> make sure library entries exist -> build on the main thread -> resolve references -> finalize. Missing files are placeholders plus an issue, never fatal. Cancel removes everything created.
- **Export** is built from Blender data alone and never reads the original file: extract -> compute (bounds, indices, vertex formats) -> validate -> plan which files to write -> write to a temp dir, then move atomically into `mod_root/<data_path>`. Unchanged vanilla dependencies and unchanged meshes/images (by hash) are not rewritten.
- **The round trip is the test:** import then export of an unedited vanilla file gives the same bytes (cfg, fc) or the same content (ifo). A difference is a codec or mapper bug, never something the exporter fixes by peeking at the original.

## Logging, errors, robustness
- Standard `logging`, `log = logging.getLogger(__name__)`; `core/infra/logging_setup.py` configures the package logger once (rotating file in the cache dir plus stderr). `debug` per-element detail, `info` phase summaries, `warning` skipped or degraded content, `error`/`exception` caught failures with path and uid. What the user must see goes into `Issue`s and short `self.report(...)` messages, never only the log.
- **Never crash Blender; degrade and continue.** Expected problems are typed errors from `core/errors.py` or `Issue`s. At every isolation boundary catch `Exception` (never bare, never `BaseException`), `log.exception(...)`, record an `Issue`, and continue with a placeholder: each list item in `build_children`, each rdm/texture prefetch and sub-file, each library entry in a worker, each validation rule, and every callback Blender calls directly (operator `execute`/`invoke`/`modal`, panel `draw`, handlers, gizmo draws, timers). Operators report the error and return `{'CANCELLED'}`; a failing `draw` shows a one-line error label.
- **Export is the exception:** if any element fails to extract or encode, that asset's export is blocked (nothing written). Other assets of "Export all" still export.
- Below the boundaries, `core` lets typed errors propagate. `except Exception: pass` is forbidden.

## Fixed ids
Operators are `anno.*` (import/export, add/make objects, LODs, fields, validation, library, jobs); panels are in the sidebar category "Anno" (`ANNO_PT_project`, `_asset`, `_element`, `_validation`, `_library`, `_feedback`, `_sequences`, material panel `ANNO_PT_material`). Grep `bl_idname` before inventing new names.

## Decisions worth remembering
- One generic element model plus schema instead of per-ConfigType classes; the schema grows without code changes.
- Entry order is stored per element, so byte-exact output does not depend on schema completeness.
- `tests/` and `tools/` live at the repo root, not in the extension folder.
- Registration and plugin lookup use module discovery instead of hand-kept lists.
- Before the library is built, FILE objects are placeholder Empties.
