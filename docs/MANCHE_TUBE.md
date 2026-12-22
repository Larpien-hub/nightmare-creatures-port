# Manche Tube: a RECREATED level (Phase 5 task 4)

> **Recreated, not restored.** Nothing of the cut Manche Tube level survives in any release of
> Nightmare Creatures (no files, no names, no leftovers: [UNUSED_CONTENT.md](UNUSED_CONTENT.md)).
> All we know is the designer's remark that a level set on a building site of the tunnel under
> the Channel ("la Manche"), on the way to Paris, was cut and never fully built
> ([PROJECT_BRIEF.md](PROJECT_BRIEF.md), Phase 5). This level is **new content made for this
> port**. It is built in the engine's own level format from the player's own copy of the game,
> and it is marked as recreated in the game itself:
> * the level's name is "Manche Tube (Recreated)";
> * the loading picture's caption says "a recreated level - new content for this port, not part
>   of the 1997 game";
> * the Port Options row is "Manche (Recreated)" (shortened 2026-12-14: the full name ran off
>   the screen);
> * the title menu's Extras page lists it under "Recreated Content :" (2026-12-14, run "extras 6").

Status labels as everywhere: **CONFIRMED** = seen working in the game; **HYPOTHESIS** = not yet
tested.

## 1. How to play it

1. Build the level files once, from your own installed game:
   `.venv\Scripts\python.exe -I tools\port\manche_tube.py`. It writes
   `port\game\MAP11\MAP22.001`–`.012` and `port\game\PIC\IMAGE22.JPG`; none of them are in git.
2. In the game: Options → Port Options → More Options → Extra Options → New & More →
   "Manche (Recreated)": Enter cycles Off → Ignatius → Crowley (when his files are built,
   [EXTRA_CHARACTERS.md](EXTRA_CHARACTERS.md)) → Off. Then start a new game. The row reads
   "Not Built" if step 1 is missing. The choice holds for one new game; the hero is kept as
   `[game] manche_hero`.
3. After its exit the game goes on with the next level of the story (entry 2), as after the level
   whose place it borrows.

## 2. How it is made

**Base level.** MAP1 (level-table entry 1, "Sewer Snake") gives the textures, sounds, the hero and
the creatures' models and animations. Its pages have what a tunnel under construction needs:
brick, timber shoring planks, board ceilings, stone, cobbles and timber frames.

**Architecture.** This is new data, in the engine's own format.
* `tools/level/sectors.py` writes map sectors ([formats/map-sectors.md](formats/map-sectors.md)):
  rectangular sectors on a 256-unit grid, with floors and ceilings in 128-unit quads, lower
  walls (part A) and upper walls (part C), all at 2 world units per texel as in the release.
  Every vertex gets a shade from the lamps' positions.
* `tools/port/manche_tube.py` holds the plan as text: one character per 256 × 256 cell (section 3).
  Solid blocks are made only where they touch a walkway, because the block carries the wall. The
  new sectors replace MAP1's in the record pool. Their data and the new lookup grid go where
  MAP1's own sector data was, so the unpacked file keeps MAP1's exact size. That matters because
  the game unpacks a level inside one fixed heap (section 4).
* The builder reads its own output back with the release's reader
  (`tools/formats/lev_map.py`) and its checks, and stops on any problem:
  * every outline closes;
  * every edge's wall data is walked exactly;
  * the sector data forms one chain;
  * floors and ceilings cover their outlines;
  * every quad has one flat texture mapping;
  * wall quads follow the row/column grid.

**Contents.** MAP1's objects are taken out of the level's table (game data +0x814).
* **Creatures** (version 2): eight of MAP1's characters are moved into the tunnel, and the others
  are taken out of the table (+0x130). The hero stays (slot 40, the same record as game data +0).
  * A character's start is Perso +0x27C / +0x284 (x, z × 256). It is the only copy of the
    position in the record (checked on five characters); the height comes from the floor.
  * Seven are awake from the start (+0x2D0 = 0x10): zombies 2, 14, 15, 5, 17 and the Pepys 6
    and 28.
  * The Docker 23, a construction worker, sleeps by the boardwalk at the far end of the east
    tunnel. It wakes when the hero reaches column 28 (its list 0, rewritten in place with the new
    sector numbers).
  * Their links to MAP1's objects and walls (+0x2D0 bits 0x40, 0x80, 0x400, 0x800) are cleared.
* **Props** (version 3): 36 of MAP1's objects are moved into the tunnel (`PROPS` in the builder):
  * 11 wall torches (`TOCH1`), at the plan's `L` cells and in the end chamber;
  * barrels (`TONO4`, `TONO2`);
  * 12 crates (`CASS1`), 8 of them with a pick-up hidden inside, as MAP1 hides them, plus 2 loose
    pick-ups. That makes 10 pick-ups in all: two NRP, two NRF, REP, CHC, EXP, the AMO ammunition,
    a heart (LIV, one more life) and the GAT gun.
  * How a prop is placed: an object's position is OBJ +0x18 / +0x1A / +0x1C (x, −height, z). Its
    facing is +0x24, its 512-unit grid cell +0x34 / +0x36, and +0x38 / +0x3A its sector list,
    rewritten with the new sector.
  * MAP1's 16 torches sit on the wall line, 184–234 units above the floor. Their facing follows the
    walkway's outline edge: 0x4000 when the edge runs towards +z, 0x8000 towards +x, 0xC000
    towards −z, 0 towards −x (measured on MAP1; CONFIRMED in run "manche 4": they burn flat on
    the walls).
  * A hidden pick-up is placed 1 unit from its crate, as in MAP1.
  * The game's templates (object slots 320 and up: flames, blood, the dropped items) stay, without
    a sector list. Every other placed object of MAP1 is taken out.

