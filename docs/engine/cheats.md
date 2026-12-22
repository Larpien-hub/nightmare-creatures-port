# The cheat system (PC `NC.EXE`)

Status labels: **CONFIRMED** = read from the machine code / decompiled code of the pristine PC
`NC.EXE` (`work/win_iso/disc/fs/DATA/NC.EXE`) or of the PS1 `PSX2.EXE` and, where possible,
checked on the data; **HYPOTHESIS** = interpretation still to test in the running game. Nothing
here has been tried in the game yet. PS1: see "The PS1 versions" at the end. N64: the same menu and a
table of the same layout at ROM 0x97BC8 whose codes equal the PS1 Europe codes value for value
(`docs/formats/n64.md`); its input translator turns R, L, C-up, C-right and Z into those values
(CONFIRMED in code, 2026-12-05, [controls.md](controls.md) section 5), listed in the N64 column
below.

## How cheats are entered (CONFIRMED)

* While any menu is on screen, `build_menu_prim` calls `menu_check_cheat` every frame. It reads
  the keyboard (`LS_ReadKey`) and compares each new key with a table of **typed codes**,
  `list_cheat` (0x004BDEF0): 11 entries of 66 bytes = progress counter (byte), cheat id (byte),
  up to 32 two-byte characters ending in Enter (0x0D). Letters match in either case (the key or
  the key − 0x20); a wrong key resets that code's progress.
* **The gate**: `make_cheat_on` only acts when `game_pref+4` bit 0x2000 is set, or for cheat
  id 8. Id 8 (and the "all" code) set that bit, so they open the system; the other codes do
  nothing before.
* A recognised code makes its cheat-menu entry visible (clears flag 0x02000000 of the entry)
  and sets its bit in `game_pref[0x22]`; the entry then toggles **On / Off** in the cheat menu
  (`build_menu_action`, menu 38). Codes for entries that are already visible are ignored.
* **Finishing the game** unlocks three entries without typing: when the level counter passes the
  last level (`PSX_main`: `level + 1 == 20`) the game calls `make_cheat_on` for entry 8 (the
  gate), entry 0 and entry 3, then plays the ending video.
* Save games keep the unlocked entries and their on/off state (the save loader calls
  `make_cheat_on` / `set_cheat_on_off` for each): record bytes +0x161..+0x172, in the entry order
  8, 9, 0, 2, 1, 3, 4, 6, 5, 7 and 0, 2, 1, 3, 4, 6, 5, 7 (PC and N64 loaders, CONFIRMED in code;
  [../formats/saves.md](../formats/saves.md)). A finished-game password unlocks 8, 0 and 3 too.

## The codes and what they do

| Code (type, then Enter) | Cheat-menu entry | Flag (`game_pref`) | Effect | Status |
|---|---|---|---|---|
| `EVERYWHERE` | 8 `Start <level>` | (the gate, `+4` 0x2000) | a level chooser: left / right cycles through **all 20 levels** (the normal level select only reaches levels already played) | CONFIRMED |
| `BOULON` | 0 `Unlimited` | `+4` 0x10000000 | lives and items are not used up (`GT_PersoLive`, `GT_PersoAct`, `GT_PersoActFiole`, `GT_UseHeroBoardItem` skip their decrements) | CONFIRMED |
| `CHICO` | 1 `Reduce` | `+0` 0x20000 (N64: `+4` 0x800000, the bit its save stores as Reduce, CONFIRMED by running) | creature sounds play at double pitch (0x800 instead of 0x400, `GT_AnmPlaySoundPersoRnd`; not the hero's), and `GT_SetHeroFire_Perso` writes 1 instead of 2 into a state byte (+0x38a of its first argument). HYPOTHESIS: smaller creatures ("reduce"). On Windows NT and later it crashed every level start (B49, fixed by patch `reduce_slots`) | partly |
| `GU` | 2 `Cut Body` | `+0` 0x8 | hits always cut a body part off (`GT_IsHeroCollideEnmy` → `GT_HeroCutBody`) | CONFIRMED |
| `BRONKO` | 3 `Play Monster` | `+4` 0x1000 | loads each level's set 3: the player is that level's monster (`build_filename_cd`; `docs/formats/level-files.md`); no weapon trail, no health regulation | CONFIRMED |
| `DAVID` | 4 `Disable Combos` | `+4` 0x20000 | `GT_TestEnchainement` returns before chaining moves: no combos | CONFIRMED |
| `BLUR` | 5 `Play Blur` | `+4` 0x200000 | **nothing on PC**: the effect function `play_efx_blur` (0x0041EA90) is empty (its first byte is `C3`, return), the flag is only read by the menu code. A removed effect, still offered by the menu | CONFIRMED |
| `LOVDIK` | 6 **"Team Greetings"** (a row of dots until the code is typed; `perso_water_plouf` then decodes the hidden XOR-1 name into the entry, CONFIRMED in code 2026-12-13) | `+4` 0x4000 | **new games start in MAP20**, the developers' portrait gallery ([../UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L1; "test room" below is the older reading) | CONFIRMED |
| `BES` | 7 `Debug` | `+4` 0x4000000 | `game_main_loop` draws an energy overlay (`setnrj_menu_prim`, "nrj" = énergie) of up to five characters every frame | CONFIRMED (what the overlay shows exactly: HYPOTHESIS) |
| `MOBY` | 9 `Play Track Options` | `+4` 0x80000 | reveals a hidden entry `Track …` in the music menu (menu 3, entry 6; by its text a **music track chooser**) | CONFIRMED (the reveal); the entry's behaviour: HYPOTHESIS |
| `ALAIN GUYET` | all | `+4` 0x2000 | opens the gate and unlocks every hidden entry at once | CONFIRMED |

## MAP20, the hidden menu test room (CONFIRMED mechanism)

* The level table (0x004B61BC) has a hidden 21st entry after its 20 levels (0x004B62AC: map 20,
  no name, monster type 38 = no "Play Monster" version). The menus never step to it.
* Byte 4 of each entry is the monster that level's set 3 lets you play: in all 16 levels with a
  set 3 the hero record there carries exactly that type's animations (CONFIRMED 2026-12-02; MAP15,
  16, 17, 18 and 20 have no set 3 and the value 38). The program's name for 38 is "Chelsea"
  (`level-data.md`, character types).
