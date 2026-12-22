# N64 textures

Status labels: **CONFIRMED** = read from the N64 program (MIPS, big-endian, no debug names; read
with capstone) and checked on the data of every level; **HYPOTHESIS** = interpretation still to
test (nothing has been run in an emulator yet). Tool: `tools/formats/n64_tex.py` (`list`,
`compare`, `export`); viewer: `tools/viewers/textures.html`, version "N64 (USA)". The exported
pictures are game data: they stay in `work/viewers/textures/n64_usa/` and are never published.
Cartridge layout: [n64.md](n64.md). PC/PS1 texture archives: [level-files.md](level-files.md).

## Summary

* The N64's texture memory holds only 4 KB, so **every 256 × 256 PC/PS1 page was cut into its
  16 tiles of 64 × 64** (4 bits per pixel), along the grid the game's texture coordinates already
  respect: of the 3,040 tiles of the 205 pages that have a PS1 Europe page of the same name,
  **2,879 are identical, colour number for colour number**, to the PS1 square at the same place;
  167 pages are identical in every tile. (CONFIRMED)
* **The colours are the PC's**: 2,073 of the 2,141 global palettes are palettes of the PC version
  (equal in 15-bit colour, STP ignored), which are also those of PS1 Europe, Germany and Japan.
  (CONFIRMED)
* Corrected 2026-12-01: this page used to say that the pictures were re-arranged, re-scaled and
  re-quantised with new palettes. That came from our own misread PC/PS1 pages and PS1 palettes
  ([level-files.md](level-files.md)), not from the N64.
* **Pages are stored once for the whole cartridge** (209 files, 3,068 tiles) and the levels name
  the ones they use; **the palettes are one global list** of 2,141, of which each level loads the
  ones a bitmap selects (224–411). (CONFIRMED)
* **Every character page has only 4 tiles** (a quarter of the PS1 page's area); level and item
  pages keep 16. (CONFIRMED on all 404 page records.) The 4 tiles hold the PS1 page at half size,
  2 × 2 tiles in reading order: 45–83 % of their pixels equal every second PS1 pixel, so
  HYPOTHESIS: scaled with some filtering.
* 371 page names are the same as on the PS1; **N64-only pages**: `CREA.TEX` (the title's letters
  as tiles plus a few surfaces; menu backdrop, MAP19, level 22) and `_VIAN1_10` (one picture of a
  hanging carcass, MAP9); `_GARG01` and `_JOSE01` are reduced copies of PS1 pages. (CONFIRMED by
  name lists and by eye)
* **Meshes** name page file, tile and global palette in their drawing streams
  ([n64-models.md](n64-models.md)). **Floors, second floors and ceilings** name a page slot, a
  tile and an entry of a per-level palette table, and replace the PS1's texture coordinates with
  a small mapping record (below). Both are shown in colour in the model and level viewers; the
  texture viewer still shows N64 pages in grey or with a palette chosen by hand. **Walls** split
  each wall part into texture groups (a vertex mask, page slot, tile and palette entry each) with
  texel coordinates per face ("Walls" below), also drawn in colour in the level viewer.

## The parts (CONFIRMED)

### Texture-name file (the first file of each level's range)

Up to 32 records of 20 bytes, big-endian:

| Offset | Size | Content |
|---|---|---|
| +0 | 12 | name (`T_01_01.TEX`; one name is cut to 12 characters: `_VIAN1_10.TE`) |
| +12 | u16 | 0 |
| +14 | u8 | page slot, as on the PS1 (MAP0: 6–15 level pages, 16 the hero, 22–25 items, 26–30 creatures) |
| +15 | u8 | 0 |
| +16 | u16 | kind: 0 = item pages (`INGAME00–03`), 1 = level pages, 0x100 = character pages |
| +18 | u16 | the page file, numbered as the program counts (1-based: our file number + 1) |

### Page files

32,768 bytes = 16 tiles (186 files: level and item pages) or 8,192 bytes = 4 tiles (23 files: all
character pages). They sit in groups just before the level ranges; each file is named by exactly
one name, and levels share them (MAP0's `T_01_03` and `T_01_04` are in the group before level 22,
which uses them too). A **tile** = 64 × 64 pixels at 4 bits, 2,048 bytes, high nibble = left
pixel. The display list loads a tile from segment 8 + tile number × 2,048 as a 16-bit block
(RAM 0x80075DA8: `SETTIMG` 0xFD50), the 4 KB texture memory's natural unit. Tile *k* of a
16-tile page is the PC/PS1 page's square at column *k* mod 4, row *k* ÷ 4 (above; the pages that
differ change a few tiles, e.g. MAP18 `T_B_1`, MAP11 `T_12_6`, MAP17 `T_18_3`).

