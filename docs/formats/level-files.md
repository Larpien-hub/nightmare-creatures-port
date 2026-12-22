# Level files `MAPn.001` … `MAPn.012`

Each level slot `MAPn` (n = 0…21, two per folder `MAPk`) has up to three **sets** of four
files: `.001–.004`, `.005–.008`, `.009–.012`. Same naming and set pattern on PC and on all
four PS1 discs (see INVENTORY §5).

## What the three sets are (CONFIRMED, PC code + data, 2026-12-01)

**One set per kind of player character.** Each set is a complete copy of the level whose
player character (the `Perso` at `.003` offset 0) differs:

| Set | Files | Player character (texture page of the hero's meshes) | Loaded when |
|---|---|---|---|
| 1 | `.001–.004` | Ignatius (`_IGNA04`, 32 meshes) | normal game, first hero |
| 2 | `.005–.008` | the second hero (`_SHIR01`, 22 meshes; Nadia in the released game, HYPOTHESIS for the name link) | normal game, second hero |
| 3 | `.009–.012` | **a monster**, different per level (wolf, insect, rat, zombie, spider, hound, gargoyle, …) | the **"Play Monster" cheat** is on |

How the game picks the set (`build_filename_cd`, 0x004207D0, `"%sMAP%d\MAP%d.%03d"`):
* the extension of the first file is 1, 5 or 9 (the other three follow);
* the byte after the map number (0x008F09BE, restored from save games next to `level`) picks
  set 2 over set 1 (unless `game_pref` bit 2 forces set 1);
* set 3 is used when `game_pref+4` bit 0x1000 is on (cheat-menu entry 3, "Play Monster";
  the same flag switches off the hero's weapon trail in `set_trainee_prim` and the health
  regulation in `set_board_live_regl`), except in the `game_pref & 0x30` modes and the
  0x40000000 mode, **and only if the level has a monster version**: byte 4 of the level's
  12-byte entry in the level table (0x004B61BC) is the monster's character type, and 38
  (0x26) means "none" (then set 1 or 2 loads).

Checked on the data: the monster type in the level table matches set 3's player model in
every level (type 8 = wolf in MAP1, MAP8 and MAP14; 14 = insect in MAP0 and MAP13; 20 =
Pepys in MAP4, MAP11 and MAP19; …), and the four levels marked 38 (MAP15–MAP18) are exactly
the ones without a set 3. MAP20 has sets 1 and 2 (made for both heroes), MAP21 (menu
backdrop) only set 1. MAP20 sits in a hidden 21st entry of the level table (0x004B62AC: map 20,
no name, monster type 38) that the menus never step to; a game starts there only while the
nameless cheat is on (`docs/engine/cheats.md`). Character types:
[level-data.md](level-data.md#character-types).

| Component | PC size (MAP0) | PS1 size (MAP0, Europe) | Content | Status |
|---|---:|---:|---|---|
| `.001` | 669,696 | 997,376 | **texture archive**: header, page names, (PS1) story picture, palettes, 256×256 4-bit pages | **CONFIRMED** (code and data, see below) |
| `.002` | 4,096 | 432,128 | **sound bank**: role table + 74 PS1 "VAG" sample headers; PS1 with the sample data, PC without (it plays `DATA/WAV/<name>.WAV`) | **CONFIRMED**, see [sound-banks.md](sound-banks.md) |
| `.003` | 25,668 | 25,668 | **`game_data`**: the level's directory, tables of links into `.004` | **CONFIRMED** (`load_ffcd_file` copies it into the global `game_data`); PS1 USA: an older layout, 25,548 bytes; see [level-data.md](level-data.md) |
| `.004` | 411,648 | 833,184 | level data, format version **`V4.0`**: map header, 3,072-cell map grid, objects, characters, meshes, animations; **RS-packed on PC and PS1 Japan** (Japan also with 4-byte-shorter face records) | partly decoded, see [level-data.md](level-data.md); content across versions: [regional-levels.md](regional-levels.md) |

## `.001` texture archive

### Layout (**CONFIRMED** in `NC.EXE` and on all 59 archives of every version)

| Part | Size | Content |
|---|---|---|
| header | 0x28 bytes (PC, PS1 Europe and Germany; USA 0x0C, Japan 0x2C) | checksums, sizes, palette count, picture size (variants below) |
| name table | 32 × 16 bytes | page names: `char name[12]`, `u16 a`, `u16 b` |
| story picture | the header's picture size (PS1: 327,680 bytes; PC: none) | 320 × 512 in 16-bit colour (below) |
| palettes | count × 32 bytes | 16 colours each in the PS1 format (5-bit R, G, B; bit 15 = STP) |
| pages | 32 KB per name, in name order | 256 × 256 texels, 4 bits per texel, low nibble = left texel |
| padding | under 2,048 bytes | zeros up to the next CD sector |

The PC program's `GT_Trans_BF_Vram` (0x442340) reads the palette count (+0x20) and the picture
size (+0x24; −1 counts as 0), uploads the palettes from +0x228 + picture size, then the pages
from right after the last palette, 0x8000 bytes each, to video-memory texture page `b` − 1
(x = ((`b` − 1) mod 16) × 64, y = 256 when `b` − 1 ≥ 16). A set high byte of `b` would mean an
8-bit page of 0x10000 bytes; no archive has one. In the data, all 295 archives (59 per version)
hold exactly one full page per name after the palettes, followed only by zero bytes, and the
palettes of PS1 Europe, Germany and Japan read this way equal the PC's (all 21,270).

**Corrected 2026-12-01.** Until then our tools read the palettes from names + 0x200 up to a
fixed names + 0x37D8, and the pixels from there (0x3800 on the PC). That start is
13,784 − 32 × count bytes too late (PC MAP0: 1,336), so:

* every exported page was shifted: 48 texels sideways (modulo 64), plus some rows;
* on the PS1 the "palettes" were the first pixels of the story picture, which is why every PS1
  colour shown was a dark brown;
* the story picture itself was read 13,784 bytes late.

The error came to light when the N64's tiles did not line up with our pictures; the N64's tiles
are these pages cut along the game's 64-texel grid. Three measurements confirm the correction.
On the corrected pages the edges between pictures fall on multiples of 64 texels in both
directions, where the game's texture coordinates put them: none of 914 PS1 mesh faces on four
MAP0 pages crosses such a line. Second, the zero padding fits exactly. Third, the PS1 palettes
now equal the PC's.

### Three header variants (**CONFIRMED** on all 59 archives of every version)

| Version | Fields before the name table | Name table |
|---|---|---|
| PS1 USA (built 1997-09-26) | `u32 count, u32 id, u32 picture size` | 0x0C |
| PS1 Europe, Germany (1997-09-15) and PC | 4 × checksum, 4 × size, `u32 count, u32 picture size` | 0x28 |

**The PC header's eight words** (CONFIRMED 2026-12-13, MAP1 recomputed from its files, and in play: the
recreated level, [../MANCHE_TUBE.md](../MANCHE_TUBE.md)): [0] the `.001`'s own checksum (the u32 word sum
from 0x228 to its end), [1] [2] [3] the word sums of the `.002`, the `.003` and the **packed** `.004` as
stored (padding included), [4] [5] [6] the sizes of `.001`, `.002`, `.003`, [7] the **unpacked** size of
`.004` (the buffer `load_ffcd_fileHD` allocates). `load_ffcd_file` checks the sums at every load and
tries five times before it gives up. The level file name comes from the **map number** (0x8F09BC,
set by `load_level`, `build_filename_cd`: `MAP<n/2>\MAP<n>.<ext>`), the loading picture likewise
(`PIC\Image<n>.jpg`); a map number that no level-table entry has gets no "Play Monster" set (the
search ends on the hidden entry 20, whose monster byte is 38, "none").
| PS1 Japan (1998-01) | 4 × checksum, 4 × size, `u32 1, u32 count, u32 picture size` | 0x2C |

