# Videos: PC `CRH/*.CRH` and PS1 `MOVY/*.STR`

Status labels: **CONFIRMED** = read from the code (PC `NC.EXE` with its debug names; PS1 programs
by their strings) and checked on the files; **CONFIRMED as data** = measured on the decoded
frames or sound; **HYPOTHESIS** = interpretation still to test.
Tools: `tools/formats/video.py` (`info`, `export`, `frame`, `compare`) and
`tools/formats/video_quality.py` (`stats`, `pictures`, `sound`, `stills`: the quality
measurements below); viewers: `tools/viewers/videos.html` (all versions of one video side by
side, synchronised, frame steps) and `tools/viewers/video_quality.html` (the same frame in each
version, magnified, with its measurements). The decoded previews are game data: they stay in
`work/viewers/videos/` and are never published.

## Summary

* The game has four videos: the Activision logo, the intro, the ending and the game-over clip.
  PC and PS1 show the same footage, all at **320 × 240, 15 frames per second**. (CONFIRMED)
* **PS1** (`STR`): Sony's standard MDEC video with XA ADPCM sound (18,900 Hz stereo, one sound
  channel per file); ffmpeg reads the raw-sector files directly. (CONFIRMED)
* **PC** (`CRH`): Kalisto's **own codec**, fully decoded here: three 5-bit picture planes
  compressed with an LZ scheme against the previous frame, a per-block colour model, and
  22,050 Hz stereo sound in a 2:1 delta code. (CONFIRMED: all four files parse to their last
  byte, every plane stream is consumed exactly, the pictures match the PS1 frames)
* **Regional content**: the **Japanese intro is 4 min 55 s instead of 1 min 36 s**: it adds a
  roughly 3-minute **illustrated prologue**, then shows the same cinematic frame for frame but
  re-encoded **much brighter**, with Japanese subtitles burned in and another title card. The
  Activision logo exists only on the USA PS1 disc and the PC.
* **PC differences**: the game-over clip lacks the PS1's white flash and its black tail; the
  intro's timing differs slightly and the PC intro is **graded brighter** (the Western PS1 intro
  is the darkest copy of all).
