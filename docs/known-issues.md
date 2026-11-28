# Known issues

- Uncontained lists (T12): only the first consecutive run of an uncontained list is decoded. About 6% of ifo files
  interleave `Dummy` / `IntersectBox` with other tags (e.g. `Dummy x7, VersionNumber, Dummy x6`); items after the
  first run stay raw fragments (lossless, but not mapped).
- ifo files in the legacy flat style (no indentation, `</>` closes, CRLF after each leaf; about 0.1% of ifo, e.g.
  `limestone_heap_*.ifo`) round-trip EQUIVALENT, not byte-identical (whitespace only).
- `MODEL.MaterialLODInfos[].Indices` and `MODEL.Colors` color entries (`ColorN.r/g/b`) stay raw fragments.
- fc steps repeat `StartDummyId`/`TargetDummyId`; the second copy is raw, so id write-back updates only the first.
