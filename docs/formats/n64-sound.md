# N64 sound bank and music

Status labels: **CONFIRMED** = read from the N64 program (MIPS, big-endian, no debug names; read
with capstone) and checked on the data; **HYPOTHESIS** = interpretation still to test (nothing has
been run in an emulator yet). Tools: `tools/formats/n64_sound.py` (`list`, `compare`),
`tools/formats/n64_music.py` (`list`, `export`, `compare`); the sound export is part of
`lev_sound.py export`. Viewers: `tools/viewers/sounds.html` (N64 button, N64 filters) and
`tools/viewers/music.html` (each N64 song next to the CD track of the same name). Everything
exported (WAV, XM, OGG) is game data: it stays in `work/` and is never published.
Cartridge layout and levels: [n64.md](n64.md). PC and PS1 banks: [sound-banks.md](sound-banks.md).

## Summary

* **One global bank of 260 named sounds** for the whole game (the PC and PS1 have one bank per level
  and player character): 221 sound effects that the PC/PS1 also have, 3 that only the N64 has
  (`BLAM`, `PLIC`, `VITRINE8`) and 36 instruments for the music. Nintendo's VADPCM, decoded exactly
  (the sound effects come out identical to the PC WAV files). (CONFIRMED)
* The N64 keeps the PS1 sound-chip interface of the PC/PS1 code (24 voices, pitch 0x1000 = 44,100
  samples per second) on top of Nintendo's sound library. (CONFIRMED in the code)
* **The bank holds exactly what the game uses**: all 45 PC WAV files it lacks are files the PC never
  loads either; and it has the three files whose names the PC banks get wrong (`CAIS1_09`,
  `POUL1_09`, `TONO1_06`), so **the PC's three silent sounds are not silent on the N64**. (CONFIRMED)
* **The music is nine FastTracker 2 songs** (XM) in a compact form ("U_XM"), the same compositions
  as the CD tracks `GOTHIK1–4` and `BOSS1–4` (same key and octave, measured), plus `BONUS`, a
  1-minute piece that is not `GOTHIK5`. `n64_music.py` turns them back into XM files. (CONFIRMED)

## Where the parts are (CONFIRMED)

| ROM | RAM | Content |
|---|---|---|
| 0x09F2E0 | 0x8009E6E0 | **name table** in the program's data: 260 × 24 bytes |
| 0xCE5EE0 | | "N64 WaveTables": the sample data (offsets count from here) |
| 0xF18E60 | (copied whole at start-up) | "N64 PtrTablesV2": wave records, codebooks, loops (0xAEC0 bytes) |
| 0xF23D20–0xF5E9F0 | | the nine music modules |
| | 0x8009A8A4 | the music player's frequency table (768 × u16) |
| | 0x800B3E98 | the current level's role file (188 bytes) |

### Name table (24 bytes per sound)

| Offset | Size | Content |
|---|---|---|
| +0x00 | 16 | name: the PC/PS1 names in upper case (`PASFEUI1`, `_TORCH`), the instruments (`-STRING1`, `BDRUM`) |
| +0x10 | u16 | always 0 |
| +0x12 | u16 | number of samples |
| +0x14 | u16 | 0 = plays once, 1 = loops; 2 for `__RAIN` only (meaning unknown) |
| +0x16 | u16 | sample rate: 11025 (207 sounds), 22050 (27), 8000 (20), 44100 (6); RAM 0x8007B964 returns it |

The sounds are in alphabetical order (sound effects and instruments mixed), except the last three
(`BLAM`, `BASS`, `PLIC`): added later. A leading `_` marks a looping sound effect (as on PC/PS1), a
leading `-` a looping instrument.

### "N64 PtrTablesV2"