### Global palette file

The cartridge's last file (our 2,197; the program asks for file 0x896 with request word
0x89600001, RAM 0x8005F16C): **2,141 palettes × 16 colours** in the PS1's colour format (5-bit
red, green, blue; bit 15 = "STP"), stored big-endian. Half of the colours have STP set.
**2,073 of the 2,141 are PC palettes** (equal ignoring STP; 19,565 of the PC's 21,270 palettes,
duplicates across levels included, occur in it), so the file is essentially the PC's palettes
without duplicates; the other 68 are not traced yet. (Until 2026-12-01 this said that only 32 of
PS1 MAP0's palettes occur: our PS1 palettes were misread then, [level-files.md](level-files.md).)

### The level's palette list

Each level's **structure file** (the last file of its first range, 10,984 bytes, loaded at RAM
0x800B4B70) holds at +0x1254 a u32 count and at +0x1258 a 268-byte bitmap of the global palettes
the level uses (bit *i* of byte *i* ÷ 8, lowest bit first; the count equals the bits set in all
23 levels). The loader (RAM 0x8005F13C) copies the selected palettes in order into the level's
palette list; RAM 0x80076204 converts every colour to the N64's RGBA 5551
(red << 11 | green << 6 | blue << 1 | alpha, alpha = STP or not black, the PS1's own rule for
transparent black) and appends a **grey copy** of every palette (intensity = the brightest of red,
green and blue; RAM 0x8007639C; HYPOTHESIS: for an effect such as freezing). The display list
loads palette *n* from segment 0x0A + *n* × 32 (RAM 0x80075E08).

### Drawing (CONFIRMED in the code, partly)

The renderer collects polygons into batches (RAM 0x80075B70, two lists: HYPOTHESIS opaque and
transparent): a batch names a page slot, a tile of that page (0–15) and a palette number; the
tile number = the first tile of the slot's page (u16 table at RAM 0x800C4AB0) + the tile.
**Meshes** (decoded, [n64-models.md](n64-models.md)): each run of faces names the page file, the
tile and the global palette; at load time the game turns them into the table index and the
level-local palette (RAM 0x80065A40).

### Map sectors: floors, second floors, ceilings (CONFIRMED 2026-12-01)

The sector polygon blocks keep the PS1 layout ([map-sectors.md](map-sectors.md), big-endian)
with two changes, read from the builders (RAM 0x80062D98 floor, 0x80063774 ceiling, 0x800640A8
second floor) and checked on every level:

* The **texture word**: bits 12–15 = the page slot = the tile-table index (the texture record's
  slot − 1; the PS1 slot − 1), bits 0–11 = an entry of the level's **sector palette table**:
  `game_data` +0x1250 links to it, +0x124C gives its length; each entry is a u16 global palette
  number (0xFFFF = none), which the loader (RAM 0x8005F384) turns into a position in the level's
  palette list (RAM 0x80065930). The entry number equals the PS1 floor's palette number on 94 %
  of the floors and is within ±2 on 99.8 % (MAP0: PS1 palette 33 → entry 32, 57 → 58).
