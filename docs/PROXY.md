# The proxy DLL: our `WINMM.dll` (Phase 3, steps 4 and 5)

What the port's DLL is, how it is built and checked, how it changes the game, and what its first
runs showed. It is "route 1" of [BASE_ENGINE.md](BASE_ENGINE.md), section 6. Every finding is
marked **CONFIRMED** (seen in a run, or read in the code or data where it says so) or
**HYPOTHESIS**.

## 1. What it is

`NC.EXE` imports five functions from Windows' `WINMM.dll`: the joypad (`joyGetPosEx`,
`joyGetDevCapsA`, `joyConfigChanged`) and the CD music (`mciSendStringA`, `mciGetErrorStringA`).
`WINMM.dll` is not on Windows' list of DLLs that always load from the system folder
(`KnownDLLs`), so a `WINMM.dll` in the game's folder is loaded instead of the system's copy
(CONFIRMED by running, section 5).

Ours does five things:
* it **passes every call on** to the system's `winmm.dll`, which it loads itself, by its full
  path, from the system folder;
* it **logs** what the game asks for, into `ncport.log` next to the game;
* it **checks the host program**: only the `NC.EXE` of release 1.0 gets patches;
* it **applies the patches** switched on in `ncport.ini`, in memory, while the game runs;
* it **plays the CD music from files**: it answers the game's commands for the CD-audio device
  itself, from WAV files in the game folder (section 3, "`[music]`").

`NC.EXE` itself is never changed on disk.

