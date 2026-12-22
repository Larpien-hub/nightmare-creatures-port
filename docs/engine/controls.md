# Controls and input (all versions)

Phase 2 comparison, 2026-12-05. Everything here comes from reading the programs' code (the PC
through Ghidra and its x86 instructions, the PS1 and N64 programs through our MIPS disassembler)
and the control help pages in the menus; **nothing was run**. "CONFIRMED" therefore means
"confirmed in the code" (or in the data where a line says so); how the controls *feel* is a Phase 3
check. Viewer: [`tools/viewers/controls.html`](../../tools/viewers/controls.html) (what each version
does with a stick push of a given size, straight or diagonal, computed from the rules below, plus
the button table; no game data).

## In short

* **One set of buttons everywhere.** All six programs run the game code on the PS1 controller's 16
  buttons, in the PS1 hardware's bit order. The PC and the N64 first translate their own input into
  those bits. CONFIRMED.
* **The PS1 analog stick does move the hero** (all four PS1 programs): half a push walks or turns
  slowly, a full push runs or turns at full speed. The limits are the calibration values, with the
  same defaults in every version. CONFIRMED in code (this was an open check).
* **The PC always tells the game it has a digital pad**, so the PS1's analog code never runs there.
  A PC stick is four on/off directions, each needing 56.25 % of the stick's travel. CONFIRMED.
* **The N64 has the finest stick control**: its own code makes the turning speed and the walking and
  running values follow the push. CONFIRMED in code; what the walking and running values scale:
  HYPOTHESIS.
* **Only the PC lets the player reassign controls** (nine actions, keyboard or joypad). Its joypad
  cannot open the pause menu (only Escape does: new bug B29), its d-pad is never read (B27), and an
  Xbox pad's two triggers can only ever be one control (report R06, explained in section 4.6).
* **Version differences**: Japan dropped the right stick and the two stick clicks; the USA pauses
  at once when the controller is pulled out (B16) and turns at half speed while guarding on any
  pad; the N64 uses an item with L or Z and opens the map from the pause menu only.
* **Controller 2 is read in every version** but is used only as "any button": a starting point for
  co-op (Phase 7).

## Where the code is

