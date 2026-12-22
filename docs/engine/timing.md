# The game clock

Found 2026-12-04 in the PC `NC.EXE` (developer names) and the PS1 `PSX2.EXE` of Europe, Germany,
USA and Japan (machine code). CONFIRMED = read in the code of every program named; the seconds
rest on the PlayStation's video rates (50 Hz PAL, 60 Hz NTSC), so they are HYPOTHESIS until timed
in an emulator.

## How it counts (CONFIRMED)

* A **vertical-sync callback** (`cbvsync` on the PC; an unnamed routine on the PS1) adds one to
  two counters, `callscount` and `myCurrentVBL`. The game installs it with `VSyncCallback`.
* `GetMyCurrentTime` copies `callscount` into `calls` (or, in its other modes, keeps a delta
  `deltacalls` for pauses) and sets **`myCurrentTime` = `calls` × a constant**. Item timers,
  sound loops and so on compare `myCurrentTime` with a time stamp.
* Movement uses the count too, at least in places: `GT_AnimPersoAction` turns a character by
  (counts since the last update) × speed. HYPOTHESIS: the game's speed follows the clock rather
  than the frame rate everywhere (not checked routine by routine).

| Program | Callback rate | × per count | Units per second |
|---|---|---|---|
| PS1 Europe, Germany | 50 Hz (the program sets video mode 1, PAL) | 24 | **1,200** |
| PS1 USA, Japan | 60 Hz (no video mode set: NTSC) | 20 | **1,200** |
| PC | one count per whole 16 ms of `GetTickCount` (62.5 a second) | 20 | **1,250** |

So the designers' unit is **1/1,200 of a second** on every console version (the PAL programs
multiply by 24 instead of 20 to make up for 50 Hz). Item durations: 12,000 = 10 s, 18,000 = 15 s,
24,000 = 20 s ([items.md](items.md)).

Where the PS1 routine is: Europe callback 0x80062938 (counters `$gp`+0x178 / +0x170,
`GetMyCurrentTime` right after it, result at `$gp`+0x16C); Germany 0x80062940; USA 0x800615B0;
Japan 0x8006339C. They were found from the `VSyncCallback` calls; the multiply is written as
shifts and adds (Europe: ×3 then ×8; USA / Japan: ×5 then ×4).

## The PC's imitation of vsync (CONFIRMED in the code)

The PC has no vsync interrupt. `VSyncCallback` only stores the routine (`EMUL_CallBack`) and a
starting time. Once per drawn frame `DrawSync` reads the Windows millisecond counter
(`LS_ReadTimer` = `GetTickCount`), works out how many whole 16 ms steps have passed (the rest is
kept for the next frame) and calls the routine that many times, **at most 3 per frame**.

Consequences (HYPOTHESIS until measured):

* The PC clock runs **4 % fast** against the consoles (16 ms instead of 16.67 ms per count):
  10 s items last 9.6 s, 15 s items 14.4 s, 20 s items 19.2 s.
* Below about 21 frames per second (more than 48 ms per frame) the extra time is thrown away, so
  the whole game slows down instead of skipping.
* `GetTickCount` usually ticks in steps of about 15.6 ms, so the counts arrive unevenly frame to
  frame (the average holds).

## No frame cap on the PC (found 2026-12-05)

Checked because players report that the PC game "runs too fast" on fast computers
([BUG_LIST.md](../BUG_LIST.md) B26, R01).

* **The PS1 caps the frame rate (CONFIRMED in code).** All four `PSX2.EXE` programs (Europe,
  Germany, USA, Japan) end each pass of the main loop with `DrawSync(0)` and then **`VSync(2)`**,
  Sony's "wait until two screen refreshes have passed since the last call". The PS1 game
  therefore draws **at most 30 frames a second** in the USA and Japan (60 Hz) **and 25** in Europe
  and Germany (50 Hz). The meaning of `VSync(2)` is Sony's library behaviour, not timed here.
* **The PC does not (CONFIRMED in code).** Its `game_main_loop` is the same loop (same routines in
  the same order, same pause branch), but the PC's `VSync` is an empty routine that returns at
  once, and `DrawSync` hands out clock steps without waiting. The only limit left is the screen
  flip: `LSYS_FlipBmap` asks DirectDraw to flip with no flags and retries while the previous flip
  is still pending, so the game draws at most one frame per monitor refresh when the driver
  syncs flips to the refresh (60–85 Hz on 1997 monitors). On a modern system that is 60, 144 or
  more frames a second, or no limit at all, depending on the driver or wrapper (HYPOTHESIS until
  Phase 3).
