# Phase 8 report (2026-12-18)

Labels as everywhere in `docs/`:
* **CONFIRMED**: in code, as data, or by running the game;
* **HYPOTHESIS**: a reading still to check.

"By running" means the real `NC.EXE` 1.0 on this PC with our `WINMM.dll`, driven by
`tools/port/run_game.py` and recorded (`reference/captures/win_iso/`, list in `PC_RUNS.md`). After
every run the test settings, the dgVoodoo2 settings and the game's registry key were restored and
compared byte for byte with the backups; files a run made in the user's folders were deleted.
**No run in this phase was played by a person**: every result comes from scripted runs, logs,
captures and recordings. The picture and sound still need eyes and ears.

The user asked for this phase ("Start Phase 8") after asking whether the engine could be
modernized from the inside, with one rule: keep the original look and features (the GTA San
Andreas DirectX 2/3 mods as the model, the Definitive Edition as the counter-example). The plan
and its rules: [PHASE8_PLAN.md](PHASE8_PLAN.md). Standing approval to go on without waiting.

## 1. In short

* **The engine was kept and its support layer replaced piece by piece from the proxy DLL**, as
  planned: the game's code (Kalisto's rules, AI, combat, levels) is unchanged; memory tables,
  drawing, frame pacing, sound mixing and saving now have modern versions of our own beside the
  old ones. **Every new part is a switch, off by default** (`[limits] characters`, `objects`,
  `points_kb` included), so the default game is the one before this phase. One change applies
  always: the memory pool (64 MB since before this phase) is now asked for at a fixed address.
* **All five planned steps are built.** Step 6 (two human players) was marked "later" in the plan
  and is not started: Phase 7's reasons still hold.
* **A comparison harness came first**: the attract demos replay recorded input on a fixed clock,
  so two runs can be compared frame by frame (`[patches] attract_demos_trace=1`,
  `tools/port/harness.py`). Two runs of one build: 3,624 frames, identical. Every change that
  touches the game's behaviour was checked against it.
* **5 new patches** (66 in the table now): `render_d3d11`, `render_capture` and `tween_study`
  (the last two test aids), `sound_mixer`, `quick_save`; `limits` grew. New source files:
  `render11.c`, `tween.c`, `mixer.c`, `qsave.c`. New tools: `tools/port/harness.py`,
  `tools/render/rcap_view.py`, `tools/engine/calls.py`.

## 2. The steps, and where each stands

| Step | Built | Checked | Doc |
|---|---|---|---|
| 1 Memory and tables | Characters: the table moved (127 + the hero), creatures past 40 in level files, more than 4 models of one type (11 drawn at once). Objects past 320 (table moved, extension list), a larger primitive buffer, the memory pool to 64 MB | demos IDENTICAL in the harness; 69 creatures in Chelsea; 300 more pick-ups picked up (CONFIRMED) | engine/limits.md 5-7 |
| 2 Renderer | Our own Direct3D 11 drawer under the game's draw lists: on the game's screen or in a window of our own (flip-model swap chain, 2x ... desktop size), up to 8x resolution, the PS1's subtract blend (B35 shadows right), mipmaps + 16x anisotropic, 4x multisampling, widescreen, Wine | ~1 colour level from the game's screenshots (blend=pc); 0 late frames; 17-20 fps under Wine's software OpenGL against 2.6-3.3 (CONFIRMED) | engine/renderer.md 8 |
| 3 Frame timing | Pictures in between the 30 logic ticks at the monitor's rate: every vertex moved back by its own matrix's motion (camera, object, skeleton node, effects) | every projected point's matrix known (0.0 % unknown); 2.33 pictures a tick on 100 Hz, 0 late; the first in-between picture matches last tick's (CONFIRMED by captures) | engine/tween.md |
| 4 Sound | Our own XAudio2 mixer under the game's sound calls: a voice per sound (no cut-offs), the PS1's pitch back, up to 127 voices, sounds behind and to the side on rear speakers, a rear muffle | same loudness (−18.8 / −18.9 dB RMS); Reduce's double pitch heard in a recording; voices 40-63 play; "ahead" CONFIRMED by the hero's sounds | engine/sound.md 2-2b |
| 5 Saving | Quick save (F5) / quick load (F9) anywhere in a level: the game's state (three data ranges told apart by the symbol table, the level pool, our own variables) | demo replays after a load identical frame by frame, in the same run and across runs; Chelsea back at the saved place after Restart Level and in a new run (CONFIRMED) | engine/quicksave.md |
| 6 Co-op (later) | not started | | coop.md |

## 3. How to use what is new

All in `ncport.ini` (PROXY.md lists every key):