* **Quality** (Phase 2, [below](#quality-phase-2)): the **PS1 pictures are the best** (24-bit
  colour against the PC's 5 bits per channel, finest MDEC settings, no visible colour blocks);
  the PC also lowers the saturation when showing them. Sound: no clear winner by measurement.
  (CONFIRMED as data; the intro's intended brightness is a HYPOTHESIS)
* **N64**: no videos. It plays the intro and the ending as **scenes in the game engine** (map 22
  and map 19) with a page of story text, and shows a story page before every level
  ([below](#n64-scenes-and-story-pages-instead-of-videos)). (CONFIRMED as code)

## The files

| Video | PC | PS1 USA | PS1 Europe / Germany | PS1 Japan |
|---|---|---|---|---|
| Activision logo | `ACT.CRH` 222 frames, 14.8 s | `ACTI.STR` 222 frames | – | – |
| intro | `INT.CRH` 1,448 frames, 96.5 s | `NITEDEF.STR` 1,447 frames | same pictures as USA | `NITEDEF.STR` **4,428 frames, 295 s** |
| ending | `END.CRH` 675 frames, 45 s | `NCEND.STR` 675 frames | same as USA | same except the final title card |
| game over | `GO.CRH` **120 frames**, 8 s | `OVER.STR` 135 frames, 9 s | same as USA | same as USA |

"Same pictures" = every frame equal in the comparison fingerprints (40 × 30 brightness grid).

## When the games play them (CONFIRMED in the PC code; PS1 from program strings)

* PC `PSX_main` plays `act.crh` first. `BN_PlayMovie` returns 1 only if the video ran to its end;
  that value is stored in `game_pref+0x24`, where 1 means "play the intro next". So **skipping
  the logo also skips the intro** (and a missing `act.crh` would too).
* `play_this_stream` keeps the PS1 program names: `\STREAM1.EXE;1` → intro (1),
  `\STREAM2.EXE;1` → ending (3), `\STREAM3.EXE;1` → game over (4); `PSX_main` then plays
  `int.crh`, `end.crh` or `go.crh`.
  * intro: after the logo, and from the title menu (`set_main_menu`) after a countdown of 750
    menu frames without input. The PC plays the intro every time the countdown runs out; PS1
    Europe first plays six attract demos, one per countdown, and the intro only after the sixth
    (CONFIRMED in code; on PS1 Europe the 30 s countdown and the first two demos also CONFIRMED
    by running; `docs/engine/game-flags.md`, "When the attract demo starts");
  * ending: when the level counter passes the last level (with the three cheat unlocks,
    `docs/engine/cheats.md`);
  * game over: when a game ends in defeat (`game_back == 2`).
* PS1: `PSX2.EXE` starts the separate programs `STREAM1.EXE` (USA: `ACTI.STR` and
  `NITEDEF.STR`; elsewhere `NITEDEF.STR`), `STREAM2.EXE` (`NCEND.STR`) and `STREAM3.EXE`
  (`OVER.STR`). Every video file is played by its game: none is unused.
* The PC movie player switches to a 640 × 480 mode, draws each frame into a 320 × 240 bitmap and
  stretches it to the screen; when late it skips the colour step of up to 7 frames in a row;
  any key or joystick button ends the video.

## CRH format (CONFIRMED)

Code: `ReadEntete` (header), `LoadData` (reader thread), `DcompressAnim` / `CP_UnCompact` (frame
loop), `CP_UnCompressComposante` (planes), `LS_ConvertHSIOCPToBmapRgb` (colours),
`SEB_TraiteZikFlip` (sound, assembly), `CINE_SetMovieCorrection32K` / `CINE_ModifyRGB` (display
correction). Source folder in the debug names: `D:\berlin\ncmovie\` (`mymain.c`, `Stream.c`,
`Uncomp.c`, `Ocp.c`, `Getbit.asm`).

### Header (0x36 bytes, little-endian)

| Offset | Value | Meaning |
|---|---|---|
| +0x00 | 1 | version (HYPOTHESIS) |
| +0x02 | 22050 | sound sample rate |
| +0x06 | u32 | decoded sound bytes (= frames × 5,880 in ACT, END, GO; INT says 0.63 s more than it holds: HYPOTHESIS, the uncut sound track) |
| +0x0C, +0x0E, +0x10 | 4, 1, 2 | bytes per stereo sample, 1, **channels** (used for the sound chunk size) |
| +0x16, +0x1A | 88200, 16 | bytes per second, bits per sample |
| +0x2A | 3, 3, 4, 5 | unknown, not used by the player |
| +0x32 | u16 | number of frames |
| +0x34 | u16 | frames per second (15) |

`END.CRH` has further non-zero values in unused fields (+0x0A … +0x30) that look like leftover
sound bytes (encoder memory; HYPOTHESIS).

### Frames

Each frame: **sound chunk** (rate × channels / fps + 2 = 2,942 bytes), u32 picture size,
**picture**: u32 sizes of the H, S and I plane streams, the three streams, u32 size of the
colour-block data, the colour-block data (434 bytes).

**Sound** (`SEB_TraiteZikFlip`): s16 left and s16 right start values, then one delta byte per
channel for each of the next 1,469 samples (1,470 per frame = 1/15 s). A signed delta byte *a*
adds (*a* >> 1) × 16 when *a* is odd and (*a* >> 1) × 512 when *a* is even (fine and coarse
steps; 16-bit wrap). The game passes 0 to `LS_InitMovie`, which selects this "Flip" variant
(the other one swaps the channels).

**Planes**: three 320 × 240 byte planes, 5-bit values, stored as row pairs: pixel (x, y) is at
(y div 2) × 640 + 2x + (y mod 2). Each plane is a bitstream (bits from bit 0 upward of each byte,
fields read low bit first) decoded until 76,800 bytes are written:

| First bit | Then | Meaning |
|---|---|---|
| 0 | 13 bits: value (low 5) and count (high 8) | **run**: repeat the value |
| 1 | 1 bit source, 25 bits: offset (low 17) and count (high 8) | **copy** from the previous frame's plane (source 1) or from this plane (source 0) |

Two plane sets alternate, so "this plane" still holds the frame before the previous one beyond
the write position. The game copies 4 bytes at a time, then single bytes; overlapping copies
must be reproduced that way (`video.py` does).

**Colours** (`LS_ConvertHSIOCPToBmapRgb`; the developers call the planes H, S, I, but they are
not hue, saturation and intensity). The colour-block data is read with a second bit reader that
takes bits from bit 0 upward but builds values most significant bit first, so a byte reads
bit-reversed: block width and height (8 bits each: 20, 20), then per 20 × 20 block (16 × 12
blocks, rows first) **mode** (2 bits) and **a, b, c, d** (4 bits each). With

  rampA[k] = min(31, (k·a >> 3) + 2c) − 16,  rampB[k] = min(31, (k·b >> 3) + 2d) − 16,
  SA = clip(rampA[I] + S, 0, 31),  HB = clip(rampB[I] + H, 0, 31):

| Mode | Red | Green | Blue |
|---|---|---|---|
| 0 | HB | SA | **I** |
| 1 | SA | **I** | HB |
| 2 | **I** | HB | SA |
| 3 | block unchanged (keeps the previous frame's pixels) | | |

So one colour channel is stored directly and the other two as corrections to a straight-line
prediction from it, chosen per block. (The decompiler mislabels these branches; the mapping above
is read from the machine code: dispatch at 0x485972, shift arguments of the `MACRO` helper.)

**Display correction**: the 5-bit colour goes through a 64K table built by
`CINE_SetMovieCorrection32K`. With the settings the game passes (`LS_SetMovieCorrection(0, 0,
0)`), `CINE_ModifyRGB` converts each colour to hue / saturation / intensity, multiplies the
**saturation by 0.8** (the factor is called "gamma" in the code) and converts back. So the PC
shows its videos about 20 % less saturated than they are stored. `video.py` writes the stored
colours; the viewer's "PC display colours" box imitates the correction roughly (CSS).

## Version comparison (CONFIRMED by frame fingerprints and by eye)

Method: every frame reduced to a 40 × 30 brightness grid; versions aligned by dynamic programming
(each frame of one version mapped forward to a frame of the other; `video.py compare`).

* **Logo**: PC = PS1 USA, frame for frame.
* **Intro, PC vs PS1**: the same footage. Local timing differs (PC 1 frame longer; a slow, dark
  corridor shot runs about 2.5 s longer on PC and other shots are a little shorter). The PC intro
  is **graded brighter**: on the same pictures the PS1 USA brightness is the PC's raised to the
  power 1.29 (median brightness 5 against 17 on a 0–255 scale). It is not the 5-bit planes: in
  the other three videos the PC is 3–5 levels *darker* than the PS1. (CONFIRMED as data,
  [Quality](#quality-phase-2); this replaces the earlier guess that the planes caused it.) PS1
  USA, Europe and Germany: identical.
* **Intro, Japan**: the same opening shots and Kalisto logos (its frames 1–119 = USA 0–118, 93 of
  them bit-identical after decoding; the sound is identical for the first 6 s), then a **new
  illustrated prologue of about 3 minutes** (frames 136–3020): sepia, parchment-style drawings
  with Japanese captions and on-screen dates (1666 A.D., 1834 A.D.) telling the backstory. Then
  **the Western cinematic, frame for frame**: its frames 3021–4147 are USA frames 135–1260 at a
  constant offset of 2,886 frames (correlation of the fingerprints 0.999), but **re-encoded much
  brighter** (black at about 15 instead of 0, median brightness 21 against 5) and with Japanese
  subtitles burned in. It ends on its own title card (frames 4148–4427: red serif lettering
  instead of the stylised "Creatures" logo). (CONFIRMED as data. Corrected 2026-12-05: this page
  said "re-cut" and "only about 300 frames equal"; the brightness difference had hidden the
  match from the brightness-difference test.)
* **Ending**: PC = PS1, frame for frame. Japan: frames 0–572 are bit-identical to the USA's after
  decoding (CONFIRMED as data), only the closing title card differs (frames 573–674, the
  Japanese title lettering).
* **Game over**: all PS1 regions identical. The PC version (120 frames) is PS1 frames 0–91, then
  a re-cut close: it **leaves out the white flash** over the face (PS1 frames 92–99, the PS1's
  brightest frames) and the **0.9 s of black** at the end (121–134). The intro's flash (frame
  992) is kept on PC, so this was not a general rule.
* **Sound**: PC 22,050 Hz stereo (2:1 delta code), PS1 18,900 Hz XA ADPCM; no PS1 video carries
  a second (hidden) sound channel. Japan's ending and game-over sound equal the USA's; under
  Japan's cinematic part the USA music is present at the same level (correlation 0.79, gain
  +0.3 dB), with something almost as loud added on top (what remains after removing the music
  is only 2 dB quieter than the music). HYPOTHESIS: a Japanese narration, matching the burned-in
  subtitles (not listened to).

## Quality (Phase 2)

Measured with `video_quality.py` (CONFIRMED as data unless marked). Each frame of one version is
paired with the most similar frame of the other by correlation of the brightness fingerprints
(this ignores a different grade); 60 pairs per video, spread over the video. The PS1 frames are
decoded by ffmpeg and turned into RGB the way the MDEC chip does (24-bit, one colour pair per
2 × 2 pixels; all 12 PS1 video players call `DecDCTin` in 24-bit mode, and the USA intro player
sets a 24-bit display: CONFIRMED as code). The PC frames are measured as stored and as shown
("PC shown": a model of the display table, saturation × 0.8 with one truncation; the exact
rounding is a HYPOTHESIS). Japan's intro is measured on the upper 160 rows, above its subtitles.

### Pictures (medians over the matched frames)

| Video | Version | Values per channel | Median brightness | Colour | 8-px grid | 20-px colour blocks |
|---|---|---:|---:|---:|---:|---:|
| logo | PS1 USA | 189 | 18 | 3.8 | 1.26 | 1.12 |
| | PC stored / shown | 25 / 24 | 16 / 15 | 5.6 / 2.5 | 0.99 | 1.06 / 1.13 |
| intro | PS1 USA | 145 | 5 | 4.3 | 1.21 | 1.01 |
| | PC stored / shown | 26 / 26 | 17 / 13 | 7.6 / 4.5 | 1.09 | 1.47 / 1.38 |
| ending | PS1 USA | 121 | 36 | 5.2 | 1.23 | 1.05 |
| | PC stored / shown | 17 / 16.5 | 33 / 32 | 5.8 / 2.8 | 1.06 | 1.69 / 1.62 |
| game over | PS1 USA | 225 | 18 | 10.1 | 1.19 | 1.05 |
| | PC stored / shown | 29 / 29 | 13 / 10 | 12.1 / 8.3 | 1.04 | 1.20 / 1.17 |
| intro, Japan's cinematic | PS1 Japan | 170 | 21 | 5.7 | 1.23 | 1.03 |
| (same frames) | PS1 USA | 129 | 5 | 4.3 | 1.20 | 1.04 |
| intro, Japan's prologue | PS1 Japan | 140 | 85 | 27.8 | 1.16 | 0.99 |

*Values per channel*: distinct values of R, G and B in a frame (the PC can store at most 32).
*Colour*: mean distance from grey. *8-px grid* and *20-px colour blocks*: the jump across the
MDEC's 8-pixel block grid (brightness) and across the PC's 20 × 20 colour blocks (colour
channels), divided by the jump elsewhere: 1.00 = no edges; from about 1.1 they start to show.
The tool's tables also list black and white points, detail, grain and the percentiles.

* **Colour depth**: the PS1 shows 120–225 distinct values per colour channel, the PC 17–29. In
  dark gradients the PC's steps of 8 levels show as **flat patches (banding)**; the viewer's
  "brighten ×4" makes them obvious next to the PS1's smooth shading.
* **Codec artefacts**: the PC has no transform blocks, but its **20 × 20 colour blocks** show in
  the intro and the ending (1.47 and 1.69: tinted squares, clearest on dark walls). The PS1 has a
  faint 8-pixel grid (1.19–1.26) at the **finest MDEC settings**: quantiser 1–3 on 99 % of the
  Western frames (2,459 of 2,479) (`video_quality.py stats`).
* **PC display**: the saturation is lowered to 0.8 (CONFIRMED as code). With the model's
  rounding the shown colour falls by about half in the dark logo and ending (5.6 → 2.5,
  5.8 → 2.8) and the picture darkens by 1–3 levels (HYPOTHESIS: exact amounts depend on the real
  table's rounding).
* **Brightness**: in the logo, ending and game over the PC is 3–5 levels darker than the PS1
  (ending: PS1 = PC^0.97, the same grade). HYPOTHESIS: the encoder rounded the 5-bit planes down
  (a mean loss of 3.5 levels). The **intro is the exception**: PS1 USA = PC^1.29, a much darker
  grade; half of each PS1 frame lies below 5 of 255.
* **Japan's cinematic** uses a third grade: blacks lifted to about 15 (grey rather than black),
  mid-tones brightest of all. On the same frames its quantiser is coarser than the USA's (mean
  2.6 against 1.7): the brighter picture and the subtitles cost bits at the same data rate.
* **Japan's prologue** uses coarse settings (quantiser mean 5.6, mostly 4–7) on detailed
  drawings, yet looks clean at normal size (8-px grid 1.16, no worse than the other videos).

### Sound

| Video | Version | Rate | Level (dBFS) | Quietest 5 % (dBFS) | 99 % of the energy below | PC coarse steps |
|---|---|---|---:|---:|---:|---:|
| logo | PC / PS1 USA | 22,050 / 18,900 Hz | −19.6 / −19.6 | −30.1 / −34.3 | 5.5 / 5.1 kHz | 17.8 % |
| intro | PC / PS1 USA | | −18.6 / −21.1 | −38.6 / −40.0 | 7.9 / 7.5 kHz | 21.5 % |
| intro | PS1 Japan (whole) | 18,900 Hz | −18.0 | −33.1 | 7.6 kHz | |
| ending | PC / PS1 USA | | −19.1 / −17.8 | −71.8 / −42.1 | 2.5 / 1.1 kHz | 6.5 % |
| game over | PC / PS1 USA | | −16.1 / −14.5 | −30.8 / −31.7 | 1.7 / 1.0 kHz | 13.6 % |

No clipping and no wrap-around in any file. The PC's wider band (to 11 kHz instead of 9.45 kHz)
carries little: 0.01–0.24 % of the energy lies above 9 kHz. Its delta code takes the coarse step
(a sample can be off by up to 256 of 32,768, about 8-bit precision) on 6.5–21.5 % of the
samples; the PS1's XA sound is 4-bit ADPCM, whose error cannot be measured without a master.
The PC is quieter in the near-silent parts of the ending (−72 against −42 dBFS). **No winner by
measurement**: a listening test is left for Phase 3/4.

### What this means for the port (HYPOTHESIS until Phase 4)

* **Best source for every video: the PS1 STR files** (USA for the logo; USA, Europe and Germany
  are identical otherwise). Converting them to CRH would throw the advantage away (5-bit planes),
  so the port needs a **new video path in the PC movie player** (a hook that decodes MDEC or a
  modern copy of the PS1 frames into a 24- or 32-bit screen). The PC sound is fine as it is.
* **The intro's brightness is a choice**: the PS1 USA intro is darkest, the PC's keeps true black
  with brighter mid-tones, Japan's lifts the blacks. Which one the artists meant is unknown; the
  PC grade agrees with the PS1 in the other three videos, so the PS1 intro with the PC's tone
  (gamma 1 / 1.29) is a candidate. Phase 4 decides, ideally as an option.
* **Japan's prologue** is unique content with its captions burned in: usable only as a Japanese
  option (Phase 5 regional content), unless the drawings can be found without text (unlikely).
* The **game-over clip**: the PS1's full version (white flash, black tail) is the complete one.

## N64: scenes and story pages instead of videos

(CONFIRMED as code in the N64 USA program unless marked; RAM addresses)

* The cartridge has **no video**: none of its 2,198 files is a video and the program has no
  video player.
* **Scene function** `0x8005094C`: argument 0 → **map 22**, 1 → **map 19**. It switches on
  "scene mode" (`game_pref` bit 2), stores the map as the current map (`0x800B767C`) and loads
  it; before map 22 it also checks the Controller Pak and accessories. It is called at start-up
  when the built-in setting `PLAY_INTRO` is on (`0x80057DB0` / `0x80057DE4`), once more from the
  title flow (`0x80057EA8`; HYPOTHESIS: the idle replay), and with 1 after the last level when
  `PLAY_END` is on (`0x80058018` / `0x80058024`). The menu backdrop is map 21, also in scene
  mode (`0x80035940`).
* So **level 22, the N64-only map, is the intro's scene**, and **map 19 doubles as the ending
  scene** (HYPOTHESIS: the extra Crowley the N64 adds to MAP19 is part of it). Level 22's five
  creature types (wolf, spider, docker, faceless, banshee) are presumably what the intro shows
  (HYPOTHESIS). Camera, creatures and timing need an emulator (Phase 3).
* **Story pages** (`0x8006CBCC`): a text file in the program (`0x8009AED0`, 4.3 KB, English)
  with 22 bracketed sections: one per level, named after the 20 levels (15–47 words each), plus
  `Intro` (52 words) and `End` (78 words). In scene mode the page is `Intro` on map 22 and `End`
  on map 19; otherwise the current level's name from the level table, so **every level opens
  with a short story page**. The texts are not in the PC or PS1 files (searched as plain text).
* **Built-in settings**: a list of 17 `[NAME]=TRUE` lines (`LOAD_…`, `PLAY_INTRO`, `PLAY_END`,
  `PLAY_MENU`, `PLAY_TRAIL`, `DISP_…`), all on, read by `0x80058454`. Only `PLAY_INTRO`,
  `PLAY_END` and `PLAY_TRAIL` (`0x80052814`, not read further) are used by name; `PLAY_OVER`
  exists in the name list but nothing uses it: the N64 has **no game-over clip** of this kind
  (HYPOTHESIS: a plain game-over screen; to see in an emulator). HYPOTHESIS: a developer
  configuration left in the build.

## Unused or dead (CONFIRMED)

* **`PlayStream`, `StrNextVlc`**: a PS1-style STR player compiled into the PC program; nothing
  calls it or takes its address, and the PS1 MDEC functions it would need (`DecDCTin`,
  `DecDCTout` …) are empty stubs on PC.
* **Movie subtitles**: the PC movie library can show subtitles from a text file
  (`ReadAndInitSBT`, `ShowSBT`, enabled through `LS_SetMovieSBT`); nothing calls
  `LS_SetMovieSBT` and `LS_InitMovie` clears the setting, so Nightmare Creatures never uses it.
  **Used by the port since Phase 6** (patch `subtitles`, [../PROXY.md](../PROXY.md)): the file
  format below, and the line is drawn into each picture before it is stretched, because the
  engine's own drawing is covered by the next picture.
* **The subtitle file** (CONFIRMED in code, `ReadAndInitSBT`, and by runs "sub 1"–"sub 5"):
  text, one line per subtitle, `MM:SS:FF MM:SS:FF {text}` (start, end; FF in 30ths of a second;
  kept as pictures at 15 a second: `(MM*60+SS)*15 + FF/2`). The text is drawn with the
  engine's `SYSFONT` (capitals, digits and punctuation; letters outside the font are skipped).
* No video file is unused by its game; the Japanese prologue is regional, not unused, content.

## Open

* The exact title-menu idle time before the intro replays; whether the PS1 programs use the same
  play conditions (only their strings were read).
* Whether any PC movie has speech: a spectrogram of the intro shows none (HYPOTHESIS, not listened to).
* The PC display table's exact rounding (emulate `CINE_ModifyRGB` or read the table from a
  running game, Phase 3); a listening test of PC against PS1 sound; whether Japan's added sound
  is a narration.
* N64: what the intro and ending scenes show (camera, creatures, how long the story page stays;
  emulator, Phase 3); what `PLAY_TRAIL` does; the N64 game-over screen.