### PS1 story picture (**CONFIRMED**)

On the PS1 discs a **320 × 512 picture in 16-bit colour** (327,680 bytes, rows of 640 bytes)
sits between the name table and the palettes: the level's between-levels **story art** with
its caption, plus a grid of small portraits. Its size is in the header (0x50000 in the 58
archives that have one, 0 in `MAP21`). The PC version has none (it shows separate JPEGs from
`DATA/PIC`; on the PC the field is 0xFFFFFFFF, 0 in `MAP21`). HYPOTHESIS: the PS1 loads it
straight into its two 320 × 256 screen buffers.

### What differs between versions (**CONFIRMED** by fingerprints; recomputed after the correction)

| Comparison | Texture pages identical | Palettes | Story pictures |
|---|---|---|---|
| PC vs PS1 Europe | 1,056 of 1,059 | all 21,270 identical | (PC has none) |
| PS1 Germany vs Europe | **all 1,059** | all identical | **8 levels differ**: MAP1, 2, 3, 9, 10, 11, 12, 14 (all sets); in MAP1 the red blood is darkened (seen in the viewer) |
| PS1 Japan vs Europe | 997 of 1,059 | all identical | all 58 differ (HYPOTHESIS: Japanese captions) |
| PS1 USA vs Europe | 990 of 1,059 | other palettes (counts differ in 55 of 59 archives) | 11 of 58 identical |

