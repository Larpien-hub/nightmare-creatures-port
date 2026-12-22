# Phase 3 report (2026-12-11)

> **Phase 3 closed on 2026-12-11**: the user approved it ("Approve, start Phase 4", section 8),
> with the open items of section 6 carried into Phase 4. The rest of this report is unchanged.

Labels as everywhere in `docs/`:
* **CONFIRMED**: in code, as data, or by running the game;
* **HYPOTHESIS**: a reading still to check.

Unlike Phase 2, "by running" now means the real game: `NC.EXE` 1.0 from the CD, started on this PC
(Windows 10, not elevated), recorded with picture and sound, and compared with the PS1 captures.

## 1. In short

* **The base runs on Windows 10 without its CD, without administrator rights and without the
  setup program**, through our own `WINMM.dll` in the game folder. `NC.EXE` itself is unchanged
  on disk: every fix is a patch in memory, each switchable in `ncport.ini`, each checking the
  bytes it replaces first.
* **It runs at the consoles' speed.** The players' most common complaint ("runs too fast", B26)
  is fixed. So is the uneven game clock (B01). The game draws 30.00 frames and counts 60.00
  clock steps a second, as the US PlayStation does (CONFIRMED by running, in the menu and in
  level 1).
* **It runs on Linux through Wine 10**, with a one-click launcher. As the brief asks, to be
  honest: this is a compatibility layer, not a native Linux program. On this PC's WSL it runs at
  full speed only with the game's software renderer, because that WSL has no hardware OpenGL
  (section 4).
* **Against the captures**: the films and the title menu's timing now match the consoles. Some
  differences remain (fades, when the title music starts), and level speed cannot be compared yet
  (section 5).

## 2. What the brief asked, and where it stands

