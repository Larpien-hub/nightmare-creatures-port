# Map sectors: the level's architecture (`.004`)

Status labels: **CONFIRMED** = read from `NC.EXE` (function names from the developers' debug
symbols) and checked on the data; **HYPOTHESIS** = still to test.
Tools: `tools/formats/lev_map.py` (sectors, outlines and floor/ceiling polygons as JSON, a
top-down picture, built-in checks), viewers `tools/viewers/maps.html` (top-down, hover a
sector) and `tools/viewers/levels.html` (3D: textured floors, ceilings and walls).
Earlier notes (`level-data.md`) called these records "map cells"; the developers call them
**sectors** (`get_sect_floors_ceil`, `build_sector_*`), and so do we from now on.

## The idea

The walls, floors and ceilings of a level are **not stored as one mesh**. The level is cut
into sectors: areas in the ground plane with an outline of 3–8 edges, and optionally a first
floor, a second floor (an upper level, a bridge, a ramp) and a ceiling, each stored as its own
small textured polygon list. Walls hang off the outline edges. Every frame the game builds the
visible sectors' polygons (`build_sector_prim` → `build_sector_walls`,
`build_sector_first_floor`, `build_sector_second_floor`, `build_sector_first_ceil`; also
`build_middle_wall`). Characters find the floor under their feet with the same records
(`GT_RecalFloorPerso3D`).