So the PC textures are the European PS1 textures, and the German edit touches story
pictures (and other files), not level textures. The earlier finding that the USA "packs its
art differently" (63 of 1,089 pages identical) came from the misread start, which lands
elsewhere in the USA's archives because their palette counts differ.

| Offset | Size | Field | Status |
|---|---|---|---|
| 0x0000 | 4 × u32 | **checksums** of the four component files: the 32-bit sum of all little-endian u32 words. Word 0 = `.001` itself from the end of the name table (any start in the zero gap 0x168–0x228) to the end of the file; words 1–3 = the whole `.002`, `.003`, `.004` (on PC: the packed `.004`) | **CONFIRMED** (algorithm read from `load_ffcd_checksum()` in `NC.EXE`; values recomputed for MAP0 on PC, PS1 Europe and Germany) |
| 0x0010 | 4 × u32 | sizes of the four component files (`.004`: its *unpacked* size on PC) | CONFIRMED for MAP0 (PC, PS1 Europe) |
| 0x0020 | u32 | **number of palettes** (389 in PC MAP0) | **CONFIRMED** (`GT_Trans_BF_Vram`) |
| 0x0024 | u32 | **size of the story picture** after the name table (PS1 0x50000; PC 0xFFFFFFFF = none; 0 in `MAP21`) | **CONFIRMED** (code and data) |
| 0x0028 | 32 × 16 B | page names: `char name[12]` (e.g. `T_01_01.TEX`, `_LOUP01.TEX`), `u16 a` (0), `u16 b` | names CONFIRMED; one page per name (MAP0: 20) |
| 0x0228 | picture size | (PS1) the story picture | CONFIRMED |
| then | count × 32 B | the palettes | CONFIRMED; placement in video memory: [level-data.md](level-data.md) |
| then | 32 KB per name | the pages, in name order | CONFIRMED |

`b` in the name table is 7–16 for the level's own pages (`T_01_xx`) and 22–31 for
character, creature and in-game display pages (`_IGNA04`, `INGAME00–03`, `_DEMON01/02`,
`_ZOMBY01`, `_LOUP01`, `_GARG02` in MAP0): **`b` − 1 is the video-memory texture page** the
page is loaded to (CONFIRMED in `GT_Trans_BF_Vram`, above).

Tool: `tools/formats/lev_tex.py` (export), viewer `tools/viewers/textures.html`.

## `.004` level data

* Raw on PS1 (USA and Europe): starts with the ASCII version string **`V4.0`**, followed
  by u32 values that look like a table of section sizes (`0x0C00`, `0x28`, `0x4B00`, …).
  CONFIRMED (bytes), meaning of the table unknown.
* PC: packed with Kalisto's "RS" LZ compression (see [rs-compression.md](rs-compression.md)).
  **CONFIRMED**: PC `MAP0.004` unpacks to 833,184 bytes and then equals the raw PS1 Europe
  `MAP0.004` in 99.99% of bytes (94 single-byte differences, still to be identified).
  So the PC level data is the European PS1 level data, not a separate conversion.
