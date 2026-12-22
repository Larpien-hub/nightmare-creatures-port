# Phase 4 report (2026-12-12)

Labels as everywhere in `docs/`:
* **CONFIRMED**: in code, as data, or by running the game;
* **HYPOTHESIS**: a reading still to check.

"By running" means the real `NC.EXE` 1.0 on this PC with our `WINMM.dll`, driven by
`tools/port/run_game.py` and recorded (`reference/captures/win_iso/`, list in `PC_RUNS.md`). After
every run the test settings file and the game's registry key were restored and compared byte
for byte with the backups taken before it.

The user gave standing approval on 2026-12-12 to go on from phase to phase without waiting, so
this report does not stop the work: Phase 5 starts after it. Run 3 (Windows' own DirectDraw in
full screen) still waits for the user's word.

## 1. In short

* **The port now has 32 patches**, all in memory, each checking the bytes it replaces first.
  The program on disk is unchanged. Phase 4 added 24 of them: 15 bug fixes (two of them off by
  the user's decision), 8 features from the console versions, and the Port Options screen.
* **Nothing has to be edited by hand.** A "Port Options" screen in the game's own Options and
  pause menus (two pages) switches every optional setting and saves it to `ncport.ini` at once.
* **Classic and Enhanced modes** (`[game] mode`, also on Port Options). Classic is the 1997 PC
  game as it was, with only what it needs to run on today's Windows. Enhanced turns on every fix
  and feature. Custom, the default, lets each `[patches]` line decide.
* **Bugs**: 18 of the 48 bugs on the list are fixed in the port. Two more are fixed but off by
  the user's decision, and two were left as they are, also by decision. The rest are on other
  versions only, cut content (Phase 5), or the 1997 renderer's limits (section 4).
* **Regional variants**: Germany's black blood is a switch. **The Japanese "railings without
  heads" from the brief does not exist in any version's data**, so there is nothing to port
  (section 5).
* Every feature works in the code. **Some were never seen in play**, mainly because a test run
  can't reach the level where they matter. Section 6 lists each one.

## 2. What the brief asked, and where it stands

| Brief (Phase 4) | Where it stands |
|---|---|
| Port every feature-matrix item from its donor, each switchable | the behaviour items are done (section 3); the items that need converted data (music mix, PS1 cut-scenes, level edits) and the input and rumble work are not (section 6) |
| Fix every bug of the bug list | every PC bug that has a fix is fixed (14 this phase, 4 in Phase 3), each with its own switch; the rest have a stated reason (section 4) |
| A content selector where practical | the Port Options switches are the selector: each version's rule or look one row (section 3) |
| A "Classic" mode (one original version exactly) and an "Enhanced" mode | done: `[game] mode` (PROXY.md "Modes"). Classic = the PC release; the console versions are not offered as exact Classic modes (their programs are not the base) |
| The regional variants as options | Germany's black blood: done. Japan's railings without heads: no such change exists (section 5) |

## 3. What is in the port now

Patches added in Phase 4 (the 8 of Phase 3, which make the game run, are in `PHASE3_REPORT.md`):

| Patch | Default | What | Seen in play? |
|---|---|---|---|
| `attract_demos` | on | the title menu plays PS1 Europe's attract demos | CONFIRMED; fights drift from the recording, user decided to keep them as they are |
| `focus_restore` (B40) | on | a lost focus no longer ends the game | CONFIRMED |
| `registry_bounds` (B41) | on | a too-long registry value no longer overruns the game's buffer | CONFIRMED |
| `music_resume` (B43, B44) | on | the music goes on after a pause; a stinger stays a stinger | CONFIRMED |
| `music_fades` (B42) | on | the PS1's music fades | CONFIRMED |
| `music_volume` (B42) | on | a Music Volume slider in place of Music On / Off | CONFIRMED |
| `no_speed_key` (B07) | on | the debug key V no longer slows the clock | CONFIRMED |
| `key_names` (B30) | on | Right Alt, F1–F12 and punctuation keys can be chosen | CONFIRMED |
| `sound_names` (B20) | on | the crate, pulley and barrel sounds load | CONFIRMED |
| `dpad` (B27) | on | a pad's d-pad moves like its stick | checked by `proxytest` only: no real pad here |
| `item_count` (B04) | on | an item's count never goes below 0 (Japan's test) | CONFIRMED in code |
| `map_lines` (B05) | on | the map screen loses no wall piece (Japan's rule) | CONFIRMED (Spitalfield) |
| `boss_cut` (B38) | on | Cut Body no longer protects the final Boss (Japan's test) | CONFIRMED in code |
| `hit_counter` (B36) | **off** | the loose-hit counter forgets after 1.25 s | user decided: off |
| `combo_29` (B37) | **off** | action 29's combo step deals its damage | user decided: off |
| `camera_speed` | on | the camera's speed limit as on the PS1 | CONFIRMED |
| `adrenaline` | on, setting On | the N64's Adrenaline switch | CONFIRMED |
| `combo_hints` | on, setting Easy | Japan's and the N64's View Combos | CONFIRMED |
| `fight_view` | on, setting Short | the N64's full draw distance in fights | CONFIRMED |
| `japan_easy` | on, setting PC | Japan's difficulty rules: on Easy half damage, half the blocks, slower knives and fireballs, no boss helpers; on Hard the item lock with its mark | damage, blocks, the lock and its mark CONFIRMED; knives, fireballs, bosses in code only |
| `japan_walls` (B21) | on | Japan's 14 invisible walls | sectors closed: CONFIRMED; the hero stopped by one: not seen |
| `japan_upgrades` | on, setting PC | Japan's upgrade rewards: +5 items per upgrade, a spare life at weapon level 3 | spare life CONFIRMED; +5 items and a kill saved by the spare in code only |
| `black_blood` | on, setting Red | Germany's black blood | patch and setting CONFIRMED; the colour on screen not seen yet |
| `port_menu` | on | the Port Options screen | CONFIRMED |

The Port Options screen, page 1: Hit Counter Fix, Combo Damage Fix, Frame Rate (30 / 25), Lower
Res On Crash, Mode. Page 2: Adrenaline, Combo Hints, Fight View, Difficulty Rules, Upgrades,
Blood. Both pages are full; a new switch needs a page 3.

New tools for this phase: `tools/capture/ps1_trace.py` (PS1 Europe traced frame by frame
through DuckStation's debugger), and in `run_game.py`: `--watch`, `--poke` (also through a
pointer, and OR), `--type`, `--focus-away`, `--steps`, `--sample-stack`, more keys.

## 4. Bugs

| | Count | Which |
|---|---|---|
| fixed in the port, on | 18 | B01, B04, B05, B07, B20, B21, B26, B27, B28, B30, B38, B40, B41, B42, B43, B44, B45, B46 (the Phase 3 ones included) |
| fixed, off by the user's decision | 2 | B36, B37 (they change fights) |
| left as they are, by the user's decision | 2 | B06 (skipping the logo also skips the intro), B29 (no pad button for the pause menu) |
| not on the PC | – | B08, B25, B31–B34, the USA-only list (B09–B19) |
| open on the PC | 3 | **B02** "Play Blur" does nothing: its routine is empty and no version has a blur to copy (a new effect would have to be invented: Phase 6 at most). **B03** the GAT gun does nothing, in every version: cut content, Phase 5. **B35** two PS1 blend modes drawn wrongly by the 1997 Direct3D renderer: a wrapper-level change, Phase 6 at most |
| data | 3 | **B22** Japan's rebuilt Sewer Snake area (moving level geometry between versions: big and risky; Phase 5 with the other level edits), **B23** sector data missing at the end of 7 level files (harmless as far as known), **B24** dead references (harmless) |

## 5. Regional variants

* **Germany's black blood**: in the port as "Blood : Red / Black" (`black_blood`). Germany's two
  changes, read in its program, are reproduced exactly: blood sprays and splats keep only the
  green part of their light colour. CONFIRMED in code. In the test runs no blood came near
  the camera, so the look on screen is still a HYPOTHESIS.
* **Japan's railings without heads**: looked for on 2026-12-12 and **not found**. Japan's levels
  equal Europe's in every object, mesh and character except the invisible walls, the Sewer Snake
  area and one object in the menu backdrop. Of its 1,059 texture pages, only the HUD page (its own
  font) and one page of noise in MAP9 differ. None of Japan's code changes hides objects. Germany
  and the USA show nothing of the kind either (`formats/regional-levels.md`, "Railings heads").
  So there is nothing to offer as a switch. If you have a source or a picture that shows the
  difference, it can be checked against these files.

## 6. Not done, and open

Not done in Phase 4, with the reason:

| Item | Why not yet | Where next |
|---|---|---|
| The analog stick (the PS1's half push walks) and vibration (Japan's table of 14 effects) | input work in the proxy's joypad layer; no real pad here to test | Phase 6 (modern features) |
| Music mix (Europe's full `GOTHIK5`, the USA stingers, the N64's `BONUS`) | needs the user's console copies converted to the music player's files and a track table; a listening choice too | Phase 5 / 6 |
| The PS1's cut-scenes (STR pictures, better than the PC's CRH) | a movie format conversion or a second player | Phase 5 / 6 |
| Japan's level names in the level chooser and pause screen | the texts exist only in Japan's program; adding them means new menu text drawing | Phase 5 |
| The N64's View Map menu entry and combo list | new menu screens | Phase 5 / 6 |
| Japan's Sewer Snake rebuild (B22), the USA's extra props and item placements | level geometry and object transplants | Phase 5 |
| Japan's slot-13 use in `GT_RecalPersoFire` | its meaning is still open | when understood |

Not seen in play yet (CONFIRMED in code only): Japan's slower knives and fireballs and the bosses
without helpers (later levels); the +5 items per upgrade and a killing blow saved by the spare
life; an invisible wall stopping the hero; the black blood's colour; the d-pad with a real pad;
an item used after Japan's lock lifts (the run's press came while the hero was knocked down).

Phase 3 items carried over and still open: run 3 (on the user's word), a real game pad, a save
written in the game, Linux on a real GPU.

## 7. Next

Phase 5 (cut and unused content), from `docs/UNUSED_CONTENT.md`, one item at a time in the same
way: the GAT gun (B03) first, because the item, its icon and its animation exist and only the
effect is missing.
