# The CD music (PC, `NC.EXE` 1.0)

Phase 3, plan step 5, "music from files", 2026-12-06. Sources: `NC.EXE`'s machine code (the Ghidra
export with the developers' routine names; the raw instructions read with capstone), the PC CD
image (`win_iso`) and the PS1 USA disc (`ps1_usa`). How the port plays the music from files is in
[../PROXY.md](../PROXY.md), "`[music]`: the CD music from files".

Labels: **CONFIRMED in code** = read from the machine code; **CONFIRMED as data** = read from the
program's tables; **CONFIRMED by running** = seen in a run; **HYPOTHESIS** = a reasoned guess that
still needs a test.

## Short answer

* The PC plays its music from the **audio tracks of its CD**, by sending text commands to the CD
  audio device of Windows' MCI (`mciSendStringA`). The tracks are the PS1 USA disc's
  ([../INVENTORY.md](../INVENTORY.md) §4.6 and §6.4). CONFIRMED in code.
* **Without the audio CD in a drive there is no music** for the whole session: the device does not
  open, and the game marks its CD music as off. CONFIRMED in code and by running (R07; run
  "no CD 1", [../PC_RUNS.md](../PC_RUNS.md)).
* The game **loops a track itself**: after each play command it sets a Windows timer to the track's
  length, and the timer plays the track again. CONFIRMED in code.
* The music volume is **only an on / off switch** on the PC, and the volume fades of the PS1 code
  do nothing. CONFIRMED in code.
* **Resuming restarts the track** from its beginning, and the game pauses and resumes its music
  whenever its window loses and gets back the focus. A track meant to play once (a level-end
  stinger) that is paused and resumed then **loops for ever**. All CONFIRMED in code; not yet seen
  in a run (section 4).
* The **title menu plays track 6** (`GOTHIK5`), from the title picture on, until a film or a
  level stops it; a level plays its track from the level table (the first level, Chelsea:
  track 2). CONFIRMED in code and by running (section 6). This corrects an earlier note of this
  file, that the title had no CD music.
* The game's **normal quit stops the music but never closes the CD device**; Windows closes it
  when the program ends. CONFIRMED in code and by running (section 1, "Who calls them").

## 1. The routines (CONFIRMED in code)

LibSys's Windows layer (`LSYS_`, `LSI_`, `LS_`):

