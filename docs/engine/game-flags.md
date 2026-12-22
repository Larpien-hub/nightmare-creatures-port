# The two game flag words (`game_pref+0` and `game_pref+4`)

Found 2026-12-04. `game_pref` is the game's small global state block (PS1: at the top of RAM,
0x801FFF80; PC: a pointer at 0x004C00D0). Its first two 32-bit words hold flags. Every bit below
was listed with `tools/engine/pref_bits.py` (which routines set, clear, toggle and test it in the
PC program's decompiled C), then read in the code where needed.

* **CONFIRMED** = what the code does (read in the PC program).
* **HYPOTHESIS** = what it is for, until it is seen in the running game.
* **Never set** means: no write in the PC's decompiled C sets the bit, no write of a computed
  value can carry it, and a search of the machine code for OR instructions with the bit found
  none on `game_pref` (2026-12-04).
* Word 0's bits 0x10, 0x40000 and 0x400000 were also checked in the PS1 Europe program. The
  other bits were checked on the PC only.

Cheat bits are described in [cheats.md](cheats.md), item effects in [items.md](items.md), the game
clock in [timing.md](timing.md).

## Word 0 (`game_pref+0`)

| Bit | What it is | Set by | Status |
|---|---|---|---|
| 0x1 | set before each level loads; no reader found | `PSX_main`, `load_all_ingame` | set CONFIRMED; meaning open |
| 0x2 | the main menu's background level: forces level set 1 ([../formats/level-files.md](../formats/level-files.md)); also read by the menu display, the HUD and the game camera | `set_main_menu` | the set-1 rule CONFIRMED; the name HYPOTHESIS |
| 0x4 | nothing: only cleared, never set or tested | – | CONFIRMED unused |
| 0x8 | "Cut Body" cheat | cheat menu, save loader | CONFIRMED |
| 0x10 | **a second demo-playback mode that is never switched on** (below) | never set (PC, PS1 Europe) | CONFIRMED dormant |
| 0x20 | **attract-mode demo** (below) | `set_self_running` | CONFIRMED |
| 0x40 | game paused | `game_pause` (cleared by `game_unpause`) | CONFIRMED |
| 0x80, 0x100, 0x200, 0x400 | **weather**, from the level flags (below): read by the weather routines (`GT_meteo`, `GT_InitSectorMeteo`, `GT_DoSectorMeteo`, `set_meteo_prim`); 0x80 and 0x400 also change the footstep sounds (`GT_PlayStepSector`) | `GT_InitMeteo` | CONFIRMED; which weather each bit is: HYPOTHESIS |
| 0x800 | a life was lost: `GT_PersoLive` opens menu 4 | `GT_PersoLive` (cleared by `GT_RebornHero` and the death menu) | CONFIRMED |
| 0x1000 | game over, no lives left: `GT_PersoLive` opens menu 5 | `GT_PersoLive` | CONFIRMED |
| 0x2000 | the death menu was answered (menus 0x66 and 0x67 set it and clear 0x800 or 0x1000): `GT_PersoLive` then puts the hero back (`GT_RebornHeroRepos`) | `build_menu_prim` | CONFIRMED; HYPOTHESIS: "continue" |
| 0x4000 | a trap event is running (object scripts 50 / 51, `make_game_trap`); read by the camera runner and `play_track_trap` (music) | `make_game_trap` | CONFIRMED |
| 0x8000 | the level's end position was reached; read by 19 routines (combat and collisions stop, `GT_GameFinish`) | `GT_PersoFinishPos` | set CONFIRMED; effects HYPOTHESIS |
| 0x10000 | the HUD values are set up: while it is on, `init_board_val` and `set_it_board_defs` keep the lives and the item stock from the last level. A new game (no saved game loaded) clears it, so lives start at 3 and the stock at the defaults | `init_board_val` (and `PSX_main` after a load) | CONFIRMED |
| 0x20000 | "Reduce" cheat | cheat menu, save loader | CONFIRMED |
| 0x40000 | level flag (MAP12–15, 18, 19); **read by nobody** (PC, PS1 Europe) | `GT_InitMeteo` | CONFIRMED unused |
| 0x80000 | **freezes the game clock**: passed to `GetMyCurrentTime`, which then leaves `myCurrentTime` unchanged (main loop, level start, menu); only ever cleared | never set | CONFIRMED dormant |
| 0x100000 | the map view is open; while set, the analog stick's half pushes are ignored (`GetControllers`, CONFIRMED in code, [controls.md](controls.md)) | `set_menu_view_map` | HYPOTHESIS (name) |
| 0x200000 | read by `game_main_loop` only; only ever cleared | never set | CONFIRMED dormant; meaning open |
| 0x400000 | level flag (MAP0, 12, 13, 14, 19); **read by nobody** (PC, PS1 Europe) | `GT_InitMeteo` | CONFIRMED unused |
| 0x800000 / 0x1000000 / 0x2000000 / 0x4000000 | **boss level** MAP15 / MAP16 / MAP17 / MAP18 (one level each). 25 to 29 routines each change the rules there: the boss can be targeted, the flash and REP don't work, `seb_doprg` runs the boss routines; in MAP16 `init_board_val` makes slot 5 (CHC) the current item | `GT_InitMeteo` (level flags) | CONFIRMED |
| 0x8000000 | a scripted camera sequence is running; the controls are read differently (`GetControllers`, `get_pad`). `Seb_RunCam` sets it when its orbit camera starts (CONFIRMED in code, [camera.md](camera.md)) | `Do_Cam_BOSS_2`, `Do_Cam_BOSS_3`, `Do_Cam_SPITAFIELD_II`, `Seb_RunCam` | HYPOTHESIS: a cut-scene with the player's input off (boss cameras, and the orbit camera, probably the death camera) |
| 0x10000000 | only ever cleared (by the same camera routines and on rebirth); never tested | never set | CONFIRMED unused |
| 0x20000000 | menu camera state (read by the menu camera, fades, credits) | `set_main_menu` | HYPOTHESIS |
| 0x40000000 | a menu is open over the game (16 readers, e.g. `GT_AnimPersoWait`, `GT_GameFinish`, `GetControllers`). While set the stick adds no directions, and on the PC Escape means "back" instead of pause (CONFIRMED in code, [controls.md](controls.md)) | `set_main_menu` | HYPOTHESIS |
| 0x80000000 | read by the boss camera routines, `GT_GameFinish`, `GT_PlayPerso`, `Seb_RunCam` and the menu code; cleared by the game-over menu (0x67) and `free_menu_flags`. In `Seb_RunCam` it would force the orbit camera ([camera.md](camera.md)) | never set | CONFIRMED dormant |

### The level flags (`.003` offset 0x6320)

`GT_InitMeteo` clears the weather and boss bits and ORs in one word of the level's `.003` file. The
PC loads `.003` at 0x008EA540 (object *n* sits at 0x008EA540 + 0x814 + 4*n*, the character table
0x130–0x1D0 at 0x008EA670), so `DAT_008F0860` = `.003` offset **0x6320**, just before the boss block
(0x6360, [../formats/level-data.md](../formats/level-data.md)). The word is the same in every set of a
level (PC, checked 2026-12-04):

| Level | Flags | Level | Flags |
|---|---|---|---|
| MAP0 | 0x400200 | MAP11 | 0x80 |
| MAP1, 7, 8, 21 | 0 | MAP12, 13, 14, 19 | 0x440000 |
| MAP2, 6, 10 | 0x480 | MAP15 | 0x840000 |
| MAP3, 5 | 0x80 | MAP16 | 0x1000100 |
| MAP4, 9 | 0x100 | MAP17 | 0x2000000 |
| MAP20 | 0x200 | MAP18 | 0x4040000 |

### The two demo modes (0x20 and 0x10)

25 routines test the two bits together and then follow "demo" rules:

* the item stock is 1 of each kind from slot 2 to 13 ([items.md](items.md));
* cut-body and some sounds are off, and combos are tested differently;
* the level's second start position is used (`.004` header 0x1C–0x28);
* the controls come from a recording (`GT_GetPlayDemo`): steps of 4 bytes, each holding the pad
  bits, a repeat count and the clock step to use.

The PC program only plays recordings: nothing writes into one. The two bits differ in two places:

| | 0x20 (attract demo) | 0x10 (never set) |
|---|---|---|
| Set by | `set_self_running`, when the menu is left alone: on the PS1 (Europe) each time the menu's 750-frame countdown runs out, for six demo levels in turn; on the PC only if the menu's own level fails to load, so in practice never (below) | nothing (PC, PS1 Europe) |
| `get_pad` | any key, or the end of the recording (`GT_PlayDemo_End`), ends the level and returns to the menu | neither test is made: keys don't stop it and the end is never checked |
| Game clock (`GetMyCurrentTime`, word 0 passed in registers) | advances by the step stored in the recording, so the replay is exact | follows the real vsync count and stores the step it measured, the way a recorder would |

HYPOTHESIS: 0x10 is what is left of the developers' recording mode (the recorder itself is not
in the PC program), or a show mode that plays without stopping. Earlier notes guessed that the 0x30
modes were a 2-player mode; the code says they are demo playback.

