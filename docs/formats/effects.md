# Effects and texture animations

Status labels: **CONFIRMED** = read from the machine code of the PC `NC.EXE` and checked on the
data; **HYPOTHESIS** = still to check. Tool: `tools/formats/lev_effects.py` (frame tables, and a
resolver that finds each animated face in a level); `tools/formats/lev_color.py` paints every
frame; the texture viewer outlines them ("outline effect frames").

## How the game animates textures (CONFIRMED)

Effects (explosion, splashes, flames, smoke …) are **ordinary level objects** (`OBJ` records) in
fixed slots of the level's object table (`.003` offset 0x814 + 4 × slot; the effect code reads
the slot through `game_data`, e.g. the explosion through 0x008EB2A8 = `game_data` + 0xD68 =
slot 341). Every tick the game **rewrites the texture coordinates** of the object's mesh so that
it shows the next picture of a frame strip on the same texture page (the face's page field is
not touched; the palette an effect is drawn with can come from the effect itself, which picks
it with `get_clut_from_id` or cycles it, see below). Three ways of doing it:

| Mechanism | What it changes | Used by |
|---|---|---|
| `set_offset_polyTL4(mesh, U, V, W, H, mirror)` (0x0041AE70) | the mesh's **first** textured quad becomes the rectangle U..U+W × V..V+H (`mirror` swaps left and right) | `play_efx_explos`, `play_efx_splash`, `play_efx_flam_chc`, `play_efx_burned`, `play_efx_flammeche`, `play_efx_fume_fire`, `play_efx_flam_demonboss_cur`, `play_efx_flam_demon`, `item_tex_fiole_nap` (its 9 call sites) |
| inline writes (same rectangle rule) | first textured quad | `play_efx_flam_hound_cur`, `play_efx_flam_boss1_cur` (flame particles) |
| `anm_text_chd_rep(mesh, U, V, W, H)` (0x0040B4D0) | **all** textured quads become U..U+W−1 × V..V+H−1 | `item_tex_fiole_chc`, `anm_board_live_tex` |

The effect functions reach the mesh as object → its `MY_TREE` (OBJ word 1) → mesh (`MY_TREE`
word 14); the item-picture functions go one node deeper (the tree's first child). How they were
found: the callers of `set_offset_polyTL4`, the functions named `*_tex*`, and a pattern search
of the decompiled program for byte writes at a face's texture-coordinate offsets (which turned
up the two flame particles and the menu code, `build_menu_disp`). That the list is complete is
a HYPOTHESIS: a write of another shape (e.g. 16-bit) would not have matched the search.

## The animations

