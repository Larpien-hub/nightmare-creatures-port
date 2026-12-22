# Level content across versions: PC, PS1 Europe, USA, Japan

Status labels: **CONFIRMED** = measured on the data with `tools/formats/lev_diff.py` (and read in
the code where stated); **HYPOTHESIS** = interpretation still to test in the running game.
How the files differ in *layout* (USA directory, Japanese compact faces): [level-data.md](level-data.md#regional-layouts-confirmed-on-all-59-sets-of-every-version-2026-12-01).
Viewers: `tools/viewers/maps.html` (top-down, **Compare with** marks the sectors that differ),
`levels.html` (3D) and `models.html` now show every version.

## How the comparison works

`lev_diff.py VERSION LEVEL SET` (or `--all`) compares a set record by record against PS1 Europe,
never comparing links (they move whenever anything earlier changes size):
* **sectors** by sector number, split into geometry (outline, heights, edges, the vertex numbers
  of floors, ceilings and walls), properties (flags and type words), walls, lighting (shade
  values) and texturing (slot, palette, texture coordinates);
* **meshes** by a geometry fingerprint (vertices, face kinds, corners) and a texture fingerprint;
* **objects** (`.003` OBJ table) by position (+0x18 x, +0x1A height, +0x1C z), colour (+0x28),
  flags (+0x2C) and model, matched between versions by model and position, not by slot;
* **characters** by type (byte 0x388) and model; **animations** by motion (key times and every
  angle triple) and events (sound numbers compared by the sound's name in each version's bank,
  in both fields that hold it: the USA banks number their sounds differently).

## PC = PS1 Europe (CONFIRMED)

All 59 PC sets are identical to PS1 Europe in every compared part. The 94 single bytes that differ
in PC `MAP0.004` (`rs-compression.md`) lie in character records (28 bytes at +0x280 … +0x356),
object byte +0x16 (9) and data the walker does not visit (57); meaning unknown (HYPOTHESIS:
initial run-time values).

## Japan = Europe plus a few fixes (CONFIRMED)

Re-encoded (RS-packed, compact faces) but otherwise the European levels, except:

* **Invisible walls**: sector flag **0x800** set on 14 sectors. The code: `GT_TestCollHero` treats
  a sector with 0x800 as a wall, and object animation event 0x1F sets it at run time (for example
  when something closes a passage), so the flag makes a sector impassable for the hero.

  | Level | Sectors | Where (x, z box) |
  |---|---|---|
  | MAP0 | 298, 423, 451, 452, 454, 460 | 64-unit-wide strips at x 16512–16576 (z 22144–24576) and x 16960–17024 (z 24192–24576) |
  | MAP3 | 6, 7, 1101, 1102, 1507, 1512 | a row along z 10688–11136 from x 20928 to 25920 |
  | MAP9 | 1554, 1704 | x 10496–10752, z 14784–15040 |

  HYPOTHESIS: places where players could slip out of the intended area or get stuck, closed for
  the newest release. The USA and Europe do not have them.
* **MAP2, one area rebuilt** (around x 15700–20400, z 14200–18000): 5 sectors replaced by 3,
  45 sectors with other geometry, walls and lighting; several lose the wet-floor bit 0x80000000
  and gain 0x20000000 or 0x40000000. HYPOTHESIS: a fix of a water area.
* MAP21 (menu backdrop): one object moved (x 16862 → 17694).

## USA = a different edit of the levels (CONFIRMED differences; interpretation HYPOTHESIS)

Same record formats (older directory), but content differs in most levels. Set 1 of each level
against PS1 Europe (sets 2 and 3 show the same picture):

| Level | objects only USA | only Europe | changed | sectors added | removed | geometry | properties | animations (motion) | characters | start points |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| MAP0 | 1 | 1 | 13 | 0 | 0 | 77 | 166 | 1 | 22 | yes |
| MAP1 | 4 | 0 | 2 | 0 | 0 | 4 | 9 | 8 | 24 |  |
| MAP2 | 0 | 0 | 7 | 3 | 5 | 11 | 28 | 7 | 2 |  |
| MAP3 | 8 | 0 | 6 | 1 | 5 | 42 | 46 | 8 | 14 |  |
| MAP4 | 1 | 1 | 2 | 2 | 6 | 36 | 25 | 2 | 24 | yes |
| MAP5 | 0 | 0 | 7 | 0 | 13 | 105 | 81 | 2 | 0 | yes |
| MAP6 | 9 | 0 | 36 | 0 | 0 | 61 | 61 | 7 | 0 |  |
| MAP7 | 2 | 0 | 8 | 0 | 0 | 52 | 68 | 7 | 0 | yes |
| MAP8 | 4 | 0 | 19 | 2 | 15 | 66 | 51 | 6 | 0 |  |
| MAP9 | 0 | 0 | 3 | 1 | 0 | 47 | 40 | 0 | 0 |  |
| MAP10 | 1 | 0 | 4 | 0 | 0 | 10 | 5 | 1 | 12 |  |
| MAP11 | 0 | 0 | 13 | 0 | 0 | 45 | 8 | 1 | 0 | yes |
| MAP12 | 2 | 0 | 3 | 0 | 0 | 14 | 13 | 2 | 0 |  |
| MAP13 | 0 | 0 | 1 | 0 | 0 | 16 | 20 | 7 | 0 |  |
| MAP14 | 0 | 2 | 6 | 1 | 2 | 13 | 8 | 1 | 0 |  |
| MAP15 | 0 | 1 | 2 | 0 | 39 | 0 | 0 | 1 | 8 |  |
| MAP16 | 0 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| MAP17 | 0 | 1 | 2 | 0 | 0 | 0 | 0 | 1 | 6 |  |
| MAP18 | 0 | 0 | 1 | 0 | 0 | 1 | 6 | 0 | 0 |  |
| MAP19 | 1 | 0 | 6 | 0 | 0 | 2 | 19 | 0 | 0 |  |
| MAP20 | 0 | 0 | 1 | 0 | 0 | 2 | 2 | 0 | 0 |  |
| MAP21 | 0 | 0 | 1 | 0 | 0 | 0 | 2 | 3 | 0 |  |

("changed" includes slot 340, a one-face effect object that differs in every level; "animations"
= animations whose motion exists only in Europe; "characters" = character instances whose model
differs.)

What the differences are:
* **Objects**: most USA-only objects are extra copies of decoration Europe also has (more of the
  same prop in MAP1, MAP6, MAP7, MAP8). Exceptions: **MAP3 has six copies of a prop (texture page
  `T_04_2`) that does not exist in the European MAP3 at all**, lined up along two streets (an
  eight-sided stone post, a bollard; CONFIRMED 2026-12-13, UNUSED_CONTENT L8);
  **items** (page `INGAME03`) are placed differently: two more in the USA MAP12, one more in
  Europe's MAP4, two in MAP14 and one in MAP15.
* **Characters**: every differing character is the **zombie** (type 4): one of its parts has 2
  faces flat-coloured in the USA and textured in Europe. The MAP6 "Play Monster" set is the demon
  in the USA (`cheats.md`).
* **Animations**: a few creature animations (33 channels) move differently in MAP1, MAP6 and
  others; the hero's animations are the same.
* **Maps**: sector shapes, heights and flags differ in most levels; MAP15 has 39 sectors that
  only Europe has. **Start points** differ in MAP0, MAP4, MAP5, MAP7 and MAP11 (MAP7's second
  start point by about 4,500 units).
* **Textures**: the same pages as Europe's (990 of 1,059 identical) but other palettes
  (`level-files.md`); 4,137 of the 4,144 USA meshes that have a European twin of the same shape
  also have the same texture coordinates (CONFIRMED). Corrected 2026-12-01: an earlier misreading
  of the texture archives made the USA pages look repacked, and this line said the coordinates
  differed.
* **Sounds**: the leaf footsteps `pasfeui1/2` are the default steps of more USA levels (MAP14 and
  others) and one MAP1 animation plays them (`sound-banks.md`).

Which is older? HYPOTHESIS: the **USA levels are an earlier snapshot** and Europe a later edit:
the USA directory lacks Europe's sector-stack work area, its texture archives use the older header
without checksums, and on the same sectors the flags grow from version to version (MAP3 sectors
1507/1512: 0 in the USA, 0x400000 in Europe, 0x400800 in Japan). Against this stands only the
program date (USA `PSX2.EXE` built 11 days after Europe's), which fits a USA branch whose level
data was frozen earlier.

## N64 (CONFIRMED; `n64.md`)

The N64 levels descend from the Japanese data (Japan's invisible walls and MAP2 rework are there),
with 73 re-shaped sectors in MAP1, MAP2, MAP9, MAP10, MAP11, MAP17 and MAP18 (same sector numbers,
from the cartridge's own table), 39 extra sectors in MAP20, re-cut floors and ceilings, re-made
lighting, re-made textures (`n64-textures.md`) and an extra level 22.

## Railings heads (looked for 2026-12-12)

The project brief says the Japanese version removed the decapitated heads on garden railings and
asks for both looks as an option. Nothing in the data shows such a change:

* **Level objects and models** (CONFIRMED, `lev_diff.py ps1_jpn --all`): Japan's levels equal
  Europe's except the invisible walls, the MAP2 area and one object moved in the menu backdrop
  (above). No object, mesh or character is missing or replaced.
* **Textures** (CONFIRMED, the SHA-1 of every page in `work/viewers/textures/*/meta.json`): of
  Japan's 1,059 pages only two kinds differ from Europe's. `INGAME02` (the HUD page, in all 59
  archives) has Japan's own font for the menu letters and two small grey blocks; `A_10_1` (MAP9
  only) is noise-like data in every version. No picture of heads or railings changed.
* **Code** (CONFIRMED as far as read): none of the routines Japan changed (engine/versions.md,
  "Japan against Europe") hides objects or swaps models.
* **Other versions**: Germany's levels differ only in story pictures and re-save values; the
  USA's extra objects are copies of props Europe has, six of a stone-or-lantern prop in MAP3
  (page `T_04_2`, not a head) and item pickups.

So there is nothing to carry over, and no switch was made. HYPOTHESIS: the claim mixes up another
release (for example a later Japanese re-issue we do not have, or the PC's own drawing at low
detail) or is a myth; if a source or capture shows heads in one version and none in another, it
can be checked against these files.

## What this means for the port

* The PC data is the European data: a good base. Japan's fixes (invisible walls, MAP2 area) are
  candidates to carry over in Phase 4, after a look in the game at what they fix.
* The USA differences are mostly an earlier state of the same levels; the USA-only MAP3 props and
  the different item placements are candidates for regional variants or restoration (Phase 4/5).
* The USA program differs too (CONFIRMED, [../engine/versions.md](../engine/versions.md)): MAP11's
  three barriers (script 24) rise at 5 units per frame instead of 8, and two character flags are
  numbered the other way round. Every other version agrees with the PC.

## Open

* What exactly Japan's invisible walls and the MAP2 rework fix (needs the running game).
* The meaning of the sector property bits 0x20000000 / 0x40000000 / 0x400000 and of the USA
  start-point changes.
* The 94 PC-only byte values and the object byte +0x16.