**Why all 193 functions.** Every module in the game's process that imports `WINMM.dll` gets ours,
not only `NC.EXE`. Windows' own DirectInput (`dinput.dll`) imports seven file functions
(`mmioOpenA`, `mmioRead`, `mmioWrite`, `mmioClose`, `mmioDescend`, `mmioAscend`,
`mmioCreateChunk`). Windows' `ddraw.dll` and `dsound.dll` and dgVoodoo2's two DLLs import nothing
from it. (CONFIRMED as data: the import tables of this PC's 32-bit DLLs.) So the proxy offers every
export of the system's `winmm.dll`, under the same names and ordinals. Then any program or DLL
that loads it finds what it expects.

## 2. Files and commands

| File | What it is | In git? |
|---|---|---|
| `port/build.py` | builds and tests the DLL (commands below) | yes |
| `port/src/winmm/ncport.h` | what the parts share | yes |
| `port/src/winmm/proxy.c` | start and end, settings, log, the lookup of the real functions, the CD-music and joypad wrappers | yes |
| `port/src/winmm/patches.c` | the host check and the patches | yes |
| `port/src/winmm/music.c` | the CD music from files: the CD-audio device's commands answered, the files played through Windows' `waveOut` | yes |
| `port/src/winmm/exports.h`, `exports.c`, `winmm.def` | **generated** by `build.py exports` from this PC's `SysWOW64\winmm.dll` (10.0.19041.3636): the export list (names and ordinals only), one small forwarding stub per export, and our DLL's export table | yes |
| `port/src/winmm/proxytest.c` | the test program (section 4) | yes |
| `port/src/winmm/ncport.ini` | the default settings, with a comment on every line | yes |
| `port/build/WINMM.dll`, `proxytest.exe` | the built files | no |
| `port/game/WINMM.dll`, `ncport.ini`, `ncport.log` | the DLL in the test install, its settings and its last log | no |
| `port/game/MUSIC/track02.wav` … `track25.wav` | the music files (from the user's PS1 USA disc) | no |

```
.venv\Scripts\python.exe -I port\build.py winmm                  compile (Visual Studio's 32-bit C compiler)
.venv\Scripts\python.exe -I port\build.py test                   run the test program
.venv\Scripts\python.exe -I tools\port\test_install.py proxy on  put it into port/game (off: take it out)
.venv\Scripts\python.exe -I tools\port\test_install.py films     the CD's films into port/game/CRH (for no_cd)
.venv\Scripts\python.exe -I tools\port\test_install.py music     the music files into port/game/MUSIC
.venv\Scripts\python.exe -I tools\port\run_game.py NAME --via-explorer   run the game; prints the log
```

The compiler is Visual Studio's C++ build tools for x86 ([TOOLS.md](TOOLS.md)). The DLL uses the
static C runtime (`/MT`), so it needs no other DLL next to the game. `build.py exports` only needs
running again if the list should follow another Windows version (section 6).

## 3. How it works

### Passing calls on

* **The stubs** (`exports.c`, generated). Each export is a tiny piece of code:
  1. it adds one to that function's call counter;
  2. it jumps to the real function in the system's `winmm.dll`.

  A jump, not a call: the stack stays exactly as the caller made it, so the real function sees
  the caller's arguments and returns straight to the caller. The stubs need to know nothing about
  the arguments.
* **The first call** of a function goes through `ncp_resolve` (`proxy.c`).
  - It loads the system's `winmm.dll` the first time any function is needed. The path is the
    system folder, `system32`; for a 32-bit program on 64-bit Windows, Windows itself sends that
    to `SysWOW64`.
  - It looks the function up and keeps its address for every later call.
  - A function the system's DLL lacks stops the program with a message naming it, because a stub
    cannot know what arguments to clear away. Never seen.
* **Three wrappers** take the place of a stub: `mciSendStringA`, `joyGetDevCapsA` and
  `joyGetPosEx`. Each calls the real function first, then logs what it was asked and what came
  back, and returns that answer unchanged.
* The log and the lookups put Windows' "last error" value back as they found it, so the game
  cannot see a difference there either.

### The host check (`patches.c`)

Patches are allowed only when the program is the `NC.EXE` of release 1.0. Three things must agree:
* the time stamp in its file header, 0x3486EC23;
* its image size, 0x54E000;
* the CRC32 of its code (the `.text` section, 0xB2835 bytes from address 0x401000), 0x06F8B2AB.

In any other program the DLL only passes calls on: another release, an `NC.EXE` changed on disk,
`NCSETUP.EXE`, the test program. The CRC is computed over the code in memory before the game's own
code runs. That code is the file's bytes: the program has no relocation table and always loads at
0x400000 (CONFIRMED as data, `peinfo.py`).

### Patches: hooks in the import table

A program does not call a Windows function directly. It calls through its **import table**: one
slot per imported function, each holding that function's address. Windows' loader fills the slots
in when the program starts. A **hook** writes the address of one of our functions into a slot;
ours then does its work and calls the original. This works for functions of protected system DLLs
too (registry, files, windows), whose DLLs cannot be replaced like `WINMM.dll` can.

`hook_import` finds the slot by the function's name in the program's import list. It makes the
slot writable for the moment of the change, and logs what the slot held. If the slot does not yet
hold the same address that Windows' `GetProcAddress` gives, the log says so (it never did:
section 5).

### Patches: changes in the code

Where the game's own code must take another path, a patch writes a **jump** into that code, in
memory. `patch_jump` (`patches.c`) does it in four steps:
1. it compares the bytes at that address with the ones the patch was made for, and changes
   nothing if they differ (the log then says so);
2. it makes those bytes writable for the moment;
3. it writes the jump: the byte `E9` and the distance to our code (5 bytes in all), and fills any
   rest with `NOP`s (`90`, "do nothing");
4. it puts the old protection back and tells the processor to forget what it may already have
   read of the old code (`FlushInstructionCache`).

The jump lands in a **trampoline**: a few instructions of ours, written in assembly so that they
leave the game's registers and stack exactly as they are. The trampoline calls our C function,
then carries on with the game's code at the address the patch names. Which instructions a patch
may skip, and why that is safe, is worked out from the disassembly for each patch (below).

### The patches

| Patch (`[patches]` in `ncport.ini`) | Default | What it does |
|---|---|---|
| `registry_log` | on | Logs every registry call of the game: the eight `ADVAPI32` functions it imports (`RegOpenKeyExA`, `RegCreateKeyA`, `RegQueryValueExA`, `RegSetValueExA`, `RegEnumKeyA`, `RegDeleteKeyA`, `RegFlushKey`, `RegCloseKey`). **Watch only**: every call goes through unchanged. A list of open keys lets the log name a key by its path instead of its handle. When the game does not ask for a value's type, the hook asks for it anyway so the log can show the value; the game's answer is the same |
| `no_cd` | on | **The game no longer needs its CD.** One jump in `BN_Main` skips the CD search and its "Please insert CD-ROM" exit; the films come from the game folder's `CRH` folder. Not applied when the game folder has no levels. The CD music is not part of it (below) |
| `settings_per_user` | on | **The settings go to `HKEY_CURRENT_USER\Software\Activision\Nightmare Creatures`** instead of `HKEY_LOCAL_MACHINE\SOFTWARE\…`, which only an administrator may change. Copies the old settings once. Stores the game's binary values exactly (B45). Uses the same eight hooks as `registry_log` (below) |
| `saves_per_user` | on | **The saves go to a folder of the user's**, by default `Saved Games\Nightmare Creatures`, instead of the game folder. Copies the old saves once. Hooks `CreateFileA` and `DeleteFileA` (below) |

| `game_clock` | on | **The game clock counts 60 steps a second, evenly, as on the consoles** (B01). `DrawSync` and `VSyncCallback` call a clock of ours instead of `LS_ReadTimer` (two 5-byte calls changed) |
| `frame_cap` | on | **At most 30 frames a second, as the PlayStation's `VSync(2)`** (B26, B46; `[timing] fps`). The empty `VSync` becomes a jump to our wait |
| `video_modes` | on | **Video memory read unsigned** (R04: 2 GB or more no longer rejects every Direct3D mode), **the saved resolution kept** at every start (B28; `[video] crash_fallback`), and **the first display mode is the saved one** (B47: under dgVoodoo2 every mode above 640x480 was shown squeezed into 640x480). Logs the mode lists |
| `widescreen` | on | **Wide modes** (Phase 6 task 1, [engine/widescreen.md](engine/widescreen.md)): Direct3D also offers 16-bit modes wider than 4:3 (to 21:9, 480 lines or more); in one the 3D view widens at the sides with the same vertical view (Hor+), and the HUD, menus and pictures keep their 4:3 shape in the middle. `[video] widescreen=0`: the game's 4:3 rules. Not in Classic mode |
| `direct3d_default` | on | **Direct3D without the setup program's registry value**: `HAL_Enable` starts at 1 instead of 0, so the game no longer falls back to software when `HAL\EnableHAL` is missing. A stored `EnableHAL` = 0, or `-PC`, still chooses software |
| `focus_restore` | on | **A lost focus no longer ends the game** (B40): when DirectDraw answers "not in front", the screen is left for later instead of a fatal error, and the drawing loops stop for the frame instead of spinning |
| `registry_bounds` | on | **A registry value too long for the game is refused** (B41) instead of being read past the end of the game's buffer; the game keeps its default |
| `reduce_slots` | on | **The Reduce cheat no longer crashes a level's start** (B49): its look-up of the character types skips empty slots (14 bytes at 0x42059B, section below). Kept in Classic mode, like the other crashes of modern Windows. CONFIRMED (runs "reduce b", "reduce c") |
| `music_resume` | on | **The music goes on where it paused** (B43) after the pause menu or a lost focus, and a stinger stays a stinger (B44) |
| `music_fades` | on | **The music fades as on the PS1** (B42): with the screen and between songs; a song starts when the picture comes, not during the loading screen |
| `music_volume` | on | **A Music Volume slider** (B42) in Options and the pause options, as on the PS1 and N64, in place of Music On / Off |
| `no_speed_key` | on | **The debug key V is gone** (B07): holding it no longer slows the game clock |
| `hit_counter` | **off** | **The hit counter forgets** (B36): hits more than 1.25 s apart no longer add up. Changes fights compared with every release |
| `combo_29` | **off** | **The action-29 combo step hits** (B37): it deals attack 20 instead of nothing. Changes fights compared with every release |
| `camera_speed` | on | **The camera's speed limit as on the PS1** (Phase 4, feature matrix 4): 41 units per 1/30 s instead of the PC's 41 per 1/30 s plus 20.5 per frame (1.5 times as fast at 30 fps) |
| `adrenaline` | on | **The N64's Adrenaline switch** (Phase 4, feature matrix 9): with `[game] adrenaline=0` the HUD's second bar and the health drain are gone, as with the N64's "Adrenaline : Off". With the setting at 1 (default) nothing changes |
| `fight_view` | on | **The N64's draw distance in fights** (Phase 4, feature matrix 4): `[game] fight_view=1` keeps 3,050 while a fight is framed instead of the PC's and PS1's 1,750 (0, default) |
| `japan_easy` | on | **PS1 Japan's difficulty rules** (Phase 4, feature matrix 9): with `[game] japan_easy=1`, on Easy the hero takes half damage, creatures block half as often, knives and fireballs are slower and two bosses call in no helpers; on Hard some items are locked below weapon level 2, with a mark on the item icon |
| `japan_walls` | on | **PS1 Japan's invisible walls** (B21): 14 sectors of Chelsea, Thames Tunnel and Smithfield closed to the hero at level start, as only Japan's level files do |
| `japan_upgrades` | on | **PS1 Japan's weapon-upgrade rewards** (Phase 4, feature matrix 9): with `[game] japan_upgrades=1`, each upgrade adds 5 to every item carried, and weapon level 3 gives a spare life shown on the health bar |
| `black_blood` | on | **PS1 Germany's black blood** (Phase 4, regional variant): with `[game] blood=1` the blood sprays and splats keep only the green part of their light colour |
| `gat_gun` | on | **The GAT gun fires** (Phase 5, B03): with `[game] gat_gun=1`, item 8 is filed as a gun after every level start and fires with the pistol's rules from its own count; the port's completion of an unfinished weapon |
| `screenshots` | on | **Alt + S screenshots in Direct3D** (Phase 5, L19): drops `D3D_LOW_AfterDrawing`'s developers' `Master` test at 0x457905; the pictures go to the game folder as `SHOT000.TGA` and up. `[game] screenshots=0` as released; 2 = a test value (S alone, since a test tool can't hold the DirectInput Alt). Run "shots 4" (CONFIRMED) |
| `level_kit` | on | **The level's own starting kit** (Phase 5, L14): a fresh game started on a later level (the hidden level chooser, cheat `EVERYWHERE`) gets the 14 item counts and owned flags of the level file (`.003` 0xF4 / 0x110), as the consoles' password starts; `[game] level_kit=0` keeps the pistol alone. Run "kit 1" (CONFIRMED) |
| `atr_item` | on | **The cut ATR item in the levels** (Phase 5, L12): with `[game] atr_item=1` at start, about half the REP pick-ups give an ATR (the kind `check_collect_obj` answers at 0x440485 is changed); hooked only when the setting is on at start; level object 327 (the mine) is filled with FIOL_ATR at every level start. **Seen working in play** (runs "atr 17", pick-up; "atr 27", the mine on an enemy: CONFIRMED) |
| `top_down` | on | **The unused top-down camera** (Phase 5, L16): with `[game] top_down=1`, game_pref word 1 bit 0x800000 is set at every level start (cleared otherwise), so `Seb_RunCam` hangs the camera above the hero |
| `scares` | on | **New scare events** (Phase 5 task 2, NEW content, [SCARES.md](SCARES.md)): with `[game] scares=1`, at every level start one object of the level is given a step trigger that wakes a sleeping creature, with its camera shot; the data is checked first. Event 1: Chelsea, the werewolf behind the bush (run "scare 2", CONFIRMED) |
| `parry` | on | **Parry & Dodge mode** (Phase 5 task 3, NEW content, [PROGRESSION.md](PROGRESSION.md) section 3): with `[game] parry=1`, a guard raised within 0.35 s of a blow parries it (heavy blows too) and makes the next blow within 1.5 s a double-damage riposte; the first 0.45 s of a side jump or back jump avoid enemy blows. Hooks: `GT_PersoTouchePerso`'s entry (0x4222F0), the hero's guard and jump calls (0x402C5B, 0x403383, 0x402FDA, 0x402FF1, 0x4033ED), the shared `GT_GetSubLiveVal` entry hook. Parry and dodge CONFIRMED (runs "parry 1", "parry 4"); the riposte HYPOTHESIS |
| `manche_tube` | on | **the RECREATED Manche Tube level** (Phase 5 task 4, NEW content, [MANCHE_TUBE.md](MANCHE_TUBE.md)): the Port Options row arms it for the next new game; PSX_main's call of `set_main_menu` (0x444FD3) then sends a fresh new game (result 0; not loaded, not a demo, not the gallery) to level entry 1, and `load_all_ingame`'s call of `load_level` (0x426422) loads map 1 as map 22 (`MAP11\MAP22.*`, made by `tools/port/manche_tube.py` from the player's MAP1) while that game lasts, with entry 1's name pointer (0x4B61D0) on "Manche Tube (Recreated)". Any other map ends it. CONFIRMED (runs "manche 1", "manche 2") |
| `progression` | on | **Reworked weapon progression** (Phase 5 task 3, NEW content, [PROGRESSION.md](PROGRESSION.md)): with `[game] progression=1`, an upgrade pick-up that would not raise the weapon level gives full health and 5 more of every item carried, the hero's blows deal 125 / 150 / 200 % at weapon levels 1 / 2 / 3 (PC: 120 / 140 / 150 %), and the hero takes 90 / 80 / 70 % of every hit (`GT_GetSubLiveVal`'s entry, 0x422600; CONFIRMED, run "prog 6"). `GT_GetSubLiveVal`'s multiplications (0x422728) become a call that gives the PC's numbers exactly when the switch is off. Damage CONFIRMED (run "prog 1": a kick of 15 → 30 at level 3); the pick-up reward HYPOTHESIS until run |
| `combo_hints` | on | **Japan's and the N64's View Combos** (Phase 4, feature matrix 9): `[game] combo_hints` shows the once-per-level combo hint on Easy only (0, the PC's rule, default), on either difficulty (1) or never (2) |
| `port_menu` | on | **A Port Options screen in the game**: Options and the pause options get a "Port Options" row whose screen switches `hit_counter`, `combo_29`, `[timing] fps` (30 / 25), `[video] crash_fallback`, `[game] adrenaline`, `[game] combo_hints`, `[game] fight_view`, `[game] japan_easy`, `[game] japan_upgrades` and `[game] blood`, saved to `ncport.ini` at once, so nothing has to be edited by hand; eight pages by now (section below), the seventh, **Modern Engine**, with Phase 8's switches and a "Set All To Original" row |
| `boss_cut` | on | **Cut Body no longer protects the final Boss** (B38): PS1 Japan's test leaves MAP18 out of the cheat's part-1 rule |
| `map_lines` | on | **The map screen loses no wall piece** (B05): PS1 Japan's rule for joining line pieces |
| `item_count` | on | **An item's count never goes below 0** (B04): PS1 Japan's test before taking one |
| `dpad` | on | **A game pad's d-pad works** (B27): a pressed d-pad sets the stick's X and Y, which the game reads |
| `companion` | on (inert) | **AI companion** (Phase 7): with `[game] companion=1` the first creature to fight takes the hero's side, enemies fight it back, it follows (brought back when out of view; Alt + C or Back + LB calls it); a green health bar under the hero's; `companion_revives` 0–3 a level; `companion_mode` 0/1/2; [engine/coop.md](engine/coop.md) §6. **Partner hero** (`[game] partner`, default 1; Port Options page 6): in levels built by `tools/port/partner.py`, the other hero (Nadia with Ignatius, Ignatius with Nadia) is the companion from the start, and with nobody to fight the companion walks after the hero ([PARTNER.md](PARTNER.md)); test aid `[log] partner_sounds=1` logs the samples it plays |
| `sound_mixer` | off | **Phase 8 step 4**: our own sound mixer (`mixer.c`, XAudio2) in place of the PC's DirectSound playing: a voice of its own for each of the 24 (the same sound no longer cuts itself off), the PS1's pitch (random footsteps, the Reduce cheat's double pitch), the PC's volume and pan law kept ([engine/sound.md](engine/sound.md)). Falls back to the game's own sound if XAudio2 cannot start. `[sound] voices=N` (24-127, default 64): the game's voice table moved and its 24-voice bounds raised (sound.md 2a); `voices=24` keeps the original number. Test aids: `[sound] test_reduce=N` keeps the Reduce cheat's flag on from N seconds after start; `[sound] test_first=K` makes the game look for a free voice from voice K on. `[sound] surround=1` (off): sounds the game placed round the side or behind go to the rear speakers (quad / 5.1 / 7.1; nothing changes on two speakers); `[sound] rear_filter=Hz` (off, e.g. 2500): they are also muffled, more the further behind (works on headphones); sound.md 2b. Test aids `[sound] test_where=1-4`, `test_channels=N` |
| `quick_save` | off | **Phase 8 step 5**: quick save (F5) and quick load (F9) anywhere in a level, one slot in `quick.ncs` beside the saves ([engine/quicksave.md](engine/quicksave.md)): a snapshot of the game's three data ranges (told apart by the symbol table), the level pool and our own registered state, taken at the end of a main-loop pass; a load in another level start or another run keeps the system layer's new pointers. Refused for another level or a pool laid out otherwise. The game's menu sound confirms (`[save] sound=0` off). `[save] quick_save_key` / `quick_load_key` (Windows key codes). Test aids `[save] test_save_at`, `test_load_at`, `test_loads`, `test_load_after`, `test_survey` |
| `tween_study` | off | Phase 8 step 3 study: logs every 300 frames which matrix (camera, object record, skeleton node) put each projected point on screen, and how many Direct3D vertices trace back to the pool ([engine/tween.md](engine/tween.md) 2). Measuring only; the picture is unchanged |
| `render_d3d11` | off | **Phase 8 renderer, first stage**: our Direct3D 11 drawer (`render11.c`) draws each frame's lists into an image of its own beside the game's renderer; `[render] scale` (1-8), `blend` (`pc` = the game's look, `ps1` = the four PS1 blend modes, subtract included), `filter` (`bilinear`, `nearest`). With `render_capture` on, its image is saved as `R11Cnnnn.TGA` next to each `RCAPnnnn.TGA`; `tools/render/r11_compare.py` compares them ([engine/renderer.md](engine/renderer.md) 8.1). `[render] output=backbuffer` puts our picture on screen (written into the game's screen bitmap at its resolution, `D3D_DrawFaceList` skipped; renderer.md 8.2); default `image` leaves the screen to the game; `output=screen` shows our picture in a window of our own at up to 8 times the resolution (`[render] window` = `game`, `2x` (default) ... `8x`, `desktop`; `scale` 0 = auto; `vsync`); `msaa` (samples a pixel for polygon edges: 1 off, 2, 4 default, 8; the most the card takes up to it); `game_flip` (0: the game's own flip is left out when our window showed the frame; 1 keeps it); `tween` (1: pictures in between the game's ticks at the monitor's rate, our window only, off by default; [engine/tween.md](engine/tween.md)); `capture_from` (the first frame render_capture may take; with `tween=1` captures add `R11Tnnnn.TGA`, the frame at last tick's positions); `filter` = `anisotropic` (default: mipmaps and `anisotropy` 1-16, default 16), `trilinear`, `bilinear`, `nearest` (renderer.md 8.4); `output=screen` needs dgVoodoo2's `AppControlledScreenMode = false` (renderer.md 8.3); `sharp_2d` (1: the HUD, menu text and other sprites, and the loading pictures, drawn with their texels kept crisp instead of blurred when scaled up; off by default) and `hud` (`edges`: with a wide video mode the HUD moves from the 4:3 area to the screen's edges while playing; default `center`) (renderer.md 8.9) |
| `render_capture` | off | **Test aid** (Phase 8 step 2): every `[render] capture_every` frames (300; at most `capture_max`, 6) the Direct3D renderer's frame lists go to `RCAPnnnn.BIN` and the game's screenshot to `RCAPnnnn.TGA` in the game folder, with every `D3D_GetHandle` answer of that frame and a mirror of the PS1 video memory (kept at `LoadTPage` / `LoadClut`); `tools/render/rcap_view.py` draws them back ([engine/renderer.md](engine/renderer.md) section 8) |
| `limits` | on | **Limit adjuster**: the memory pool at `[limits] heap_mb` (64 MB; the game's 4,000,000 bytes with 0) and animations past the 192 slots through an extension directory written by `tools/level/extend.py`; with `[limits] characters` = 40-127 (0 = off, the default) the character table moves to a larger one of ours (54 instructions retargeted; Phase 8 step 1), with the three per-frame character lists (17 more) and creatures past 40 read from the level's extension list (`extend.py add_creatures`), and extra model instances per creature type (`extend.py add_models`) in a pool behind `GT_People_Ask_Tree` / `GT_People_Free_Tree`; `objects` (the object table moved, objects past 320 from the extension list, `extend.py add_objects`); `points_kb` (the primitive buffer) ([engine/limits.md](engine/limits.md)). Test aid: `[patches] attract_demos_trace=1` also logs every character each demo frame ("demo chars"), compared by `tools/port/harness.py` |
| `records` | on | **Records, achievements and Extras** (Phase 6): statistics in `records.ini` (written in one go; the 10-second play-time save on a worker thread), ten achievements, the title menu's "Extras" with a film gallery |
| `restart` | on | **Restart Level** in the pause menu (Phase 6): the level again from its checkpoint, its start, with what the hero had then |
| `assist` | on | **An assist mode** (Phase 6): with `[game] assist` 1 or 2 the hero takes half or a quarter of the damage, on either difficulty |
| `shake` | on | **The earthquake shake can be lowered or turned off** (Phase 6, `[access] shake`) |
| `subtitles` | on | **Movie subtitles** (Phase 6): the engine's unused subtitle reader shows `SUBTITLE\<movie>.TXT` when it exists |
| `gamepad` | on | **XInput pads** (Phase 6): all buttons and both triggers, the PS1's analog stick, a modern default layout, keyboard and pad at once, vibration after PS1 Japan (`[input]`) |
| `sound_names` | on | **The crate, pulley and barrel sounds load** (B20): the banks' `caisse`, `poulie`, `tono` are read from `CAIS1_09.WAV`, `POUL1_09.WAV`, `TONO1_06.WAV` |
| `key_names` | on | **More keys can be chosen** (B30): Right Alt (its row had Right Ctrl's code), F1–F12, the numpad's dot and the punctuation keys |
| `attract_demos` | on | **The attract demos are back** (Phase 4, from PS1 Europe): left alone, the title menu plays the six demos in turn, then the intro, as on PS1 Europe. The recordings come from `DEMO\MAPnn.DEM` (`test_install.py demos`); not applied without them |

The other fixes of plan step 5 become further rows of this table. The logic of
`settings_per_user` and `saves_per_user` (where each call goes, the one-time copies) is in
`peruser.c`, and that of the last two in `timing.c`; `proxytest.exe` compiles both in as well
and checks them directly (section 4).

### `no_cd`: no CD needed

**What the unchanged game does** (CONFIRMED in code, `BN_Main`; addresses in `NC.EXE` 1.0):

| Address | What |
|---|---|
| 0x401480–0x4014B2 | for the drives `CDROM1:` to `CDROM5:` (LibSys's names for CD drives), it looks for `DATA>MAP0>Map0.001`, the first level file, with `LS_IsFileExist` |
| 0x4014B6–0x4014D0 | none found: the box "Please insert CD-ROM and try again." (`LS_Error`), then `exit` |
| 0x4014D3–0x4014FB | if the game folder itself has no `MAP0>Map0.001` (a minimal install), the game's data path becomes the CD's `DATA>` folder (`LS_SetPath`) |
| 0x401500–0x401518 | the film path becomes `CDROMn:>crh>`, on the CD it found (`BN_SetMoviePath` 0x449FE0, which copies it into 256 bytes at 0x4D1D08) |
| from 0x40151D | the name of the save files (`%s>nightmare`, from the install folder), then the rest of the start |

So the unchanged game needs its CD twice: for the check, and for every film. When it plays a film,
`BN_PlayMovie` (0x449ED0) joins the film path and the film's name, and **skips a film whose file
does not exist** (CONFIRMED in code).

**What the patch does:**
1. When our DLL starts, before any code of the game runs, `apply_no_cd` looks at the game folder
   (the working folder: the game takes its install folder from it, [engine/pc-system.md](engine/pc-system.md)).
   - Without `MAP0\Map0.001` there, the patch is **not applied**, and the game needs its CD as
     before. (So the minimal-install branch above is never needed.)
   - It counts the four films in `CRH\` (`ACT.CRH`, `INT.CRH`, `END.CRH`, `GO.CRH`) and logs any
     that is missing. `test_install.py films` copies them there from our extracted CD.
2. It replaces the first instructions of the CD search, at 0x401480 (`xor esi,esi`,
   `lea edi,[esi+1]`: the 5 bytes `33 F6 8D 7E 01`), with a jump to `nocd_trampoline`.
3. When the game gets there, the trampoline calls `nocd_paths`, then carries on at 0x40151D.
   `nocd_paths` takes the install folder from the game's own variable (0x933880, in LibSys's
   form: `HDISK2:>NIGHTMARE CREATURES FIXED>PORT>GAME`) and sets the film path to its `crh>`
   folder with the game's own `BN_SetMoviePath`.
   - If the folder has no `act.crh` (asked with the game's own `LS_IsFileExist`), it looks for a
     CD as the game did (`CDROM1:` to `CDROM5:`) and takes the films from that CD. With no CD
     either, the path stays on the game folder and the game skips the films.
   - If the install path is longer than 240 characters, the film path is the relative `crh>`,
     because `BN_PlayMovie` joins path and name in 256 bytes. HYPOTHESIS: LibSys finds a relative
     path from the game folder.
4. It logs the film path and where the films come from.

**Why skipping those instructions is safe** (CONFIRMED in code): they leave the stack as they found
it (each `sprintf` call is followed by the `add esp` that clears its arguments; the other calls
take their argument in a register). The registers they set (`esi`, the drive number; `ebx`, the
"not found" flag; `edi`) are written again at 0x40154B–0x401555 before anything reads them.

**What it does not do:** the CD music. At start the game still sends `open cdaudio wait`; without
a CD drive that fails (error 266 in the log), and the game marks its CD music as off (section 5).
The music from files is a part of its own, `[music]` (next).

### `[music]`: the CD music from files

`NC.EXE` plays its music from the CD's audio tracks, with text commands to MCI's CD-audio device
(`cdaudio`), sent with `mciSendStringA`. How and when is in
[engine/cd-music.md](engine/cd-music.md). With no CD, that device does not open and the game has
no music for the whole session (R07). `music.c` answers the commands for `cdaudio` itself and plays
the tracks from WAV files instead. It is not a patch: `NC.EXE`'s code and memory stay as they are,
the game just gets the answers a CD drive would give. So it works for any program, not only
`NC.EXE` 1.0, and it needs no CD drive at all.

**The files.** `MUSIC\track02.wav` to `track25.wav` in the game folder (the folder can be set),
16-bit PCM, the channels and sample rate of `track02.wav` for all. `test_install.py music` copies
them from the user's PS1 USA disc, extracted by Phase 1's tools into `work/ps1_usa/disc/audio`,
checking each against the hash list `docs/hashes/work_ps1_usa_disc.tsv`. Why that disc: its
tracks 2 to 25 are the same recordings as the PC CD's, and a clean copy, where the PC image is
not ([INVENTORY.md](INVENTORY.md) §4.6 and §6.4). The 24 files take 473 MB. Track 26, which the
level table names for "no stinger", is on neither CD.

**Compressed files (Phase 6 task 5).** Where `trackNN.wav` is missing, `trackNN.flac`, `.mp3`,
`.m4a` or `.wma` (looked for in that order) is used instead; one folder may mix them. They are
decoded while they play by Windows' own Media Foundation (`mfplat.dll`, `mfreadwrite.dll`, loaded
only when needed); the DLL carries no decoder. Media Foundation is called only from threads of the
DLL that set up COM: the scan of the folder runs in a short-lived thread, and the decoding in the
player thread (so a play that starts on a compressed track is filled by that thread, not by the
game's). A FLAC file's length is read from its own header: Windows' FLAC reader states whole
seconds only (run "mf music 1": 3:16.000 for 3:16.546). Other formats take the length Windows
states; an MP3 is then a few hundredths of a second longer than its source (encoder padding). A
play from the middle of a track (after a pause) seeks, then drops the samples before the place
asked. Without Media Foundation (some Windows "N" editions) the log says so and the compressed
files are not used.

Checked (CONFIRMED by runs, the sound recorded; the files made from the user's WAVs with
ffmpeg): "mf music 2", every track FLAC: lengths as the WAVs' to the millisecond (46:51 in all);
the recording matches `track06.wav` with a correlation of 1.000. "mf music 3", even tracks MP3,
odd FLAC, the window left for 5 s: paused at 0:07.230 and on from there, and after it the
recording matches `track06.wav` at the right place (correlation 0.999). Sounds in the menus between
those points made the other windows match less; run "mf music 4" with the WAVs shows the same
sounds.

**The disc it acts as.** Track 1 is the data track, as long as the PC CD's (82,921 sectors of
1/75 s: 1,105,613 ms). Then come the audio tracks, one per file, from `track02.wav` up to the
first number with no usable file, back to back; each lasts as long as its file, rounded down to a
millisecond. Times count from 2 s before track 1, as MCI counts them, so track 2 starts at
1,107,613 ms. A file after a gap (say `track05.wav` without `track04.wav`) is not used, and the log
says so. Without a usable `track02.wav` the DLL leaves the device to Windows, so a real CD drive
works as before.

**The commands it answers** (everything else goes on to Windows' MCI unchanged):

| Command | Answer |
|---|---|
| `open cdaudio [shareable] [alias NAME]` | "1", the device number. A second open: error 265 |
| `set cdaudio time format milliseconds` (or `ms`) | ok |
| `status cdaudio length track N`, `position track N`, `type track N` | the track's length, its start on the disc, "other" (track 1) or "audio". A track the disc does not have: error 282 |
| `status cdaudio mode`, `position`, `length`, `current track`, `number of tracks`, `media present`, `ready`, `time format`, `start position` | "playing", "paused" or "stopped"; where it stands, in ms; and so on |
| `play cdaudio [from MS] [to MS]` | plays, from one track into the next if asked, up to the end point. Without `from`: from where it stands. Without `to`: to the end of the disc. Inside the data track or past the end: error 282 |
| `pause cdaudio`, `resume cdaudio` | stops and goes on at the same place |
| `stop cdaudio`, `seek cdaudio to MS` (or `start`, `end`) | stops; moves |
| `setaudio cdaudio volume to 0-1000` | the volume, on top of the setting's (the game never sends it) |
| `set cdaudio door open` / `closed`, `set cdaudio audio all on` / `off` | ok, no effect |
| `info cdaudio product` | "CD audio from files (ncport WINMM.dll)" |
| `close cdaudio` | ok; the commands go to Windows' MCI again |

Each command may carry `wait` (a play then returns when it is over) and `notify`. With `notify`
the DLL posts `MM_MCINOTIFY` to the given window, following Microsoft's description of MCI:
"successful" when a play has ended, "aborted" when a play, stop, seek or close ends it first,
"superseded" when another command with `notify` comes while it plays (a device keeps one
notification at a time). HYPOTHESIS that a CD drive's driver does exactly this; `NC.EXE` never asks
for a notification, so the game does not depend on it.

**How it plays.** A thread of the DLL reads the file and hands the samples to Windows' `waveOut`,
in four buffers of 4,096 sample frames (93 ms each at 44.1 kHz), so about 0.4 s is ever queued.
Pause and resume are `waveOut`'s own; the position comes from `waveOut` too. The thread holds a
reference to the DLL, so the DLL cannot be unloaded under it. The volume is `[music] volume`,
0–100 %, times the `setaudio` one.

**What stays as in the original** (Phase 3 changes nothing the game decides): the game's own loop
timer restarts each track, "resume" restarts the track from its beginning, and the music volume is
on / off only. Those are faults of [engine/cd-music.md](engine/cd-music.md), section 4, for
Phase 4. One thing does change: on the PC CD about 6 s of silence lay between the songs, and a
loop included it. The files hold the songs alone, with at most 45 ms of silence at a start and
15 ms at an end, so in the port a loop follows on almost at once (cd-music.md, section 5).

### `settings_per_user`: the settings in `HKCU`

**Why.** `NC.EXE` keeps its settings in `HKLM\SOFTWARE\Activision\Nightmare Creatures`
([engine/pc-system.md](engine/pc-system.md), "What the program needs to start"). Since Windows
Vista only an administrator may write there. Started normally, the game is given a hidden
per-user copy by UAC's registry virtualisation. Where that is off (under our tools, run 1 of
[PC_RUNS.md](PC_RUNS.md); HYPOTHESIS: also some launchers and Wine set-ups), the game's first
settings read is fatal.

**How** (CONFIRMED by running, runs "settings 1" to "4", section 5):
* The game reaches its key only through `RegOpenKeyExA`, `RegCreateKeyA` and `RegDeleteKeyA`,
  each with `HKLM` and the key's full path, `SOFTWARE\Activision\Nightmare Creatures` or a folder
  in it (CONFIRMED in code and in every log so far).
* The hooks of those three send such a call to `HKCU` with the path
  `Software\Activision\Nightmare Creatures\<folder>`. The handles Windows returns then point
  there, so every value read and write follows them. Every other call goes on unchanged.
* With `registry_log` on, a moved call is logged with "(the game asked for HKLM)".

**The first start.** At the game's first moved call, if the `HKCU` key does not exist yet, the
old settings are copied into it, from these places in this order:
1. the machine key, as a 32-bit program sees it (`HKLM\SOFTWARE\WOW6432Node\…` on 64-bit
   Windows; written by the original installer or `NCSETUP.EXE`);
2. UAC's per-user copy, `HKCU\Software\Classes\VirtualStore\MACHINE\SOFTWARE\…` (32-bit Windows),
   then `…\MACHINE\SOFTWARE\WOW6432Node\…` (64-bit Windows).

A value found again replaces the earlier one, so the per-user copy wins: it is what Windows showed
the game. The old places are not changed. With nothing to copy, the `HKCU` key is not made and the
game makes it itself, with its defaults, as at any first start. The copy is made with
`RegCopyTreeW`, which moves each value's bytes exactly as Windows stores them.

**Exact binary values (B45).**
* **The problem.** The game stores its six binary values (`Gamma`, `CD`, `Effect`, `Selection`,
  `Joystick`, `Keyboard`) as `REG_MULTI_SZ` text through the ANSI functions. Windows turns such
  text into Unicode on the way in and back on the way out. Whether it then adds a closing zero is
  not fixed:
  - in `proxytest`, the same 72 bytes written twice the same way were stored once as 144 and
    once as 146 bytes, and read back as 72 and 73 bytes;
  - in run "settings 1", `Gamma` and `Effect`, both stored as the same two bytes, read back as
    1 and 2 bytes.
* **Why it matters.** `LoadConfiguration` uses a value only if it reads back at exactly the size
  it wants (1, 1, 1, 4, 72, 72), and otherwise keeps the default without a word (CONFIRMED in
  code). In run "settings 1" the music and effects volumes were dropped that way.
* **The fix.** In the moved key those values are stored as `REG_BINARY`, which Windows gives back
  byte for byte:
  - the write hook changes the type when the game writes `REG_MULTI_SZ` to a moved key;
  - the first-start copy converts the old values. It turns their text back into bytes with
    Windows' ANSI conversion, then cuts zero bytes beyond the size the game wants.

  The game never looks at a value's type (CONFIRMED in code), so nothing else changes.

**Not covered.** `NCSETUP.EXE`, the original setup program, writes `HAL` values to `HKLM` itself.
Changes made with it after the first start are not seen by the game while this patch is on. The
port's own "Direct3D by default" step will take over what it set (HYPOTHESIS: nobody needs it
then). `test_install.py registry` writes the `HKCU` key by default (`--place virtualstore` for the
old place).

### `saves_per_user`: the saves in a folder of the user's

**Why.** The game writes `NIGHTMARE.0` to `.5` (384 bytes each, [formats/saves.md](formats/saves.md))
into its install folder. Under `Program Files` that folder is not writable: Windows sends the
files to `%LOCALAPPDATA%\VirtualStore\…`, or refuses them where virtualisation is off.

**How** (CONFIRMED in code, 2026-12-11; by running: section 5):
* The game touches its saves only through two Windows functions:
  - it opens, tests and writes them through `CreateFileA`: `LS_Open` and `LS_IsFileExist` call
    `LSYS_Open`, which calls the C library's `_sopen`;
  - it deletes them through `DeleteFileA`: `BN_NC_DeleteGame` calls `LS_DeleteFile`, then
    `remove`. The save menu deletes a slot's old file just before writing the new one
    (`build_menu_action`, through `CARD_DeleteFile`).
* Nothing renames, lists or dates them: `LS_RenameFile` and `LS_GetFileDate` have no callers,
  and `_access` serves only `tmpnam`.
* The patch hooks `CreateFileA` and `DeleteFileA` in `NC.EXE`'s import table. A call whose file is
  `NIGHTMARE.<digits>`, in the game folder, goes to the same name in the saves folder. The paths
  are compared case-insensitively, after Windows has made them full paths. The call uses the
  Unicode functions, so any user name works. Every other file goes on unchanged: the hook looks
  at the name first, so nearly every call stops there.
* Windows' "last error" is kept for the game, which reads it after a failed open.
* Both hooks or neither: without the delete hook, the open hook is not set either, so the saves
  are never split between two folders.

**The folder:**
* `[saves] folder` in `ncport.ini`. Empty (the default) means `Nightmare Creatures` in the
  user's Saved Games folder, as Windows names it (`SHGetKnownFolderPath`).
* A relative path is taken from the game folder (`folder=SAVES` keeps them next to the game).
  `%VARIABLES%` are expanded.
* The folder is looked up and made at the game's first save access, not when the DLL starts,
  because Windows does not allow loading other DLLs while it is still starting ours.
* If it cannot be made, the saves stay in the game folder (logged).

**The first start.** When the saves folder is made, the old save files are copied into it, once:
1. from the game folder;
2. then from UAC's copy of it, `%LOCALAPPDATA%\VirtualStore\<game folder without its drive>`,
   which wins.

Nothing is moved or deleted. A folder that already exists gets no copies, so a save deleted there
on purpose does not come back.

### `game_clock` and `frame_cap`: the consoles' clock and frame rate

Why ([engine/timing.md](engine/timing.md)): the PlayStation counts one clock step per screen
refresh and draws at most one frame per two refreshes (`VSync(2)`). The PC imitates the
refresh in `DrawSync` from the millisecond counter, one step per whole 16 ms (62.5 a second:
the clock runs 4 % fast, B01, and the counter itself only moves every 15.6 ms or so, so the
steps come unevenly), and its `VSync` returns at once: no frame cap (B26). Everything the game
moves once per frame instead of by the clock (fades, traps, weather, blood, particles) then
runs as fast as the machine draws, and menu presses get lost (B46).

How (the code in `timing.c`; CONFIRMED in code: the bytes checked at the three places):
* **`game_clock`.** The two calls of `LS_ReadTimer` (`GetTickCount` minus the game's start
  value) that the step count uses, in `DrawSync` (0x451389) and in `VSyncCallback` (0x452EA3,
  which sets the count's starting point `oldTime`; nothing else touches it), call our clock
  instead. It starts at the game's own timer value and counts **960 units a second** from the
  performance counter, so the game's own "whole 16 units" are exactly 1/60 s: 60 steps, 1,200
  time units a second, as on the consoles. The game's arithmetic (the rest kept, at most 3
  steps a frame) is unchanged. The other 13 users of `LS_ReadTimer` (the camera's own clock,
  the waits) keep real milliseconds. The frame rate figure of the X debug key now reads 4 %
  low (HYPOTHESIS: it divides by the same timer; not looked at).
* **`frame_cap`.** `VSync` (0x452E80, `mov eax,ecx; ret`) jumps to our `ncp_vsync`.
  `VSync(n)` with n ≥ 1 waits until n refreshes of 1/(2 × fps) s have passed since the last
  wait ended, so the main loop's `VSync(2)` (four places, each right after `DrawSync`) gives
  fps frames a second; `VSync(0)` (three other places, not read) returns at once,
  as on the PlayStation. A frame less than one frame late keeps the rhythm (the next one is
  shorter); a later one restarts it, so a slow frame never brings a burst of fast ones.
* **Waiting precisely**: a high-resolution waitable timer (Windows 10 1803 and later) until
  2 ms before the moment, then spinning. Without one: `Sleep` while more than 17 ms remain,
  then spinning. The spinning costs about 2 ms of one processor per frame.
* Every 30 s the log gives the frames a second, the late and restarted frames, and the game's
  clock steps a second (read from its counter `callscount`, 0x4D0C74).
* `[timing] fps`: 30 (the US and Japanese PlayStation, default), 25 (Europe), 10–240. Above
  30 the per-frame movements run faster than on any console.

Not covered: the V debug key (one step per frame) still works; the camera's own clock is
unchanged (its speed limit at 30 frames a second stays 1.5 times the PlayStation's,
[engine/camera.md](engine/camera.md)).

### `video_modes`: the mode list and the saved resolution

Why ([engine/pc-system.md](engine/pc-system.md) "Video modes"):
* **R04, memory.** Direct3D's mode filter (`D3D_EnumVideoCALLBACK`, 0x457610) keeps a mode
  only if more than 1 MB of video memory is left after two screen buffers. The total comes
  from DirectDraw's capabilities (`LSYS_GetVideoModeCaps` fills `display+0x584`; only
  `GetVideoCacheSize`, 0x4576F0, reads it) and is treated as **signed**: 2 GB or more is
  negative, every mode fails. The texture memory from `D3_GetReservedTexture` is compared
  signed too.
* **B28, the saved resolution.** `LoadConfiguration` plays the saved mode but at once stores
  the entry before it, wrapping from the first to the last; only a normal quit writes the real
  choice back. It is a crash marker: a start that does not end normally lowers the resolution
  (in the settings runs 640x480 → 512x384 → 320x240, then 1024x768 stored, all from forced
  ends). Today's wrappers do not fail on their own modes, while forced ends and crashes
  elsewhere are common.

How (CONFIRMED in code; the bytes checked at the four places):
* The calls at 0x457653 (`D3_GetReservedTexture`), 0x457666 and 0x457675
  (`GetVideoCacheSize`) call ours: the same figures read unsigned and capped at 1 GB, which
  changes nothing below 2 GB.
* At 0x449562 (`lea eax,[ebx-1]` … `dec eax`, 12 bytes) a jump to ours, which returns the entry
  to store: the saved one itself (default), or with `[video] crash_fallback=1` the one
  before, stopping at the first (smallest) instead of wrapping.
* Logged once: the memory figures, both mode lists, the saved entry and what is stored.

* **B47, the first display mode** (added 2026-12-13, CONFIRMED by running, runs "ws 3" to
  "ws 16"; [engine/widescreen.md](engine/widescreen.md) section 3): `LS_Main` always sets
  640x480 first, then Direct3D opens in the saved mode. dgVoodoo2 keeps its output at the first
  mode, so every larger mode was shown squeezed into 640x480 (in a window: in its top-left
  corner; in full screen: the display stayed at 640x480). `LS_Main`'s mode-list callback
  (its address at 0x44989B) is wrapped to note whether the saved mode exists in 16 bits, and its
  call of `LS_SetVideoModeEx` (0x4498C4) sets that mode instead of 640x480 when it does and the
  Direct3D list will take it. A change of resolution in Display Options during a run
  (`CheckVideoMode`, 0x453FA0) had the same fault: after its call of the renderer's
  `CloseVideo` (0x453FBE, now a call of ours) DirectDraw is released and created again with
  the game's `LS_ShutGraphicSystemEx` / `LS_InitGraphicSystemEx`, so the new mode is the first
  on a fresh object (CONFIRMED, runs "res 5", "res 6").

Not changed here: at most 16 modes (the list has 16 slots); wider modes are the `widescreen`
patch's (below). The PowerVR renderer keeps its fixed list of five (`ValidMode`).

### `widescreen`: wide modes, Hor+ (Phase 6 task 1)

Why: the game offers only 4:3 modes, and its picture is one zoom, `width / 320`, for both axes
([engine/widescreen.md](engine/widescreen.md) section 1).

How (CONFIRMED in code; the bytes checked at every place):
* 0x457621 (`D3D_EnumVideoCALLBACK`'s 16-bit, 4:3 and 16-mode test, 44 bytes): a jump to ours,
  which also takes 16-bit modes from just above 4:3 to 21:9 (`width x 256 / height` 0x156 to
  0x266) with at least 480 lines.
* `SetGeomOffset` (0x44CDB0) and `UpDateGeom` (0x44CE70): jumps to ours, which compute the same
  numbers at 4:3 and, in a wider mode, the zoom from the height (`height / 240`) and the 3D centre
  in the middle of the screen.
* The 30 `fmul dword ptr [FACTEUR_ZOOM_X]` of `EMUL_DrawPrim` and the sprite x at 0x46F6C4: calls
  to ours, which multiply and add the side margin (every register and flag kept); a point at or
  beyond the 4:3 picture's edge goes to the screen's edge, so fades still cover the screen.
* 0x457B60 (`D3D_LOW_DrawBmap`'s four corner sums): a jump to ours, which in a wider mode puts a
  picture 4:3 in the middle.
* Logged: each wide mode Direct3D may offer, and the zoom, centre and margin at each new size.

Shown by running at 1280x720 (runs "ws 11" to "ws 16"): the title menu, loading and briefing
pictures, Chelsea, the HUD and the pause menu as described in engine/widescreen.md section 2.

### `direct3d_default`: Direct3D without the setup program

Why ([engine/renderer.md](engine/renderer.md) 2.1): `InitDevice` (read of `HAL_Enable` at
0x4499CD) adds Direct3D and PowerVR only when `HAL_Enable` is on. The global starts at 0, and
its only writer, `LoadDirect3DSetup` (0x4493E2), sets it from `HAL\EnableHAL` when that value
exists, 0 or 1. Only the setup program `NCSETUP.EXE` wrote the value, so an install without
it draws in software.

How (CONFIRMED in code: those are the only two uses of 0x4D1CE8): when the DLL loads, before
the game runs, the patch checks that `HAL_Enable` is 0 and sets it to 1. Nothing is written to
the registry. `ZBuffer` stays as the game has it (off unless the registry says 1): the
PlayStation's drawing order; the depth buffer is a Phase 4 trial.

### `attract_demos`: the attract demos, with PS1 Europe's recordings

Why ([engine/game-flags.md](engine/game-flags.md), "When the attract demo starts"): the PC's
title menu plays the intro whenever its 750-frame countdown runs out; PS1 Europe plays the next
of six demos and the intro only after the sixth. The PC still has the demo player and the
demo cycle, but its level files have the recordings cut out
([formats/level-data.md](formats/level-data.md), "Attract-demo recording").

How (CONFIRMED in code; bytes checked at both places):
* **The recordings**: `test_install.py demos` copies the six blocks (1–2 KB each) from the
  user's extracted PS1 Europe disc into `port/game/DEMO/MAP02.DEM` … `MAP12.DEM`, each source
  file checked against our hash list and each block against its SHA-256. They are exactly the
  blocks missing from the PC's files (the same lengths). At start the patch loads the ones that
  look like a recording (entry 0 `00 00 01 00`, ends with `ALAN` and a zero word).
* **The countdown** (0x42782D, `mov ecx,"\STREAM1.EXE;1"; call play_this_stream`, 10 bytes): a
  jump to ours. While fewer than six demos have played and the next level has a recording, it
  continues in the PC's own demo cycle at 0x4272FF (next map of the table at 0x4B62B8,
  `set_self_running`, the function's own return: the same stack as at 0x42782D). Otherwise it
  plays the intro as before; after the sixth demo the count starts over (on PS1 Europe the
  intro program reloads the game, HYPOTHESIS, which has the same effect).
* **The recording** (0x441B60 in `GT_SelfDemo_Init`, `mov ecx,[0x8EFD60]`, 6 bytes): a call to
  ours, which returns the loaded recording for the level being started, else the original
  value. The game's `level` (0x4D0C78) is an **index into the level table** (0x4B61BC, 20
  entries of 12 bytes: map number, hero, …), not the map number: map 4 (Nadia) is index 5. The
  first version looked the recording up by index and found none (run "demos 1": Nadia stood
  still until an enemy killed her).
* The replay's input: during a demo `GetMyCurrentTime` advances the game by the recorded clock
  step of each frame (`calls += deltacalls`), and the player routine `GT_PlayPerso` takes the
  recorded pad word in place of `GetControllers`' (the same PS1 bit layout).

**Keeping the replay in step** (2026-12-12; runs "demos 4" to "demos 9" and the traces below).
A recording holds only the hero's buttons, so the enemies must decide exactly as they did on
PS1 Europe. Four differences were found; the first three are handled while a demo plays (and
only then):
1. **Attack reach** (CONFIRMED in code): an enemy chooses among the attacks whose reach, word
   +0x0E of the animation record ([formats/animation.md](formats/animation.md)), is longer than
   its distance to the hero (`do_perso_phase_attak`, then `Myrand` picks one). The PC's level
   files carry slightly different reaches from Europe's (206 attacks over the six levels, by a
   few per cent; Europe = Germany, the USA has a third set). `test_install.py demos` writes
   them to `DEMO\MAPnn.RCH`; at the demo start the patch writes Europe's values into the level
   file in memory (`ffcdorg`, 0x8F18F0), each only where the name and the PC value are found
   (log: "206 … set, 0 not found" over a cycle). The game reads the file again for every
   level start (`load_ffcd_fileHD`), so a normal game keeps the PC's values.
2. **The clock rate** (CONFIRMED in code): the recorded steps are in Europe's counts (50 a
   second). `GetMyCurrentTime` (0x4433D0) turns counts into game time as ×1,200/60 on the PC,
   ×1,200/50 on PS1 Europe, and every character timer runs on that time. The patch replaces
   `GetMyCurrentTime` with an exact copy that divides by 50 during a demo, and
   `GT_UnBlockAnimPerso`'s way back (0x408E12, 26 bytes) likewise.
3. **The camera's clock** (CONFIRMED by running): the camera is the PlayStation's, except that
   the PC moves it by real milliseconds (`Seb_RunCam` → `LS_ReadTimer`, 0x44521C and 0x445226;
   [engine/camera.md](engine/camera.md)). What is in view then changes with the machine's speed,
   and so does the number of random numbers the effects draw (`Myrand` is one table for
   effects and enemies): two runs of the same demo parted after 8 s, one with 4 more draws.
   Both calls now go to one continuous clock that during a demo advances **17 ms per game
   frame**, where the PC's rule gives exactly the PS1's camera: (17×30+500)/1000 = 1 step and
   (17×1230+20500)/1000 = a speed limit of 41. A first version used the replay's time
   (×20 ms) and restarted from 0: the camera saw a jump of −35 s on the first demo frame and
   was thrown off the map (`GetAltitude` crashed at 0x432CA1 in five runs); the clock is now
   continuous.
4. **The recording's first entry** (CONFIRMED by tracing both machines, 2026-12-12): the
   reader `GT_GetPlayDemo` (the same code in both programs) steps forward *before* it reads,
   so the entry at the pointer itself is never played. PS1 Europe's pointer lies 4 bytes
   before the block we copy, so Europe plays the block's entry 0 first; the port handed the
   game the block itself and skipped it. Every button and clock step then came one frame
   early. Seen in the traces: Europe's clock reads 3, 5, 7 … (entry 0 → entry 1's step 3 →
   entry 2's ten steps of 2), the PC's 2, 4, 6 … The patch now keeps 4 unused bytes in front
   of each recording and hands the game their address. Since then the two clocks agree at
   every frame of all six demos, and demos 1, 2, 3 play to their end (demo 6 nearly).
5. **Still open: the effects draw from the enemies' random table, and what they draw depends
   on what the renderer shows.** With the clock in step, the first difference in every demo is
   `Myrand`'s position (how many random numbers were drawn), before the hero differs. A trace
   of every draw's caller on both machines (2026-12-12, runs "trace v" / "trace w") shows:
   * `Myrand`'s 64-entry table is identical in both programs (CONFIRMED on the data), so a
     difference is always in *how many* numbers are drawn.
   * Most draws come from effects: the weather (`GT_InitSectorMeteo`, `GT_DoSectorMeteo`), blood
     (`set_blood_disp`, up to ~100 a hit), particles, explosions, footstep sounds.
   * Demo 5 (rain): spawns and landings of drops agree frame by frame until clock 37, where 20
     drops land on the PC and 19 on the PS1. `GT_meteo` spawns drops only in the map sectors
     drawn this frame (`NewNbSectorAff`, the list of sectors that came into view) and deletes
     every drop whose sector is no longer drawn (sector flag 0x10) (CONFIRMED in code, the same
     in both programs). The count of sectors coming into view differs between the two machines
     in about a fifth of the frames (CONFIRMED by tracing): the PC's renderer culls differently
     (screen, field of view, draw distance). So the weather keeps or deletes other drops
     (HYPOTHESIS for the drop at clock 37, the one explanation left by the trace).
   * Within a frame the weather draws before the enemies act (`game_main_loop`: player and
     movement, sector build, weather, objects, `GT_AllPersoAct`), and blood draws between
     enemies. A correction once a frame cannot keep the enemies' numbers in step.
   What would: making the PC cull sectors exactly like the PS1 during demos (impractical: the
   PS1's renderer would have to be copied), or correcting the counter at each draw an enemy
   makes, to Europe's value, from a table made by tracing the user's PS1 Europe disc (needs
   DuckStation and the BIOS at install time). **Decided by the user (2026-12-12): the demos
   stay as they are** (demos 1–3 play to their end, 6 nearly; 4 and 5 end early). No
   per-draw correction.

`[patches] attract_demos_trace=1` (off by default) logs every frame of a demo replay (clock,
step, random counter, the hero's position and action byte, sectors coming into view, and the
return address of every random number drawn; the same fields as
`tools/capture/ps1_trace.py` reads on PS1 Europe; `tools/capture/trace_compare.py` lines the two
up) and saves NC.EXE's `.data` section at each demo start to `DEMO\TRACE_n.BIN`.

### `focus_restore`: a lost focus no longer ends the game (B40)

Why ([BUG_LIST.md](BUG_LIST.md) B40): when the game loses the focus its window is repainted;
the repaint draws on the screen surface, and LibSys's `LSI_RestoreBmap` (0x4622E0) asks
DirectDraw for each lost surface back. It accepts one refusal, `DDERR_WRONGMODE`; any other
is a fatal `LS_Error` ("Cannot restore primary"). With the game not in front, the wrapper
answers `DDERR_NOEXCLUSIVEMODE`.

How (CONFIRMED in code; bytes checked at every place):
* **The refusal** (0x462319, 0x462374, 0x4623C7: `test eax,eax; je; mov ecx,eax`, 6 bytes, in
  front of each of the three error calls: screen, back buffer, the bitmap's surface): a call to
  ours, which goes on to the original refill (restored), past it (`DDERR_NOEXCLUSIVEMODE`: the
  surface is left for later, logged three times at most) or to the original error (anything
  else).
* **The loops** (`LSI_RestoreSurface`, 0x462410, replaced by an exact copy): the fill, flip,
  blit and lock routines each loop "draw; if lost, `LSI_RestoreSurface`; again" and stop only
  when it returns 0, which the original never does. With the refusal skipped, the repaint's fill
  then spun forever inside `LSYS_UpdateEvent` (whose re-entry guard stops the loop from
  handling messages) and Windows marked the game "not responding" (run "focus 5", where the
  thread was sampled in that loop). The copy returns 0 after a skip, so fill, flip and blit stop
  for that frame; a lock (0 there means an error box) waits 10 ms and tries again, from the game
  loop, which handles messages in between.

### `reduce_slots`: the Reduce cheat no longer crashes a level's start (B49)

Why ([BUG_LIST.md](BUG_LIST.md) B49): with the Reduce cheat (`CHICO`, game flag 0x20000) on,
`load_ffcd_file` (0x41FF00) shrinks the first characters, then, for each of the 38 character
types, walks the 40-slot character table (0x8EA670) for a character of that type. Each slot's
type is read at `[slot + 0x388]` with no check that the slot holds a character, so an empty
slot (0) makes it read address 0x388: an access violation on Windows NT and later. Windows
95/98 kept low memory readable (HYPOTHESIS: why it was not noticed in 1997).

How (CONFIRMED in code; the 14 bytes are checked before they are changed): at 0x42059B the loop's
`mov esi,[eax]; xor edx,edx; mov dl,[esi+0x388]; cmp edx,ebx; je found` becomes
`mov esi,[eax]; test esi,esi; je next_slot; cmp [esi+0x388],bl; je found`: an empty slot is
skipped, the rest of the routine is unchanged (`edx` is set again before any later use; the type
counter `ebx` stays under 256).

Test (runs "reduce a-c", 2026-12-22; `sound_mixer=1` with `[sound] test_reduce=1` keeps the flag
on; Return every 3 s to a new game): without the patch "Exception (C0000005) at address $42059F"
at the first level's load; with it Chelsea loads and plays, and the game quits normally.

### `registry_bounds`: a registry value too long for the game is refused (B41)

Why ([BUG_LIST.md](BUG_LIST.md) B41): `LSYS_RegGetValue` (0x4570E0) first asks for the stored
value's size, writing it into the caller's size variable, then reads with that size. No caller
sets the size beforehand (the first call is how they learn it), so a stored value longer than
the caller's buffer is written past it.

How (CONFIRMED in code): the routine is replaced by a copy (its first 5 bytes, `A1 D0 2A 5B 00`,
checked) that makes the same two calls through the game's own import slot (so `registry_log`
and `settings_per_user` still see them) and knows each of its 11 callers' real buffer, by return
address, from their stack frames: 32 bytes in `LoadDirect3DSetup` (the `HAL` values; its return
address lies right after), 128 in `LoadConfiguration` for `Mode` and the next string, 1,024 for
the six binary settings. A longer value is not read: the call fails as for a missing value and
the game keeps its default (logged, 8 times at most). An unknown caller gets the original
behaviour. The largest value the game itself stores is 72 bytes.

### `music_resume`: the music goes on where it paused (B43, B44)

Why ([engine/cd-music.md](engine/cd-music.md) 4, faults 3 and 4): `LS_ResumeCD` (0x45AA40) plays
the kept track again from its start, and passes the kept "count − 1" where `LSYS_PlayCD` wants a
count, so a once-only track (a stinger) comes back with count 0, "for ever".

How (CONFIRMED in code; its first 5 bytes `A1 60 6F 94 00` checked): the routine is replaced. It
asks the device where it paused (`status cdaudio position`, standard MCI: the music files and a
real drive both answer), plays from there to the track's end, and sets the game's loop timer
(0xFADA0, routine 0x45A810) to the time left, only for a looping track. A once-only track that had
already played to its end stays silent. If the device cannot say, the track starts again as
before, with the right count. Logged (20 lines at most).

### `music_fades`: the PS1's music fades (B42)

Why (fault 2): the game computes a music volume, 0 to 0x80 (the menu's music volume × the fade
of `play_track_trap`, run every frame, × the screen fade in `set_cd_volume` 0x425FF0) and hands it
to `SetCDDAVolume` (0x411F40); the PC's stand-in for the PS1 sound library throws it away (it
even reads the wrong fields of the block).

How (CONFIRMED in code; first 6 bytes `83 EC 28 C1 E1 07` checked): `SetCDDAVolume` is replaced by
a routine that sends `setaudio cdaudio volume to N` (0–1000) when the value changes; the music
player scales its own volume by it ([engine/cd-music.md](engine/cd-music.md) 5).

That alone made the songs lose their first seconds: the game mutes the music when it loads a
level (the title menu too), starts the level's song, loads, and raises the volume with the screen
fade-in. On the PS1 the drive cannot play music while it reads the level, so the song is heard
from its start when the picture comes (PS1 Europe's hands-off capture: the menu fades in from
124.5 s, track 6 starts at 125.1 s and is heard in that second, CONFIRMED by `soundcheck.py`).
The music files play during the load: before this patch over the LOADING screen, with it in
silence. So when the volume first rises from 0 and the track has played no longer than the
volume was 0, the track starts again from its beginning, through the game's own `LSYS_PlayCD`
with its own count (logged).

### `hit_counter` and `combo_29`: two combat fixes, off by default (B36, B37)

Both faults are in all six programs (PC, four PS1, N64), so fixing them makes fights differ
from every release. They are switches for the user to try; neither is on by default (the user's
decision, 2026-12-12: keep fights as every release plays them).

* **`hit_counter` (B36**, [engine/combat.md](engine/combat.md) 5). `GT_PersoTouchePersoPower`
  counts hits from attackers that are not in a combo (+0x38C; the time of the last one at
  +0x320). At 0x422B74 it saves the time and then compares the saved time with itself, so the
  count never starts again. The 44 bytes are rewritten in the order the code means: time since
  the last counted hit, save the new time, then count on (under 1,500 units) or start again at
  0. Same registers, same exits (CONFIRMED in code; the new bytes read back from the running
  game). In play: a hit that comes more than 1.25 s after the last one sets the count to 0, so a
  stagger or a knock-down needs hits in quick succession (HYPOTHESIS: not played).
* **`combo_29` (B37**, [engine/combat.md](engine/combat.md) 9). `GT_GetHeroCollideTouche`
  (0x416120) builds its 24 (action, attack) pairs with stores on the stack. The second "28" is
  `mov [esp+60h], si` at 0x416165. Those 5 bytes become a call to a helper that stores 29 there,
  so action 29 gives attack 20 (Ignatius's damage byte 15, Nadia's 5) instead of 0 (CONFIRMED
  in code).

Run "combat 1" (2026-12-12, both on through the local `ncport.ini`): the Highgate Cemetery attract
demo's fights played to the end without error and the game quit cleanly (CONFIRMED by running).
What the two fixes change in a real fight was not observed.

### `port_menu`: the optional settings in the game's own menus

So that no one has to edit `ncport.ini` by hand, the settings that are off by default or take a
value can be changed in the game. The PC never opens menu 26 (the PS1's Sound Management screen,
[engine/menus.md](engine/menus.md) 7); its nine rows become **Port Options** (page 1). Its
row 7, **More Options**, opens page 2: menu 27, the PS1's screen-position screen, which the PC
never opens either. Page 2 holds the console features (five rows) and in row 7 **Extra
Options**, which opens page 3: menu 37, the PS1's analog stick calibration, never opened on the
PC. Its drawing code sends the player straight back when the pad is not analog (on the PC never
analog), so the patch changes that test (`build_menu_prim` 0x436B63: menu 0x25 becomes -1, never
true). Page 3's "ESC = Previous" leads to page 2. Run "pages 3" (2026-12-12, CONFIRMED): pages 1
and 2 as before, page 3 opened, Blood and GAT Gun switched and saved, ESC back to page 2 and on
to Options. Page 3's row 7, **New & More**, opens page 4: menu 35, the old "Choose Level" box,
never opened on the PC. It had three rows, so its menu record now points at a nine-row list of
the port's own; Enter there started the chosen level, so that test changes too
(`build_menu_action` 0x43464F: menu 0x23 becomes -1). Run "pages 4" (2026-12-13, CONFIRMED,
`reference/captures/win_iso/pages_4_new.png`): pages 1-3 as before, page 4 opened, Scares
switched and saved, ESC back to page 3. Page 4's row 7, **Assist & Access**, opens page 5:
menu 24, the third password screen, which no menu leads to and no code tests by number
([engine/menus.md](engine/menus.md) 7); its nine rows are written over and its way back is page 4.
Run "access 1" (2026-12-13, CONFIRMED): menus 25, 26, 27, 37, 35, **24** opened in turn, Assist
Mode and Screen Shake switched and saved. Page 5's row 7, **Pad & Companion** (Phase 7), opens
page 6: menu 7, Move Screen, which only a hidden entry no code shows leads to and no code tests by
number (menus.md 7); its record gets a nine-row list of the port's own (it had seven) and page 5
as the way back. Pad Start moved there from page 5. Run "pages 6" (2026-12-13, CONFIRMED): menus
25, 26, 27, 37, 35, 24, **7** opened in turn, Companion and the mode switched and saved
(`[game] companion=1`, `companion_mode=2`), ESC back to 24. Page 2's bottom line
"ESC = Previous" leads back to page 1 (menu record +6 = 26).

Page 6's row 7, **Modern Engine** (2026-12-18, after Phase 8), opens page 7: menu 13, the PS1's
second control page, which no entry leads to. One code test names it: the end of
`init_menu_sel` (0x4340B3 `cmp eax, 0Dh`) gives menus 12 and 13 no cursor flag; that becomes
"menu -1" (0x4340B5 0x0D → 0xFF), as for menus 35 and 37. Its record gets a nine-row list of the
port's own (it had eight), with page 6 as the way back. The page holds Phase 8's switches and
the "Original" preset the plan asked for (PHASE8_PLAN.md, "What Phase 8 takes from it" 2):

| Row | Values | Writes | Counts |
|---|---|---|---|
| Picture | Original / Modern | `[patches] render_d3d11`; Modern also `[render] output=screen` if `output` was not `screen` or `backbuffer` | next start |
| Blending | PC / PS1 | `[render] blend` (chosen with the original picture: the picture becomes Modern too) | at once when our picture runs, else next start |
| Motion | Original / Smooth | `[render] tween` (needs the picture, as Blending) | next start |
| Sound | Original / Modern / Surround | `[patches] sound_mixer`, `[sound] surround` | the mixer next start; Modern ↔ Surround (and Surround → Original's rear speakers) at once when the mixer runs |
| Quick Save | Off / On | `[patches] quick_save` | next start |
| Set All To Original | (action) | every row above and page 8's back to the 1997 game; the row then reads "All Original" | as the rows |
| Modern Picture | (link) | opens page 8 (2026-12-19; page 7 now has ten rows) | |

Page 8, **Modern Picture** (2026-12-19): menu 12, the PS1's first control page, which no entry
leads to (menu 23, first tried, is the port's Extras films page). Its one code test, the same
`init_menu_sel` end (0x4340AE `cmp eax, 0Ch`), becomes "menu -1" (0x4340B0 0x0C → 0xFF); nine of
its ten rows are shown, with page 7 as the way back. Both rows need the Modern picture (chosen
with the original picture, the picture becomes Modern too, as Blending) and count at once when
our picture runs (`ncp_r11_set_2d`):

| Row | Values | Writes |
|---|---|---|
| Sprites | Original / Sharp | `[render] sharp_2d` (renderer.md 8.9) |
| HUD | Original / Wide | `[render] hud` = `center` / `edges` (wide video modes only) |

Run "pages 8b" (2026-12-19, CONFIRMED): with `render_d3d11=1 output=screen`, menus 25, 26, 27,
37, 35, 24, 7, 13, **12** opened in turn; Sprites and HUD switched and saved
(`sharp_2d=1`, `hud=edges`; log "sprites sharp, HUD at a wide screen's edges from now on"); ESC
12 → 13 → 7. The two pages: `reference/captures/win_iso/pages_8_pair.png`.

A row whose saved value differs from what this run uses says "(Next Start)"; with `[game] mode`
saved as Classic the page shows the 1997 values with "(Classic)" and does not switch (Classic
keeps every Phase 8 patch out). Only the keys that changed are written. Not on the page: the
renderer's finer settings (`scale`, `window`, `filter`, `msaa`), `[sound] voices` and
`rear_filter`, `[limits]`, the save keys: they stay in `ncport.ini`. Caveat: "Modern" asks for
our own window, which needs dgVoodoo2's `AppControlledScreenMode = false`
(`tools/port/test_install.py` writes it); with dgVoodoo2's default the renderer draws into the
game's own screen at the game's resolution instead (`output=backbuffer`) and says so in the log.

**Rows re-centred** (all pages, 2026-12-18): the game works out each row's width and x only when
a menu opens (0x4341F0: the sum of the character widths from the table at 0x4BB550, doubled in
the 640-wide menus; x = (320 or 640 - width) / 2, entry +0x0A and +0x0C). The port rewrites its
rows' texts while the page is open, so a longer text grew to the right only, and a selected row
(drawn larger) could run off the screen (seen in run "pages 6" and "pages 7b"). The port now
measures its rows again the same way after every change (`port_menu_center`, portmenu.h
`ncp_text_width`). Runs "pages 7a-e" (2026-12-18, CONFIRMED): menus 25, 26, 27, 37, 35, 24, 7,
**13** opened in turn; every row switched and saved the keys above, Set All To Original wrote
them all back, ESC back to page 6 (7b); the longest row selected ("Sound : Surround (Next
Start)") centred and inside the screen (7c); with the renderer and mixer running, Blending and
Surround changed at once (log "blending as on the PS1 from now on", "surround on from now on",
7d), Surround → Original turned the rear speakers off at once (7e).

| Page | Row | Setting | Takes effect |
|---|---|---|---|
| 1 | Hit Counter Fix : On / Off | `[patches] hit_counter` (B36) | at once: the 44 bytes are swapped in or back |
| 1 | Combo Damage Fix : On / Off | `[patches] combo_29` (B37) | at once: the 5-byte call is put in or the original store back |
| 1 | Frame Rate : 30 / 25 | `[timing] fps` | at once: the frame cap is set up again at the new rate (any other value from the file goes to 30 first) |
| 1 | Lower Res On Crash : On / Off | `[video] crash_fallback` | at the next start (the game reads it when it starts) |
| 3 | Blood : Red / Black | `[game] blood` (the `black_blood` patch; moved from page 2) | at once |
| 4 | Level Start Kit : Console / Pistol Only | `[game] level_kit` (the `level_kit` patch; moved from page 3, 2026-12-13) | at the next level start |
| 4 | Scares (New) : Off / On | `[game] scares` (the `scares` patch; the port's new content, [SCARES.md](SCARES.md), marked "(New)" on the row) | at the next level start |
| 4 | Parry & Dodge (New) : Off / On | `[game] parry` (the `parry` patch; new content, [PROGRESSION.md](PROGRESSION.md)) | at once |
| 4 | Manche (Recreated) : Off / Ignatius / Crowley / Not Built | the `manche_tube` patch, for one new game (not saved); Crowley only when `manche_tube.py --hero crowley` has built map 23, the hero saved as `[game] manche_hero`; "Not Built" until `tools/port/manche_tube.py` has made the level files ([MANCHE_TUBE.md](MANCHE_TUBE.md)) | the next new game |
| 4 | Progression (New) : Off / On | `[game] progression` (the `progression` patch; new content, [PROGRESSION.md](PROGRESSION.md)) | at once |
| 3 | Gallery : Off / Next New Game | the nameless cheat's flag (`game_pref+4` 0x4000), set for one new game: that game opens in MAP20, the developers' portrait gallery; the port clears the flag again at its level start (only if the port set it). Runs "gallery 1"–"gallery 3": gallery, then Quit Level, then the next game is Chelsea (CONFIRMED) | at once (next new game) |
| 3 | ATR Item : Cut / In Levels | `[game] atr_item` (the `atr_item` patch) | from the next start when switched on ("(Next Start)"); off at once |
| 3 | Camera : Normal / Top-Down | `[game] top_down` (the `top_down` patch) | at once |
| 3 | GAT Gun : As Released / Fires | `[game] gat_gun` (the `gat_gun` patch) | at once (the item's filing is changed in place) |
| 1 | Mode : Custom / Classic / Enhanced | `[game] mode` (below, "Modes") | at the next start (the row adds "(Next Start)" until then) |
| 2 | Adrenaline : On / Off | `[game] adrenaline` (the `adrenaline` patch) | at once |
| 2 | Combo Hints : Easy / On / Off | `[game] combo_hints` (the `combo_hints` patch) | at once (the hint is shown once per level, so a level where it was already shown keeps it shown) |
| 2 | Fight View : Short / Full | `[game] fight_view` (the `fight_view` patch) | at once |
| 2 | Difficulty Rules : PC / Japan | `[game] japan_easy` (the `japan_easy` patch) | at once; the block chances from the next level start |
| 2 | Blood : Red / Black | `[game] blood` (the `black_blood` patch) | at once |
| 2 | Upgrades : PC / Japan | `[game] japan_upgrades` (the `japan_upgrades` patch) | at once (switched on at weapon level 3: the spare at once) |
| 5 | Assist Mode : Off / Half Damage / Quarter Damage | `[game] assist` (the `assist` patch) | at once |
| 5 | Screen Shake : Full / Low / Off | `[access] shake` (the `shake` patch) | at once |
| 5 | Subtitles : On / Off | `[access] subtitles` (the `subtitles` patch) | the next movie |
| 5 | Vibration : Full / Half / Off | `[input] vibration` (the `gamepad` patch) | at once |
| 5 | Pad Stick : Analog / Digital | `[input] analog` (the `gamepad` patch) | at once |
| 5 | Pad & Companion | opens page 6 | |
| 6 | Pad Start : Back Only / Pauses | `[input] start_pauses` (the `gamepad` patch; B29) | at once |
| 6 | Companion : On / Off | `[game] companion` (the `companion` patch; "Not Loaded" without it) | at once (Off: the companion is an enemy again) |
| 6 | Ally Mode : Passive / Balanced / Aggressive | `[game] companion_mode` | at once |
| 6 | Revives : 0–3 | `[game] companion_revives` (times a level it gets up instead of dying) | from the next level |
| 6 | Partner Hero : On / Off (Not Built) | `[game] partner` (the other hero as the companion, in levels built by `tools/port/partner.py`: [PARTNER.md](PARTNER.md)) | from the next level |

* **Where.** A "Port Options" row is written into the empty row 7 of Options (menu 25) and the
  empty row 5 of the pause options (menu 3). Its screen's back link (menu record +6) and its
  bottom line are set to the menu it was opened from: "ESC = Back To Options Menu" or
  "ESC = Previous".
* **How it switches.** Enter, Left or Right on a row switches it, as the game's own switches
  ("Music : On") do, with the game's menu sound. The rows are acted on in a hook after
  `build_menu_action` (the two calls 0x434588 and 0x43787F), which `music_volume` shares. The
  hook acts only when Port Options was open before the call and still is, so the Enter that
  opens the screen does not also switch its first row. Key bits (CONFIRMED in code): 0x10
  confirm, 0x20 back, 0x40 right, 0x80 left; the menu shown is the word at 0x4D0BE8, the cursor
  row the record's +0xA.
* **Saving.** Each change is written to `ncport.ini` at once (`WritePrivateProfileStringA`: the
  line is changed in place and the comments stay; a missing line or section is added). If the
  file cannot be written, the log says so and the change holds until the game ends.
* Not on the screen: the log switches and `attract_demos_trace` (tools for testing) and the
  paths in `[saves]` and `[music]`. The music's volume has its own slider (`music_volume`).

Runs "port menu 1" and "port menu 2" (2026-12-12; CONFIRMED by running):
* **Run 1, from the main menu.** Options shows the new row and Port Options shows the four rows.
  Each key press switched one row (log and picture), all four were saved to `ncport.ini`, and
  ESC went back to Options.
* **Run 2, from a level.** At the start the log showed the saved values (On, On, 25, On), and
  the frame cap measured 25.00 frames a second. In Chelsea the pause menu's Options showed the
  row, Hit Counter Fix was switched Off during the level (the bytes swapped back), and ESC went
  back to the pause options.

Afterwards the local `ncport.ini` was restored from its copy.

Run "pages 1" (2026-12-12, CONFIRMED by running): main menu, Options, Port Options (four rows and
"More Options"), More Options (Adrenaline and Combo Hints), both switched (saved), ESC back to
page 1 with the cursor on "More Options", ESC back to Options.

### Modes: Custom, Classic, Enhanced (`[game] mode`, Phase 4 step 5)

The brief asks for a "Classic" mode (one original version exactly) and an "Enhanced" mode. The
setting is read once at start, before any patch, and decides which patches run:

| Mode | Value | Patches applied |
|---|---|---|
| Custom | 0 (default) | each patch by its `[patches]` line, as before |
| Classic | 1 | only `registry_log`, `no_cd`, `settings_per_user`, `saves_per_user`, `frame_cap`, `video_modes`, `direct3d_default`, `focus_restore`, `registry_bounds`, `dpad` and `port_menu` (each still by its own line); every other patch off, whatever `[patches]` says |
| Enhanced | 2 | every patch on, whatever `[patches]` says, except `hit_counter` and `combo_29` (they change fights; off by the user's decision), Phase 8's engine parts `render_d3d11`, `sound_mixer`, `quick_save` (they replace the original look and sound: the player's choice, on Port Options' Modern Engine page) and the test aids `render_capture`, `tween_study`, which all keep their own lines. **Fixed 2026-12-18**: from Phase 8 until then Enhanced turned all of these on too, the two test aids included (run "mode enh2", CONFIRMED: all seven off, `scares` on by the mode) |

* **Classic = the PC release of 1997, made to run.** The kept patches change nothing in play:
  they replace the CD, move settings and saves to the user's folders, cap the frame rate (on the
  hardware of 1997 the game never ran faster than this; on today's it would), read today's video
  memory sizes, choose Direct3D without the setup program, keep a lost focus from ending the
  game, keep a too-long registry value out of the game's buffer, and let a pad's d-pad move.
  Everything else is left out, the bug fixes included (the clock runs 4 % fast again, B01; the
  music restarts after a pause, B43; and so on), and so are the console features: their Port
  Options rows show the PC's values and do nothing, and the two fight-fix rows are locked.
  Frame Rate and Lower Res On Crash still work. HYPOTHESIS: `dpad` and `focus_restore` could be
  argued either way; they are kept because without them the game is hard to play on today's
  machines, not because the 1997 game behaved so.
* **Enhanced** differs from the shipped `ncport.ini` (where every patch but the two fight fixes
  is on already) only when `[patches]` lines were set to 0 by hand. The console variants
  (`[game]` switches: Adrenaline, Combo Hints, Fight View, Difficulty Rules, Upgrades, Blood)
  stay the player's choice in Custom and Enhanced: they are other versions' rules, not fixes.
* The log names the mode first and marks every patch the mode decided ("off (Classic mode)",
  "on (Enhanced mode)").

Runs "mode classic" (Classic: the log as above, the game reached Chelsea and played) and "mode
enhanced" (Enhanced with `[patches] attract_demos=0`: the patch was applied anyway, the two fight
fixes stayed off), 2026-12-12: CONFIRMED.

### `camera_speed`: the camera's speed limit as on the PS1

The follow camera (`Seb_RunCam`) cuts its sideways move per frame to a limit. On the PS1 that is
41 units a frame, at 30 frames a second 1,230 units a second. The PC reads the milliseconds since
the last frame (`LS_ReadTimer`, `GetTickCount`) and computes `(ms × 1230 + 20500) / 1000`: the
rounding term is multiplied by 41 too, so the limit is 41 per 1/30 s **plus 20.5 per frame**,
1,845 units a second at the port's 30 fps ([engine/camera.md](engine/camera.md), "Timing";
CONFIRMED in code). The patch changes the constant in `lea edx, [eax + eax + 5014h]` (0x445E17,
`eax` = ms × 615) to 1F4h (500): `(ms × 1230 + 500) / 1000`, 41 per 1/30 s as on the PS1 at any
frame rate. `GetTickCount` moves in steps of about 15.6 ms, so single frames see 31 or 47 ms and
a limit of 38 or 58; it averages 41.

Run "camera 1" (2026-12-12): the log shows the patch applied, and the attract demo's camera
follows the hero as before (CONFIRMED by running). That the camera now swings at the PS1's pace in
quick turns is CONFIRMED in code only; by eye it is a HYPOTHESIS (the limit only bites when the
camera is far behind).

### `adrenaline`: the N64's Adrenaline switch

The N64 has an option the PC and PS1 lack, **"Adrenaline : On / Off"** ([engine/menus.md](engine/menus.md)
section 5). The HUD routine that draws the second bar and runs the timed health drain runs that
whole part only while it is On, so **Off means no second bar and no health drain**. The PC's twin of
that routine is `set_board_live_regl` (0x40A7B0); its last part, after five tests that leave it out
in menus, cheats and the like, calls `set_board_cont_bar` (which adds the bar's pictures to the
frame, every frame) and then counts the drain down (CONFIRMED in code).

* **The patch.** The last two of those tests, `test cl, 40h / jne / test dl, 40h / jne` (18 bytes
  at 0x40A968), become a call to a small routine of ours and one `jne` to the same place
  (0x40AA50). Our routine makes the same two tests and then a third, the setting's, and returns
  the answer in the flags. With Adrenaline Off the whole part is skipped, as on the N64: no bar
  pictures and no drain. With it On the game runs exactly as before.
* **The setting.** `[game] adrenaline` (1 = On, the default, as every PC and PS1 release; 0 =
  Off). Port Options shows it as "Adrenaline : On / Off" and switches it at once.
* The PC also has a dormant drain stop, `game_pref+4` bit 0x8, that nothing sets
  ([engine/game-flags.md](engine/game-flags.md)); it would stop the count but keep the bar. The
  N64 does not use it, and neither does this patch.

Runs "adrenaline 1–4" (2026-12-12; CONFIRMED by running; the meter is the word at 0x93351E,
read with `run_game.py --watch`):
* **Runs 1 and 2** never reached a level: the tool waited for two "play cdaudio" lines, which the
  title music alone gives, and the attract demos started. Run 2 still measured the meter with
  Adrenaline On during the demos: it fell within 7 s of demo 1 and about 6 points a second in
  demo 2.
* **Run 3, in Chelsea.** Before the switch the blue bar is at the left edge of the screen. Pause,
  Options, Port Options, "Adrenaline : On" switched to Off (saved `[game] adrenaline=0`); after
  that the bar is gone and the meter did not move for the remaining 100 s.
* **Run 4, the same demo with Adrenaline Off** from the start (the log says so at start): the
  meter stayed at 256 for the whole 70 s demo and the bar never appeared. (The demo ran longer
  than in run 2: demos drift with what is on screen, `attract_demos` point 5; HYPOTHESIS that the
  missing drain is part of it.)

What the switch does to the game's balance is not measured: Adrenaline Off makes the game
easier, as on the N64.

### `fight_view`: the N64's draw distance in fights

The camera eases the draw distance (where the fog to black is complete) toward 3,050, but toward
1,750 while it frames a fight, except on MAP18; so on the PC and the PS1 the surroundings go dark
in every fight. The N64 keeps 3,050 ([engine/camera.md](engine/camera.md), step 8; CONFIRMED in
code). The patch: the immediate of `mov ecx, 6D6h` in `Seb_RunCam` (0x44596A) becomes 0BEAh.
`[game] fight_view`: 0 Short (1,750, default, the PC and PS1), 1 Full (3,050, the N64). Port
Options page 2: "Fight View : Short / Full", switched at once.

Runs "fight view 0" and "1" (2026-12-12; CONFIRMED by running): attract demo 1, the draw distance
(0x8E81FC) watched. Short: 3,050, then 1,750 during the gargoyle fight (41.9 to 46.9 s), then
back. Full: 3,050 throughout. The frames at 44 s: with Short the back wall is dark; with Full the
wall, a torch and a far tomb are visible (`fightview_compare.png`).

### `japan_easy`: PS1 Japan's difficulty rules (Easy, and the Hard item lock)

PS1 Japan, the newest release, makes Easy easier than every other version
([engine/versions.md](engine/versions.md), "New in Japan"; [engine/combat.md](engine/combat.md)
section 8). Each change was read in Japan's code and matched to its PC twin (CONFIRMED in code).
With `[game] japan_easy=1`, on Easy:

| Japan's rule | Japan | The PC routine and the patch |
|---|---|---|
| the hero takes **half damage** | 0x8004F750 halves the value in the hero's branch, outside the demo modes | `GT_GetSubLiveVal` (0x422600): its nine calls go to a wrapper that calls it and, for the hero, halves the value and the damage computed from it |
| creatures **block half as often** | `game_main_loop_init` halves bytes 6–7 of the 38 life records at level start, outside the demo modes | the call of `init_board_val` in `game_main_loop_init` (0x4265D7) goes to a wrapper that then halves the 38 values at 0x8F0656 (every 8 bytes). It remembers the values it wrote, so a second call without a new level load does not halve again |
| **knives** half as fast | `efx_add_knife`: the vertical speed halved; `play_efx_knife`: the two steps per frame halved | a wrapper at the one call of `efx_add_knife` (0x419B87) halves +0x22; in `play_efx_knife` the two `shl 3 / sar 0Eh` (0x41D0D9, 0x41D0F6) become calls that add one more `sar 1` |
| **fireballs** at 60 % | `efx_add_boule`: +0x20 and +0x24 × 60 / 100 | a wrapper at the one call (0x419B99) |
| the **Snake** (MAP15) calls no helpers | `do_Puit` runs that part on Hard only | 0x4174B3: the "helper found" test becomes a call that also answers "skip" on Japan's Easy |
| the **MAP17 boss** calls no helpers | `do_Jose`, the same | 0x417C3C: likewise |

* **When.** Easy, `[game] japan_easy=1`, and not in the demo modes (`game_pref` word 0 & 0x30).
  Japan leaves the demo modes out of the first two rules only; the port leaves them out of all,
  because its attract demos are PS1 Europe's recordings.
* The hero's own row (type 0) is halved too, as in Japan; whether that value is ever used is
  open (combat.md).

**Hard: the item lock** (added 2026-12-12). Japan's routine 0x80056130: on Hard, outside the demo
modes and without the Unlimited cheat (`game_pref` word 1 0x10000000), below weapon level 2
(0x933502) items 6, 7 and 8 (flash, napalm, GAT gun) cannot be used, and at level 1 items 4 and
12 (freeze, ATO) neither. At level 0 those two are allowed: Japan's own rule, kept as it is
(versions.md calls it a likely slip).

| Japan | The PC routine and the patch |
|---|---|
| the two item-button handlers (Japan 0x80045274, 0x8004530C) test the lock after `GT_TestPadd(0x200)` and do nothing with a locked item | their twins `GT_TestUseBoardItemNoAction` and `GT_TestUseBoardItem`: their calls of `GT_TestPadd` (0x402A48, 0x402A9B) go to a wrapper that answers "not pressed" for a locked item |
| 0x800561E4 draws a semi-transparent X (HUD page, u 0x60–0x7F, v 0xE0–0xFF) in the plane of the turning item icon, after each icon drawing of the HUD routine | the five calls of `set_board_obj` in `set_board_prim` (0x40B24F, 0x40B28D, 0x40B394, 0x40B415, 0x40B44E) go to a wrapper that then draws a **flat red X** (two slanted F4 quads, the same primitive the spare-life bar uses) 22 units above the icon's pivot; the pivot is taken from the five `SetGeomOffset` calls before them (0x40B23D, …, 0x40B43C), recorded by a wrapper |

The X art is on the PC's HUD page too (the PC's INGAME02 equals Europe's), but the port draws an
untextured mark: an approximation of Japan's look, not a copy (HYPOTHESIS that a textured quad
through the PC's primitive list would work as well; not tried). Run "jlock 1–2".

Runs "japan 0–2" (2026-12-12), Chelsea, the hero standing still:
* **0, PC rules**: the creature's blow costs about 320 points (4,096 = full health).
* **1, Japan rules**: the log shows `the hero is hit (attack 38): 160 points instead of 321`
  twice, and the health bar falls by 80 a step (CONFIRMED by running).
* **2, Japan rules**: the block chances at level start: the hero 255 → 127, type 4 20 → 10,
  type 8 120 → 60, type 12 230 → 115 (CONFIRMED by running).
* The knives, fireballs and the two bosses are in later levels: those parts are CONFIRMED in code
  only (the two boss stubs were checked against the code after their jump targets); in play they
  are a HYPOTHESIS.

### `japan_walls`: PS1 Japan's invisible walls (B21)

PS1 Japan's level files set sector flag 0x800 ("blocked for the hero": `GT_TestCollHero` and
`GT_RecalFloorPerso3D` treat every edge as a wall) on 14 sectors that every other version leaves
open ([formats/regional-levels.md](formats/regional-levels.md)). The PC's level files have the
same sectors with the same numbers, boxes and outlines, in all three sets of each level; they
differ from Japan's there only in that bit (CONFIRMED as data, 2026-12-12, from both versions'
sector exports). Four of them (Thames Tunnel 6, 7, 1101, 1102) have no floor at all.

| Level (`level` = MAP) | Sectors |
|---|---|
| 0 Chelsea | 298, 423, 451, 452, 454, 460 |
| 3 Thames Tunnel | 6, 7, 1101, 1102, 1507, 1512 |
| 9 Smithfield | 1554, 1704 |

* **How.** At level start (the shared hook on `game_main_loop_init`'s call of `init_board_val`,
  0x4265D7, which `japan_easy` and `japan_upgrades` also use), for the current `level`
  (0x4D0C78), each sector record (`maphead` 0x8EA520 + 36 × number) gets 0x800 if its box
  (+0x0E: x min, x max, z min, z max) is the expected one; the level files stay untouched.
* Run "walls 1" (2026-12-12): at the Chelsea start the log says `level 0: 6 sectors closed`
  (CONFIRMED by running). Earlier in the same run, the title screen's backdrop map is loaded
  while `level` is still 0; there the boxes did not match and nothing was changed, which is what
  the check is for. Walking into the closed places has not been tried: that they then stop the
  hero is CONFIRMED in code only; what Japan closed them against (a way out of the level, a fall
  into a hole) stays a HYPOTHESIS.

### `japan_upgrades`: PS1 Japan's weapon-upgrade rewards

PS1 Japan rewards weapon upgrades more than every other version ([engine/versions.md](engine/versions.md),
"New in Japan"). Each part was read in Japan's code and matched to its PC twin (CONFIRMED in
code). With `[game] japan_upgrades=1`, on every difficulty:

| Japan's rule | The PC routine and the patch |
|---|---|
| each upgrade adds **5 to every item the hero carries** (slots 1–13) | `GT_RecalPersoUpgrade`: its call of `init_menu_add` (0x44042B), made only when the weapon level changed, goes to a wrapper that adds 5 to every non-zero count (shorts from 0x933564) first |
| weapon level 3 gives a **spare life**: a kill puts the hero in state 13 with full health instead | `GT_PersoKilled` (0x421580): its first 5 bytes jump to a stub that, with the spare, uses it (`GT_PersoChute` with 13, `GT_SetPersoLive` with 0x1000) and returns |
| **healing past full** with the spare gone brings it back and keeps only the excess | `GT_SetPersoLive` (0x423B70): its first 6 bytes jump to a stub that, in that case, lowers the health by the maximum first, so that the PC routine ends where Japan's does |
| when the **empty adrenaline drains** the health to 0, the spare refills it | `set_board_live_regl` 0x40AA17: the drain step (the PC's own `−4`) moves to C, followed by Japan's step |
| the spare comes back at **level start and rebirth** at level 3 | wrappers at both calls of `init_board_val` (0x425F59, 0x4265D7; with `japan_easy` the second is its hook, which takes this step along) and at the call of `GT_RebornHero` (0x423783) |
| the **health bar** shows the spare: health blue, the rest of the bar red | the call of `set_board_live_bar` (0x40A8C2): the health colour moved to blue (Japan: `colour << 16`), then one more flat rectangle, red, to the bar's end, built as the PC builds its own |

* Japan keeps the spare in its `BoardItem` block (0x800CD938); the port keeps it in the DLL. Every
  level start sets it again, so a loaded game gets it too.
* Japan's drain step uses the spare at every step, but the refill goes past full and so gives it
  straight back (CONFIRMED by running, as the code says): in effect the spare is used when the
  drain reaches 0.
* Not part of it: Japan's extra use of item slot 13 in `GT_RecalPersoFire` from level 2 (its
  meaning is open).

Runs "upgrades 0–2" (2026-12-12), Chelsea, the weapon level set to 3 in memory at 25 s (the run
tool's new POKE step):
* **0 and 1** (rewards off and on, the hero standing still): the creature stops attacking at
  31 s in both, while the game's clock runs on: the game's own behaviour, not the patch.
* **2** (on; the adrenaline set to 0 at 26 s and at 78 s): the first drain killed the hero at
  47.9 s (no spare yet); the rebirth at 67 s gave the spare (log); the health bar was blue and
  red; the second drain reached 0 at 103.7 s, the spare refilled it (50 → 4,028), and the third
  drain to 0 killed him (CONFIRMED by running). Frame: `reference/captures/win_iso/upgrades_compare.png`.
* The +5 items and the kill by a blow with the spare are CONFIRMED in code only (no upgrade or
  kill happened in these runs); in play they are a HYPOTHESIS.

### `black_blood`: PS1 Germany's black blood

PS1 Germany tints its blood with only the green part of the light colour under the character
(Perso +0x2E0, `& 0xFF00`), in the two routines that draw blood; the red blood texture then comes
out near black ([engine/versions.md](engine/versions.md) "Germany against Europe"; CONFIRMED in
code, Germany's and Europe's routines compared). With `[game] blood=1`:

* `set_blood_disp` (pools and splats), 0x41E047: the mask `and eax, 0FFFFFFh` becomes
  `and eax, 0FF00h` (the immediate is written when the setting changes);
* `set_perso_blood` (the spray off a hit), 0x43EFF7: `mov edi, [ecx+2E0h]` becomes a call that
  loads the colour and, with the setting on, keeps its green part.

Germany's other change, no blood band behind the menu text, is not part of it.
Runs "blood 0–1" (2026-12-12), Chelsea: the patch applied and the setting read in both
(CONFIRMED by running); no blood came close enough to the camera in these runs to see the
colour, so the look on screen is a HYPOTHESIS until a run shows it.

### `combo_hints`: Japan's and the N64's View Combos

Every level has one combo hint, the small box with a combo's name and its keys ("Triple
Strike" in Chelsea). The PC, like PS1 Europe and the USA, shows it **on Easy only**; in PS1 Japan
and on the N64 the "View Combos" option replaced that test, so a Hard player can have the hints and
an Easy player can turn them off ([engine/options.md](engine/options.md) 3.3, CONFIRMED in code).

* **The PC's test.** `set_menu_combo` (0x4381F0) returns when `game_pref` word 1 has any bit of
  0x0B021000: 0x08000000 is Hard, the others the Disable Combos and Play Monster cheats and the
  level end (CONFIRMED in code).
* **The patch.** The 11 bytes `test eax, 0B021000h / jne 0x43832A` at 0x43821E get either the
  mask without the Hard bit (0x03021000: **On**, either difficulty) or an unconditional `jmp`
  (**Off**, never). The setting `[game] combo_hints`: 0 Easy only (default, the original), 1 On,
  2 Off. Port Options shows "Combo Hints : Easy / On / Off" and switches it at once.
* Japan's View Combos also gates the first level's "Use Item" pickup help; the PC never opens that
  box ([engine/menus.md](engine/menus.md) 6), so there is nothing to switch.

Runs "hints 1–5" (2026-12-12; CONFIRMED by running, all in Chelsea, the first level):
* **1, Easy, Off**: switched Easy → On → Off in the pause's Port Options (both saved); no hint in
  the 80 s after resuming (with the PC's rule it came about 6 s after resuming, run "adrenaline 3").
* **2, Easy, On**: the hint appears (1:16).
* **3** missed the menu rows (blind key presses; Enter opened SetUp Controls); not used.
* **4, Hard, On**: "Difficulty : Hard" in Options, then Combo Hints On; the hint appears (1:12).
* **5, Hard, Easy rule** (the control): no hint in two minutes of the level.

### `boss_cut`: Cut Body no longer protects the final Boss (B38)

Why ([engine/combat.md](engine/combat.md) 6): with the Cut Body cheat on, `GT_HeroCutBody`
(0x424CC0) refuses to cut part 1. In MAP18 part 1 is the only part of the final Boss that can be
cut. PS1 Japan tests `(game_pref word 0 & 0x4000038) == 8`, which leaves MAP18 (bit 0x4000000)
out; the N64 also skips the rule there.

How (CONFIRMED in code; the bytes read back from the running game): the PC's 17 bytes at
0x424D5E (`test al,8` / `je` / `test al,30h` / `jne` / `cmp ebx,1` / `je refuse`) become
`call` to a short assembly helper, then `jne 0x424F1A` (refuse) and six NOPs. The helper clears
the zero flag when Japan's test says refuse (word 0 in EAX, the part in EBX) and keeps every
register.

Runs "boss cut 1–3" (2026-12-12): run 3 let the Highgate Cemetery attract demo play, with Nadia
fighting several creatures, so the new test ran on many hits: no error, normal play, a clean quit
(CONFIRMED by running: nothing changes with the cheat off). The MAP18 case itself was not played
(it needs the cheat and the last level). That the Boss can now be cut there: CONFIRMED in code
only.

### `map_lines`: the map screen loses no wall piece (B05)

Why ([engine/versions.md](engine/versions.md) 3): the map screen draws the level's walls from
line pieces of 16 bytes (`MAPcurprimLINE`, a pointer at 0x8E8780 to 192 of them: a direction,
a word whose low byte is a group, two end points). `opt_menu_view_map_line` (0x431BE0) merges
each new piece into one that shares an end point and runs the same or the opposite way. The PC,
PS1 Europe and PS1 USA also merge pieces of different groups. PS1 Japan asks, in both cases,
that the group bytes are the same.

How (CONFIRMED in code): the routine is replaced by Japan's, written in C (same end-point
arithmetic, same 192 slots, same "add to the first free slot" ending).

Runs "map lines 40/41" (2026-12-12, Spitalfield's start, the map opened with Tab held 0.5 s, off
and on): the outlines are the same except at the bottom right of the start street. Without the
patch the bottom wall line has a **gap** between the right-hand wall and the slanted piece
beyond it. With the patch that line is whole, and the right-hand wall runs down to meet it
(CONFIRMED by running). So merging across groups moves an end point and loses a piece. HYPOTHESIS:
that is the fault Japan fixed; other levels were not compared.

### `item_count`: an item's count never goes below 0 (B04)

Why ([engine/versions.md](engine/versions.md) 3): `GT_PersoAct` (0x43FB60) takes one from the
used item's count (16-bit counts at 0x933564, the item number at hero+0x3A1) at two places,
0x43FCA2 and 0x43FD41, without looking at the count. PS1 Japan only takes one when the count is
above 0.

How (CONFIRMED in code): each place's 16 bytes (`xor eax,eax` / `mov al,[esi+3A1h]` /
`dec word [eax*2+933564h]`) become a call to a short assembly helper that does the same behind
Japan's test. Like the original it changes only EAX and the flags.

Runs "item count 1–6" (2026-12-12, Spitalfield, memory watched from outside): pressing Use Item
with every count at 0 changes nothing, **with or without the patch** (runs 1 and 3). So these runs
did not reach the faulty case; whether play can reach it stays HYPOTHESIS. With every count set
to 3 from outside, an item selected (Numpad 1) and Use Item held, item 13 went 3, 2, 1, 0, then the
game moved on to item 12, which went 3, 2, 1, 0; nothing went below 0 (run 6, CONFIRMED by running:
the helper takes one as before).

### `dpad`: the d-pad works (B27)

Why ([engine/controls.md](engine/controls.md) 4.5): every frame `JOY_Refresh` (0x458E90) fills a
DirectInput state (DIJOYSTATE2, 0x110 bytes) for each of up to 16 pads, and the game reads the
stick's X and Y from it, but never the d-pad field (+0x20).

How (CONFIRMED in code): `JOY_Refresh` is replaced by a C copy that makes the same two calls
(Poll, then GetDeviceState) and then writes a pressed d-pad into X and Y (`pad.h`): each
direction sets its axis to the end of the game's range (−1000 or 1000); an axis the d-pad does
not press keeps the stick's value; diagonals press both. So the d-pad moves the hero and the menu
cursor wherever the stick does, including the "joystick 1" directions of the bindings.

Checked (CONFIRMED by test): `proxytest` runs the rule for the eight positions, centred, and an
angle next to up (10 checks). In a run without a pad the patch applies and the game plays
normally. **Not checked with a real pad** (none on the test machine). That the d-pad now works on
a real pad is a HYPOTHESIS. Pads whose drivers report the d-pad as buttons instead of a POV hat
were already usable: their d-pad can be bound like any button.

### Picture quality and HD textures (Phase 6 task 5)

**Picture quality: done, through dgVoodoo2.** The game filters bilinearly and makes no mipmaps
([engine/renderer.md](engine/renderer.md) 2.2), so distant floors shimmer and edges are jagged.
`test_install.py wrapper dgvoodoo2` now writes, in `dgVoodoo.conf` `[DirectX]`, `Filtering = 16`
(16× anisotropic), `Mipmapping = autogen_bilinear` (dgVoodoo2 makes the mipmaps) and
`Antialiasing = 4x`. Run "hq 1" (CONFIRMED by eye, compared with "restart 3" at the same place):
smoother edges on the pillars and the fence, calmer distant cobbles; the fences' see-through parts
are clean (no dark fringe from the made mipmaps). No change in the game's code.

**HD textures: not done.** What a replacement would need (CONFIRMED in code, the plan itself a
HYPOTHESIS):
* the textures are the PS1's: 8-bit pictures in 256 × 256 pages, each part of a page drawn with
  its own 16- or 256-colour palette (a "clut"). The PC keeps one DirectDraw surface per page and
  one alias surface per palette in use (`D3D_LOW_prepareTexturePal` 0x4617B0,
  `D3_CreateTextureAlias` 0x465050, `D3_TextureSetPalette` 0x4652C0). Animated textures change
  the palette, not the pixels, and `D3D_LOW_DetoureTexture` rewrites parts of a page for
  see-through edges;
* so a replacement would key each part of a page by (page, palette), find which rectangle of the
  page each polygon uses, and draw those polygons with a separate full-colour surface. That means
  hooking the DirectDraw and Direct3D 5 objects under the game (or a dgVoodoo2-style wrapper of our
  own), with palette animation and the page rewrites lost or redone;
* and there are no HD textures to put in: they would have to be painted or upscaled by the user
  from their own copy.
That is a project of its own, larger than the rest of Phase 6 together. Left open, with the hook
points above.

### `records`: statistics, achievements and the Extras (Phase 6 task 7)

None of this is in the 1997 game. What the port counts, outside the attract demos (CONFIRMED in
code unless marked):
* **Play time**: in a level and not paused, from the performance counter, once a frame (a frame
  longer than 0.2 s counts 0.2 s). The level's opening fade is not counted. Saved every 10 s of
  play and whenever a menu opens, so a game closed in mid-level loses at most 10 s.
* **Creatures killed**: once a play frame, after the level-end check `GT_GameFinish` (called by
  `set_hero_disp` at 0x43EFE1, hooked there), the port looks at the level's 40 character slots
  (0x8EA670) with the test the game's own "Monsters : %" uses (`GT_GameFinish_Monsters`
  0x425830: flags +0x2C8 & 0x12080000, not +0x2D0 & 0x2000, not +0x2C8 & 0x20000000, kind +0x388
  not 6); a slot seen alive that turns killed counts one.
* **Deaths**: the hero's health (+0x35A) going from above 0 to 0 or below. **A hit**: the health
  falling by 32 or more in one frame (the adrenaline drain takes 4).
* **A finished level**: the level-end screen opening, menu 6 (from `GT_GameFinish`) or 36 (the boss
  levels, from `set_end_boss`), seen by the frame step or after `build_menu_action`. With it: the
  creatures-killed percentage (`GT_GameFinish_Monsters`), Hard (`game_pref` word 1 bit
  0x08000000) and the assist mode.
* **A finished game**: `PSX_main` playing `end.crh` (0x444F5A) other than from the gallery.
  **Films seen**: `int.crh` (0x444F45), `end.crh`, `go.crh` (0x444F6F).

The file: `records.ini` (`[records]`, plain numbers) in the saves folder of `saves_per_user`
(found by asking that patch where `NIGHTMARE.0` would go), else the game folder.
It is written in one go (built in memory, written to `records.tmp`, then moved over
`records.ini`, so a game closed mid-write keeps the old file); the play-time save every 10 s runs
on a worker thread, the others at once. It used to take ~20 ms on the game's thread every 10 s
(13 `WritePrivateProfileString` calls), enough to make frames late (renderer.md 8.5, CONFIRMED).

The ten achievements: First Blood (a kill), Monster Hunter (100), Scourge Of The Night (500),
First Light (a level), Halfway Through (10 different levels), Dawn Breaks (the game), Untouched
(a level without a hit), Clean Sweep (a level with every creature killed), Hard As Nails (a level
on Hard, assist mode off), Night Owl (two hours). One unlocked during a level is named on that
level's end screen (the empty row 5 of menus 6 and 36: "Achievement : name", "+n" for more) and
in `ncport.log`. There is no pop-up during play: the engine has no free on-screen text in play.

The menus: the title menu's empty row 7 (under Options) says **Extras** and opens menu 23 (the
second password screen), with nine rows of the port's own: **Film** (Left / Right choose among
the films seen; the intro always; Enter plays it), **Records** (menu 22, the first password
screen: play time, kills, levels, deaths, games, achievements) and **Achievements** (menu 14,
the pickup help: one at a time, Left / Right / Enter for the next, with its state and what it
asks). Rows 5-7 (since 2026-12-14) list the recreated content, as the brief asks of an in-game
extras screen: "Recreated Content :", "Manche Tube Level", "Crowley As Hero" (run "extras 6").
Menus 12 and 13 were not taken for a page of their own: `NC.EXE` 0x4340AE skips the selected
row's highlight on them. No game code tests these three menu numbers (checked in the decompiled program). The
film is played the way the title menu's countdown plays the intro: the menu's fade-out is
started (`game_pref` word 1 bit 0x2000000, counter 0x8F09CC = 30, as at 0x427489); when
`set_main_menu` returns (hooked at 0x444FD3, shared with `manche_tube`) the port sets
`game_pref+0x24` (1 intro, 3 ending, 4 game over), so `PSX_main` plays it and comes back to the
title.

Checked (CONFIRMED by runs "rec 1"-"rec 6"): the Extras row and the three pages (screen grabs);
the intro played from the gallery; a death and a (poked) level end counted, First Light noted;
**a real kill** (the zombie shot with the pistol in Chelsea) counted at once, First Blood
unlocked; play time at the real rate (10 s of play per 10.2 s of log time). Not yet seen in a
run: a real level end, a boss level end (menu 36), the ending film after a finished game, Hard
As Nails, the 500-kill and two-hour ones (all by the same code).



What the engine allows (CONFIRMED in code): a save holds only the state at the start of a level
(level, hero, lives, health, weapon level and chosen item, item counts, kinds had;
[formats/saves.md](formats/saves.md)); the world (creatures, doors, broken walls, items lying
about) is never written anywhere. Inside a level the engine's own rebirth already puts the hero
back at a recent safe place while lives remain (`GT_RebornHeroRepos`: a stack of the sectors
the hero stood in).

How:
* **Checkpoint.** At every level start (after `init_board_val`, not in demos, and only with a
  hero that has health, which leaves out the title screen's level) the port keeps that same
  state in memory (log "restart: checkpoint at the start of level N").
* **Restart Level.** The pause menu's empty row 7 says "Restart Level". It opens the game's
  "Quit Current Level ?" box (menu 2) with the title "Restart Level ?"; No goes back. Yes goes,
  like Quit Level, to menu 0x65, which unpauses and makes `set_menu_prim` return 1. The three
  calls of `set_menu_prim` in `game_main_loop` (0x4266FD, 0x4268A3, 0x4268CB) go through the
  DLL: for a restart it writes the checkpoint back (the health into 0x933514, the value a loaded
  save gives the next level), sets `game_pref+4` 0x200 ("a saved game was loaded") and
  `game_pref` 0x10000 (keep lives and stock), and returns 9. `PSX_main` moves on only for 3, 4,
  6 and 7 and leaves for 1, 2 and 5, so the same level loads again. A restart costs no life.
* **Quick save: not done.** Saving anywhere would need the whole world state, which the engine
  has no code for; restoring a memory image of the running game would mix the game's data with
  the PC layer's (windows, Direct3D, sound) in the same sections (HYPOTHESIS: too risky to try
  without a way to separate them). A quick save of the checkpoint (the level's start) into a
  seventh slot needs the load screen (menu 0x1C, six slots) extended: left open.

Checked (CONFIRMED by runs): "restart 1": Chelsea, an item count and the health changed by
poking, then Restart Level and Yes: the level loaded again with the health 4096 and the count
as at its start; "restart 3": Quit Level still leads to the main menu, the pause menu shows
"Restart Level" (screen grab). "restart 2": an Escape 4 s into the level was not answered (the
level's opening; the same in the original), so the run waited longer in 3.

### `subtitles`: movie subtitles (Phase 6 task 3)

Why ([formats/videos.md](formats/videos.md) "Unused or dead"): the PC's movie library can read
a subtitle file and draw its lines, but the game's only movie call (`BN_PlayMovie` 0x449ED0)
passes no file (`xor edx, edx` at 0x449F78).

How (CONFIRMED in code):
* `LS_PlayMovie` (0x45C840, fastcall: ecx the movie's path, edx the subtitle file) is called
  through the DLL. When the game folder has `SUBTITLE\<movie>.TXT` (`INT` the intro, `ACT` the
  Activision logo, `END` the ending, `GO` game over) and `[access] subtitles=1`, its name goes in
  edx and the engine's `ReadAndInitSBT` reads it.
* **The file** (read from `ReadAndInitSBT`): one line per subtitle,
  `MM:SS:FF MM:SS:FF {text}`, start and end; FF counts 30ths of a second (the movies run at 15
  pictures a second, so the engine keeps `(MM*60+SS)*15 + FF/2`). Example:
  `00:01:00 00:06:00 {A FIRST LINE}`.
* **Drawing.** The engine's own `ShowSBT` draws a line only on the picture where it starts, in
  the bottom rows of the 640 x 480 screen, and its letters come out white on yellow boxes (the
  font's background byte 0xE0 written as the 16-bit 0xFFE0). The PC player stretches each
  320 x 240 picture over the whole screen, so the next picture covers the line (run "sub 1":
  the file read, nothing seen; "sub 3": the line seen on one picture). The port's `ShowSBT`
  only notes the picture number, and the line whose time it is is drawn into the 320 x 240
  picture just before `LS_StretchBitMove` copies it to the screen (the call at 0x4774C1): the
  engine's font, white with a black outline, broken at spaces into up to three lines of 38
  letters, doubled with the picture.
* **No subtitle files come with the port.** The PC movies seem to hold music and sound
  effects only, no speech (HYPOTHESIS: a spectrogram of the intro's sound shows no speech
  pattern; not listened to). The feature is there for anyone who wants captions, e.g. for
  sound effects, written in their own words.

Checked: runs "sub 1"–"sub 5" with a test file of three lines for the intro (CONFIRMED): the
lines appear at their times, a long line breaks into three, and in run "sub 5" the line was on
all 240 frames of a 4-second stretch (run "sub 4", drawn on the screen afterwards, missed 28).
Run "sub 6" (no file): the intro as before. In every run the window could not be closed while a
movie played (B48, also without the file).

### `assist`: an assist mode (Phase 6 task 3)

`[game] assist` 1: the hero takes half the damage; 2: a quarter; on Easy and Hard alike, not in
the demos. It uses `japan_easy`'s hook on the nine calls of `GT_GetSubLiveVal` (now put in once
for either patch); with both on, the bigger cut counts. Port Options page 5, "Assist Mode".
Run "assist 1" (CONFIRMED): Chelsea with Half Damage, a zombie's hits took 160 instead of 321
and 80 instead of 160 (log "assist: the hero is hit"). Falls, traps and instant deaths are not
changed.

### `shake`: the earthquake shake (Phase 6 task 3, accessibility)

`[access] shake`: 100 (as released), 25 or 0 percent of the camera shake in an earthquake.
`BuildQuakeCam` (0x446970) adds `QuakeCam`'s offset to the camera; `QuakeCam` (0x4469D0) also
ends the quake when its time is over, so both calls (0x446995, 0x4469BC) still run it and only
the offset is scaled. CONFIRMED in code; no earthquake was reached in a run (HYPOTHESIS that it
looks right). Port Options page 5, "Screen Shake : Full / Low / Off".

### `gamepad`: XInput pads, the analog stick and vibration (Phase 6 task 2)

Why ([engine/controls.md](engine/controls.md) 4.5, 4.6): the game reads pads only through
DirectInput 5. An Xbox pad's two triggers are one Z axis there (R06), the game is told it has a
digital pad so the PS1's analog walk / run code never runs, and there is no vibration.

How (CONFIRMED in code):
* **Reading.** XInput is loaded at start (`xinput1_4`, then `1_3`, then `9_1_0`). Every frame,
  after the game's own `JOY_Refresh` (the `dpad` patch's copy, now shared), the pad's state is
  written into a DirectInput slot the game reads: X / Y from the left stick (round dead zone,
  `[input] dead_zone` percent) or the d-pad, Z in the middle (so the old trigger rule never
  fires), the POV, and 12 buttons in DirectInput's order for an Xbox pad with LT and RT as 11
  and 12. The slot is the pad's own DirectInput slot when Windows lists it there, else a
  stand-in device added after the game's pads (`NbJoysticks` + 1) that answers the game's calls
  with "nothing to do". Looking for a pad again happens about once a second, so a pad plugged in
  later is found.
* **Analog** (`analog=1`): `EMUL_SetPAD`'s call at 0x46B970 goes through the DLL, which marks
  port 1 as a DualShock (0x73) and writes the stick bytes (left X / Y, right X / Y), so
  `GetControllers`' analog branch (walk, run, right-stick item choice) runs.
* **Bindings.** `InitKeyboard` (0x401080) is rewritten in C: the keyboard actions and combos,
  then the joypad actions, both when `both_sets=1`; the directions from the keyboard and from
  joystick 1. `modern_layout=1` swaps the 1997 joypad defaults for the modern layout (only
  while the saved layout is still the 1997 default, so a player's own layout is kept).
* **Back and pause.** B and Y in menus, and Start when `start_pauses=1`, "hold Escape" in the
  keyboard state the game reads (`GetKeyboardState` import).
* **Vibration** (`vibration` percent; `pad.h`, the rules of PS1 Japan's DualShock code): per
  frame the strongest running effect drives the big motor at its strength and the small one
  on / off; effect 10 fades by 100/128. Events: health down by 32 or more → effect 10 (strength
  100 + drop/8); health 0 → 7 (3 s or until alive); the pistol's or GAT's count down → 11
  (8 frames); another item's count down → 6 (10 frames, small motor); the quake flag
  (0x92720C & 0x20) → 0 while set; entry hooks on `efx_add_explos` (0x418B90) → 8 and
  `add_obj_expl` (0x40DFA0) → 9. Off while paused or in a menu, in demos, or when the game is not
  the window in front.

Checked:
* `proxytest`: buttons, the POV, dead zone, the stick in DirectInput and PS1 units, the circle
  to square stretch, the default layouts and joy codes, and the vibration mixer (fade, timers,
  small motor, percent): 181 checks, 0 failed (CONFIRMED by test).
* Runs "pad 1"–"pad 12" with **`fakepad.dll`**, a scripted stand-in for XInput
  (`tools/port/fakepad.c`; `[input] xinput_dll` points the patch at it; it logs the motor
  speeds it is sent). CONFIRMED by these runs: the pad found and given a stand-in slot, the
  modern layout, X / A / Y fight, the right stick changes the item, Back opens the item board
  and the map, B leaves the map, half and full push walk and run, menus by d-pad / A / B / Y,
  a pistol shot, a vial throw and hits on the hero give the expected motor speeds, a hit fades
  out, death runs both motors, Start does not pause by default, the game quits normally.
* **Not checked:** a real pad (none on the test machine: XInput reports no pad); the
  explosion effects 8 / 9 (no explosion happened in the runs; the hooks are in place and the
  game ran normally through them); the quake effect; rebinding a button to a trigger from
  SetUp Controls (a run reached the menu but the script did not get into the list).

### `sound_names`: the crate, pulley and barrel sounds load (B20)

Why ([formats/sound-banks.md](formats/sound-banks.md)): the sound banks name `caisse` (bank
file MAP8), `poulie` (MAP8) and `tono` (MAP3, MAP5, MAP13), but the PC ships these recordings
only as `CAIS1_09.WAV`, `POUL1_09.WAV` and `TONO1_06.WAV`. A missing file loads nothing and
gives no error, so the three sounds are silent.

How (CONFIRMED in code; the bytes checked): `LoadSoundFile` (0x4524B0) makes each file's path
with `sprintf(buffer, "\WAV\%s", name)`, the call at 0x452580. That call goes to the DLL,
which swaps those three names (with or without `.WAV`, any case) for the PC's file names and
then formats as before. Each swap is logged ("sound_names: the bank's ... is loaded from ...").
No game file is copied or renamed.

Run "sound names 11" (2026-12-12): the level-select cheat `EVERYWHERE` was typed at the main
menu (`run_game.py --type`), and India Docks was started, which uses bank file MAP3. The log
shows `tono.WAV` loaded from `TONO1_06.WAV` (CONFIRMED by running). Hearing a barrel in play
was not attempted: it plays from an object's animation, through the same path as every other
loaded sound (HYPOTHESIS that it is now heard). `caisse` and `poulie` (MAP8, City) go through
the same code, but no run loaded them (CONFIRMED in code only). Runs 1–10 failed to reach the
level: a RETURN left over from skipping the intro picked Start Game, and a cheat typed in the
character menu then started Spitalfield. Pressing ESCAPE first fixed that.

### `key_names`: more keys can be chosen (B30)

Why ([engine/controls.md](engine/controls.md) 4.4): the key menus accept only keys that have a
row in the key-name table `tblKey` (0x4C0F10, 72 rows of key code and name). Its "RIGHT ALT" row
holds 0xA3, Right Ctrl's code, and there are no rows for F1–F12, the numpad's dot or the
punctuation keys.

How (CONFIRMED in code; the table's "RIGHT ALT" and last rows and the bytes at every place
checked): the DLL builds a copy with 96 rows: the 72, Right Alt set to 0xA5, then F1–F12, NUM
DOT, SEMICOLON, EQUALS, COMMA, DASH, PERIOD, SLASH, BACKQUOTE, LBRACKET, BACKSLASH, RBRACKET,
QUOTE (US layout names; capitals, digits and spaces only, which the menu font draws; 9
characters at most, the menus leave 16). The six instructions that hold the table's start or
end, in `DA_SearchCodeName` (0x4542A2, 0x4542B3, 0x45435A) and `DA_SearchNameCode` (0x45437E,
0x4543BD, 0x4545B9), point at the copy.

Run "key names 1" (2026-12-12, keys pressed in the game's key state through Options, SetUp
Controls, Control Configuration): F5 became Strike and Semicolon Kick, shown as "Strike : F5"
and "Kick : SEMICOLON" and saved as codes 0x74 and 0xBA (CONFIRMED by running; the game's
settings key restored from the export afterwards). Right Alt could not be tested this way: the
game takes the Shift, Ctrl and Alt keys (0xA0–0xA5) from DirectInput's view of the real keyboard
each frame (`LSI_UpdateKeyboard`), so only a real key press reaches them (CONFIRMED in code).

### `no_speed_key`: the debug key V is gone (B07)

Why ([engine/timing.md](engine/timing.md), "Two leftover debug keys"): while V is held, `DrawSync`
hands out one clock step per drawn frame instead of the real time's steps. With the port's
30-frame cap that is half speed.

How (CONFIRMED in code; `mov ecx, 0x56` at 0x451449 and the 6 bytes at 0x45144E checked): the key
test's call is replaced by `xor eax, eax`, so V never counts as held. Alt+X (quit), tested later in
`DrawSync`, is deliberate and stays.

Runs "V key 1" and "2" (2026-12-12; `run_game.py --steps` reads the game's step count; V pressed in
the game's key state 95 % of each second in Chelsea): without the patch the clock fell from 60 to
about 40 steps a second (B07 CONFIRMED by running); with it, 59.4–60.5 (CONFIRMED by running).

### `music_volume`: the Music Volume slider (B42)

Why ([engine/menus.md](engine/menus.md) 6): the PS1 and N64 menus have a Music Volume slider; the
PC has "Music : On / Off" and counts every volume below 0x20 as off. Its menu code still has the
generic slider (a row with flag 0x20 after the row that names it, moved by left / right in
`build_menu_action`, 0–0x80), with cases for the effects volume (0x20000) and the brightness
(0x80) but none for the music.

How (CONFIRMED in code; every byte checked first, the menu rows by their flags):
* **Menu data.** Pause options (menu 3, entries at 0x4BB818): row 0 becomes "Music Volume"
  (selectable, start here) and the spare row 1 its slider: PS1 Europe's own layout. Options
  (menu 25, 0x4BC8B8): Sound Volume and its slider move up into the spare row 1, rows 3–4 become
  "Music Volume" and its slider; Difficulty (row 5), which the code finds by its place, stays.
  The music flag 0x40 is taken off: the menu set-up writes the On / Off text into such a row.
* **Code.** The end of the menu set-up (its call of `init_menu_sel` at 0x4344F1) loads both
  sliders from `game_pref+8`; after each call of `build_menu_action` (0x434588, 0x43787F) a
  slider that moved sets `game_pref+8`, calls `BN_SetCDVolume` (the value the settings save as
  `Sound\CD`) and applies the volume (`set_cd_volume`, through `music_fades`).
* **Thresholds.** `BN_SetCDVolume` (0x449E61, 0x449E75, 0x449E7A) and `CdPlay` (0x452B06) count
  only 0 as off, instead of everything below 0x20.

Runs "music volume 1" to "3" (2026-12-12, keys pressed by `run_game.py`): in Options the music
slider moved down one step per press (127, 126, …), each step sent to the player; the value was
saved at the quit (`Sound\CD` 0x54) and read at the next start (the title faded up to 84/128,
`volume to 656`); in Chelsea's pause options the slider started there and moved up; saved again
(0x76). The menus look as intended in the captures (CONFIRMED by running). The saved value was
put back to 0x80 afterwards (the game's key compared identical to the export taken before).

### Runs "music resume 1" to "5" (2026-12-12)

`run_game.py --focus-away` (minimise; if Windows leaves the game in front, a 1x1 window of the
tool takes the focus, which was needed in runs 3–5), `--sound`, keys pressed to the title or into
Chelsea. dgVoodoo2, Direct3D, a window.
* "music resume 1" (title, focus away 15–25 s): track 6 paused at 0:11.500 and went on from
  0:11.500, with the loop timer set to the 185 s left (CONFIRMED in the log). The music faded in
  after the LOADING screen and faded out with the screen before the attract demo, as on PS1
  Europe; but it was silent during the 4.4 s of loading, which led to the restart above.
* "music resume 2" and "3": the restart: track 6 "played 5.0 s unheard (the load): it starts again
  now", track 5 (attract demo) 4.5 s, track 2 (Chelsea) 4.7 s. The focus did not leave the
  minimised game in these two (no pause sent), hence the tool's focus window.
* "music resume 4" (Chelsea, focus away 40–52 s): paused at 0:24.060, went on from 0:24.060
  (CONFIRMED in the log); in the sound recording track 2 is heard from 17.93 s (song 0:01–0:25)
  and then as from 28.44 s (song 0:21–0:45), that is 0:24.06 on at 52.50 s, the moment of the
  resume (CONFIRMED by `soundcheck.py`). `focus_restore` handled the refusals in 3D too.
* "music resume 5" (control, `music_resume=0`): paused at 0:22.700, then "play from track 02 at
  0:00.000": the song started over (B43 CONFIRMED by running).
Not seen: a stinger paused (B44: the fix CONFIRMED in code only), the pause menu (it calls the
same routines).

### Runs "registry bounds 1" and "2": B41 on purpose (2026-12-12)

With a 300-byte `HAL\Animations` value planted in the game's key (exported first, removed
afterwards, the key compared identical to the export):
* "registry bounds 1" (`registry_bounds=0`): the game stopped at once with "Exception
  (C0000005) at address $41414141", the planted bytes taken as the return address
  (CONFIRMED: the overflow is real and can crash the game).
* "registry bounds 2" (on): the value was refused and logged, the other settings read normally,
  and the game ran on (CONFIRMED).

### Runs "focus 1" to "focus 7": B40 on purpose (2026-12-12)

`run_game.py --focus-away AT BACK` minimises the game's window at AT seconds and restores it
(and asks Windows to put it in front) at BACK; `--sample-stack` names where the game's thread
is while its window does not answer. dgVoodoo2, Direct3D, a window.
* "focus 1"–"focus 4" (first fix only, minimised during the intro film): no fatal error, three
  surfaces left for later each time, but the window stopped answering ("not responding" from
  5 s after the minimise) and the tool, which read the window's title with a call that waits
  for the window, stopped with it (now `InternalGetWindowText`; a restore through `ShowWindow`
  also waits for the window).
* "focus 5" (sampled): the thread spun in `LSYS_FillRect` ↔ `LSI_RestoreSurface` under
  `repaint` ← `LSI_PaintEvent` ← `WindowProc` (above).
* "focus 6" (both parts, minimised 20–35 s during the intro film): no error, the window kept
  answering, came back in front, and the film went on from where it stood (CONFIRMED by the
  capture). The run then ended by force: the film ignored the close request (finding 7, known).
* "focus 7" (minimised 55–70 s during attract demo 1, in 3D): no refusal this time, the demo
  went on after the restore, and the game quit normally when asked at 110 s (CONFIRMED).
Not tested: Windows' own DirectDraw full screen (run 3, when the user says so), where the
refusal may be `DDERR_WRONGMODE` as in 1997 (handled by the game itself).

### Settings: `ncport.ini`

Next to the DLL (so in the game folder). 1 = on, 0 = off; a missing line keeps its default.

| Section, key | Default | Meaning |
|---|---|---|
| `[log] enabled` | 1 | write `ncport.log` at all |
| `[log] calls` | 1 | the first call of each WINMM function, and at the end how often each was called |
| `[log] mci` | 1 | every CD-music command (`mciSendStringA`) with its answer or error text |
| `[log] joy` | 1 | each joypad's description once, and each change in what reading a joypad returns |
| `[patches] registry_log` | 1 | the patch of that name (section 3, "The patches") |
| `[patches] no_cd` | 1 | likewise |
| `[patches] settings_per_user` | 1 | likewise |
| `[patches] saves_per_user` | 1 | likewise |
| `[patches] game_clock` | 1 | likewise |
| `[patches] frame_cap` | 1 | likewise |
| `[patches] video_modes` | 1 | likewise |
| `[patches] direct3d_default` | 1 | likewise |
| `[patches] attract_demos` | 1 | likewise (needs `DEMO\MAPnn.DEM`) |
| `[patches] focus_restore` | 1 | likewise |
| `[patches] registry_bounds` | 1 | likewise |
| `[patches] music_resume` | 1 | likewise |
| `[patches] music_fades` | 1 | likewise |
| `[patches] music_volume` | 1 | likewise (heard only with `music_fades`) |
| `[patches] no_speed_key` | 1 | likewise |
| `[patches] key_names` | 1 | likewise |
| `[patches] sound_names` | 1 | likewise |
| `[patches] dpad` | 1 | likewise |
| `[patches] gamepad` | 1 | likewise (XInput pads, `[input]`) |
| `[patches] item_count` | 1 | likewise |
| `[patches] map_lines` | 1 | likewise |
| `[patches] boss_cut` | 1 | likewise |
| `[patches] hit_counter` | 0 | 1 turns the fix on |
| `[patches] combo_29` | 0 | 1 turns the fix on |
| `[patches] camera_speed` | 1 | the camera's speed limit as on the PS1 |
| `[patches] adrenaline` | 1 | makes `[game] adrenaline` work |
| `[patches] port_menu` | 1 | the Port Options screen; 0 = no screen (the settings it shows are then edited here) |
| `[game] adrenaline` | 1 | 0: no second bar and no health drain (the N64's "Adrenaline : Off") |
| `[patches] fight_view` | 1 | makes `[game] fight_view` work |
| `[game] fight_view` | 0 | the draw distance in fights: 0 1,750 (PC, PS1), 1 3,050 (N64) |
| `[patches] japan_easy` | 1 | makes `[game] japan_easy` work |
| `[game] screenshots` | 1 | Alt + S saves `SHOTnnn.TGA` in the game folder (0: off in Direct3D, as released; 2: test value) |
| `[game] level_kit` | 1 | 0: a game started on a later level gets the pistol alone, as released |
| `[game] atr_item` | 0 | 1: about half the REP pick-ups give the cut ATR item; 2: every pick-up does (a test value) |
| `[game] scares` | 0 | 1: the port's new scare events (new content, SCARES.md) |
| `[game] parry` | 0 | 1: the port's Parry & Dodge mode (new content, PROGRESSION.md) |
| `[game] manche_tube` | 0 | 2: test aid, the recreated Manche Tube is armed for the first new game (the player's way is the Port Options row; MANCHE_TUBE.md) |
| `[game] manche_hero` | 0 | 1: test aid for the extra-character PROTOTYPE (not playable yet, EXTRA_CHARACTERS.md): the Manche Tube loads as map 23, built by `manche_tube.py --hero NAME` |
| `[game] progression` | 0 | 1: the port's reworked weapon progression (new content, PROGRESSION.md) |
| `[game] top_down` | 0 | 1: the unused top-down camera (no item icon on the HUD while on) |
| `[game] gat_gun` | 0 | 1: the GAT gun fires with the pistol's rules (B03; the port's completion) |
| `[game] mode` | 0 | 0 Custom (each `[patches]` line), 1 Classic (only what the 1997 program needs to run), 2 Enhanced (every patch but the two fight fixes); from the next start |
| `[game] japan_easy` | 0 | 1: PS1 Japan's difficulty rules (on Easy half damage to the hero, half the blocks, slower knives and fireballs, no boss helpers; on Hard the item lock below weapon level 2) |
| `[patches] japan_walls` | 1 | PS1 Japan's 14 invisible walls (B21) |
| `[patches] japan_upgrades` | 1 | makes `[game] japan_upgrades` work |
| `[game] japan_upgrades` | 0 | 1: PS1 Japan's weapon-upgrade rewards (5 more of every item per upgrade, a spare life at level 3) |
| `[patches] black_blood` | 1 | makes `[game] blood` work |
| `[game] blood` | 0 | 1: PS1 Germany's black blood |
| `[patches] combo_hints` | 1 | makes `[game] combo_hints` work |
| `[game] combo_hints` | 0 | the combo hint: 0 on Easy only (the PC's rule), 1 on either difficulty, 2 never |
| `[patches] attract_demos_trace` | 0 | 1 = log every demo frame (as `tools/capture/ps1_trace.py` logs PS1 Europe) and save the data section at each demo start |
| `[video] crash_fallback` | 0 | 1: after a run that did not end normally, start one resolution lower, never wrapping to the largest |
| `[video] widescreen` | 1 | 0: Direct3D offers only the game's 4:3 modes (the `widescreen` patch does nothing else) |
| `[patches] assist`, `shake`, `subtitles` | 1 | make the settings below work |
| `[patches] restart` | 1 | Restart Level in the pause menu |
| `[limits] heap_mb` | 64 | the memory pool in MB (0: the game's own 4,000,000 bytes; at most 512) |
| `[patches] records` | 1 | records, achievements, Extras (`records.ini` in the saves folder) |
| `[game] assist` | 0 | 1: the hero takes half the damage, 2: a quarter (any difficulty, not in demos) |
| `[access] shake` | 100 | the earthquake camera shake in percent (25 low, 0 off) |
| `[access] subtitles` | 1 | movies show `SUBTITLE\<movie>.TXT` when it exists; 0 never |
| `[input] gamepad` | 1 | 0: no XInput (pads through DirectInput only, as in 1997) |
| `[input] analog` | 1 | the left stick as the PS1's analog stick (walk / run); 0: four on/off directions |
| `[input] both_sets` | 1 | keyboard and pad bindings both active; 0: only the control type chosen in the menu |
| `[input] modern_layout` | 1 | the modern joypad layout while the saved one is still the 1997 default |
| `[input] dead_zone` | 24 | the sticks' dead zone, percent of their travel |
| `[input] vibration` | 100 | vibration strength in percent; 0 off |
| `[input] start_pauses` | 0 | 1: the pad's Start opens the pause menu (B29) |
| `[input] trace` | 0 | 1: log the PS1 pad bytes when they change (test aid) |
| `[input] xinput_dll` | (empty) | test aid: load XInput from this file (`port/build/fakepad.dll`) |
| `[timing] fps` | 30 | the frame cap: 30 as the US and Japanese PlayStation, 25 as the European; 10–240 |
| `[saves] folder` | (empty) | the saves folder: empty = `Saved Games\Nightmare Creatures`; a full path, or relative to the game folder; `%VARIABLES%` expanded |
| `[music] enabled` | 1 | answer the CD-audio commands from the music files (when a usable `track02.wav` is there) |
| `[music] folder` | `MUSIC` | the folder of `track02.wav` …: relative to the game folder, or a full path |
| `[music] volume` | 100 | the music's volume, 0–100 % |

### The log: `ncport.log`

Next to the DLL, replaced at every start (`run_game.py` keeps a copy of each run's log beside its
capture). Each line starts with the seconds since the DLL started. Every line is written to the
file at once, so a program that is ended by force loses nothing. A safety limit stops the log at
20,000 lines. In order, the lines are:
* the DLL's version, the host program, its command line and working folder, the settings file;
* the host check, then each patch with one line per hook or code change;
* `loaded the system's ...winmm.dll` and `first call: <function>` as the game goes;
* `music: on: ...` or `music: off: ...` (the `[music]` setting), right after the settings file;
* `mciSendStringA "<command>": ok, answer "..."`, or the error number and its text; the suffix
  `[music files]` marks a command the DLL answered itself;
* `music: ...` lines from `music.c`: the tracks found when the device opens (`tracks 2 to 25 from
  ... (24 files, 44100 Hz, 16-bit, stereo, 46:51 in all)`), any file left out and why, then each
  `play from track 02 at 0:00.000 to track 02 at 6:31.733`, `paused at`, `resumed at`,
  `stopped at`, `the play has ended (...)`, and `closed`;
* `joyGetPosEx(joypad n): ...` and `joyGetDevCapsA(joypad n): ...`;
* `registry: open|create|read|write|list|delete|flush|close <key> [<value>]: <result>`. Keys are
  named as the game names them (`HKLM\SOFTWARE\...`); where Windows really keeps them is in
  [PC_RUNS.md](PC_RUNS.md), section 2. `(size only)` marks a read that only asks how big a value
  is;
* `no_cd: ...` when the game reaches its CD search: its install folder, the film path set, and
  where the films come from;
* at a normal end: how often each WINMM function was called, then `end: the program is ending`.
  A program ended by force writes no counts.

## 4. The test outside the game (CONFIRMED by running, 2026-12-06)

`port/build.py test` runs `proxytest.exe`. It loads the system's `winmm.dll` and our proxy side by
side and makes 90 checks (26 before the music). All passed:
* the proxy is a module of its own, not the system's DLL loaded twice;
* **every export is there**: 192 names and 193 ordinals, the same function by name and by ordinal,
  each inside the proxy (so a call goes through our stub); and nothing more;
* **the same answers** through both DLLs: the clock (`timeGetTime`); the seven device counts (16
  joypad slots, 1 wave out, 1 wave in, 1 MIDI out, 0 MIDI in, 0 aux, 2 mixers on this PC);
  `joyGetDevCapsA` and `joyGetPosEx` (error 165, `JOYERR_PARMS`: no pad is plugged in);
  `sysinfo cdaudio quantity` (answer "1"); a command with an unknown device on purpose (error 263,
  with the same text through `mciGetErrorStringA`);
* **the music from files** (`[music]`; 64 checks). The test writes three quiet test tones next to
  the DLL, `MUSIC\track02.wav` (1.0 s, 440 Hz), `track03.wav` (0.6 s, 660 Hz) and `track05.wav`
  (no `track04.wav`, so it must be left out), sends the commands through the proxy and deletes the
  files again. Checked:
  - the disc: three tracks; track 1 "other", from 2,000 ms, 1,105,613 ms long; track 2 from
    1,107,613 ms, 1,000 ms long; track 3 from 1,108,613 ms, 600 ms long; track 4 out of range;
  - **a play as `NC.EXE` sends it** (`play cdaudio from 1107613 to 1108613 `, with its space):
    "playing"; after 0.3 s the position was 288 ms into track 2; paused, it stayed put for 0.3 s;
    resumed, it moved on; it ended by itself after **1,032 ms of playing** for the 1,000 ms track
    (the rest is Windows' sound output starting up), at the end point;
  - a play from track 2 at 0.5 s into track 3 at 0.3 s, with `notify`: "successful" after 812 ms;
  - "aborted" when stopped, "aborted" for a play that a new one replaces (the new one
    "successful" after 641 ms for 600 ms), "superseded" when a `status ... notify` comes during
    a play, and then nothing when that play is stopped;
  - **the game's loop**, timed: the three commands `LSYS_PlayCD` sends (`status ... length`,
    `status ... position`, `play`), first from silence, then three times when the track's
    length has passed, while its last moments still sound. They take 1.1 ms at the first play
    and at most 1.6 ms at a loop (the check allows 50 ms). The game waits for them, so this is how
    long its picture stands still;
  - `play ... wait` returned after 297 ms for 300 ms; `seek`, then `play` with no `from` played
    on from there to the end of the disc (328 ms for 300 ms);
  - the errors: out of range (in the data track, at the end, `to` before `from`), not a number,
    an unknown word, an unknown command, an answer too long for the caller's buffer;
  - after `close`, Windows answers `status cdaudio mode` as it does without the proxy (error 266
    here: no CD drive); a second open with an alias works;
  - the log has the music lines (the tracks found, `track05.wav` left out, the plays, pause,
    resume, the ends, stop, close);
* the proxy unloads, and its log names the host, says "no patches" (the test program is not
  `NC.EXE`), lists the call counts and ends with the unload.

**The recording confirms the sound** (2026-12-06): `port/build/loopback.exe`
(`tools/capture/loopback.c`, [TOOLS.md](TOOLS.md)) recorded the PC's output while the test ran.
It holds the tones in the test's order: 440 Hz while track 2 plays, a gap for the pause, 440 Hz
running into 660 Hz where a play crosses from track 2 into track 3, and so on, at the test
files' level (peak −23.8 dB for tones written at −24 dB).

**`peruser.c`, checked directly** (2026-12-11; 132 checks in all, none failed). The test program
compiles `peruser.c` in, because the hooks themselves act only in `NC.EXE`. It uses test keys under
`HKCU\Software\NCPortTest` and test folders in `%TEMP%`, removed afterwards, and never touches the
real settings or saves.
* **Settings:**
  - the game's key and its folders are moved, in any case;
  - other keys, `HKCU`, a longer name (`Nightmare Creatures II`) and the company key alone are not;
  - the one-time copy takes two places in order (the later wins) and skips a missing one;
  - the binary values come out as `REG_BINARY` with exactly the bytes written (72 and 1), while
    the old `REG_MULTI_SZ` value reads back a byte longer through Windows' conversion (B45);
  - an existing key gets nothing, and with no old settings no key is made.
* **Saves:**
  - `NIGHTMARE.<digits>` in the game folder is moved, in any case, with `\.\` in the path or as
    the game writes it (upper case);
  - not moved: `NIGHTMARE.TXT`, `NIGHTMARE.` alone, level files, `NIGHTMARE.0` below or outside
    the game folder, or relative to another working folder;
  - the saves folder is made two levels deep, with a name outside every ANSI code page (`✓`);
  - the old saves are copied from the game folder and from UAC's copy (that one wins), with
    `%LOCALAPPDATA%` pointed at a test folder for this;
  - a save written through the moved path lands in the saves folder and is deleted there;
  - at the next start, nothing is copied again;
  - `folder=SAVES` lands in the game folder's `SAVES`;
  - the default folder is looked up (here `I:\Saved Games\Nightmare Creatures`: this PC's Saved
    Games is on drive I:), not made.

**`timing.c`, checked directly** (2026-12-11; 142 checks in all, none failed in the last runs):
* the clock starts at the value given and counts 959.4–960 units in a second measured with
  the performance counter (the second itself is a `Sleep(1000)`, measured on both sides);
* 30 frames a second: 300 frames take 10,000 ms within 0.3 ms. A few frames wake late when
  Windows runs something else: 0 to 6 of 300 more than 2 ms off over many runs, the widest
  18 ms, each followed by a shorter frame (allowed: 15). Waking the timer 0.6 ms early instead
  of 2 ms gave 0 to 12;
* a 45 ms frame keeps the rhythm (the next ends at 66.7 ms); a 90 ms frame restarts it;
* `VSync(0)`, and `VSync(2)` with no cap, return at once; 25 frames a second gives 40 ms
  frames.

## 5. In the game (CONFIRMED by running, 2026-12-06)

### Proxy runs 1 and 2: the DLL with `registry_log` only

Runs `win_iso_proxy_01` and `_02`: the test install with dgVoodoo2 in a window, the per-user key
with `HAL\EnableHAL` = 1, started through Explorer, **no CD** (the image was not mounted). Their
logs are kept as `reference/captures/win_iso/win_iso_proxy_0n.ncport.log`; run log in
[PC_RUNS.md](PC_RUNS.md), section 4.

1. **Windows loads our `WINMM.dll` from the game folder**, and the game runs with it. No
   installer, setting or compatibility option is needed.
2. **The host check recognises `NC.EXE` 1.0** (time stamp, size and code CRC32 agree).
3. **The import table is already filled when our DLL starts.** All eight registry slots held
   exactly the address `GetProcAddress` gives, so hooks set in the DLL's start-up code stay in
   place, and the hooked calls were logged. Seen on Windows 10 22H2 (build 19045). HYPOTHESIS:
   Windows 11 and Wine do the same (Windows' loader fills a program's imports before it starts
   the DLLs); Wine is checked in step 7.
4. **The WinMM calls at start**, in this order (they match `LSI_Startup` in the code;
   [engine/pc-system.md](engine/pc-system.md), "Start-up order"):
   - `open cdaudio wait` → error 266 ("Unknown problem while loading the specified device
     driver"): this PC has no CD drive at all, so the game marks its CD music as off;
   - `joyGetPosEx` for joypads 0 to 4 → error 165 each (no pad). Only a pad that answers would
     get `joyConfigChanged` and `joyGetDevCapsA`, which is why neither was called.
5. **The registry calls at start**, about 0.5 s later:
   - `HAL`: `Animations` (missing), `EnableHAL` = 1, `ZBuffer` (missing);
   - `VideoMode`: `Mode` (missing), and nothing more. As the code says, the settings read stops
     there when `Mode` is missing.

   The calls follow LibSys's registry helpers exactly (CONFIRMED in code, `LoadDirect3DSetup`
   0x449370):
   - `LSYS_RegOpen` (0x456D60) opens the game's key; it would create it if it were missing;
   - `LSYS_RegOpenFolder` (0x456E40) flushes and closes that key, then opens the folder by its
     full path with `RegCreateKeyA`, which creates it if missing (the log's "create");
   - `LSYS_RegGetValue` (0x4570E0) reads each value twice: first its size, then its contents,
     even when the size read has already failed. It reads the contents with the size the first
     call stored, not with the size of the game's buffer: **B41**, a latent overflow
     ([BUG_LIST.md](BUG_LIST.md));
   - `LSYS_RegCloseFolder` (0x456F40) flushes and closes the folder, then opens the game's key
     again (`RegCreateKeyA`);
   - `LSYS_RegClose` (0x456DF0) flushes and closes it.

   No value was written: the game writes its settings only when it quits normally.
6. **Then the CD check stops the game** with "Please insert CD-ROM and try again." (`LS_Error`
   in `BN_Main`); after the box it quits by itself, exit code −1. The proxy logged the call
   counts at that exit: `joyGetPosEx` 5 times, `mciSendStringA` once, nothing else went through
   it. (So DirectInput's `mmio` functions were either not called, or not bound to our DLL:
   section 6.)

This is the stop the code predicts without a CD. A run with neither the proxy nor the CD was not
made. The recorder caught no picture in these two runs: by the time it started, the window was
minimised behind the error box. Only the logs were kept.

### Run "no CD 1": the `no_cd` patch

Run `win_iso_nocd_01`: as the proxy runs (still **no CD drive at all**), with `no_cd` switched on
and the four films copied into `port/game/CRH` (`test_install.py films`). Capture 215.0 s, log
`win_iso_nocd_01.ncport.log`; run log in [PC_RUNS.md](PC_RUNS.md), section 4.

1. **The patch was applied** at start: "the game folder has the levels and 4 of 4 films", then
   "00401480: 5 bytes replaced by a jump to 726D2C30" (an address inside our DLL).
2. The start then went as in the proxy runs: the CD-music open (error 266), joypads 0–4, the
   registry reads of `HAL` and `VideoMode`.
3. **At 0.609 s the game reached the jump**, and the trampoline logged: install folder
   `HDISK2:>NIGHTMARE CREATURES FIXED>PORT>GAME`, films from
   `HDISK2:>NIGHTMARE CREATURES FIXED>PORT>GAME>crh>`, "from the game folder". No "Please insert
   CD-ROM" box.
4. **The game ran as in run 2 with the CD image**: the Activision logo film, the intro, the title
   picture with its loading box (5.0 s, as from the image), the title menu (1.6 s; B26), the
   intro again. Every border between scenes lies within 0.1 s of run 2's
   (`docs/captures/win_iso_nocd_01.tsv` against `win_iso_handsoff_03.tsv`); the side-by-side
   viewer shows the same frame in both at the same moment of each scene.
5. At 200 s, during the intro, the close request was ignored, as in every run during a film
   ([PC_RUNS.md](PC_RUNS.md), finding 7); the game was ended by force at 215.8 s, so the log has
   no call counts.

Not tried yet: the fallback to a CD when the game folder has no films, and an install path of
more than 240 characters (section 6).

### Runs "music 1" to "music 4": the CD music from files

Runs `win_iso_music_01` to `_04`: as run "no CD 1", with the 24 music files in `port/game/MUSIC`
(`test_install.py music`) and `[music]` on. The PC's sound was recorded with the picture
(`run_game.py --sound`), and keys were pressed in the game's own key state (`--press`). Details,
times and the recordings' checks are in [engine/cd-music.md](engine/cd-music.md), section 6; the
run log is in [PC_RUNS.md](PC_RUNS.md), section 4.

1. **The game's music works without a CD.** At 0.1 s the DLL found the 24 files and answered
   `open cdaudio wait` with "1". The game then sent the same commands as to a CD drive. Every
   command was answered from the files (the log's `[music files]`), and none failed.
2. **The title plays track 6** (`GOTHIK5`), and the first level (Chelsea) plays **track 2**
   (`GOTHIK1`), as the code says. The recordings hold those files where the log puts the play
   commands. Over the 2:18 of level music in run 2, every piece of the file sits in place to within
   0.1 ms: the right speed and no break.
3. **The game's stops are followed at once**: a film start (three times in run 1) and the quit
   (run 2) each sent `stop cdaudio`, and the music stopped.
4. **The quit in a level is normal** (exit code 0). The game sends `stop`, not `close`, and ends
   with the device still open, as its code says (cd-music.md, section 1). The DLL's music thread
   ends with the program, and nothing is left behind.

5. **The loop works** (runs "music 3" and "music 4": the title menu kept up for 4 minutes by
   pressing UP). When the track's length had passed, the game's own timer sent the play again. In
   the recordings the new play starts 20 ms and 13 ms after the old one's end.
6. **A loop holds the game up for about 12 ms** (run "music 4", timed). The game waits for the
   loop's commands: 10.1 ms go to stopping the old play's last buffers (`waveOutReset`), 2.2 ms
   to reading the track's start. In run "music 3", where the game ran without the focus, the same
   command took 156 ms (section 6).

Not seen yet: pause and resume in the game, a switch to another window, a stinger, a boss theme.

### Runs "settings 1" to "settings 4": the settings in `HKCU` (2026-12-11)

Runs `win_iso_settings_01` to `_04`: as the music runs, with `settings_per_user` and
`saves_per_user` on (their defaults; the game folder's `ncport.ini` has no lines for them), and
**started from our working session**, where UAC's virtualisation is off. Before run 1 no
`HKCU\Software\Activision` key existed; UAC's per-user copy held the settings of the earlier runs.

1. **The game runs where it could not before.** Run 1 of [PC_RUNS.md](PC_RUNS.md) (the same start,
   no patch) stopped at its first settings read after 1.9 s. Run "settings 1" played the title,
   its film and menus for 125 s and quit normally when asked (exit code 0).
2. **Every call for the game's key went to `HKCU`**: 17 opens and creates in run 1, none to
   `HKLM`.
3. **The one-time copy** at the first call (0.66–1.4 s): the machine key, none; UAC's per-user copy
   (64-bit Windows), all 9 values. Later runs found the key and copied nothing.
4. **B45 found and fixed.** In run 1 (exact copy, still `REG_MULTI_SZ`):
   - `Sound\CD` and `Sound\Effect` read back as 2 bytes, so the game dropped the saved volumes;
     `Gamma`, stored alike, read back as 1 byte;
   - with UAC's copy (the music runs) all three had read back as 1 byte.

   With the `REG_BINARY` storage (run 2 on; the key from run 1 removed first, so the copy ran
   again), every binary value read back at exactly the size the game wants: 1, 1, 1, 4, 72, 72.
5. **The game's writes at a normal quit** (run 4, the title menu kept up by pressing UP, closed
   at 150 s, exit code 0): all nine values went to `HKCU`, the six binary ones stored as
   `REG_BINARY`.
6. Runs 2 and 3 ended by force: the close request came during a film, which the game ignores
   (finding 7 of PC_RUNS.md). Nothing was written at their end.

**Found on the way: the stored mode drifts** (CONFIRMED by running; cause HYPOTHESIS: R04's mode
list).
* At every start `LoadConfiguration` writes `Mode` once. It wrote `512x384` after reading
  `640x480`, as in the earlier runs without the patch (`music 4`). A normal quit writes the
  playing mode back (`640x480`).
* After a run ended by force, `512x384` stayed. The next start then wrote `1024x768`, and its quit
  `320x240`.
* `Mode` was set back to `640x480` by hand. Looked into with the mode list (R04).

The saves part of these runs: the game was never asked for a save file (no load or save menu was
opened); see the runs "saves".

### Runs "demos 1" to "demos 3": the attract demos (2026-12-11)

Return pressed until the title music, then hands off (CONFIRMED by running):
1. **Run 1** (the first version): after the menu's 24.7 s the briefing of Highgate Cemetery and
   demo 1 (map 4, Nadia, with "Press Any Key" and track 5), but no recording reached the game
   (the level-index mix-up above): she stood still until an enemy killed her.
2. **Run 2**: "map 4 (level index 5) plays PS1 Europe's recording". Demo 1 lasts 64.8 s on the
   PC (2,059 recorded frames at 30 a second is 68.6 s; PS1 Europe 87.3 s, at most 25 frames a
   second), ends by itself, and the title and menu follow; after the next 24.7 s demo 2 (map 10).
   Frames at the same share of the demo in both captures show the same course of play: the
   fight with the winged demon at 5 %, the skull pickup by 35 %, the snowflake and the red gem
   by 65 %, a stone corridor at the end. So the PS1 recording replays on the PC's level data in
   step (exact frame-by-frame agreement: HYPOTHESIS, not measured). The PC's camera sits closer
   behind the hero than the PS1's (noted; not examined).
3. **Run 3** (11 min, hands off): the whole cycle as on PS1 Europe: maps 4, 10, 12, 2, 11, 7, each
   with its recording, then "six demos played: the intro" at 547 s, and a normal quit. But two
   demos **drift out of step**:

   | Demo | Map | Recorded frames (at 30 a second) | PC | PS1 Germany (same recordings) |
   |---|---|---|---|---|
   | 1 | 4 | 2,059 (68.6 s) | 64.8 s | 87.4 s |
   | 2 | 10 | 1,843 (61.4 s) | 60.6 s | 74.0 s |
   | 3 | 12 | 1,549 (51.6 s) | **18.0 s: Nadia dies** | 60.8 s |
   | 4 | 2 | 1,225 (40.8 s) | **13.2 s: Ignatius dies** | 45.7 s |
   | 5 | 11 | 1,559 (52.0 s) | 50.9 s | 61.6 s |
   | 6 | 7 | 2,578 (85.9 s) | 80.9 s | 97.8 s |

   In demos 3 and 4 the recorded moves stop fitting what the enemies do, the hero takes hits
   and dies, and the demo ends early. So the replay is **not exact** on the PC. Not the cause
   (CONFIRMED in code): the random numbers, `Myrand` steps through a fixed 64-entry table whose
   counter is reset when a level starts. Candidates (HYPOTHESIS): the 60–150 unexamined words
   per PC level file that differ from Europe's; code that measures real time during a demo
   (`GetMyCurrentTime` with its first argument set replaces the recorded step); random calls
   whose number per frame differs on the PC. Next step: find which.

### Runs "demos 4" to "demos 9" and traces: keeping the replay in step (2026-12-12)

Each a full cycle, hands off (CONFIRMED by running); demo lengths in seconds (a demo played to
its end lasts its recorded frames ÷ 30: 68.6, 61.4, 51.6, 40.8, 52.0, 85.9):

| Run | Change | Demo 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| demos 3 | none (above) | 64.8 | 60.6 | 18.0 | 13.2 | 50.9 | 80.9 |
| demos 4 | Europe's attack reaches | 59.6 | 60.7 | 27.1 | 26.2 | 46.5 | 81.0 |
| demos 5 | + Europe's clock rate | 32.6 | 60.6 | 49.6 | 34.6 | 24.1 | 81.0 |
| demos 6 | the same again | **18.0** | 60.6 | 49.6 | 34.5 | 24.1 | 81.1 |
| demos 8 | + camera on the replay's time | 45.7 | 60.6 | 49.6 | 13.0 | 24.2 | 72.3 |
| demos 9 | + camera at the PS1's step (17 ms) | 21.9 | 60.7 | 49.6 | 13.0 | 24.1 | 58.3 |

* Runs 5 and 6 (the same build) differed in demo 1: the replay was not repeatable. Traces
  (`attract_demos_trace`) of two runs agreed up to game frame 240 and then differed only in the
  random counter (+4 draws) with the hero in the same place; the camera's real-time clock was
  the cause (above). A comparison of the whole `.data` section at the start of demo 2 found
  no game state carried over differently (only the sound loader's and the film player's).
* After the fix two traced runs were identical through demo 1 and into demo 2 (213 lines).
* Run 5 ended at 520 s with "Cannot restore primary (DDERR_NOEXCLUSIVEMODE)" on the title menu,
  a second after the music paused: the focus was lost (bug B40), not the demos.
* Because a small difference changes a whole fight, single runs say little about whether
  a change helps; the table shows outcomes, not a trend. Changes 1–3 are kept because each
  makes the PC compute what Europe's program computes.

### PS1 trace and runs "trace t", "trace u": the recording's first entry (2026-12-12)

* `tools/capture/ps1_trace.py` (new) ran PS1 Europe hands-off in DuckStation with its GDB
  server and logged every frame of all six demos (1,985 / 1,864 / 1,526 / 1,183 / 1,570 /
  2,473 frames: on the PS1 each plays to its end). The settings file was restored afterwards.
* Run "trace t" (the PC at the same time) ended at 75 s with "Cannot restore primary": starting
  DuckStation took the focus from the game (bug B40). Its 691 frames of demo 1 were enough to
  see the clock one entry out of step (finding 4 above).
* Run "trace u" (alone, with the fix): the clocks agree at every frame of every demo. Frames
  played on the PC (the PS1 has 3 more at the start of each demo, before the recording moves):
  1,982 / 1,861 / 1,523 (demos 1–3 to their end) / 512 / 765 / 2,369. Ended by force at 615 s
  (the close request came during a film, as expected). First differences, by
  `trace_compare.py`: the random counter at frames 96, 123, 171, 208, 18, 283; the hero at
  frames 928, 123, 172, 213, 127, 296.

### Runs "D3D 1" to "D3D 3": Direct3D by default (2026-12-11)

25 s each, ended by force in the intro; the mode lists logged by `video_modes` show which
renderers the game set up (CONFIRMED by running):

| Run | `HAL\EnableHAL` | `direct3d_default` | Direct3D's modes |
|---|---|---|---|
| 1 | missing | on | 5 (320x240 … 1024x768): Direct3D offered |
| 2 | missing | off | **0**: software only, the original's behaviour |
| 3 | 0 | on | 0: the stored choice of software is kept |

`EnableHAL` was set back to 1 afterwards (as `test_install.py registry hal on` had it).

### Runs "modes 1" to "modes 6": the mode list and the saved resolution (2026-12-11)

1. **What the game is offered under dgVoodoo2** (every run): DirectDraw reports **258 MB**
   (dgVoodoo2's `VRAM = 256`), and Direct3D and the software renderer each list **5 modes:
   320x240, 512x384, 640x480, 800x600, 1024x768**.
2. **The saved resolution stays** (runs 1 and 4, ended by force during the intro): 640x480
   and 800x600 stored before and after; the original would have stepped down.
3. **The resolution option works** (run 3): Display Options → Resolution → RIGHT switched the
   window from 640x480 to 800x600 at once, and the normal quit stored `800x600`; run 4 started
   at 800x600. So R04's "stays at 640 × 480" does not happen under dgVoodoo2 (HYPOTHESIS: the
   players' systems hit the memory bug or a short mode list).
4. **2 GB of video memory** (dgVoodoo2's `VRAM = 2GB` for runs 5 and 6, set back afterwards):
   * patch off (run 5): the saved 800x600 was ignored (`LoadConfiguration` gave up before
     storing anything) and the game opened at **1024x768**: R04 seen (CONFIRMED by running).
     Which renderer it fell back to: HYPOTHESIS (the software one; the frames compared were
     too dark to tell);
   * patch on (run 6): "2050 MB … counted as 1 GB", Direct3D's 5 modes, and the saved
     800x600 used.

The stored mode was set back to 640x480 afterwards (the captures' mode). Not tried in the
game: `crash_fallback=1`.

### Runs "timing 1" and "timing 2": the clock and the frame cap (2026-12-11)

With `game_clock` and `frame_cap` on (defaults, `fps` 30) and dgVoodoo2's own limit off.

1. **Title menu, 75 s** (`win_iso_timing_01`): the log's 30-second lines read 30.03 and
   **30.00 frames a second** and **59.93 and 60.00 clock steps a second** (one late frame,
   at the start). **All ten** alternating DOWN and UP presses moved the highlight, each within
   about 0.1 s; without the cap about half had been lost (B46).
2. **Level 1, 100 s** (`win_iso_timing_02`, Return until the level's music): after the
   loading period (25 frames and 40.6 steps a second, one restart: the game draws nothing
   while it loads) **30.00 frames and 60.00 steps a second** twice, no late frame. The hero
   walks the first street and the first enemy fights as usual (seen in the recording).
3. Both quit normally (exit code 0).

Not measured yet: the durations of fades, item timers and the like against the consoles'
(the Phase 3 comparison with the captures, plan step 6).

### Runs "saves 1" to "saves 10": the saves in Saved Games (2026-12-11)

Runs `win_iso_saves_01` to `_10`, as the settings runs, the keys pressed with `run_game.py
--then` (Return until the title music, then the menu keys). Before them no
`Saved Games\Nightmare Creatures` folder and no save file existed anywhere.

1. **Runs 1 to 8 never reached Load Game**: about half of the menu presses did nothing (B46,
   below). Run 8 set dgVoodoo2's own frame limit (`FPSLimit = 60` in the test install's
   `dgVoodoo.conf`) for the test, and all eight presses then moved the highlight, each at once.
   Runs 9 and 10 kept that limit; it was set back to 0 (none) afterwards.
2. **Run 9, no saves anywhere.** At the first save access, opening Load Game at 11.4 s, the
   patch made `I:\Saved Games\Nightmare Creatures` (this PC's Saved Games is on drive I:),
   found no old saves in the game folder or in UAC's copy, and sent the six reads `NIGHTMARE.0`
   to `.5` there: "file not found" each, and the screen listed six empty slots.
3. **Run 10, an old save.** A test record of our own (384 bytes, correct checksum; level 2,
   Ignatius) was put into the game folder as `NIGHTMARE.2`, and the folder of run 9 removed.
   At the first access the patch made the folder again and copied the file into it, byte for
   byte; the game read it there (three reads of slot 3) and listed it as "Ignatius / Sewer
   Snake…". The game folder's copy stayed as it was.
4. Every run quit normally (exit code 0).

Not seen in the game yet: a save written and an old slot deleted (that needs a finished level);
both go through the same mapping, which `proxytest` checks with real files. The test files
were removed afterwards, and the folder too: the first real start makes it.

## 6. Open questions

* **Which `WINMM.dll` does DirectInput get**, ours or the system's? HYPOTHESIS: ours, since
  Windows looks in the program's folder first. Either works, since ours passes everything on. No
  `mmio` call has been seen yet.
* **Another Windows version.** The export list follows this PC's `winmm.dll` (Windows 10,
  10.0.19041.3636). If another Windows adds functions, a program needing one of those would not
  load with our DLL. `NC.EXE` and DirectInput use only functions that have been in WinMM since the
  1990s (HYPOTHESIS until tried on Windows 11).
* **Wine** prefers its own built-in `winmm.dll` to one in the program's folder unless told
  otherwise (`WINEDLLOVERRIDES="winmm=n,b"`, HYPOTHESIS until step 7).
* **With the CD image mounted** (`[music]` off, or no files): `open cdaudio wait` should
  succeed, since the image is a CD drive, though one without audio tracks; the play commands would
  then fail. Not run: mounting needs the user's OK, and since the music now comes from files
  ("music 1" and "music 2", section 5) it is no longer needed.
* **The loop's 156 ms without the focus** (run "music 3", seen once): with the focus the same
  command takes about 12 ms (run "music 4"). Unknown which step was slow. A later version could
  let the DLL's own thread do the stop and the file reading, so that the game never waits for
  them, or could queue a loop's new play right behind the old one's last buffers, with no stop at
  all (a choice for Phase 4).
* **A real CD drive's notifications.** The DLL follows Microsoft's description of `notify`
  (section 3). HYPOTHESIS that a CD drive's driver behaves the same; `NC.EXE` never asks for one.
* **The recorder's discontinuity reports**:
  - run "music 1": 20 (their times were not yet recorded);
  - run "music 2": 2, at 61.6 s, where the music's timing shows no loss to within 0.1 ms;
  - run "music 3": 34, in pairs 10 ms apart, every 3.2 s from the start, while the films played;
  - run "music 4": 10, in pairs, at 15.8, 63.7, 79.7 and 101.9 s and later, also during the films.

  HYPOTHESIS: short hold-ups of Windows' sound mixer or of the recorder, linked to the film
  player, not to the music or the DLL.
* **`no_cd`, the cases not run yet:**
  - the game folder without films and the CD image mounted: the films should then come from the
    image (`CDROMn:>crh>`), as the unchanged game takes them;
  - neither films nor a CD: the game should skip the films without an error (`BN_PlayMovie`
    skips a missing file, CONFIRMED in code);
  - an install path of more than 240 characters, with the relative film path `crh>`.
  These need the image mounted, or a test install in another folder.

## 7. Next

Plan step 5 turns the first fixes into patches in `patches.c`, each switchable and run on its
own:
* no CD (the CD check and the film path): **done**, `no_cd` (section 3; run in section 5);
* music from files (the MCI commands, answered from the user's own audio tracks): **done**,
  `[music]` (section 3; runs in section 5);
* settings in `HKCU`: **done**, `settings_per_user` (section 3; runs in section 5);
* saves in a per-user folder: **done**, `saves_per_user` (section 3; checked outside the game
  in section 4, in it in section 5; a save written in the game not yet seen);
* the frame cap (B26) and the clock (B01): **done**, `frame_cap` and `game_clock` (section 3;
  runs in section 5);
* the display-mode list (R04): **done**, `video_modes` (section 3; runs in section 5), with
  the saved resolution kept (B28);
* Direct3D by default: **done**, `direct3d_default` (section 3; runs in section 5).

Plan step 5 is complete. Next: step 6, the port's runs checked against the reference
captures.
