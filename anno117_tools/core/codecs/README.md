# core/codecs

`ElementCodec` maps `TagNode` trees to schema-driven `Element` values and back (tasks/01 Section 4-6).

- `decode(node, spec, ctx)` / `decode_item(node, list_spec, ctx)`; `encode(element, ctx)` / `encode_item(element, list_spec, ctx)`.
- Guarantee: `apply_style(encode(decode(n)), CFG)` serializes to the bytes of `n` for CFG/FC documents. Everything
  the codec cannot reproduce exactly is kept as a `RawFragment` (exact bytes, tail included).
- Numbers: the value is parsed (float32); when `format_*` would not reproduce the on-disk text, the text is kept as a
  per-component override (`FieldValue.text`). The encoder uses an override only while it still parses to the value,
  so changing a value drops it automatically. This covers files in neither SHORTEST nor FIXED6 style.
- Strict shape (`DecodeContext.lenient_shape=False`, CFG/FC): a child that is empty, short-closed, unclosed or has
  whitespace other than what `apply_style(CFG)` writes (head/trail empty, tail CRLF) stays raw. A list item with such
  a shape becomes a `RAW` element whose `order == (WHOLE_NODE,)` and `raw[0]` holds the whole node; it is written back
  verbatim. Exception: the last child of a file root may have any tail (the document codec owns the file end).
- Lenient shape (IFO): flags and whitespace are ignored; `EncodeContext.empty_when_blank` writes blank items as `<i />`.
- File roots (nameless nodes): their own text is the preamble and is not stored by the codec.
- Item decode failures are logged, counted in `ctx.stats["decode_errors"]` and kept whole-raw.
- `entry_order.resolve_entry_order(element, spec)`: merge of stored order and schema order.
- `ctx.stats` counters: `raw_fragments`, `raw_containers`, `raw_elements`, `raw_whole_nodes`, `text_overrides`,
  `decode_errors`.

## Document level (T17)
- `document_codec.DocumentCodec`: whole file <-> `AssetDocument`. The ifo tree is nameless; its single `<Info>` child is
  decoded with `IFO_FILE` (tag `Info`) and re-wrapped on write. `AssetDocument.short_close` keeps legacy ifo files
  that close tags with `</>`.
- `reference_pass` (`resolve_references`, `make_encode_context`) and `asset_reader` (`read_asset`, `asset_files`) build on it.
- AssetDocument ending: a top-level file end other than the style default (CRLF for cfg/fc, nothing for ifo) is
  stored as latin-1 text in the file root's `Element.text` (file roots have no text of their own) and restored on write.
- NESTED vectors with components in a non-schema order stay raw (byte-exact), also in ifo.
