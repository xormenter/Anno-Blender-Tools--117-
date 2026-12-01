# Vendored anno-toolbox slice

Source: anno-toolbox (MIT, see `LICENSE-anno-toolbox.txt`), commit `62115ee158881c4fd63c716dcc74c8e199586abd`.

| File | Upstream path |
|---|---|
| `rdmread.py` | `src/annotoolbox/formats/rdmread.py` |
| `rdmwrite.py` | `src/annotoolbox/formats/rdmwrite.py` |
| `rdmlayout.py` | `src/annotoolbox/formats/rdmlayout.py` |
| `rdmio.py` | `src/annotoolbox/formats/rdmio.py` |

Upstream imports were already relative; nothing trimmed. Each file starts with the vendoring marker and a
file-level `# ruff: noqa: E501, UP031` (upstream style, not reformatted). Only `core/geometry/rdm_mesh_reader.py`,
`rdm_mesh_writer.py` and `vertex_format.py` may import this package (01 §2).

## Local patches (`# PATCH(anno117): <id>` in the code)

| Id | File | Change |
|---|---|---|
| D1 | read, write | `SRdmFile.header1_size` keeps header1's item size (117: 0x34, old files 0x30); new files 0x34 (`HEADER1_SIZE`) |
| D2 | read, write | `SRdmFile.export_path`: export info's third string pointer (+8) and its string; `None` = null pointer |
| D3 | read, write | `SMaterial.word8`: material record +8 u32; `SRdmMeshData.material_words`; new materials `0xFFFFFFFF` |
| D4 | read, write | `SRdmFile.header1_floats`: header1 +0x1c float block, written as the last block; `None` = null pointer |
| D5 | write | materials depth-first: each material record followed by its name and texture strings |
| D6 | read, write | strings decoded latin-1 (byte-lossless) and written back latin-1; text outside latin-1 falls back to utf-8 |
| D7 | write | skeletons with 0 joints allowed (joint pointer 0) |
| C4h | layout | `parse` accepts `C4h` (usage 5, type 6, subtype 0, count 4) |
| KNOWN | layout | adds `P4h_N4b_T2h_C4b`, `P3f_N4b_G4b_B4b_T2f_T2f_C4b`, `P3f_N4b_G4b_B4b_T2f_T2f_C4h`, `P3f_N4b_G4b_B4b_T2h_I4b_W4b` |
| PERF1 | read | speed only, same output: `records` slices items that need no zero-fill, a joint record is one unpack, an animation key block is one unpack with keys built column-wise (`_keys`) |
| PERF2 | read | new `read_rdm_key_blocks`: `read_rdm` with each track's keys an `SKeyBlock` (offset, count, item size) for bulk numpy decoding in core; `read_rdm` unchanged |

`write_rdm` and `write_animation_rdm` take the keyword arguments `header1_size`, `export_path`, `header1_floats`;
`write_file` passes them from `SRdmFile`. No alignment/padding patch was needed.

## Round trip (`tools/rdm_roundtrip_corpus.py --game "D:/Anno-Modding/Anno 117/data" --sample 2000 --seed 2026`)

| | Byte-identical | Field-equal only | Different | Errors |
|---|---|---|---|---|
| before patch | 40 (2.00%) | 1,960 | 0 | 0 |
| after patch | 2,000 (100%) | 0 | 0 | 0 |

Before-patch classes of the non-identical files: D1 1,916, D3 42, unclassified 2 (first difference reported).
