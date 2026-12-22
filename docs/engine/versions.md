# Engine versions: how the game programs differ

The game exists as six programs: the PC `NC.EXE` (x86, with the developers' routine names), the
four PS1 `PSX2.EXE` (USA, Europe, Germany, Japan; MIPS, no names) and the N64 code (ROM 0x1000,
RAM 0x80000400, big-endian MIPS). This page records what is known to differ **in the code**.
Level data: [../formats/regional-levels.md](../formats/regional-levels.md).

Everything here was found by reading machine code, not by running the games. CONFIRMED = the
code says so in every program listed. Tools: `tools/engine/ps1_compare.py` (finds the PS1 twin of
a named PC routine by the numbers both use, compares flag bits, the object scripts of every
version, and prints any script's code side by side) and `tools/engine/ps1_diff.py` (compares two
PS1 programs routine by routine, as instructions or, with `--c`, as Ghidra's decompiled C);
method and limits in their docstrings.

## Summary (2026-12-04)

| What | PC | PS1 Europe, Germany | PS1 Japan | PS1 USA | N64 |
|---|---|---|---|---|---|
| Object scripts (`set_obj_move`): 100 numbers, 44 code blocks, the same 56 without code | yes | yes | yes | yes | yes |
| Script 24 (rise to height 800): units per frame | 8 | 8 | 8 | **5** | 8 |
| Game clock: time units per count / counts per second ([timing.md](timing.md)) | 20 / 62.5 (16 ms steps) = 1,250 a second | **24** / 50 = 1,200 | 20 / 60 = 1,200 | 20 / 60 = 1,200 | not checked |
| Character flag "caught by a trap" (Perso +0x2D0; N64 +0x314) | 0x40000 | 0x40000 | 0x40000 | **0x100000** | 0x40000 |
| Character flag "set on fire by the hero" (Perso +0x2D0) | 0x100000 | 0x100000 | 0x100000 | **0x40000** | not checked |
| 5-bit field in the body-part words (Perso +0x10C, 16 bits per part) | bits 9–13 | bits 9–13 | bits 9–13 | **bits 8–12** | not checked |
| Object trigger bits and sector flags | as documented | the same | the same | the same | (objects: [n64-models.md](../formats/n64-models.md)) |
| Code as a whole (routines changed against Europe, of ~945) | (Europe's line) | Germany: 10 listed, **3 real game changes** (blood, menu) plus 2 Sony library routines ([below](#germany-against-europe-routine-by-routine-2026-12-04)) | 248 | **154** | not compared |
| Blood colour (sprays and splats) | the light colour under the character | the same; **Germany: only its green part** (red blood turns near black) | the same as Europe | the same as Europe | not checked |
| Dozens of small fixes and refinements (below, "USA against Europe") | yes (10 checked) | yes | yes | **no** | not checked |
| Sony library (Psy-Q version) | none | 3.6 | **4.0** | 3.6 | none |
| Vibration, "View Combos" option, extra Easy / Hard effects, weapon-upgrade rewards, two more fixes (below, "Japan against Europe") | no | no | **yes** | no | the two options, on Japan's bits ("Rumble Pak" = the vibration bit; [menus.md](menus.md)); the rest not checked |
| Screen and timing | own | PAL: 256 lines, 50 Hz | NTSC: 240, 60 Hz | NTSC: 240, 60 Hz | own |
| Camera ([camera.md](camera.md), 2026-12-05): the same follow camera and numbers everywhere; how it handles time | own clock; still eases once per frame; speed limit 1,230 + 20.5 × fps a second | one step per frame (25 fps): limit 1,025 a second | one step per frame (30 fps): 1,230 | the same as Japan | the PC's clock rules; full draw distance in fights; own main-menu camera |
| Name of character type 1 (the second hero) in the program's name list | Nadia | Nadia | not checked | **Shirley** | not checked |

## Object scripts (CONFIRMED)

All six programs have the same 100-way switch in `set_obj_move` (PC 0x43B730; PS1 USA switch at
0x800297EC, Europe and Germany 0x80029924, Japan 0x8002970C, all with the table at 0x80018348;
N64 0x800445C8, table 0x80002850). Each has 44 code blocks and the **same 56 script numbers
without code** (2, 12, 39–49, 53–65, 67–76, 78–87, 89–98: the switch's default). The four PS1
programs use the same numbers in 99 of the 100 scripts; PC and PS1 the same numbers in 28 of the
44 scripts with code, and the other 16 differ only by compiler habits (read by eye: byte forms,
shared tails, a constant the PC keeps in a register; `ps1_compare.py scripts -v`, `case N`). The
hard-coded sector offsets (scripts 15, 19), character IDs (scripts 30, 32, 36, 38), the hero's
sector 2190 (script 14) and every height and speed are the same. The N64 copies the movement
routine `cur_obj_move` into each script (a compiler choice), so its scripts were compared by
structure (blocks, scripts without code), by the PC target heights (all present) and by eye for
scripts 24 and 25.

**The one difference: script 24 on the USA disc.** It raises an object to height 800 at 8 units
per frame in every program except PS1 USA, where the step is 5 (`ps1_compare.py case 24`: PC
`push -8`, PS1 Europe `addiu $a2, $zero, -8`, PS1 USA `-5`, N64 `addiu $a0, $v1, -8`). Three
objects use it, all in level 11 (MAP11, all three sets, every version): objects 4, 92 and 97
(IDs 4, 94, 100), barriers that a step (sectors 1222, 115) or a waking character (25) raises;
they free their sectors and vanish at the top. On the USA disc they take about 1.6 times as long to open
(object 4: 496 units = 62 frames at 8, 100 at 5). A regional variant for Phase 4.

Script 52 reads its game setting through a different `$gp` offset in each PS1 program (580, 588,
604): the variable's address, not a change.

## Trigger and sector-flag code (CONFIRMED for the routines listed)

The PS1 routines were found from their PC twins (score = share of numbers in common; the
runner-up in brackets) and their flag operations compared, on PS1 USA; `set_obj_disp`,
`break_obj_rayon`, `GT_CheckWeaponsToObj`, `GT_GestionBrkSectObj`, `GT_GestionStBy` and
`add_break_walls` also on Europe, Germany and Japan, with identical results:

| PC routine | PS1 USA | Score | Flag bits |
|---|---|---|---|
| `set_obj_move` | 0x800297C8 | 0.87 (0.21) | same (above) |
| `set_obj_disp` (step triggers, pick-ups) | 0x80028ECC | 0.80 (0.44) | same |
| `add_break_obj` (state changes) | 0x8002D580 | 0.70 (0.30) | every bit it uses has the meaning of [level-data.md](../formats/level-data.md) "Object triggers" |
| `break_obj_rayon` (radius) | 0x8002E65C | 0.60 (0.44) | same |
| `GT_CheckWeaponsToObj` (blows, fire) | 0x8006FC38 | 0.64 (0.41) | same |
| `GT_GestionBrkSectObj`, `GT_GestionStBy` (characters waking) | 0x800539E4, 0x80053C10 | 0.57, 0.60 | same masks 0x40 / 0x80 / 0x400 / 0x800 and fields +0x37C–+0x382 |
| `add_break_walls` | 0x8002B658 | 0.47 (0.33) | same (sector bits 0x10, 0x1000, 0x4000, 0x1000000; word 1 edges, break sound, break message; wall parts) |
| collision, floors, footsteps, map screen (`GT_TestCollHero`, `GT_TestCollPeople`, `GT_RecalFloorPerso3D`, `GT_PlayStepSector`, `build_menu_view_map`, `get_sect_floors_ceil`, `GetAltitude` ...) | various | 0.6–0.9 | every sector bit they use has the meaning of [map-sectors.md](../formats/map-sectors.md) "Flags" and "Word 1" |

The comparison is automatic for small routines; in big ones the x86 side keeps values in
registers where the tool does not follow them, so those were checked against the documented
tables instead (no unknown bit on the PS1 side).

## Renumbered character flags on the USA disc (CONFIRMED)

In every pair of matching routines, where the PC uses Perso +0x2D0 bit 0x40000 the USA program
uses 0x100000, and the other way round (`ps1_compare.py fields usa 0x2d0`, then `bits`):

| Routine (PC name) | PC | PS1 USA |
|---|---|---|
| `make_game_trap` (scripts 50, 51) | sets 0x40000 | sets 0x100000 |
| `GT_SetHeroFire_Perso` | sets 0x100000 | sets 0x40000 |
| `GT_RecalPersoFire`, `GT_RebornHero`, `GT_PersoTouchePersoPower` | clear 0x100000 | clear 0x40000 |
| `MovePerso3D` | tests 0x100000 | tests 0x40000 |
| `GT_AxePersoToPerso`, `GT_CombatPeople`, `GT_GetSubLiveVal` | test 0x40000 | test 0x100000 |
| `GT_SetHeroFire` | tests 0x42000 | tests 0x2000 and 0x100000 |

Europe, Germany and Japan use the PC numbering (same routines checked); the N64's
`make_game_trap` (RAM 0x80047B38) sets 0x40000 at its Perso +0x314. The body-part words at
Perso +0x10C (one 16-bit word per part; `GT_RecalPersoFire` cuts off a part whose field is 0)
have their 5-bit field one bit lower on the USA disc (mask 0x1F00 against 0x3E00, also
0x1F000000 against 0x3E000000 for the next part). Each program is consistent with itself, so
the behaviour is the same; the numbering matters when knowledge or code moves between versions
(memory addresses, cheats, Phase 4 ports of USA behaviour).

## USA against Europe, routine by routine (2026-12-04)

The four PS1 programs come from one compiler, so a routine nobody changed compiles to the same
instructions; only addresses move. `ps1_diff.py` masks the addresses (and stack offsets, branch
targets and the choice of saved registers), pairs the routines and lists every change. `--c`
shows the changes as decompiled C from Ghidra (exports `work/ghidra/ps1_usa`, `ps1_eur`, `ps1_jpn`,
made with `tools/ghidra/analyze.sh`), which also hides register choice: read that way, every change below
was checked by eye. Routines = call targets, prologues after a return, the entry point and
`main` (which the start-up code reaches with a jump; the PC twin is named `PSX_main`).

| Pair | Routines | Unchanged | Changed | Only in the first / second |
|---|---|---|---|---|
| Europe / Germany (the black-blood rebuild: [below](#germany-against-europe-routine-by-routine-2026-12-04)) | 946 / 946 | 935 | 10 (5 real) | 1 / 1 |
| Europe / USA | 946 / 940 | 778 | 154 | 14 / 8 |
| Europe / Japan | 946 / 1007 | 660 | 248 | 38 / 99 |

Japan as a third witness: of the 154 routines that differ between Europe and the USA, **90**
differ in the USA alone (Japan = Europe), **11** are the same in the USA and Japan (Europe alone
differs: PAL), **53** differ in both (each its own way). The unpaired ones are mostly heavily
changed twins (the USA's 0x8003D8AC reads the same 20-entry sector trail as Europe's
0x8003DFFC); the rest are listed below. Names are the PC twins'; addresses are Europe's unless
stated. No change below has been seen in a running game yet.

### 1. Europe's PAL adaptations (USA = Japan, both NTSC; CONFIRMED by the values)

Screen 320×256 instead of 320×240 (`load_all_ingame`, display set-up at 0x8001F3DC); a call to
the Psy-Q `SetVideoMode` (0x800769BC, Europe only: store the mode, return the old one) with
PAL at start-up and in `db_init_res`; HUD centre line 272 instead of 256 (`set_board_pos`);
other screen-centring offsets (`db_init_screen`); time conversions by 24 instead of 20
(`GT_UnBlockAnimPerso`, `main`, 0x80062958), the 6:5 ratio of 60 Hz to 50 Hz.
`play_track_trap` and `SetDefDispEnv` differ only in how the same thing is written.

### 2. Renumbering only (CONFIRMED: no behaviour change)

The flag swap and the body-part layout of the previous section are the whole change in:
`do_perso_phase_attak`, `make_game_trap`, `GT_CombatPeople`, `GT_AxePersoToPerso`,
`GT_TryRelinkPerso`, `GT_GenObjectMessagesMix`, `GT_People_Make_Tree`, `GT_IsPersoDeadAlive`,
`GT_IsPersoCutedDead`, `GT_IsPeopleCutedOnIsFoot`, `GT_GetInfosCuted`,
`GT_IsPeopleAble_Protection`, `GT_PeopleFioleCHC`, `GT_SetPeopleFreezed`, `GT_InitPersoAnimMix`,
`set_end_boss`, `calc_angle_herotete`, `set_perso0_prim`, `build_perso_tree_hide`,
`set_people_disp_aff`, `set_people_disp_disp`, `RamassePerso3D` (also reads the attach slot
from another field of its record). Several more are register choice or order only
(`GT_AnimBase`, `GT_DeletePersoOnSector`, `GT_AddPerso_SectorStack`, `set_board_cont_bar`:
byte counters in the USA, 16-bit in Europe, same logic).

### 3. Main-line refinements the USA program lacks (Europe = Japan; "PC" = checked in `NC.EXE`, the same as Europe)

| Routine | Europe, Japan (and PC where marked) | USA |
|---|---|---|
| `GT_GetNearestPeople` (nearest enemy) | skips type 6 (Crowley) and type 18 (Boss, unless game flags 0x7800000). PC | finds them too |
| `GT_TestEnchainement` (combos) | the "chain allowed" flag starts cleared. PC | **bug**: on one path the flag is whatever an uninitialised register holds |
| `GT_PersoTouchePersoPower` (damage; added 2026-12-06, [combat.md](combat.md)) | Easy doubles the enemies' damage except in the demos and the boss levels MAP15–18. PC | doubles in the boss levels too (only the demo test) |
| `GT_GetSubLiveVal` (damage formula) | a hit from an owner-less object (attack 39) does a third of the damage to the hero in Play Monster mode. PC | full damage |
| `FloorPerso3D` + 0x800419B4 (PC twin `GT_PersoColNewHSol`, Europe only) | a character does not move onto a floor where it would be inside geometry: it keeps its old floor and re-reads its sector's upper floor. PC | snaps to the new floor |
| `MovePerso3D`, `Seb_RunCam` + 0x80037CF4 (Europe only) | the hero's slide stops in the first 150 time units of states 1–4 | no such stop |
| `GT_PlayDemo_End` (self-running demo) | fades out over 30 frames when the end marker ("ALAN") is within the next 10 entries, so the last steps still play under the fade. PC | stops the recording at the marker (0x80062CC8); `get_pad` then starts the same 30-frame fade (0x80042E28). Both fade on screen (CONFIRMED by running, 2026-12-06) |
| `set_obj_prim` | objects are brightened by a level-wide light value (clamped to 255). PC | none; instead `set_obj_prim`, `calc_obj_matrix` and `cal_camera_mat` load the GTE light matrix (Psy-Q `SetLightMatrix`, USA 0x8007A3D0) for each object |
| `set_anm_obj_fiol`, `set_anm_obj_fiol_fl` (thrown vials) | land on a sector's upper floor and bounce off a ceiling (sector flags 0x1000 / 0x2000) | the same test is made and ignored |
| `GT_RecupFiole` (pick up a vial) | reach 170 / 200 units, only within 207 units of height. PC | 160 / 320 units, any height |
| `GT_TestCollBreak` | hit margin 24 units. PC | 32 |
| `GT_TestPersoColPerso`, `GT_PersoCol`, 0x80041F9C (Europe only) | characters push each other at the sum of their radii; a separate all-characters pass | tested against the other's next position, at up to √2 × that distance |
| `GT_GenObjectMessages` (animation events) | event 231 clears the "no collision" state that event 230 sets (both occur in the animations: `docs/formats/events.md`). PC. Moving a character by an event re-reads the upper floor | event 231 does nothing |
| `set_perso_water`, `set_tree_water` | body parts lose their "under water" bit on leaving the water; cut-off parts handled | the bits are not reset |
| `GT_SetHeroFire` | type 13 (Thames) catches the hero's fire at any height | only within 207 units |
| `GT_SetPeopleBurned` | characters with flag 0x40000000 (+0x2C8) never burn | marked burned, without the animation |
| `GT_PlayPeopleExplo` | more states excluded from the death animation | fewer |
| `GT_PersoActFrappeur` | under game flag 0x2000000 a striker's hit counts only at height 448 | always |
| `set_trainee_prim` (weapon trail) | off while hero flag 0x200000 is set | always drawn |
| `GT_InitPersoAnim` | also removes the character from its sector list | no |
| `GetBestAngle` (AI direction) | +100 to one distance and a bias of 10012 when a flag is clear | neither |
| `GT_SetHeroBoardItem` | an item use can be forced (second parameter) | no |
| `GetControllers` | a pulled-out controller pauses the game after 5 frames, not in cut-scenes or menus | pauses at once |
| `GT_PlayPerso` (hero controls) | the half-speed turn only for an analog pad's half push (pad type 7), so a digital pad turns at full speed. PC | no pad-type test: half speed whenever Block is held and the stick is not pushed fully sideways, so a digital pad always turns slowly while blocking ([controls.md](controls.md) section 3) |
| `main` (`PSX_main`) | keeps the level chosen before the MAP20 room (`chtlevel`) and returns there when MAP20 ends with result 7 ([cheats.md](cheats.md)) | does not keep it: level 0 |
| `CARD_LoadOurGame` | a loaded game opens Choose Level (menu 35) at the saved level; a finished game (level 20 saved) restarts at level 1 with cheat entries 8, 0 and 3 unlocked and the cheat menu (38). (Corrected 2026-12-05: level 20 here means "finished", not MAP20, and the entries are unlocked, not switched off; [../formats/saves.md](../formats/saves.md)) | the level starts at once; a finished game restarts at level 1 from the main menu (11), nothing unlocked |
| `build_filename_cd` | with "Play Monster" on, levels marked `&` (no monster set) load the chosen hero's set | Ignatius's set, and the hero choice is reset |
| `menu_check_cheat` | 66-byte code records | 50-byte ([cheats.md](cheats.md)) |

Some Europe-only lines do nothing (an `if` with an empty body: enemy types 22 and 6 in
`GT_IsPersoToucheObjFire` / `GT_AxePersoToPerso`, a count of placed items in
`GT_SetHeroBoardItem`): left-over code, not differences in behaviour.

### 4. USA-only code (on no other version; PC checked where marked)

* `Seb_RunCam`: while game flag 0x4000000 is set (also read by `set_end_boss`), the camera code
  puts the hero on a fixed point facing a fixed direction. PC: not there.
* The target height of a jump, grab or pick-up (Perso +0x2D4: `GT_SetHeroFire_Perso`,
  `GT_SetHeroFire_Obj`, `GT_RecupUpgrade`, `GT_RecupFiole`) is stored relative to the model's
  base; elsewhere absolute. PC: absolute. HYPOTHESIS: the same behaviour, kept differently.
* `efx_add_burned` sets a body part alight only if it exists, has a model and is not part 1;
  Europe checks only "exists", in the callers.
* `GT_PersoNoCollReborn` stops the character and rounds its position to whole units before its
  collision test, and always answers 0.
* `GT_PersoCol`: a ceiling check (stop rising under a sector with flag 0x2000) that Europe does
  not have there.
* `do_JoseTarget` (type 5, Jose) cycles through 4 target points instead of 3.
* Dropped and picked items (`set_perso_dead_item`, `GT_DrawOnePickItem`, 0x8003DE6C): kept per
  character, 2 shown; Europe keeps a table of 4.
* `LoadFile` waits for the CD read once after the retries; Europe waits after each try.

### 5. Data (CONFIRMED on the data)

About 94% of the data words line up once pointers are masked. Besides the cheat records and the
level table ([cheats.md](cheats.md)), the differences are text: the memory-card save names
`BESCES-00582` / `BASLUS-00582` (so saves do not carry over between regions); a combo name
spelt "Balerina" in the USA; level names in capitals in the USA name list; Europe-only menu
texts (a level chooser title, "Combo %s", a CD error message); a USA-only debug message
("PANIC"); and **character type 1 named "Shirley"** in the USA program's name list, where every
other version says Nadia. Nadia's texture page is `_SHIR01` on every version, so HYPOTHESIS:
Shirley was the second hero's earlier name ([../UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L5).

### For the port

The PC program follows the main line, so it already has every refinement in part 3 (ten of
them checked). Nothing in the USA code needs porting. Worth seeing in an emulator before
deciding anything: the object lighting (USA light matrix against Europe's brightening), the
character push distance, and the vial reach.

## Japan against Europe, routine by routine (2026-12-04)

The Japan program (built January 1998: the last PS1 build, a month after the PC's) compared with
Europe the same way (`ps1_diff.py eur jpn`; `--c` with the three Ghidra exports, which now name
the Sony library routines: [../TOOLS.md](../TOOLS.md)). The USA program is the third witness, and
the address tells which part of the program a routine belongs to (the Sony library starts at
Europe 0x80074450, Japan 0x80073CF8; the game code lies before it).

| Routines (Europe / Japan) | Game code | Sony library | Total |
|---|---|---|---|
| changed in Japan alone (USA = Europe) | 67 | 115 | 182 |
| changed, Japan = USA (Europe alone differs: its PAL adaptations, part 1 above) | 9 | 2 | 11 |
| changed in Japan and the USA, each its own way | 53 | 2 | 55 |
| only in Europe / only in Japan | 10 / 18 | 28 / 81 | 38 / 99 |

Read as C, 2 of the 67, 4 of the 53 and 57 of the 115 show no difference (register choice or
order only). Every change below was read as C in both programs. CONFIRMED means "the code does
this"; what a player sees is HYPOTHESIS until tried in an emulator, and none of it has been yet.
Names are the PC twins'; addresses are Japan's unless stated.

### 1. A newer Sony library (CONFIRMED)

Japan is linked with version 4.0 of Sony's Psy-Q libraries (the library modules' version stamps;
library source dates up to 1997-03-28), Europe, Germany and the USA with 3.6 (dates up to
1996-09-13). That explains every changed library routine and most of those found in one program
only. One part of it matters to the game: Japan reads the controllers through Sony's pad library
(`libpad`, which knows the analog controller and drives its motors), where Europe calls the older
BIOS routines `InitPAD` / `StartPAD` / `StopPAD`; `GetControllers` was rewritten for it. (The
add-on has no `libpad` signatures: those routines were recognised by what they call, so their
names are HYPOTHESIS.) The rewrite also dropped the analog extras Europe, Germany and the USA have:
the right stick (choosing the item) and the two stick clicks (L3 block, R3 use the item);
CONFIRMED in code, 2026-12-05 ([controls.md](controls.md)).

### 2. New in Japan (CONFIRMED as code; on no other version, PC included)

* **Vibration** (DualShock): a table of 14 effects (0x800D96A0, 5 bytes each: a strength from 40
  to 255 and two switches) and seven new routines (0x80070C5C–0x8007112C: reset, start, stop and a
  per-frame update that `game_main_loop` calls). Effects start on bouncing and rolling objects,
  explosions, a hit (`GT_PersoTouchePersoPower`), item use (`GT_PersoAct`, `GT_UseHeroBoardItem`),
  vials (`GT_IsPeopleFiole`), the hero's death (stopped on rebirth) and an earthquake (stopped by
  `QuakeCam`); the pause screen stops the motors. Only with an analog controller (pad type 7),
  not in the two demo modes (`game_pref & 0x30`, [game-flags.md](game-flags.md)), and only with the new option **"Vibrations : On / Off"**
  (`game_pref+0x22` bit 0x400).
* **"View Combos : On / Off"** (`game_pref+0x22` bit 0x200): on Easy, the first two item pickups
  of the first level (map 0) open a help menu (menu 14; the same in every version, Europe
  0x800536DC, Japan 0x80053918); Japan does this only while the option is On. The option also
  switches the per-level combo hint, which Japan shows on either difficulty where Europe and the
  USA show it on Easy only ([options.md](options.md) 3.3). It is saved with the cheat settings.
  Start value Off (CONFIRMED by running, 2026-12-05).
* **Difficulty**: the option itself is old. Every version has "Difficulty : Easy / Hard"
  (`game_pref+4` bit 0x8000000, set = Hard), and Europe and the USA give Easy the same three
  effects: enemies take double damage (`GT_PersoTouchePersoPower`), the health drain is 1.5 ×
  slower (`set_board_live_regl`), and the pickup help above; the per-level combo hint is also
  Easy-only there. **Europe, Germany and the USA start on Hard**, Japan on Easy (CONFIRMED by
  running the boot programs' start routines, [options.md](options.md)). The PC has the first two only
  (**corrected 2026-12-05**: its `GT_AddHeroBoardItem` still counts pickups but no longer opens the
  help box, and no other code opens it in normal play; [menus.md](menus.md) section 6). Japan adds:

  | Where | Easy | Hard |
  |---|---|---|
  | `GT_GetSubLiveVal` | the damage the hero takes is halved | |
  | `game_main_loop_init` | at level start, the **block chance** of all 38 character types (life-record bytes 6–7) is halved (meaning found 2026-12-06, [combat.md](combat.md)) | |
  | `efx_add_knife`, `play_efx_knife` | thrown knives: one value and one per-frame step halved (HYPOTHESIS: slower knives) | |
  | `efx_add_boule` | fireballs: two values at 60 % (HYPOTHESIS: speed) | |
  | `do_Puit`, `do_Jose` | an extra behaviour of these two character routines is skipped | |
  | 0x80056130 (new) | | items 6, 7 and 8 (flash, napalm, GAT gun) cannot be used below weapon level 2; items 4 and 12 (freeze, ATO) not at level 1, yet allowed at level 0 (looks like a slip; to test). Item names: [items.md](items.md) |

  Like the old effects, the halved damage, the halved block chances and the item lock do not apply
  in the `game_pref & 0x30` modes; the item lock is also off with the "Unlimited" cheat.
* **Weapon upgrades reward more** (weapon level: `BoardItem`+2, 0x800CD926). Each upgrade adds 5
  to every item the hero already carries (slots 1–13, `GT_RecalPersoUpgrade`). Level 3 sets a flag
  (0x10 at 0x800CD938) that lets the killed hero come back once with full health (`GT_PersoKilled`,
  `GT_RebornHero`, `GT_SetPersoLive`, the health bar). From level 2, `GT_RecalPersoFire` also
  takes from the count of item slot 13 (meaning open).
* **Level names**: the level chooser shows "Start Level N : name" and the pause screen
  "Level N : name" (both texts exist only in the Japan program).

### 3. Fixes only Japan has (port candidates: the PC lacks them)

| Routine | Europe, USA, PC | Japan |
|---|---|---|
| `GT_PersoAct` (an item is used) | takes one from the item's count even when it is already 0 | only when it is above 0 |
| `opt_menu_view_map_line` (map screen: joining line pieces) | joins two pieces that share an end point | only when both belong to the same group (a byte of the line record) |

Both CONFIRMED as code, the PC checked. Both are in the port (`item_count`,
`map_lines`: [../PROXY.md](../PROXY.md)); the second, seen in Spitalfield, closes a gap in a
wall line of the map. Whether the first case can happen in play (an item used
with a count of 0) and what the second changes on screen are HYPOTHESIS: both need an emulator
test before they go into the port.

### 4. The same game, data laid out differently (CONFIRMED)

* **Compact faces**: the drawing code of characters, objects and effects (`calc_perso_matrix`,
  `set_perso_lie`, the `add_obj_expl*` / `add_perso_expl*` family, `GT_BuildTreePersoClut`, …)
  reads face records 4 bytes shorter, with single-byte vertex numbers: the code side of the
  Japan level-data finding ([../formats/level-data.md](../formats/level-data.md), "PS1 Japan:
  compact faces").
* **RS unpacking**: 0x8006C454 is the twin of the PC's `DecodeRS` (score 0.83) and exists in no
  other PS1 program; `load_ffcd_file` and `get_exp` changed around it. That matches Japan's
  RS-packed `.004` files ([../formats/level-data.md](../formats/level-data.md)).
* `game_pref+0x22` is read and written as 16 bits (the cheat bits are unchanged; the new options
  use 0x200 and 0x400: [cheats.md](cheats.md)), `clear_all_cheat` was rewritten, and the
  memory-card save and load (`CARD_SaveOurGame`, `CARD_LoadOurGame`) changed with them.
* Smaller: a sine-table lookup that wraps its index; a flag in the atmosphere file's header;
  VRAM loading in `GT_Trans_BF_Vram`; `GT_reflet` takes its draw mode from settings bytes.

### 5. Changed, meaning open

* `GT_IsPersoReleve` (getting up) tests other bits of `game_pref` word 0 (0x800000–0x4000000)
  and treats a boss case differently.
* `GT_HeroCutBody` uses the mask 0x4000038 instead of 0x38.
* `set_perso_jump`, `GT_MoveAnimPerso`: small changes to floor tests and timing.
* New routines: 0x80069F0C reads the sectors' heights at level start (`game_main_loop_init`);
  0x8005820C / 0x800582CC draw an extra bar on the HUD; 0x80058DEC clears `game_pref` word-1
  bits 0x800, 0x40000000 and 0x80000000 and stops vibrations 2, 3 and 13; 0x800561E4 is a new
  drawing helper of the HUD's item code (`set_board_prim`).
* Europe has two routines Japan lacks: 0x800673A4 (2,544 bytes), **the password checker**
  (CONFIRMED by running it, `tools/engine/passwords.py`, 2026-12-05; Japan has no passwords), and
  0x800719B8, an entry with button symbols for menu 37 (Europe addresses; purpose open).

### The 55 routines the USA and Japan both changed

Separated by comparing each changed line with the third program: the USA side is what the USA
section above lists; the Japan side consists of the changes in parts 2–5 (vibration calls,
difficulty, upgrade rewards, compact faces, menus and HUD, file loading, saves). The lines the USA
and Japan share against Europe are few: the NTSC values. The largest Japan sides are the menus
(`build_menu_action`, `init_menu_pos`, `build_menu_prim`, `build_menu_view_map`), the HUD
(`set_board_live_bar`, `init_board_val`, `set_board_prim`), the character update (`GT_PlayPerso`,
`GT_RecalPersoFire`, `GT_IsHeroCollideEnmy`), `calc_perso_matrix` (faces) and `load_ffcd_file`.

### For the port

* The PC equals Europe here: it has nothing of parts 2 and 3.
* Phase 4 candidates: the two fixes of part 3 (after the emulator test); Japan's difficulty
  changes and upgrade rewards as an optional "Japanese rules" variant (they change the game's
  balance, so whether and how to offer them is a Phase 4 decision); the level names in the
  chooser and pause screen.
* Phase 6: the vibration table and its triggers are a ready design for controller rumble on PC,
  with the original's own choice of events and strengths.
* Part 4 needs no porting: the same game in smaller data.

## Germany against Europe, routine by routine (2026-12-04)

New Ghidra export `work/ghidra/ps1_ger` (made like Europe's, with the 3.6 library names), then
`ps1_diff.py eur ger --c`. The German program is Europe's, rebuilt with a few edits (same size,
same 946 routines). Of the 10 routines listed as changed, **5 are not changes**: from
`GT_IsObjCollidePerso` to the routine after `GT_IsEnmyCollide` the code is identical over its
whole 2,880 bytes once addresses are masked (checked 2026-12-04); only the tool's routine
boundaries fall differently there, because the edit before it shifts the code by 12 bytes. The
real changes (CONFIRMED as code; what it looks like on screen: HYPOTHESIS until seen in an emulator):

| Routine (Europe; PC twin) | Europe (= PC) | Germany |
|---|---|---|
| 0x8003BCAC, `set_perso_blood` (the blood that flies off a hit) | colours the spray with the light colour of the floor under the character (Perso +0x2E0, a grey from the level's light table, [../formats/map-sectors.md](../formats/map-sectors.md) "Word 1") | keeps only the **green part** of that colour before the drawing. The spray's texture is red, so with no red or blue light left it comes out near black: the "black blood" |
| 0x800606A4, `set_blood_disp` (blood pools and splats) | the polygon's colour word = the same light colour | the same green-only colour: black splats |
| 0x8006636C, the menu text routine (PC `build_menu_disp`) | behind the menu entries it draws a textured band in three slices that opens out over a few frames (with sound 2 as it starts), and draws capital letters and digits (codes below 0x5B) semi-transparent | **no band** (the whole block is gone: 1,300 bytes shorter) and every letter opaque |
| two Sony sound-library routines (`SsSetMute`, `_spu_writeByIO`) | | different code for the same job (sizes 24 + 40 bytes against 64; 856 against 188 + 668). No version stamp in either program, so which library build: open |

HYPOTHESIS: the band behind the menu is a blood splash (the menu's texture strip, not yet looked
at), which would make all three game changes the same censorship.

The German **level files** (INVENTORY §6.2, read 2026-12-04):

* the story pictures of 8 levels, red blood darkened ([../formats/level-files.md](../formats/level-files.md));
* every `.004`: 8–16 bytes. Checked in MAP0, MAP1 and MAP2: four equal words in the hero's
  `Perso` at +0x2FC (MAP0 0x21F0 → 0x1C38; a field the PC game fills with the clock while it
  runs) and one to two table words of the zombie's and the demon's alternative palette tables
  (values like 0x004D7B5C → 0x004D7304, in MAP2 → 1). HYPOTHESIS: values left in the files by
  the tool that saved the levels, which changed when the levels were saved again; not content;
* every `.001`: the `.004` checksum in its header (word 3), which follows from the above
  (CONFIRMED: equal to the word sum of the `.004` in both versions, MAP0).

For the port: nothing to bring over from Germany except as an optional "German" display variant
(Phase 4: green-only blood colour, no menu band), if wanted at all.

## What it says about the builds

Europe, Germany, Japan, PC and N64 agree with each other wherever compared; the USA program
differs alone. The routine-by-routine comparison now says which way: the USA program lacks the
dozens of fixes and refinements in part 3, which Europe (1997-09-15), Japan (1998-01) and the PC
(1997-12, ten of them checked) all have, and its own differences (part 4) are few and small.
HYPOTHESIS (strongly supported): the USA program was built from an **older snapshot** of the
code, a branch split off before those fixes were made, although the build itself is dated
1997-09-26, eleven days after Europe's. Its level files match: an older `.003` layout and "a
different, probably earlier edit" ([regional-levels.md](../formats/regional-levels.md)), and the
older name "Shirley" for the second hero. For the port: the PC program follows the main line, so
the USA-only behaviour is a regional (and older) variant, not a fix to bring over.

Japan is the newest branch of the main line: it has every refinement Europe has, a newer Sony
library, new features and two fixes the PC lacks. HYPOTHESIS: work on the PS1 code went on after
the PC version was finished, for the Japanese release, which added support for the then new
DualShock controller (that is what the newer pad library was needed for) and retuned the game's
balance. Its level files fit: the same levels as Europe, re-encoded smaller
([regional-levels.md](../formats/regional-levels.md)).

## Open

(Done 2026-12-05: the start values. The disc's boot program, not `PSX2.EXE`, fills the settings
block; Japan starts on Easy with Vibrations On and View Combos Off, not "Easy, Off, Off" as
guessed here before; CONFIRMED by running, [options.md](options.md).)

* In an emulator: the object lighting (USA light matrix against Europe's brightening), the
  character push distance, the vial reach and the USA combo flag bug (part 3).
* In an emulator, Japan: the vibration effects, the extra
  Easy / Hard effects and the Hard item lock at weapon level 1, the upgrade rewards, and whether
  the two fixes of part 3 change anything visible.
* Which items the slot numbers are (needed to read the item lock and the upgrade rewards), what
  Japan's `game_main_loop_init` halves, the `game_pref` bits in `GT_IsPersoReleve`, and Europe's
  menu-37 entry with button symbols.
* The N64: the fire flag and the body-part field (its Perso layout is shifted by +0x44).