* Picture: `[patches] render_d3d11=1` with `[render] output=screen` (our window), `window=2x` ...
  `desktop`, `scale`, `blend=ps1` (the PS1's blend modes), `filter` (anisotropic by default),
  `msaa` (4), `tween=1` (in-between pictures). Needs dgVoodoo2's `AppControlledScreenMode = false`
  (written by `tools/port/test_install.py`).
* Sound: `[patches] sound_mixer=1`; `[sound] voices` (64), `surround=1`, `rear_filter=Hz`.
* Saving: `[patches] quick_save=1`; F5 / F9 (`[save] quick_save_key`, `quick_load_key`);
  `[save] sound=0` silences the confirmation.
* Limits: `[limits] heap_mb`, `characters`, `objects`, `points_kb` (limits.md).

Since 2026-12-18 (after this report) the main switches are on Port Options' seventh page,
**Modern Engine** (Picture, Blending, Motion, Sound, Quick Save, and "Set All To Original"):
PROXY.md, `port_menu`. The finer settings stay in `ncport.ini`.

## 4. What the phase found

* **dgVoodoo2 had been running the game in exclusive 640 x 480 full screen all along**, not in a
  window as Phase 3 said: its default `AppControlledScreenMode` lets the game choose. Our window
  needs it off (renderer.md 8.3).
* **The draw lists hold the whole frame** (0x6CEF98 vertices, 0x74EF98 solid faces, 0x76CF98
  see-through): a capture redrawn by our viewer matches the game's screenshot (renderer.md 8).
* **Late frames came from two places**: discarding a 5.6 MB vertex buffer each frame (3.3 ms,
  peaks 22 ms) and `records.ini`, written with 13 profile calls every 10 s (~20 ms on the game's
  thread). Both fixed (renderer.md 8.5).
* **The PC's imitation sound chip** keeps one DirectSound buffer per file (the same sound on two
  voices cuts itself off) and never reads the chip's pitch; it also folds a sound's angle so that
  behind sounds like in front (sound.md 2-2b).
* **Forcing the Reduce cheat at a level's start crashes** the game's own Reduce code in
  `load_ffcd_file` (HYPOTHESIS: an original bug; not run without our patches).
* **The data section mixes the game's state with the renderer's texture cache**: a quick load of
  the whole section put back a stale cache and hit the game's own error box ("use of a removed
  texture"); the symbol table's source files tell the two apart (quicksave.md 1, 4).
* **Wine's HLSL compiler** wants 3-component gradients for array textures; the game's own flip
  and ours took turns under Wine (flicker). Both handled (renderer.md 8.7).

## 5. Bugs

Found in the port's own new code and fixed before the commits: a padding bug in the tween study
(points counted as unknown); effects sharing one scratch record moved with the camera (now every
matrix of a name is kept for the frame and the nearest matched); the XAudio2 device mask on a
forced channel count; the quick save's file write on all-zero regions. B35 (subtract blending
drawn wrong on the PC) is fixed with `blend=ps1`.

## 6. Not done, and why

| Item | Why | What it would take |
|---|---|---|
| Listening and watching by a person | Scripted runs cannot judge smoothness, surround placement or the in-between pictures by eye | The user playing with each switch on |
| HD textures | The plan allows faithful upscales only; none made, and the texture cache would need a way to swap tiles | An upscaled pack from the user's own files, loaded by tile |
| ~~A true widescreen HUD and sharp 2D~~ | Done 2026-12-18/19: `[render] sharp_2d`, `hud=edges` (renderer.md 8.9), on Port Options page 8. Left: the few texts the game writes in software stay point-sampled from 640x480 | |
| ~~"Original" preset and the new switches in Port Options~~ | Done 2026-12-18: page 7, Modern Engine (PROXY.md `port_menu`) | |
| Linux on a real GPU, 60 / 144 Hz monitors | Not available here (WSL's software OpenGL and one 100 Hz monitor) | A run on such a machine |
| Character types past 38, level exits past 32, 10 attackers at once | Studied (limits.md), not needed by any content yet | Moving those tables the same way |
| Quick save in scripted scenes (bosses, lifts), on a pad, in the pause menu | Not run | Runs in those levels |
| Two human players (step 6) | One hero record and one set of hero globals (coop.md) | Not planned |

## 7. Next

Phase 8 is finished as planned, apart from the person-tested items above. Proposed next, in
order of payoff: a hand play-through with the new switches on (picture, tween, sound, quick
save), then a Port Options page with the switches and an "Original" preset, then the HUD and
text through our renderer. Still open from before: the Phase 5 items in `NOTES.md`, B48 (closing
the window during a film).