* **Every routine runs once per drawn frame (CONFIRMED in code).** The loop has no fixed-step
  catch-up: one pass, one frame.
* **What follows the clock (CONFIRMED: they read `calls`, `myCurrentTime` or `myCurrentVBL`).**
  Character animation and movement (`GT_AnimPerso`, `GT_MoveAnimPerso`, `GT_AnimPersoAction`
  and their helpers), the camera (`set_camera_mat`), the item ring and life-bar counters
  (`set_board_*`), the timers and the end-boss sequence (`set_end_boss`).
* **What does not (CONFIRMED in code).** 17 routines that the loop calls every frame never read
  the clock, either directly or through the routines they call: `play_screen_fade` and
  `set_fade_prim` (screen fades), `play_track_trap` (traps), `set_map_anm` (map animations),
  `set_break_walls` and `set_break_objs` (breaking scenery), `set_fog_prim`, `set_meteo_prim`
  (weather), `set_blood_disp` and `set_blood_prim` (blood), `set_part_prim` (particles),
  `set_trainee_prim` (trails), `anm_board_live_tex`, `GT_PersoCol`, `GT_GetAllSph` and
  `GT_CheckAllPersoCollPerso` (collision tests), `GT_DoPickItem`. Whatever they move, they move
  by a fixed amount per frame; some may only draw or test (which ones change something visible:
  HYPOTHESIS). Method: a call graph of the decompiled program, direct calls only; calls through
  function pointers (the renderer table, per-character routines) are not followed.
* **Example, read in full**: a screen fade is a counter that moves one step per frame between 0
  and 30, and the music volume follows it. 30 frames last 1 s on a 60 Hz PS1, 1.2 s on a 50 Hz
  PS1, 0.5 s at 60 frames a second on the PC and 0.2 s at 144.

Consequences (HYPOTHESIS until Phase 3):

* Characters keep their speed on any machine, but fades, traps, scenery animations, weather,
  blood, particles and trails run faster the more frames the PC draws: twice the US PS1's speed at
  60 frames a second, almost five times at 144. Players' fix is a 30-frame limit, which matches
  the US PS1's cap exactly.
* Above 62.5 frames a second most frames receive no clock step at all (whole 16 ms steps only), so
  characters move on some frames and not others: uneven motion, matching the reports of
  "choppy" movement.
* The PS1 itself differs by region: the per-frame parts run a sixth slower in Europe and Germany
  (25 frames) than in the USA and Japan (30), while the clock-driven parts match.

## A frame rate above 30? (Phase 6 task 6, 2026-12-13)

**Answer: not safe; the port stays at 30 frames a second.** What was checked:

* **The clock-driven half is fine at 60** (CONFIRMED by running, run "fps 60"): with the port's
  `game_clock` and `frame_cap` at `[timing] fps=60`, the game drew 60.00 frames a second and its
  clock counted 60.00 steps a second, so characters get one step per frame and move evenly.
  Above 60 some frames would get no step (the clock's unit is 1/60 s), so characters could not
  move more smoothly than 60 anyway.
* **The per-frame half runs twice as fast** (CONFIRMED by running, run "fps 60 c"): the title
  menu's countdown, 750 drawn frames, ran out 12.9 s after the menu appeared, where the port at
  30 takes 24.7 s ([../CAPTURES.md](../CAPTURES.md)). The 17 routines listed above (fades, traps,
  map animations, breaking scenery, weather, blood, particles, trails, collision tests, picking
  items up) step the same way (CONFIRMED in code, not each timed). The camera also eases once per
  frame, so it follows tighter ([camera.md](camera.md)).
* **Why it cannot simply be fixed** (HYPOTHESIS, from the code's shape): every one of those
  routines both moves its effect and builds the effect's drawing for the frame (the PS1 way: the
  drawing lists are rebuilt each frame). Running them every other frame would make the effects
  vanish on the other frames; halving their steps means changing each routine's own counters
  (17 routines and the per-character routines behind function pointers, many in fixed-point
  steps that do not halve cleanly). Drawing extra frames between game frames (interpolation)
  needs the game's state split from its drawing, which this engine does not have.
* So `[timing] fps` keeps its range (10 to 240) for players who accept faster effects, and its
  comment says so; the default stays 30, the US PS1's rate.

## Two leftover debug keys on the PC (CONFIRMED in the code)

`DrawSync` asks the renderer's key test (`Device`+0x150, Windows key codes, the same test
`PadRead` uses for the controls) about two keys:

* **V** held: exactly one count per drawn frame, so the clock follows the frame rate (at 60
  frames a second the game runs about 4 % slower, at higher frame rates faster). No setting
  guards it.
* **X** held: a line with the frame rate and polygon counts ("FPS … Sent … Draw …"), but only
  when `WIN.INI` has a `[LIBSYS]` section whose `Master` entry is not `TRUE` (`TRUE` is the
  default; `LSI_GetProfileString` also reads `Debug` and `Info` there).

What they look like in the running game: V CONFIRMED by running (2026-12-12): held in Chelsea
with the port's 30-frame cap, the clock fell from 60 to about 40 steps a second; the port's
`no_speed_key` removes it ([../PROXY.md](../PROXY.md)). X: not checked.

## The camera keeps its own clock (CONFIRMED in code, 2026-12-05)

`Seb_RunCam` does not use the vsync counts. It reads `LS_ReadTimer` itself and turns the
milliseconds since its last update into 1/30-second ticks; the N64's camera does the same. The rule
is written so that the camera still eases once per drawn frame (extra steps only from 50 ms a
frame, and they are small), and its sideways speed limit grows with the frame rate: 1,230 + 20.5 ×
fps units a second, where the PS1 has 1,230 at 30 fps. Numbers and a viewer:
[camera.md](camera.md).

**At exactly 17 ms a frame the PC's camera is the PS1's** (CONFIRMED by the formulas): 1 step
and a speed limit of (17 × 1,230 + 20,500) / 1,000 = 41. The port's attract demos use that
(2026-12-12, [../PROXY.md](../PROXY.md), `attract_demos`): with the real clock what is in view
changed from run to run, and with it the number of random numbers the effects draw from the
table the enemies also use, so a recorded demo did not repeat (CONFIRMED by running).

## PS1 Europe's addresses, for tracing (CONFIRMED, 2026-12-12)

`$gp` = 0x80090ACC (start-up code at 0x800744A8). `Myrand` 0x8002B72C (position byte
`$gp`+0x130 = 0x80090BFC, table 0x80083634); `GetMyCurrentTime` 0x80062958 (`calls`
`$gp`+0x174, `callscount` +0x178, `deltacalls` +0x2B4, `myCurrentTime` +0x16C); the demo reader
`GT_GetPlayDemo` 0x80064194 (pointer `$gp`+0x180, step +0x184, repeat count +0x414);
`GT_SelfDemo_Init` 0x80063FEC; `game_pref` pointer `$gp`+0x24C; the hero's Perso pointer
0x800D06A4 (from Europe's `GetDiffDirectionPerso` at 0x8001A7A8). Found by matching the PC's
routines (`ps1_compare.py match`); `tools/capture/ps1_trace.py` reads them through DuckStation's
debugger and logs a demo frame by frame.

## In the port (2026-12-11)

Patches `game_clock` and `frame_cap` of the proxy DLL ([../PROXY.md](../PROXY.md)): the step
count reads a clock of 960 units a second (exactly 60 steps), and `VSync(2)` waits for 1/30 s
as on the US PlayStation. In the game: 30.00 frames and 60.00 steps a second, in the menu and
in level 1 (CONFIRMED by running). The per-frame effects' durations against the consoles: not
measured yet.

## For the port

* Decide whether the PC keeps 1,250 units per second or matches the consoles' 1,200 (a one-word
  change to the 16 ms step, or a high-resolution timer instead of `GetTickCount`). **Done:**
  1,200, from the performance counter (`game_clock`).
* The 3-counts-per-frame cap and the V key should be reviewed for modern frame rates. (V:
  **done**, `no_speed_key`.)
* **Restore the frame cap**: make the PC's `VSync` wait the way the PS1's `VSync(2)` does (30
  frames a second, the US PS1 rate) with a precise timer (**done**: `frame_cap`). This is the baseline fix for B26. A
  higher frame rate would need either a fixed 30 Hz game step with interpolated drawing, or every
  per-frame routine above scaled by time: a Phase 6 question at best.
* The cap alone does not give the PS1's camera back: the camera's speed limit stays 1.5 times the
  PS1's at 30 fps until it is changed to 41 units per tick ([camera.md](camera.md) "For the port").

## Open

* Time the item durations in an emulator (PS1 PAL and NTSC) and on the PC.
* Measure the PC's frame rate and the per-frame effects (fades, weather, blood) on a modern
  system (Phase 3), with and without a 30-frame cap.
* N64: only the camera checked (it reads a millisecond clock like the PC, [camera.md](camera.md));
  the game clock not checked.
