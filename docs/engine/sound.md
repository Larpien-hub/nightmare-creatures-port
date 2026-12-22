# Sound effects: the PC's imitation sound chip and our mixer (Phase 8 step 4)

Music (CD audio, our `music.c`) and films have their own paths; this is about the sound effects.

## 1. How the PC plays a sound (CONFIRMED in code)

The game is written for the PlayStation's sound chip (SPU, 24 voices). On the PC a few routines
of the support layer stand in for the chip, on top of DirectSound:

| Layer | Routine | What it does |
|---|---|---|
| game | `GT_IntPlaySound` 0x420C20 (45 callers) | plays a sound slot at pitch **0x400** |
| game | `GT_IntPlaySound_Pitch` 0x420C70 (4 callers) | the same with a pitch of its own (below) |
| game | `GT_KeyOn` 0x420CC0 | takes a free voice (`GT_FindFreeVoices`: the first idle of 24; **all busy: voice 23 is cut off and reused**), fills the game's voice record (0x8F0F00, 24 × 0x14: +0 sound slot, +4 owner, +8 volume, +0xA pitch, +0xC state, +0xE kind: character / object / fixed, +0x10 start time), then `GT_SetVoiceAttr` |
| game | `GT_SoundEngine` 0x421280, each frame | `UpdateVoice` (key on, key off after 10 s unless looping), then volume and pan from distance and angle to the camera (`GT_chgVolPerso` / `Obj` / `Fix`: silent past 2400 units) through `GTSpuSetVoiceVolume` |
| chip | `SpuSetVoiceAttr` 0x452800 | voice settings. Reads only the sample (0x80) and the volume (1, 2); **the pitch (0x10) is never read** |
| chip | `SpuSetKey` 0x452A20, `SpuGetKeyStatus` 0x452A70 | key on / off and status: a state per voice (0x5B24F0: 1 start, 2 playing, 3 stop; bit 0x10 volume changed) |
| chip | `CheckSound` 0x452930, each frame from `UpdateCriticalEvent` 0x46B970 | starts, watches and stops DirectSound buffers by the states |
| files | `LoadSoundFile` 0x4524B0 | a record per file (0x58E178, 0x114 bytes: +0 path `\WAV\name.WAV`, +0x80 a second place, +0x100 the loaded sound, +0x108 looping = the name starts with `_`, +0x10C volume, +0x110 pan); the voice table 0x5B2550 points at these records |

Volume and pan (the PC's own law): `max = max(L, R)` (each clipped to 0x3FFF), volume in
centibels = `Volume[max × EffectVolume >> 7]` (the table at 0x5A24F0, 16,384 entries built by
`SpuInit`; `EffectVolume` 0x4C030C is the options' slider), pan = `(R/max − L/max) × 16384 / 10`
in DirectSound pan units. All 532 PC WAV files are 16-bit mono PCM at 11,025 Hz, the chip's pitch
0x400.

### What the PC loses against the PlayStation

1. **One buffer per file.** A voice only points at the file record, and the record has one
   DirectSound buffer: the same sound on two voices shares it, so a second start cuts the first
   off, and the two voices share one volume and pan. Runs "snd b" to "snd e": 4-9 such starts
   a minute in Chelsea.
2. **No pitch.** Footsteps (`GT_PlayStepSector`) ask for `0x400 − random(0..255)`, a different
   pitch on every step (75-100 %); with the **Reduce cheat** (`CHICO`, game flag 0x20000) the
   creatures' sounds (`GT_AnmPlaySoundPerso(Rnd)`) ask for 0x800, double pitch. PS1 USA does the
   same calls (`FUN_8006c39c` with `0x400 - (rand & 0xff)` and 0x800; CONFIRMED in code) and its
   chip plays the pitch; the PC plays everything as recorded.
   Sounds flagged as 8,000 Hz get pitch 0x2E7 on both machines; the PC's files of those were
   resampled to 11,025 Hz ([formats/sound-banks.md](../formats/sound-banks.md)), so 0x2E7 means
   "as recorded" there.

## 2. Our mixer: `[patches] sound_mixer=1` (`mixer.c`)

Off by default (new, not listened to by a person yet). `SpuSetVoiceAttr` and `CheckSound` jump to
our code; key on / off / status stay the game's, on its own tables, so the game's voice handling
(which voice, when it stops, the 10-second rule) is unchanged.

* XAudio2 (`xaudio2_9.dll`, part of Windows 10/11; `xaudio2_8.dll` on Windows 8; Wine: FAudio),
  started on the game's thread at its first sound call (the mastering voice needs COM there; at
  the DLL's start it failed with CO_E_NOTINITIALIZED, run "snd b" first try). If it cannot start,
  the two routines hand over to the game's own code (their first five bytes, then a jump back).
* Each of the 24 voices has its own source voice; the file is read from the game's `WAV` folder at
  its first play (and again if the record is reused for another file).
* Pitch: frequency ratio = pitch / 0x400 (0x2E7 and 0 = 1).
* Volume and pan: the PC's numbers above, turned into gains the way DirectSound does (centibels →
  amplitude; pan turns the other side down), front left / right only.
* Every 1,800 frames the log counts sounds started, starts that would have cut off the same file
  on another voice, starts at a pitch of their own, the most voices the game had in use at once,
  and sounds cut off because all voices were busy.

### 2a. More voices: `[sound] voices=N` (24-127, 64 by default; with `sound_mixer=1`)

* The game's voice table (`Voice`, 0x8F0F00, 24 × 0x14) moves into our DLL with room for 127.
  Twelve routines of the sound module use it (0x4208D0-0x4212E0, CONFIRMED: no other instruction
  in the program points into it); 25 instruction fields there are rewritten: 18 addresses into
  the table and 7 bounds (24 voices, the last voice 23 that `GT_FindFreeVoices` cuts off when all
  are busy). The bounds are signed bytes, hence 127. The game's own logic (which voice, when a
  voice ends, the 10-second rule, cutting off the last voice) is unchanged; `voices=24` gives
  the original number.
