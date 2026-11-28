# core/tagtree

Reader, writer and formatting for the tag-tree text format of cfg, ifo and fc files. Pure Python, no `bpy`.

## Contract

- **No XML parser.** cfg/ifo/fc are not XML (bracket headings, `;` in names, `</>`, `<Foo/>`, raw bytes). `read_tree(bytes) -> TagNode` and `write_tree(TagNode) -> bytes` are a port of anno-toolbox `isd2070.parse/serialize`.
- **Byte exact.** `write_tree(read_tree(b)) == b` for every vanilla cfg/ifo/fc (checked on all 12,782 ifo, all 1,293 fc and 2,000 sampled cfg files). Whitespace around tags is kept in `head`/`tail`/`trail`; text is latin-1, stripped of ` \t\r\n` only (control bytes such as 0x0b stay in the value); entities such as `&lt;` stay as written.
- The root is a nameless `TagNode`; its children are the top-level nodes. Bytes before the first tag (a BOM) are `root.text`/`root.trail`/`root.head`.
- **Linear time**, iterative writer (no recursion limit on deep trees).
- `ReadError` is raised only for a cut-short `CDATA[` block. Anything else parses.

## Quirks

- Tag names are opaque latin-1 strings: `Common [ModelCommon]`, `DistanceScaleStartDistance;`.
- `</>` sets `short=True`; `<Name/>` sets `empty=True`. The name of `<i />` is captured as `"i "` (trailing space) and kept so the round trip is exact. **Consumers compare names of `empty` nodes with `name.rstrip()`.**
- `closed=False`: the file ended inside the node (the writer then writes no close tag).
- `head` of a leaf can hold whitespace that precedes the text (`<Name> x</Name>`); a code that replaces `text` of a read node should reset `head`/`trail` or call `apply_style`.
- A close tag pops the innermost node whatever its name; a close tag with nothing open, and a second text segment in one node (text after a child), are not representable. None occurs in vanilla.
- `verbatim` nodes (raw fragments) are written as exactly those bytes, tail included.

## apply_style(root, style)

Gives a built tree the formatting of the game (`verbatim` nodes are skipped).

| Style | Rules (measured on vanilla) |
|---|---|
| `CFG`, `FC` | no indentation; open tag of a node with children is followed directly by the first child; every leaf and every close tag ends with CRLF; empty text leaf is `<Name></Name>\r\n`. Reproduces 399/400 cfg and 400/400 fc files. |
| `IFO` | two-space indentation per depth, CRLF line ends, never `</>`, no line break after the last top-level close tag; `empty` nodes are written `<name />` (name normalised to `name.rstrip() + " "`). Reproduces 394/400 files; the other 6 use `</>` (content-equal). |
