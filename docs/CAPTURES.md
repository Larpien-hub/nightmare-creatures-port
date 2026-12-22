# Reference captures: plan and log

Phase 3 must show that the patched PC game "plays exactly like the original" (brief, Phase 3).
These captures are what "the original" means in practice: recordings of every version running
untouched, with picture and sound. They also settle the many HYPOTHESIS items in `docs/` that
code and data could not, such as how something looks, sounds or feels.

* **Where**: `reference/captures/<version>/` (git-ignored: the recordings contain the game's
  pictures and sound, so they stay on this PC and are never shared).
* **Names**: `<version>_<kind>_<nn>.mp4`, for example `ps1_eur_handsoff_01.mp4`.
* **Labels**: a fact seen in a capture is **CONFIRMED by running** (the game itself, in an
  emulator or on Windows), with the capture's file name as the source.
* **Side by side**: `tools/viewers/captures.html` plays the same scene of several captures at
  once (below, "Looking at them side by side").

## How each platform is recorded

| Platform | Program | Picture and sound | Input | Tools |
|---|---|---|---|---|
| PS1 (4 discs) | DuckStation, portable, set up for a faithful picture: software renderer, the console's resolution and dithering, no enhancements | DuckStation's own recorder: the emulated frames and sound, MP4 (H.264 + AAC) at 640 × 480 | none for hands-off. DuckStation's hotkeys (F9 recorder, Space pause) are posted to its window only; the user agreed to this method on 2026-12-06 | `tools/capture/duckstation_setup.py`, `ps1_capture.py`, `winkeys.py`; `contact_sheet.py` makes a one-picture overview of any capture; `timeline.py` lists its scenes between black gaps, with times, and one frame of each; `scene_index.py` and `tools/viewers/captures.html` show captures side by side |
| N64 | ares (to set up) | the window through ffmpeg's `gfxcapture`; the sound through a loopback recorder of our own (to build: Phase 3 plan, step 2) | the same key method | to come |
| PC | `NC.EXE` 1.0 on the test install `port/game/`, started through Explorer ([PC_RUNS.md](PC_RUNS.md)). So far under dgVoodoo2 in a window; Windows' own DirectDraw in full screen waits for the user | the game window through ffmpeg's `gfxcapture`, 60 frames a second, H.264. **No sound yet** (the loopback recorder of plan step 2 is still to build) | none for hands-off; the tool presses no keys | `tools/port/run_game.py` (start, watch, record, close, report); `contact_sheet.py`, `timeline.py` and the viewer as for the PS1 |

## What to capture