| The brief (Phase 3) | Status | Where |
|---|---|---|
| Windows 10/11: graphics API wrapper | **Done**: dgVoodoo2 in a window (**correction 2026-12-18:** with dgVoodoo2's default `AppControlledScreenMode = true` the game had in fact taken exclusive 640 x 480 full screen; `test_install.py` now writes `false`, renderer.md 8.3), Direct3D, 640 × 480 to 1024 × 768. Windows' own DirectDraw in full screen ("run 3") **not run**: it waits for your word | [PC_RUNS.md](PC_RUNS.md) |
| installer and registry assumptions | **Done**: no CD (`no_cd`), no setup program (`direct3d_default`), settings in `HKEY_CURRENT_USER` (`settings_per_user`). The install is laid out by `test_install.py` from your own CD files; the original installer is not run | [PROXY.md](PROXY.md) |
| timing | **Done**: `game_clock` (B01), `frame_cap` (B26, B46) | [PROXY.md](PROXY.md), [engine/timing.md](engine/timing.md) |
| audio | **Done**: the CD music from files (`music.c`, from your own disc's tracks), loops and stops as the game asks; the game's own sounds through DirectSound unchanged | [engine/cd-music.md](engine/cd-music.md) |
| resolution | **Done**: `video_modes` (R04: cards with 2 GB or more; B28: the saved mode drifting after a crash). Widescreen is Phase 6 | [PROXY.md](PROXY.md) |
| no admin rights needed | **Done**: settings per user, saves in `Saved Games\Nightmare Creatures` (`saves_per_user`), old ones copied once | [formats/saves.md](formats/saves.md) |
| Linux through Wine or Proton, one-click launcher, honest that it is a compatibility layer | **Done with Wine 10** (`port/linux/ncport.sh`); Proton not tried | [LINUX.md](LINUX.md) |
| Verify against reference captures that it plays exactly like the original | **First pass done**: what can be compared matches or is listed as a difference. "Exactly" is **not yet shown** for gameplay in a level (section 5) | [CAPTURES.md](CAPTURES.md) |

## 3. The port's patches

All in `port/src/winmm/`, on by default, each with its own line in `ncport.ini` (CONFIRMED by
running unless marked):

| Patch | What it fixes |
|---|---|
| `registry_log` | (watch only) logs every registry call |
| `no_cd` | the CD check, and the films from the game folder |
| music (`[music]`) | the CD audio, answered from `MUSIC\trackNN.wav` (R07) |
| `settings_per_user` | settings in `HKCU`; the six binary values stored as `REG_BINARY` (B45) |
| `saves_per_user` | saves in a folder of the user's (a save written by the game: not seen yet) |
| `game_clock` | 60 even clock steps a second, as on the consoles (B01) |
| `frame_cap` | at most 30 frames a second, as the PS1's `VSync(2)` (B26; lost menu presses B46) |
| `video_modes` | video memory read unsigned (R04), the saved mode kept (B28) |
| `direct3d_default` | Direct3D without the setup program's `HAL\EnableHAL` |

* **Bugs fixed in the port**: B01, B26, B28, B45, B46 and the players' reports R04, R07. Running
  without the CD and the setup program also removes start-up problems listed in BUG_LIST
  section 3.
* **New bugs found in Phase 3**: B39–B46 (8). Of these, B45 and B46 are fixed. B40 (losing the
  focus can end the game), B41 (registry overflow, latent) and B42–B44 (music volume and pause)
  are open for Phase 4. The list now has 46 bugs and 11 players' reports.
* **Tests**: `proxytest.exe` checks the DLL outside the game (142 checks, all pass on Windows).

## 4. Linux

From [LINUX.md](LINUX.md), tested in WSL 2 (Ubuntu 26.04) with Wine 10.0 on 2026-12-11:

* The same game folder runs. Our DLL applies every patch, and the films, music, menus, saves
  folder and level 1 work (CONFIRMED by running).
* **Software renderer**: 30.00 frames, 60.00 clock steps a second, at 320 × 240.
* **Direct3D**: 2.75 frames a second. This WSL gives every Linux program only Mesa's software
  OpenGL, and its GPU driver fails to start on either card. HYPOTHESIS: on a Linux install with
  a normal GPU driver Direct3D runs at full speed. **Not tested**, and it is the most important
  open Linux check.
* dgVoodoo2 crashes under Wine; the launcher uses Wine's own DirectDraw.
* Wine itself was installed with your approval, from Ubuntu's archive with apt's signature checks.
  WSL has no network connection on this PC, so the files came through Windows (LINUX.md
  section 5).

## 5. Against the reference captures

Captures: all four PS1 discs hands-off (the whole attract loop each), the unpatched PC, and the
port with sound (`win_iso_handsoff_04`), side by side in `tools/viewers/captures.html`.

| What | Unpatched PC | The port | PS1 |
|---|---|---|---|
| films (publisher, Kalisto, intro, title) | | the same lengths, within 0.06 s | |
| title menu before the attract loop goes on | 1.7 s | **24.7 s** | 25.3 s (NTSC), 30.3 s (PAL): 750 frames on all |
| menu fades | 0.05 s | 0.4 s, even steps | about 0.7 s, slow then fast |
| title music | | starts on the title screen | starts with the menu |
| attract demos | none | none | 4–6 demos |

* **Matches**: the films, and the menu countdown now counts the consoles' 750 frames at the
  consoles' rate.
* **Differences, to decide in Phase 4**: the fade shape (HYPOTHESIS: the PC lacks the PS1's
  subtract blending, B35); when the title music starts; the missing attract demos.
* **Not comparable yet**: game speed and feel inside a level. The exact test would be the PS1's
  attract demos, which replay recorded input. But the PC's level files are Europe's with the
  recordings cut out, so putting them back is Phase 4 donor work. Until then, the port's speed is
  measured (30 / 60 a second) but not compared frame by frame with a PS1 level.

## 6. Not done, and open

1. **Windows' own DirectDraw in full screen ("run 3")**: waits for your word.
2. **A game pad**: the brief's Phase 3 plan noted "a modern pad must at least work". No pad was
   connected in any run: the game found none (joypads 0–4 answered error 165). Not tested.
3. **A save written by the game**, and the quit through its own menu: the saves redirect is
   confirmed for reading and copying only.
4. **B40** (losing the focus) on purpose; the music's pause and resume; stingers and boss themes.
5. **Linux on a real GPU**, and Proton.
6. Smaller items:
   - `[video] crash_fallback=1` in the game;
   - an install path over 240 characters (`no_cd`);
   - the music's CD fallback;
   - the fade code read in the PC program.

## 7. How it was done (for the record)

* Tools new in Phase 3:
  - capture: `duckstation_setup.py`, `ps1_capture.py`, `winkeys.py`, `contact_sheet.py`,
    `timeline.py`, `scene_index.py`, `soundcheck.py`, `loopback.c` (sound recorder) and the
    side-by-side viewer `captures.html`;
  - PC: `test_install.py` (lays out the game from your CD files, puts the DLL in place, shows
    the state), `run_game.py` (starts, records with sound, presses keys only in the game's own
    key state, closes), `regprobe.c`, `winekeys.c` (keys inside Wine);
  - the port: `port/build.py`, the DLL sources, `proxytest.c`, `port/linux/ncport.sh`.
* Docs new in Phase 3: `CAPTURES.md`, `PC_RUNS.md`, `PROXY.md`, `LINUX.md`, `engine/cd-music.md`,
  `engine/timing.md`, and the scene lists in `docs/captures/`.
* Nothing in `originals/` changed: verified on 2026-12-11 (589 files, 0 problems). Game data,
  captures and the test install stay out of git.
* System changes, each with your approval:
  - the disc image mounted for the first runs;
  - the game's key in your user's registry;
  - Wine and `mesa-utils` in WSL's Ubuntu (Wine prefix `~/.wine-ncport`).

## 8. What you are asked to approve

1. **Phase 3 as it stands**, with the open items of section 6 carried into Phase 4 (or done first,
   if you prefer: run 3 and a pad test are short).
2. **Then Phase 4**: the best of every version, bug fixes and regional variants, one item at a
   time, each tested against the captures and committed. Proposed first steps:
   1. put the attract-demo recordings back from PS1 Europe, so that level speed can be compared
      exactly (section 5);
   2. the open PC bugs B40–B44;
   3. the content selector and the regional options (Japanese railings, German black blood),
      as the brief asks.
