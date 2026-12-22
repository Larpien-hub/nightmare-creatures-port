# Options: start values, Easy / Hard, hints, brightness and rumble

Phase 2 open check "N64 options", 2026-12-05. Tool: `tools/engine/options.py`:

* `defaults` runs each console program's own start-value routine in the MIPS runner
  (`tools/engine/mips_run.py`) and prints the settings block it leaves behind;
* `tests WORD BIT [VER ...]` lists every routine that reads, sets, clears or toggles one bit of the
  settings block (WORD = 0 or 4 for the two flag words, 0x22 for the option bits).

This builds on [menus.md](menus.md) (the option screens) and [versions.md](versions.md) (Japan's
own Easy / Hard rules). Labels: **CONFIRMED by running** = the program's own routine was executed
in the MIPS runner; **CONFIRMED in code** = read in the machine code (the PC: its decompiled C);
**HYPOTHESIS** = a reasoned guess. Nothing here was seen in a running game yet.

## Short answer

| | PC | PS1 USA | PS1 Europe / Germany | PS1 Japan | N64 |
|---|---|---|---|---|---|
| Difficulty at power-on | Easy | **Hard** | **Hard** | Easy | Easy |
| Brightness at power-on (slider 0–128) | 64 | **0** | 30 | 64 | 32 |
| Picture position x / y | 10 / 5 | 10 / 5 | 18 / 45 | 10 / 5 | 10 / 5 |
| Extra options at power-on | – | – | – | Vibrations On, View Combos Off | View Combos, Rumble Pak, Adrenaline: all On |
| Easy: enemies take double damage (not in the demos; not in the boss levels MAP15–18) | yes | yes, **boss levels included** | yes | yes | yes |
| Easy: health drain 1.5 × slower | yes | yes | yes | yes | yes (only with Adrenaline On: no drain at all when Off) |
| "Use Item" pickup help | never | Easy | Easy | Easy and View Combos On | Easy |
| Combo hint (one per level) | Easy | Easy | Easy | View Combos On, any difficulty | View Combos On, any difficulty |
| Japan's extra Easy / Hard rules | – | – | – | yes | **no** |
| Brightness slider works by | adding light | adding light | adding light | adding light | **taking away darkness** |

Start values: CONFIRMED by running (consoles), CONFIRMED in code (PC). Everything else: CONFIRMED
in code, sections 3–5. The pickup help appears in **the first level only**, for the first two
pickups, in every version that has it (section 3.2).

## 1. The settings block

Every version keeps the player's settings and the game's two flag words in one small block,
`game_pref` (PC: a pointer at 0x004C00D0; PS1: 0x801FFF80, at the top of RAM above the stack;
N64: 0x800B96E0, in uninitialised memory, its pointer at 0x80097860). The flag words are described
in [game-flags.md](game-flags.md). CONFIRMED by running (what the start routines write):

| Offset | Size | Content | Europe's start value |
|---|---|---|---|
| +0 | 4 | flag word 0 (game state) | 0 |
| +4 | 4 | flag word 1; bit 0x8000000 = **Hard** | 0x8000000 |
| +8 | 2 | music volume (0–128) | 128 |
| +0xA | 2 | sound-effects volume (0–128) | 128 |
| +0xC | 2 | brightness, "Light Management" (0–128) | 30 |
| +0x10, +0x16 | 2 + 2 | set to 128 (meaning open; +0xE and +0x12..+0x15 are not written) | 128, 128 |
| +0x18, +0x19 | 1 + 1 | picture position x, y ("Screen Management") | 18, 45 |
| +0x1A..+0x21 | 8 | analog stick calibration | 4D 4C B2 B1 13 0A EC EC |
| +0x22 | 2 | option and cheat bits ([cheats.md](cheats.md)): **0x200 View Combos, 0x400 Vibrations / Rumble Pak, 0x800 Adrenaline** (the last N64 only) | 0 |
| +0x24 | 4 | cleared (meaning open) | 0 |

Japan and the N64 use +0x22 as a 16-bit field. The USA writes only its first byte: the second one,
+0x23, is the byte the PC's main menu tests before it shows the "CD dirty" screen
([menus.md](menus.md) section 6), and the USA program has no such screen. That fits the USA
program being the older snapshot of the code ([versions.md](versions.md)).

## 2. Start values

### 2.1 Who sets them