### When the attract demo starts (2026-12-06)

The title menu (`set_main_menu`) counts down 750 menu frames; any input starts the count again.
What happens when it reaches 0 differs (CONFIRMED in code):

* **PS1 Europe** (0x8006F1F8–0x8006F23C): if fewer than six demos have played (`cur_slf_demo`,
  `$gp`+0x22C), the next one starts: `set_self_running` with the next level of a six-entry table
  (0x80083528: level IDs 4, 10, 12, 2, 11, 7, the same as the PC's; the PC's level table,
  0x4B61BC, pairs them with Nadia, Ignatius, Nadia, Ignatius, Nadia, Ignatius; the first two
  match the European capture below, all six the German one). After the sixth, the countdown plays the intro instead
  (`play_this_stream("\STREAM1.EXE;1")`). HYPOTHESIS: the intro program reloads `PSX2.EXE`, which
  starts the count of six again from 0.
* **PC** (0x427829): the countdown always plays the intro (`play_this_stream` with
  `\STREAM1.EXE;1`, so `PSX_main` plays `int.crh`). The demo cycle, with the same six-level table
  (0x4B62B8), is reached only when `set_menu_map(21)`, the loading of the menu's own level,
  fails. So the unpatched PC shows no attract demos, and its countdown counts drawn frames, which
  the PC does not cap (B26). The demo player itself (`GT_SelfDemo_Init`, `GT_GetPlayDemo`,
  `GT_PlayDemo_End`) is complete, but the PC's level files carry **no recordings**: they are
  Europe's level data with the recording cut out (CONFIRMED as data,
  [../formats/level-data.md](../formats/level-data.md), "Attract-demo recording").
  `GT_SelfDemo_Init` takes the recording from a pointer (0x8EFD60) that is filled indirectly;
  what it points at on the PC was not checked.