+0x14 `N64ST1.wbk` (the wave bank's file name), +0x20 number of sounds (260), +0x24 offset of one
byte per sound (all 0; start-up turns it into a float, probably a fine tuning: HYPOTHESIS),
+0x28 offset of one u32 per sound (all 0), +0x2C offset of the pointer table (one u32 per sound:
the offset of its wave record). Offsets count from the "N64 PtrTablesV2" text; start-up
(RAM 0x8007BBE8) adds the RAM address. The records are Nintendo's standard structures:

* **wave record** (`ALWaveTable`): u32 data offset, u32 length in bytes, u8 type (0 = ADPCM, all),
  u8 flags, u32 offset of the loop (0 = none), u32 offset of the codebook, u32 0.
* **codebook** (`ALADPCMBook`): order (2), number of predictors (4), order × 8 s16 per predictor.
* **loop** (`ALADPCMloop`): start, end (samples), count (0xFFFFFFFF = for ever), the decoder's 16-sample
  state at the loop start.

### VADPCM (CONFIRMED: the decoded sound effects equal the PC WAVs, likeness 1.00)

9-byte frames of 16 samples: byte 0 = scale exponent × 16 + predictor; 8 bytes = 16 signed 4-bit
residuals (high nibble first) × 2^exponent. Each group of 8 samples is predicted from the last two
output samples and the earlier residuals of the same group, with the codebook expanded as in
Nintendo's own decoder, divided by 2048 (rounding down), plus the residual, kept within 16 bits.
**Every sample starts with one silent frame** the encoder added (16 samples); the loop points count
it (the music modules' loop points are exactly 16 samples smaller). `n64_sound.py` drops it.

### How the program uses the bank (CONFIRMED in the code)

* Start-up (RAM 0x8007B9A4): copies PtrTablesV2 from the cartridge, relocates it, and builds one
  Nintendo `ALSound` per sound (envelope, key map, wave record, pan 0x40 = centre, volume 0x7F).
* Playing goes through **the same imitation of the PS1 sound chip as the PC code**: 24 voices
  (RAM 0x8002AF10 takes a free one, 0x800713B4 sets a voice), pitch 0x1000 = 44,100 samples/s.
  RAM 0x8002A584 sets a sound's flags from the name table: loop, and the rate (8000 Hz → 0x10,
  11025 Hz → 0x08, any other → 0x20), as the PC's `GT_SetSoundFlags` does.
* Two play functions called with a sound number, volume 0x2FFF and 2: RAM 0x8002B058 and
  0x8002B104 (the second with a pitch). HYPOTHESIS: the counterparts of the PC's
  `GT_IntPlaySound` and `GT_IntPlaySound_Pitch`.

## The levels' role files (CONFIRMED)

The file after each level's texture-page names (188 bytes) has the layout of the PS1 `.002` header:
two u16 where the PS1 keeps its sound count, then the 92 role slots; every value = **sound number
+ 1** (0 = none). It is loaded at RAM 0x800B3E98 and the code reads slot *n* at 0x800B3E9C + *n*
(the menu slots 0x34/0x36 are read 15 and 12 times, as on the PC). By name, the N64 role tables
equal PS1 Europe's in every level except:

| Slot | PS1 Europe | N64 | Levels | Read by (RAM) |
|---|---|---|---|---|
| word +0 (the PS1's count) | – | `BOUM` | all 23 | 0x8000FEE0 → 0x80010E8C (HYPOTHESIS: the explosion code; the PC reads `BOUM` from slot 0x00 for that) |
| word +2 | – | **`BLAM`** (N64 only) | all 23 | 0x8004FF94, 0x80050554 (played) |
| 0x00 | `BOUM` | **`PLIC`** (N64 only) | all | 0x800508E8 (played with pitch 0x480 − a value) |
| 0x02 | – | `ADAMLAF` | all | 0x80040740, 0x800408E4 (played) |
| 0x70 | `ADAMLAF` | `VITRINE8` (= `ADAMLAF`, the same recording) | MAP20 | |
| 0x8C | `CAISSE` (a missing file on PC) | `CAIS1_09` | MAP8 | |
| 0xAC/0xAE default steps | `PASFEUI1/2` | `PASPAVE1/2` | MAP12 | |
| 0xB4/0xB6 wet steps | `PASFLAK1/2` | `PASFLOT1/2` | MAP12 | |
| 0xB0/0xB2 (no code reads them) | `PASPAVE` / `PASGRAV` | `PASFEUI` / `PASPAVE` | MAP0, 12, 20 / MAP11 | – |

The on/off halves of the slot arrays (0x52–0x62, 0x66–0x72) hold 1 on the N64 where the PS1 has
other values: flags, not sounds. What `BLAM`, `PLIC` and `ADAMLAF` are played for is open
(the functions above; an emulator test).

## Sound effects compared with PC and PS1 (CONFIRMED, `n64_sound.py compare`)

* **The same recordings**: 220 of the 221 shared names have likeness ≥ 0.94 with the PC file or the
  PS1 sample (201 of them ≥ 0.99); the exception is `_CHAOS`. The 20 sounds the PS1 keeps at
  8000 Hz are the PS1 samples (the PC has 11025 Hz files). `PONT_06` and `SPLH_EAU` are 5–7 %
  shorter than the PC files.
* Where the PC and PS1 recordings differ, the N64 takes sides: **`ADAM1–3`, `JOSE1–3`, `_HOMINS4` =
  the PC takes; `RAT`, `SOUL1_05` = the PS1 takes**. `_CHAOS` differs from both (likeness 0.64).
* `VITRINE8` is a copy of `ADAMLAF`; `BLAM` (2.65 s) and `PLIC` (0.94 s, 22050 Hz) match nothing on
  PC or PS1 (best likeness 0.20).
* Missing: 45 PC WAV files (all never loaded by the PC), and the PS1 names `CAISSE`, `POULIE`, `TONO`
  (the N64 has the correctly named files instead).
* **Played on the N64** (CONFIRMED in data, [n64-animations.md](n64-animations.md)): animation
  events play 128 sounds, the 60 level sets' role files name 104 (each set has its own; the second
  hero's sets name `SHIRAIE` in slot 0x20, as on the PS1), the music 36; no code passes a fixed
  sound number. **Only `CHAIN` is never played**: the N64 copy of MAP2's chain animation lost its
  sound event. New in animations: `LEV2` (MAP11 `POPO1_12`) and `GUN` (MAP15 `P28MORT2`).

## Music (CONFIRMED: loader RAM 0x8006B850, player RAM 0x8006BE60 / 0x8006BDE4)

The loader picks a module by track number from nine cartridge addresses (a number of 9 or more
plays track 0); the game's names are "Creatures 1–5" and "Creatures Boss 1–4":

| Track | Module | Speed / BPM | Channels | Orders / patterns / tracks | One pass | CD track (PS1 Europe) | Pitch against the CD |
|---|---|---|---|---|---|---|---|
| 0 | `GOTHIK1B` | 6 / 105 | 10 | 39 / 19 / 89 | 5:57 | `GOTHIK1` 6:32 | same key and octave (0.98) |
| 1 | `GOTHIK2B` | 6 / 119 | 10 | 50 / 25 / 106 | 6:43 | `GOTHIK2` 6:46 | same (0.98) |
| 2 | `GOTHIK3B` | 6 / 118 | 10 | 47 / 25 / 88 | 6:22 | `GOTHIK3` 6:38 | same (0.86) |
| 3 | `GOTHIK4B` | 6 / 125 | 10 | 47 / 31 / 97 | 6:01 | `GOTHIK4` 6:30 | **one semitone higher** (0.91 when moved down 1, 0.00 unmoved) |
| 4 | `BONUS` | 6 / 125 | 8 | 9 / 4 / 12 | 1:09 | `GOTHIK5` 6:22 | **another piece** (no good match) |
| 5 | `BOSS1` | 5 / 140 | 8 | 34 / 15 / 53 | 3:14 | `BOSS1` 3:19 | same (0.95); same beat (0.72 s) |
| 6 | `BOSS2` | 8 / 135 | 8 | 28 / 16 / 58 | 4:25 | `BOSS2` 3:42 | same (0.97) |
| 7 | `BOSS3` | 8 / 135 | 8 | 22 / 10 / 36 | 3:29 | `BOSS3` 3:36 | same (0.88) |
| 8 | `BOSS4` | 8 / 130 | 10 | 21 / 10 / 49 | 3:27 | `BOSS4` 3:19 | same (0.91); its last row jumps back to order 1 |

("same": the pitch-class profiles of the rendering and the CD recording match best unmoved, the
correlation in brackets; the absolute-pitch histograms also match best unmoved, so no octave is
wrong. The "B" modules are their own edits: lengths and arrangement differ from the CD.)

### The module format (details: `n64_music.py` docstring)

FastTracker 2's XM structure, big-endian, without sample data or instrument envelopes: a 0x40-byte
header ("U_XM" + file name, song length, restart, speed, rows = 64, instruments, channels, patterns,
number of tracks, BPM, offsets of the four tables), the order list, a pattern table (per pattern one
track number per channel: identical channel columns are stored once), the tracks (64 rows of 6-byte
cells, uncompressed, left in the cartridge) and the instruments (30 bytes: the XM sample header with
the sound-bank number in place of the sample data). A cell = note (XM note − 1; 96 = key off),
instrument, **the XM volume column written as an effect** (C = volume, A = slide, EAx/EBx = fine
slides, 8 = panning), and the effect.

### How the player sets the pitch (CONFIRMED)

FastTracker 2's linear table: period = 7680 − (note + relative note) × 64 − finetune ÷ 2, turned with
768 values 16726 × 2^(i/768) into a PS1-sound-chip pitch = frequency × 4096 / 44100, frequency =
8363 × 2^((note − 48) / 12). So a stored note *n* sounds as XM note *n* + 1, and the bank's sample
rates take no part. The tick length is 126000 / (50 × BPM) (RAM 0x8006C700; FastTracker 2's is
2.5 / BPM seconds; the unit here is not traced).

### Measured differences from the CD recordings

* **Tuning**: the N64 renderings are 13–20 cents sharp of A = 440 Hz (`BONUS` 34), the CD tracks
  −19 … +17 (most within ±9). Every instrument record, even the empty slots, holds finetune 0
  (0x80). HYPOTHESIS: the converter wrote a default and the original finetunes are lost; a sample
  recorded in tune at 22050 or 44100 Hz and played at finetune 0 comes out 21.6 cents sharp, which
  fits.
* `GOTHIK4B` is a semitone above the CD's `GOTHIK4`; `BONUS` is not `GOTHIK5` (N64-only music,
  HYPOTHESIS: the "Creatures 5" slot got a short new piece because the cartridge has no room).

### `BOSS4`'s tail (open)

8,380 bytes after `BOSS4`'s last track (before the end of the data at 0xF5E9F0), found nowhere else
in the ROM: 4-byte records (a flag word 0x0000/0x4000/0x8000/0xC010 and two small numbers), not
track cells. Meaning unknown (HYPOTHESIS: left over from the conversion).

## What the XM conversion gives and does not give

The converted XM files (`work/n64_usa/music/`) hold the same notes, effects and samples the
cartridge plays; libopenmpt renders them (`work/viewers/music/`). Not restored: the XM instruments'
envelopes, fade-outs and vibrato (the cartridge has none either), and the N64's own mixing (its
sound library and output filter). A candidate for an alternative soundtrack in the port (Phase 4/6);
the CD recordings remain the reference quality.

## Open

* Listen to the N64 music in an emulator: tempo (126000 / (50 × BPM)), tuning, mix.
* What `BLAM`, `PLIC` (slot 0x00, with pitch) and `ADAMLAF` (slot 0x02) are played for.
* The meaning of name-table +0x14 = 2, `BOSS4`'s tail.
