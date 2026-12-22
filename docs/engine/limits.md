# The engine's fixed limits, and the port's limit adjuster

Labels as everywhere in `docs/`: **CONFIRMED** = in code, on the data or by a run; **HYPOTHESIS** =
still to check.

LibSys sizes most things at build time: one memory pool, and tables of fixed length in each level's
directory (`.003`, `game_data`, 25,668 bytes at 0x8EA540). Content beyond them cannot be added by
editing data alone. The port's answer is the approach of limit adjusters for other games: the
`limits` patch (`port/src/winmm/patches.c`, `[limits]` in `ncport.ini`) replaces a fixed table or
pool with one the port allocates, or adds an extension the game's own code never sees, and rewrites
every place that names the old size. The data side is `tools/level/extend.py`, which writes the
extension records into a level and keeps the original files beside it (`.orig`, `--restore`).

"Unlimited" means "as many as memory allows": the program is 32-bit, so 2 GB at most, and a few
limits are fields of the file formats (below), which need an extension rather than a bigger table.

## 1. Census

| Limit | Size | Where | Status |
|---|---|---|---|
| Memory pool | 4,000,000 bytes | `MMU_InitHeap` 0x4016C0, from `LS_GetMem` | **lifted** (CONFIRMED): `[limits] heap_mb`, 64 MB by default, up to 512 |
| Animations per level | 192 | `game_data` +0x0F00; `GT_AskNewAnim` 0x402480, the loader at 0x420276 | **lifted** (CONFIRMED): any number more through the extension directory |
| Texture pages per level | 20 used (slots 7-16, 22-31) | `.001` name table, `b` = page + 1; TPAGE field of every face (5 bits: 32 pages) | **raised to 31** (11 more slots, CONFIRMED for 1, 2, 3, 17). Past 32: needs an extension of the face format (section 4) |
| Characters per level | 40 + the hero | `game_data` +0x130 (41 links; slot 40 = the hero) | **lifted to 127 + the hero** (CONFIRMED: identical in the harness; 69 creatures in Chelsea; `[limits] characters`, off by default): the table, three per-frame lists, an extension list in the level data (section 5). More than 4 of one type in play: extra model instances per type (section 5). At most 10 attack at once (graceful, unchanged) |
| Objects per level | 320 + 43 effect templates | `game_data` +0x814 | **lifted to 2,048 + the templates** (CONFIRMED: identical in the harness; 440 objects in Chelsea; `[limits] objects`, off by default): the table moved, an extension list in the level data (section 6) |
| Primitives drawn per frame | 400,000 bytes | the buffer 0x4D1EB0-0x533930 ("Trop de points") | **lifted** (CONFIRMED, run "objs 3"): `[limits] points_kb`, off by default (section 7) |
| Character types | 38 (0-37) | the type byte (Perso +0x388), per-type tables in `game_data` (trees +0x1D4, palette tables +0x6E4 / +0x77C, damage +0x5958, life +0x6110) | not lifted; 13 type numbers are unused (2, 3, 19, 21, 23-27, 29, 36: [../formats/level-data.md](../formats/level-data.md)) |
| Moves per character | 64 animation names | a character's move table (Perso +0x48) | not a limit in practice: no character uses all |
| Level exits | 32 | `game_data` +0x5914 | not lifted |
| Sounds, effects, sectors | not yet surveyed | | |

## 2. The memory pool (CONFIRMED, runs "heap 1"-"heap 3")

Everything a level loads (the unpacked `.004`, sounds, run-time lists) comes from one pool:
`MMU_InitHeap` takes 4,000,000 bytes from the LS allocator (`LS_GetMem`, 0x4016E2) and gives
them back (`LS_Release`, 0x4016D8) before each level. A level uses about 1 MB of it (runs "heap 1",
"heap 2": 3,003,784 and 2,821,868 bytes free after loading Chelsea and Highgate Cemetery).

The patch allocates its own block once (`[limits] heap_mb`, 64 by default; 0 keeps the game's
own) and returns it in place of `LS_GetMem`; the release is skipped, and the three places that
hold the size are rewritten: the request (0x4016DD), the first free block (0x40172B, the size less
the 0x1C-byte list head) and the free counter `mmuallocfree` (0x401738). Run "heap 3": 66,495,720
bytes free at the title, 66,112,648 in Chelsea, which plays normally.

## 3. Animations (CONFIRMED, run "ext 1")