**The port** (2026-12-11, patch `attract_demos`, [../PROXY.md](../PROXY.md)) sends the PC's
countdown into its own demo cycle (0x4272FF) and hands `GT_SelfDemo_Init` PS1 Europe's
recordings. Found on the way (CONFIRMED in code and by running): the PC's `level` (0x4D0C78),
which `set_self_running` returns, is the **index** of the level table at 0x4B61BC (12-byte
entries: map number, hero 0 Ignatius / 1 Nadia, …), not the map number; the demo table holds
map numbers (4, 10, 12, 2, 11, 7 are indexes 5, 8, 14, 3, 12, 13).

**CONFIRMED by running** (PS1 Europe, `reference/captures/ps1_eur/ps1_eur_handsoff_01`, see
[../CAPTURES.md](../CAPTURES.md)): the menu stays 30 s (750 frames at 25 a second), then the first
demo (Nadia) and, after the next 30 s on the menu, the second (Ignatius); no intro in between.

The five programs side by side (CONFIRMED in code; `set_main_menu` and its PS1 twins found with
`ps1_compare.py match`, scores 0.71–0.77):

| | PC | PS1 USA | PS1 Europe | PS1 Germany | PS1 Japan |
|---|---|---|---|---|---|
| Menu routine | 0x427210 | 0x8006D2CC | 0x8006EAF8 | 0x8006E5EC | 0x8006DE20 |
| Countdown when the menu opens | 750 | 750 | 750 | 750 | 750 |
| After an input | 750, except while word-1 bits 0x3000000 are set (a fade running, the menu ending: HYPOTHESIS) | **1,250**, at any time | as the PC | as the PC | as the PC |
| Counts on menu | 10 | 11 (the USA numbers its menus differently, HYPOTHESIS) | 10 | 10 | 10 |
| When it runs out | the intro, every time | the next demo; the intro after **four** | the next demo; the intro after six | as Europe | as Europe |
| Demo levels (table) | 4, 10, 12, 2, 11, 7 (0x4B62B8, unreachable) | **4, 10, 12, 2** (0x8008EE94) | 4, 10, 12, 2, 11, 7 (0x80083528) | as Europe (0x8008301C) | as Europe (0x80084F3C) |
| Demo counter | `cur_slf_demo` | `$gp`+0x220 | `$gp`+0x22C | `$gp`+0x22C | `$gp`+0x230 |
| The choice | 0x427829 | 0x8006D924 | 0x8006F1F8 | 0x8006ECEC | 0x8006E514 |