**Header data.** The map header gets the start point and camera. Game data gets:
* the new grid link (+0x1704);
* the exit list (+0x5914);
* no weather (+0x6320).

**Packing.** `tools/level/rs_pack.py` packs `.004` again. The `.001` header's checksums and
sizes are recomputed: the game checks them at every load.

**Loading.** The proxy's `manche_tube` patch ([PROXY.md](PROXY.md)) borrows level entry 1 for
one game. The program names level files after the map number (`MAP<n/2>\MAP<n>`), so map 22
loads from `MAP11\MAP22.*` with no new code. The loading picture is `PIC\IMAGE22.JPG`.

## 3. The plan (version 1, 2026-12-13)

One character = one 256 × 256 cell; z grows down the page.

| Character | Meaning |
|---|---|
| `#` | rock |
| `.` | cobbles |
| `=` | boards |
| `S` | start |
| `L` | a lamp (light only so far) |
| `u` | raised boardwalk, +64 |
| `n` | low propped section: ceiling 512 instead of 768, timber lintels |
| `E` | exit |

The level runs in four parts:
1. A shaft chamber.
2. A tunnel of 17 cells running south, with a plank store on its side.
3. The turn east, past a boardwalk and a low propped section.
4. A chamber at the boring face, which holds the exit.

The plan has 380 sectors, 236 of them walkways. The new sector data takes 95,500 bytes and the
grid 11,554, out of MAP1's 375,746-byte region.

## 4. Engine facts this needed (all CONFIRMED; details in the format documents)

| Fact | Where |
|---|---|
| Sector record +0x16 is the **bounding radius**: the box's half-diagonal, rounded, read by the ray test `GT_IsNewWallInter` to skip sectors (26,027 of 26,433 sectors match; the rest have irregular outlines). +0x08 is 0 in every sector | [formats/map-sectors.md](formats/map-sectors.md) |
| The loader turns all 3,072 records' outline and height offsets into pointers (records start + offset); free records are flags 0x8000 with both offsets at the data start | same |
| The lookup grid lists a sector in every square its box touches when grown by about 32 units | same |
| **The level's exits**: game data +0x5914 = count, +0x5918 = sector numbers (s16). `GT_GameFinish` ends the level when the hero's sector is one of them (then menu 6, the level summary). MAP0 lists 2 exits, MAP1 lists 3, the boss level MAP15 lists none | [formats/level-data.md](formats/level-data.md) |
| The `.001` header: [0] `.001` checksum (from 0x228), [1]–[3] word sums of `.002`, `.003` and the **packed** `.004`, [4]–[6] sizes of `.001`–`.003`, [7] the **unpacked** `.004` size | [formats/level-files.md](formats/level-files.md) |
| `load_ffcd_fileHD` allocates the unpacked size + 0x800, reads the packed file into the end of that buffer and unpacks it in place. All of this happens inside one heap of 0x3D08E4 bytes (`MMU_InitHeap`); the largest released level unpacks to 1,037,192 bytes (MAP12) | [formats/rs-compression.md](formats/rs-compression.md) |
| The level file name comes from the map number (0x8F09BC), set by `load_level` from the level table entry's first byte; an unknown map number means no "Play Monster" set (the hidden entry 20's value 38) | [formats/level-files.md](formats/level-files.md) |

## 5. Test runs

| Run | What | Result |
|---|---|---|
| manche 1 (2026-12-13) | `[game] manche_tube=2` (test aid: armed at start), a new game, 50 s | **CONFIRMED**: the new game starts in map 22, the loading picture shows the caption, the hero stands on the new cobbles between brick walls with timber shoring, the tunnel ahead |
| manche 4 (2026-12-13) | version 3 (props); the hero moved to the plank store, the end chamber, then above the heart in the south tunnel | **CONFIRMED**: the crates stand in the store, the torches burn on the walls, the heart lies on the floor. The camera takes about 3 s to follow a moved hero |
| manche 5–9 (2026-12-13) | the hero moved next to the heart, facing it; Strike pressed. 5–6: zombies interfered; 7: the zombies' pointers were wrong (characters are at 0x8EA670 + 4 × slot, objects at 0x8EAD54 + 4 × slot); 8: zombies 2 and 14 moved away, Strike on Left Ctrl (DirectInput, not pressable by the tool); 9: Strike rebound to X in the registry | **9: picked up**: the hero bends down, the heart's icon appears with the count, and the object's flags go 0x40000016 → 0x40000012 (bit 4 cleared by `GT_PersoFiolCollect`). A pick-up can only be taken while it is drawn (bit 0x80000000, set from 3 s after the camera arrives) |
| manche 3 (2026-12-13) | version 2 (creatures), Up 3 s, then Up 2 s, no fighting; the hero's z and health watched | **CONFIRMED**: zombie 2 comes down the tunnel, knocks the hero down and keeps attacking (health 4096 → 886 in 20 s); the moved creatures act as in their own level |
| manche 2 (2026-12-13) | the same; Up held 8 s, then the hero moved by a memory write two cells before the exit, Up 3 s | **CONFIRMED**: he walks 4,439 units down the tunnel on the new floors to the turn (boardwalk and step drawn); entering the exit cells opens menu 6, the game's "Congratulations" level summary |

## 6. Next steps

1. ~~Creatures~~ (version 2, run "manche 3").
2. ~~Props~~ (version 3, runs "manche 4"-"manche 9").
3. A longer and more varied plan: side galleries, a flooded section (sector material bits), a lift
   shaft, more height changes.
4. ~~Pick-ups~~ (version 3).
5. Extra playable characters (the brief's second half): studied, prototype not playable yet
   ([EXTRA_CHARACTERS.md](EXTRA_CHARACTERS.md)).
