# Phase 8 plan: modernize the original engine (DONE 2026-12-18: [PHASE8_REPORT.md](PHASE8_REPORT.md))

Status labels as elsewhere: **CONFIRMED** = checked in code or by a run; **HYPOTHESIS** = expected,
not yet tested. Steps 1-5 are built (Progress below); step 6 is not started.

## The rule for this phase (the user, 2026-12-18)

The engine stays because changing engines breaks old games, not because the code is sacred.
Anything inside the engine may be rewritten, **as long as the game's look and its features stay
those of the original**. The user's models: the GTA San Andreas "DirectX 2.0 / 3.0" mods and
faithful retexture mods (a modern renderer and sharper art, same game). The counter-example: the
San Andreas "Definitive Edition" (an engine swap that broke the game, changed its look and removed
features).

What that means in practice:

1. **The original look is the default.** Every visual enhancement is a switch, off by default
   until checked against the original captures (`reference/captures/`).
2. **Same content, same art direction**: fog, colours, lighting, darkness, palettes and the
   low-poly models stay. HD textures, if any, are faithful upscales of the originals, never new art.
3. **Nothing is removed.** A rewritten system must do everything the old one did (checked
   function by function against the old one before it replaces it).
4. **The game layer is kept.** Game logic, AI, combat, levels and scripts stay Kalisto's code.
5. **Patch-shaped and legal.** The work stays inside the proxy DLL (our own code, the user's own
   `NC.EXE`). No decompiled source of Kalisto's code is ever published (rule 6).

## Why the engine can be modernized from the inside (CONFIRMED, BASE_ENGINE.md row 3)

`NC.EXE` is built in two layers:

* **the game** (`D:/NC_cur/`, 57 source files): rules, AI, combat, levels, menus;
* **a support layer** (`D:/berlin/`, 51 files): Kalisto's imitation of the PlayStation's libraries
  (graphics, geometry, CD, video, sound, kernel) plus the PC renderers, on DirectX 5.

The game talks to the hardware only through the support layer, so that layer can be replaced
piece by piece with modern code while the game above it stays the same. The function names
survive in the PC program (`GT_KeyOn`, `SpuSetVoiceAttr`, `GT_Trans_BF_Sram`, ...), which makes the
boundaries readable. This is the "in-place takeover" approach (OpenRCT2 began this way); the
alternative, decompiling the whole program into source and recompiling it, is rejected: it is a
legal risk to share and not needed for the goals below.

## Steps (proposed order: lowest risk first, biggest payoff second)

| # | System | Today | Target | Unlocks |
|---|---|---|---|---|
| 1 | Memory and tables | fixed arrays: 40 characters, 363 objects, 38 creature types, 32 texture pages, 90 sounds (limits.md, PARTNER.md) | arrays moved to growable memory, every user of each array redirected | the limit adjuster finished; more creatures, partner everywhere |
| 2 | Renderer | Direct3D 5 through dgVoodoo2; subtract blending drawn wrong (B35) | our own Direct3D 11 back end under the engine's draw lists | HD textures as an option, the four PS1 blend modes right, true widescreen HUD, MSAA, sharp 2D at any resolution |
| 3 | Frame timing | logic and drawing tied to 30 fps; at 60 per-frame effects run twice as fast (timing.md) | logic stays at 30 ticks; drawing at the monitor's rate with positions interpolated between ticks | smooth 60/120/144 fps without changing game speed |
| 4 | Sound | PS1 sound-chip imitation on DirectSound: 24 voices | a modern mixer behind the same sound calls | more voices, optional 3D positional sound, no sound limit |
| 5 | Saving | level-start saves only | a full snapshot of the level state | quick save / quick load |
| 6 | (later) Co-op | one hero everywhere (coop.md) | the one-hero assumptions replaced in our code | possibly two human players |

Each step: study (a doc in `docs/engine/`), build behind a switch, compare with the original (same
run, pictures or logs side by side), report, commit.

## A comparable project: "The House of the Dead: ReWrithe" (read 2026-12-18)

A fan project for House of the Dead 1 (github.com/TawhidI-602/The-House-of-the-Dead-ReWrithe,
v1.0 October 2026). What it is, from its README (not tested by us):

* A **C++ reimplementation** of the arcade game and the 1998 PC port, combined (SDL3, OpenGL 3.3
  or ANGLE, CMake). It does not patch the original program; it reads the user's own arcade ROMs
  and PC game folder (checked on setup; no game data shipped).
* Its trust comes from **checking against the original**: frame-by-frame comparison with MAME
  ("0 frames differ" claimed for the arcade chapters) and PC Mode against a 1998 recording;
  321 routines compared, 45 listed as unverified. Human play-testing is still thin by its own
  table (Chapter 1 played through; most else AI-tested).
* **Original look kept as a choice**: Arcade Mode and PC Mode, arcade or PC models and textures,
  a "Classic PC" menu made from the PC's own pictures, 4:3 "Original" next to widescreen.
* Modern: any resolution and frame rate on a fixed logic rate (frame blending), pads with gyro,
  light guns, mods and texture packs, online co-op with rollback, Linux and Steam Deck.

What Phase 8 takes from it:

1. **A comparison harness** before any rewrite goes in: the same scripted run with the original
   part and with ours, game state logged each frame and compared (`run_game.py` and the log already
   do half of this).
2. **"Original" presets** in Port Options: one switch that puts every modern option back to the
   1997 behaviour and look.
3. **A test table that separates person-played from machine-run** (our CONFIRMED already means a
   run; add who/what ran it).
4. **Fixed logic rate with blended or interpolated drawing** for high frame rates (step 3 here).