| Routine | PC | PS1 Europe | PS1 USA | PS1 Japan | N64 |
|---|---|---|---|---|---|
| `GetControllers` (read the pad; stick → buttons) | 0x43C990 | 0x80071A0C | 0x80070050 | 0x80071374 | 0x800472AC |
| `get_pad` (pause, map, end of the demo) | 0x43C740 | 0x80043A4C | 0x80042D9C | 0x800439EC | 0x800469B0 |
| `GT_PlayPerso` (buttons → the hero's moves) | 0x402B20 | 0x800453FC | 0x80044724 | 0x800453CC | 0x80005880 |
| `init_pref` (default stick limits) | 0x4417F0 | 0x80074328 | 0x800727C0 | 0x80073BE4 | not looked up |

Germany's program has Europe's code; its `GetControllers` is at 0x80071500. PC-only routines are
in section 4, N64-only ones in section 5. The PS1 and N64 addresses are fingerprint matches of the
PC routines, each confirmed by its button masks, constants and callers in the disassembly.

## 1. The buttons the game code sees (all versions)

The pad value has one bit per button, set while the button is held (the PS1 hardware reports a held
button as 0; every version flips the bits first). Controller 2 sits in the upper 16 bits. The
actions come from the hero code (section 3) and the two control help pages (menus 12 and 13, the
same in every version apart from the N64's button pictures).

| Bit | PS1 button | In play |
|---|---|---|
| 0x0001 | Select | opens the map (`set_board_show` pauses and opens map menu 9). N64: uses the item instead (section 5.4) |
| 0x0002 | L3 (left stick click) | PS1 Europe, Germany, USA: block, and every other button is dropped |
| 0x0004 | R3 (right stick click) | PS1 Europe, Germany, USA: adds Use Item |
| 0x0008 | Start | pause menu |
| 0x0010 / 0x0040 | Up / Down | run forward / jump backward (the N64's help says "Move Backward") |
| 0x0080 / 0x0020 | Left / Right | turn |
| 0x0100 | L2 | held, with Left or Right: choose the item |
| 0x0200 | R2 | use the item |
| 0x0400 / 0x0800 | L1 / R1 | side jump left / right; **both together: turn back** |
| 0x1000 | Triangle | jump |
| 0x2000 | Circle | block; with a direction: careful steps (the help pages' "Accurate Move") |
| 0x4000 | Cross | kick; with Up: hard kick |
| 0x8000 | Square | strike; with Up: hard strike; also picks up vials and upgrades |

The pad type is the high half of the controller's ID byte: **4 = digital pad, 7 = analog pad**. The
PC always reports 4, the N64 always 7.

## 2. PS1: from the controller to the buttons

**`GetControllers`** runs every frame. Europe, Germany and the USA read the BIOS pad buffer
(Europe: 0x80090F08); Japan reads the buffer of Sony's newer pad library (0x80090838), the reason
its `GetControllers` was rewritten ([versions.md](versions.md), "A newer Sony library"). Then
(CONFIRMED in code, all four programs):

* **No controller in port 1** (only a digital or an analog pad counts): Europe, Germany and Japan
  re-check for 5 frames and then pause on "No Controller Recognized" (menu 15), but not in a demo,
  a menu or a cut-scene; the USA pauses at once (B16). Japan also resets its vibration effects
  (0x80070EE0).
* **Digital pad** (type 4): the stick bytes are set to X = 0x80 (the centre) and Y = 0xFF. The
  main line's hero code tests the pad type and ignores them; the USA's does not (section 3), and
  Y = 0xFF makes its "Block + Up" test give the careful step, as the main line does for a digital
  pad.
* **Analog pad** (type 7): the left stick's X and Y bytes (0 … 255, centre 128) are compared with
  eight limits kept in the settings (`game_pref` bytes 0x1A–0x21). A **full push** adds the
  direction. A **half push** adds the direction **and Circle**, so the hero walks carefully or
  turns slowly (section 3); a monster player (the "Play Monster" cheat, hero flag `+0x2C8` 0x8000)
  gets no Circle. In a menu (game word 0 bit 0x40000000) the stick adds nothing; while bit 0x100000
  (the map view, HYPOTHESIS name) is set, only full pushes count.

| Limit (byte) | Default | Means | As a share of the stick's travel |
|---|---:|---|---|
| 0x1B / 0x1F | 76 / 10 | forward: half from Y < 76, full from Y ≤ 10 | 41.4 % / 92.2 % |
| 0x1D / 0x21 | 177 / 236 | back: half from Y > 177, full from Y ≥ 236 | 39.4 % / 85.0 % |
| 0x1A / 0x1E | 77 / 19 | left: half from X < 77, full from X ≤ 19 | 40.6 % / 85.2 % |
| 0x1C / 0x20 | 178 / 236 | right: half from X > 178, full from X ≥ 236 | 40.2 % / 85.0 % |

The defaults are the same in all four PS1 programs and in the PC's `init_pref`. CONFIRMED.

* **Right stick** (Europe, Germany, USA): pushed far left or right (below 0x10 / above 0xF0) it
  gives L2 + Left / Right, i.e. it chooses the item, when the left stick gives no left or right.
* **Stick clicks** (Europe, Germany, USA): L3 replaces everything with Circle alone; R3 adds R2
  (Use Item).
* **Japan has neither**: no right-stick test and no L3 / R3 test anywhere in its program. CONFIRMED
  in code.

**Calibration** (menu 37 "Controller Calibration", offered in Europe, Germany and the USA; Japan
removed the entry and kept the screen; the PC and the N64 keep the screen with nothing leading to
it, [menus.md](menus.md) section 7). The player holds the stick at the centre and at the four
extremes. The code (PC `build_menu_prim` 0x437486–0x437577, Europe 0x80069628–0x80069760) clamps a
low extreme to at most 0x40 and a high one to at least 0xC0, then sets each half-push limit halfway
between the centre and that extreme and each full-push limit one step inside the extreme. The
decompiled text seems to leave the centre out of the up and down limits, but the machine code
includes it (PC and Europe), so the calculation is right. The limits are saved with the game
(`CARD_LoadOurGame`). CONFIRMED in code.

**Diagonals** (HYPOTHESIS): if a DualShock's stick reaches about 71 % on each axis when pushed fully
diagonally (a round range), a diagonal push never passes the 85–92 % full-push limits: the hero
walks and turns slowly instead of running. The viewer's "diagonal" switch shows it. The real stick
range needs a test.

## 3. The hero: `GT_PlayPerso` (all versions)

The same logic on the PC and the four PS1 programs (the PC's copy keeps the analog tests, which the
PC never reaches). Move numbers are the game's own. CONFIRMED in code unless marked.

* **Select held**: the hero does nothing.
* **L2 + Left / Right** (fresh press): choose the previous or next item.
* **Not blocking**:
  * L1 → side jump left (move 21), R1 → side jump right (22), **L1 + R1 → move 9, "Turn Back"**
    (named by the help pages). A monster player gets moves 3 / 4 instead.
  * Up → run (move 6); Up with Square / Cross → hard strike / hard kick, with Triangle → move 0x13
    (HYPOTHESIS: a running jump).
  * Square + Cross together → `GT_SetHeroAssault`, once a counter (PC 0x8EA544) reaches 4 (what the
    attack and the counter are: not identified).
  * Down → `GT_SetHeroArriere` (the backward jump); R2 → use the item (`GT_TestUseBoardItem`);
    Square also picks up vials and upgrades (`GT_RecupFiole`, `GT_RecupUpgrade`).
* **Blocking** (Circle, or a half push): Up / Down → careful step forward / back (moves 1 / 2), L1
  / R1 → careful side steps (3 / 4); no direction → guard (`GT_PeopleDo_Protection`).
* **Analog pad only** (pad type 7: Europe, Germany, Japan, and the PC's unused copy): a sideways
  half push turns at half speed; a forward half push walks only when the real Circle is not held
  (checked through `GetNormalController`); a full forward push with a sideways half push still runs;
  a full forward push allows the strike and the kick.
* **USA: no pad-type test.** The main line picks the turning speed from the stick alone (half
  speed only for an analog half push) and turns a digital pad at full speed. The USA instead turns
  at half speed whenever Block is held and the stick is not pushed fully sideways. A digital pad's
  X byte sits at the centre, so on a digital pad **Block + Left / Right always turns at half
  speed** (USA 0x80044B98–0x80044C30); so does Block + d-pad on an analog pad. Which was intended:
  HYPOTHESIS (BUG_LIST section 3).

**Turning speed** (`GT_GetSpeedRotation`, PC 0x4020C0): each frame the hero turns by the turning
speed times the time since the last frame (`GT_AnimPersoWait`, `GT_AnimPersoNormal`,
`GT_AnimPersoAction`), halved for a half-speed turn. The speed eases toward a target in steps of
1/16: 327, or 490 for a monster player, 81 more in one state (`+0x388` = 1), doubled in a fight.

## 4. PC (`NC.EXE`)

### 4.1 A pretend PS1 pad (CONFIRMED in code)

`UpdateCriticalEvent` (0x46B970) calls `EMUL_SetPAD` (0x4522F0) every frame. It handles the window's
events (`LSYS_UpdateEvent`), reads every joypad (`JOY_Refresh`, 0x458E90: up to 16 DirectInput
devices, each with its full state), turns the held keys and joypad inputs into buttons through the
bindings (`bn_findpad`, 0x448F80), and writes a PS1-style buffer: **controller 1 is a digital pad**
(type 4) with those buttons, **controller 2 is absent**. `InitControllers` (0x43C860) and
`CheckControllers` (0x43C8B0) then work as on the PS1. So on the PC:

* the analog code (half pushes, calibration limits, right stick, L3 / R3) never runs;
* the "No Controller Recognized" pause cannot happen (port 1 is always filled);
* controller 2 never exists.

The hero routine calls `GetControllers` itself. The menus (`build_menu_prim`) and `get_pad` also
add the fixed keys (section 4.3), which the hero never sees.

### 4.2 Bindings and defaults (CONFIRMED in code)

An action is a record (`BN_setkey`, 0x448EE0): up to a few inputs that must all be held, and the
button bits they give. `bn_findpad` walks the records in order; when all inputs of a record are
held it uses them up and adds the bits. Combination records come first. `InitKeyboard` (0x401080)
builds the records from one of two tables of 18 entries: `key_tab` (0x933980) when the control type
is KeyBoard, `joy_tab` (0x933720) when it is JoyPad. Entries 0–8 are the nine actions in the menu,
9 is empty, 10–17 are the four directions twice (arrow keys and joystick 1), which the menu does not
offer. Defaults are written by `BN_Main` when no settings were saved (`InitControl` = 0).

| Entry | KeyBoard action (menus 41 / 49) | Gives | Default | JoyPad action (menus 46 / 48) | Gives | Default |
|---|---|---|---|---|---|---|
| 0 | Strike | Square | Left Ctrl | Strike | Square | button 4 |
| 1 | Kick | Cross | Space | Kick | Cross | button 1 |
| 2 | Block | Circle | Left Shift | Block | Circle | button 2 |
| 3 | Jump | Triangle | Numpad 0 | Jump | Triangle | button 5 |
| 4 | Next Item | L2 + Left | Numpad 1 | Side Jump Left | L1 | button 7 |
| 5 | Previous Item | L2 + Right | Numpad 2 | Side Jump Right | R1 | button 8 |
| 6 | Use Item | R2 | Enter | Use Item | R2 | button 3 |
| 7 | Side Jump (a modifier) | with Left: L1; with Right: R1; with Down: L1 + R1 (turn back) | Left Alt | Browse Item | L2 | button 6 |
| 8 | Map | Select | Tab | Map | Select | button 10 |
| 10–17 | directions | Up, Down, Left, Right | arrow keys, joystick 1 | directions | same | arrow keys, joystick 1 |

**Nothing gives Start**, so no joypad button opens the pause menu (B29). The joypad's Map button
opens the map, which also pauses.

### 4.3 Fixed keys (CONFIRMED in code)

`build_menu_keyboard` (0x4366E0) adds keys that cannot be changed: **Escape** = Start during play
(the only pause) and Triangle (back) in menus; Enter and Space = Cross; the arrow keys =
directions; Page Up / Page Down = L1 / R1; numpad − / + = Square / Circle. A Triangle bit survives
only while Escape is held. On the four key-set-up menus (0x29, 0x2E, 0x30, 0x31) the pad input is
cleared while a key is being chosen. During play its result reaches only the pause and map tests
(`get_pad` keeps it as `old_pad` to catch fresh presses); the hero routine never sees these keys.

Two leftovers: `PadRead` (0x452F00, a fixed key map) has no caller, and neither has
`SB_FixGameControllerSensibility` (section 4.5) ([UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L17).

### 4.4 Choosing a key (CONFIRMED in code)

The menu shows "?" on the entry being changed (`config_key_set`, 0x4339B0). `get_config_key_pressed`
(0x436660) asks `BN_GetKeyNotUsed` (0x401040), which refuses an input already used by a direction
(entries 10–17). Other actions' inputs are not refused (HYPOTHESIS: a key given to two actions only
works for the first, because a record uses up its keys). Then `InitKeyboard` rebuilds the records.
The input comes from `DA_ReadEntry` (0x4546E0): a joypad input first (`DA_ReadJoy`), otherwise the
first held key, from code 0 to 255, **that has a name** in the key-name table (`tblKey`,
0x4C0F10–0x4C1150). That table names the letters, digits, arrows, Tab, Caps Lock, Space, Enter,
Backspace, Page Up / Down, Home, End, Insert, Delete, the numpad's digits and + − × ÷, both Shifts,
Left Ctrl and Left Alt. **It names key 0xA3 "RIGHT ALT", but 0xA3 is Right Ctrl**, and it has no
entry for the real Right Alt (0xA5), the function keys or the punctuation keys, so those cannot be
chosen at all (B30). Escape is skipped on purpose. (The port's `key_names` adds them:
[../PROXY.md](../PROXY.md).) The Shift, Ctrl and Alt entries (0xA0–0xA5) of the key array come
from DirectInput's keyboard each frame, not from Windows' key state (`LSI_UpdateKeyboard`,
0x45EE80; CONFIRMED in code).

### 4.5 The joypad (DirectInput 5; CONFIRMED in code)

`JOY_InitHardware` (0x458BF0) creates DirectInput (version 0x500) and opens every joystick
(`JOY_EnumJoysticksCallback`, 0x458C40) with **exclusive and background** access (cooperative level
9), sets X and Y to the range −1000 … 1000, reads the Z axis's range as it is (`ZMax`, 0x5B6898)
and switches auto-centring off.

A binding is a 32-bit code. Low byte other than 0xFF: a Windows key code. Low byte 0xFF: a joypad
input, with bits 8–14 the joystick (0 = the first), bit 15 a naming flag ("Joy" or "Jpd" in the
menu), bits 16–23 a direction (0 Left, 1 Right, 2 Up, 3 Down, 4 "Axe3") and bits 24–31 a button
**counted from 1** (0 = no button: a direction). `Inter_ConvertInput` (0x4541C0) subtracts 1 before
asking DirectInput, so "button 4" is the fourth button as the Windows game-controller panel numbers
them.

* **Directions** (`JOY_GetJoyDirection`, 0x458F20): Left / Right / Up / Down read the X or Y axis's
  share in that direction (0 … 1, straight line, `ConvertRange` 0x459010); Axe3 reads Z (section
  4.6). The value is clamped to 0 … 1 and raised to the power 0.5 (`SB_JoySensibility`, 0x4C1168),
  and it counts as held from 0.75 (`BN_GetCode`). So **a direction needs 56.25 % of the stick's
  travel** (axis value 563). A routine that would set other sensitivities (0.8397 for joypads, 5.05
  for keys) is never called. While a new binding is being chosen, a direction must pass 81 %.
* **Buttons**: up to 128.
* **The d-pad (POV hat) is never read** (B27). The port's `dpad` patch writes it into X and Y
  ([../PROXY.md](../PROXY.md)).

### 4.6 Xbox pads and report R06

**The rule (CONFIRMED in code):** Axe3 is the Z axis. With Z at its maximum or above, the value is
the maximum (held after the clamp); below 0 it is 0; otherwise it is 1 − Z/ZMax. With the square
root and the 0.75 test, Axe3 counts as held when Z is at most 43.75 % of its range, or at its very
top.

**What this does with an Xbox 360 pad (HYPOTHESIS: the usual behaviour of Windows' driver for it).**
DirectInput shows both triggers as the one Z axis: resting in the middle, one trigger moves it down
and the other up. At rest the value is 0.5 (√ = 0.71): not held. The trigger that lowers Z fires
Axe3 after about an eighth of its pull; the other fires it only when pulled all the way. Both pulled
fully cancel out. So the two triggers can never be two different actions, which is report R06
("both triggers act as one control"). Its d-pad is B27.

**Defaults on an Xbox 360 pad (HYPOTHESIS: Windows usually numbers its buttons 1 A, 2 B, 3 X, 4 Y,
5 LB, 6 RB, 7 Back, 8 Start, 9 and 10 the stick clicks):** Strike Y, Kick A, Block B, Jump LB, side
jumps Back and **Start**, Use Item X, Browse Item RB, Map the right stick click.

### 4.7 Saved settings (CONFIRMED in code)

`LoadConfiguration` (0x449430) reads the control type (4 bytes), `joy_tab` and `key_tab` (72 bytes
each) from the registry ([pc-system.md](pc-system.md), "Folders, CD and saves") and sets
`InitControl` = 1, which keeps the defaults from being written over them. `BN_NC_SetControlType`
(0x401410) changes the control type and rebuilds the records. The direction entries (10–17) are in
the saved tables, so only an edit of the saved settings could move them (HYPOTHESIS that the game
then honours it).

## 5. N64

### 5.1 The translator (0x80071D8C–0x80072198; CONFIRMED in code)

The N64 program keeps the PS1 game code and puts a translator in front of it. Every frame it reads
the N64 controllers and writes PS1-style buffers with **pad type 7** (analog). Small helpers stand in
for the PS1's pad routines (0x80071D34 stores the two buffer addresses at 0x8009FF40 / 0x8009FF44;
0x80071D64, 0x80071D6C, 0x80071D74 and 0x80071D7C do nothing).

| N64 | Becomes | In play |
|---|---|---|
| B | Square | strike |
| A | Cross | kick |
| C-left | Triangle | jump |
| C-down | Circle | defend, careful steps |
| C-up / C-right | L1 / R1 | side jumps; both: turn back |
| L | R2 | use the item |
| R | L2 | with left / right: choose the item |
| Z | Select | use the item (section 5.4); confirms cheat codes |
| Start | Start | pause |
| stick, d-pad | directions | move |

* **Stick**: the N64 value is scaled by 127 / 80 (the divisor 80 at 0x8009FF4C, HYPOTHESIS: the
  range of a real N64 stick). When both axes are off centre, the round range is stretched to a
  square (the larger axis becomes the push's full length), so **a full diagonal push is a full push
  on both axes**. Clamped to ±127 and written as the PS1 left stick (Y flipped), and copied into the
  right-stick bytes.
* **D-pad**: sets the directions and puts the stick bytes at their ends (a full push).

### 5.2 `GetControllers` on the N64 (0x800472AC–0x800475C0; CONFIRMED in code)

Fixed limits replace the calibration bytes. Left / right from 31 (of 127), without Circle. Forward
and back: 31–69 walk (adds Circle for the hero, not for a monster), 70 and more run. With a menu
open (game word 0 & 0x40108040) a plain four-way test at 31. In terms of the N64 stick (±80): a
direction from 25 % of the travel, a run from 56.25 %. Controller 2 (buffer +0x22) goes into the
upper 16 bits. Hero pointer 0x800B4B70; the N64's hero fields are shifted (its `+0x30C` is the
PC's `+0x2C8`).

### 5.3 Proportional control (new on the N64; CONFIRMED in code)

* **Turning**: |X| × 327 / 127 (0x8000415C, called from 0x80003F10) or |X| × 655 / 127
  (0x800041BC, called from 0x80003BF8), times the time since the last frame. 327 is the PS1 and PC
  turning target, 655 about its doubled fight value (HYPOTHESIS that 0x800041BC is the fight case).
  There is no separate half-speed turn: the speed follows the push.
* **Walking**: a value of 16 + 64 × clamp(|s|, 30, 70) / 70, so 44 … 79 over the walking range (48
  for the d-pad), computed in 0x800052E8 (called from 0x80034850 and 0x8005094C).
* **Running**: 28 + 16 × (58 − min(Y byte, 58)) / 58, so 28 … 43 over the running range (44 for the
  d-pad), computed in 0x8000542C (called from 0x800E18C8).
* Both only for the hero (not a monster player) and only while `+0x3D2` is 0. **What the two values
  scale is HYPOTHESIS** (probably the speed of the walk and run animations).
* Leftovers: 0x8000421C and 0x8000428C are uncalled copies of the walking and running formulas; the
  hero routine (0x80005880) still compares the stick with the calibration bytes 0x1A, 0x1C and 0x1E,
  which no longer changes anything.

### 5.4 Pause, map and items (CONFIRMED in code)

* **Use Item** in the hero routine accepts R2 **or Select** (mask 0x201), so on the N64 **L or Z**
  uses the item; the help page shows both buttons.
* The N64's `get_pad` (0x800469B0) pauses on a fresh Start as on the PS1, but **Select no longer opens
  the map** (the N64 has View Map in the pause menu). A fresh R (L2) calls 0x8000E78C instead
  (HYPOTHESIS: shows the item board), and A (Cross) calls 0x8006CDD0, next to the story-page code
  (HYPOTHESIS: turns the page).

### 5.5 The help pages' button pictures (CONFIRMED by matching)

The help lines name the same actions in every version, so each picture code can be matched with the
button the translator gives that action:

| Font | Codes |
|---|---|
| PC and PS1 | 0x7F Up, 0x80 Down, 0x81 Left, 0x82 Right, 0x84 L1, 0x85 R1, 0x86 L2, 0x87 R2; the characters `~ } { \|` are Square, Cross, Triangle, Circle |
| N64 | 0x80 Up, 0x81 Down, 0x82 Left, 0x83 Right, 0x8E B, 0x8F A, 0x90 C-up, 0x91 C-right, 0x92 C-down, 0x93 C-left, 0x94 L, 0x95 R, 0x96 Z |

The pictures themselves have not been exported (no N64 font export). The N64's help calls Down
"Move Backward" where the PS1 says "Jump Backward"; what the N64 code does on Down was not read.

### 5.6 Cheat codes

The N64's codes equal PS1 Europe's ([cheats.md](cheats.md)); through the translator they are entered
with **R** (L2), **L** (R2), **C-up** (L1) and **C-right** (R1) and confirmed with **Z** (Select).
CONFIRMED in code; not tried in an emulator.

### 5.7 Rumble Pak (CONFIRMED in code)

A per-frame routine (0x80046D04) keeps 16 effect slots of 5 bytes (0x800B9430); the strongest one
running drives the motor routine (0x8007BDC8, which raises strengths below 0x80 by 0x32). Effects
are started through 0x80046E50 and set up in 0x80046C40. The option "Rumble Pak" uses Japan's
vibration bit (`game_pref+0x22` 0x400). Which events start which effects on the N64: not read
(Japan's list: [versions.md](versions.md), "New in Japan").

## 6. Controller 2

Every version reads controller 2 into the upper 16 bits of the pad value (PS1: port 2; N64: the
second controller; PC: always absent). The only uses found are "any button" tests: ending the
self-running demo, leaving the main menu's opening, `get_pad` in demo mode. (A test in
`set_main_menu` that looked like a two-controller combination reads game flags, not the pad.)
CONFIRMED in code. For Phase 7 the consoles' input side of a second player exists; the PC would have
to fill the second buffer, and the game code has no second hero.

## 7. Differences at a glance

| | PC | PS1 USA | PS1 Europe, Germany | PS1 Japan | N64 |
|---|---|---|---|---|---|
| Pad the game code sees | digital only | digital or analog | digital or analog | digital or analog | analog |
| A stick moves the hero | 4 on/off directions (56.25 %) | half / full push | half / full push | half / full push | in proportion |
| Stick limits | fixed | calibration, offered | calibration, offered | calibration, not offered | fixed |
| Right stick, L3, R3 | – | yes | yes | **no** | – |
| Half-speed turn while blocking | never (digital) | **on any pad** | analog half push | analog half push | in proportion |
| Controller pulled out | cannot happen | pauses at once (B16) | after 5 frames | after 5 frames; resets vibration | not read |
| Vibration | no | no | no | 14 effects, option | Rumble Pak, option |
| Reassign controls | **9 actions** | no | no | no | no |
| Pause | Escape only (B29) | Start | Start | Start | Start |
| Use Item | R2 binding | R2, R3 | R2, R3 | R2 | **L or Z** |
| Map | Map binding | Select | Select | Select | pause menu |
| D-pad | **never read** (B27) | yes | yes | yes | yes |

## 8. For the port

* **Phase 3**: check DirectInput 5's exclusive + background mode on Windows 10/11 and Wine; how
  modern pads show up (Xbox triggers on Z, button numbers); the 56 % stick threshold in practice.
* **Phase 4** (best of all versions):
  * movement: let the PC report an analog pad so the PS1's half / full push code and its limits run
    (the PC already keeps the limits in its settings), or bring over the N64's proportional
    turning and walking (HYPOTHESIS: the best feel; needs a side-by-side test);
  * read the d-pad (B27); a pause binding for the joypad (B29); correct key names and allow more
    keys (B30); joypad defaults that fit modern pads; keep remapping;
  * the right-stick item choice and the stick clicks (Europe), and the N64's second Use Item
    button, as options; the USA's slow turn while blocking as an option at most.
* **Phase 6**: XInput or SDL game controllers with separate triggers; rumble from Japan's 14-effect
  table or the N64's slots; stick dead zones and limits in the menu (the calibration screen still
  exists on the PC).
* **Phase 7**: controller 2 is already read by the game code (section 6).

## 9. Open

* What the N64's walking and running values scale, and which turning helper is the fight case.
* The N64's Down ("Move Backward"), its R-button routine (0x8000E78C) and a pulled-out controller.
* `GT_SetHeroAssault` (Square + Cross) and the counter that allows it; what move 0x13 is.
* The real stick ranges: a DualShock on a diagonal (PS1 running) and an N64 stick (the code
  assumes ±80).
* Whether a key given to two actions works for both.
* Everything above in the running games (Phase 3 captures).

## 10. The port's game pads (Phase 6, patch `gamepad`)

Details of the patch: [../PROXY.md](../PROXY.md) "`gamepad`". In short:

* **XInput** (Xbox pads and the many pads that copy them) is read directly, so **both triggers
  are separate buttons** (11 LT, 12 RT) and the d-pad works (R06 and B27 for these pads). The
  numbers follow DirectInput's usual order for an Xbox pad (1 A, 2 B, 3 X, 4 Y, 5 LB, 6 RB,
  7 Back, 8 Start, 9 and 10 the stick clicks), so a layout saved for the old path still fits.
  If DirectInput already lists the pad, the patch writes into that slot (found by "IG_" in the
  device path or "XBOX"/"XINPUT" in its name: HYPOTHESIS, untested with a real pad); if not, it
  adds a stand-in slot the game then counts as joypad 1. The old path (DirectInput only) still
  works for every other pad.
* **The PS1 analog stick.** With `[input] analog=1` the game is told it has a DualShock (type
  0x73) and gets the left stick's bytes, so the PS1's own walk / run code runs (section 4.1):
  a half push walks, a full push runs, with the limits the PC already keeps in its settings.
  The round stick is stretched to a square so a full diagonal reaches the corner, as the PS1's
  square gate does. The right stick chooses items (PS1 Europe's rule: far left / right).
  CONFIRMED by runs: half push ~45,000 units/s, full push ~205,000.
* **A modern default layout** (`modern_layout=1`; used only while the saved joypad layout is
  still the 1997 default): Strike X, Kick A, Block B, Jump Y, side jumps LB / RB, Use Item RT,
  Browse Item LT, Map Back. Every action can still be changed in SetUp Controls.
* **Keyboard and pad at once** (`both_sets=1`): the game keeps only one control type; the patch
  builds the records for both, so either can play without changing the menu.
* **Menus**: the d-pad or stick moves, A chooses, B or Y go back (as Escape). **Start does not
  pause** by default: the user decided on 2026-12-12 that Escape stays the only way (B29);
  `[input] start_pauses=1` changes that.
* **Vibration** after PS1 Japan's DualShock design (its 14-effect table; `pad.h`): the strongest
  effect running drives the motors each frame; a hit's effect fades. The port watches the same
  events from the game's state each frame (health drop, death, a count drop for a shot or a used
  item, the earthquake flag) and hooks the two explosion routines. Japan's bouncing / rolling
  object effects are not ported. The motors stop while paused, in menus, in demos and while the
  game is not in front. `[input] vibration` is the strength in percent.