* The game tells the chip a voice as one bit (`1 << voice`), which stops at 32. The four places
  that make that bit pass the voice's number instead: `GT_SetVoiceAttr` (0x420A20) and `GTSetKey`
  (0x420A90) are ours; `UpdateVoice`'s key-status call (0x42118E-0x42119B) and
  `GTSpuSetVoiceVolume`'s chip call (0x420DE3, the voice kept at its entry 0x420D30) come to us;
  `SpuSetKey` (0x452A20) is ours for the menus' and films' "all voices off" (0xFFFFFF).
  The voices' state is ours too; `SpuInit` (0x4526A0) and `SpuQuit` (0x452750) clear it first.
* If XAudio2 cannot start, the bounds are written back to 24 and every routine hands over to the
  game's own code.
* Test aid `[sound] test_first=K`: free voices are looked for from voice K on (a copy of
  `GT_FindFreeVoices`), so the voices past 24 and past 32 are used, and with few left "all busy"
  comes soon.

### 2b. Sound round the side and behind: `[sound] surround=1`, `[sound] rear_filter=Hz` (both off)

* **What the game does** (CONFIRMED in code): `GT_chgVolPerso` (characters) and `GT_chgVolObj`
  (objects) take the angle from the camera (`mapcamera` 0x9270A0: x, y, z, the z kept with its
  sign turned; its turn 0x9270AA) to the owner (characters +0x27C / +0x284, objects +0x18 / +0x1C)
  with `IAtan2` (0x410940), add 0x400, take away the turn, and then **fold** it: only the
  distance from "right" counts (0 right, ±0x400 ahead **or behind**, ±0x800 left). Left = volume
  × |angle| / 0x800, right = the rest. A sound behind the camera is heard exactly like one in
  front; there is no height either (y not used).
* **What we add**: at the volume call (`GTSpuSetVoiceVolume`, whose voice we already keep) the
  same angle is worked out again, by the game's own `IAtan2`, and the fold undone. The side of
  the fold that is ahead is +0x400: the hero (the camera's own target, pointer at 0x927200, set
  by `SetCameraHero`) is there in every logged sample, 0-22 degrees from straight ahead; the
  zombie walking out of the Chelsea gate at the start is ahead too (16 degrees, 1,900 units),
  and a creature waiting behind the start is behind (164 degrees). Run "snd l": **CONFIRMED**.
  Kind 2 (fixed) sounds and objects whose sound has flags 6 (the game gives them full volume, no
  pan) are not placed.
* `surround=1`, with rear speakers (the output's speaker mask: quad, 5.1 with back or side
  pairs, 7.1): a placed sound goes from the front pair (up to 30 degrees from ahead, exactly as
  before) to the rear pair (5.1, quad: from 110 degrees) or the side pair (7.1: at 90) and the
  back pair (7.1: from 150), equal power between two neighbouring pairs. Its left / right balance
  and its loudness stay the PC's at every angle. The centre and LFE speakers are not used (the PC
  never did). On two speakers it changes nothing (logged).
* `rear_filter=Hz` (500-8000; e.g. 2500): a placed sound is muffled from 90 degrees round, more
  and more, down to that cut-off at 150 and behind (XAudio2's low-pass on the voice; from
  8,000 Hz at 90 degrees, log scale). A cue that works on two speakers and headphones too.
  Changes the timbre of sounds behind, hence off by default.
* HYPOTHESIS, not tried: with Windows Sonic / Dolby Atmos for Headphones turned on, Windows
  offers the game a 7.1 output and turns it into headphone 3D, so `surround=1` would be heard
  behind on headphones too.