So the USA program, the oldest, has four demos and a longer wait after a button press; the later
main line added two demos (levels 11 and 7) and the 750 after input; the PC kept the table but
sends the countdown straight to the intro.

**PS1 USA, CONFIRMED by running** (`ps1_usa_handsoff_01`): 25 s on the menu, four demos (the
briefings name the levels Highgate Cemetery, a city level, Bloomsbury and Thames Tunnel), then
the intro with the Activision logo. The loop then starts again and repeats exactly
(9 min 31.9 s).

**PS1 Germany, CONFIRMED by running** (`ps1_ger_handsoff_01`): 30 s on the menu, six demos
(Highgate Cemetery, a city level, Bloomsbury, Thames Tunnel, London Zoo, Marylebone, with the
heroes of the level table), then the intro, from the Kalisto logo on. The loop repeats exactly
(14 min 31.3 s). Every scene that Europe's 7-minute capture shows has the same timing in
Germany's.

**PS1 Japan, CONFIRMED by running** (`ps1_jpn_handsoff_01`): 25 s on the menu (NTSC, as the
USA), the same six demos with the same heroes, then Japan's long intro (4 min 55 s, from the
Kalisto logo on). The loop takes 18 min 30.0 s; the second time round the first demo starts
about half a second earlier (a shorter loading gap), the rest keeps the same lengths.

So the attract loop is CONFIRMED by running on all four PS1 discs, and the demos replay at a
pace set by how fast the console draws, not by the clock (the clock follows the recording):
[../CAPTURES.md](../CAPTURES.md), "How fast the demos run".

## Word 1 (`game_pref+4`)