1. **Hands-off**: boot, touch nothing, record about 7 minutes. This shows:
   - the publisher logos, the intro film and the title screen;
   - what the game does when left alone: on PS1 Europe, a demo after every 30 s on the title
     menu (below). To see the whole loop (six demos, then the intro again), one longer capture
     of about 20 minutes per version.

   The demo replays a recording with its own clock steps, so it is the most repeatable gameplay
   there is. But the unpatched PC never starts it (engine/game-flags.md, "When the attract demo
   starts"), so a PC demo needs a patch first.
2. **Menus**: every menu page and option screen of every version (scripted keys).
3. **The first level** (MAP0): the first minute with the same scripted input in every version,
   for the camera, controls, game speed and HUD.
4. **Single checks**, each tied to a document:
   - a fight (combat.md);
   - the map screen (B05);
   - an item (items.md);
   - game over (videos.md: the PC clip lacks the white flash);
   - distant fog and draw distance (renderer.md);
   - see-through effects (B35);
   - the crate, pulley and barrel sounds (B20);
   - Play Blur on the consoles (B02);
   - the N64's View Combos (B25) and level 22 scenes.
5. **The PC game unpatched**, the same list, for the bugs players report (B26 game speed, R04
   resolution, R07 music).

## Looking at them side by side

`tools/viewers/captures.html` plays the **same scene of every capture at once**, on one shared
clock: the first title menu of all four PS1 discs, say, or the Highgate Cemetery demo. Start the
viewer server (launch configuration "viewers", `tools/viewers/serve.py`) and open
http://127.0.0.1:8765/captures.html. The page lines the scenes up at their start or at their end,
steps 1/50 s, plays the sound of one capture, and can go on from scene to scene. A version
without the scene says so (the USA has no demo 5, for example).

* **The scene names** are in `docs/captures/<capture>.tsv` (in git: our own notes, times and
  names only). Each line is one scene that `timeline.py` found, with its start and end in
  seconds of capture time, the pass of the attract loop (`loop`) and a `label` that is the same
  for the same scene in every version: `notice`, `publisher`, `kalisto`, `prologue 1`–`7`
  (Japan), `intro`, `intro title`, `intro caption` (Japan), `title`, `menu 1`–`7`,
  `briefing 1`–`6`, `demo 1`–`6`. The last scene of each recording is cut off by its end and
  has no name.
* `tools/capture/scene_index.py` reads those files, finds each capture's files and writes
  `reference/captures/index.json` (git-ignored), which the page reads. The server shows
  `reference/captures/` as `/captures/`, to this PC only.
* **Adding a capture**: `timeline.py CAPTURE --tsv > docs/captures/<name>.tsv`, fill in `loop`
  and `label` by eye from `timeline.py CAPTURE --sheet`, run `scene_index.py`, reload the page.
* **How the clock works** (measured 2026-12-06): it runs on its own and is pulled towards the
  capture whose sound is on, so that sound always plays at its true speed. The other captures
  follow it, nudged a little faster or slower when they drift more than 30 ms. Once running,
  all four PS1 captures stayed within 0–26 ms of the clock, about a frame. Paused or stepped,
  every capture shows exactly the frame at the clock's time.

## Log

| Date | File | Version | Kind | Length | Notes |
|---|---|---|---|---|---|
| 2026-12-06 | `ps1_eur_handsoff_01_p01.mp4` … `_p03.mp4`, `_sheet.png`, `_scenes.png` | ps1_eur | hands-off | 420.1 s (4.7 + 4.3 + 411.1) | DuckStation, `-fastboot` (no BIOS logo), 640 × 480, sound AAC 44.1 kHz stereo. Three files because the console changed its display mode twice while booting (below). Recorded with an earlier copy of `ps1_capture.py` that filed only the first file; the other two were moved by hand |
| 2026-12-06 | `ps1_usa_handsoff_01.mp4`, `_scenes.png` | ps1_usa | hands-off, the whole attract loop | 1,320.1 s (22 min) | one file: the console stayed in NTSC timing (59.83 frames a second). The first run that `ps1_capture.py` started, recorded and filed on its own |
| 2026-12-06 | `ps1_ger_handsoff_01_p01.mp4` … `_p03.mp4`, `_scenes.png` | ps1_ger | hands-off, the whole attract loop | 1,320.1 s (4.7 + 4.3 + 1,311.1) | three files, like Europe's (the same two display-mode changes while booting), all filed by the tool. Analysed at below-normal priority while the next disc recorded |
| 2026-12-06 | `ps1_jpn_handsoff_01.mp4`, `_scenes.png` | ps1_jpn | hands-off, the whole attract loop | 1,680.1 s (28 min) | one file in NTSC timing (59.83 frames a second), like the USA |
| 2026-12-06 | `win_iso_handsoff_01.mp4`, `_sheet.png` | win_iso | hands-off, first start (PC run 1 through Explorer) | 48.1 s | dgVoodoo2 in a window, software renderer: 320 × 240 (the window's size during the films). Ends with the fatal error of B40. No sound |
| 2026-12-06 | `win_iso_handsoff_02.mp4`, `_sheet.png` | win_iso | hands-off (PC run 1b) | 104.4 s | as run 1, with the focus kept: the logo and most of the intro, then ended by force. No sound |
| 2026-12-06 | `win_iso_handsoff_03.mp4`, `_sheet.png` | win_iso | hands-off (PC run 2) | 214.5 s | dgVoodoo2 in a window, Direct3D, 640 × 480: logo, intro, title, 1.7 s of title menu, the intro again. No sound. Scenes named (`docs/captures/win_iso_handsoff_03.tsv`) |
| 2026-12-06 | `win_iso_nocd_01.mp4`, `_scenes.png`, `.ncport.log` | win_iso | hands-off, no CD (PC run "no CD 1") | 215.0 s | as run 2, but with no CD drive at all: our DLL's `no_cd` patch, the films from the game folder. Run 2's scenes, every border within 0.1 s of its time there; 1.6 s of title menu. No sound. Scenes named (`docs/captures/win_iso_nocd_01.tsv`) |
| 2026-12-06 | `win_iso_music_01.mp4`, `.wav`, `.ncport.log` | win_iso | Return pressed until the title (PC run "music 1") | 256.9 s of sound | the first PC capture **with sound**: the PC's output recorded by `loopback.exe` (48 kHz stereo; the `.wav` as recorded, the `.mp4` with it as AAC). The title's track 6, from our DLL's music files, three times, each cut by the intro film. Picture and sound line up to within a few tenths of a second (HYPOTHESIS: not measured) |
| 2026-12-06 | `win_iso_music_02.mp4`, `.wav`, `.ncport.log` | win_iso | Return pressed into the first level (PC run "music 2") | 151.3 s of sound | the title (track 6), the character screen, then Chelsea (track 2) for 2:18 with the hero left alone, ended by a normal quit |
| 2026-12-06 | `win_iso_music_03.mp4`, `.wav`, `.ncport.log` | win_iso | UP pressed for 6 min (PC run "music 3") | 360.8 s of sound | the films (silent: another program had the focus), then the title menu kept up for 4 min, its track 6 playing whole and **looping** at 313.5 s |
| 2026-12-06 | `win_iso_music_04.mp4`, `.wav`, `.ncport.log` | win_iso | UP pressed for 6 min (PC run "music 4") | 361.1 s of sound | as `_03`, with the game's own sounds (it had the focus) and our DLL's step timings in the log; the loop at 313.9 s |
| 2026-12-11 | `win_iso_handsoff_04.mp4`, `.wav`, `.ncport.log` | win_iso | hands-off, **the port** (every patch of plan step 5) | 233.9 s (sound 235.9 s) | dgVoodoo2 in a window, Direct3D, with sound (`run_game.py --sound`). Scenes named (`docs/captures/win_iso_handsoff_04.tsv`). The sound recorder reported a few lost samples during the films (its own gaps, HYPOTHESIS: not the game's) |

The three PC captures were first written as `reference/captures/pc_win/run1_dgv_window_explorer`,
`run1b_dgv_window_explorer` and `run2_dgv_window_d3d`, then moved to the version's folder and
renamed the same day.

## What the captures show

### PC, hands-off (`win_iso_handsoff_01`–`03`, `win_iso_nocd_01`, 2026-12-06)

CONFIRMED by running; every run and finding is in [PC_RUNS.md](PC_RUNS.md), with run 2 scene by
scene. In short: the Activision logo and the intro play as on the PS1 USA, at the same lengths;
the title loads in 5.0 s; the title menu lasts **1.7 s** (the PS1: 25–30 s), because the PC
draws its 750 countdown frames uncapped (B26); then the intro film plays again from its Kalisto
logo, where the PS1 plays a demo. The window captures have no sound.

`win_iso_nocd_01` repeats run 2 without any CD, with our DLL's `no_cd` patch
([PROXY.md](PROXY.md)). It shows the same scenes, every border within 0.1 s of run 2's; in the
side-by-side viewer the two play the same frames at the same moments.

### PC, with sound (`win_iso_music_01`–`04`, 2026-12-06)

The first PC captures with sound, made with our DLL's music from files (PC runs "music 1" to
"music 4", [PC_RUNS.md](PC_RUNS.md)). The keys were pressed by `run_game.py`, so these are not
hands-off captures. `tools/capture/soundcheck.py` finds the music files in the `.wav`: the title's
`track06.wav` and Chelsea's `track02.wav`, each where the DLL's log puts its play command, at
the right speed, and in `_03` and `_04` the title's track again at its loop
([engine/cd-music.md](engine/cd-music.md), section 6).

### The port against the unpatched PC and the PS1 (`win_iso_handsoff_04`, 2026-12-11)

Plan step 6, first pass. The port's hands-off run against `win_iso_handsoff_03` (the
unpatched PC, Direct3D) and the PS1 USA and Europe captures. Scene times from `timeline.py`;
fades from the mean brightness of every frame (ffmpeg `signalstats`); sound from the loudness
of the recording. All CONFIRMED by measuring unless marked.

| What | PC unpatched | The port | PS1 |
|---|---|---|---|
| publisher, Kalisto, intro, title films | 14.60, 7.67, 83.23, 5.03 s | 14.60, 7.67, 83.23, 5.06 s (the same within 0.06 s) | (other films and lengths per version) |
| title menu until the attract loop goes on | **1.7 s** | **24.7 s** | 25.27 s (USA, Japan), 30.30 s (Europe, Germany) |
| menu fade in / out | 3 frames (0.05 s) | about 0.43 s / 0.40 s, even steps once per game frame | USA about 0.7 s / 0.6 s, small steps first, then large |
| title music (track 6) starts | (no sound recorded) | 0.6 s after the title screen appears | with the menu (USA 0.2 s after its fade-in ends, Europe 1.2 s after it appears); the title screen is silent |
| what follows the menu | the intro from the Kalisto logo | the same | a demo (the PC's level files hold no recordings) |

* **The title menu**: its countdown is 750 frames on every version (engine/game-flags.md);
  at 30 frames a second that is 25.0 s, at the PAL consoles' 25 it is 30 s. The port's 24.7 s
  between black gaps matches within the fade frames. So the unpatched PC's 1.7 s was B26: the
  same 750 frames drawn at about 440 a second.
* **The fades** now take time again, but the port's is shorter and even, the PS1's longer and
  eased. HYPOTHESIS: a different fade method on the PC (it lacks the PS1's subtract blending,
  B35), or the PS1's first steps are too dark to measure. B26 quotes 1 s for a screen fade on a
  US PS1 from the code; what was measured here is the visible part. Open: read the PC's menu
  fade in the code.
* **The music** starts earlier on the PC. HYPOTHESIS: the PC plays the CD track as soon as the
  title is up, while the PS1 waits for the menu, perhaps because it cannot stream music while it
  loads. Harmless; a Phase 4 choice.
* **Not comparable yet**: game speed in a level against the PS1. The PS1's demos would be the
  exact test, but the PC's level files hold no recordings; putting Europe's back is donor work
  (Phase 4). The port's own speed is measured (30.00 frames and 60.00 clock steps a second,
  [PROXY.md](PROXY.md) runs "timing 1–2").

### PS1 Europe, hands-off (`ps1_eur_handsoff_01`, 2026-12-06)

CONFIRMED by running. Times count from the start of the recording; the borders are the black
gaps between scenes (ffmpeg `blackdetect`), to a tenth of a second.

| From | To | What |
|---|---|---|
| 0:00.0 | 0:10.9 | black. The console's display mode: PAL timing (49.76 frames a second) for 4.5 s, then 4.1 s of NTSC timing (59.28), then PAL again until the end. Which program switches it: HYPOTHESIS (the boot programs) |
| 0:10.9 | 0:16.1 | the European anti-piracy notice |
| 0:17.2 | 0:22.3 | Sony Computer Entertainment Europe's credit |
| 0:22.6 | 0:30.2 | the Kalisto logo |
| 0:31.5 | 1:54.6 | the intro film |
| 1:59.6 | 2:05.9 | the title picture with a loading box |
| 2:13.2 | 2:43.5 | the title menu: 30.3 s from black to black, which fits the countdown of 750 menu frames at 24.9 frames a second (30.1 s) plus the fade |
| 2:48.3 | 2:55.0 | a level briefing picture (Highgate Cemetery) |
| 2:56.1 | 4:23.5 | **demo 1**: Nadia, 87 s, with "Press Any Button" and the HUD |
| 4:29.9 | 5:00.2 | the title menu again, 30.3 s |
| 5:05.0 | 5:12.1 | a level briefing picture (a city level) |
| 5:13.2 | 6:27.2 | **demo 2**: Ignatius, 74 s |
| 6:33.7 | 7:00.1 | the title menu again (the recording ends) |

The code behind it is in [engine/game-flags.md](engine/game-flags.md), "When the attract demo
starts": six demos in turn, then the intro. The PC's menu plays the intro every time instead.

### PS1 USA, hands-off (`ps1_usa_handsoff_01`, 2026-12-06)

CONFIRMED by running. 22 minutes: the whole attract loop, then most of it again.

| From | To | What |
|---|---|---|
| 0:00.0 | 0:13.2 | black. No anti-piracy notice and no Sony credit: those two screens are European |
| 0:13.2 | 0:27.4 | the Activision logo film |
| 0:27.7 | 0:35.3 | the Kalisto logo |
| 0:36.5 | 1:59.7 | the intro film (71.1 s and 11.6 s, the same as Europe's) |
| 2:04.7 | 2:17.4 | the title picture with a loading box |
| 2:17.8 | 2:43.1 | the title menu, 25.3 s: 750 frames at 29.9 frames a second (25.1 s) plus the fade |
| 2:47.7 | 3:53.1 | briefing (Highgate Cemetery), then **demo 1**, Nadia, 58.5 s |
| 3:59.7 | 5:58.3 | menu (25.3 s), briefing (a city level), **demo 2**, Ignatius, 80.1 s |
| 6:04.1 | 7:39.2 | menu, briefing (Bloomsbury), **demo 3**, Nadia, 57.3 s |
| 7:45.7 | 9:08.3 | menu, briefing (Thames Tunnel), **demo 4**, 45.0 s (Ignatius by the code's table; the picture is too dark to tell) |
| 9:14.8 | 9:40.0 | the title menu: this countdown plays the intro, not a fifth demo |
| 9:45.1 | 11:49.3 | the Activision logo, the Kalisto logo, the intro film and the title picture again |
| 11:49.7 | 22:00.1 | the same loop again |

* **Four demos, then the intro**, as the USA code says (its table has only levels 4, 10, 12, 2).
* **The loop repeats exactly**: 9 min 31.9 s from one Activision logo to the next, twice in a
  row, every scene the same length to a tenth of a second.
* **The demos are not Europe's.** For the same levels they last a different number of game
  frames: Highgate Cemetery 1,750 (USA) against 2,172 (Europe), the city level 2,396 against
  1,841. So the difference is not the frame rate (30 against 25 a second). HYPOTHESIS: the
  demos were recorded again for the later main line.
* **Every demo ends with a fade** of about a second, in both versions. Brightened frames show
  the picture still moving under the fade. Bug B17 is about when that fade starts, not whether
  it happens; its wording was corrected (BUG_LIST, versions.md).

### PS1 Germany, hands-off (`ps1_ger_handsoff_01`, 2026-12-06)

CONFIRMED by running. 22 minutes: the whole attract loop, then part of it again.

| From | To | What |
|---|---|---|
| 0:00.0 | 2:43.5 | the same as Europe, every scene to a tenth of a second: black (the same display-mode changes), the anti-piracy notice, Sony Computer Entertainment Europe's credit, the Kalisto logo, the intro film, the title picture, the title menu (30.3 s). Menus and briefings are in English, as on the European disc ([engine/menus.md](engine/menus.md)) |
| 2:48.3 | 4:23.5 | briefing (Highgate Cemetery), **demo 1**, Nadia, 87.4 s |
| 4:30.0 | 6:27.3 | menu, briefing (a city level), **demo 2**, Ignatius, 74.0 s |
| 6:33.8 | 8:17.7 | menu, briefing (Bloomsbury), **demo 3**, Nadia, 60.8 s |
| 8:24.1 | 9:53.0 | menu, briefing (Thames Tunnel), **demo 4**, Ignatius, 45.7 s |
| 9:59.7 | 11:44.4 | menu, briefing (London Zoo), **demo 5**, Nadia, 61.6 s |
| 11:50.9 | 14:11.0 | menu, briefing (Marylebone), **demo 6**, Ignatius, 97.8 s |
| 14:17.9 | 14:48.2 | the title menu: this countdown plays the intro, not a seventh demo |
| 14:53.9 | 16:37.2 | the Kalisto logo, the intro film and the title picture again. The anti-piracy notice and Sony's credit come only at power-on |
| 16:44.5 | 22:00.1 | the same loop again (the recording ends in demo 3) |

* **Six demos, then the intro**, as the code says. The heroes alternate Nadia, Ignatius, … as in
  the PC's level table (checked on extra frames where the scene picture does not show the hero).
* **The loop repeats exactly**: 14 min 31.3 s from one Kalisto logo to the next.
* **Germany plays like Europe**: the same recordings (identical bytes) and the same lengths on
  screen (the first two demos 87.4 and 74.0 s against Europe's 87.3 and 74.0 s; the black
  detection works in tenths of a second).

### PS1 Japan, hands-off (`ps1_jpn_handsoff_01`, 2026-12-06)

CONFIRMED by running. 28 minutes: the whole attract loop, then part of it again.

| From | To | What |
|---|---|---|
| 0:00.0 | 0:11.0 | black (no display-mode change: one file) |
| 0:11.0 | 0:16.1 | Sony Computer Entertainment Inc.'s credit |
| 0:16.4 | 5:10.4 | Japan's long intro ([formats/videos.md](formats/videos.md)): the Kalisto logo, the prologue (seven drawn pages with Japanese captions, 3 min 23.5 s), the cinematic (77.4 s), a title card and a caption card |
| 5:12.7 | 5:19.0 | the title picture with a loading box |
| 5:31.5 | 5:56.8 | the title menu, 25.3 s, as in the USA (NTSC). Its entries: Start Game, Load Game, Options (Japan has no passwords) |
| 6:06.0 | 7:28.0 | briefing (Level 6, Highgate Cemetery; 11.3 s), **demo 1**, Nadia, 69.5 s |
| 7:39.0 | 10:00.5 | menu, briefing (Level 9, City), **demo 2**, Ignatius, 93.5 s |
| 10:11.6 | 12:00.0 | menu, briefing (Level 15, Bloomsbury), **demo 3**, Nadia, 60.9 s |
| 12:11.1 | 13:38.4 | menu, briefing (Level 4, Thames Tunnel), **demo 4**, Ignatius, 39.9 s |
| 13:49.4 | 15:23.2 | menu, briefing (Level 13, London Zoo), **demo 5**, Nadia, 46.4 s |
| 15:34.1 | 18:04.6 | menu, briefing (level 14, Marylebone), **demo 6**, Ignatius, 104.5 s |
| 18:15.5 | 18:40.8 | the title menu: this countdown plays the intro |
| 18:46.4 | 23:48.9 | the intro from the Kalisto logo on, and the title picture, again; no Sony credit |
| 24:01.4 | 28:00.1 | the same loop again (the recording ends in demo 2) |

* **Six demos, then the intro**, with the heroes of the level table, as in Europe and Germany.
* **The loop takes 18 min 30.0 s** from one Kalisto logo to the next. The second time round every
  scene up to the first briefing starts on time to a tenth of a second; from the first demo on it
  runs about half a second early, because the black gap before that demo is 0.7 s instead of
  1.2 s. The gaps before the demos vary from 0.7 to 1.5 s. HYPOTHESIS: loading times on the
  emulated CD depend on where its head was.
* **Japan's changeovers are slower**: the briefings stay 11–12 s (Europe and Germany 6.5–7.7 s)
  and the black gaps around the menu last about 9 and 11 s (Europe and Germany about 5 and
  6.5 s). HYPOTHESIS: unpacking Japan's RS-packed level files while the briefing shows.
* **Japan's briefings add the level number** to the place name. Marylebone's reads "level 14",
  with a small l (B39). The numbers are not stored as text in Japan's files, so they are
  probably part of the briefing pictures (HYPOTHESIS).

### How fast the demos run (all four PS1 captures)

A demo replays its recording exactly: the game clock advances by the clock step stored in each
recorded step, not by real time (`GetMyCurrentTime`, CONFIRMED in code;
[engine/game-flags.md](engine/game-flags.md), flag 0x20). So how fast it runs on screen depends
only on how fast the console draws. The same clock steps say how fast the game ran when the
recording was made (screen refreshes per game frame; the PS1 caps the game at 2 by `VSync(2)`,
[engine/timing.md](engine/timing.md)).

Frames played: the main line (Europe, Germany, Japan) ends a demo before its recording runs
out. Once the end marker is within the next 10 steps, the 30-frame fade starts, and the level
ends with the fade (`GT_PlayDemo_End`, CONFIRMED in code). The USA plays every step, then fades.
The pace on screen is the visible length (black to black) × the refresh rate ÷ the frames
played. Black detection misses the darkest start and end of each demo (up to about 2 s), so
values a little under 2.00 mean the game ran at the cap all the time.

| Version | Demo | Frames played | Pace when recorded | Pace in DuckStation |
|---|---|---:|---:|---:|
| USA | Highgate Cemetery | 1,701 | 2.24 | 2.06 |
| USA | City | 2,275 | 2.51 | 2.11 |
| USA | Bloomsbury | 1,674 | 2.37 | 2.05 |
| USA | Thames Tunnel | 1,293 | 2.31 | 2.08 |
| Europe = Germany | Highgate Cemetery | 1,981 | 2.38 | 2.19 / 2.20 |
| Europe = Germany | City | 1,842 | 2.21 | 2.00 / 2.00 |
| Germany | Bloomsbury | 1,522 | 2.11 | 1.99 |
| Germany | Thames Tunnel | 1,179 | 2.11 | 1.93 |
| Germany | London Zoo | 1,552 | 2.03 | 1.98 |
| Germany | Marylebone | 2,469 | 2.06 | 1.97 |
| Japan | Highgate Cemetery | 1,621 | 2.82 | 2.57 |
| Japan | City | 2,564 | 2.40 | 2.18 |
| Japan | Bloomsbury | 1,420 | 2.83 | 2.57 |
| Japan | Thames Tunnel | 1,074 | 2.36 | 2.22 |
| Japan | London Zoo | 1,205 | 2.74 | 2.30 |
| Japan | Marylebone | 2,978 | 2.34 | 2.10 |

* **In DuckStation every demo ran faster than it was recorded**, by 2 to 19 %. The smallest
  differences are Germany's last four demos, whose recordings were already made close to the cap
  (2.03–2.11). In Europe and Germany the game stays at its cap (25 frames a second) through
  every demo except Highgate Cemetery.
* At the cap an NTSC frame has 33 ms against 40 ms in PAL, so the USA and Japan fall below their
  cap more easily. Japan's demos run the slowest of all; its recordings were also made at the
  slowest pace (2.34–2.83). HYPOTHESIS: Japan's later level data or program asks more of the
  console.
* HYPOTHESIS, two explanations, not yet told apart: the recordings were made on slower hardware
  or builds (development kits, debug code), or DuckStation draws faster than a real PlayStation
  (emulators often show less slowdown than the console).
* **What this means for step 6** (checking the PC against the captures): until a real console is
  timed, these captures are a reference for content, scene order and the menu waits, but **not
  for frame pacing in busy scenes**. And a demo restored on the PC would replay its game time
  exactly but run as fast as the PC draws, so it needs the frame cap (B26) first (HYPOTHESIS
  until run).