* Test aids: `[sound] test_where=1` logs the first placed sounds (angle, offset, degrees),
  `=2` only those past 100 degrees, `=3` a count per owner and a sample every 200 updates (the
  hero marked), `=4` every placed sound treated as straight behind; with any of them, the first
  speaker gains past 45 degrees are logged. `[sound] test_channels=N` asks XAudio2 for N output
  channels (4 / 6 / 8 then get the standard quad / 5.1 / 7.1 layout if the device's mask does not
  fit; on a two-speaker device only for the log).

## 3. Runs (2026-12-18)

| Run | Settings | Result |
|---|---|---|
| snd a | the game's own sound, Chelsea route, PC sound recorded | peak −0.3 dB, loudness −18.9 dB RMS |
| snd b | `sound_mixer=1` | peak −0.1 dB, **−18.8 dB RMS**: the same loudness; 74 sounds in a minute, 9 would have been cut off; 0 late frames in play |
| snd c | + Reduce flag forced from the start | **crash in `load_ffcd_file` (0x42059F)** at the level's start: the game's own Reduce code (it scales the first 4 characters, then looks up each character type in the 40-slot table 0x8EA670 and reads `[slot + 0x388]` without checking for an empty slot). CONFIRMED an original PC bug on modern Windows (B49): fixed by patch `reduce_slots` (runs "reduce a-c", 2026-12-22) |
| snd d | Reduce forced from 45 s (test aid `[sound] test_reduce=45`) | 13 and 16 starts at a pitch of their own |
| snd e | as d, the pitched starts logged | `zombie4.WAV` at 2.0x; in the recording each logged start matches the file played at 2x (0.47-0.78 where it stands out of the mix) and not as recorded (0.08-0.10): **CONFIRMED heard at double pitch** |

| snd f | `voices=24` (the table moved, the original number) | as snd b: 72 and 63 sounds a minute, at most 4-5 voices in use, 0 cut off; −18.0 dB RMS |
| snd g | `voices=64`, `test_first=40` (every sound on voices 40-63) | 71 and 47 sounds started, as many as in f; −18.2 dB RMS; no error: **voices past 24 and past 32 play** (CONFIRMED) |
| snd h | `voices=64`, `test_first=62` (two voices left) | 15 sounds cut off in the first minute by the game's own "all busy" path, the game went on, clean quit (CONFIRMED) |
| snd i | `voices=64`, the title left alone: the attract demo on level 4 (a fight) | 130 sounds in a minute, **at most 10 voices in use**, 0 cut off; 66 at a pitch of their own: footsteps on grass (`pasherb1/2`) at 0.75-0.99x |

| snd j-l | `surround=1`, `test_where=1`-`3`, Chelsea | the angle per owner: the hero always on +0x400 (0-22 degrees from ahead); the gate zombie ahead (16 degrees at 1,900 units, then beside the hero); a creature behind the start at 164 degrees, then 48 degrees right after the camera turned (off screen, right): **ahead = +0x400 CONFIRMED** |
| snd m | `surround=1`, `test_channels=8` (7.1 layout), `test_where=3` | the groan behind (`zombie4.WAV`, 164 degrees, behind-right) went to channels 4 / 5 (the back pair) only, 0.16 / 0.28: the matrix as designed (CONFIRMED in the log; the stereo recording cannot show the rear channels, and no surround speakers were there to hear it) |
| snd n, o | music off, `test_where=4` (every placed sound behind), n: `rear_filter=2000`, o: none | against 100-1000 Hz, n has 4 dB less at 2-3 kHz, 8 dB less at 3-4 kHz, 9 dB less at 4-5.5 kHz; 1-2 kHz the same: **the filter works, and runs at the output's 48 kHz** (at the files' 11 kHz the cut-off would have fallen near 460 Hz) |

How many voices the game needs: at most 5 on the Chelsea route and 10 in the demo's fight
(CONFIRMED, the logged peaks). So the 24 voices were not seen running out in these runs: more
voices are headroom (busier scenes, mods), not a fix for a cut-off that was heard.

Footsteps at their random pitch: logged (snd i), but not told apart in the recording: grass
steps are short noise bursts every ~0.4 s, and the file matches about equally as logged and as
recorded (0.37-0.63 both ways). The code path is the Reduce sounds' one, which is CONFIRMED
heard (snd e).

## 4. Next (not done)

* Height (the game never uses y for sound) and speakers above: not done.
* Listening by a person (surround on real rear speakers in particular, and Windows Sonic); the Reduce crash without our patches; a scene that really fills 24
  voices.
* Without the focus the game's DirectSound was silent (DirectSound's default); our mixer plays on,
  like our music.
