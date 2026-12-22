# Bug list

Phase 2 deliverable (brief: "every bug and glitch found in each version, and whether other
versions avoid it"). Phase 4 fixes every row that applies to the port, through executable or data
patches. **First version, 2026-12-04**: built from the Phase 1 findings only. Rows will be added
as Phase 2 fills its open checks (section 6). **Updated 2026-12-05** with the bugs players report
(section 7) and three PC bugs found in the code while matching them (B26–B28); and the same day
with the controls code of all six programs ([engine/controls.md](engine/controls.md)): B29, B30,
three rows in section 3, and the trigger rule behind R06; with the save and password check
([formats/saves.md](formats/saves.md)): B31–B34; and with the renderer check
([engine/renderer.md](engine/renderer.md)): B35, one row in section 3, one in section 5; **updated 2026-12-06** with the combat check
([engine/combat.md](engine/combat.md)): B36–B38; with the reference captures
([CAPTURES.md](CAPTURES.md)): B39; and with the first runs of the PC program
([PC_RUNS.md](PC_RUNS.md)): B40, one row in section 3, and B26, the missing attract demos and R05
seen by running; and with the proxy DLL's registry log ([PROXY.md](PROXY.md)): B41; and with the
PC's CD-music code and the port's music from files ([engine/cd-music.md](engine/cd-music.md)):
B42–B44, two rows in section 3, and R07 fixed in the port; **updated 2026-12-11** with the port's per-user settings and saves ([PROXY.md](PROXY.md)): B45, fixed in the port, and B46; and with
the port's clock and frame cap: B01, B26 and B46 fixed in the port; and with its mode list: B28 and
R04 fixed in the port.

Labels as everywhere in `docs/`: **CONFIRMED** = the code or the data says so; **HYPOTHESIS** = a
reading still to test. **CONFIRMED by running** = seen in a run: the four PS1 discs in an emulator
(hands-off captures, 2026-12-06) and the PC program on this PC (first runs, 2026-12-06). Where a
row does not say so, what a player would *see* is still HYPOTHESIS.

Columns: **PC** = `win_iso` `NC.EXE` (the pristine program); **USA**, **EUR**, **GER**, **JPN** =
the four PS1 discs; **N64** = the cartridge. Marks: **yes** = the version has the bug; no = it
avoids it; ? = not checked; – = the feature does not exist there. Germany's program is Europe's
with three censorship changes ([engine/versions.md](engine/versions.md) "Germany against
Europe"), so its code bugs are Europe's.

IDs stay fixed (B01, B02, …) so later phases can refer to them.

## 1. Program bugs (the game code)

| ID | Bug | PC | USA | EUR | GER | JPN | N64 | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| B01 | **The game clock runs 4 % fast.** The PC imitates the consoles' screen-refresh counter from the Windows tick counter in whole 16 ms steps (62.5 a second instead of 60), so it counts 1,250 time units a second instead of 1,200. Timed things run short (10 s items last 9.6 s) and anything that follows the clock runs fast. **Fixed in the port** (`game_clock`, 2026-12-11: 60.00 steps a second, CONFIRMED by running). | **yes** | no | no | no | no | ? | CONFIRMED in code; visible effect HYPOTHESIS | [engine/timing.md](engine/timing.md) |
| B02 | **"Play Blur" does nothing.** The cheat menu offers it, but its effect routine is empty. | **yes** | ? | ? | ? | ? | ? | CONFIRMED on the PC; no blur drawing found yet in the PS1 programs | [engine/cheats.md](engine/cheats.md) |
| B03 | **The GAT gun (item 8) does nothing**: no shot, no damage, not used up. Its animation has no throw or shot event. | **yes** | **yes** | **yes** | **yes** | **yes** | **yes** | CONFIRMED (code read on the PC; the animation checked on all six). **Completed in the port as an option** (`gat_gun`, `[game] gat_gun=1`, 2026-12-12: fires with the pistol's rules from its own count; CONFIRMED by running, run "gat 1"). No version defines the weapon, so this is the port's completion, not a restoration | [engine/items.md](engine/items.md) "GAT", [UNUSED_CONTENT.md](UNUSED_CONTENT.md) L13 |
| B04 | **Using an item takes one from its count even when the count is already 0** (`GT_PersoAct`). | **yes** | **yes** | **yes** | **yes** | no | ? | CONFIRMED in code; whether a player can reach it: HYPOTHESIS. **Fixed in the port** (`item_count`, 2026-12-12, Japan's test; normal use checked in a run) | [engine/versions.md](engine/versions.md) "Fixes only Japan has" |
| B05 | **Map screen: line pieces of different groups are joined** when they share an end point (`opt_menu_view_map_line`). | **yes** | **yes** | **yes** | **yes** | no | ? | CONFIRMED in code; on screen: a wall piece goes missing (seen in Spitalfield). **Fixed in the port** (`map_lines`, 2026-12-12, Japan's rule) | same |
| B06 | **Skipping the Activision logo also skips the intro**: whether the logo video played to its end decides whether the intro plays. | **yes** | ? | – | – | – | ? | CONFIRMED in code (PC); intended or not: open. **Decided 2026-12-12: kept as is** (the user; no patch) | [formats/videos.md](formats/videos.md) |
| B07 | **Holding V changes the game speed**: a leftover debug key makes the clock count one step per drawn frame instead of real time. No setting guards it. | **yes** | – | – | – | – | – | CONFIRMED in code; CONFIRMED by running (2026-12-12, V held in Chelsea: 40 steps a second instead of 60). **Fixed in the port** (`no_speed_key`, CONFIRMED by running: 60 with V held) | [engine/timing.md](engine/timing.md) |
| B08 | **Combo check reads a flag before setting it**: on one path of `GT_TestEnchainement` the "chain allowed" flag is whatever a register holds. | no | **yes** | no | no | no | ? | CONFIRMED in code; effect HYPOTHESIS (a combo chaining or not at random) | [engine/versions.md](engine/versions.md) "USA against Europe" |
| B25 | **"View Combos : Off" does not stay off**: every confirmed menu jump (Start Game, Load Game, Sound Management, Resume Game, …) switches the option back On (`game_pref+0x22` bit 0x200), so a new game always starts with it On, and with it the per-level combo hints and the pause screen's combo list. Only a player who turns the option off notices (its start value is On). | – | – | – | – | no | **yes** | CONFIRMED in code (the store at 0x8003C368 in the N64 menu routine 0x8003BEC8; Japan's menu code never sets the bit; a loaded game gets its saved setting back, [engine/menus.md](engine/menus.md)); to see in an emulator | [engine/menus.md](engine/menus.md) section 5, [engine/options.md](engine/options.md) 3.4 |
| B26 | **No frame cap on the PC.** The PS1 waits for two screen refreshes per frame (`VSync(2)`: at most 30 frames a second, 25 in Europe and Germany); the PC's `VSync` is empty, so the game draws as fast as the screen flip allows. Characters follow the clock, but 17 routines step once per frame without it (fades, traps, map animations, breaking scenery, weather, blood, particles, trails, collision tests), so they speed up with the frame rate: a screen fade lasts 1 s on a US PS1, 0.5 s at 60 frames a second. The camera reads its own clock but still eases once per frame, and its speed limit grows with the frame rate, so it also follows tighter and moves faster (90 % of a sudden gap closed in 0.6 s on a US PS1, 0.13 s at 144 frames a second; added 2026-12-05). **Fixed in the port** (`frame_cap`, 2026-12-11: 30.00 frames a second in the menu and in level 1, CONFIRMED by running; the title menu now stays 24.7 s before the intro instead of 1.7 s, and its fades take about 0.4 s instead of 0.05 s, [CAPTURES.md](CAPTURES.md) "The port against the unpatched PC and the PS1"; `[timing] fps`). | **yes** | no | no | no | no | ? | CONFIRMED in code (all four PS1 programs and the PC). **The speed-up CONFIRMED by running on the PC** (2026-12-06, dgVoodoo2 in a window): the title menu's 750-frame countdown ran out after 1.7 s instead of 25–30 s, so at least about 440 frames a second ([PC_RUNS.md](PC_RUNS.md) run 2). The other visible effects HYPOTHESIS; players report it (R01) | [engine/timing.md](engine/timing.md) "No frame cap on the PC"; [engine/camera.md](engine/camera.md) |
| B27 | **The d-pad of a PC game pad does nothing**: the joypad code reads the stick axes and the buttons, never the d-pad (POV hat) field, through DirectInput and through the older WINMM path alike. | **yes** | – | – | – | – | – | CONFIRMED in code; players report it (R06). **Fixed in the port** (`dpad`, 2026-12-12): the rule checked by `proxytest`; not tried with a real pad (HYPOTHESIS that it works). For XInput pads also read directly by `gamepad` (Phase 6) | [engine/pc-system.md](engine/pc-system.md) "Controls" |
| B28 | **A crash or forced quit changes the resolution**: at start the game saves the entry before the chosen resolution as a fallback and writes the real choice back only on a clean exit; before the first entry it wraps to the last, usually the largest. | **yes** | – | – | – | – | – | CONFIRMED in code (read in the x86 instructions); purpose HYPOTHESIS (a safety fallback after a crash); the drift CONFIRMED by running (640x480 → 512x384 → 320x240, then 1024x768 stored, after forced ends, 2026-12-11). **Fixed in the port** (`video_modes`: the saved mode kept; `[video] crash_fallback=1` steps down without wrapping) | [engine/pc-system.md](engine/pc-system.md) "Video modes" |
| B29 | **A game pad cannot open the pause menu on the PC**: none of the nine joypad actions gives Start; only the Escape key does (`build_menu_keyboard`). The joypad's Map button opens the map, which pauses, but not the pause menu. | **yes** | no | no | no | no | no | CONFIRMED in code. **Decided 2026-12-12: left out** (the user; no patch: Escape stays the only pause, and the pad Map button still pauses through the map). Phase 6: `[input] start_pauses=1` (off by default, keeping the decision) lets an XInput pad's Start pause | [engine/controls.md](engine/controls.md) 4.2, 4.3 |
| B30 | **Key names**: the key-name table calls Right Ctrl (Windows key 0xA3) "RIGHT ALT" and has no entry for the real Right Alt (0xA5). A key without a name cannot be chosen at all, so Right Alt, the function keys and the punctuation keys can never be assigned. | **yes** | – | – | – | – | – | CONFIRMED in code and data. **Fixed in the port** (`key_names`, 2026-12-12): F5 and Semicolon chosen in a run (CONFIRMED by running); Right Alt CONFIRMED in code only (the game reads it from DirectInput) | [engine/controls.md](engine/controls.md) 4.4 |
| B31 | **The N64 save does not check that it worked**: after writing the Controller Pak note it shows "Saving Ok..." without looking at the result, and it never checks for a free note slot (a Pak holds 16 notes; only the start-up check counts them). A full note table or a pulled-out Pak can lose the save without a word. The PS1 programs and the PC check the write and show an error screen. | no | no | no | no | no | **yes** | CONFIRMED in code; what a player sees HYPOTHESIS | [formats/saves.md](formats/saves.md) |
| B32 | **Showing a password costs any lives above 31**: a password holds at most 31 lives, and the encoder writes the lowered count back into the running game. | – | **yes** | **yes** | **yes** | – | **yes** | CONFIRMED by running the four programs' own encoders; whether a player reaches 32 lives: HYPOTHESIS | [formats/saves.md](formats/saves.md) |
| B33 | **One valid password is refused**: 6 4 2 3 5 0 3 5 (finished game, Nadia, 9 lives, weapon upgrade 3, Hard) is compared with a stored copy and rejected as wrong. The USA accepts it. | – | no | **yes** | **yes** | – | **yes** | CONFIRMED by running; a deliberate block: HYPOTHESIS; whether a player can be shown it: open | [formats/saves.md](formats/saves.md) |
| B35 | **Two of the PS1's four blend modes are drawn wrongly.** The PS1 mixes see-through polygons in four ways: half and half, add, subtract, add a quarter. The PC's Direct3D renderer draws **subtract as a 50 % mix** (Direct3D 5 cannot subtract) and **add-a-quarter as a full add** (as a quarter-strength blend on cards that cannot add). The N64 has no adding or subtracting mode at all. Which effects use these modes has not been traced. | **yes** | no | no | no | no | **yes** | CONFIRMED in code (PC) and as data (N64: no such render mode in the ROM); how the N64 draws them, and what a player sees: HYPOTHESIS | [engine/renderer.md](engine/renderer.md) 2.5, 3, 8, 8.1. **Correction 2026-12-18 (CONFIRMED in code):** the PC's subtract is not a 50 % mix but a black texture whose alpha is twice the texel's brightness (`D3D_LOCAL_TEXT::preprocess`), so shadows nearly vanish on light floors. **Fix in progress:** our Direct3D 11 drawer with `[render] blend=ps1` draws subtract and add-a-quarter the PS1's way; the title-screen shadows match a PS1 capture (CONFIRMED, run "r11 d"); on screen with `[render] output=backbuffer` (run "r11 f") |
| B36 | **The hit counter never forgets.** Hits that are not part of a combo are counted: the hero staggers on the 2nd, an enemy is knocked down on the 5th. The count should start again after 1,500 time units (1.25 s) without a hit, but the code saves the time of the hit and then compares the saved time with itself, so the test never passes and old hits keep counting (`GT_PersoTouchePersoPower`, PC 0x422B74–0x422B99). The PS1 and N64 compilers dropped the dead test, with the same result. | **yes** | **yes** | **yes** | **yes** | **yes** | **yes** | CONFIRMED in code; whether something else clears the counter, and what a player sees: HYPOTHESIS. **Fix available, off by default** (`hit_counter`, 2026-12-12: it changes fights compared with every release). **Decided 2026-12-12: stays off by default** (the user) | [engine/combat.md](engine/combat.md) 5 |
| B37 | **One combo of each hero hits nothing.** After the first or second blow, Cross (kick) leads to action 29, and two more combo steps chain on from it; but the table that turns actions into attack numbers lists action 28 twice and 29 never, so action 29 deals no damage to characters (objects still break). Attack 20, the number it was meant to get, is never produced, though its bytes are set (Ignatius 15, Nadia 5). | **yes** | **yes** | **yes** | **yes** | **yes** | **yes** | CONFIRMED in code and data (the same table in all six programs); what a player sees: HYPOTHESIS. **Fix available, off by default** (`combo_29`, 2026-12-12). **Decided 2026-12-12: stays off by default** (the user) | [engine/combat.md](engine/combat.md) 9 |
| B38 | **With the "Cut Body" cheat on, the final Boss's only cuttable part is refused.** The cheat stops part 1 from being cut (`GT_HeroCutBody`), but in MAP18 part 1 is the only part of the Boss that can be cut. Japan and the N64 skip the rule in MAP18. | **yes** | **yes** | **yes** | **yes** | no | no | CONFIRMED in code; HYPOTHESIS: with the cheat on, the Boss cannot be finished the normal way. **Fixed in the port** (`boss_cut`, 2026-12-12, Japan's test; the MAP18 case not played) | [engine/combat.md](engine/combat.md) 6 |
| B40 | **Losing the focus can end the game with a fatal error.** When the game loses the focus (`WM_ACTIVATEAPP`), its window procedure pauses it and marks the whole window for repainting. The repaint (`LSI_PaintEvent`, `repaint`) of an inactive game draws a stand-in picture, or fills the window with one colour, on the screen surface. If DirectDraw has taken that surface away, LibSys's restore routine (`LSI_RestoreBmap`) asks for it back and accepts one refusal, `DDERR_WRONGMODE` (it then rebuilds its surfaces); **any other refusal is fatal**. In a run under dgVoodoo2 the window was minimised during the intro film (what minimised it was not logged), DirectDraw answered `DDERR_NOEXCLUSIVEMODE`, and the game stopped: "DDRAW Error : Cannot restore primary", then it quit. The same start with the focus kept ran 90 s without it. HYPOTHESIS: on a PC of 1997 a full-screen game that lost the focus got "wrong mode" (the desktop's own display mode was back), which is handled; dgVoodoo2's emulated full screen answers "no exclusive mode", so Alt+Tab or any other window taking the focus ends the game there. | **yes** | – | – | – | – | – | the chain CONFIRMED in code (`WindowProc` 0x4595D0, `repaint` 0x459340, `LSI_RestoreBmap` 0x4622E0); CONFIRMED by running once (run 1 through Explorer, 2026-12-06; the message and its call chain read from the error box); which systems answer which refusal: HYPOTHESIS. **Fixed in the port** (`focus_restore`, 2026-12-12; [PROXY.md](PROXY.md)): CONFIRMED by running, minimised during a film and during 3D play, the game went on after the restore | [PC_RUNS.md](PC_RUNS.md) |
| B41 | **A registry value longer than the game expects is written past its buffer.** `LSYS_RegGetValue` (0x4570E0) reads a value in two calls of `RegQueryValueExA` that share the caller's size variable. The first call has no buffer and only asks for the size, so Windows writes the **stored** value's size into that variable; the second call then reads the value into the caller's buffer with that size, not with the buffer's own size. A stored value longer than the variable it is read into therefore overwrites what follows it in memory. The game writes its own values with the right sizes, so this needs a value written by something else: a hand edit, another release's setup program, a tool. Latent, not seen in a game. The port's per-user settings (Phase 3, step 5) can read with the buffer's own size. Update 2026-12-11: `LoadConfiguration` reads every value into one large stack buffer and then checks the size, so its reads only overflow with a value longer than that buffer; a wrong size makes it ignore the value instead (B45). | **yes** | – | – | – | – | – | CONFIRMED in code (the instructions at 0x457105–0x457135: one size pointer, `edi`, for both calls); the double read CONFIRMED by running (the proxy DLL's registry log, 2026-12-06); an overflow: CONFIRMED by running (2026-12-12: a 300-byte `HAL\Animations` value crashed the game at address $41414141). **Fixed in the port** (`registry_bounds`, 2026-12-12): the value is refused and the game keeps its default, CONFIRMED by running | [PROXY.md](PROXY.md) |
| B42 | **The PC's music volume is only on or off, and the music fades are lost.** The PS1 code fades the music in steps (`play_track_trap`, through `SetCDDAVolume`); the PC's stand-in for the PS1 sound library call (`SpuSetCommonAttr`, 0x452AD0) stores the two volume values where nothing reads them. The music volume itself (`BN_SetCDVolume`) only stops the music below 0x20 of 0x80 and starts it again above, so the Options menu offers Music On / Off only. `LSYS_SetCDVolume`, which could set a CD volume, is never called. | **yes** | no | no | no | no | ? | CONFIRMED in code (PC); the PS1's fades CONFIRMED by a capture (PS1 Europe fades the title song out before a demo); **fades fixed in the port** (`music_fades`, 2026-12-12, CONFIRMED by running: fade-in at the title, fade-out before the demo); the music volume slider: **fixed in the port** (`music_volume`, 2026-12-12: a slider in Options and the pause options, saved and read back, CONFIRMED by running) | [engine/cd-music.md](engine/cd-music.md) 4 |
| B43 | **Resuming the music starts the track again from its beginning**, and the game pauses and resumes its music whenever its window loses and gets back the focus, as well as with the pause menu. So every switch to another program and back starts the level's music over. `LS_ResumeCD` plays the kept track again instead of resuming. | **yes** | ? | ? | ? | ? | ? | CONFIRMED in code; CONFIRMED by running (run "music resume 5": paused at 0:22.7, started again at 0:00); whether the PS1 goes on where it paused: not compared. **Fixed in the port** (`music_resume`, 2026-12-12): CONFIRMED by running and in the sound recording | [engine/cd-music.md](engine/cd-music.md) 4 |
| B44 | **A stinger that is paused loops for ever.** A track meant to play once (the level-end stingers, tracks 11–25) is kept with a play count of 0 after it starts, and resuming it (B43) plays it again with that count, which means "for ever". So pausing, or switching away and back, while a stinger plays makes it repeat until the next track. | **yes** | ? | ? | ? | ? | ? | CONFIRMED in code; not yet seen in a run. **Fixed in the port** (`music_resume`, 2026-12-12: a once-only track is resumed once, or stays silent if it had ended): CONFIRMED in code only | [engine/cd-music.md](engine/cd-music.md) 4 |
| B45 | **Saved volumes, gamma and controls can be ignored at the next start.** The game stores its six binary settings (`Gamma`, `CD`, `Effect`, `Selection`, `Joystick`, `Keyboard`) as `REG_MULTI_SZ` text through Windows' ANSI functions. Windows converts such text to Unicode on the way in and back on the way out, and whether it adds a closing zero is not fixed: the same bytes may read back one byte longer. `LoadConfiguration` (0x449430) uses a value only if it reads back at exactly the size it wants (1, 1, 1, 4, 72, 72) and otherwise keeps the default without a word. Seen: `Sound\CD` and `Sound\Effect` read back as 2 bytes, so the saved volumes were dropped, while `Gamma`, stored the same way, read back as 1 byte. The port's `settings_per_user` stores those values as `REG_BINARY`, which Windows gives back byte for byte (the game never checks the type). HYPOTHESIS: players of the original met it as settings that sometimes do not stick | **yes** | – | – | – | – | – | CONFIRMED by running (run "settings 1", 2026-12-11) and with proxytest (the same 72 bytes stored once as 144, once as 146 bytes); the size checks CONFIRMED in code; fixed in the port (`settings_per_user`) | [PROXY.md](PROXY.md) |
| B46 | **Menu key presses can be lost at a high frame rate.** With no frame cap (B26) the title menu acted on only about half of the arrow presses, at random; with dgVoodoo2 limiting the game to 60 frames a second, every press worked at once. The keys are polled once per drawn frame (0x45EE80, from the message loop). HYPOTHESIS for the cause: the menu acts on a frame's new presses only on frames that get a clock step, and above 62.5 frames a second most frames get none. Should go with the frame cap (plan step 5) **Fixed in the port** by `frame_cap` (2026-12-11: 10 of 10 presses, CONFIRMED by running). | **yes** | – | – | – | – | – | CONFIRMED by running with presses made by `run_game.py` (runs "saves 1" to "saves 8", 2026-12-11; 8 of 8 with the limit); with a real keyboard and the cause: HYPOTHESIS | [PROXY.md](PROXY.md) |
| B47 | **Every resolution above 640 x 480 is shown at 640 x 480 under dgVoodoo2.** `LS_Main` always sets 640 x 480 first (0x4498C4); the saved mode follows when Direct3D opens. dgVoodoo2 keeps its output at the first mode: in a window the picture is squeezed into the window's top-left 640 x 480, in full screen the display stays at 640 x 480. A wrapper behaviour the 1997 program meets, not a fault of its own on 1997 drivers (HYPOTHESIS). **Fixed in the port** by `video_modes` (the first mode is the saved one, and DirectDraw is started again when the resolution changes during a run; 2026-12-13) | **yes** | – | – | – | – | – | CONFIRMED by running (runs "ws 3"-"ws 5", "ws 9" screen grab; fixed: "ws 11"-"ws 16", "res 5", "res 6") | [engine/widescreen.md](engine/widescreen.md) |
| B48 | **The window cannot be closed while a movie plays.** The movie loop (`DcompressAnim`) ends on a key or joystick button; a close request (Alt+F4, the window's X) was not answered while the intro played (that the loop never looks at it is a HYPOTHESIS). | **yes** | – | – | – | – | – | CONFIRMED by test (runs "sub 1"–"sub 6", 2026-12-13: closing during the intro was not answered within 15 s, with or without subtitles). Not fixed yet | [formats/videos.md](formats/videos.md) |
| B49 | **The Reduce cheat crashes the game when a level loads, on Windows NT and later.** With `CHICO` (game flag 0x20000) on, `load_ffcd_file`'s Reduce code looks up each character type in the 40-slot character table (0x8EA670) and reads `[slot + 0x388]` of every slot, empty ones (0) included, so it reads address 0x388. Windows 95/98 left that low memory readable (the DOS area: a meaningless byte, then on); NT-based Windows protect it: "Exception (C0000005) at address $42059F". Also reported by another modder's players on Windows 11. | **yes** | – | – | – | – | – | CONFIRMED by test (runs "reduce b" and "reduce c", 2026-12-22: the crash at a new game's first level without the fix, the level played with it); that Windows 95/98 did not crash is a HYPOTHESIS (not run). **Fixed in the port**: patch `reduce_slots` ([PROXY.md](PROXY.md)) | [engine/cheats.md](engine/cheats.md), [engine/sound.md](engine/sound.md) |

### The USA program: bugs the main line fixed

The PS1 USA program is an older snapshot of the code (HYPOTHESIS, strongly supported). Europe,
Germany, Japan and the PC share fixes it lacks. The clear bug fixes are listed here; the tuning
differences (reach, margins, push distance, speeds) are not bugs and are in
[FEATURE_MATRIX.md](FEATURE_MATRIX.md). In every row: PC, EUR, GER, JPN = no (CONFIRMED in code;
the PC checked where [versions.md](engine/versions.md) marks it), N64 = ?.

| ID | Bug (USA only) | Main line instead | Status |
|---|---|---|---|
| B09 | a character can be moved onto a floor where it would be inside geometry (`FloorPerso3D`) | keeps the old floor and re-reads the sector's upper floor | CONFIRMED in code; effect HYPOTHESIS |
| B10 | thrown vials make the upper-floor and ceiling test and ignore its result (`set_anm_obj_fiol`, `set_anm_obj_fiol_fl`) | vials land on upper floors and bounce off ceilings | CONFIRMED in code; effect HYPOTHESIS (vials falling through upper floors) |
| B11 | body parts keep their "under water" state after leaving the water (`set_perso_water`, `set_tree_water`) | the bit is cleared; cut-off parts handled | CONFIRMED in code |
| B12 | animation event 231 does nothing, so the "no collision" state that event 230 sets is not cleared by it (`GT_GenObjectMessages`) | event 231 clears it | CONFIRMED in code; both events occur in the animations ([formats/events.md](formats/events.md)) |
| B13 | characters that should never burn (flag 0x40000000 at +0x2C8) are marked burned, without the burning animation (`GT_SetPeopleBurned`) | they never burn | CONFIRMED in code |
| B14 | fewer character states are kept out of the death animation (`GT_PlayPeopleExplo`) | more states excluded | CONFIRMED in code; effect HYPOTHESIS |
| B15 | a character starting an animation stays in its sector list (`GT_InitPersoAnim`) | it is removed | CONFIRMED in code; effect HYPOTHESIS |
| B16 | a pulled-out controller pauses the game at once (`GetControllers`) | after 5 frames, and not in cut-scenes or menus | CONFIRMED in code |
| B17 | the self-running demo's recording stops at its end marker, and only then does the screen fade: `GT_PlayDemo_End` (0x80062CC8) has no look-ahead, and the 30-frame fade comes from `get_pad` (0x80042E28) once the end is reached. (Corrected 2026-12-06: this row used to say the demo "stops dead", which suggested no fade.) | the fade starts up to 10 steps before the marker, so the recording keeps steering the hero under it | CONFIRMED in code; that both versions fade on screen CONFIRMED by running (`ps1_usa_handsoff_01`, `ps1_eur_handsoff_01`) |
| B18 | leaving the MAP20 room returns to level 0 (`main`) | returns to the level chosen before | CONFIRMED in code |
| B19 | with "Play Monster" on, a level without a monster set loads Ignatius's set and resets the hero choice (`build_filename_cd`) | loads the chosen hero's set | CONFIRMED in code |
| B34 | a finished-game password leaves the level counter at 20, one past the last level, and opens the main menu (password checker); what Start Game then does is not checked (PC and Japan have no passwords) | level 19 and the cheat menu with the level chooser and the hero choice; the N64 the same (CONFIRMED by running) | CONFIRMED by running; effect HYPOTHESIS |

## 2. Data bugs (level files, sounds)

| ID | Bug | PC | USA | EUR | GER | JPN | N64 | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| B20 | **Three sounds are silent**: the banks ask for `caisse` (crate, MAP8), `poulie` (pulley, MAP8) and `tono` (barrel, MAP3, MAP5, MAP13), but the PC stores these recordings as `CAIS1_09.WAV`, `POUL1_09.WAV` and `TONO1_06.WAV`; a missing file loads nothing, without an error. | **yes** | no | no | no | no | no | CONFIRMED in the data and the code; not heard yet. **Fixed in the port** (`sound_names`, 2026-12-12): `tono` loaded from `TONO1_06.WAV` in India Docks (CONFIRMED by running); `caisse`/`poulie` CONFIRMED in code only | [formats/sound-banks.md](formats/sound-banks.md), [formats/n64-sound.md](formats/n64-sound.md) |
| B21 | **14 sectors open to the hero that Japan closes** (sector flag 0x800: MAP0 6 sectors, MAP3 6, MAP9 2). HYPOTHESIS: places where the hero could slip out of the intended area or get stuck. | **yes** | **yes** | **yes** | **yes** | no | no | the flag change CONFIRMED on the data; what it fixes: HYPOTHESIS. **Fixed in the port** (`japan_walls`, 2026-12-12: the PC has the same 14 sectors, CONFIRMED as data; set at level start, CONFIRMED by running in Chelsea) | [formats/regional-levels.md](formats/regional-levels.md) |
| B22 | **A MAP2 area that Japan rebuilt** (5 sectors replaced by 3, 45 with other geometry, walls and lighting; several lose the wet-floor bit). HYPOTHESIS: a fix of a water area. | **yes** | ? | **yes** | **yes** | no | no | the change CONFIRMED on the data; what it fixes: HYPOTHESIS | same |
| B23 | **Missing sector data**: in 7 levels (MAP2, 3, 9, 13, 16, 19, 21) the file ends where the last sector's floor and ceiling data should begin; in play that sector reads whatever follows in memory. | no | no | no | no | no | **yes** | CONFIRMED on the data; HYPOTHESIS: an off-by-one in Kalisto's converter; effect open | [formats/n64.md](formats/n64.md) |
| B24 | **Dead references** (harmless): Crowley's animation `P06COU33` sets off object ID 237, which MAP11 and MAP14 do not have; one MAP2 object names script 228, which does not exist; MAP18's boss block names two objects its routine never reads. Nothing happens in each case. | **yes** | ? | **yes** | **yes** | ? | ? | CONFIRMED on the PC data (= Europe's) | [UNUSED_CONTENT.md](UNUSED_CONTENT.md) L11 |
| B39 | **A small-letter typo in a Japanese briefing**: the Marylebone briefing shown before an attract demo labels the level "level 14"; the other five demo briefings read "Level" with a capital. The label is not stored as text, so it is probably part of the briefing picture (HYPOTHESIS); the briefings of the other levels were not seen. | no | no | no | no | **yes** | ? | CONFIRMED by running (`ps1_jpn_handsoff_01`) | [CAPTURES.md](CAPTURES.md) |

## 3. Limits to review (not clearly bugs)

| What | Versions | Status |
|---|---|---|
| Below about 21 frames a second the PC throws the extra time away (at most 3 clock steps per frame), so the game slows down instead of skipping | PC | CONFIRMED in code ([engine/timing.md](engine/timing.md)) |
| The Windows tick counter moves in steps of about 15.6 ms, so the PC's clock steps arrive unevenly from frame to frame (the average holds): possible uneven motion. Above 62.5 frames a second most frames get no step at all (B26). Players report "choppy" movement (R02) | PC | HYPOTHESIS |
| The PC's resolution list keeps only 16-bit, 4:3 modes, at most 16 of them: no wide screens, no 32-bit colour | PC | CONFIRMED in code ([engine/pc-system.md](engine/pc-system.md)) |
| Japan's Hard item lock lets items 4 and 12 (freeze, ATO) be used at weapon level 0 but not at level 1: looks like a slip | JPN | CONFIRMED as code; a slip or intended: HYPOTHESIS ([engine/versions.md](engine/versions.md)) |
| On Easy the PC never shows the help box for the first two pickups: `GT_AddHeroBoardItem` lost the call the PS1 programs make. The box shows PS1 button pictures, so the removal may be deliberate | PC | CONFIRMED as code; deliberate: HYPOTHESIS ([engine/menus.md](engine/menus.md) section 6) |
| The PC keeps its password, calibration and screen-position screens but no menu leads to them (the password screens open only in the hidden MAP20 test room) | PC | CONFIRMED as code ([engine/menus.md](engine/menus.md) section 7) |
| The USA's hero code skips the pad-type test, so turning while blocking is always half speed on a digital pad (and with Circle + the d-pad of an analog pad); the main line turns a digital pad at full speed. The main line's fix or a change of design | USA | CONFIRMED in code; intended or not: HYPOTHESIS ([engine/controls.md](engine/controls.md) section 3) |
| A full diagonal push of the PS1 analog stick probably gives about 71 % on each axis, below the 85–92 % full-push limits, so on a diagonal the hero walks and turns slowly instead of running. The N64 stretches its stick's range to a square, so its diagonals run | USA, EUR, GER, JPN | limits CONFIRMED in code; the stick's real range HYPOTHESIS ([engine/controls.md](engine/controls.md) section 2) |
| Without the registry value `HAL\ZBuffer` the PC's Direct3D renderer draws in the PS1's ordering-table order, far to near, so the PS1's sorting errors come along; the setup file gives `ZBuffer=0` to every Direct3D card it lists. The depth buffer the value switches on should fix them (untested) | PC (and the PS1 by design) | CONFIRMED in code ([engine/renderer.md](engine/renderer.md) 2.4) |
| The PC's movement is fixed to the arrow keys and joystick 1: the set-up menu offers only the nine actions (no WASD) | PC | CONFIRMED in code ([engine/controls.md](engine/controls.md) 4.2) |
| **The PC shows no attract demos.** Left alone, the PS1's title menu plays its gameplay demos in turn (six; four in the USA), one every 750 menu frames (30 s in Europe), and replays the intro only after the last. The PC's menu replays the intro every time; its demo player and the same six-level table are still in the program but run only if the menu's own level fails to load. The PC's countdown also counts uncapped frames (B26). The removal was deliberate: the recordings were also cut out of the PC level files (CONFIRMED as data, [formats/level-data.md](formats/level-data.md)); why: HYPOTHESIS | PC | CONFIRMED in code (PC 0x427829, PS1 Europe 0x8006F1F8); **CONFIRMED by running** on all four PS1 discs ([CAPTURES.md](CAPTURES.md)) and on the PC (2026-12-06: after 1.7 s on the menu the intro film started again, from its Kalisto logo; [PC_RUNS.md](PC_RUNS.md) run 2). Code: [engine/game-flags.md](engine/game-flags.md), "When the attract demo starts". **Restored in the port** (`attract_demos`, 2026-12-11, with PS1 Europe's recordings: the same course of play as Europe's demo 1, CONFIRMED by running; the replay drifts out of step: four causes found and handled during demos (attack reaches, Europe's clock rate, the camera's real-time clock, the recording's first entry), the replay repeatable and its clock in step with Europe's at every frame; demos 1–3 play to their end, 6 nearly; the rest drift because effects draw from the enemies' random table and follow what the renderer shows, kept as it is by the user's decision (2026-12-12); [PROXY.md](PROXY.md)) |
| **The PC ignores a request to close its window while a film plays** (`WM_CLOSE`: the close button, Alt+F4): twice it went on playing for 15 s until it was ended by force. The window procedure only sets the quit flag; HYPOTHESIS: the film player's loop does not look at it. In the original's full screen there was no close button, so it mattered less; in a window it does. In a level the same request quits within 0.6 s (run "music 2") | PC | CONFIRMED by running (runs 1b, 2, "no CD 1" and "music 1", 2026-12-06, [PC_RUNS.md](PC_RUNS.md)); the cause HYPOTHESIS |
| **The PC's normal quit skips LibSys's own shut-down.** `BERLIN_ShutDown` stops the CD music, saves the settings, releases the joysticks and ends the program; `LS_ShutDown`, which would close the CD device and shut the sound, graphics and keyboard systems and the memory manager, runs only when the start fails. Windows cleans all of it up when the program ends, so nothing is lost | PC | CONFIRMED in code and by running (run "music 2": `stop cdaudio`, the settings, exit code 0, no `close cdaudio`; [engine/cd-music.md](engine/cd-music.md) 1) |
| **Each loop of the PC's level music had about 6 s of silence.** The game loops a track by playing it from its start to the next track's start again; on the PC CD about 6 s of digital silence (452 sectors) lies between the songs. Whether it sat at a loop's end or its start is not known (the image's track table was rebuilt in 2011 and is wrong). The port's music files hold the songs alone, so its loops follow on almost at once | PC | the silence CONFIRMED as data (measured in the image); its place in each loop HYPOTHESIS ([engine/cd-music.md](engine/cd-music.md) 4, 5) |

Differences that are deliberate or a matter of taste (the PC game-over video without the white
flash, the PC's paler videos, Germany's black blood, the USA's slower MAP11 barriers) are in
[FEATURE_MATRIX.md](FEATURE_MATRIX.md), not here.

## 4. Defects of our copies, not of the game

| Copy | Defect | Status |
|---|---|---|
| `win_iso` | the CD audio was ripped with jitter (alignment wanders by −5…+4 samples) and the cue points are about 1.84 s late from track 3 on. The music is the PS1 USA master, so the PS1 discs are the clean source | CONFIRMED ([INVENTORY.md](INVENTORY.md) §4.6) |

## 5. On modern systems (Phase 3 work, not game bugs)

What the PC program does, CONFIRMED from its code and files ([engine/pc-system.md](engine/pc-system.md));
whether each fails on Windows 10/11 or under Wine is HYPOTHESIS unless the bullet says it was
seen in a run ([PC_RUNS.md](PC_RUNS.md), from 2026-12-06). Players' reports of these problems are
in section 7.

* music through **MCI CD audio** (needs the audio CD in a drive, or a replacement) (R07). **Fixed
  in the port** by our DLL's `[music]`: it answers the game's CD-audio commands itself and plays
  the tracks from WAV files, copied from the user's PS1 USA disc (CONFIRMED by running and in
  sound recordings, 2026-12-06; [PROXY.md](PROXY.md), sections 3 and 5);
* **the game CD must be in a drive** at every start (the program looks for its level files on CD
  drives 1–5), and the videos are always read from the CD. Windows 10's own mount of the CD's data
  track (an `.iso`, no audio tracks) passes the check, and the films play from it (CONFIRMED by
  running, 2026-12-06). **Fixed in the port** by our DLL's `no_cd` patch: no CD check, and the
  films come from the game folder (CONFIRMED by running, 2026-12-06; [PROXY.md](PROXY.md),
  section 3). The CD music is a separate fix (R07, above);
* renderers: **Direct3D** (DirectX 5), PowerVR **SGL** and **software**. The 3dfx **Glide**
  renderer is in the program but never called (correction of the first version of this list).
  The automatic choice prefers PowerVR whenever an `SGL.DLL` loads; `-D3D` keeps it out (R03).
  Videos switch the screen to 640 × 480. Under dgVoodoo2 in a window, the **software renderer
  shrinks the window to 320 × 240 during the films** and shows only the top-left quarter of the
  picture; with Direct3D (`HAL\EnableHAL` = 1) the window stays 640 × 480 with the whole picture
  (CONFIRMED by running, 2026-12-06; why: HYPOTHESIS, the film player's 320 × 240 picture);
* **hardware 3D needs registry values that the game never writes**: Direct3D and PowerVR are
  listed only when `HAL\EnableHAL` is set under the game's key, so an install that lacks it draws
  in software (HYPOTHESIS: the setup program `NCSETUP.EXE` writes it; [engine/renderer.md](engine/renderer.md) 2.1).
  **Fixed in the port** (`direct3d_default`, 2026-12-11: Direct3D offered without the value,
  CONFIRMED by running);
* it needs a **640 × 480, 16-bit** display mode to start, and offers only 16-bit 4:3 modes
  (section 3);
* **video memory read as a signed 32-bit number**: a card reporting 2 GB or more counts as
  negative, and then no resolution passes the memory test (R04). A latent bug that only modern
  hardware can trigger;
* no frame cap (B26): the frame rate is the monitor's refresh rate, or unlimited;
* **saves in the install folder**, **settings under `HKLM\SOFTWARE`** (the installer's key
  `HKLM\SOFTWARE\Activision\Nightmare Creatures`): both need administrator rights on Windows
  Vista and later, or Windows redirects the writes (R05). **Seen on Windows 10** (CONFIRMED by
  running, 2026-12-06): started normally, without administrator rights, the game creates its key
  in the per-user copy that UAC's registry virtualisation keeps
  (`HKCU\Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node\...`) and runs. Where that
  redirection is off, its very first settings read stops it with a fatal "Error : Registery isn't
  opened...". Saves: not tried yet;
* **losing the focus can end the game** (B40): the repaint that follows gets a refusal from
  DirectDraw that LibSys does not handle (CONFIRMED in code, and by running once under
  dgVoodoo2);
* the game clock taken from `GetTickCount` (B01 and section 3).

## 6. Still to check (this list will grow)

* **The N64 program**: the bugs marked "?" in its column have not been looked for there (its
  controls, saves, renderer and combat code have been read).
* "Play Blur" on the PS1 and the N64 (B02).
* The N64 "View Combos" option in an emulator (B25): does Off really come back On?
* Saves and passwords: what Start Game does after the USA's finished-game password (B34); whether
  any version shows the refused password (B33); the N64's "Saving Ok..." with a full or removed
  Pak, in an emulator (B31).
* **Players' reports** (section 7): collected 2026-12-05. Still open: R08–R11, and the official
  patch 1.2, which needs the user's own copy.
* The controls in the running games: the stick limits, running on a diagonal with a real
  DualShock, an Xbox pad's triggers and buttons on the PC (Phase 3).
* Every "effect" above in the running games (reference captures, start of Phase 3).

## 7. Reported by players

Collected 2026-12-05 from community pages, summarised in our own words. A report stays
**reported** (HYPOTHESIS) until it is reproduced; where the code explains it, the row says so and
points to the bug's own ID. Sources:

* [retrorenew.net PC guide](https://retrorenew.net/survival-horror/nightmare-creatures/) and its
  comments (formerly on play-old-pc-games.com);
* [shoober420's install guide](https://github.com/shoober420/game-install-guides/blob/main/NightmareCreatures.txt)
  (GitHub);
* speedrun.com: the [game page](https://www.speedrun.com/nmc) (news and resources), the forum
  threads [yd5iq](https://www.speedrun.com/nmc/forums/yd5iq) and
  [iycpd](https://www.speedrun.com/nmc/forums/iycpd);
* a user comment on the MyAbandonware page, seen as a search-result excerpt only.

PCGamingWiki and The Cutting Room Floor could not be read: both answered our automated reads with
bot checks or refusals, which we do not get around. The user can open them in a normal browser.

| ID | Report (in our words) | Source | Versions | What our evidence says | Status |
|---|---|---|---|---|---|
| R01 | The game **runs too fast** on a fast PC; a 30-frame limit fixes it (the community's PC patch caps at 30 for the same reason) | retrorenew comments, shoober420, speedrun.com news | PC | The cause is **B26**: the PC has no frame cap, and 17 routines step once per frame | cause CONFIRMED in code; the visible speed-up HYPOTHESIS until measured |
| R02 | **Movement looks choppy**: with the 1.2 patch, and still with a frame limiter | shoober420 | PC 1.2 | In 1.0 the clock's whole 16 ms steps arrive unevenly, and above 62.5 frames a second most frames get none (section 3). The 1.2 program is not in our copies | HYPOTHESIS |
| R03 | The game **starts in PowerVR mode** and fails unless it is launched with `-D3D` | retrorenew, shoober420 (both with `NC_V12.EXE`) | PC 1.2 | In 1.0 PowerVR is offered only when an `SGL.DLL` loads, and is then preferred automatically; `-D3D` keeps it out of the list. So 1.0 picks PowerVR only on a system that has an `SGL.DLL`. HYPOTHESIS: 1.2 changed the PowerVR test | 1.0 behaviour CONFIRMED in code; the 1.2 report not checkable |
| R04 | The **resolution option is broken**; the game stays at 640 × 480 | retrorenew | PC | The list keeps only 16-bit 4:3 modes, at most 16, and only with more than 1 MB of video memory to spare; the memory figure is signed, so 2 GB or more rejects every mode (section 5). See also B28. Port (2026-12-11): with 2 GB reported the saved resolution is ignored and the game opens at 1024 × 768 (CONFIRMED by running); `video_modes` reads the memory unsigned and fixes it. Under dgVoodoo2 (258 MB) the option works: five modes, 320 × 240 to 1024 × 768 | mechanism and the memory case CONFIRMED (code and running); which one players hit: HYPOTHESIS |
| R05 | **Saves and settings fail** without administrator rights | retrorenew | PC | Saves go into the install folder, settings into `HKLM\SOFTWARE` (section 5). On Windows 10, started normally without administrator rights, the settings go to UAC's per-user copy and the game runs; only where that redirection is off does the first settings read fail, fatally (section 5; [PC_RUNS.md](PC_RUNS.md)) | CONFIRMED in code; settings on Windows 10 CONFIRMED by running (2026-12-06); saves HYPOTHESIS |
| R06 | Xbox 360 pad: **both triggers act as one control**, and the **d-pad cannot be used** | retrorenew | PC | d-pad: **B27** (never read). Triggers: the game reads one Z-axis direction ("Axe3") and counts it as held when Z is at most 43.75 % of its range or at its very top. DirectInput shows an Xbox pad's two triggers as that one Z axis, resting in the middle, so either trigger fires the same binding and two trigger actions are impossible ([engine/controls.md](engine/controls.md) 4.6) | d-pad and the Z rule CONFIRMED in code; the Windows side HYPOTHESIS. **Fixed for XInput pads** by `gamepad` (Phase 6): the triggers are buttons 11 and 12 (CONFIRMED with the stand-in pad, not a real one) |
| R07 | **No music** | retrorenew comments, MyAbandonware comment (a CD-audio replacement helps on Windows 11) | PC | The music is CD audio played through MCI: without the audio CD in a drive there is none (section 5). **Fixed in the port**: our DLL plays the CD music from files | cause CONFIRMED in code and by running (run "no CD 1": no music); the port's fix CONFIRMED by running (runs "music 1" and "music 2", 2026-12-06) |
| R08 | The installer's **shortcut is broken** (a path without quotes) | retrorenew | PC installer | Not checked: we do not unpack the installer's engine, and the port will not use the installer | reported |
| R09 | **Out-of-bounds clips** (through walls) work on the PS1, less reliably on the N64; the community's PC patch makes the PC clip like the PS1 | speedrun.com yd5iq, news | PS1, N64, PC | Not traced. Possible links: B21 (14 sectors Japan closes), B09 (the USA floor test), B26 (collision tests step per frame, and the PC patch also caps at 30). Speedrunners rely on these clips, so a fix should be optional | reported; the links HYPOTHESIS |
| R10 | **Platforming feels easier on the N64**; fewer loads; some fights behave a little differently | speedrun.com iycpd, yd5iq | N64 | The N64 reshaped 73 sectors (CONFIRMED on the data, [formats/n64.md](formats/n64.md)); whether that changes jumps: HYPOTHESIS. A difference rather than a bug | reported |
| R11 | The **final boss shows no life bar** on the PS1 (played on a PS2) but does on the N64 | speedrun.com yd5iq (one runner, second-hand: they had barely seen the N64 version) | PS1, N64 | Not checked: the life-bar routines (`set_board_live_*`) have not been compared between versions | reported |

Not listed: emulator problems (a freeze in fights under one N64 emulator), a 1997 review whose
author got past a jump by exploiting a bug without saying where, and a comment that the hero does
not move (no details).

**The official patch 1.2** (`NC_V12.EXE`, replaces `NC.EXE`). retrorenew says it improves
compatibility with some video cards; shoober420 says it stops the game running too fast but
makes movement choppy, and advises against it. Our CD's program is **1.0** (the setup data says
`Version=1.0`; `NC.EXE` built 1997-12-04, CONFIRMED). We have not looked for or downloaded 1.2: it
is a game program, and comparing it needs the user's own copy. HYPOTHESIS from the two reports:
1.2 ties the frame rate to the 16 ms clock step. Whether 1.2 is the better base is a question for
`docs/BASE_ENGINE.md`.

**The community's PC patch** (posted on speedrun.com in November 2026, required for PC speedruns;
**not downloaded**). Its page lists a 30-frame cap for stability, out-of-bounds clips like the
PS1's, an in-game timer with milliseconds, a quick level restart and boss times on the
end screen. Useful as a list of what speedrunners need (Phase 6), and as independent support for
B26.

## Count (2026-12-11, after B46)

| | PC | USA | EUR | GER | JPN | N64 |
|---|---:|---:|---:|---:|---:|---:|
| Bugs marked **yes** | 27 | 21 | 11 | 11 | 4 | 9 |

The N64 count is low because most of its code has not been checked (the controls, saves,
renderer and combat code have), not because it is cleaner. The
players' reports (section 7) are not counted: those explained by the code are counted under their
B number.
