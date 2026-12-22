# The PC program's system layer: start-up, renderers, video modes, controls, saves

Found 2026-12-05 in the PC `NC.EXE` (the 1997-12-04 build; routine names from the developers'
debug symbols) while matching players' reports against the code ([BUG_LIST.md](../BUG_LIST.md)
section 7). **CONFIRMED** = read in the program's code (the Ghidra export, checked against the
raw x86 instructions where the decompiler was unclear). Nothing here has been run yet, so what
happens on a modern system is **HYPOTHESIS** until Phase 3.

## Command-line switches (CONFIRMED)

`LS_Main` compares every argument, ignoring case, with three switches and reads nothing else:

| Switch | Effect |
|---|---|
| `-PC` | only the software renderer is listed |
| `-D3D` | the PowerVR renderer is not tried; Direct3D and software are |
| `-AGP` | textures go into AGP memory (DirectDraw's "non-local video memory") instead of the card's own memory, if the card reports it can texture from there (device flag 0x1000); read 2026-12-05, [renderer.md](renderer.md) |

## Start-up order (CONFIRMED)

`LS_Main` (0x4497C0), in this order. The WinMM and registry calls were also seen in this order by
running, through the proxy DLL's log (2026-12-06, [../PROXY.md](../PROXY.md)):

1. Stops the CD music (`LSYS_StopCD`). At start this does nothing: the routine returns at once
   while the CD device is not open, and it is opened only in step 3.
2. Reads the switches and sets the window title. A second copy of the program beeps and quits.
3. `LSI_Startup` (0x44B750) starts LibSys's parts: the drive list, the keyboard, the mouse and the
   sound, then
   - the CD music, `LSYS_InitCDSystem`: the MCI command `open cdaudio wait`; if it fails, the CD
     music stays off;
   - the joypads through WinMM, `LSYS_InitJoySystem`: `joyGetPosEx` for joypads 0 to 4. Only a
     pad that answers gets `joyConfigChanged` and `joyGetDevCapsA`.
4. Lists the display modes. The game needs **640 × 480 in 16-bit colour**, or it stops with the
   message that it "requires a 16 bits video card". It always starts in that mode.
5. Reads the Direct3D setup from the registry (`LoadDirect3DSetup`), builds the renderer list,
   picks one automatically (next section) and loads the saved settings. Then it runs `BN_Main`
   (folders, CD check, default keys), the DirectInput joypad set-up (`JOY_SetUp`), the sound
   (`SpuInit`) and the PS1-style `PSX_main`.

## Renderer choice (CONFIRMED)

* Three renderers can be listed, each with an ID: **software** ("without hardware
  acceleration") = 1, **Direct3D** = 2, **PowerVR** = 3.
* A renderer is listed only if its detect routine succeeds: Direct3D if DirectX finds a 3D
  device, PowerVR only if `SGL.DLL` loads and has every function the game needs (the game CD
  ships no `SGL.DLL`); software always.
* **And the two hardware renderers are listed only when the registry value `HAL\EnableHAL` is
  set** (`InitDevice` checks `HAL_Enable`, which starts at 0; found 2026-12-05). Without it the
  game draws in software. The `HAL` folder (`EnableHAL`, `ZBuffer`, `Animations`) is only read by
  the game; HYPOTHESIS: the setup program `NCSETUP.EXE` writes it from the chosen card
  ([renderer.md](renderer.md) section 2.1).
* The automatic choice keeps the **highest ID in the list**: PowerVR whenever an `SGL.DLL` is
  found, otherwise Direct3D, otherwise software. `-D3D` keeps PowerVR out of the list.
* **The 3dfx Glide renderer is never used.** Its start-up routine (`LS_InitGlide2X`, which loads
  the Glide functions) is in the program, but nothing calls it and no pointer to it exists
  anywhere in the file. The source folders (`3dfx/`) and error texts made it look like a fourth
  renderer. HYPOTHESIS: 3dfx cards ran the game through Direct3D (`NCSETUP.INI` has a per-card
  entry for them).

## Video modes (CONFIRMED)

* Phase 6: wide modes and how the picture is scaled: [widescreen.md](widescreen.md). The
  first display mode and dgVoodoo2 (B47): [widescreen.md](widescreen.md) section 3.
* The Direct3D renderer offers a mode only if it is **16-bit**, **4:3** (width ÷ height between
  1.328 and 1.336), among the **first 16** such modes, and leaves **more than 1 MB** of video
  memory after two screen buffers (and after the texture memory DirectX reports as reserved, if
  any). Each mode gets a depth buffer only if the memory left can hold one.
* The video memory figure is DirectDraw's total, kept as a **signed 32-bit number**. A card
  reporting 2 GB or more would read as negative, and then no mode passes the test (HYPOTHESIS:
  what modern drivers and wrappers report there).
  - Where (2026-12-11, CONFIRMED in code): `LSYS_GetVideoModeCaps` stores it at
    `display+0x584`; only `GetVideoCacheSize` (0x4576F0: total − 2 × width × height × bytes,
    0 if negative) reads it, from `D3D_EnumVideoCALLBACK` (0x457610). The software renderer's
    filter (`PC_EnumVideoCALLBACK`) has no memory test; PowerVR's keeps only the five modes of
    a fixed table (`ValidMode`, 0x45AB00: 320x240, 512x384, 640x480, 800x600, 1024x768).
  - CONFIRMED by running (dgVoodoo2 told to report 2 GB): the saved resolution is ignored and
    the game opens at 1024 × 768. dgVoodoo2's default reports 258 MB, and both lists then hold
    those same five modes. The port's `video_modes` reads the figure unsigned
    ([../PROXY.md](../PROXY.md)).
* The "Resolution" entry in Display Options only records the choice. The switch happens at the
  end of the next frame (`CheckVideoMode`: close and reopen the video, recompute the view).
* **Saved settings** live in the registry, in three folders (corrected 2026-12-06 from the two
  routines that read and write them, `LoadConfiguration` and `SaveConfiguration`):
  - `VideoMode`: `Mode` (the resolution as text, written with `%dx%d`, for example `640x480`),
    `Gamma`, `Detail`;
  - `Sound`: `CD` (the music volume) and `Effect` (the sound-effect volume);
  - `Control`: `Selection`, `Joystick`, `Keyboard` (the bindings of "SetUp Controls").

  There is no `Device` value (an earlier version of this note listed one, and listed `Sound` as a
  value). `HAL` is a fourth folder, read once at start and never written by the game (see the
  renderer list above).
* Filtering, perspective, depth sorting, the draw distance, the "Details" levels and the hidden
  screenshot key: [renderer.md](renderer.md).
* **Crash fallback**: at start `LoadConfiguration` finds the saved resolution in the list and uses
  it, then saves the entry **before** it in its place (before the first entry: the last one).
  Only the normal shutdown (`BERLIN_ShutDown` → `SaveConfiguration`) writes the real choice back.
  So after a crash or a forced quit the next start uses another resolution. HYPOTHESIS: meant as
  a safety fallback; but from the first entry (normally 640 × 480) it wraps to the last, normally
  the largest (bug B28).
  - Machine code (2026-12-11): `BN_SetNumMode` gets the found entry (`edx = ebx`), so the
    game plays the saved mode; only the stored value is the one before. Under dgVoodoo2 the
    first entry is 320 × 240, so the wrap goes from 320 × 240 to 1024 × 768 (CONFIRMED by
    running). The port keeps the saved mode (`video_modes`).
* The resolution entry in Display Options works under dgVoodoo2: the window changes at once
  and a normal quit stores it (CONFIRMED by running, 2026-12-11).

## Controls (CONFIRMED)

Full details, defaults and addresses: [controls.md](controls.md) section 4 (2026-12-05).

* Joypads are read through **DirectInput 5** (`JOY_*`, exclusive and background access): the X, Y
  and Z axes and up to 128 buttons. An older **WINMM** path (`LSYS_GetJoyPos`) asks Windows for the
  X and Y axes and the buttons only.
* **Neither path reads the d-pad** (the POV hat): the DirectInput state's d-pad field is never
  used, and the WINMM request does not ask for it (bug B27; the port's `dpad` patch adds it to the
  DirectInput path, which is the one used in play: WINMM's `joyGetPosEx` is called only at start).
* Keys and joypad inputs become PS1 buttons through the nine bindings of "SetUp Controls" (saved
  in the registry); the game is always told it has a **digital** PS1 pad, so a stick direction is
  either off or on (from 56.25 % of its travel), and the PS1's analog code in the program never
  runs.
* Only the Escape key opens the pause menu (B29); some key names are wrong or missing (B30); an
  Xbox pad's two triggers share one binding (report R06).

## Folders, CD and saves (CONFIRMED)

* `BN_Main` refuses to run from the CD itself ("The game cannot be run from the CD-ROM") and needs
  the game CD in one of the first five CD drives (it looks for `DATA>MAP0>Map0.001` on `CDROM1:`
  to `CDROM5:`), or it stops with "Please insert CD-ROM and try again".
* If the level files are missing from the install folder it reads them from the CD (a minimal
  install). The videos are always read from the CD's `crh` folder; the music is CD audio
  ([first-look.md](first-look.md)).
* **Saves go into the install folder** (the save name is built as `<install folder>>nightmare…`):
  six files `nightmare.0` to `nightmare.5`, each the 384-byte save record of the PS1 versions
  ([../formats/saves.md](../formats/saves.md)).
* **Settings go to `HKEY_LOCAL_MACHINE\SOFTWARE\…`**: the key is opened for reading and created if
  missing, and each settings folder is opened with full access. On Windows Vista and later both
  need administrator rights; without them Windows redirects the writes to a per-user copy (file
  and registry virtualisation) or refuses them. **Seen on Windows 10** (CONFIRMED by running,
  2026-12-06, [../PC_RUNS.md](../PC_RUNS.md)): started normally, the program gets the per-user
  copy and runs; started where the virtualisation is off, its first settings read is fatal.
  Saves: not tried yet.
* **In the port** (2026-12-11): the patch `settings_per_user` moves the key to
  `HKEY_CURRENT_USER\Software\Activision\Nightmare Creatures` (CONFIRMED by running, started
  where the virtualisation is off), and `saves_per_user` moves the save files to the user's
  Saved Games folder ([../PROXY.md](../PROXY.md)). Every file access of the saves goes through
  `CreateFileA` or `DeleteFileA` (CONFIRMED in code: `LS_Open`, `LS_IsFileExist`, `LSYS_Open`,
  `_sopen`; `BN_NC_DeleteGame`, `LS_DeleteFile`, `remove`; nothing renames, lists or dates
  them).
* `LoadConfiguration` uses a binary value only if it reads back at exactly the size it wants
  (1, 1, 1, 4, 72, 72), and Windows may give the game's `REG_MULTI_SZ` values back a byte
  longer: B45 (CONFIRMED by running).

## What the program needs to start (CONFIRMED in code, 2026-12-06)

Read for the Phase 3 test install. What happens on this PC is recorded in
[../PC_RUNS.md](../PC_RUNS.md).

**The install folder is the working folder.** `LSYS_InitDirectorySystem` takes the current folder
(`GetCurrentDirectoryA`) as the install folder, and `BN_Main` builds every install path from it,
the saves included. So the game must be started in its own folder.

**How it names the drives.** The same routine lists the drives (`GetLogicalDriveStringsA`) and gives
each one a LibSys device by its Windows type (`GetDriveTypeA`). Each kind is numbered in the order
Windows lists the drives:

| Windows type | LibSys device |
|---|---|
| CD drive | `CDROM1:`, `CDROM2:`, ... |
| fixed disk | type 10, numbered from 1 |
| removable | type 1, numbered from 1 |
| network | see below |
| anything else | not usable (type 0xFFFF) |

Network drives are named by their volume name, but only when the `Master` switch (below) is off:
`SYS`, `DEV1`, `DEV2`, `TOOLS`, `TEMP` and `USERS` each get a device of their own. HYPOTHESIS:
these are the drives of Kalisto's own network. On any other PC a network drive gets type 0x1E.

**The CD check** (`BN_Main`, after the drive list):
1. If the working folder is on a CD drive, the game shows "The game cannot be run from the CD-ROM."
   and quits.
2. It looks for `CDROMn:>DATA>MAP0>Map0.001` for n = 1 to 5 and keeps the first CD drive that has
   it. If there is none, it shows "Please insert CD-ROM and try again." and quits. **The volume
   name is not checked**, so any CD drive holding the CD's files passes, a mounted image included.
3. If the install folder has no `MAP0>Map0.001`, the levels, pictures and sounds are read from the
   CD's `DATA` folder instead (the minimal install).
4. The videos are always read from that CD drive's `crh` folder.
5. The saves are `<install folder>>nightmare.0` to `.5`.

The port's `no_cd` patch skips steps 2 to 4 and reads the videos from the install folder's `crh`
folder ([PROXY.md](../PROXY.md), section 3; CONFIRMED by running).

**The registry.**
* `LS_Main` sets the company folder (`LSYS_SetRegistryDirectory("Activision")`), so every key is
  `HKEY_LOCAL_MACHINE\SOFTWARE\Activision\Nightmare Creatures\<folder>`.
* `LSYS_RegOpen` opens that key for reading and **creates it when it is missing**. Each folder is
  then opened with `RegCreateKeyA`, which creates it too. So reading the settings is enough to
  create the key and its folders.
* The helpers, as a settings read uses them (`LoadDirect3DSetup`; seen in this order by running,
  [../PROXY.md](../PROXY.md)):
  - `LSYS_RegOpen` (0x456D60) opens the key;
  - `LSYS_RegOpenFolder` (0x456E40) flushes and closes it, then opens the folder by its full path;
  - `LSYS_RegGetValue` (0x4570E0) reads each value;
  - `LSYS_RegCloseFolder` (0x456F40) flushes and closes the folder and reopens the key;
  - `LSYS_RegClose` (0x456DF0) flushes and closes it.
* `LSYS_RegGetValue` asks for each value twice: first its size, then its contents. Both calls
  share the caller's size variable, so the contents are read with the **stored** value's size,
  not the caller's buffer size. A longer value than the game expects is written past its buffer
  (B41, latent: the game writes its own values with the right sizes).
* Values are read without a type check. An on/off value counts as on when its **first byte** is
  not zero (a DWORD 1 works).
* The game writes text as `REG_SZ` and everything else as `REG_MULTI_SZ` (type 7, LibSys's only
  other type). That is why a registry export of an installed copy shows those values as `hex(7)`.

The reads at start, in order:
1. `LoadDirect3DSetup` reads `HAL\Animations`, `HAL\EnableHAL` and `HAL\ZBuffer`. This comes
   **before** the renderer list is built (`InitDevice`), which is why `EnableHAL` decides whether
   Direct3D and PowerVR are listed at all.
2. `DetectDeviceAndMode` picks the renderer with the highest ID and, for a hardware one, the last
   mode no wider than 640 pixels.
3. `LoadConfiguration` reads `VideoMode\Mode`. **If that value is missing, it stops there.** So a
   first start (no key yet) keeps every built-in default: the renderer and mode of step 2, gamma,
   detail, volumes, and the default keys set in `BN_Main`. Otherwise it reads the rest of
   `VideoMode`, `Sound` and `Control`.

**What the setup programs wrote.**
* `NCSETUP.EXE` ("Nightmare Creatures Setup"). Its strings show that it:
  - reads `.\NCSetup.ini` from its own folder;
  - writes the `HAL` values `EnableHAL`, `ZBuffer`, `Animations` and `HALSelection` under
    `Software\Activision\Nightmare Creatures`;
  - starts `nc.exe` (`WinExec`).

  The game never reads `HALSelection`. CONFIRMED as strings; what each choice in its window
  writes is HYPOTHESIS.
* The installer's script also wrote `FTP` = `NCW95`, `EXE` = `nc_exe` and an empty `1.0` folder,
  as a registry export of an installed copy shows. The game reads none of them: its only registry names are the ones
  above.

**Display.** Before anything else, `LS_Main` lists the display modes and needs **640 × 480 in
16-bit colour** ("Nightmare Creatures requires a 16 bits video card.").

**Developer switches in `WIN.INI`.** `LSI_GetProfileString` reads section `[LIBSYS]` through
`GetProfileStringA`:
* `Master` (default `TRUE`). When it is `TRUE`, as on every PC without the section, `Debug` and
  `Info` are ignored.
* `Debug`. With `Master` off and `Debug=TRUE`, `LS_Main` skips the mode list and asks for its
  640 × 480 mode with an extra flag (0x100). That flag skips DirectDraw's exclusive full-screen
  set-up (`LSI_SetExclusiveMode`). The desktop must then be in 16-bit colour, or the program says
  "In order to debug, Windows must be set in 16 bits mode." and quits. The video start-up of each
  renderer, the movie player, the messages and the mouse routines check the same flag.
  HYPOTHESIS: the game then draws in a window on the desktop.
* `Info` and `Symbol`: more developer flags (`Symbol` is read either way), not followed up.

HYPOTHESIS: these are Kalisto's in-house switches. Nothing sets them, and writing `WIN.INI` would be
a system change, so they stay untested.

## Threads, probes and layout (CONFIRMED in code / as data, 2026-12-06)

Every call to the Windows thread, timer and probe functions, by routine (found while choosing the
base, [../BASE_ENGINE.md](../BASE_ENGINE.md)):

* **One extra thread, in the movie player only.**
  - `LS_PlayMovie` starts a loader thread (`LoadData`) with a semaphore and raises the thread and
    process priority.
  - `DcompressAnim` suspends and resumes that thread.
  - There is no other `CreateThread` call: the game itself runs in one thread.
* **Timers.** `LSYS_ReadTimer` / `LSYS_PauseTimer` / `LSYS_ResumeTimer` read `GetTickCount`
  ([timing.md](timing.md)). `LSYS_SetTimer` and the CD-music code (`LSYS_PlayCD`, `timerProc`)
  use Windows message timers.
* **Probes.**
  - `GetDXVersion` loads DLLs three times to work out the DirectX version.
  - `LS_InitPOWERVR` and `LS_InitGlide2X` load their renderer DLLs.
  - `LSYS_InitDirectorySystem` looks for the CD with `GetLogicalDriveStringsA`, `GetDriveTypeA`
    and `GetVolumeInformationA`.
  - `LSYS_GetMemAttrib` and `LSYS_GetMemoryStatus` call `GlobalMemoryStatus`.
  - `LS_CheckMem` and `LSI_SearchForReturnAddress` use `ReadProcessMemory`.
* **Joypad and CD music through WinMM.** The joypad goes through `joyGetPosEx` (`LSYS_InitJoySystem`,
  `LSYS_GetJoyPos`); the CD music through `mciSendStringA` (`LSYS_InitCDSystem`, `LSYS_PlayCD`,
  `LSYS_StopCD`, `LSYS_PauseCD`, `LSYS_SetCDVolume`, `LSYS_ShutCDSystem`).
* **Layout** (`tools/inventory/peinfo.py`).
  - The program always loads at 0x00400000: no relocation table, and no ASLR or DEP flag.
  - The import table is in a writable section.
  - The header has room for 10 more sections.
  - The code has no gap between routines longer than 15 bytes.

## The window procedure (CONFIRMED in code, 2026-12-06)

Read after the first runs ([../PC_RUNS.md](../PC_RUNS.md)). `WindowProc` (0x4595D0) answers these
messages for the game's window and passes the rest to Windows:

* **Focus** (`WM_ACTIVATEAPP`): on every change it marks the whole window for repainting. Losing
  the focus pauses the game (`pause`: the timer, the running module and the CD music); getting
  it back resumes them.
* **Repaint** (`WM_PAINT`, `LSI_PaintEvent`, then `repaint` for each part of the window): an
  active game calls the running module's own paint routine. An inactive one draws a stand-in
  picture, a GIF from the program's resources stretched to the window (`KalistoBmap`; HYPOTHESIS
  after that name: a Kalisto logo), or fills the window with one dark colour when the picture
  cannot be loaded. Drawing on a screen surface that DirectDraw has taken away can end the game:
  the restore routine handles only the "wrong mode" refusal (B40, [../BUG_LIST.md](../BUG_LIST.md)).
* **Close** (`WM_CLOSE`: the close button, or Alt+F4 through the system menu): it only sets the
  quit flag (`IWantToQuit`); the window stays until the running loop looks at the flag. In the
  runs the film player did not (bug list, section 3).
* **Moving** (`WM_WINDOWPOSCHANGING`): unless the flag at 0x946EE4 is set (not followed up), every
  move is turned into a move to the desktop's top-left corner, so the window cannot be moved
  (CONFIRMED by running: always at (0, 0)).
* **Title bar**: the system-menu icon does not answer clicks (`WM_NCHITTEST` turns `HTSYSMENU` into
  `HTNOWHERE`).
* **System commands** (`WM_SYSCOMMAND`): the screen saver and the monitor's power saving are
  refused while the game runs, and the Alt key's menu is swallowed.
* **Typing** (`WM_CHAR`): characters go to the key buffer (`WIN_PutKeyBuffer`).
* **CD music** (`MM_MCINOTIFY` from the CD device): `WIN_EventCD` stops the music when MCI reports
  a failure, and does nothing else. No command of the game asks for a notification, so it never
  runs. (Corrected 2026-12-06: the earlier HYPOTHESIS here, that it starts a track again at its
  end, is wrong; a timer does that. [cd-music.md](cd-music.md).) Since losing and getting back
  the focus pauses and resumes the CD music, and resuming plays the track from its beginning,
  every switch away and back restarts the music (CONFIRMED in code; B43 in
  [../BUG_LIST.md](../BUG_LIST.md)).
* `WM_DESTROY` posts the quit message; LibSys's own message (`WM_LIBSYS`) calls a callback.

## For the port

* A no-CD change of our own on the pristine program:
  **done**, the proxy's `no_cd` patch ([PROXY.md](../PROXY.md)). Music from files instead of CD
  audio: **done**, the proxy's `[music]` part ([cd-music.md](cd-music.md)). Still to do: saves
  and settings in a per-user folder.
* Controls: read the d-pad, give the joypad a pause, report an analog pad or bring over the N64's
  proportional stick ([controls.md](controls.md) section 8).
* Restore the frame cap ([timing.md](timing.md)), read the d-pad, drop the 16-bit/4:3/16-mode
  limits and the signed memory test when the renderer work starts (Phase 3, then Phase 6 for wide
  screens).
* Default to Direct3D (or a wrapper) and keep PowerVR out of the list; write the `HAL` values the
  setup program writes (or patch their defaults), or the game falls back to software.
* The window: survive a lost focus (B40: done, `focus_restore`, 2026-12-12: "no exclusive mode"
  skips the surface and the drawing loops stop for the frame), and let the film player obey a
  close request.

## Open

* What `Gamma`, `Detail`, `Selection`, `Joystick` and `Keyboard` hold byte by byte. (`Mode`: the
  resolution as text, 2026-12-06; there is no `Device` value. `-AGP` and the `HAL` folder: done
  2026-12-05, [renderer.md](renderer.md).)
* What modern Windows, Wine and dgVoodoo2 report as video memory and display modes (Phase 3).