* The polygons have **no texture coordinates**; after the quad list follows a **12-byte mapping
  record**: byte 0 = t0, byte 1 = s0 (the texel of vertex 0, in the PC/PS1 page's coordinates),
  byte 2 (0; 128 in 32 of 23,687 records), byte 3 = flags (bits 0–3 = **the tile**; bits 4–7
  always 0), then s16 A, B, C, D: s = s0 + (dx A + dz B) / 4096, t = t0 + (dx C + dz D) / 4096,
  with dx, dz the stored x and z relative to vertex 0 (the code scales by 1/64 into 10.6 fixed
  point; constant at RAM 0x80002D50). The tile repeats, so a surface may run over several tiles'
  widths (the PS1 cannot).

Checks against the PC/PS1 (all 22 levels with a PC counterpart):

* The **tile is the 64 × 64 square** of the PC/PS1 page that the PS1 floor's coordinates lie in
  (row × 4 + column), and s0, t0 are the PS1 coordinates of vertex 0 in the agreeing cases below.
* Floors that stay inside one square use 714 distinct (square, tile, palette) combinations: in
  **696 the N64 tile is that square colour number for colour number, and in 693 of those the
  named palette is exactly the PC palette** (the 3 others: MAP21, the menu backdrop).
* Of the 4,693 floors, ceilings and second floors whose vertex lists equal PS1 Europe's, **2,637
  reproduce the PS1's coordinates within one texel** at every vertex (modulo the 64-texel tile;
  94–98 % of the plain axis-aligned mappings with one negative coefficient). The others carry
  their own mappings, typically the same orientation shifted by part of a tile, some turned by
  90°. They follow no single world grid (the phases vary). HYPOTHESIS: re-made so that
  neighbouring floors join up, to check by eye in the level viewer.
* Walls: "Walls" below.

### Walls (CONFIRMED 2026-12-02)

Read from the wall builder (RAM 0x800644EC: the byte stream at 0x80064A10–0x80064B48, its two
drawing paths at 0x80064BC8 and 0x80064F90) and checked on every wall of the 22 levels against
PS1 Europe. A wall part keeps the PS1 layout up to its vertices ([map-sectors.md](map-sectors.md):
heights, points, free vertices; all 31,988 wall edges end exactly at their stored size), but its
texturing moved:

* The PS1's **shade block** holds the shade bytes (one per vertex) and, right after them, a byte
  stream: the number of **groups**, one more byte (open: the builder passes it to RAM
  0x8006194C), then 9 bytes per group: its number of vertices, a **vertex mask** (u32,
  little-endian: bit k = the part's vertex k belongs to the group, which numbers its vertices in
  that order; bit 31 below), the **sector palette table entry** (u16, little-endian, as on the
  floors), the **page slot** (the texture record's slot − 1, as on the floors) and the **tile**.
* The polygon lists keep their places but changed meaning: **G1** = one count word, two unused
  words, then quads (a|b<<8, c|d<<8, **group number**) without texture coordinates of their
  own; **G2** is always empty; **K7** = quads (a|b<<8, c|d<<8, group number, 4 texture words);
  **K6** = triangles (a|b<<8, c, group number, 3 texture words). Vertex numbers count within the
  group.
* A **texture word** holds s / 2 in its low byte and t / 2 in its high byte, both signed: the
  builder multiplies each by 128 into the N64's 10.6 format, so one step is 2 texels of the
  64 × 64 tile, which repeats.
* Per group the builder loads the group's vertices once (an F3DEX2 `G_VTX` from segment 6),
  colours them with their shade byte (255 = full brightness), lets the K7 and K6 faces write
  their texture coordinates into them and draws all the group's faces with those, G1 quads
  included, as triangles (a, b, c) and (b, d, c). With mask bit 31 set (3,756 of 63,638 groups)
  every K7 quad gets four vertices of its own instead; their corners agree anyway (HYPOTHESIS:
  another draw pass, such as semi-transparency).

Checks (the 21 levels with a PS1 counterpart): every group's vertex count equals its mask's
bits (62,913 of 62,913); 113,963 of 113,999 K7 quads, mapped through their group's mask, are a
quad of the PS1 part; the page slot is the PS1 slot − 1 for 99.6 %, the tile is the 64 × 64
square of the PS1 coordinates for 99.2 %, and the texture coordinates reproduce the PS1's
within 2 texels (modulo the tile) for 90.9 % (the rest are shifted by part of a tile, as many
floors are); all 15,365 G1 quads get their corners' coordinates from a K7 or K6 face of their
group, and no shared corner gets two different ones. Export: `lev_map.py n64_usa` writes one
surface per group (page, palette, tile, texels per vertex): 63,638 groups, 266,820 triangles,
none without a page, a palette or coordinates. In the level viewer MAP0 shows the PC's bricks
and windows in the same places, lit brighter (the N64's re-made lighting).

## Compared with PS1 Europe (CONFIRMED, `n64_tex.py compare`)

* **371 page names the same**, 12 only on the N64, 8 only on the PS1, 42 in another slot.
* **Slots**: the page in the PS1's slot 21 (the hero `_IGNA04`, or `INGAME01` / `INGAME02` /
  `INGAME03` in some levels) is in slot 16 on the N64; MAP9, MAP15–17, MAP19 and the menu
  backdrop MAP21 renumber more pages.
* **Only on the N64**: `_GARG01` where the PS1 has `_GARG02` (MAP0, 7, 9, 12, 19; a reduced copy
  of the PS1 page), `_JOSE01` next to `JOSE01` (MAP17; a reduced copy), `CREA.TEX` (MAP19, MAP21,
  level 22: the title's letters as separate tiles and a few surfaces; HYPOTHESIS: the N64 menu
  builds its title from 3D letters), `_VIAN1_10` (MAP9: one 64 × 64 picture of a hanging carcass,
  the rest of its 4 tiles empty), `_CROWL01` in MAP19, `T_08_5` in MAP16 and MAP0's `T_01_02` in
  the hidden test room MAP20 (which also has 39 extra sectors).
* **Only on the PS1**: MAP9's `A_10_1` and `T_10_10`, MAP15's `_ZOMBY01`, and `_GARG02`.
* `CREA.TEX`, `_VIAN1_10`, `_JOSE01` and `_GARG01` exist on no PS1 or PC disc.
* **Level 22** (N64 only) uses MAP0's `T_01_03–05`, `T_01_08–10`, MAP13's `T14_1–2`, MAP3's
  `T_04_2`, `CREA.TEX` and eight creature pages.

## Other per-level files found on the way (CONFIRMED)

* The **second `V4.0` file** (16–33 KB) is a **64 × 64 grid over the level**: "V4.0", 4,096 u16
  offsets (counted from +4), then per cell a list of the N64 sector records inside it, ended by
  0xFFFF (MAP0: 498 non-empty cells, records 0–1,301 of its 1,302). HYPOTHESIS: for finding the
  sector under a position (the PS1 uses its fixed 3,072-cell map for that).
* The file two after it (6,144 bytes; not in MAP20 and level 22) is a **table of 3,072 u16: PS1
  sector number → N64 record** (3,072 = none). It agrees with every sector `lev_map.py` had
  numbered by outline and names the 73 whose outline the N64 changed; `lev_map.py` now numbers
  the N64 sectors with it.
* The level's **structure file** (above) belongs to a family of files tagged 0x2440 … 0x24F0
  in their first word (MAP0: files 579–589 and 619); the rest of it is not decoded.

## Open

* Why many floors and walls got new mappings; the walls' mask bit 31 and the second byte of
  their group stream; the 68 global palettes that are
  not PC palettes and the record's byte 2 = 128; colouring the N64 pages "as in game" from the
  meshes' and floors' palettes.
* The rest of the structure file and the 0x24x0 family; the meaning of the grey palette copies.