Only two pieces of code read the animation directory (the only references to 0x8EB440 in
`NC.EXE`): the loader, which fixes each slot's links with `add_lffcd_file_ANM` (0x41FA30, `ecx` =
the slot), and `GT_AskNewAnim`, which finds an animation by its 8-byte name (a character's move
table holds names). The extension:

* **Data** (`extend.py`): slot 191, which no level uses (the fullest has 157 animations), may link
  to a header shaped as an animation record the loader fixes harmlessly: name `NCPXANM`, no keys,
  events, channels or links; then +0x24 a count, +0x28 a state (0 in the file), +0x2C that many
  links to animation records.
* **Code**: `GT_AskNewAnim` is replaced by a search of the 192 slots and then of the list. The
  first search after a level load fixes the list's links with the game's own `add_lffcd_file_ANM`
  and sets the state to 1.

Test "ext 1": all 58 of Ignatius's animations (`P00…`) in Chelsea's set 1 moved out of the
directory into the extension list (`extend.py --test-hero-anims 0`). He walked, ran, struck, was
hit, fell and got up (log: "this level has 58 more animations"; pictures).

## 4. Texture pages (slots CONFIRMED in part; past 32: route only)

The `.001` name table gives each page a slot `b`; `GT_Trans_BF_Vram` loads it to video-memory page
`b` − 1, and each face names its page in its TPAGE field (bits 0-3 x, bit 4 y: 32 pages). The game's
levels use slots 7-16 (the level) and 22-31 (characters and the HUD). On the PS1, pages 0-4 and 16-20
were the screen and page 5 holds the palettes. The PC draws through Direct3D, so the screen pages are
free: runs "page 1" and "page 2" moved Ignatius's page to slots 2 and 1, the zombie's to 3 and the
statues' to 17 (`extend.py --test-move-page`, faces rewritten), and all were drawn correctly. So a
level has **31 slots on the PC**: 1-5, 7-21 and 22-32 (`extend.PC_SLOTS`; 4, 5, 18-21 and 32 are
HYPOTHESIS until a page there is seen).

Past 32 the face format itself is the limit. The route (not built): faces of an extension page
carry the page number in bits the PS1 ignores (TPAGE bits 9-15), and the Direct3D layer
(`D3D_LOW_ajouteTexture` 0x4611F0, one surface per page and palette) is hooked to give each
extension page its own surface. That is the size of the HD-texture work (Phase 6, PROXY.md).

## 5. Characters (table moved, CONFIRMED; Phase 8 step 1, 2026-12-18) and objects (route only)

**What the table is** (CONFIRMED in code and on the files of every level):

* `game_data` (0x8EA540, 0x1911 words) is copied whole from the level's `.003`
  (`load_ffcd_file`, `rep movsd` at 0x4200BA), so the table at +0x130 (0x8EA670) is part of the
  level file format: 41 file-relative links, fixed up by the loader's loop over
  `add_lffcd_file_Perso`.
* **Slot 40 is the hero**: in every level it holds the same link as `game_data` +0 (the hero's
  record). Slots 0-39 are the creatures. So the loops that end at 0x8EA710 mean "every creature"
  and those that end at 0x8EA714 "every character, the hero included".
* 0x8EA714 is also where the next array starts (the type trees, 8-byte entries per type, to
  0x8EABD4): only a *compare* with 0x8EA714 is the table's end.

**Every reference** (CONFIRMED: the four values occur 67 times in `NC.EXE`, all in code, none in
data): 54 instructions name the table, in 27 routines (the loader, collisions, combat, bosses
`do_Jose` / `do_Puit`, the flame effects, `set_obj_move`, `GT_GameFinish_Monsters`, the menus'
read of slot 0 ...): 33 starts (0x8EA670, some indexed `[i*4 + 0x8EA670]`, the index coming from
level scripts or effects), 1 first-four end (0x8EA680), 13 creature ends (0x8EA710), 7 everyone
ends (compare with 0x8EA714). One count: `cmp ecx, 0x28` (40) at 0x4205B4, a one-byte operand.
The list with each instruction's bytes: `port/src/winmm/chartab_sites.h`.

**The move** (`limits` patch, `[limits] characters` = 40-127 creature slots, **0 = off, the
default for now**): the 54 instructions point at a table of ours in the same order (creatures 0 to
N-1, the first 40 keeping their numbers because level scripts name creatures by slot; the hero
last, at N), the count compare becomes N (hence at most 127), and the table is filled from the
file's right after the `.003` copy (0x4200BC) so the loader's own fix-ups and flag loops run on it;
it is cleared with `game_data` (0x425F08, 0x425F48). The port's own readers (records, companion,
partner, the demo trace) go through `ncp_char_slot` / `g_char_table`.