| Address | Name | What it does |
|---|---|---|
| 0x45A710 | `LSYS_InitCDSystem` | sends `open cdaudio wait`, with an answer buffer of 256 bytes and the game's window. If that fails, the CD music stays off for the whole session (`[0x946F60]` = 0). Otherwise it keeps the device number (`atoi` of the answer, `[0x5B691C]`) and sends `set cdaudio time format milliseconds` |
| 0x45A840 | `LSYS_PlayCD` (ecx = track, edx = play count) | stops the loop timer; `status cdaudio length track N` gives the length, `status cdaudio position track N` the start; sends `play cdaudio from START to START+LENGTH ` (with a space at the end; no `notify`, no `wait`). If the play works, it keeps the track (`[0x5B6910]`) and count − 1 (`[0x5B690C]`); if that is not 0 it sets a timer (number 0xFADA0, on the game's window) to LENGTH milliseconds; it marks the music as playing (`[0x5B6918]`). **Count 0 = for ever**: count − 1 never comes back to 0 |
| 0x45A810 | (the timer's routine) | stops the timer and calls `LSYS_PlayCD` with the kept track and count |
| 0x45A9A0 | `LSYS_StopCD` | `stop cdaudio` |
| 0x45A9F0 | `LSYS_PauseCD` | `pause cdaudio`; marks the music as paused (`[0x5B6914]`) |
| 0x45AA40 | `LS_ResumeCD` | only if paused: clears the mark and jumps to `LSYS_PlayCD` with the kept track and count, so the track **starts again from its beginning** |
| 0x45AA80 | `LSYS_ShutCDSystem` | `close cdaudio` |
| 0x45A780 | `LSYS_SetCDVolume` | `setaudio cdaudio volume to %d`: **never called** |
| 0x45A7D0 | `LSI_CDStatusMode` | never called; always returns 0 |
| 0x45AAC0 | `WIN_EventCD` | the window procedure's handler for `MM_MCINOTIFY`: stops the music when MCI reports a failure (`MCI_NOTIFY_FAILURE`), nothing else. No command asks for a notification, so it never runs. This corrects a HYPOTHESIS of [pc-system.md](pc-system.md), that it started a track again at its end: the timer does that |

The game's PS1-style calls on top of them:

| Address | Name | What it does |
|---|---|---|
| 0x452AF0 | `CdPlay` (the PC's stand-in for the PS1 library call) | keeps the track (`[0x4C0E88]`) and whether it plays once (`[0x5B25B8]`, mode 1); calls `LSYS_PlayCD` (count 1 or 0) only while the music volume is above 0x20 |
| 0x449E30 | `BN_SetCDVolume` | puts the music volume, 0 to 0x80, into `[0x4C0310]`. Below 0x20 it stops the music; going from below 0x20 to above it plays the kept track again. So the volume is an on / off switch, and the Options menu offers Music On / Off only ([menus.md](menus.md) section 6) |
| 0x411FB0 | `StartCDDA` | tracks 11 to 25 (the `END` stingers) play once (mode 1), every other track for ever (mode 2) |
| 0x411F40, 0x452AD0 | `SetCDDAVolume`, then `SpuSetCommonAttr` (PC) | the PC's `SpuSetCommonAttr` writes the two CD volume values into `[0x58E174]` and `[0x5A24E8]`, which nothing reads. So the fades of `play_track_trap` (0x426D20, in steps of 4) do nothing on the PC |
| 0x436640 | `set_options_menu_track` | the hidden track chooser of the pause options (switched on by a cheat, [cheats.md](cheats.md)): the track into the entry (+0xE), track − 2 into `[0x4BB8D0]` |

Who calls them (CONFIRMED in code):

* `load_ffcd_file`, which loads a level, starts its music: track 6 when bit 2 of the game's status
  word (the word `[0x4C00D0]` points to) is set, otherwise the track of the level table (below).
  `set_main_menu` sets that bit (0x42726F), so the title menu, which is loaded like a level, plays
  track 6;
* `play_track_trap` changes the track inside a level (the boss themes, the stingers);
* `BN_PlayMovie` and `PCopen` stop the music before a film;
* the pause and its end pause and resume it;
* `LSI_Startup` opens the device.
* `LS_ShutDown` would close it (`LSYS_ShutCDSystem`: `stop`, then `close`), but it runs only when
  the start fails (no 16-bit display mode, or `BN_Main` gives up) or when a quit request finds no
  quit routine set (`LSYS_UpdateEvent`). The normal quit is `BERLIN_ShutDown` (0x449A40), called
  when the game's main loop (`PSX_main`) returns or from `DrawSync`. It sends `stop cdaudio`,
  saves the settings, releases the joysticks and jumps to `LS_Exit`, which ends the program.
  Nothing there closes the device; Windows' MCI closes it when the program ends. Seen in run
  "music 2" (section 6): `stop`, then the settings written, then the end, with no `close`.

## 2. Which track plays where (CONFIRMED as data)

Each level has a row of 12 bytes in the table at 0x4B61B4 (the music byte at +10, the stinger at
+11, so the music of level L is the byte at 0x4B61BE + 12 × L; the level number is the word at
`[0x4D0C78]`). On the CD, tracks 2 to 6 are `GOTHIK1`–`5`, 7 to 10 `BOSS1`–`4` and 11 to 25
`END1`–`15` ([../INVENTORY.md](../INVENTORY.md) §4); 26 (0x1A) means none: the PC CD has no
track 26.

| Level | Music | Stinger | | Level | Music | Stinger |
|---|---|---|---|---|---|---|
| 0 | 2 `GOTHIK1` | 11 | | 11 | 5 `GOTHIK4` | 20 |
| 1 | 4 `GOTHIK3` | 12 | | 12 | 2 `GOTHIK1` | 21 |
| 2 | 7 `BOSS1` | none | | 13 | 6 `GOTHIK5` | 22 |
| 3 | 2 `GOTHIK1` | 13 | | 14 | 5 `GOTHIK4` | 23 |
| 4 | 3 `GOTHIK2` | 14 | | 15 | 4 `GOTHIK3` | 24 |
| 5 | 5 `GOTHIK4` | 15 | | 16 | 9 `BOSS3` | none |
| 6 | 6 `GOTHIK5` | 16 | | 17 | 2 `GOTHIK1` | none |
| 7 | 4 `GOTHIK3` | 17 | | 18 | 2 `GOTHIK1` | 25 |
| 8 | 5 `GOTHIK4` | 18 | | 19 | 10 `BOSS4` | none |
| 9 | 3 `GOTHIK2` | 19 | | 20 | 10 `BOSS4` | none |
| 10 | 8 `BOSS2` | none | | | | |

## 3. The commands, in the order the game sends them (CONFIRMED in code)

```
open cdaudio wait                          answer: the device number
set cdaudio time format milliseconds
status cdaudio length track 2              answer: the track's length, in ms
status cdaudio position track 2            answer: where it starts on the disc, in ms
play cdaudio from 1107613 to 1499346       (START, START + LENGTH; the game adds a space)
pause cdaudio | stop cdaudio               (pause; a film; a level's end)
close cdaudio                              (only if the game ends through LS_ShutDown: section 1)
```

The numbers are those of the disc our DLL acts as (section 6); a CD in a drive answers from its own
table of contents.

## 4. Faults of the original

All CONFIRMED in code unless marked; each is in [../BUG_LIST.md](../BUG_LIST.md).

1. **No CD, no music** (R07). The game needs the audio CD in a drive for the whole session.
2. **The music volume is on / off only**, and the PS1 code's music fades (`play_track_trap`) are
   lost: the PC's stand-in for the PS1 sound library stores the volume where nothing reads it.
   (The fades: fixed in the port, `music_fades`; the slider: `music_volume`, 2026-12-12.)
3. **Resuming restarts the track** from its beginning (`LS_ResumeCD` plays it again). The game
   pauses and resumes the music with its pause menu, and also whenever its window loses and gets
   back the focus ([pc-system.md](pc-system.md), "The window procedure"), so every switch to
   another program and back starts the level's music over. HYPOTHESIS: the PS1 goes on from the
   place it paused (not compared). (Fixed in the port, `music_resume`, 2026-12-12.)
4. **A paused stinger loops for ever.** A track that plays once is kept with a count of 0, and
   resuming it plays it again with that count, which means "for ever". So switching away and back
   while a stinger plays (or pausing then) makes the stinger repeat until the next track. Read
   from the code; not yet seen in a run. (Fixed in the port, `music_resume`, 2026-12-12.)
5. **A loop includes the silence between the songs.** The game plays a track from its start to
   the next track's start, as the CD's table of contents gives them, and loops by playing it
   again. On the PC CD about 6 s of digital silence (452 sectors) separates the songs (measured
   in the image), so each loop had about 6 s of silence, at its end or at its start. Which one is
   not known: the image's cue sheet was rebuilt in 2011 and its track starts are wrong
   ([../INVENTORY.md](../INVENTORY.md) §4.6). HYPOTHESIS, also, that a 1997 drive added a seek
   pause of its own at each restart (not measured).

## 5. The port: the music from files

The port's `WINMM.dll` answers the commands for `cdaudio` itself and plays the tracks from WAV
files, `MUSIC\track02.wav` to `track25.wav` in the game folder (`music.c`; set-up, settings and log
lines in [../PROXY.md](../PROXY.md)). `NC.EXE` is not changed: it sends the same commands and gets
the answers a CD drive would give. The files come from the user's PS1 USA disc, whose tracks 2 to
25 are the same recordings as the PC CD's, from a clean copy
(`tools/port/test_install.py music`).

It acts as a disc with the PC CD's layout: track 1, the data track, as long as the PC CD's (82,921
sectors of 1/75 s, so 1,105,613 ms: the image's track 2 starts at 18:25:46), then the audio tracks
one after the other, each as long as its file. Times count, as MCI's do, from 2 s before track 1,
so track 2 starts at 1,107,613 ms.

**The loops have almost no gap.** The files hold the songs only: on the PS1 USA disc each audio
track starts with a 2 s lead-in of silence (index 0 in its cue sheet), and Phase 1's extraction
took each track from the music's start (index 1). Measured in the 24 files (CONFIRMED,
2026-12-06): at most 45 ms of digital silence at a start (2 to 3 ms for the five `GOTHIK` songs) and
15 ms at an end; the last moments below −60 dB last under 0.2 s, except `GOTHIK2` (track 3),
which fades out over its last 2.1 s. So a loop in the port follows on almost at once, where the
original paused for about 6 s (fault 5). Phase 3 keeps it that way; whether to put a pause back
is a Phase 4 question.

## 6. Checked by running

The runs used the port's DLL with the music files (`[music]` on) and the test install under
dgVoodoo2 in a window. This PC has no CD drive. Each run was started through Explorer.
`run_game.py --press` pressed keys in the game's own key state. `loopback.exe` recorded the PC's
sound, and `soundcheck.py` found the music files in the recording
([../TOOLS.md](../TOOLS.md)). The run log is in [../PC_RUNS.md](../PC_RUNS.md). The music player
was first checked outside the game, with the commands exactly as `NC.EXE` sends them
([../PROXY.md](../PROXY.md), section 4).

**Run "music 1"** (`win_iso_music_01`, 2026-12-06). Return was pressed every 0.5 s until the first
play command, then the game was left alone until 240 s.

* The DLL opened the device from the files at 0.1 s: "tracks 2 to 25 ... (24 files, 44100 Hz,
  16-bit, stereo, 46:51 in all)".
* The presses skipped the logo film and the intro, so the title picture came at 5 s (116 s
  without presses).
* The title played **track 6** (`play cdaudio from 2693092 to 2889638 `) three times: from 5.0 s,
  109.8 s and 215.8 s. Each time, the title menu ran out after 1.7 s (B26), the intro film began,
  and the game stopped the music (`stop cdaudio`) after 5.5 s, 6.7 s and 6.5 s.
* The recording has `track06.wav` at each of those three places, with a correlation of 1.00.
* The close request during the intro was ignored, as in every film (PC_RUNS.md, finding 7). The
  game was ended by force at 256 s, so its log has no call counts.

**Run "music 2"** (`win_iso_music_02`). Return was pressed every 0.5 s until the second play
command, then nothing until 150 s.

* The title played track 6 from 3.8 s.
* The 18 presses went through the title menu and the character screen ("Character Selected:
  Ignatius", the default) to the first level, Chelsea. At 11.1 s the game stopped track 6. At
  11.9 s it played **track 2** (`play cdaudio from 1107613 to 1499346 `), level 0's entry in the
  level table (section 2).
* In the recording, `track06.wav` plays from 4.242 s and `track02.wav` from 12.312 s. All 14 pieces
  the recording reaches (0:01 to 2:15 of the file) sit in place to within 0.1 ms. So the music played
  at its true speed, without a break, for the 2:18 until the quit. The correlation is 0.69 to 1.00,
  lower where the level's own sounds play over the music. The first zombie knocked the hero down at
  about 30 s, and the music went on.
* In the recording, both plays come 0.42 to 0.43 s after the log's times (0.95 s in run 1). That
  is the recorder's head start (0.48 s here, 0.82 s in run 1) plus Windows' sound delay, less the
  DLL's own late start. HYPOTHESIS for the split between these.
* At 150.2 s the run asked the game to quit. It quit within 0.6 s, with exit code 0: `stop
  cdaudio`, the settings written, the end, and no `close cdaudio` (section 1). It made 10
  `mciSendStringA` calls in all.
* The recorder reported two discontinuities, both at 61.6 s. The music's pieces before and after
  that moment sit in place to within 0.1 ms, so no sound worth measuring was lost.

**Run "music 3"** (`win_iso_music_03`). UP was pressed every 0.5 s for 360 s. Any key restarts
the title menu's countdown, so the menu stayed up and its track kept playing.

* UP does not skip the films. The title came after the logo film and the intro, at 117.0 s, and
  played track 6.
* **The loop works.** At 313.515 s the game's timer fired and sent the same three commands again,
  and the track played again from its start. That is 196.547 s after the first play command, and
  the track lasts 196,546 ms. In the recording, the first play covers the whole file at its exact
  speed: all 20 pieces sit in place to within 0.1 ms. The second play starts 20 ms after the first
  one's end, so the loop has no gap worth hearing. On the original CD there was about 6 s of
  silence (fault 5).
* The loop's `play` command took **156 ms** to return (313.515 to 313.671 s in the log), though
  its sound started at once. The game waits for each command, so its picture stood still for that
  long. Outside the game the same three commands take under 2 ms each time (`proxytest`, the
  game's loop timed). Run "music 4" timed each step (below).
* Another program had the focus for the whole run, so the game never paused its music. Its own
  sounds were missing from the recording: the films' stretches are digital silence. HYPOTHESIS:
  the game's DirectSound sounds are muted while another program has the focus, as DirectSound
  does by default. Our music goes through `waveOut` and is not muted.
* At 360 s the close request quit the game normally (exit code 0).

**Run "music 4"** (`win_iso_music_04`). As "music 3", with a build of the DLL that timed each
step of the commands (not kept). This time the game had the focus.

* The title came at 117.3 s. The loop came at 313.9 s, again exactly one track length later.
* **The loop's three commands took 12.4 ms**: 10.1 ms to stop the old play (Windows'
  `waveOutReset` while its last buffers still sound), 2.2 ms to read the track's start and queue
  the first four buffers, and almost nothing for the rest. The first play, from silence, took
  1.1 ms. The quit's `stop` took 3.6 ms, and the `open` at start 24 ms (all 24 files read, the
  sound output opened).
* In the recording the new play starts **13 ms** after the old one's end, which matches the time
  the command took. The first play again covers the whole file with every piece in place.
* So with the focus, a loop holds the game up for about 12 ms, less than one frame at 60 frames a
  second. Run 3's 156 ms came while the game ran without the focus. Its cause is not known.
  HYPOTHESIS: a program in the background gets the processor or the disk later.

**Not yet seen in a run:** the pause menu's pause and resume (fault 3), a stinger (fault 4), a boss
theme, and a change of track inside a level.

**Runs "music resume 1" to "5"** (2026-12-12; details in [../PROXY.md](../PROXY.md), `music_resume`
and `music_fades`): a switch to another window and back. Without the fix the level's song started
over (fault 3, CONFIRMED by running); with `music_resume` it went on from the place it paused
(CONFIRMED in the log and the sound recording). With `music_fades` the songs fade in after the
LOADING screen and out with the screen (fault 2), and start from their beginning when the picture
comes, as on PS1 Europe.
