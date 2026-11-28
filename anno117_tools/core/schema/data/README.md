# Schema data format (authoritative)

One base file per file type, plus an optional overlay with the same shape:

| File | Role |
|---|---|
| `graphics.json` + `graphics_overlay.json` | cfg (CFG_FILE) |
| `info.json` + `info_overlay.json` | ifo (IFO_FILE) |
| `feedback.json` + `feedback_overlay.json` | fc (FC_FILE) |
| `enums.json` | enum tables |

Generated base files are produced by `tools/schema_gen/` and never edited by hand. Overlays are
hand-maintained.

## Base file

```json
{
  "schema_version": 1,
  "file_type": "CFG",
  "root": "CFG_FILE",
  "elements": {
    "CFG_FILE": {"tag": "", "config_type": null, "entries": [
        {"list": "Config", "container": false, "item_tag": "Config", "item_specs": ["MAIN"]}]},
    "MODEL": {"tag": "Config", "config_type": "MODEL", "keep_order": false, "help": "",
      "entries": [
        {"field": "ConfigType", "kind": "STRING", "optional": false},
        {"field": "Name", "kind": "STRING"},
        {"field": "Position", "kind": "VECTOR", "components": ["x", "y", "z"], "style": "FLAT"},
        {"field": "AABBMin", "kind": "VECTOR", "components": ["x", "y", "z"], "style": "NESTED"},
        {"field": "FileName", "kind": "PATH", "path_role": "rdm"},
        {"field": "ModelID", "kind": "REF", "ref_list": "Models"},
        {"list": "Transformer", "container": true, "item_tag": "Config",
         "item_specs": ["ORIENTATION_TRANSFORM", "BONELINK_TRANSFORM"]},
        {"list": "Materials", "container": true, "item_tag": "Config", "item_specs": ["MATERIAL"]}
      ]}
  }
}
```

- `schema_version`: must be `1`. Other values raise `SchemaError`.
- `file_type`: `CFG`, `IFO` or `FC`. Each file type has exactly one base file.
- `root`: name of the root element (`CFG_FILE`, `IFO_FILE`, `FC_FILE`).
- `elements`: object, element name → element definition.

### Element attributes

| Attribute | Default | Meaning |
|---|---|---|
| `tag` | `""` | on-disk tag of the element node |
| `config_type` | `null` | ConfigType text of Config nodes (spec picked by it) |
| `keep_order` | `false` | entry order varies per element (MATERIAL) |
| `help` | `""` | text for the UI |
| `entries` | `[]` | fields and lists, in canonical order |

`entries` order becomes `ElementSpec.order`.

### Field entries (`{"field": ...}`) become `FieldSpec`

| Attribute | Maps to | Default |
|---|---|---|
| `field` | `key` (exact on-disk tag; base name for FLAT vectors) | required |
| `kind` | `FieldKind`: INT, FLOAT, BOOL, STRING, PATH, VECTOR, BINARY, REF, NAME_REF, HEADING | required |
| `components` | `components` (VECTOR) | `[]` |
| `style` | `vector_style`: NONE, FLAT, NESTED (VECTOR) | `NONE` |
| `optional` | `optional` | `true` |
| `default` | `default` (list → tuple) | `null` |
| `enum` | `enum` (name in `enums.json`) | `null` |
| `ref_list` | `ref_list` (REF and NAME_REF) | `null` |
| `ref_id_field` | `ref_id_field` (NAME_REF) | `null` |
| `path_role` | `path_role`: rdm, cfg, texture, rdp, anim, other | `null` |
| `bool_words` | `bool_words` (fc writes True/False) | `false` |
| `help` | `help` | `""` |
| `min`, `max` | `min`, `max` (numbers) | `null` |

Unknown attributes are an error.

### List entries (`{"list": ...}`) become `ListSpec`

| Attribute | Maps to | Default |
|---|---|---|
| `list` | `key`: container tag (`container: true`) or repeated item tag | required |
| `container` | `container` | `false` |
| `item_tag` | `item_tag` | required |
| `item_specs` | `item_specs`; with `item_tag: "Config"` the ConfigType picks the spec | required |
| `ordered` | `ordered` | `true` |

Unknown attributes are an error.

## Overlay file (`<stem>_overlay.json`)

Same shape. Only the parts that differ are given. The overlay is merged onto the base file it sits
next to:

- **Element attributes** `tag`, `config_type`, `keep_order`, `help` replace the base value.
- **Entries** are matched by their `field` or `list` key. Given attributes replace the base attributes
  one by one. Example: `{"field": "ModelID", "kind": "REF", "ref_list": "Models"}` changes only
  those attributes.
- **New entries** (no matching key) are inserted after the entry named by `"after": "<key>"`. Without
  `after` they are appended. Several new entries after the same anchor keep their overlay order.
- **Remove**: `{"field": "X", "remove": true}` (or `"list"`) deletes the base entry.
  Removing an unknown entry is an error.
- **New elements** (not in the base) are added whole.
- `file_type` and `root` in an overlay replace the base values.

Unknown `after` names are an error.

## enums.json

```json
{"schema_version": 1, "enums": {"<Name>": [[value, "Label", "description"], ...]}}
```

`value` is an integer or string. Fields refer to an enum with `"enum": "<Name>"`.

## Consistency rules (`SchemaRegistry.validate()`)

- every `item_specs` name exists (or is `RAW`);
- field keys and list keys are each unique within an element, and no key is both;
- `order` contains every key exactly once;
- VECTOR fields have `components` and a `style`;
- REF and NAME_REF fields have `ref_list`;
- referenced enums exist;
- Config elements (`tag: "Config"`) have a `config_type`;
- no two elements share a `config_type` with the same `tag`;
- each root element exists.

Loading errors raise `SchemaError` that names the file and element.