Checked (Phase 8 comparison harness, `tools/port/harness.py`): the attract demos of levels 4 and
10 (3,624 frames, fights included) are **identical**, every character's position, health, type
and phase, the clock and the random counter, between the game's table and a 127-slot one (runs
"h8 base 1"-"h8 base 2", "h8 chars 2"); a normal new game in Chelsea with the partner, fights,
following and the pause menu (run "h8 play 1"). Not run yet on the moved table: a level end, a
boss.

**Creatures past 40 in the level files** (CONFIRMED, runs "crowd 1"-"crowd 3", 2026-12-18): the
extension record `NCPXANM` (section 3) carries, after its animation links, `u32 count` and that
many links to character records; its size (+0x0C) covers them. `tools/level/extend.py`
`add_creatures` fills free creature slots first, then that list. The patch reads the list into
slots 40 and up at the start of the loader's character loop (0x420309: the animation loop has
already turned the record's link into an address), so the loader fixes them up and sets their
flags like the file's own. Up to `[limits] characters` - 40 are taken; the rest are logged as left
out.

**Three per-frame lists had to move too** (found by the crash of run "crowd 1"/"crowd 2" at
0x43E58F in `set_perso_water_alt`, a character without a model on the drawing list):
`set_people_gestion` sorts the creatures in play every frame into 0x8E8560 (40 entries, count
0x4D0C58; read by `GetBestAngle`), `peopledisp` 0x8E8600 (48, count 0x4D0C54) and `peopleaff`
0x8E86C0 (40, count 0x4D0C5C). Past 40 creatures the first overflowed into the next. 17
instructions load their starts (the loops run on the counts), now our three lists of 128
(`chartab_sites.h` `pl_sites`). A search of the whole program for "store at list[count], count+1"
found no other character lists; the stack arrays in the table's 27 routines are per sphere or per
map cell, not per creature (CONFIRMED by reading them). Run "crowd 3": Chelsea with 69 creatures
(45 zombie copies, 29 of them in the extension) played 55 s without a fault, the first list at 48
entries; the demos are still IDENTICAL with the lists moved (run "h8 lists 1").

**4 models per creature type: lifted** (CONFIRMED, runs "crowd 4"-"crowd 5", "h8 models 1",
2026-12-18). A creature moves and is drawn only while it holds one of its type's model instances
(`GT_People_Ask_Tree` 0x43D240; the table after the character table, 0x8EA714-0x8EABD4: 38 types
x 4 x {model, owner}, from `game_data` +0x1D4); with none free it waits. So the original game never
has more than 4 of one kind in play at once (run "crowd 3": 69 creatures, never more than 4 drawn).

