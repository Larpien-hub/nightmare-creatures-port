# The port on Linux (Phase 3, plan step 7)

The patched PC game runs on Linux through **Wine**: the same game folder as on Windows (the user's
own copy, NC.EXE 1.0, our `WINMM.dll` and `ncport.ini`, the films and music files), started by
`port/linux/ncport.sh`. Nothing of the game is changed for Linux.

Tested 2026-12-11 on this PC's **WSL 2** (Ubuntu 26.04.1, kernel 6.18, WSLg for windows and
sound) with **Wine 10.0** (Ubuntu's package `wine` 10.0~repack-12ubuntu1, 32-bit programs through
Wine's "wow64" mode: no 32-bit Linux libraries needed). A real Linux install, or Proton, was not
tried.

## 1. Starting it

```
port/linux/ncport.sh [--software] [--desktop WxH] [GAME_FOLDER]
```

The script's own comments explain every line. In short:

| Setting | Why |
|---|---|
| `WINEPREFIX=~/.wine-ncport` (unless set) | a Wine "C: drive" of the game's own; its registry holds the settings, its user's `Saved Games` the saves |
| `WINEDLLOVERRIDES="winmm=n,b;…"` | Wine loads its own `winmm.dll` before one in the game folder; `n,b` puts ours first (CONFIRMED: without it the proxy test got Wine's DLL twice) |
| `ddraw=b;d3dimm=b` | Wine's own DirectDraw, never the folder's dgVoodoo2 (which crashes under Wine, section 3) |
| `--software` | the game's software renderer (`HAL\EnableHAL` = 0 in the prefix), for systems without hardware OpenGL |
| `--desktop 800x600` (default) | a Wine virtual desktop window, so the game's mode changes stay inside one window |

## 2. What was seen (runs "Linux 1–6", CONFIRMED by running)

Captures `reference/captures/win_iso/linux_wine_01`–`06` (the Linux window recorded from Windows
with ffmpeg `gfxcapture`; Wine's messages in `.wine.log`, the key steps in `.keys.txt`).

* **Our DLL under Wine**: it loads, recognises NC.EXE 1.0 (CRC 0x06F8B2AB) and applies all ten
  patches. `proxytest.exe` under Wine: 140 of 142 checks; the two failures compare our export
  list with the system's `winmm.dll`, and Wine's has fewer names than Windows 10's (186 against
  192). The game imports only five WINMM functions (`joyConfigChanged`, `joyGetDevCapsA`,
  `joyGetPosEx`, `mciSendStringA`, `mciGetErrorStringA`), all present in Wine.
* **No CD, the films**: the Activision logo and the intro play from the game folder.
* **Music**: track 6 on the title, track 2 in level 1, from the `MUSIC` files, heard through WSLg.
* **Settings and saves**: a fresh prefix starts with no registry values, which is exactly what
  `direct3d_default` and `no_cd` are for. Load Game shows "No Saved Game Found"; the save folder
  `C:\users\root\Saved Games\Nightmare Creatures` was made inside the prefix.
* **Key presses** reach the game (section 4): Return skips the films, the menus work, level 1
  starts and the hero walks.
* **R04 in practice**: Wine's DirectDraw reports **4095 MB** of video memory. The unpatched game
  would reject every Direct3D mode; `video_modes` counts it as 1 GB.
* **Speed**:

| Renderer | Frames a second | Game clock steps a second |
|---|---|---|
| Direct3D (Wine's, on Mesa llvmpipe) | **2.75** on the title menu | 8.2 |
| software (`--software`), title menu and level 1 | **30.00** (0 late) | **60.00** |

## 3. What does not work here

* **Hardware OpenGL in this WSL** (CONFIRMED with `glxinfo`): every Linux program here gets
  Mesa's software renderer **llvmpipe**. Mesa's GPU driver for WSL (`GALLIUM_DRIVER=d3d12`) fails
  to start ("failed to create drisw screen"), with either card chosen (AMD Radeon RX 580, Intel HD
  4600). So Wine's Direct3D draws in software and the game crawls. HYPOTHESIS: on a Linux install
  with a normal GPU driver, Direct3D through Wine runs at full speed; not tested. Here
  `--software` is the playable choice (320 × 240 picture).
* **dgVoodoo2 under Wine** (`ddraw=n,b`): the game stops at start with its own error box,
  "EXCEPTION … (C0000005) at address $79849A48". Not looked into; Wine's DirectDraw is the
  Linux route.

## 3a. The port's own renderer under Wine (Phase 8, 2026-12-18)

`[patches] render_d3d11` with `[render] output=screen` works under Wine 10 (renderer.md 8.7,
CONFIRMED): Wine's HLSL compiler needed a second form of one shader line (done automatically), and
the game's own flip is now left out under our window, which removed a flicker. On this WSL's
software OpenGL it runs at **17-20 frames a second, against 2.6-3.3 with the game's own Direct3D
renderer** (both drawn by the CPU), so on such a system it is the better Direct3D choice. Run it
with `--desktop off` for now (with Wine's virtual desktop not tried with our window). HYPOTHESIS:
full speed on a Linux PC with a GPU driver; not tested.

## 4. Tools for the Linux runs

* `port/linux/ncport.sh`: the launcher (section 1).
* `tools/port/winekeys.c` (`port/build.py tools` → `port/build/winekeys.exe`): key presses from
  inside Wine. It does what `run_game.py` does on Windows (joins the game's input thread and sets
  keys in that thread's own key state), from a program in the same Wine prefix. It must run on
  the same Wine desktop as the game (`wine explorer /desktop=NC,…`): a program on another Wine
  desktop cannot see the game's window (CONFIRMED: "no game window" otherwise).
* The runs above used a scratch script that starts the game and `winekeys.exe` in WSL and records
  the window from Windows; not kept as a project tool yet.

## 5. Installing Wine in WSL without WSL's network (2026-12-11)

On this PC WSL resolves names but cannot open any connection (IPv4 or IPv6), while Windows can.
Rather than change Windows' network settings, Wine was installed with Ubuntu's own checks intact:
1. Windows downloaded Ubuntu's signed index (`InRelease`, `main` and `universe` package lists of
   `resolute`, `-updates`, `-security`) into a local copy of the archive layout;
2. apt read that copy as a `file:` source given on the command line only (own index folder
   `/var/tmp/ncport_apt`, the system's sources and lists untouched) and checked Ubuntu's signature;
3. the packages apt asked for (26 for Wine, 212.7 MB; 2 for `mesa-utils`) were downloaded into the
   copy, and apt installed them, checking each against the signed index.