| Bit | What it is | Set by | Status |
|---|---|---|---|
| 0x1 | only cleared (game start, menu, demo), never tested | never set | CONFIRMED unused |
| 0x2, 0x4, 0x80, 0x400, 0x100000 | no use found | – | CONFIRMED unused |
| 0x8 | when on, the timed **health drain** in `set_board_live_regl` stops (the meter that falls over time and that Easy slows down, [versions.md](versions.md) "Difficulty"); only ever cleared | never set | CONFIRMED dormant; HYPOTHESIS: a "no drain" switch (the N64 menu has an "Adrenaline" option, text only so far: [../formats/n64.md](../formats/n64.md)) |
| 0x10 | a cheat-entry or menu overlay is being added (read by the menus, the HUD and the Debug overlay) | `init_cheat_add`, `init_menu_add`; on the N64 also the combo-hint routine 0x80040CCC when it opens its box ([options.md](options.md) 3.3) | HYPOTHESIS |
| 0x20 | **the orbit camera is on**: `Seb_RunCam` copies its orbit switch (0x008E7880) here every frame ([camera.md](camera.md); HYPOTHESIS: the death camera circling the fallen hero). Read together with 0x800000 (the pair 0x800020, "a special camera view is on") by 22 drawing and effect routines | `Seb_RunCam` | CONFIRMED source and meaning; what the 22 routines change open |
| 0x40 | pause requested from the controls | `GetControllers` | HYPOTHESIS |
| 0x100 | sound muted for the pause | `game_pause` | CONFIRMED |
| 0x200 | a saved game was loaded: `PSX_main` skips the new-game reset and `init_board_val` takes the hero's value +0x35A from the save | `CARD_LoadOurGame` (cleared by `init_board_val`) | CONFIRMED |
| 0x800 | REP item active | item landing | CONFIRMED ([items.md](items.md)) |
| 0x1000 | "Play Monster" cheat | cheat menu, save loader | CONFIRMED |
| 0x2000 | the cheat gate | `make_cheat_on`, `menu_check_cheat` | CONFIRMED ([cheats.md](cheats.md)) |
| 0x4000 | the nameless cheat entry 6 (new games start in MAP20) | cheat menu, save loader | CONFIRMED |
| 0x8000 | **start with the level's own item stock** (below); treated like a loaded save by `PSX_main` and `init_board_val` | the consoles' password checkers (PS1 Europe, Germany, USA; N64); never set on the PC | CONFIRMED by running (consoles); dormant on the PC (corrected 2026-12-05) |
| 0x10000 | set after any accepted cheat code; `init_menu_sel` then shows the `Start <level>` entry (cheat 8, the level chooser) | `make_cheat_on` | CONFIRMED |
| 0x20000 | "Disable Combos" cheat | cheat menu, save loader | CONFIRMED |
| 0x40000 | in the demo modes: `get_pad` no longer adds the demo's menu overlay (`init_menu_add`) and `GT_SelfDemo_Init` allows a recording 64 times longer (0x8000 steps instead of 0x200); never set or cleared | never set | CONFIRMED dormant |
| 0x80000 | "Play Track Options" cheat | `make_cheat_on` | CONFIRMED |
| 0x200000 | "Play Blur" cheat (no effect on the PC) | cheat menu, save loader | CONFIRMED |
| 0x400000 | only cleared (save loader, menu, cheats, pause); never tested | never set | CONFIRMED unused |
| 0x800000 | **the top-down camera**: `Seb_RunCam` then calls `Do_mode_LikeLoaded`, which hangs the camera straight above the hero looking down ([camera.md](camera.md)). Also read by 23 drawing and effect routines, mostly as the pair 0x800020 (with 0x20 above); only cleared in `PSX_main` | never set | CONFIRMED dormant; meaning CONFIRMED in code |
| 0x1000000 | a screen fade is running (set by the main loop and menu, cleared by `play_screen_fade`) | `game_main_loop`, `set_main_menu` | HYPOTHESIS |
| 0x2000000 | the level is ending (end reached, demo over, quit): about 20 routines stop the characters | `GT_GameFinish`, `GT_PlayDemo_End`, `get_pad` and others | HYPOTHESIS |
| 0x4000000 | "Debug" cheat | cheat menu, save loader | CONFIRMED |
| 0x8000000 | **Hard** difficulty (toggled by the options menu, kept in saves). **Set at power-on in PS1 Europe, Germany and the USA** (their boot programs' start routine); clear on the PC, in Japan and on the N64 ([options.md](options.md), CONFIRMED by running) | `build_menu_action`, `CARD_LoadOurGame`, the consoles' start routines and password checkers | CONFIRMED ([versions.md](versions.md)) |
| 0x10000000 | "Unlimited" cheat | cheat menu, save loader | CONFIRMED |
| 0x20000000 | when on, `set_trainee_prim` draws no weapon trail | never set | CONFIRMED dormant |
| 0x40000000 | FLH flash active | item landing | CONFIRMED ([items.md](items.md)) |
| 0x80000000 | ATO active | item landing | CONFIRMED ([items.md](items.md)) |

### The level's own item stock (word 1, 0x8000)

With 0x8000 on, `init_board_val` copies 14 values from `.003` offset **0xF4** into the item counts
(slots 0–13) and 14 values from offset **0x110** into the item-owned flags (the flags
`set_it_board_defs` sets when a count is not zero). Every level file has both arrays (PC, all
sets, 2026-12-04; the same in every set of a level):

* **0xF4, counts:** almost every level holds 1 EXP (slot 2), 1 REP (3), 1 NRF (10), 2 NRP (11) and
  2 pistol shots (13). Exceptions: MAP0 only the pistol (1); MAP16 adds 1 CHC (5); MAP17 has 3
  NRP; MAP18 only 2 NRF and 2 NRP.
* **0x110, owned flags:** they grow with the level order. MAP1 has NRP and the pistol, MAP2 adds
  REP and NRF, MAP3 EXP, MAP4 CHC, MAP5 GAT, MAP6 FLH, NAP, CUT and ATO, MAP7 FRZ (every kind from
  2 to 13). Some later levels leave a few out (MAP8 has no FRZ, NAP, CUT or ATO). MAP0, MAP20 and
  MAP21 have none.

**The consoles use them for password starts** (corrected 2026-12-05): a password holds no item
counts, so the password checkers of PS1 Europe, Germany, USA and the N64 set 0x8000 and the
level supplies the kit (CONFIRMED by running the checkers; the PS1 Europe and USA
`init_board_val` test the bit like the PC's, CONFIRMED in code; [../formats/saves.md](../formats/saves.md)).
The PC has no password code, so on the PC nothing sets it and the arrays go unused. The PC's
`init_board_val` clears the bit after use; the PS1 twins do not, and where the consoles clear it
is not checked. As far as the code shows, the level chooser (`Start <level>`) starts like a new
game instead, with only the pistol (1).

## For the port

* The dormant bits (word 0: 0x10, 0x80000, 0x200000, 0x80000000; word 1: 0x8, 0x40000,
  0x800000, 0x20000000) mark code that the PC release never reaches (word 1's 0x8000, once on
  this list, is the consoles' password start). Each is a candidate for Phase 5.
  [../UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L14.
* Word 1's 0x8000 with the level's own stock is how the consoles start from a password. **Done
  in the port (2026-12-13, `level_kit`)**: a fresh game on a later level (the level chooser)
  gets the level's kit, copied by the port after `init_board_val` (0x8EA634 counts, 0x8EA650
  owned flags; the level number is the word at 0x4D0C78). The bit itself is not set, because
  with it `init_board_val` takes the hero's life from 0x933514, which only `CARD_LoadOurGame`
  writes (a fresh start would read a stale or zero value). Run "kit 1": India Docks from the
  chooser started with EXP 1, REP 1, NRF 1, NRP 2, pistol 2 and full health (CONFIRMED).
* Word 0's level bits 0x40000 and 0x400000 are set by levels and read by nobody: a dropped level
  feature (HYPOTHESIS: a weather or lighting effect).

## Open

* Which weather each of 0x80, 0x100, 0x200 and 0x400 is (read the weather routines, or look in an
  emulator).
* What word 0's 0x1 and 0x200000 are for. (Word 1's 0x20 / 0x800000 pair is now known: orbit and
  top-down camera, [camera.md](camera.md); what the 22 drawing routines do differently then is open.)
* The same map for the PS1 programs (only spot checks so far) and the N64.
