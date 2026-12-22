# Saves and passwords (all versions)

Found 2026-12-05 for the Phase 2 check "N64 saving", compared with the PS1 programs and the PC.
Labels: **CONFIRMED in code** = read in the program; **CONFIRMED by running** = the program's own
routine was executed on chosen inputs in `tools/engine/mips_run.py` (a small MIPS interpreter, no
emulator) and its output checked; **HYPOTHESIS** = still to test. No game was run.

Tools: `tools/engine/passwords.py` (the password format, and `check`, which runs the four
programs' own encoders and checkers against it), `tools/engine/mips_run.py` (the runner),
`tools/viewers/saves.html` (make and type passwords, read your own save files: PC, PS1 memory
card images, N64 Controller Pak images).

## Summary

* **One save record in every version**: 384 bytes (0x180), the layout of a PS1 memory-card save
  (header, title, icon) followed by the game's own data and a checksum. The PC and the N64 kept
  it. The PS1 and the PC store numbers little-endian, **the N64 big-endian**. Only the PS1
  programs put an icon in it.
* **Where**: PS1, one save per memory card under a regional name; N64, one Controller Pak note
  of 2 pages; PC, six files `nightmare.0` to `nightmare.5`.
* **Passwords** in PS1 Europe, Germany, USA and the N64 (none in Japan or on the PC): 8 symbols
  of 3 bits holding the next level, hero, lives, weapon upgrade and Hard, plus three check
  symbols. The same game state gives the same values on the PS1 and the N64. CONFIRMED by
  running on every game state in all four programs.
* New bugs: **B31** (the N64 save does not check that the write worked), **B32** (showing a
  password lowers lives above 31 to 31), **B33** (Europe, Germany and the N64 refuse one valid
  password), **B34** (the USA's finished-game password leaves the level counter at 20).
  [../BUG_LIST.md](../BUG_LIST.md).
* Corrected elsewhere: `game_pref+4` bit 0x8000 ("start with the level's own item stock") is not
  dormant on the consoles: their password checkers set it, because a password holds no items.

## 1. The record (0x180 bytes)

| Offset | Bytes | Content | Source (PC names) |
|---|---|---|---|
| +0x000 | 4 | 'S' 'C' 0x11 0x01: the PS1 save header (static icon, 1 block) | written by every version |
| +0x004 | 64 | title: the game's name in full-width Shift-JIS letters | `Ascii2Sjis`, one call per letter |
| +0x060 | 32 | icon palette, 16 colours of 15 bits | PS1 only (below) |
| +0x080 | 128 | icon bitmap, 16 × 16, 4 bits a pixel | PS1 only |
| +0x100 | 2 | **level to play next**: the level just finished + 1, so 20 = the game is finished | `level` + 1 |
| +0x102 | 2 | hero: 0 Ignatius, 1 Nadia | |
| +0x104 | 2 | lives | `DAT_00933512` |
| +0x106 | 2 | health | the hero object: PC +0x35A, N64 +0x39E |
| +0x108 | 2 | weapon upgrade, 0–3 | `BoardItem` high half |
| +0x10A | 2 | selected item slot | `BoardItem` low half |
| +0x10C | 34 | item counts, slots 0–16 ([../engine/items.md](../engine/items.md)) | 0x933564 |
| +0x12E | 34 | **item kinds the hero has had**, slots 0–16: 1 once the slot's item was picked up (`GT_AddHeroBoardItem`) or carried at level start (`set_it_board_defs`). Enemies that drop an item pick a random kind from these ([../engine/items.md](../engine/items.md), `set_perso_dead_item`). CONFIRMED in code (PC), 2026-12-05 | 0x9335A8 |
| +0x150 | 2 + 2 | music volume, effects volume | `game_pref` +8, +0xA |
| +0x154 | 1 + 1 | screen position x, y (defaults 10, 5) | `game_pref` +0x18, +0x19 |
| +0x156 | 2 | brightness | `game_pref` +0xC |
| +0x158 | 1 | Hard | `game_pref+4` 0x8000000 |
| +0x159 | 8 | stick calibration | `game_pref` +0x1A..+0x21 |
| +0x161 | 10 | 1 = cheat entry unlocked, for entries **8, 9, 0, 2, 1, 3, 4, 6, 5, 7** | see below |
| +0x16B | 8 | 1 = cheat switched on, for entries **0, 2, 1, 3, 4, 6, 5, 7** | the cheat flags |
| +0x173 | 3 | N64 only: View Combos, Rumble Pak, Adrenaline | `game_pref+0x22` (N64) |
| +0x176 | 6 | unused, 0 | |
| +0x17C | 4 | checksum: the sum of the bytes +0x000..+0x17B | |

* **Proof.** PC: `CARD_SaveOurGame` and `CARD_LoadOurGame` (CONFIRMED in code). Which cheat
  entry each byte belongs to: the PC loader passes the entry's record to `make_cheat_on` /
  `set_cheat_on_off` in a register (the decompiler hides it; the x86 code shows the records,
  0x42 bytes apart from 0x4BDEF0). N64: its own save routine (0x80016384) was **run** on a
  marked game state and then on one flag bit at a time; every value landed at the offset above,
  big-endian, and the checksum matched (CONFIRMED by running). PS1: the same routines read in
  the four programs (CONFIRMED in code).
* **Unlock bytes.** +0x161 is `game_pref+4` 0x10000 (entry 8, the level chooser), +0x162 is
  0x80000 (entry 9, the track chooser), +0x163..+0x16A are the eight bits of `game_pref+0x22`
  (bits 0x01–0x80). The N64 reads `+0x22` as 16 bits (big-endian, so the cheat bits are its byte
  +0x23) and saves its bits 0x200 / 0x400 / 0x800 as View Combos, Rumble Pak and Adrenaline
  (+0x173..+0x175); bit 0x100 is not saved (CONFIRMED by running). These three bytes are the ones
  [../engine/menus.md](../engine/menus.md) found at 0x800AFAD3–0x800AFAD5: the save buffer is
  0x800AF960.
* **On / off bytes.** Unlimited `+4` 0x10000000, Cut Body `+0` 0x8, Reduce `+0` 0x20000 on the
  PC and the PS1 but **`+4` 0x800000 on the N64** (CONFIRMED by running; [../engine/cheats.md](../engine/cheats.md)),
  Play Monster `+4` 0x1000, Disable Combos `+4` 0x20000, the nameless entry `+4` 0x4000, Play
  Blur `+4` 0x200000, Debug `+4` 0x4000000.
* **Saving after the last level** (the next level would be 20) first unlocks entries 8, 0 and 3,
  so a finished game's save carries them (CONFIRMED in code, PC and N64).
* **Icon.** Every version clears the 384-byte buffer, writes the header and title, then calls the
  PS1 library's `StoreImage` twice to copy the icon's palette and picture from video memory. In
  the PS1 programs that is the real library routine (Europe 0x80077D6C, read). On the PC
  (`psxStoreImage`) and the N64 (0x80070DD4) it is empty, so their saves carry no icon: 160 zero
  bytes (CONFIRMED in code; on the N64 also by running).

## 2. Where each version keeps it

### PS1

One save per memory card, a one-block file whose first 384 bytes are the record. Its name is
the disc's code: **BASLUS-00582** (USA), **BESCES-00582** (Europe), **BESCES-00684** (Germany),
**BISIPS-60027** (Japan), so a save does not carry over between regions. Saving checks the card
state, an existing save (asks before overwriting), the free space and the result of the write,
each with its own screen: menus 0x1D, 0x11, 0x1E, 0x13, 0x15 in Europe and Japan, one higher in
the USA (CONFIRMED in code). Germany's routines were not read.

### N64: the Controller Pak

* **The note.** Company code "52" (0x3532), game code "NNCE" (0x4E4E4345), name
  "NGHTMR CREATURES", no extension. The name is turned into Controller Pak letters with the
  game's own 66-entry table (0x800A26F8; it is the standard Pak character set: space 0x0F, digits
  from 0x10, A–Z from 0x1A, then a few signs). CONFIRMED by running the game's find routine and
  catching what it passes to the system library. The note is given 2 pages (512 bytes) for the
  384-byte record.
* **The routines.** The libultra Controller Pak functions were identified by their arguments:
  `osPfsFindFile` 0x8008AF70, `osPfsAllocateFile` 0x80088BA0, `osPfsReadWriteFile` 0x8008A900,
  `osPfsFreeBlocks` 0x8008B3E0, `osPfsNumFiles` 0x8008B4F0, `osPfsFileState` 0x8008AD30,
  `osPfsDeleteFile` 0x8008A460, `osPfsChecker` 0x8008BED0, `osPfsInitPak` 0x8008B5F0,
  `osMotorInit` 0x8008C600. The game wraps them: find the note 0x8007C14C, read 0x8007C1E4,
  allocate and write 0x8007C2B4, free pages 0x8007C38C, free note slots 0x8007C3F0, delete
  0x8007C0BC / 0x8007C010, note name and size 0x8007BF50, repair 0x8007BEF0 (`osPfsChecker`),
  "is a Pak plugged in" 0x8007C088, letters ↔ ASCII 0x8007C4B0 / 0x8007C45C. What is in the slot
  (0x8007F2C4): 0 nothing or an error, 1 a Rumble Pak, 2 a working Controller Pak, 3 unknown or
  corrupt. The PS1 memory-card routines (`CARD_*`) are still there with the same jobs, now calling
  these wrappers; the PS1's "format card" became **repair** ("Repairing Ok...").
* **Saving** (0x80016384, CONFIRMED in code, the record part by running): a Rumble Pak in the
  slot → menu 18; unknown or corrupt → 31; nothing → 17; the note exists → 32 ("Already
  Contains…": yes deletes it and saves again); fewer than 2 free pages → 21. Then it writes and
  shows "Saving Ok..." **without looking at the result**, and it never checks for a free note
  slot (a Pak holds 16 notes). Only the start-up check (0x8005094C, before the intro scene)
  counts the free note slots. **B31.**
* **Leftover**: the PS1 USA save name "BASLUS-00582" is still in the cartridge (0x800007E0),
  unused.

### PC

`CARD_Check` always answers "card present". Six slots: files `nightmare.0` to `nightmare.5` in
the install folder (the name is built as install folder + `>nightmare` + `.N`; `>` is the engine's
path separator), each exactly the 384-byte record. The slot list shows hero and level ("Ignatius / Sewer Snake…" for level 2;
CONFIRMED by running, a test record in run "saves 10") or "Empty Slot N". `BN_NC_DeleteGame` deletes a slot's file: the save menu calls it (through `CARD_DeleteFile`, a jump the first reading missed) just before writing a new save into a used slot (CONFIRMED in code, 2026-12-11). The port's `saves_per_user` moves these files to a folder of the user's ([../PROXY.md](../PROXY.md)). The checks and screens are the
PS1's (same menu numbers as Europe). CONFIRMED in code.

## 3. Loading, version by version

A record whose checksum does not match is refused: the PC, PS1 Europe (menu 20) and the N64
(menu 22) were read; the other PS1 programs use the same routine.

| | Normal save | Finished game (level 20 saved) | Settings restored |
|---|---|---|---|
| PS1 Europe, Japan | Choose Level (menu 35) set to the saved level | level 1, entries 8, 0 and 3 unlocked, cheat menu (38) and hero choice | volumes, brightness, screen, calibration, cheats |
| PS1 USA | the level starts at once | level 1 and the main menu (11), no unlocking | (not read) |
| PS1 Germany | not read | not read | not read |
| N64 | the level starts at once | as Europe, cheat menu 41 | as Europe, plus View Combos, Rumble Pak, Adrenaline |
| PC | the level starts at once | as Europe | screen, calibration, cheats; **not** the volumes and brightness |

CONFIRMED in code. "Starts at once" = the load sets `game_pref+4` 0x2000200 and a 30-frame
timer. The PC leaves out the volumes and brightness on purpose: at start `init_pref` takes them
from the PC's own settings (registry), so a save cannot overwrite them. N64 load errors: Rumble
Pak 19, corrupt 43, nothing 16, no saved game 20, read or checksum error 22.

## 4. Passwords

### The format (CONFIRMED by running, all four programs)

Eight symbols, each a value 0–7. With N = the level to play next (1–20, 20 = the game is
finished), H = hero, X = lives (at most 31), U = weapon upgrade, D = Hard:

| Symbol | Holds |
|---|---|
| 1 | H × 4 + N div 8 |
| 2 | N mod 8 |
| 3 | X div 4 |
| 4 | (X mod 4) × 2 + U div 2 |
| 5 | U mod 2 + D × 4 (the value 2 is never set and is ignored) |
| 6 | (N − 1 + X) mod 7 |
| 7 | (N + 1 + U) mod 7 |
| 8 | (X + U) mod 7 |

| Value | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| PS1 | Triangle | Circle | Cross | Square | Up | Down | Left | Right |
| N64 | C-up | C-right | C-down | C-left | Up | Down | Left | Right |

PS1: Select deletes, Start enters. N64: B deletes, A enters. The text is drawn with font
characters 0x7B–0x82 (PS1) and 0x90–0x93, 0x80–0x83 (N64).

* **The check.** The checker rebuilds N, H, X, U and D from symbols 1–5 and accepts the password
  if symbols 6–8 match and N ≤ 20. The remainders are C remainders: with N = 0 and X = 0 the
  first is −1, which no symbol matches. N = 0 with X ≥ 1 is accepted (level 1); no version shows
  such a password.
* **The encoder** sits in the menu-layout routine: an entry with flag 0x100000 gets the password
  of the current game as its text ([../engine/menus.md](../engine/menus.md)). It first lowers
  lives above 31 to 31 **and writes that back into the game**: showing the password costs the
  extra lives (**B32**, CONFIRMED by running).
* **One valid password is refused** by Europe, Germany and the N64: 6 4 2 3 5 0 3 5 (finished
  game, Nadia, 9 lives, upgrade 3, Hard). They compare the typed text with a stored copy (the
  first 7 symbols). The USA, an older program, accepts it. HYPOTHESIS: blocked on
  purpose after the USA release; why is not known. **B33.**
* **Proof.** `passwords.py check --all` ran each program's own encoder on all 10,560 game states
  (20 levels × 2 heroes × 33 lives, the last to test the cap, × 4 upgrades × 2) and its own
  checker on 24,561 typed passwords (every encoded one, 10,000 random ones, 4,000 with one symbol
  changed, the refused one): every result matched the model, in all four programs.

### What an accepted password does (CONFIRMED by running)

Every version sets the level, hero, lives, upgrade and Hard, gives full health (0x1000
Ignatius, 0xC0C Nadia) and selects the pistol (slot 13). A normal password also sets
`game_pref+4` 0x8000 (next part); a finished-game password sets no flags. Then (the unlocking of
entries 8, 0 and 3 was read in the code; the runs skipped that call):

| | Normal password | Finished game (N = 20) | Wrong |
|---|---|---|---|
| Europe, Germany | Choose Level (menu 35) at that level | level 19, entries 8, 0 and 3 unlocked, cheat menu (38) with the level chooser and the hero choice | menu 24 |
| USA | the level starts at once (`+4` 0x2000000, 30-frame timer) | level counter **stays 20**, entries 8, 0, 3 unlocked, main menu (11) | menu 25 |
| N64 | the level starts at once (as the USA) | as Europe, cheat menu 41 | menu 26 |

The USA's level 20 is one past the last level. In the level table the 21st entry is MAP20, the
hidden menu test room ([../engine/cheats.md](../engine/cheats.md)); whether Start Game then resets
the counter or loads that room is not checked (**B34**, HYPOTHESIS for the effect).

### Why a password start takes the level's own item stock

A password holds no item counts. `game_pref+4` 0x8000 makes `init_board_val` fill the item slots
from the level file (`.003` offset 0xF4; [../engine/game-flags.md](../engine/game-flags.md)), so
each level supplies a fair starting kit. The PS1 Europe and USA `init_board_val` test the bit
like the PC's (CONFIRMED in code, `ps1_compare.py bits`). The PC clears it there; the PS1 twins
do not, and where the consoles clear it is not checked. On the PC nothing sets it (no password
code): that is why it looked dormant.

### Japan and the PC

No password code: the main menu and the end-of-level screen do not offer passwords. The password
screens are still in the menu tables and open only in the MAP20 test room
([../engine/menus.md](../engine/menus.md)).

## 5. How the runner works (`tools/engine/mips_run.py`)

A plain MIPS interpreter for self-contained routines: integer instructions, loads and stores
(also the unaligned ones), branches with their delay slot and the N64's "likely" branches. The
program is copied into a 4 MB memory at its load address; calls can be run or replaced by Python
stubs (drawing, sound, the Controller Pak). Two set-up details matter:

* PS1: `$gp` must be the value the start-up code sets with `lui` / `addiu` (Europe 0x80090ACC,
  Germany 0x800905C0, USA 0x8008EDA0, Japan 0x80090414). The PS-X EXE header's `$gp` field is 0 in
  all four programs. A first version used that 0, and low addresses happened to work.
* N64: the 1 MB copied from the cartridge is longer than the program, so the variables area
  holds leftover bytes; the boot code clears 0x800A4AF0..0x80136720 before the game starts, and
  the runner does the same.

## 6. Open

* Germany's save and load routines (assumed to be Europe's: [../engine/versions.md](../engine/versions.md)).
* The USA's level 20 after a finished-game password (B34): what Start Game does next.
* Whether any end-of-level screen shows a finished-game (N = 20) password, so whether a player
  can be shown the refused password (B33).
* Where the consoles clear `game_pref+4` 0x8000 after a password start.
* (Done 2026-12-05: the second table at +0x12E holds the item kinds the hero has had; section 1.)
* In an emulator (Phase 3): the N64's "Saving Ok..." with a full or removed Pak (B31), the
  regional saves on a card, the N64 options after loading (B25).