* When a game starts with the nameless cheat on, `PSX_main` keeps the chosen level in
  `chtlevel` and sets `level = 20`, so MAP20 loads. When MAP20 ends with result 7, the game
  continues with the chosen level (`level = chtlevel`).
* Only on MAP20, `check_cheat_txt` (called every frame by `game_main_loop`) compares the
  player's sector (`Perso` +0x360, set by the floor code) with 25 sector numbers; standing on
  the *i*-th opens **menu *i*** of the menu table (`init_cheat_add(i)`). The 25 sectors are the
  narrow strips (128 × 384 units) of the wall alcoves of MAP20's two halls (13 + 12; checked on
  the level data). A variable used by the combat code (0x008F088C) is set to 1 on four of them.
* HYPOTHESIS: a developers' room for checking every menu screen and its texts, left in the game.

## The menu table (CONFIRMED layout)

`txt_menu` (0x004BDC98): 50 menus of 12 bytes: link to the menu's entries, then two 16-bit
values (the first = number of entries). An entry is 28 bytes: text pointer, flags (0x02000000
= hidden, 0x04000000 = on/off or chooser entry, 0x2000 = level select), … Menus 0–24 include
the pause menu (1), music options (3), "Congratulations" (6), start game (10), character
choice (11), controls and combo lists (12–14), options (25), memory card (29); the cheat menu
is menu 38. The music menu also holds a hidden "Screen Management" entry that no cheat reveals
(to check: what does).

## The PS1 versions (`PSX2.EXE`, the game program; no debug names)

Found by what the PC and PS1 share (the cheat-menu texts, the level table, the record layouts)
and read in the MIPS machine code (Europe addresses unless stated).

* **Same system**: the same cheat-menu texts (including the row of dots), the same code table
  layout and logic. The checker (function at 0x800685B4) takes the new button presses, ignores
  everything outside mask **0x0F01**, compares exactly (no letter case), counts a code only while
  its entry is hidden, and confirms on the last value 0x0001; id 10 sets the gate bit 0x2000
  and unlocks every hidden entry; `make_cheat_on` = 0x80068354 (CONFIRMED).
* **The buttons**: codes are sequences of the four shoulder buttons, confirmed with Select. The
  values are 0x0100 / 0x0200 / 0x0400 / 0x0800, ending with 0x0001: **L2 / R2 / L1 / R1 and
  Select**. CONFIRMED in code (2026-12-05, [controls.md](controls.md)): the PS1's `GetControllers`
  (Europe 0x80071A0C) keeps the controller's own button order and only flips the bits, so these
  values are those buttons (Start = 0x0008 pauses in `get_pad`; Select = 0x0001 opens the map,
  `set_board_show`). On the N64 the translator gives the same values for R, L, C-up, C-right and
  Z (the N64 column). The codes have not been tried in an emulator.

