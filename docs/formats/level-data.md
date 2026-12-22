# Level data: `.003` (directory) and `.004` (data)

Status labels: **CONFIRMED** = read from `NC.EXE` code and/or verified on the data;
**HYPOTHESIS** = interpretation still to test. Tools: `tools/formats/lev_data.py` (walker),
`tools/formats/lev_color.py` (texture colouring), `tools/formats/rs_unpack.py` (PC unpacking).
Code references are function names from the developers' debug symbols.

## How the game loads a level (`load_ffcd_file`, CONFIRMED)

1. PC only: shows `PIC\Image%d.jpg` while loading (`BN_AffJpg`): the PC counterpart of
   the PS1 story picture stored inside the PS1 `.001`.
2. Loads `.001`, uploads pages and palettes (`GT_Trans_BF_Vram`), checks its checksum.
3. Loads `.003` and copies it word for word into the global **`game_data`**
   (0x008EA540, 0x1911 words = 25,668 bytes).
4. Loads `.004` (PC: RS-packed, `DecodeRS`) and keeps its start in `ffcdorg`.
5. Starts the level's CD music track (per-level table at 0x004B61BF, 12 bytes per level).
6. Turns the links inside `.004` into pointers (`set_lffcd_file`, `add_lffcd_file_*`).
7. Sets start point and camera from the map header, prepares the map grid.

## Links (CONFIRMED)

A link is stored as **offset + 1** into `.004` (0 = nothing); `set_lffcd_file` turns it into
`ffcdorg + value - 1`. The `add_lffcd_file_*` functions mark visited records (top bit of
word 11 for OBJ, bit 1 of byte 0x4D for trees, bit 4 of byte 5 for meshes) so shared records
are fixed only once.

## `.003` = `game_data`, the level's directory