What we do differently: House of the Dead is an on-rails shooter, far smaller than a free-roaming
3D action game, which is part of why a full reimplementation was practical there. We keep the
in-place approach (the user's rule: no engine swap), and online co-op stays out of scope until
the one-hero assumptions are ours (step 6).

## Progress

* **Comparison harness: built** (2026-12-18). The attract demos replay recorded input on a fixed
  clock; with `[patches] attract_demos_trace=1` the port logs every character each frame and
  `tools/port/harness.py LOG_A LOG_B` lines two runs up. Baseline: two runs of the same build,
  3,624 frames, IDENTICAL (CONFIRMED), so a difference means a change of behaviour.
* **Step 1, characters: the table moved** (CONFIRMED identical in the harness, and in a normal
  game): [engine/limits.md](engine/limits.md) section 5. **Creatures past 40 in level files:
  done** (extension list; three per-frame lists moved; 69 creatures in Chelsea, demos still
  identical). **More than 4 of one type in play: done** (extra model instances in the level data,
  a pool behind the game's own hand-out routine; 11 creatures drawn at once in Chelsea, demos still
  identical). **Objects past 320: done** (the table moved, an extension list, the primitive buffer
  made larger: Chelsea with 300 more pick-ups, demos identical). Still open in step 1: character
  types (38), level exits (32).
* **Step 2 started** (2026-12-18): the draw path studied down to the Direct3D calls
  (renderer.md section 8), a frame capture (`render_capture`) and a viewer
  (`tools/render/rcap_view.py`): a redraw of the captured lists matches the game's screenshot, so
  the lists hold the whole frame. Textures in the viewer done (a mirror of the PS1 video memory,
  the per-blend-mode variants; screenshots matched to about 6 colour levels). **The back end's
  first stage built** (`render_d3d11`, renderer.md 8.1): our Direct3D 11 drawer draws every frame's
  lists beside the game's; with the game's rules it matches its screenshots to about 1 colour
  level (CONFIRMED); `blend=ps1` fixes the subtract mode (B35, CONFIRMED against the PS1), `scale`
  draws at up to 8 times the resolution. **On screen** (`[render] output=backbuffer`, renderer.md
  8.2): our drawer draws the game's screen at its resolution; the PS1 blend modes in play
  (CONFIRMED in a new game, full speed). **Our own window** (`[render] output=screen`, renderer.md
  8.3): a child window with a flip-model swap chain over the game window (dgVoodoo2 kept in a window
  under it), `window=2x` ... `desktop`, our image drawn at up to 8 times the resolution; demos as the
  game's renderer, a new game at 1920 x 1080 with the PS1 blend modes (CONFIRMED). **Mipmaps and
  16x anisotropic filtering of our own** (`[render] filter`, renderer.md 8.4; a cache of decoded tiles
  with mip chains, decoded again when the game reloads video memory; the same picture with smoother
  distant textures, CONFIRMED on the same frames). **Late frames fixed** (renderer.md 8.5: a vertex
  ring instead of discarding 5.6 MB each frame; records.ini written in one go, the 10-second save
  off the game's thread): 0 late frames with our window (CONFIRMED). **Widescreen works unchanged** with our renderer
  (renderer.md 8.6: 1280 x 720 within ~1 level of the game's; 16:9 on the whole monitor, 30 fps;
  CONFIRMED). **Under Wine** (renderer.md 8.7): works after two fixes (Wine's HLSL compiler wants
  3-component array gradients: a second compile; the game's own flip left out under our window: no
  flicker); 17-20 fps on WSL's software OpenGL against 2.6-3.3 with the game's renderer
  (CONFIRMED); a Linux PC with a GPU still untested. **Multisampling** (renderer.md 8.8):
  `[render] msaa`, 4 samples by default like the port's dgVoodoo2 setting; edges smoothed, no cost
  seen (CONFIRMED).
* **Step 3 started 2026-12-18** (`docs/engine/tween.md`): `[render] tween=1` (off by default, our
  window only) draws pictures in between the 30 ticks at the monitor's rate. The view-space
  positions come from the software GTE's point pool; every point's matrix is known (study,
  0.0 % unknown); 2.33 pictures a tick on 100 Hz with no late frames, alpha 0 matching last tick's
  picture (CONFIRMED by captures). Effects (sparks, flames) and objects sharing one scratch record
  move by their own matrix too (nearest match per name, runs tw i-m). Not watched by a person yet;
  60/144 Hz untested.
* **Step 4 started 2026-12-18** (`docs/engine/sound.md`): `[patches] sound_mixer=1` (off by
  default) plays the sound effects through our own XAudio2 mixer under the game's sound calls:
  a voice of its own for each sound, the PS1's pitch back (the Reduce cheat's double pitch
  CONFIRMED in a recording), the PC's loudness kept (−18.8 against −18.9 dB RMS). `[sound]
  voices=N` (default 64, up to 127): the game's voice table moved, voices past 24 and 32
  CONFIRMED playing; real play used at most 10. Sound round the side and behind (`[sound] surround=1`, `rear_filter=Hz`, sound.md 2b): the game's folded angle undone (ahead CONFIRMED by the hero's sounds, runs snd j-o), rear speakers and a rear muffle, both off by default. Still open: listening by a
  person.

## Risks (honest)

* The renderer (step 2) and interpolation (step 3) are large: weeks of work in a normal project.
  Step 3 needs every moving thing's previous position; anything missed would stutter. Now
  CONFIRMED for 3D (every projected point's matrix known, tween.md 2), effects included (3a).
* Quick save (step 5) needs every piece of live level state found; a missed field would show up
  only after a load. Done (quicksave.md): the game's state told from the system layer's by the symbol table; demo replays
  after loads match frame by frame; scenes with scripts (bosses, lifts) not tested yet.
* dgVoodoo2 stays as the fallback until our renderer matches it.
