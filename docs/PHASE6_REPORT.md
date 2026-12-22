# Phase 6 report (2026-12-13)

Labels as everywhere in `docs/`:
* **CONFIRMED**: in code, as data, or by running the game;
* **HYPOTHESIS**: a reading still to check.

"By running" means the real `NC.EXE` 1.0 on this PC with our `WINMM.dll`, driven by
`tools/port/run_game.py` and recorded (`reference/captures/win_iso/`, list in `PC_RUNS.md`). After
every run the test settings file and the game's registry key were restored and compared byte
for byte with the backups taken before it; files a run made in the user's folders were deleted.

The user started this phase ("Start Phase 6") and gave standing approval to go on without
waiting. Phase 5 (cut content) was left with its open items listed in `NOTES.md`.

## 1. In short

* **The port has 48 patches now**, all in memory, each checking the bytes it replaces first.
  The program on disk is unchanged. Phase 6 added 7 (`widescreen`, `gamepad`, `assist`,
  `shake`, `subtitles`, `restart`, `records`), changed two parts that are not patches (the CD
  music player and the dgVoodoo2 settings) and fixed one new bug (B47).
* **Done**: any resolution with correct widescreen; XInput pads with vibration and remapping;
  an assist mode, a screen-shake setting and movie subtitles on a fifth Port Options page;
  Restart Level from a level-start checkpoint; FLAC / MP3 music; better texture filtering and
  edge smoothing; statistics, ten achievements and an Extras menu with a film gallery.
* **Studied and judged not safe or too large, with the reasons written down**: a quick save
  anywhere, HD texture replacement, and a frame rate above 30.

## 2. What the brief asked, and where it stands

| Task | Where it stands | Details |
|---|---|---|
| 1. Any resolution, correct widescreen | **done** (CONFIRMED by runs) | `widescreen`: Direct3D's wide modes, Hor+ 3D, 2D and pictures 4:3 in the middle; B47 (a resolution change in a run) fixed. `engine/widescreen.md`, `PROXY.md` |
| 2. Full controller support, vibration, remapping | **done**, with a stand-in pad (CONFIRMED by runs with `fakepad.dll`); a real pad not tried | `gamepad`: XInput, both triggers, the PS1's analog stick, Japan's 14 vibration effects; every action still changeable in the game's own SetUp Controls (rebinding with the pad not completed in a run). `engine/controls.md` §10 |
| 3. Settings menu, difficulty incl. assist, subtitles, accessibility | **done** (CONFIRMED by runs; the shake setting in code only) | Port Options page 5 "Assist & Access": assist mode (half or quarter damage to the hero), screen shake (full, low, off), subtitles, vibration, stick, Start button. Subtitles from `SUBTITLE\<film>.TXT` (the engine's own unused reader, drawn by the port). No film has speech to transcribe (HYPOTHESIS: a spectrogram shows none) |
| 4. Checkpoints, quick save, pause menu restart | **checkpoints and restart done** (CONFIRMED); **quick save not done** | `restart`: the level's start state kept at every level start; the pause menu's "Restart Level" reloads it, no life lost. A save anywhere would need the world's state, which the engine never stores (section 5) |
| 5. HD textures and modern audio | **audio and picture quality done** (CONFIRMED); **HD textures not done** | Music from FLAC, MP3, M4A or WMA through Windows' Media Foundation (checked by recording and correlating with the WAVs: 1.000 and 0.999). dgVoodoo2: 16x anisotropic filtering, generated mipmaps, 4x multisampling. HD textures: section 5 |
| 6. Frame rate above the original | **investigated: not safe**; the cap stays at 30 (CONFIRMED by runs) | At 60 frames a second the clock is right but everything the game moves once per frame runs twice as fast: the title countdown ended after 12.9 s instead of 24.7 s. `engine/timing.md` |
| 7. Achievements, stats screen, extras gallery | **done** (CONFIRMED by runs for most events; some in code only) | `records`: `records.ini` in the saves folder; ten achievements, named on the level-end screen; the title menu's "Extras": films seen, Records, Achievements |

## 3. How to use what is new

* **Port Options page 5** ("Assist & Access", from page 4): assist mode, screen shake,
  subtitles, vibration, stick, Start button. Everything saves to `ncport.ini` at once.
* **Pause menu**: "Restart Level" under Options, with a "Restart Level ?" box.
* **Title menu**: "Extras" under Options: Film (Left / Right, Enter plays), Records,
  Achievements (Left / Right).
* **Music**: put `trackNN.flac` (or `.mp3`, `.m4a`, `.wma`) in the music folder instead of the WAV
  files; FLAC keeps the sound exact and takes about a third of the space.
* **Subtitles**: a text file per film, `SUBTITLE\int.TXT` and so on, lines
  `MM:SS:FF MM:SS:FF {text}` (`formats/videos.md`).
* **Wide screens**: choose a wide mode in Display Options; `[video]` in `ncport.ini` has the rest.

## 4. Bugs

* **B47** (new, fixed): a resolution changed during a run was shown at 640 x 480 under
  dgVoodoo2; DirectDraw is now restarted.
* **B48** (new, not fixed): the window cannot be closed while a film plays. It happens without
  the port as well (the film loop ends only on a key or button). A close request could be turned
  into a key press for the film loop; left for later.
* Two faults found in the port's own new code and fixed before the commits: play time lost when
  the game was closed in mid-level (now saved every 10 s); FLAC lengths rounded to whole seconds
  by Windows (now read from the file).

## 5. Not done, and why

| Item | Why | What it would take |
|---|---|---|
| Quick save anywhere | The engine saves only the state at a level's start; creatures, doors, broken walls and items lying about are never written. A memory image of the running game mixes the game's data with the PC layer's (windows, Direct3D, sound) in the same sections (HYPOTHESIS: too risky without a way to separate them) | A seventh level-start slot is possible with the load screen (menu 0x1C) extended |
| HD textures | The textures are the PS1's 8-bit pages (256 x 256) with a palette per part; the PC makes an alias surface per palette and rewrites parts of pages for see-through edges (CONFIRMED in code). A replacement needs a Direct3D-level layer that keys parts of pages by palette and draws them with full-colour pictures, and the pictures themselves | A project of its own; the hook points are in `PROXY.md` "Picture quality and HD textures" |
| Frame rate above 30 | 17 routines move their effect once per drawn frame and also build its drawing then, so they can be neither skipped nor simply halved; drawing extra frames between game frames needs state split from drawing, which the engine lacks | Changing every such routine's own steps; not planned |
| A pop-up when an achievement unlocks in play | The engine has no free on-screen text during play; the port names it on the level-end screen instead | Drawing text through the renderer, as the subtitles do for films |

Not seen in a run yet (CONFIRMED in code only): a boss level end counted by `records` (a real
level end was, in the Phase 7 tour runs), the ending film after a finished game, Hard As Nails, the 500-kill
and two-hour achievements; the shake setting during an earthquake; explosion vibration; a real
game pad.

Carried over: run 3 (Windows' own DirectDraw in full screen) on the user's word; Linux on a real
GPU; the Phase 5 items in `NOTES.md`.

## 6. Next

Phase 7, 2-player co-op, starts now under the user's standing approval. Two small follow-ups
are still worth doing: B48 (closing the window during a film) and a run that finishes a real level and a boss
level with `records` on.