* **PS1: the disc's boot program, not the game program.** The boot program named in `SYSTEM.CNF`
  fills the block during start-up, then loads the game program `PSX2.EXE`; the block sits above
  the stack, so it survives the load. CONFIRMED by running each boot program's routine:

  | Version | Boot program | Routine | Called from |
  |---|---|---|---|
  | USA | SLUS_005.82 | 0x8001078C | 0x80010644 |
  | Europe | SCES_005.82 | 0x800103F8 | 0x800101E0 |
  | Germany | SCES_006.84 | 0x800103F8 | 0x800101E0 |
  | Japan | SIPS_600.27 | 0x800104FC | 0x800102EC |

  Each `PSX2.EXE` holds a second copy of the routine (USA 0x80072818, Europe 0x80074380, Germany
  0x80073E74, Japan 0x80073C3C) that **no instruction calls** (CONFIRMED in code; a call through
  a pointer would not show, so "never runs" is HYPOTHESIS). Run on its own it writes exactly the
  boot program's values (CONFIRMED by running, `options.py defaults --unused`). It is the twin of
  the PC's `init_pref`; HYPOTHESIS: a leftover of a time when the game program was started on its
  own.
  It is listed in [../UNUSED_CONTENT.md](../UNUSED_CONTENT.md).
* **N64:** 0x8004EEB0, run once at start-up (called at 0x80057D54 from 0x80057D20, which `main`
  0x8006EB30 calls). The block is not kept on the cartridge, so every power-on starts here; a
  Controller Pak load then puts the saved settings back ([../formats/saves.md](../formats/saves.md)).
  An eight-byte text label sits just before the routine in the program (why the tool has to look
  for the routine's real start).
* **PC:** `init_pref` (0x4417F0) clears both flag words (Easy) and sets the picture position to
  10 / 5 (CONFIRMED in code). The brightness lives in the global `Gamma` (0x4C0308): 64 at start,
  replaced by the registry value "Gamma" when there is one. The volumes come from the sound
  library (`BN_GetEffectVolume`, `BN_GetCDVolume`); their first values were not read.

### 2.2 The values

| | PC | USA | Europe / Germany | Japan | N64 |
|---|---|---|---|---|---|
| Difficulty | Easy | Hard | Hard | Easy | Easy |
| Music, effects volume | (sound library) | 128, 128 | 128, 128 | 128, 128 | 128, 128 |
| Brightness | 64 | 0 | 30 | 64 | 32 |
| Picture x, y | 10, 5 | 10, 5 | 18, 45 | 10, 5 | 10, 5 |
| Stick calibration | – | 4D 4C B2 B1 13 0A EC EC | the same | the same | the same |
| +0x22 | – | 0 | 0 | 0x400: Vibrations On, View Combos Off | 0xE00: View Combos, Rumble Pak, Adrenaline On |

Remarks:

* **Europe, Germany and the USA start on Hard.** After the boot program has set the bit, the
  game program changes it only in the options menu, the password checker and the save loader
  (`options.py tests 4 0x8000000`), and its only store of a whole value into flag word 1 is in
  the copy no one calls (CONFIRMED in code). So a new game on these discs is Hard unless the
  player picks Easy. Japan, the N64 and the PC start on Easy.
* The N64 routine still **sets the Hard bit and clears it again two instructions later**, then
  adds View Combos after setting Rumble Pak and Adrenaline (CONFIRMED in code). HYPOTHESIS: Easy
  as the start value was an edit made on top of the old Hard default.
* **Brightness** starts at 0 in the USA (the slider's lowest point: the level colours as stored),
  30 in Europe, 32 on the N64 and 64 in Japan and on the PC. What these mean on screen differs
  by platform (section 4). Why the four values differ: open.
* Europe's and Germany's picture position 18 / 45 against 10 / 5 in the NTSC programs
  (HYPOTHESIS: the PAL picture, which has more lines).
* **Japan corrects [versions.md](versions.md)**, which guessed "Easy, Off, Off": Japan starts on
  Easy with **Vibrations On and View Combos Off** (CONFIRMED by running SIPS_600.27's routine).

## 3. Easy and Hard

### 3.1 What reads the Hard bit

The difficulty switch is `game_pref+4` bit 0x8000000 (set = Hard) everywhere. On the **N64**,
`options.py tests 4 0x8000000 n64` finds five readers (CONFIRMED in code):

| N64 routine | What it is (PC twin) | What Easy changes |
|---|---|---|
| 0x8002E530 | damage (`GT_PersoTouchePersoPower`) | **enemies take double damage**, except in the demo modes and in the boss levels MAP15–18 (`game_pref` word 0 & 0x7800030); the PC, Europe and Japan have the same exception, **the USA doubles in the boss levels too** ([combat.md](combat.md), 2026-12-06) |
| 0x8000E388 | the HUD's drain bar (`set_board_live_regl`) | the health drain runs **1.5 × slower**; the whole drain runs only while Adrenaline is On ([menus.md](menus.md) section 5) |
| 0x800329A0 | item pickup (`GT_AddHeroBoardItem`) | the **"Use Item" help** (3.2) |
| 0x80016384 | Controller Pak save | writes the setting into the save (+0x158) |
| 0x8003B20C | menu layout and password encoder | shows "Easy" / "Hard"; puts the bit into the password |

It is written by the options menu (0x8003BEC8, toggles it), the Pak loader (0x80015C38), the
password checker (0x8003E1A0; the scan lists its second half as 0x8003E600) and the start routine.

So the N64 has **the three old Easy effects of Europe and the USA, and none of Japan's
additions** (halved damage to the hero, the halved block chances at level start, slower knives and
fireballs, the two character-routine changes, the Hard item lock: [versions.md](versions.md)
"New in Japan"). Limit of the method: the scan follows reads through the settings pointer, so a
copy of the bit kept elsewhere would escape it; none is known (the save and the password code
read the bit itself).

The other versions, for comparison (`tests 4 0x8000000 VER`): Europe, Germany and the USA have
11 such routines each, Japan 16 (its additions). In Europe they include the combo hint
(0x8006A9B8, 3.3), the password checker (0x800673A4: the Europe-only routine that
[versions.md](versions.md) listed as "purpose open"), the save loader (0x80072C24) and the unused
start-value copy.

### 3.2 The "Use Item" pickup help

The item pickup routine first adds one to a pickup counter, then opens the small help box only if
the counter is below 3 (so for the first two pickups), **the current map number is 0 (the first
level)** and Hard is off. CONFIRMED in code in all five console programs:

| Version | Routine | Map number | Extra condition |
|---|---|---|---|
| Europe | 0x800536DC | 0x800D9978 | – |
| Germany | 0x800536E8 | 0x800D946C | – |
| USA | 0x80052674 | 0x800C7C20 | – (the box is menu 15 there) |
| Japan | 0x80053918 | 0x800D95D0 | View Combos On |
| N64 | 0x800329A0 | 0x800B767C | not while paused, after a lost life, at game over, at the level end or with a menu open (word 0 & 0xC0009840, word 1 & 0x40); **View Combos not needed** |

The PC never opens the box ([menus.md](menus.md) section 6). The map number is the PC's
`DAT_008f09bc` (written by `load_level`, `set_menu_map`, `set_self_running`); the hero number is
the halfword after it.

### 3.3 The combo hints

Each level has one **combo hint**: the small "Use Combo" box (Europe menu 33, N64 menu 35), filled
at run time with the name of a combo and its button sequence, different for Ignatius and Nadia.
It appears once per level. Who gets it (CONFIRMED in code):

| Version | Routine | Shown when |
|---|---|---|
| PC | `set_menu_combo` (0x4381F0), 15 entries | **Easy only**; not at the level end, during a fade, or with the Disable Combos or Play Monster cheats (word 1 & 0xB021000) |
| Europe / Germany / USA | 0x8006A9B8 / 0x8006A4AC / 0x800694CC | **Easy only**; not with the two cheats (word 1 & 0x8021000) |
| Japan | 0x80069A8C | **View Combos On, either difficulty** |
| N64 | 0x80040CCC | **View Combos On, either difficulty** |

Japan and the N64 also skip it while paused, dying, at the level end, in a menu or a fade, in the
demo modes, and with the two cheats. So in Japan and on the N64 **View Combos replaced the
difficulty test**: a Hard player can have the hints, an Easy player can turn them off.

The N64 table (0x80097354, 19 entries of 20 bytes) holds per entry the map number, a "shown"
flag (all cleared at level start by 0x80040EF8) and four text addresses: two lines for Ignatius,
two for Nadia. Maps 15–18 (the boss levels) have empty entries; maps 4, 6 and 14 have no Nadia
lines. The hint waits until a counter of the HUD block (0x800A4B40 +0x26) reaches 30 unless
+0x24 is non-zero (meaning of both: open), is not shown again once +4 bit 0x80 is set, and when it
appears it opens the box at x 164, y 186 and sets `game_pref` word 1 bit 0x10 (the "menu overlay
being added" flag of [game-flags.md](game-flags.md)).

### 3.4 What View Combos does

| | Japan | N64 |
|---|---|---|
| Combo hints | on / off (3.3) | on / off (3.3) |
| Combo list in the pause screen | – (Japan has none) | shown before the control pages (0x80040F1C, menus 45 and 46) |
| Pickup help | needed, together with Easy | not involved |
| Start value | Off | On |
| Saved | with the cheat settings | save byte +0x173 |

The N64 bug **B25** ([../BUG_LIST.md](../BUG_LIST.md)): the options menu routine sets View Combos
again on every confirmed menu jump (the store at 0x8003C368). So after any way through the menus
into a new game, the hints and the combo list are on, whatever the player chose (CONFIRMED in
code; to see in an emulator).

## 4. Brightness ("Light Management")

**PC and PS1: light is added.** When the level and the characters are drawn, each vertex colour
is the stored shade **plus the slider value plus a "flicker" term**. The flicker term is raised
and lowered by lightning (`do_lightening`), the well (`do_Puit`) and a boss camera
(`Do_Cam_BOSS_3`), each frame a quarter of the way to its target. PC: the term is
`DAT_008f09a4`, the sum is used by `build_sector_walls`, `first_floor`, `second_floor`,
`first_ceil`, `Init_perso0_prim`, `set_obj_prim` and `set_obj_prim_little`. PS1: the same, the
term is at 0x800D9960 (Europe) and the sum is capped at 255. The PS1's graphics chip treats a
vertex colour of 128 as "texture unchanged" and 255 as about twice as bright; the slider adds 0 to
128 to every vertex colour. CONFIRMED in code.

**N64: darkness is taken away.** The N64 program works out a darkness value instead:

* for the level geometry: darkness = 128 − (slider + flicker), at least 0 (0x80014494 in the
  floor routine 0x800142A0, and 0x800623C4 in 0x80062388);
* for characters: darkness = 255 − their average light − (slider + flicker), at least 0
  (0x800117DC, 0x80066A38, 0x80067A6C).

The value is stored in each entry of the draw list (byte +7; entries made at 0x80076AA4,
0x80076B50, 0x80079780), and the main drawing routine (0x80076C58) hands it to the graphics chip
as the "environment colour" whenever it changes. The colour combiner set-ups it uses then draw
(shade − environment) × texture, or (1 − environment) × shade without a texture. The flicker term
is the word at 0x800B7664, made the same way as the PC's and reset at level start. CONFIRMED in
code.

So at the N64's start value 32, every level shade loses 96 (of 255); at 128 nothing is taken
away. HYPOTHESIS: this is why the N64's stored level shades are so much brighter (220–255,
[../FEATURE_MATRIX.md](../FEATURE_MATRIX.md) "lighting re-made brighter"): part of that light is
taken away again when drawn. How bright the two consoles really look at their start values
cannot be told from the numbers alone (the PS1 scale, the N64's combiner and the TV output all
differ): compare in the Phase 3 captures.

## 5. Vibration and Rumble Pak

Japan and the N64 drive the motor the same way (CONFIRMED in code):

* an effect table of 5-byte records: byte 0 = running, bytes 1–3 the effect's settings (a
  strength and two switches, [versions.md](versions.md)), byte 4 a working copy of byte 3. Japan
  0x800D96A0, N64 0x800B9430 (filled at run time);
* a **start** routine: in the demo modes (word 0 & 0x30) or with the option Off (bit 0x400) it
  calls another routine instead (HYPOTHESIS: stop all motors), otherwise it marks the record
  running and copies byte 3 into byte 4. Japan 0x80071054 (14 calls; the other routine
  0x80070EE0), N64 0x8004702C (22 calls; 0x80046E80);
* Japan also has a routine that switches one effect off (0x800710DC, 19 calls).

Effects started (the number put in the first argument at each call): Japan 1–10 and 12 (one call
with a computed number); N64 1–10 and **12–15** (three calls with computed numbers). Japan's table
has 14 records (0–13), so effects 14 and 15 are the N64's own. The hit in the damage routine
starts effect 10 on the N64. Which event starts which effect on the N64: open.

## 6. For the port

HYPOTHESIS (Phase 4 choices, nothing decided):

* The PC starts on Easy with brightness 64; nothing to bring over from the consoles' start values.
* The N64's **View Combos** is worth having: the PC already has the per-level hint code
  (`set_menu_combo`, Easy only); a switch would replace its Hard test, as Japan and the N64 did.
  The N64's combo list would come with it. Without B25.
* If the pickup help comes back (it needs PC key names), keep it to the first level, as on every
  console.
* Rumble: Japan's 14 effects plus the N64's two extra ones are the design for Phase 6.
* Brightness: the PC already works like the PS1 (added light). The N64's way is a consequence of
  its graphics chip and need not be copied.

## 7. Open

* How the start brightness of each version looks on screen (Phase 3 captures).
* The N64's rumble triggers, event by event, and its effects 14 and 15.
* B25 in an emulator.
* The hint counters (HUD block +0x24 and +0x26) and which code opens the "Use Combos Only !" box.
* The PC: the first volume values and when the registry "Gamma" value is written.
* `game_pref` +0x10, +0x16 and +0x24.

## 8. Using the tool

```
.venv\Scripts\python.exe -I tools\engine\options.py defaults
.venv\Scripts\python.exe -I tools\engine\options.py tests 4 0x8000000 n64 eur jpn
.venv\Scripts\python.exe -I tools\engine\options.py tests 0x22 0x200
```

`defaults` fills the block with 0xAA before it runs a routine, so bytes the routine does not write
still read 0xAA in the printed block. `tests` prints, per routine, each instruction that tests,
sets, clears or toggles the bit, with the mask it uses.
