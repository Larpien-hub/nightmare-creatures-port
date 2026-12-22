# Menus and options in all six versions

Phase 2 open check "Menus and options", 2026-12-05. Tool: `tools/engine/menus.py`
(`dump VER`, `compare A B`, `where VER`; VER = pc, usa, eur, ger, jpn, n64).

Sources: the menu tables inside the six programs (read by the tool), the PC menu code (Ghidra,
with the developers' routine names), Japan's menu code (Ghidra, matched to the PC with
`tools/engine/ps1_compare.py`) and a few N64 routines read as MIPS machine code. **Nothing was
run.** How the screens really look and behave is for the Phase 3 reference captures.

Labels used here: **CONFIRMED as data** = read from the menu tables; **CONFIRMED as code** = read
from the machine code; **HYPOTHESIS** = a reasoned guess that still needs a test.

## Short answer

| | PC | PS1 USA | PS1 Europe / Germany | PS1 Japan | N64 |
|---|---|---|---|---|---|
| Menus in the table | 50 | 39 | 40 | 40 | 47 |
| Saving | 6 slots | memory card **and passwords** | memory card **and passwords** | memory card only | Controller Pak **and passwords** |
| Music | **On / Off only** | volume slider | volume slider | volume slider | volume slider |
| Sound effects volume | slider | slider | slider | slider | slider |
| Brightness ("Light Management") | slider (in "Display Options") | slider | slider | slider | slider |
| Picture position ("Screen Management") | hidden | yes | yes | yes ("Center Screen") | not offered |
| Resolution, detail level | **yes** | – | – | – | – |
| Controls | **9 actions remappable**, keyboard or joypad | fixed; **analog stick calibration** | fixed; **analog stick calibration** | fixed; **Vibrations On / Off** | fixed; **Rumble Pak On / Off** |
| Difficulty Easy / Hard | yes | yes | yes | yes | yes |
| Extra options | – | – | – | View Combos | View Combos, **Adrenaline** |
| Pause screen extras | SetUp Controls | controls help (2 pages) | controls help (2 pages) | controls help (2 pages) | **combo list**, controls help, **View Map** |
| End-of-level statistics (monsters %, items %, time) | yes | yes | yes | yes | yes |
| Easy pickup help box (first level, first two pickups) | **never shown** | yes | yes | only with View Combos On | yes |
| Combo hint box (one per level) | Easy | Easy | Easy | View Combos On, any difficulty | View Combos On, any difficulty |
| Difficulty at power-on | Easy | **Hard** | **Hard** | Easy | Easy |

All rows: CONFIRMED as data (the tables), except the "Easy pickup help" and "Combo hint" rows and
the meaning of the extra options, which are CONFIRMED as code (sections 6 and 7), and the
power-on difficulty, CONFIRMED by running. Start values, what Easy and Hard change, the combo
hints, the brightness slider and the rumble code are in [options.md](options.md) (2026-12-05).
Every version has the hidden cheat menu ([cheats.md](cheats.md)).

## 1. How the menus are stored (the same in all six programs)

The menus are one table of **12-byte records**, one per menu, numbered from 0. The layout is
identical in the PC, the four PS1 programs and the N64 (CONFIRMED as data):

| Offset | Size | Meaning |
|---|---|---|
| +0 | 4 | address of the menu's entry list |
| +4 | 2 | number of entries |
| +6 | 2 | the menu the "back" button returns to (255 or 100+ = none or a special action) |
| +8 | 2 | unused (0 in every record of the six tables) |
| +10 | 2 | cursor position (which entry is selected; written while the menu runs) |

Each entry is **28 bytes**:

| Offset | Size | Meaning |
|---|---|---|
| +0 | 4 | address of the entry's text |
| +4 | 4 | flags (below) |
| +8, +10 | 2 + 2 | y and x on screen; worked out at run time, except the small in-game boxes, which have a fixed y (PC and N64 172 / 194, PS1 184 / 206) |
| +12 | 2 | which key action the entry sets (PC key menus only, 0–8) |
| +14 | 2 | target: the menu the entry opens, or an action number 100 and up (100 resume, 101 quit level, 105 continue after a level, 106 start the game; the USA has 106 and 107 for the last two) |
| +16, +18 | 2 + 2 | values (slider position 0–128, chooser index) |
| +20, +24 | 4 + 4 | used while the menu runs |

**Flags** (the names `menus.py` prints; CONFIRMED as code from the PC routines `build_menu_action`,
`build_menu_disp`, `build_menu_move` unless marked):

| Bit | Name | Meaning |
|---|---|---|
| 0x1 | – | the cursor is here |
| 0x2 | selectable | the cursor can stop here |
| 0x4 | goto | choosing it opens the target menu or runs the target action |
| 0x10 | start-here | the cursor starts on this entry |
| 0x20 | slider | this entry is a slider (on the PC: the entry *before* a slider names it) |
| 0x40 | music | music: with 0x20 a volume slider; alone (PC) an On / Off switch |
| 0x80 | brightness | brightness slider |
| 0x100 / 0x200 / 0x400 | stat-items / stat-monsters / stat-time | the end-of-level statistics lines |
| 0x800 / 0x1000 | screen-x / screen-y | moves the whole picture (Screen Management) |
| 0x2000 | level-chooser | picks a level (cheat menu) |
| 0x4000 | map-view | the map box |
| 0x8000 | – | another text colour |
| 0x20000 | effect-volume | sound-effects volume slider |
| 0x40000 / 0x80000 | saved-list / saved-list2 | open the list of saved games (load / save) |
| 0x200000 | difficulty | an On / Off or Easy / Hard switch (see "Options" below: the menu code tells these apart by the entry's position) |
| 0x400000 | format-card | formats the memory card |
| 0x800000 | save | saves (overwrites) |
| 0x2000000 | hidden | not drawn, and the cursor skips it |
| 0x4000000 | cheat | a cheat-menu entry |
| 0x8000000 | pc-chooser | PC only: resolution, detail level, control type, save slot or key choice |
| 0x10000000 | track-chooser | picks a music track (cheat) |
| 0x20000000 | heading | a title or help line |
| 0x40000000 | – | on the first entry: no band drawn behind the menu |
| 0x100000 | (unnamed) | **the password field**: the menu layout writes the password of the current game into this entry's text (the encoder; PS1 Europe, Germany, USA and N64; CONFIRMED by running, [../formats/saves.md](../formats/saves.md)). On the N64 the typing entry carries it too (0x110000) |
| 0x8, 0x10000, 0x1000000 | (unnamed) | meaning not found; 0x1000000 is on the small in-game boxes (HYPOTHESIS: "box") |

The cursor skips every entry that lacks 0x2 or has 0x1 / 0x2000000 set (CONFIRMED as code,
`build_menu_move`).

**Where the table is** (CONFIRMED as data). The tool finds it from the text "GAME PAUSED" (entry 0
of menu 1): that text's address leads to the entry list, the entry list's address to the menu-1
record, one record back is the table start. In all six programs the table ends exactly where the
cheat-code table begins, which cross-checks the find.

| Version | Table | Menus |
|---|---|---|
| PC (`NC.EXE`) | 0x004BDC98–0x004BDEF0 | 50 |
| PS1 USA | 0x800883C0–0x80088594 | 39 |
| PS1 Europe | 0x8008A030–0x8008A210 | 40 |
| PS1 Germany | 0x80089B24–0x80089D04 | 40 |
| PS1 Japan | 0x80089A98–0x80089C78 | 40 |
| N64 | 0x80096D90–0x80096FC4 | 47 |

**Button pictures in texts.** The PC and PS1 fonts draw `~ } { |` and the codes 0x7F–0x87 as
pad buttons and directions; the N64 font uses 0x80–0x96 instead. `menus.py` prints such codes as
`{XX}`. The PC still has PS1 button codes in some texts (the two control help pages and the
pickup help), screens it no longer opens in normal play (section 7). Which code is which button,
in both fonts, is worked out in [controls.md](controls.md) section 5.5 (2026-12-05).

**Texts filled in at run time.** Many texts are placeholders that the code overwrites before the
menu is drawn: "Resolutions : 1234567890123456", "KBDDEFAULT", "Save Empty Sloot 1…" (the PC writes
"Empty Slot n" over it, spelled correctly: CONFIRMED as code, `set_nc_saved_list`), "Level Name
Name Level", "COMBO0 DEFINITION STRING …", "PASSWORDIN / PASSWORDOUT", "BLABLABLAB_BILBO_EST_BETE"
(the saved-games list screen; a developers' joke, French for "Bilbo is stupid"). HYPOTHESIS for
the PS1 and N64 ones: overwritten the same way (the PC ones are read in code).

## 2. Europe: the reference (PS1, 1997-09)

CONFIRMED as data. Menu numbers in brackets.

* **Main menu** (10): Start Game → character choice (11) → the game; Load Game → saved-games list
  (28); **Enter Password** (23; wrong code → 24); Options (25).
* **Options** (25): Sound Management (26: Music Volume and Sound Volume sliders); **Light
  Management** (a brightness slider); Screen Management (27: move the picture with the pad);
  **Controller Calibration** (37: "move the left stick in a complete circle around the box, then
  centre it"; the analog controller); Difficulty : Easy / Hard.
* **Pause** (1): Resume Game; View Controls (12 and 13: two help pages with the button pictures);
  Quit Game (2: "Quit Current Level ?"); Options (3: Music Volume, Sound Volume, Screen Management
  (7), and a hidden music-track chooser the cheat menu switches on).
* **End of level** (6, and 36 without the statistics): "Congratulations", **Monsters %, Items %,
  Time**, then Save Level And Continue, or **Password And Continue** (22 shows the password).
* **Memory card messages**: no card (16, 17), no saved game (18), card full (19), load / save error
  (20, 21), unformatted card → format? (29), overwrite? (30).
* **Small in-game boxes**: the Easy pickup help "[button] = Use Item" (14; first level only,
  [options.md](options.md) 3.2), "Weapon Upgraded" (31),
  "Press Any Button" (32), a combo box (33: "Use Combo NAME" and its button sequence), "Use Combos
  Only !" (34), "Choose Level" (35), the map help (8, 9: "MOVE, Zoom Out / In").
* **Other**: "No Controller Recognized … Please Insert Controller" (15), the hidden cheat menu (38),
  "The CD Appears To Be Dirty Or Damaged … Please Correct" (39), and two empty screens the code uses
  (4, 5).

**Germany** (1997-09): the menu table is **identical to Europe's**, texts included (English)
(CONFIRMED as data, `compare eur ger`). The difference is in the drawing: Germany draws no band
behind the menu entries and draws every letter opaque ([versions.md](versions.md), "Germany against
Europe").

## 3. USA (PS1, 1997-09)

The same screens and options as Europe, passwords and calibration included (CONFIRMED as data,
`compare eur usa`). Differences:

* one extra, older screen-position prompt, "Move Left Or Right / And Press [button]" (menu 7), so
  every later menu number is one higher than Europe's;
* the pause heading has no level-name line; the two control help pages are split differently (the
  Hard Strike / Hard Kick lines are on page 1);
* the map help reads "MOVE, [button] Zoom Out, [button] Zoom In";
* no "Use Combos Only !" box and no "CD dirty" screen; "Center" instead of "Centre" on the
  calibration screen;
* the action numbers 105 / 106 are 106 / 107.

## 4. Japan (PS1, 1998-01)

CONFIRMED as data (`compare eur jpn`), and as code where marked:

* **No passwords**: "Enter Password" is gone from the main menu and "Password And Continue" from
  the end-of-level screen ("Continue" instead). The password screens are still in the table.
* **No Controller Calibration entry**; its screen (37) is still in the table.
* **Two new options** in Options (25), each "On / Off":
  * **View Combos** (`game_pref+0x22` bit 0x200): on Easy, the pickup help box (14) appears only
    while it is On ([versions.md](versions.md) "New in Japan"); it also switches the per-level
    combo hints, which Japan then shows on either difficulty (Europe and the USA: Easy only;
    [options.md](options.md) 3.3). Start value Off;
  * **Vibrations** (`game_pref+0x22` bit 0x400): the DualShock vibration ([versions.md](versions.md)).
    Start value On.
  The menu code tells Difficulty, View Combos and Vibrations apart by their positions in the menu
  (entries 5, 6, 7), since all three carry the same switch flag (CONFIRMED as code, Japan's
  twin of `build_menu_action` at 0x80065A1C).
* The pause screen says "Continue" instead of "Resume Game"; its heading placeholder is longer
  ("LEVEL X … NAME", room for the level number and name, as on the N64; Europe and the PC have a
  shorter one, the USA none). "Center Screen" replaces "Screen Management".
* The map help adds "[button] Default Position / Select = Continue".
* The level chooser (35) gets a "Back To Main Menu" entry.

## 5. N64 (1998)

CONFIRMED as data (`compare jpn n64`, `compare eur n64`); the option meanings are CONFIRMED as
code (N64 routines at 0x8003BEC8 and 0x8000E5FC, read as machine code).

* **Pause** (1): Resume Game; **View Controls**, which opens a **combo list** first (45, 46: eight
  combos per page, filled in at run time) and then the two control pages (12, 13); **View Map**
  (8); Quit Game; Options (3: Music Volume, Sound Volume, the hidden track chooser; no Screen
  Management); and the line "May Now Insert Controller Pak or Rumble Pak." The combo list is
  shown only while View Combos is On; otherwise View Controls goes straight to the control pages
  (CONFIRMED as code).
* **Main menu** (10): Start Game, Load Game, **Enter Password**, Options. The N64 **keeps the
  passwords** (24–26) next to Controller Pak saves.
* **Options** (27): Sound Management (28), Light Management (brightness), Difficulty : Easy / Hard,
  **View Combos**, **Adrenaline**, **Rumble Pak**, each "On / Off". Told apart by position, like
  Japan:
  * Difficulty → `game_pref+4` bit 0x8000000 (Hard), as everywhere;
  * View Combos → `+0x22` bit 0x200, **the same bit as Japan**. It switches the pause screen's
    combo list and the per-level combo hints (on either difficulty), not the pickup help, which
    the N64 shows on Easy whatever the option ([options.md](options.md) 3.2–3.4);
  * Rumble Pak → `+0x22` bit 0x400, **the same bit as Japan's "Vibrations"**;
  * **Adrenaline** → `+0x22` bit **0x800**, new. In the HUD routine that draws the HUD's second
    bar and runs the health drain (the N64 twin of the PC's `set_board_live_regl`: the same flag
    tests, the same 1.5 × slower drain on Easy, the same loss of 4 health points per step once the
    bar is empty), the whole bar-and-drain block runs only while Adrenaline is On. **Adrenaline Off = no second bar
    and no health drain.** The N64 also drops the PC's test of the dormant drain-stop flag
    (`game_pref+4` bit 0x8, [game-flags.md](game-flags.md)): the option replaces it. (CONFIRMED as
    code. The earlier guess in [../FEATURE_MATRIX.md](../FEATURE_MATRIX.md), "Adrenaline switches
    the drain", was right about the drain; it is a new bit, not the old flag.)
  * View Combos, Rumble Pak and Adrenaline are also copied to single bytes (0x800AFAD3–0x800AFAD5)
    and set again from saved bytes: these are bytes +0x173..+0x175 of the save record, whose
    buffer is 0x800AF960 (CONFIRMED by running the N64's save routine, 2026-12-05,
    [../formats/saves.md](../formats/saves.md)). **Start values** (CONFIRMED by running the
    N64's start routine 0x8004EEB0, [options.md](options.md)): Easy, brightness 32, and View
    Combos, Rumble Pak and Adrenaline all **On**.
  * **Light Management** works the other way round from the PS1 and PC: the slider lowers a
    darkness value the graphics chip takes off the level's light, instead of adding light
    ([options.md](options.md) section 4).
* **Controller Pak messages**: no Pak (16, 19), insert the original Pak (17, 18), "This Controller
  Contains A Rumble Pak", no saved game (20), Pak full (21), errors (22, 23), "Controller Pak
  Already Contains…" (32), and three **"Corrupt Controller Pak Detected: Reinsert / Attempt Repair
  (Data May Be Lost.)"** screens ending in "Password And Continue", "Back To Main Menu" or
  "Continue Without Saving" (31, 43, 44). What leads to each: [../formats/saves.md](../formats/saves.md).
* **New boxes**: "Hit [A] To Continue..." (4), a **level-name box** (37, filled at run time).
* **Different control texts**: "Move Backward" (not "Jump Backward") and "Defend / Accurate Move" on
  one button; the map help adds rotation: "MOVE / Zoom / Rotat" (the word is cut short in the data).
* **Possible N64 bug** (CONFIRMED as code for the cause, HYPOTHESIS for the effect): every menu
  entry the player confirms that jumps somewhere (Start Game, Load Game, Sound Management, Resume
  Game, …; everything except the final "start the game" action) also switches View Combos back
  **On**. The back button does not. So "View Combos : Off" cannot survive the way from the main
  menu into a new game. A loaded game gets its saved setting back: the load restores byte +0x173
  of the save, and a normal load starts the level at once, with no menu jump after it (CONFIRMED
  in code, 2026-12-05; a finished game's load goes on to the cheat menu, where it is lost again).
  The switch-on is the store at 0x8003C368. Its effect: a new game always has the combo hints and
  the pause screen's combo list ([options.md](options.md) 3.4). Since the start value is On, only
  a player who turns the option off notices. Check in an emulator (Phase 3).

## 6. PC (Windows, 1997-12)

CONFIRMED as data; the routines are named from the PC program.

* **Main menu** (10): Start Game; Load Game (43: **six save slots**); **Display Options** (40); Options
  (25); **Quit Game** (44: "Quit Game ?").
* **Display Options** (40): Light Management (brightness slider); **"Resolution : W X H"** (the video
  modes the 3D card offers, `BN_NC_GetDisplayInfos` / `BN_NC_SetDisplay`); **"Details : name"** (the
  card's detail levels, `BN_NC_GetDetailsInfos` / `BN_NC_SetDetail`; the entry hides itself when
  there are fewer than two). CONFIRMED as code (`set_nc_details_display`).
* **Options** (25): Sound Volume slider, **Music : On / Off** (no music volume; HYPOTHESIS:
  because the PC plays the music as CD audio tracks), Difficulty, **SetUp Controls** (47).
  (The port's `music_volume` puts a Music Volume slider here and in the pause options, as on the
  PS1: [../PROXY.md](../PROXY.md).)
* **Pause** (1): Resume Game, **SetUp Controls** (45), **Quit Level** (2), Options (3: Music On / Off,
  Sound Volume; Screen Management and the track chooser are hidden). Bottom line "ESC = Resume Game"
  (the PC writes "ESC = …" where the PS1 shows a button).
* **SetUp Controls** (45 from the pause, 47 from Options): **Control Type : KeyBoard / JoyPad**
  (`BN_NC_GetControlType`, `set_nc_controller`) and Control Configuration, a list of **nine actions
  to reassign** (`setup_waitkey`, `config_key_set`). The list depends on the control type
  (CONFIRMED as code, `build_menu_action`):
  * keyboard (41 / 49): Strike, Kick, Block, Jump, Next Item, Previous Item, Use Item, Side Jump
    Toggle, Map;
  * joypad (46 / 48): Strike, Kick, Block, Jump, Side Jump Left, Side Jump Right, Use Item, Browse
    Item, Map.
* **End of level** (6, 36): the statistics, then Save Level And Continue (42: six slots) or Continue.
  No passwords.
* **No Easy pickup help.** In the PS1 programs, picking up an item on Easy opens the help box (14)
  for the first two pickups of the first level ([options.md](options.md) 3.2). The PC routine that adds an item to the inventory
  (`GT_AddHeroBoardItem`) still counts pickups but no longer opens the box, and no other code opens
  menu 14 in normal play (CONFIRMED as code). HYPOTHESIS: removed on purpose, because the box shows
  PS1 button pictures. This corrects [versions.md](versions.md), which listed the help among the PC's
  Easy effects.
* "No Controller Recognized" (15) and "The CD Appears To Be Dirty" (39) are still used: the main menu
  opens 39 instead of 10 when the byte at `game_pref+0x23` is not zero (CONFIRMED as code,
  `set_main_menu`; what sets that byte on the PC: not read).

## 7. Leftovers: screens no menu leads to

**PC** (CONFIRMED as code: every write of the menu number in `NC.EXE` was listed: direct
assignments, the targets and back links in the table, `init_menu_add` (opens only 31–34) and
`init_cheat_add`):

| Menus | What | Status |
|---|---|---|
| 26, 27 | Sound Management (sound volume only), Screen position | never opened (the port reuses both for its Port Options pages, [../PROXY.md](../PROXY.md) `port_menu`) |
| 35 | the old "Choose Level" box | never opened |
| 37 | the analog stick calibration | never opened |
| 7 | Move Screen | only through the hidden "Screen Management" entry; no code that shows that entry was found (HYPOTHESIS: unreachable) |
| 8, 12, 13, 14, 22, 23, 24 | pause map help, the two PS1 control pages, the pickup help, the **three password screens** | no entry and no ordinary code path; they open only in the hidden **MAP20** room (cheat code `LOVDIK`), whose 25 wall alcoves call `init_cheat_add(0..24)` (**correction 2026-12-13, CONFIRMED by running: the room is a portrait gallery and the first alcove opens a developer's credits page**, so "they open these menus" is doubtful: HYPOTHESIS) ([../UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L1) |

The port's `port_menu` reuses menus 26, 27, 37, 35, (since Phase 6) 24, the third password screen, (since Phase 7) 7, Move Screen, (2026-12-18) 13, the PS1's second control page, and (2026-12-19) 12, the PS1's first control page, as the eight **Port Options** pages ([../PROXY.md](../PROXY.md)). Menu 8 was not usable: `build_menu_action` opens the map view for it (`set_menu_view_map`).

Every compare of the menu number in the PC code (CONFIRMED as code, 2026-12-18: every `cmp` of
a value read from `current_menu` 0x4D0BE8 within a few instructions; a register loaded further
away can be missed, as 0x43464D's test of 35 was): 1, 8, 9, 10, 11, 25, 28, 37, 40-43, 45-49 and
the actions 100-103, plus 12 and 13 at the end of `init_menu_sel` (0x4340AE / 0x4340B3: no
cursor flag for those two when no row asks for it). The hit "7" at 0x436B6F is a pad type, not a
menu. **Row layout** (0x4341F0, called by `set_menu_disp` with flag 1 when a menu opens): the
record's +8 = the first row's y, (240 − rows × 22) / 2 (rows with flag 0x2000000 not counted);
each row's width (+0x0C) = the sum of its characters' widths from the table at 0x4BB550 (one
byte per character code), doubled in the 640-wide menus (game_pref word 0 bit 0x20000000);
x (+0x0A) = (320 or 640 − width) / 2; y (+8) steps by 22. Texts changed later are not measured
again by the game.
The port's `records` (Phase 6) reuses menus 23, 22 and 14 as **Extras**, **Records** and
**Achievements**, each with nine rows of its own; the title menu's empty row 7 opens Extras, and
the empty row 5 of the level-end screens (menus 6 and 36) names a new achievement.

So the PC still carries the password screens and the calibration screen, but the player can reach
the password screens only in the test room, and the calibration screen not at all.

**N64** (CONFIRMED as data that no menu entry leads to them; the N64 code stores no constant menu
numbers 7, 29 or 40, but a few routines store computed ones, not traced, among them the N64's copy
of the MAP20 test-room check at 0x8004143C; so "never opened": HYPOTHESIS):

| Menus | What |
|---|---|
| 7, 29 | Move Screen and the screen-position screen (Screen Management is offered nowhere) |
| 40 | the analog stick calibration. Its text was half converted: "[A] Accept" uses the N64 button code, "Cancel" still has the PS1 button character `|` |
| 42 | "The CD Appears To Be Dirty Or Damaged" (on a cartridge) |

**PS1**: Japan keeps the password screens (23, 24) and the calibration screen (37) with no entry
leading to them (CONFIRMED as data). Whether code opens them: not checked. The PS1 programs have
the same MAP20 room ([../UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L1).

## 8. What this means for the port

HYPOTHESIS (choices for Phase 4, nothing decided):

* **The PC menus are the right base**: only they have resolutions, detail levels, key remapping and
  slot saves. The table layout is shared, so console screens can be added as new records.
* Worth bringing over: the music **volume** slider (PS1 / N64; the PC has only On / Off),
  Screen Management (PS1), Japan's and the N64's **View Combos**, the N64's **Adrenaline** switch
  (an easy option: one test around the existing drain code), vibration with Japan's 14 effects
  ([versions.md](versions.md)), the N64's **View Map** in the pause menu and its combo list, and
  possibly passwords (the PC still has their screens) as an extra beside the slots.
* The Easy pickup help would need PC key names instead of the PS1 button pictures before it can
  come back.

## 9. Still open

* (Done 2026-12-05: the N64 option start values, and View Combos besides the combo list. The
  routine at 0x80040CCC is the per-level combo hint, not the pickup help: [options.md](options.md).)
* Whether the N64 really turns View Combos back on (section 5) and whether the PC's hidden Screen
  Management can be shown: emulator / Phase 3 tests.
* The flags 0x8, 0x10000 and 0x1000000.
* Which PS1 code opens which screens (the PS1 programs have no routine names; done here for the PC
  and partly for the N64 only).