**x is stored negated** everywhere in the sector data (outline, polygon vertices, the centre);
the bounding box and the start points use the plain x. Tools and this document use plain x
and heights growing upwards (the game's 3D space is x negated and y = −height).

## Map header (CONFIRMED, see `level-data.md`)

`.004` (PC: after RS unpacking) starts with the text `V4.0`, then: +0x04 number of sector
records (3,072 in all 22 levels: a fixed pool), +0x08 *n* (records start at (*n* + 0x16) × 16
= 0x3E0 in all 22 levels), +0x0C/+0x10 player start x/z, +0x14/+0x18 camera start x/z.

## Sector record, 36 bytes

| Offset | Content | Status |
|---|---|---|
| +0x00 u32 | flags, see below | |
| +0x04 u32 | bits 0–3 = **number of outline edges** (0 = free record); 4–8 visibility zone, 9–12 / 13–16 light level of the first / second floor, 17–20 break sound, 21–22 break message, 23–30 map-screen lines ("Word 1" below) | CONFIRMED (code + data) |
| +0x08 … +0x09 | 0 in every sector of the 22 levels (checked 2026-12-13); no reader found | |
| +0x0A s16 | −x of the sector's centre | CONFIRMED: the box centre in 20,151 of 20,151 sectors with floors/ceilings |
| +0x0C s16 | z of the centre | CONFIRMED (same check) |
| +0x0E / +0x10 s16 | **x min / x max** | CONFIRMED (code; equals the outline's extent in all sectors) |
| +0x12 / +0x14 s16 | **z min / z max** | CONFIRMED (same) |
| +0x16 s16 | **bounding radius**: the box's half-diagonal from the stored centre, rounded (26,027 of 26,433 sectors; the others have irregular outlines). `GT_IsNewWallInter` (0x432F40, the ray test) and `GT_IsArch` (0x447CC0) compare a ray's distance from the centre with it to skip sectors | CONFIRMED (code + data, 2026-12-13) |
| +0x18 u32 | **4 flag bits per outline edge** (edge *k* = bits 4*k* … 4*k*+3); not 0 = the edge carries wall data | CONFIRMED (code + data) |
| +0x1C u32 | offset (from the start of the records) → **outline** | CONFIRMED |
| +0x20 u32 | offset → **height indices and polygon blocks** | CONFIRMED |

Flags (+0x00), decoded 2026-12-02 from every routine that reads them (a scan of the program's
`test` / `and` instructions in the routines that load `maphead`, then the code in context). Count =
sectors of the PC levels' set 1 (26,433) with the bit; "run time" bits are 0 in the files. The
PS1 programs use the same bits (CONFIRMED 2026-12-04: PS1 USA's collision, floor, footstep and
map-screen routines, and `add_break_walls` in all four PS1 programs, compared with their PC twins;
[../engine/versions.md](../engine/versions.md)).

| Bit | Meaning | Status | Count |
|---|---|---|---:|
| 0x4 | read by the in-game map (`build_menu_view_map`) with an edge's breakable-wall bits: whether such an edge is drawn | HYPOTHESIS | 700 |
| 0x8 | the first floor is sorted 100 units further back (`build_sector_first_floor`) | CONFIRMED | 1,070 |
| 0x10 | on screen this frame (weather, effects, wall debris, object updates test it) | run time | 0 |
| 0x20 | visited by the ray test `GT_IsNewWallInter`; collision marker | run time | 0 |
| 0x40 | with 0x800: **the obstacle here breaks with a blow** (`GT_TestCollBreak` answers "kick the objects") | CONFIRMED | 357 (321 with 0x800) |
| 0x80 | with 0x800: **the obstacle here burns** (`GT_SetHeroFire` aims at its objects; the ray test passes it) | CONFIRMED | 167 (146 with 0x800) |
| 0x100 / 0x200 | the second floor / the ceiling is **sloped** (vertices carry their own heights) | CONFIRMED | 808 / 1,305 |
| 0x400 | stops the ray test in one of its modes (`GT_IsNewWallInter`) | HYPOTHESIS | 20 |
| 0x800 | **blocked for the hero**: every outline edge is a wall (`GT_TestCollHero`, `GT_RecalFloorPerso3D`); object event 31 and scripts set it, objects freeing their sectors clear it | CONFIRMED | 1,682 |
| 0x1000 / 0x2000 / 0x4000 | has a second floor / a ceiling / a first floor (`get_sect_floors_ceil`) | CONFIRMED | 1,611 / 4,840 / 19,014 |
| 0x8000 | free record (all 41,151 records with 0 edges; objects and characters never break walls there) | CONFIRMED | 0 |
| 0x10000 | **closed to the other characters** (`GT_TestCollPeople` treats the sector itself as blocked) | CONFIRMED | 130 |
| 0x20000 | always subdivided when drawn (floors, second floors, ceilings) and skipped by the ray test | CONFIRMED uses, meaning HYPOTHESIS | 192 |
| 0x80000 | **blocked for the other characters** (their collision tests 0x80800 at an edge, the hero's only 0x800) | CONFIRMED | 218 |
| 0x100000 | the map screen draws only sectors with it (HYPOTHESIS: set once the sector was seen) | run time | 0 |
| 0x200000 | **no footprints** (`GT_PlayStepSector` skips `GT_PiedAppel`, an option of the game settings) | CONFIRMED | 1,407 |
| 0x400000 | cleared with 0x800 and 0x400 when an object frees its sectors; no reader found | HYPOTHESIS: editor | 1,078 |
| 0x800000 / 0x1000000 | second floor / first floor **not drawn** until revealed: an object freeing the sector, or the walls breaking (`add_break_walls`) | CONFIRMED | 91 / 169 |
| 0x2000000 | no reader found | open | 744 |
| 0x4000000 | **second floor: the second footstep sound** (`GT_PlayStepSector` adds 2 to the step sound's number when the character stands on the second floor, 0x40444B; corrected 2026-12-13, [sound-banks.md](sound-banks.md)) | CONFIRMED | 196 |
| 0x10000000 / 0x8000000 | **second floor material**, as below (water 0x10000000, deep with both, fire 0x8000000 alone) | CONFIRMED | 86 (MAP6) / 0 |
| 0x20000000 | **first floor: the second footstep sound** (`GT_PlayStepSector` adds 2 to the step sound's number: sounds 3 and 4, the bank's slots 0xB0/0xB2, e.g. wood or paving slabs; [sound-banks.md](sound-banks.md)) | CONFIRMED | 1,589 |
| 0x80000000 / 0x40000000 | **first floor material**: 0x80000000 = water (steps splash); both = **deep water**: characters drown (`GT_FloorPersoDeadWater`), objects sink (`GT_SetObjDeadWater`), the other characters treat it as a wall; 0x40000000 alone = **fire floor**: hurts next to a burning object (`GT_IsPersoToucheObjFire`) | CONFIRMED | 2,169 / 1,889: deep 1,675, shallow 494, fire 214 |

**Word 1 (+0x04)** (CONFIRMED 2026-12-02 from its readers, and on the data):

| Bits | Content | Read by |
|---|---|---|
| 0–3 | number of outline edges | everywhere |
| 4–8 | **visibility zone** (0 = none; 30 at most in the data). When the camera stands in zone *z*, the zones listed for *z* are left out of the visible-sector list: occlusion culling. The lists sit in the **map header**, +0x30 + 8 (*z* − 1) (zones 1–30, four u16 each, 0 = none); the PC/PS1 code reads an equal copy in game data +0x581C + 8 *z*, the N64 code the header itself (RAM 0x800375D4, through game data +0x123C) | `init_build_map` |
| 9–12 / 13–16 | **light level** of the first / second floor (until now "floor types"): an index (0–9 in the data) into the level's light colours (u32 0x00BBGGRR, grey in every level, 0x80 = neutral): game data +0x57F8 on the PC/PS1, the N64 structure file +0x1F4C (equal in all 22 levels; the N64-only level 22 has a ramp from 0 to 0x80). Whatever stands on the floor takes that colour: characters (Perso +0x2E0, N64 +0x324, which also tints their effects), objects (OBJ +0x28), bats | `get_sect_floors_ceil`, `GT_MoveAnimObj`, `efx_add_ptitbat`, the floor code (N64 RAM 0x8000A944) |
| 17–20 | **break sound**: a pair in the table at RAM 0x8f1850 (122 sectors) | `add_break_walls` |
| 21–22 | **break message** (5 sectors) | `mes_break_walls` |
| 23–30 | **map-screen lines**: bit *k* = edge *k* is drawn on the in-game map, for sectors with the run-time bit 0x100000 | `build_menu_view_map` |

Checks (PC, set 1 of every level): the light level and the floor's mean shade byte correlate
(r = 0.52 over 17,178 floors; the mean shade climbs from 17 at level 0 to 128 at level 128); the
29,146 map bits all name an existing edge, and 81 % of the marked edges carry walls against
16.5 % of the unmarked ones; 15 levels use zones, with 330 hide pairs (250 of them mutual), and
zones that hide each other share only 23 edges (all open) where neighbouring zones that don't
share 983. In all 22 levels the map header's zone lists equal the PC's game-data copy for zones
1–30 (no sector uses zone 31; the header's bytes there belong to something else). Viewer:
`tools/viewers/levels.html`, "highlight sectors": the flags above, and the light levels, zones and
map lines in colour (`lev_map.py` exports the light levels and the zones' hide lists for every
version, the N64 included).

**Which records are sectors** (CONFIRMED, corrected 2026-12-01): every record with at least one
edge. An earlier version of this file counted only records with a floor or ceiling flag; that
missed the **6,282 sectors that have walls but no floor or ceiling** (pits, gaps, wall blocks).
Real sectors per level (PC, set 1): MAP0 1,302 · MAP1 1,481 · MAP2 1,702 · MAP3 1,714 ·
MAP4 2,009 · MAP5 2,028 · MAP6 1,673 · MAP7 1,797 · MAP8 1,945 · MAP9 1,742 · MAP10 1,779 ·
MAP11 1,633 · MAP12 1,699 · MAP13 1,328 · MAP14 1,115 · MAP15 147 · MAP16 97 · MAP17 53 ·
MAP18 282 · MAP19 675 · **MAP20 196 · MAP21 36** (not among the 20 table levels: MAP21 is the main
menu's backdrop; MAP20 is a hidden menu test room reached through the nameless cheat, whose wall
alcoves open menu screens; `docs/UNUSED_CONTENT.md`, `docs/engine/cheats.md`).
The level sets 1–3 of a level share the same sector data.

**The data region is fully accounted for** (CONFIRMED): in all 22 levels the 26,433 sectors'
data (outline + wall data, then the polygon blocks) form one unbroken chain: each sector's data
ends exactly where the next sector's outline begins, and the last one ends 0–2 bytes (padding)
before the lookup grid.

### Outline (CONFIRMED, `GT_RecalFloorPerso3D` + data)

At the +0x1C offset: s16 −x and s16 z of the first corner, then for each edge:

| s16 | Content |
|---|---|
| 0, 1 | −x, z of the edge's end corner (= start of the next edge) |
| 2, 3 | the edge's **unit normal** (x, z) in 4.12 fixed point (4096 = 1), pointing out of the sector; the edge direction is (value 3, −value 2) |
| 4 | edge length |
| 5 … | only if the edge's flag bits are not 0: **wall data**, value 5 = its size in s16 counted from value 5 (layout: next section) |

Checks on all 22 levels: every outline closes; its corners span exactly the sector's box; the
data ends exactly where the height block begins; all 97,823 lengths match the corners;
97,792 normals match the corners (31 point the other way or, in one MAP19 sector, a few
degrees off: a data quirk, worth a look when collisions are fixed). 3–8 edges per sector;
2,748 of the 20,151 sectors with floors/ceilings are concave (the polygon lists handle that).

### Wall data (CONFIRMED, `build_sector_walls` + `GT_RecalFloorPerso3D` + data)

An edge's wall data holds up to three **parts**, stacked from the bottom: **A**, the lower wall
(flag bit 1), **B**, the middle wall filling an opening (bit 2 = standing; its data is there if
bit 2 or 8 is set), and **C**, the upper wall (bit 4); "Part roles" below. Each part, in s16
values:

| Field | Content |
|---|---|
| W | low byte = number of stepped rows − 1; 0x4000 = extra top row at h1; 0x8000 = extra bottom row at h3 |
| h1, h2, h3, step | heights, stored as −height: the stepped rows start at h1 (h2 with 0x4000) and go down by step |
| npts, then npts × (−x, z) | points along the edge |
| nfree, then nfree × (−x, −height, z) | free vertices |
| n, then n s16 | one shade byte per vertex |
| G1 | group counts in the low and high byte; each group: a texture rectangle (uvA, uvB), then quads (a \| b << 8, c \| d << 8, texture word) |
| G2 | group counts in the low and high byte; each group: a texture word, then quads (a \| b << 8, c \| d << 8, uvA, uvB) |
| K7, then K7 × 7 | quads (a \| b << 8, c \| d << 8, texture word, 4 texture coordinates) |
| K6, then K6 × 6 | triangles (a \| b << 8, c, texture word, 3 texture coordinates) |

Vertices: a grid of rows × columns (columns = the edge's start corner, the points, its end
corner; rows = the heights above), numbered row by row, then the free vertices. A texture
rectangle gives the corners 0 = (uA, vA), 1 = (uB, vA), 2 = (uA, vB), 3 = (uB, vB); the
"low" and "high" groups are handled by identical code, each just has its own header (read
from the machine code: the decompiler drops the `>> 12` that turns the texture word into the
page slot, see 0x42CCDA). Texture word as on the floors: bits 12–15 page slot, bits 0–9
palette. Example, MAP0 sector 2, edge 2, part A: 3 columns × 3 rows (heights 932, 804,
724) = the step from this sector's floor (932) down to its neighbour's (724); two G1 quads
(rectangle u 0xC0–0xFF, v 0x00–0x3F) above two G2 quads (v 0x40–0x67): 2 world units per
texel throughout. Ramps use free vertices to follow their sloped edge (MAP0 sector 97).

Checks (22 levels, set 1): the parts of all 31,789 edges with wall data end exactly at the
stored size; all 133,315 polygons have valid vertex indices and existing page slots; all
3,754 free vertices lie in their edge's vertical plane; 45,779 of 45,779 G1 quads and 76,091
of 76,095 G2 quads follow the grid's row/column pattern; 10,664 of 10,790 K7 quads have one
flat texture mapping in the wall's plane. In the 3D viewer the walls meet the floors and their
stone and brick courses line up.

**Part roles** (CONFIRMED 2026-12-02 in `build_sector_walls`, `add_break_walls`, `build_middle_wall`,
`GT_TestCollBreak` and `GT_RecalFloorPerso3D`, and on the heights of every part of the 22 levels):

* **A, the lower wall**: starts at the neighbour's floor (24,349 of 25,338 parts) and rises to this
  sector's floor (a step), to the top of a sector without a floor (a building, a pillar) or to the
  neighbour's ceiling.
* **B, the middle wall**: fills an opening between A and C (A's top = B's bottom on 747 of 765
  edges, B's top = C's bottom on 1,008 of 1,134; median height 256). Bit 2 = it stands; **bit 8 =
  the hero's blow breaks it** (with bit 2) or it is broken (alone: its data stays, nothing draws).
  In the data bit 8 only comes with bit 2: 435 edges (values 10, 11, 14, 15) hold middle walls
  the hero can smash, 1,735 (values 2, 3, 6, 7) middle walls only a trigger brings down.
* **C, the upper wall**: above the opening: from this sector's ceiling up (a lintel, 1,840 of
  6,950 parts) or up to its second floor (the side of a raised floor, 2,648).
* Edges with A and C but no B are **openings** (754 of 770 have a gap; median 304 units, door
  height). Values: 1 (A only) 23,803 edges, 4 (C only) 5,046, 5 (A + C) 770, 6 (B + C) 667,
  2 (B) 504, 3 (A + B) 321, 7 (all three) 243, plus the bit-8 values above.
* **Drawing** (`build_sector_walls`): A, B, C are drawn when bit 1, 2, 4 is set; a broken B's
  data is skipped.
* **Breaking** (`add_break_walls(sector, mode)`): every standing middle wall of the sector falls
  (bit 2 cleared, bit 8 set). On screen the game first turns the B polygons into facets
  (`build_middle_wall`) and throws them as debris (`add_break_wall`), may show a message
  (`mes_break_walls`, sector word 1 bits 21–22) and plays the sector's break sound (word 1
  bits 17–20). Mode 0, the hero's blow (`GT_PersoActFrappeur` → `GT_TestCollBreak`, which only
  answers "break" for a sector with bit-8 edges), brings down only bit-8 walls; objects and
  waking characters ([level-data.md](level-data.md) "Object triggers") pass mode 1 and bring
  down every standing middle wall, unless the sector has flag 0x8000.
* **Collision** (`GT_RecalFloorPerso3D`): edges without a standing part are ignored (a broken
  middle wall no longer blocks); near an edge, C's bottom limits the character's head height
  (Perso +0x2DC) and, without a standing B, A's top acts as a step.
* Viewer: `tools/viewers/levels.html`, checkbox "wall parts" (green A, orange / red B, blue C).

The N64 keeps these parts; its texturing sits in the shade block and the lists changed meaning
([n64-textures.md](n64-textures.md) "Walls").

### Height indices and polygon blocks (CONFIRMED, `build_sector_*` + data)

At the +0x20 offset, s16 values *h*: *h*[0] = index of the ceiling block, *h*[1] = index of the
second-floor block; the first-floor block starts at index 2 when the sector has a first floor
(otherwise the next block starts there). An absent block's index points to the next free
position. `get_sect_floors_ceil` reads the heights as *h*[2], *h*[*h*[1]], *h*[*h*[0]].

Every block: s16 **height**, u16 **nv** (0 = no polygons), then nv vertices: (−x, z) on a
flat block, or (−x, z, −height) on a sloped one (ceiling with flag 0x200, second floor with
0x100; the first floor is always flat); then

| Field | Content |
|---|---|
| u16 | number of triangles *nt* |
| u16 | **texture**: bits 12–15 = page slot, bits 0–9 = palette number (bits 10–11 never set) |
| u16 | size of the shade bytes in s16 |
| nv bytes (padded) | **shade** per vertex: brightness, 128 = normal (PS1 texture × colour / 128); the game adds a brightness setting, clamps at 255 and fades to a fog colour with distance |
| *nt* × 5 s16 | triangle: vertex a \| b << 8, vertex c, three texture coordinates (u \| v << 8) |
| u16 | number of quads *nq* |
| *nq* × 6 s16 | quad: a \| b << 8, c \| d << 8, four texture coordinates; PS1 corner order (0 1 / 2 3: triangles 0-1-2 and 1-3-2) |

The page slot selects the `.001` page whose name-table value is slot + 1 (as for the meshes).
The palette number goes through the game's palette → CLUT table at `game_data` (`.003`)
+0x1204, which lists exactly the placement found before (palette *n* at x = 320 + 16 (*n* mod 4),
y = *n* div 4): the floor palette number **is** the `.001` palette index.

Checks (all 59 level sets): every surface's page slot exists; 47,672 of 51,056 floors,
13,736 of 14,399 ceilings and 4,495 of 4,735 second floors cover exactly the outline's area
(the others overlap their neighbours by a few units, e.g. a 140 × 140 floor quad over a
128 × 128 sector); 130,063 of 130,803 quads have texture coordinates that follow one flat
mapping (a wrong corner order fails most of them). In the 3D viewer the floors come out as
continuous cobbles, drains and grass. **Heights grow upwards**: the ceiling is higher than the
floor in all 4,789 sectors with both, the second floor at or above the first in all 520.

**Free records and pointers** (CONFIRMED 2026-12-13): every unused record (all 41,151) is
flags 0x8000, zeros, and both offsets (+0x1C, +0x20) pointing at the data start (0x1B000).
At load, `load_ffcd_file` adds the records' start to the two offsets of all 3,072 records (free ones
too); the game then reads them as pointers. The sector data may therefore lie anywhere after the
records (`tools/level/sectors.py` writes new sectors this way: [../MANCHE_TUBE.md](../MANCHE_TUBE.md)).

## Lookup grid (CONFIRMED)

`game_data` (`.003`) +0x1704 links to a record in `.004`: u32 `V4.0`, then 4,096 u16 byte
offsets (counted from the end of the u32), one per 512 × 512 square of a 64 × 64 grid
(square = x / 512 + 64 × (z / 512)); each points to a list of u16 sector indices that ends
with 0xFFFF. `GT_RecalFloorPerso3D` uses it to find the sectors under a character.
Checked: every listed sector's box overlaps its square (MAP0 3,658, MAP5 6,697, MAP20 504,
MAP21 79 entries; none outside), and the start point's square lists the sector that contains
the start point. **Which squares list a sector** (CONFIRMED on MAP0, MAP1, MAP5, MAP12, 2026-12-13):
those its box touches when grown by about 32 units: with a margin of 32 every original list is
contained in ours and 97.5 % of the squares are equal (larger margins add more; none drops an
original entry). A list holding a few more sectors than needed only costs the game some tests.
A rebuilt grid passed the game's own floor finding in the recreated level (runs "manche 1", "manche 2").

## Open

* Flag bit 0x8 (sorting offset of 100 in `build_sector_first_floor`); sector flag 0x8000 (no
  wall breaking by objects or characters); what `GT_TestCollBreak`'s answer 4 (a blow over a lower
  wall) does.
* Semi-transparency: all sector polygons are sent as opaque primitives here; colour 0 texels
  are transparent (PS1 rule). Whether some sectors switch on blending elsewhere is unchecked.
* The flags whose reader is not found (0x4, 0x400, 0x400000, 0x2000000, 0x4000000; "Flags"
  above). 0x800 = blocked for the
  hero is CONFIRMED (the Japanese build sets it in advance on 14 sectors, `regional-levels.md`).
* MAP20 / MAP21: see `docs/UNUSED_CONTENT.md` (MAP21 = main-menu backdrop, CONFIRMED; MAP20 =
  hidden menu test room behind the nameless cheat, CONFIRMED on PC; still to check in the PS1
  and N64 programs).