Frame counts are where each function stops its counter, not just what its bit masks allow (the
explosion's grid has 8 cells but the effect ends at frame 7). U, V in texels; W × H = frame size.

| Slot | Effect (type number in `efx_add_type`) | Frames | Frame rectangles | Page |
|---|---|---|---|---|
| 320, 321, 322 | smoke from fire (8, `fume_fire`) | 10 of 32 × 32 | U = 32 (f & 3), V = 32 + 8 (f & 12) → 0–127 × 32–95 and 0–63 × 96–127 | `INGAME00`, every level |
| 326 | flame (7 `flam_chc`, 9 `flam_nap`, both played by `play_efx_flam_chc`) | 8 of 32 × 32 | 0–127 × 64–127 | `INGAME01`, every level |
| 335 | burning (17), sparks (18 `flammeche`), demon-boss flame (13) | 8 of 16 × 32 | 64–127 × 192–255 | `INGAME01`, every level |
| 337 | splash (3) | 4 of 32 × 32 | 128–191 × 64–127 | `INGAME01`, every level |
| 341 | explosion (2) | 7 of 64 × 64 | 128–255 × 0–255 except 192–255 × 192–255 | `INGAME00`, every level |
| 346 | hound flame (10 emitter, 11 particle), "boss1" flame (19, 20) | 32 of 32 × 32; frame = particle age ÷ 32 (age 0–1023) | the whole lower half, 0–255 × 128–255 (U runs right to left) | `_HOUND01`: MAP12, 13, 14, 19; MAP15, MAP18 (no hound there: boss flames); MAP9 set 3 (player hound) |
| 347 | demon flame (14) | 28 of 32 × 32, one every 3 ticks | 64–255 × 128–191 (frames 0–11), 0–255 × 192–255 (12–27) | `_DEMON01`: MAP0, 12, 13, 14, 19 |
| 354 (child mesh) | napalm flask picture (`item_tex_fiole_nap`) | 8 of 16 × 32 | 64–127 × 192–255 (the burning frames) | `INGAME01` |
| 352 (child mesh, all quads) | flask picture (`item_tex_fiole_chc`) | 8 of 16 × 16 | 96–159 × 16–47 | `INGAME01` |
| 350 (child mesh, all quads) | board item picture (`anm_board_live_tex`) | 8 of 16 × 16 | 192–255 × 64–95 | `INGAME02` |

**Check on the data (CONFIRMED):** in all 59 PC level sets, every one of the 976 animated faces
has its stored texture rectangle (what the artists saved) inside one of its decoded frames,
allowing one texel (several stored rectangles are one texel off; the "burning" one is a tighter
crop of frame 0).

Other effect types and their slots (no texture animation found): little rat (0, slot 344),
bat (1, 345), splash ring (4, 338), water splash (5, 339), frost smoke (6, 324), hot / cold hit
flare (15 / 16, 329 / 330), flash (23, 330), knife (21), ball (22). They move, turn or scale
their mesh (`play_efx_zoomed` …); several **cycle palettes** instead of pictures: the hot hit
flare and the frost smoke copy a value from a table in `game_data` (+0xE40, +0xE20) into the
effect's palette field each tick (CONFIRMED); the splash ring (+0xE00) and the cold hit flare
(+0xE60) read tables the same way (HYPOTHESIS: also palettes).

## The dropped item's flip-book (painted since 2026-12-02; CONFIRMED in the code and the data)

`set_anm_obj_tex` (0x00444AA0) is called as (mesh, 0x70, 0x70) by `set_anm_obj_atr` every 4th
tick: for each face of the mesh, if any corner is left of u = 0x70 all corners move 16 texels
right, otherwise 0x70 texels left. That is an 8-step cycle through u = base, base + 16 …
base + 0x70: an 8-frame flip-book laid out sideways, not a smooth scroll. The only code that
sets the `atr` flag (0x80) is `set_anm_obj_bounce`, for slot type 1, which `add_new_anm_obj`
gives to item kind 1, the object at `game_data` +0xD84 = **object 348** (the slot-type table
`set_anm_obj_disp` tests 0x80 but no other routine sets it; earlier notes here named five
routines). The animated mesh is the object's own (`MY_TREE` word 14). Object 348 is the same
in every level set of every version (236 checked): one quad on `INGAME00`, 0–30 × 0–30, so the
flip-book covers `INGAME00` 0–142 × 0–30, which `lev_color.py` now paints. Earlier this section
listed slots 348–354 and 359 as HYPOTHESIS.

## Not painted (yet)

* **Palette animations**: `set_clut_from_id` cycles slot 362's palettes through a table at
  `game_data` +0xEE0 (`anm_board_live_tex`, when `game_pref+4` bit 0x80000000 is set);
  `GT_BuildTreePersoClut` swaps whole characters to their alternative palette table, the
  frozen look (`level-data.md`). These change colours, not which texels are shown.
* The menu (`build_menu_disp`) and anything drawn from outside the level files.

## Grid cells that are never shown (not evidence of unused frames)

The counters' bit masks allow more cells than the effects show: the explosion's 8th cell
(192–255 × 192–255), the smoke's cells 10–15, the flame's cells 8–15 (0–127 × 128–191; both
flame creators start at frame 0 and `play_efx_flam_chc` stops at 8). In MAP0 several of these
areas hold art that no level polygon touches. That is a lead, not yet evidence of unused frames:
the interface code draws parts of these pages itself (which parts is not traced). The pages are
the same in every level: `INGAME00`–`03` are identical in all 59 PC sets (CONFIRMED). Corrected
2026-12-01: this paragraph used to say that the interface pages were repacked for almost every
level set (56 versions of `INGAME00`); that came from misread texture archives
([level-files.md](level-files.md)).

## What it explained

The lower half of `_HOUND01` (grey in every level before) is the hound's 32-frame flame; the
lone 32 × 32 "sprite" on `_HOUND01` in MAP15 and MAP18 and on `_DEMON01` in MAP0 is frame 0
of a flame effect. So MAP15 and MAP18 keep the hound page for the boss flames, and MAP0 keeps
`_DEMON01` for the demon flame; the rest of those pages (the creature's body) is a leftover
copy there, used in the levels that have that creature (`docs/UNUSED_CONTENT.md`).