Byte offsets inside `.003` (from the loader's table loops; CONFIRMED as link tables):

| Offset | Content |
|---|---|
| 0x0000 | hero `Perso` |
| 0x0064–0x0094 | `MY_ATM` links (3 per row) |
| 0x00F4 / 0x0110 | **a starting item stock**: 14 counts and 14 "owned" flags (u16, slots 0–13), used only under a flag the release never sets ([../engine/game-flags.md](../engine/game-flags.md) "The level's own item stock") |
| 0x0130–0x01D4 | `Perso` links (characters / creatures) |
| 0x01D4–0x0694 | `MY_TREE` links (first word of each 8-byte pair) |
| 0x06E4–0x077C | **alternative palette tables**: 38 links, one per character type (see below) |
| 0x077C–0x0814 | **normal palette tables**: 38 links, one per character type |
| 0x0814–0x0DC0 | `OBJ` links (363) |
| 0x0F00–0x1200 | `ANM` links (192 animations) |
| 0x1200 | link to the **map header** (start of `.004`) |
| 0x1708–0x174C | further links (MAP1: five 48-byte records of frame counts and VRAM positions: HYPOTHESIS, animated textures) |
| 0x5914 / 0x5918 | **the level's exits**: s32 count, then s16 sector numbers. `GT_GameFinish` ends the level when the hero's sector (Perso +0x360) is one of them: menu 6, the level summary (CONFIRMED in code, on the data, MAP0 2, MAP1 3, MAP15 0 exits, and in play: the recreated level's exit, run "manche 2", [../MANCHE_TUBE.md](../MANCHE_TUBE.md)) |
| 0x1750 | **camera shots** (20 bytes each, see "Object triggers") |
| 0x57F8 | **light levels** (u32 grey colours; sector word 1 bits 9–16 name them: [map-sectors.md](map-sectors.md) "Word 1"; the N64 keeps them at +0x1F4C of its structure file) |
| 0x581C | **zone hide lists** (8 bytes per visibility zone: the zones hidden from it; a copy of the map header's lists at +0x30, which the N64 reads directly) |
| 0x6320 | **level flags** (u32): weather bits, two unread bits and the boss-level bit, ORed into `game_pref` by `GT_InitMeteo` ([../engine/game-flags.md](../engine/game-flags.md) "The level flags") |
| 0x6360 | **boss block** (24 object links, see "Object triggers") |
| 0x0388 (byte) | hero number (compared with each `Perso` byte 0x388) |

## `.004`, the level data

### Map header (at the start of the file; CONFIRMED)

| Offset | Content |
|---|---|
| 0x00 | `"V4.0"` |
| 0x04 | number of sector records: 0x0C00 = 3,072 |
| 0x08 | *n*: the sector records start at (*n* + 0x16) × 16 (MAP0: *n* = 40 → 0x3E0) |
| 0x0C / 0x10 | **player start X / Z** (MAP0: 19200 / 11648) |
| 0x14 / 0x18 | **camera start X / Z** |
| 0x1C … 0x28 | the same four values for **demo playback** (`load_ffcd_file` uses them when `game_pref` bit 0x10 or 0x20 is on: [../engine/game-flags.md](../engine/game-flags.md)) |
| 0x160 | list of the level's texture-page names (`T_01_01.TEX` …, 16 bytes each) |

### Map sectors (CONFIRMED structure; decoded in `map-sectors.md`)

3,072 records of **36 bytes** (0x1B000 bytes), called **sectors** by the developers ("map
cells" in earlier notes). Bytes 0x1C and 0x20 of each record are offsets, counted from the
start of the records, to the sector's outline and heights (sector 0 of MAP0: 0x1B000 and
0x1B040, i.e. right after the records). **The level's walls, floors and ceilings are not
stored as polygons**: the game builds them each frame from the visible sectors
(`build_sector_prim` → `build_sector_walls`, `build_sector_first_floor`,
`build_sector_second_floor`, `build_sector_first_ceil`, `build_middle_wall`).
Layout, heights, bounding boxes and the lookup grid: see `map-sectors.md`.

### Records (from the `add_lffcd_file_*` loaders; CONFIRMED)

| Record | Fields used by the loader (word = 4 bytes) |
|---|---|
| `OBJ` | word 0 → sub-record S, word 1 → `MY_TREE`, word 2 → data, word 11 = flags. S: words 0/1 → `OBJ`, 2/3 → `MY_TREE`, 4 → table of 48 `MY_TREE`, 5 → `ANM` |
| `MY_TREE` (scene node) | word 0 → data, word 1 → **first child**, word 2 → data, word 3 → **next sibling**, word 14 → **`MY_ATM`** (mesh), word 15 → data. (Corrected 2026-12-01: the first version of this table had child and sibling swapped; `calc_perso_matrix` and the joint-gap check in [animation.md](animation.md) settle it.) |
| `Perso` (character) | words 0x13–0x42 → 48 `MY_TREE` (HYPOTHESIS: body parts), 0x99–0x9D → `MY_TREE`, 0x10 → `ANM`, 0x12 → data; byte 0x388 = **character type** (below) |
| `MY_ATM` (mesh) | see below |

### `MY_ATM`, a mesh (CONFIRMED from `rotAllVertexPerso`, `AddPolyTL3/TL4/FL3/FL4_Little`)

| Offset | Content |
|---|---|
| +0x00 (byte) | number of **flat-coloured** triangles |
| +0x01 (byte) | number of textured triangles |
| +0x02 (byte) | number of **flat-coloured** quads |
| +0x03 (byte) | number of textured quads |
| +0x04 (byte) | number of vertices |
| +0x05 (byte) | flags (bit 1 tested by `set_obj_prim`, bit 4 = loader's visited mark, bits 3 and 5 = which palette table is applied, `GT_BuildTreePersoClut`) |
| +0x08 | link → vertices, 8 bytes each: x, y, z (signed 16-bit), padding |
| +0x14 | link → flat-coloured triangles, 12 bytes each |
| +0x18 | link → textured triangles, 24 bytes each |
| +0x1C | link → flat-coloured quads, 16 bytes each |
| +0x20 | link → textured quads, 28 bytes each |
| +0x0C, +0x10 | further links (not used by the drawing code read so far; HYPOTHESIS: lighting data) |

Textured triangle (24 bytes): +3 primitive code (`0x24`, `0x26` = semi-transparent),
+4 u0 v0 **CLUT**, +8 u1 v1 **TPAGE**, +12 u2 v2, vertices +16 / +18 / +14 for corners 0 / 1 / 2,
**+20 palette number** (below), +22 unknown.
Textured quad (28 bytes): +3 code (`0x2C`, `0x2E`), +4 u0 v0 CLUT, +8 u1 v1 TPAGE, +12 u2 v2,
**+16 u3 v3**, vertices +14 / +18 / +22 / +20 for corners 0 / 1 / 2 / 3, **+24 palette
number**, +26 unknown. These fields are copied unchanged into PS1 `POLY_FT3` / `POLY_FT4`
primitives (`AddPolyTL4_Little` copies +16 into the primitive's u3 v3: CONFIRMED).

**Correction (2026-12-01): there are no "wrapped" texture coordinates.** Our walker read the
quad's u3 v3 two bytes early (+14, which is corner 0's vertex number), although this table
had the right offset. That bug alone produced the "12 % of faces with wrapped coordinates"
of the earlier open question: read from +16, none of MAP0's 464 "wrapped" faces (all quads)
wraps, and over 4,810 quads of four levels the texture density along a quad's four edges
varies by a median of 23 % instead of 82 %. Of all 217,854 textured faces in the 59 PC
level sets, 111 (0.05 %) still span more than 200 texels: genuinely large faces (e.g. tall
strips from v = 0 to v = 209), not wraps.

### Flat-coloured faces (CONFIRMED from `AddPolyFL3_Little`, `AddPolyFL4_Little`)

Untextured faces with one colour, copied into PS1 `POLY_F3` / `POLY_F4` primitives:

| Record | Layout |
|---|---|
| triangle (12 bytes) | +0 r g b, +3 code (`0x20`), vertices +4 / +6 / +8 for corners 0 / 1 / 2, +10 colour number |
| quad (16 bytes) | +0 r g b, +3 code (`0x28`), vertices +4 / +6 / +10 / +8 for corners 0 / 1 / 2 / 3, +12 colour number |

The drawing code uses the stored r g b, or `table[colour number]` when the caller passes a
colour table. Characters draw them only in their normal drawing mode (`set_perso0_prim`).
Count: 8,076 drawable flat faces in the 59 PC level sets (every code valid); per level,
Ignatius has 160 (16 of them cross-part), all creatures together up to 128. **Cross-part
faces** (HYPOTHESIS): one vertexless hero mesh holds
16 flat triangles whose vertex numbers look like *body part × 256 + vertex* (0x2903,
0x090B …), drawn twice with opposite windings: faces that join several body parts. Not
drawn by the model viewer yet.

### Palette numbers and per-character palette tables (CONFIRMED)

`set_clut_from_id` and `GT_BuildTreePersoClut` rewrite a mesh's CLUT fields at run time:
`CLUT = table[palette number]` (palette number at face +20 / +24). For characters the table
comes from `game_data`: **normal** table = link at +0x077C + 4 × type, **alternative** table =
link at +0x06E4 + 4 × type (type = `Perso` byte 0x388; a character may also carry its own table,
`Perso` +0x2BC / +0x2C0). Checked on MAP0, MAP12 and MAP9 set 3: for every creature, every
face's stored CLUT equals its normal-table entry (e.g. 461 / 461 zombie faces, 499 / 499 hound
faces), so the files store the normal look. The alternative tables differ for most types
(equal for the hound and the demon): **the frozen look** (CONFIRMED in the PC code,
2026-12-05). When the freeze potion hits ([items.md](../engine/items.md)), `GT_SetPeopleFreezed`
sets `Perso` +0x2CC bit 0x20000000 and rebuilds the character's CLUTs from the alternative table
(`GT_BuildTreePersoClut` with mask 0x100). While the bit is on, `set_people_disp_disp` keeps
drawing it that way. The routine refuses types 16 (Hellhound) and 22 (Demon), which is why their
two tables are equal. On the N64 data the frozen palettes are bluer and darker for every type
except the bats, whose are black ([n64-models.md](n64-models.md), "Character palette tables").

### Character types (CONFIRMED on the data, PC, all 59 level sets)

`Perso` byte 0x388 is the character type, 0–37 in the levels; the same number indexes the
palette tables above and the level table's "Play Monster" byte (`docs/engine/cheats.md`). Each
level lists palette tables for exactly the types it contains. The **names are the program's
own**: `tmdname` in `NC.EXE` (0x4B6120, 39 pointers; the energy bar shows them; the same list in
every PS1 program; CONFIRMED). **Correction (2026-12-04):** the PS1 USA program names type 1
"Shirley", not Nadia (its level names are also in capitals); the others agree with the PC
(`docs/engine/versions.md`, Data). Types by the texture page their meshes use:

| Type | Name | Page | Levels (set 1) |
|---|---|---|---|
| 0 | Ignatius | `_IGNA04` | all (the player) |
| 1 | Nadia (PS1 USA program: Shirley) | `_SHIR01` | set 2 of all (the player), MAP21 |
| 2 | Ratbos | — | none |
| 3 | Victor | — | none |
| 4 | Zombie | `_ZOMBY01` | 0, 1, 3, 4, 10, 15, 17 |
| 5 | Jose | `JOSE01` + `T_16_6` | 17 only |
| 6 | Crowley | `_CROWL01` | 1, 4, 5, 8, 11, 12, 14 |
| 7 | Yeti | `_YETI01` + `T_17_01` | 16 only |
| 8 | Werewolf | `_LOUP01` | 0, 4, 9, 10 |
| 9 | Rat | `_RAT02` | 6 |
| 10 | Spider | `_SPID01` | 5, 10, 11, 12, 13 |
| 11 | Docker | `_THING01` | 1, 2, 3, 6, 7, 8, 13 |
| 12 | Gargoyle | `_GARG02` | 0, 7, 9, 12, 19 |
| 13 | Thames | `_TRUIT01` | 2, 3, 5, 6, 8 |
| 14 | Insect | `_INSEC01` | 2, 8 |
| 15 | Faceless | `_HSVIS01` | 7, 9, 10, 14 |
| 16 | Hellhound | `_HOUND01` | 12, 13, 14, 19 |
| 17 | Banshee | `_BANSH01` | 3, 4, 11, 19 |
| 18 | Boss | `_ADAM01` | 18, 19 |
| 19 | Sphinx | — | none |
| 20 | Pepys | `_PEPYS01` | 1, 5, 11 |
| 21 | Wasp | — | none |
| 22 | Demon | `_DEMON01` (MAP0: `_DEMON02`) | 0, 12, 13, 14, 18, 19 |
| 23–27 | (empty names) | — | none |
| 28 | Snake | `_PUIT01` | 15 only |
| 29 | Janime | — | none |
| 30–32 | Bat II, Bat III, Bat IV | the hero's `_IGNA04` + `INGAME03` (sets 1 and 3) | one each in 3, 7, 8, 10, 12, 14 |
| 33–35 | Epe II, Epe III, Epe IV | `_SHIR01` (set 2) | the same levels |
| 36 | (none; N64: "Dyno") | — | none |
| 37 | (none; N64: "Demon") | `_DEMON01` | 18 only |
| 38 | Chelsea (N64: "Demon") | — | none: the level table's "no Play Monster" value; the N64's demon in five levels |

* **Types 30–35 are the weapon upgrades** (CONFIRMED): `GT_GetUpgradeNb` turns types 30, 31, 32
  and 33, 34, 35 into upgrade levels 1, 2, 3, and they have no life or damage records. HYPOTHESIS
  on the names: French *bâton* (Ignatius's staff) and *épée* (Nadia's sword). (Earlier this page
  guessed "a look-alike of the chosen hero".)
* **Types 2, 3, 19, 21, 23–27, 29 and 36 occur in no level**: cut creatures, of which only the
  names survive ([UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L5).
* Per-type records in `game_data`: +0x5958, 52 bytes per type (the **damage record**: one byte per
  attack number, read by `GT_GetSubLiveVal`; byte 23 is a push value and a reaction threshold,
  `GT_PersoTouchePersoPower`) and +0x6110, 8 bytes per type (the **life record**: byte 0 life,
  `GT_SetPersoLive`; byte 2 burn time, `GT_SetPeopleBurned`; byte 3 a random-table counter;
  bytes 4–5 the splash size; bytes 6–7 the chance to block, `GT_IsPeopleAble_Protection`). A level
  fills them only for the types it contains (CONFIRMED on all 59 PC sets). Every byte, the
  formulas and the differences between versions: [../engine/combat.md](../engine/combat.md) (the
  N64's damage records are 53 bytes, at +0x1F74 of its structure file, the life records at +0x2788).
* In the **"Play Monster" sets** (set 3) the hero record keeps type 0 but carries the monster's
  skeleton and animations (MAP0: the Insect's `P14…`) and an exact copy of the monster's life and
  damage records (CONFIRMED as data in all six versions, 2026-12-06); the model and animation viewers label it
  "Ignatius (type 0), plays as Insect (type 14)".

Verification on PC `MAP0` set 1: the walker reaches 152 OBJ, 24 Perso, 429 tree nodes and
**252 meshes** with 0 broken links; all **3,724** textured faces have valid primitive codes,
and every vertex number lies inside its mesh; a statistical test of every 16-bit field
confirms which fields are vertex numbers and which are texture coordinates.
**Completeness (CONFIRMED 2026-12-01):** a brute-force scan of all 59 PC level sets for
anything shaped like a textured face record (valid code, 4-bit page, palette in slot 5,
4-byte aligned) finds 216,489 records, all reached by the walker, plus 622 isolated
look-alikes: never two in a row, all but 6 naming page slots without textures (0–5, 16, 17,
20: screen area), and those 6 are linked from nowhere (a face list is only reachable
through a mesh's link). No face list, and so no model, lies outside the walk.

### Animated level objects (CONFIRMED in the code and on the PC data, 2026-12-02)

An `OBJ` record's word 1 links its scene tree (the root `MY_TREE`); word 0 links a sub-record
whose word 4 is a table of 48 node links (channel *k* drives that node, as in a character) and
whose word 5 is the object's own `ANM`. Nodes of the tree without a channel keep their rest
angles (a door frame), each node's mesh hangs from its word 14. The object is posed exactly like
a character ([animation.md](animation.md)).

**Placement** (`set_obj_disp`; CONFIRMED on the data, 2026-12-02):

| Offset | Content |
|---|---|
| +0x18 / +0x1A / +0x1C | x, y, z (s16; height = −y; x and z as our map export shows them) |
| +0x20 / +0x22 / +0x24 | three angles, written into the root node every frame: they orient the object. On every placed object (1,577 checked) the first two are 0x4000, 0x4000, which stands the model up (its x axis becomes "up"); the third is its facing |
| +0x2C / +0x30 | flags (words 11, 12) |
| +0x34 / +0x36 | its 512 × 512 grid cell (x ÷ 512, z ÷ 512: all objects), compared with the camera's cell ±5 to decide what to draw |
| +0x38 / +0x3A | the number of sectors it stands in and their list (up to five) |

Checks: every object with a sector list lies inside a sector of the map (MAP0 112 of 112, MAP5
324 of 324, MAP12 304 of 304), usually the one it lists. Posed and placed this way, the objects'
lowest points sit a **median 1 unit from the floor** of their sector (887 of 1,523 within 32
units; 441 more than 128 above it: lamps, signs, chains, things on shelves). Objects without a
sector list lie outside the map: templates the game positions at run time (the dropped items,
the flames). Earlier this section stood objects up with the characters' display turn; it gave
the same upright result (all 45 doors, gates and signs), and the stored angles are the real
source. HYPOTHESIS: an animated root channel turns within the frame the stored angles give (204
of the 253 animated objects keep it at zero; chains sway by about ±1.4°).

* **253 animated objects** in set 1 of the PC levels (17 levels; MAP16, 17, 18, 20 and 21 have
  none), 1–11 channels each. Name stems (readings of French, HYPOTHESIS): `PORT` and `DOOR`
  doors, `GRIL`/`GRII` gates, `CHAI` chains, `COFF` chests, `POUT` beams, `PEND` a pendulum,
  `BATO` boats, `ENSE` signs, `LAMP` lamps, `ECHA` scaffolding, `TOMB` tombs, `FLOT` floating
  things, `CROC` hooks.
* Check: posed between their keys, doors and gates turn about a fixed edge (the vertices on the
  hinge move 0–16 units, the free edge 290–454); MAP0's tomb lid first tilts, then slides off
  as one piece (every vertex ~200 units); the sign `LOGO1_01` sways (15 units).
* Their events are the object events of [events.md](events.md) (MAP0's door `PORT1_01`: a
  sound, then two door sectors to remember).
* `lev_models.py` exports every placed or animated object (tree, animation, placement);
  `tools/viewers/models.html` assembles and plays them (owner list: "object N - animated NAME" or
  "- placed object"), and `tools/viewers/levels.html` shows them in the level, animated in place.
* What sets them in motion: "Object triggers" below. Open: the N64's objects.

### Object triggers (CONFIRMED in the code and on the data, 2026-12-02)

Decoded from `set_obj_disp`, `set_obj_move`, `add_break_obj` and every caller of `add_break_obj`;
checked on all 59 PC level sets. Tool: `tools/formats/lev_triggers.py` (per level: what sets each
object off and what each state does; `--survey` for counts); `lev_models.py` exports it and
`tools/viewers/levels.html` draws it (checkbox "triggers").

Every object that can change has a **behaviour record S** (OBJ word 0; 3,975 of the 11,305
objects). The game runs it as a state machine: **idle → state 1 → state 2 → removed**, one step
per trigger (a call of `add_break_obj`). In each state the object runs a numbered **script**
every frame (S+0x34 idle, S+0x38 state 1, S+0x39 state 2; the cases of `set_obj_move`).

**Behaviour record S** (the fields the trigger code reads; "run time" = written by the game):

| Offset | Content |
|---|---|
| word 0 / word 1 | the object's model in state 1 / state 2 (an OBJ-like record; its tree is swapped in) |
| word 4 / word 5 | channel node table, `ANM` (above) |
| +0x18 … +0x2C | animation times (run time) |
| +0x32 | fall speed (run time) |
| +0x34 | idle script |
| +0x35 / +0x4C | travel mode and speed (run time; set by object events 55 / 57 / 58) |
| +0x36 | camera shot (with OBJ +0x30 bit 0x1000) |
| +0x37 / +0x3C | frame counter and its target (run time: 10, or 30 when the state sets off a linked object) |
| +0x38 / +0x39 | state-1 / state-2 script |
| +0x3A / +0x3B / +0x3F | sound on entering state 1 / 2 / on removal (below 10 at the object, 10–19 everywhere, 20 and up stops its sound loop) |
| +0x3D / +0x3E | character to wake on entering state 1 / 2 (character number + 1) |
| +0x40 / +0x42 | sector whose walls break on entering state 1 / 2 (with OBJ +0x2C bit 0x80000 / 0x100000) |
| +0x44 / +0x46 | object to set off on entering state 1 / 2 (with bit 0x20000 / 0x40000; without the bit these hold left-over editor values such as 0x828EE720) |
| +0x48 | sector the hero walks into to set it off (with OBJ +0x30 bit 0x2000; the value's bit 0x2000 would also demand hero flag 0x10000: never used) |

OBJ +0x56: state counter (run time); OBJ +0x58: the object's **ID** (u16; event 229 and scripts
27, 28 find objects by it).

**OBJ +0x2C** (flags word 11):

| Bit | Meaning |
|---|---|
| 0x1 | never hurts, even when harmful (`GT_PersoToucheObj`) |
| 0x2 | `set_obj_shape` every frame |
| 0x4 | active: drawn and updated (cleared = gone) |
| 0x40 | animated |
| 0x80 / 0x100 | entering state 1 / 2 sets off every object within 256 units and one grid cell (`break_obj_rayon`) |
| 0x400 / 0x800 | in state 1 / in state 2 (run time) |
| 0x8000 | set off by fire or an explosion nearby |
| 0x10000 | set off by a blow on one of its sectors |
| 0x20000 / 0x40000 | entering state 1 / 2 sets off object S+0x44 / S+0x46 |
| 0x80000 / 0x100000 | entering state 1 / 2 breaks the walls of sector S+0x40 / S+0x42 (its standing middle walls fall: [map-sectors.md](map-sectors.md) "Part roles") |
| 0x200000 / 0x800000 | entering state 1 / 2 frees its sectors (clears their blocking flags) and forgets them |
| 0x400000 / 0x1000000 | entering state 1 / 2 makes it vanish |
| 0x2000000 / 0x4000000 | entering state 1 / 2 sets bit 0x2 |
| 0x8000000 / 0x10000000 | state 2 / removal follows by itself after 10 frames (30 when the state sets off a linked object) |
| 0x40000000 | a pick-up (`set_obj_collect`) |
| 0x80000000 | drawn this frame (run time) |
| 0x10, 0x20, 0x200, 0x2000, 0x4000 | open (0x10 / 0x20 are read by `add_obj_expl` and `GT_MoveAnimObj`) |

**OBJ +0x30** (flags word 12):

| Bit | Meaning |
|---|---|
| 0x1 | never goes past state 1 |
| 0x2 | never removed |
| 0x4 / 0x8 | an explosion when the model changes in state 1 / 2 (0x4000 / 0x8000: its kind) |
| 0x10, 0x20 / 0x40, 0x80 | only from one side: the hero's z must be at least / at most the object's, x at least / at most (`add_break_obj`'s side check; HYPOTHESIS: used for blows) |
| 0x100 / 0x200 | the linked object of state 1 / 2 is reset to idle instead of set off |
| 0x1000 | entering state 1 cuts the camera to shot S+0x36 |
| 0x2000 | set off when the hero walks into sector S+0x48 (only while idle) on its lower floor; with bit 0x2000 set in S+0x48 itself, on its upper floor instead (hero's Perso +0x2C8 bit 0x10000, "on the second floor", which also picks the footstep material in `GT_PlayStepSector`). The upper-floor option is used by no step trigger in any version (CONFIRMED: 0 of 975 PC, 978 USA, 975 Europe and Japan, 327 N64) |
| 0x10000 / 0x20000 | sparkles on entering state 1 / 2 |
| 0x100000 | drawn with the characters |
| 0x200000 | harmful to touch; 0x400000 / 0x800000: becomes harmful in state 1 / 2 |
| 0x2000000 | removal only plays the sound; the object stays |
| 0x4000000, 0x8000000, 0x10000000, 0x80000000 | run time: removed, next state requested, animation finished, animation paused |
| 0x20000000 | run time, pick-ups (+0x2C bit 0x40000000) only: `set_obj_collect`'s answer of the last frame, passed back to it next frame (`set_obj_disp`; CONFIRMED in the code, meaning HYPOTHESIS: "already touched") |
| 0x40000, 0x80000 | open |

**Scripts** (`set_obj_move`; heights are absolute, height = −y; "the next state" starts when the
object arrives, because `cur_obj_move` calls `add_break_obj`):

| Script | The object |
|---|---|
| 1, 5, 10, 11, 15, 16, 20, 22–26, 31, 34 | rises to a fixed height (440 … 1000), then the next state; 10, 11, 15, 26, 31 also unblock sectors |
| 8, 9, 21, 29, 37 | sinks to a fixed height (200, 370, 64, 640, 336), then the next state; 29 and 37 block sectors |
| 17 / 18 | rises slowly, fading to dark / sinks out of sight, both without end |
| 4 / 13 / 35 | slides along x: up to x 17974 / 16 per frame, killing the hero within 300 units / 128 per trigger, five times |
| 3 / 33 | plays its animation (33 silently) |
| 6, 7, 66, 77, 88, 99 | falls (`GT_GravitTombeObj`; variant bits: 1 = bounces, 2 = the landing shakes the camera); landing starts the next state; deadly water sinks it |
| 14 | waits for the hero in sector 2190, then fires (and alerts the first Crowley) |
| 30, 32, 36, 38 | waits until the characters with given IDs (Perso +0x386) are dead, then fires: 32 ID 21; 30 IDs 32, 35; 38 IDs 32, 17, 19; 36 IDs 2–5 |
| 19 | unblocks five sectors |
| 27 / 28 | goes up to height 704 or down to 448 with the state of object ID 2 / 22 |
| 40–45 | plays its sound (loop) |
| 50, 51 / 52 | sets a game trap (`make_game_trap`) / clears game option bit 0x4000, then fires |
| 100 | shakes the camera |

The sector numbers and IDs in scripts are constants in the program, each for one level: every
use lies 0–349 units from those sectors (MAP0 19, MAP1 15, MAP3 10 and 11, MAP5 29 and 31, MAP7
37, MAP12 26), and every ID a death script waits for exists in its level (MAP0, MAP5, MAP7,
MAP18). Values above 100 do nothing (MAP2 has a 228). No level uses scripts 5, 9, 13, 21, 35,
42–45 and 77 (PC and PS1 alike; [UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L11).

**What sets an object off** (the callers of `add_break_obj`; objects of the 59 PC level sets
with at least one such trigger):

| Trigger | How | Objects |
|---|---|---|
| step | the hero walks into sector S+0x48 on its lower floor (`Perso +0x360` is a character's current sector, from `GetAltitude`; the unused upper-floor option: +0x30 table) | 975 |
| blow | the hero's strike hits a sector the object lists (`GT_PersoActFrappeur` → `add_break_obj_kick`, mask 0x10000) | 1,187 |
| fire | an explosion or a fire projectile nearby, or the hero's fire (`GT_CheckWeaponsToObj`, `GT_SetHeroFire`, mask 0x8000) | 558 |
| object | another object entering a state (its S+0x44 / S+0x46) | 737 |
| radius | an object with bit 0x80 / 0x100 entering a state nearby | 306 |
| character | a character waking up: Perso +0x2D0 bit 0x80 sets off object Perso +0x380 (bit 0x800: +0x382 when woken again); bits 0x40 / 0x400 break the walls of sector +0x37C / +0x37E (`GT_GestionStBy`) | 289 |
| event 229 | a character animation's event 229 with the object's ID as value | 11 |
| script | its own idle script (deaths, the hero's sector) | 14 |
| boss | the boss routines, through the level's **boss block** (game data +0x6360, 24 object pointers): `do_Jose` (type 5, MAP17), `do_Yeti` (type 7, MAP16), `do_Puit` (type 28, the Snake, MAP15); character types pick the routine in `seb_doprg` | 100 |
| start | its idle script runs from the start (animation, sound loop, scripts 27 and 28) | 1,271 |

Follow-ups for an object already in motion: a moving script arriving, a falling object landing,
the timer bits, and its own animation's events: 81 requests the next state at that time (27
objects), 82 makes it vanish (6), 55 / 57 / 58 make it travel (up, along z, along x; the value
per frame; `GT_MoveAnimObj`), and **70 lists where a travelling object arrives**: each frame
`GT_CheckSectorObjAnm` gets the sector at the object's own position, and a listed sector starts
its next state. 14 of the 16 travelling objects of set 1 reach a listed sector on their straight
path (after 600–5,500 units; the other two share an animation with a partner that does). Until
2026-12-02 [events.md](events.md) read event 70 as a step trigger; the sector is the object's.

**Characters** (Perso): +0x27C / +0x284 = start x / z (× 256; CONFIRMED: all 535 characters of the
PC levels' set 1 lie inside a sector; the height is set at run time). A sleeping character
(+0x2D0 bit 0x20) with bit 0x100 wakes when the hero enters a sector of its list 0. **Bit 0x2000
is an inert prop** (CONFIRMED in the code, 2026-12-13): `GT_AllPersoAct` skips it, and so do the
collision tests, `GT_CombatPeople`, the camera's people list and `GT_GetNearestPeople`; MAP0's
gargoyle statue 8 and demon 13 have it, the only two in the PC levels' set 1 ([../SCARES.md](../SCARES.md)). A sleeper
(`GT_GestionStBySect`; +0x2B8 links lists of [count, sectors …]). +0x386 = ID.

**Camera shots** (OBJ +0x30 bit 0x1000, S+0x36 = n): entering state 1 cuts the camera to shot
n, a 20-byte record at game data +0x1750 + (n − 1) · 20: four words that `set_camera_mat`
copies into the camera once the shot starts (CONFIRMED in code: position x, y, z, pad, then angles
pitch, yaw, roll, pad; [../engine/camera.md](../engine/camera.md)), then two times (× 48 ticks: the
shot's length and when it cuts in). Meanwhile enemies don't attack and the life bar pauses
(camera state +0x16C bit 0x10, like bit 0x40 of `SetCamOnPerso`).

**Results** (PC): by first trigger, runs from the start 1,094, blow 1,004, step 975, another
object 362, character 151, fire 93, boss 60, radius 54, hazards that hurt without a trigger 54,
script 14, event 229 3; **no trigger found: 111** (60 with something to do: UNUSED_CONTENT L11).
Every link reaches a real record (267 object → object links in set 1 of each level; 298
character → object and 62 object → character links in all 59 sets); step sectors lie a median
320 units from their object (237 of 325 in set 1 within 512).
Examples: in MAP0 a blow on object 68 changes its model, wakes character 17, cuts to camera shot
2 and sets off object 64, which unblocks five sectors and 10 frames later plays its animation (a
door) and sets off object 72. In MAP10 each step along a winding walkway (sectors 2815–2832)
sets off an object above it: the camera shakes, it becomes harmful, then falls and bounces.

**Versions** (the N64: [n64-models.md](n64-models.md) "Objects": a new record layout, N64 sector
records, seven levels renumbered, ten identical to PS1 Japan record for record): PS1 Europe and
Germany identical to the PC (3,975 of 3,975 objects); Japan differs
in 12 (MAP1: object 172 set off by another character; MAP8: three objects play their break sound
everywhere); USA differs in 17 of 20 levels (its older level revision, regional-levels.md).
The programs (CONFIRMED 2026-12-04, [../engine/versions.md](../engine/versions.md)): all four PS1
programs and the N64 number the scripts the same way, with the same 56 numbers without code, and
the PS1 trigger code uses the same bits. One difference: on PS1 USA, script 24 rises 5 units per
frame instead of 8 (three barriers in MAP11 open more slowly).

### Attract-demo recording (CONFIRMED as data, 2026-12-06)

The six demo levels (IDs 2, 4, 7, 10, 11, 12: [../engine/game-flags.md](../engine/game-flags.md),
"When the attract demo starts") carry the demo's controller recording inside the `.004` or `.008`
of the demo's hero (`.004` Ignatius: levels 2, 7, 10; `.008` Nadia: levels 4, 11, 12). It sits
near the end of the file, at about 0x80000–0x8A000 of the unpacked data:

| Bytes | Content |
|---|---|
| 4 | `00 00 01 00`: entry 0, which playback skips (`GT_GetPlayDemo` steps forward before it reads) |
| 4 each | the steps: pad bits (16-bit), repeat count in frames (8-bit), clock step in screen refreshes (8-bit: 2, 3 or 4) |
| 4 | `"ALAN"`: the end marker that `GT_PlayDemo_End` looks for |
| 4 | zero |

The recordings per version (steps / game frames; found with a scratch search for the marker and
checked against the demo lengths in the captures, [../CAPTURES.md](../CAPTURES.md)):

| Level | PS1 USA | PS1 Europe = Germany (identical bytes) | PS1 Japan (RS-packed files) | PC |
|---|---|---|---|---|
| 2 | 264 / 1,263 | 259 / 1,225 | 190 / 1,154 | none |
| 4 | 410 / 1,671 | 453 / 2,059 | 400 / 1,695 | none |
| 7 | none | 413 / 2,578 | 507 / 3,121 | none |
| 10 | 463 / 2,245 | 509 / 1,843 | 506 / 2,641 | none |
| 11 | none | 434 / 1,559 | 390 / 1,249 | none |
| 12 | 363 / 1,644 | 367 / 1,549 | 452 / 1,445 | none |

* **Three different sets of recordings**: USA, Europe (and Germany), Japan. Every level's
  recording differs in length between them. HYPOTHESIS: each was recorded again for the later
  level data, since a replay is only exact on the level it was recorded on.
* **The clock steps also say how fast the game ran while each recording was made.** Summed over
  the steps a demo plays, they give 2.24–2.51 screen refreshes per frame in the USA set,
  2.03–2.38 in Europe's and 2.34–2.83 in Japan's (CONFIRMED as data). That the recorder stored the
  refreshes it measured is HYPOTHESIS: no program has the recorder, but flag 0x10 makes
  `GetMyCurrentTime` measure each frame's step the way a recorder would
  ([../engine/game-flags.md](../engine/game-flags.md)). In DuckStation the replays run 2–19 %
  faster ([../CAPTURES.md](../CAPTURES.md), "How fast the demos run").
* **The PC's demo-level files are Europe's with the recording cut out**: unpacked, each is
  exactly the recording block shorter (header entry, steps, marker and zero word: 1,048 bytes in
  MAP2 … 2,048 in MAP10). Before the block the bytes are identical; after it about 97 % of the
  differing 32-bit words are offsets moved back by exactly the block's size. The other 60–150
  differing words per file were not examined.
* **Used by the port** (2026-12-11): `test_install.py demos` copies Europe's six blocks into
  `port/game/DEMO/MAPnn.DEM` (block start and length per file: the table in that tool) and the
  `attract_demos` patch plays them. On the PC's level data they replay in step with Europe's
  capture (demo 1 compared, CONFIRMED by running), so the cut changed nothing else the
  replay touches.
* The four bytes `"ALAN"` also turn up, by chance, inside a table of byte pairs that counts up
  by 2 (`41 3C 41 3E …`) in MAP7, 9, 13, 15, 16, 18 and 20 of every version: not a recording.

## Placement of meshes (CONFIRMED on the data, MAP0)

* In the stored file, words 0–13 of every `MY_TREE` node are **zero**: a node does not keep a
  fixed position or rotation. That space is filled at run time (the drawing code reads a
  matrix and a translation from the node's first 0x38 bytes). Word 14 = mesh link, words
  16–18 often 16384 / 16384 / −32768 (meaning unknown), word 19 a small number (1, 2).
* Mesh vertices are in **local space**: the parts of a character are each centred within a
  few hundred units of their own origin, spread along x like limbs modelled along their bone,
  with left/right parts mirrored. Assembling them takes the skeleton and its animation
  ([animation.md](animation.md)); level objects also have a placement ("Animated level
  objects" above).
* 53 of 252 meshes in MAP0 have **no vertices**: 52 are completely empty (placeholders),
  one holds the hero's 16 cross-part flat faces (see "Flat-coloured faces"). The hero alone owns 32 distinct meshes (reached 404 times through
  shared trees): more parts than one body needs, a lead for alternative/unused parts.

Tool: `tools/formats/lev_models.py` exports every mesh with geometry, grouped by owner
(hero, characters, objects, directory tables), for the model viewer `tools/viewers/models.html`.

## Palettes and texture pages (CONFIRMED)

* TPAGE (PS1): bits 0–4 = page slot (x = (slot & 15) × 64, y = 256 × (slot >> 4)),
  bits 5–6 = blend mode, bits 7–8 = colour depth (all faces here: 0 = 4-bit).
  The faces of MAP0 use slots 6–15 and 21–30 = the `.001` name-table values minus 1.
* `.001` palettes are placed in video-memory slot 5, **4 per line**: palette *n* at
  x = 320 + 16 × (*n* mod 4), y = *n* ÷ 4. A face's CLUT id gives x = (id & 63) × 16,
  y = id >> 6, so *n* = 4 y + (x − 320) / 16. Confirmed by the code (`GT_Trans_BF_Vram`), by
  the data (CLUT x values are exactly 320/336/352/368), visually (creature pages come out
  in natural colours with the line start at y = 0; seen on the PC: our PS1 palettes were misread
  until 2026-12-01, `level-files.md`) and, since 2026-12-01, by the game's own
  table: `game_data` (`.003`) +0x1204 holds the CLUT id of every palette *n* (u16 each:
  0x14, 0x15, 0x16, 0x17, 0x54, …), which the sector builders use (`map-sectors.md`).
* Map sectors (floors, ceilings) name their texture page with a 4-bit slot (0–15) and their
  palette by number through that table (`map-sectors.md`).

## Regional layouts (CONFIRMED on all 59 sets of every version, 2026-12-01)

The PC, PS1 Europe and PS1 Germany use the layout above (PC `.004` RS-packed). Two variants:

**PS1 USA: older directory.** `.004` has exactly the records above (raw, like Europe); `.003` is
120 bytes shorter (25,548 instead of 25,668): it lacks Europe's 0x10–0x5F (a work area of
`GT_AddPerso_SectorStack` / `GT_GetPerso_SectorStack`: 20 × `0x0201`, 20 × 0), the word at
0x12C (just before the `Perso` table) and 36 bytes of run-time state at the end; every table from
0x60 on sits 80 bytes earlier, from 0x130 on 84 bytes earlier. `lev_data.usa_directory_to_standard`
inserts the missing bytes; then the walker reaches every record with no link problem and every
face is valid.

**PS1 Japan: compact faces.** `.003` as in Europe; `.004` RS-packed like the PC (MAP0: 411,648 →
817,656 bytes, 15,528 less than Europe's raw file) and **every face record 4 bytes shorter**,
vertex numbers stored as single bytes:

| Record | Europe / PC / USA | Japan |
|---|---|---|
| textured triangle | 24 B | 20 B: +4…+13 unchanged, **+14 palette number**, corners 0/1/2 at **+16/+17/+18** |
| textured quad | 28 B | 24 B: +4…+13 unchanged, corner 0 **+14**, corner 1 **+15**, +16 u3 v3, corner 3 **+18**, corner 2 **+19**, **+20 palette number** |
| flat triangle | 12 B | 8 B: corners **+4/+5/+6**, colour number **+7** |
| flat quad | 16 B | 12 B: corners +4 (0), +5 (1), +7 (2), +6 (3), colour number **+8** |

Meshes whose numbers do not fit a byte (46 of 14,586 meshes, all without own vertices) carry flag
**0x40** in byte 5 and append the high bytes after each record (in the order of the low bytes).
Test: decoded this way, every face of all 59 Japanese sets (fields, corners and palette numbers)
equals the European face. The Japan program agrees (CONFIRMED from the code, 2026-12-04): its
drawing routines read the shorter records, and it contains an RS unpacker that no other PS1
program has, the twin of the PC's `DecodeRS` ([../engine/versions.md](../engine/versions.md),
"Japan against Europe").

Tools: `lev_data.load_set(version, level, set)` applies the right rules (`VERSION_RULES`); every
level tool uses it. What the regions changed in the content: [regional-levels.md](regional-levels.md).

## Open questions

* ~~464 of 3,724 faces (12 %) in MAP0 with "wrapped" texture coordinates~~: **solved
  2026-12-01**, it was a bug in our walker (see the correction under `MY_ATM` above).
* The remaining `MY_ATM` links (+0x0C, +0x10) and the face fields +22 (triangle) / +26 (quad).
* The cross-part flat faces of the hero (vertex numbering). (When the alternative palette tables
  are used: solved 2026-12-05, the frozen look; see "Palette numbers" above.)
* **PS1 USA uses a different (older) record layout.** The walker gives identical results for
  PS1 Europe and PC MAP0 (252 meshes, 3,724 faces, 0 problems; CONFIRMED), but on USA MAP0
  (832,404 bytes vs 833,184) it hits 61 broken links and 100 impossible vertex numbers. Like
  the USA `.001` header, the USA level data predates the format of the European build, even
  though the USA programs were built 11 days later. Decode it from the USA PS1 executable.
* **PS1 Japan also differs.** Over all 59 level sets, PC, Europe and Germany give identical
  totals (190,404 + 28,090 textured faces, the second number then mistaken for "wrapped";
  CONFIRMED), but the walker finds no faces in the Japanese data: its directory
  or record layout has changed too (it already has its own `.001` header variant).
  Decode it from the Japanese PS1 executable.
