# "RS" compression (PC level files `MAPn.004`, `.008`, `.012`)

Status: **CONFIRMED.** Decoder: `tools/formats/rs_unpack.py`, re-implemented from
`DecodeRS()` in `NC.EXE` (0x00420670; the name comes from the developers' debug symbols).

## Test that proves it

PC `MAP0.004` (411,648 bytes) unpacks to exactly 833,184 bytes, the size stored in its
header and in the `.001` header, using 411,593 of the packed bytes (the rest is padding).
The result equals the **raw** PS1 Europe `MAP0.004` in 833,090 of 833,184 bytes (99.99%).
In an LZ format every copy refers to earlier output, so a decoding error would cascade
through the rest of the file; 94 isolated byte differences are therefore real differences
between the PC and PS1 data (single bytes, 65 places, regularly spaced: one field in a
series of records, still to be identified).

## Layout

| Bytes | Content |
|---|---|
| 0–2 | unpacked size, 24-bit little-endian |
| 3 | not used by `DecodeRS` (0 in MAP0) |
| then | blocks: 4-byte **big-endian** control word + up to 30 items |

Control word: bits 31…2 = one flag per item, first item = bit 31; bits 1…0 = **mode**.

| Flag | Item |
|---|---|
| 0 | one literal byte, copied to the output |
| 1 | 2-byte **big-endian** code: copy `(code >> (14 - mode)) + 3` bytes from `(code & (0x3FFF >> mode)) + 1` bytes back in the output (copies may overlap themselves) |

| Mode | Length | Max distance |
|---|---|---|
| 0 | 3–6 bytes | 16 KB |
| 1 | 3–10 | 8 KB |
| 2 | 3–18 | 4 KB |
| 3 | 3–34 | 2 KB |

Decoding stops as soon as the output reaches the unpacked size.

## Unpacked in place (CONFIRMED in the code, 2026-12-13)

`load_ffcd_fileHD` allocates the unpacked size (the `.001` header's word [7]) plus 0x800 bytes,
reads the packed file into the **end** of that buffer and `DecodeRS` writes the output from the
buffer's start. So a packed file must be smaller than the unpacked size + 0x800, and the output must
never overtake the input still to be read. All of it happens inside one heap of 0x3D08E4 bytes
(`MMU_InitHeap`, `MMU_Malloc`); the largest released level unpacks to 1,037,192 bytes (MAP12).
`tools/level/rs_pack.py` packs (greedy, the best of the four modes per block) and checks the
in-place condition block by block: MAP1's 1,002,312 bytes pack to 492,251 (Kalisto's file:
489,472 with padding) and unpack identically.

## Where it is used

`load_ffcd_checksum()` first checks the word-sum checksum of the loaded file and, when the
file is marked as packed, calls `DecodeRS()`. The PS1 Europe, Germany and USA discs store the
level files unpacked; the **PS1 Japan disc packs them with RS too** (CONFIRMED 2026-12-01: all
59 Japanese `.004/.008/.012` unpack; see `level-data.md`, regional layouts). The 94 bytes in which PC
`MAP0.004` differs from Europe sit in character records, object byte +0x16 and unvisited data
(`regional-levels.md`).