| Entry | PS1 code (Europe, Germany, Japan; USA the same except entry 10) | N64 buttons (the same values) |
|---|---|---|
| 0 Unlimited | L1 R2 R1 L2, Select | C-up L C-right R, Z |
| 1 Reduce | L2 L2 R1 R1 L1 R2, Select | R R C-right C-right C-up L, Z |
| 2 Cut Body | L1 R1 L2 R2, Select | C-up C-right R L, Z |
| 3 Play Monster | L2 R1 L1 R2 L1 R1, Select | R C-right C-up L C-up C-right, Z |
| 4 Disable Combos | L1 R1 L2 R2 L1 L1 R2, Select | C-up C-right R L C-up C-up L, Z |
| 5 Play Blur | L1 L2 L2 L1 L2 L2 L1, Select | C-up R R C-up R R C-up, Z |
| 6 nameless (MAP20) | L1 R1 L1 L1 R1 R1 R1 L1 L2 R1 L2 L1 R2 R1 R2 L1, Select | C-up C-right C-up C-up C-right C-right C-right C-up R C-right R C-up L C-right L C-up, Z |
| 7 Debug | L1 L1 L1 R1 R1 R1 R2 R2 R2 L2 L2 L2, Select | C-up C-up C-up C-right C-right C-right L L L R R R, Z |
| 8 level chooser (gate) | L1 L1 L2 R1 R1 R2, Select | C-up C-up R C-right C-right L, Z |
| 9 track chooser | L1 L1 L1 L1 R1 R1 R1, Select | C-up C-up C-up C-up C-right C-right C-right, Z |
| 10 unlock all | L1 L1 L1 L1 L1 R1 L1 L1 L1 L1 R1 L1 L1 L1 R1 L1 L1 R1 L1 R1 R2 **L2 L1 R1**, Select (USA: … R1 R2 **R1 L1**, Select) | C-up C-up C-up C-up C-up C-right C-up C-up C-up C-up C-right C-up C-up C-up C-right C-up C-up C-right C-up C-right L **R C-up C-right**, Z |

* **Regions** (CONFIRMED on the data): Europe, Germany and Japan have identical codes in 66-byte
  records (as on PC). The **USA** program uses **50-byte records** (at most 24 values) and a
  shorter unlock-all code; Europe, Germany and Japan have that code one button longer, which no
  longer fits 24 values (presumably why their records, like the PC's, are 66 bytes). Like its level data,
  the USA program uses the older layout although it is dated 11 days after Europe's
  (`NOTES.md`, build order).
* **Japan's option bits** (CONFIRMED from the code, 2026-12-04): Japan reads and writes
  `game_pref+0x22` as 16 bits. The cheat bits (0x01–0x80) keep their places, bit 0x100 is set
  and cleared by two other routines (meaning open), and two Japan-only menu options sit above
  them: **0x200
  "View Combos"** and **0x400 "Vibrations"**. Its save keeps them with the cheat states, and
  `clear_all_cheat` was rewritten ([versions.md](versions.md), "Japan against Europe").
  The **N64** uses the same two bits (0x200 "View Combos", 0x400 "Rumble Pak") and adds **0x800
  "Adrenaline"** (CONFIRMED as code, 2026-12-05, [menus.md](menus.md) section 5).

| Program | Code table | Level table | MAP20 sector list |
|---|---|---|---|
| Europe | 0x8008A210 | 0x80083430 | 0x800192E0 |
| Germany | 0x80089D04 | 0x80082F24 | 0x800192E0 |
| Japan | 0x80089C78 | 0x80084E44 | 0x80019308 |
| USA | 0x80088594 (50-byte records) | 0x800818EC | 0x80019258 |

* **MAP20 room on PS1** (CONFIRMED, Europe; tables present in all four regions): the level table
  has the same hidden 21st entry (map 20); the start-of-game code keeps the chosen level and
  sets level 20 when flag 0x4000 (the nameless cheat) is on (0x8001A4F0–0x8001A500); the check
  (sector list referenced at 0x8006ABF0) runs only when the map variable (0x800D9978) is 20,
  loops over the 25 sectors comparing the player's `+0x360`, calls 0x8006AB44 with the index,
  and sets the same flag on the same four sectors as the PC. **USA difference** (CONFIRMED from
  the code, 2026-12-04): its `main` does not keep the chosen level, so when MAP20 ends with
  result 7 the game goes to level 0 instead (`docs/engine/versions.md`).
* **USA level table**: MAP6's "Play Monster" type is 22 (demon) instead of 15, and MAP11's flag
  byte differs (0 instead of 1); all other entries, including the hidden one, match the PC.
* **Play Blur on PS1**: open. The flag is toggled, saved and restored as on PC; switching it also
  clears flag 0x400000 and resets a value (0x800D998C) that a camera-like routine (0x8006146C)
  eases toward 90 each frame while 0x400000 is set. No code drawing a blur was found, so whether
  "Play Blur" does something visible on the PS1 (perhaps a camera effect) needs an emulator test.

## Open

* Play Blur on the PS1; the codes in an emulator (their button names are read from the code).
* What `Reduce` really changes (`Perso` +0x38a), the exact Debug overlay, what menus 16–24
  show (their entries start with empty text), and the hidden "Screen Management" entry.
* Everything above is read from the code; none of it has been tried in the running game.