* **What a model instance is** (CONFIRMED on Chelsea's zombies and skeletons): a tree of body-part
  nodes (+0x04 sibling, +0x0C child, +0x00 parent, +0x08, +0x3C extra data: all inside the
  instance; +0x38 the mesh, **shared** by all instances of a type). Instances 1-3 are compact
  blocks (a zombie: 23 nodes, 0x810 bytes). The game fills an instance from the creature's own
  template when it hands it out (`GT_People_Make_Tree`), so an instance is posing space.
* **The data side**: `extend.py add_models(s, type, count)` copies the type's second instance and
  moves its internal links; the extension record `NCPXANM` gets a third list, `u32 count, count x
  {u32 type, u32 model link}`, after the creature list.
* **The patch**: the list is read at the same point as the creatures (each fixed up with the game's
  own `add_lffcd_file_MY_TREE` 0x41FB20) into a pool. `GT_People_Ask_Tree` and `GT_People_Free_Tree`
  are wrapped (their first 7 bytes kept as trampolines): when a type's 4 are taken, a free pool
  instance is put into the row's entry 0 for the length of one call to the original, so the game's
  own code hands it out (or takes it back), then the row is put back and the pool records the owner.
  `make_game_trap` (scales a type's models) also scales the pool's (its two callers, 0x43C191 and
  0x43C1A3). Entry-0 users (`all_people_init_anim`, `colle_au_sol`, `game_main_loop_init`,
  `init_all_ingame`) need nothing. Not covered: `people_set_new_tree` (gives a model back into an
  empty row entry; with a pool model it behaves as with a full row) and the loader's model
  shrinking for unused types (0x4205E3, one game mode; pool models exist only for used types).
* **Checked**: Chelsea with 69 creatures and 20 more zombie models: 7 extra models in use at once,
  11 creatures drawn together (4 before), the crowd killed the hero in 15 s, the restart handed
  the extra models out again; the demos still IDENTICAL.

**Still a limit, graceful**: at most 10 creatures *attack* at once (`GT_AddPersoAct` 0x43FDB0, list
0x8F0784, it checks its bound itself): the others close in and wait. Not changed.

## 6. Objects (table moved, CONFIRMED; Phase 8 step 1, 2026-12-18)

* **The table** (CONFIRMED): `game_data` +0x814 = 0x8EAD54, 363 links. Slots 0-319 are the
  level's objects (the loops that treat them end at 0x8EB254: `set_obj_disp`, `check_break_obj`,
  `GT_RecupFiole`, `GT_CheckWeaponsToObj`, `pause_all_anim` ...); 320-362 are the effect templates
  (flames, blood, splashes, the dropped items, the board's items), read by fixed address; the loader
  walks all 363 (to 0x8EB300). The fullest level uses 320 of 320 (MAP13), MAP5 351 of 363.
* **112 code sites**, no data references (the addresses occur 115 times in NC.EXE, all in code):
  20 to level slots (8 of them reads by number, `mov r, [i*4 + table]`), 9 loop ends, 81 template
  reads, 2 whole-table ends. Generated into `ob_sites[]` (`port/src/winmm/chartab_sites.h`).
* **Reads by number reach the templates**: `set_it_board_defs` puts object numbers 348-353 (the
  board's items) into the list at 0x93360E, read through `[i*4 + table]`. So the eight reads by
  number go through small stubs that shift numbers 320 and up to where the templates moved.
  Nothing turns an object pointer back into a number.
* **The move** (`[limits] objects` = level slots, 320-2,048, 0 = off): our table keeps the order,
  level slots 0 to N-1, the 43 templates after them. Filled with the character table's hooks
  (after the `.003` copy, cleared with game data). The record's **ID** (+0x58, its own slot number
  in the data) is only a search key (event 229, `get_obj_rotide_id`).
* **Objects past 320**: the extension record `NCPXANM` gets a fourth list after the models (u32
  count, count links), read just before the loader's object loop (0x420292), so the game's own
  `add_lffcd_file_OBJ` fixes them up. Tool: `extend.py add_objects` (free slots first);
  `--test-objects MAP N` places N copies of a pick-up around the hero's start, each in the sector
  under its point (outline test; checked on the donor first) and at the donor's height above that
  floor. An `OBJ` record is 0x5C bytes; a static object may share its model tree with another
  (MAP0 slots 12 and 13 do), so the copies share the donor's.
* **Checked**: h8 obj 1 (objects=2048) vs h8 base 1: IDENTICAL over 3,624 frames; objs 3: Chelsea
  with 300 more pick-ups (214 in free slots, 86 in slots 320-405): all drawn, no fault in 75 s.
* **Pick-ups past 320** (CONFIRMED, run "pick 1"): `--test-objects 0 12 --near` puts 12 copies of
  a pick-up only in slots 320-331, six to a ring of 80 units around the start; Strike (rebound to
  X) pressed there: the game's own `GT_RecupFiole` / `GT_PersoFiolCollect` took five of them
  (slots 322-325, 331). A pick-up is taken when its flags hold 0x80000000 (drawn), 0x40000000 and
  0x4, within about 170 units and 60 degrees of the hero's facing; taking it clears 0x4. With
  `[limits] objects` on, the proxy logs each pick-up with its slot (wrapping the two calls of
  `GT_PersoFiolCollect`, 0x4034A9 and 0x44050C).

## 7. The primitive buffer (CONFIRMED, runs "objs 1"-"objs 3")

Every polygon drawn goes through a PlayStation-style primitive list, 0x4D1EB0-0x533930 (400,000
bytes), its write pointer at 0x533930 (just after it). Full, the game stops with its own error
"Trop de points" (run "objs 1": 300 pick-ups in view). 93 code sites name its ends (54 the start:
34 range checks, 3 resets, 17 loads of the base for `ok` / `ajoute`; 39 the end: overflow checks).
`ok` (0x451AA0) and the two `ajoute` (0x451F10, 0x467410) take the base in ecx and find the write
pointer at base + 0x61A80, so the 17 base loads stay and those three get the new bounds through
hooks. `[limits] points_kb` (0 = off; up to 65,536) moves it to a block of that size: run "objs 3"
(4,096 KB) drew the 300 pick-ups with no error.
