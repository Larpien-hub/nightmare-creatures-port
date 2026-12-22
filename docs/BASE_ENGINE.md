# Base engine: the recommendation

Phase 2 deliverable, **approved by the user on 2026-12-06** together with the Phase 2 report. The
brief asks for one of the original engines as the base of the port, with the reasons, and for the
user's approval before anything else happens. Written 2026-12-06, after
every open check of the Phase 2 plan was done ([NOTES.md](NOTES.md)). It draws on the
[feature matrix](FEATURE_MATRIX.md), the [bug list](BUG_LIST.md) and the engine notes.

Labels: **CONFIRMED** in code, as data or by running; **HYPOTHESIS** otherwise. Nothing has been
run in Phase 2. Everything about how a program behaves on today's Windows or Linux therefore stays
HYPOTHESIS until Phase 3 runs it.

## 1. Recommendation

**Base: the Windows x86 program `NC.EXE` version 1.0, unmodified, as it is on the game CD
(`win_iso`), with the PC's own data files.** It is identified by its size (1,322,496 bytes) and
its SHA-256 `15101c877e3fae8376e434847fb07b773fac0f34a8357288946305c1d5bcfd14`
([hashes/work_win_iso_disc.tsv](hashes/work_win_iso_disc.tsv)).

This **confirms** the brief's expectation ("Expect this to be the Windows (x86) build"). The
analysis adds three refinements:

1. **The PC program is the PlayStation game.** Its game code is the PS1 main line compiled for
   x86. It runs on Kalisto's own Windows version of Sony's PS1 libraries (section 2).
   - Picking the PC keeps the PS1 code: this is the one build of it that the developers made to
     run natively on a PC.
   - The console programs remain donors (brief, rule 3). Because the code is shared, a console
     routine can be matched to its PC twin and ported routine by routine.
2. **The CD program**, version 1.0 as installed from the Windows CD.
3. **Version 1.0, not the official patch 1.2.** The patch is not in our copies (section 4).

## 2. The evidence

| # | Finding | Status | Source |
|---|---|---|---|
| 1 | **A native 32-bit Windows program**: x86, a GUI program for Windows 4.0 (95 / NT 4) or later. DirectX 5 does the graphics (DirectDraw, Direct3D), input (DirectInput) and sound (DirectSound); WinMM does the joypad and the CD music. Linked 1997-12-04 with Microsoft's linker 5.2 | CONFIRMED as data | `peinfo.py` (Tool), [first-look.md](engine/first-look.md) |
| 2 | **The main line**: built after PS1 Europe, with all the main-line fixes and refinements that the older PS1 USA program lacks | CONFIRMED in code | [versions.md](engine/versions.md) |
| 3 | **The PS1 game code.** The developers' source paths show the game modules (`D:/NC_cur/`, 57 C files) on top of a second layer (`D:/berlin/`, 51 files). That layer re-implements Sony's PS1 libraries (graphics, geometry, CD, video, sound, kernel) and holds the PC renderers. Routines pair with their PS1 twins by the numbers they share (scores 0.47–0.9). The object scripts (`set_obj_move`) use the PS1's numbers in 28 of 44 code blocks; the other 16 differ only by compiler habits. The combat tables and the trigger flags are the same | CONFIRMED for every routine compared; for the whole program HYPOTHESIS, strongly supported | [architecture.md](engine/architecture.md), [versions.md](engine/versions.md), [combat.md](engine/combat.md) |
| 4 | **The data of PS1 Europe**, the main-line reference: 1,056 of 1,059 texture pages and all 21,270 palettes; all 3,975 level objects; the combat numbers of all 59 level sets. 209 of the 218 shared sound names are the same recordings, stored as 16-bit PCM where the PS1 uses ADPCM. CD music tracks 2–25 are the PS1 USA master | CONFIRMED as data | [level-files.md](formats/level-files.md), [level-data.md](formats/level-data.md), [combat.md](engine/combat.md), [FEATURE_MATRIX.md](FEATURE_MATRIX.md#11-sound), [INVENTORY.md](INVENTORY.md) |
| 5 | **The developers' names are in the file**: 8,103 COFF symbols (about 3,060 routines, 2,800 variables, 471 source-file records), 15,680 line-number records and frame data for the routines. Together they make up 464 KB of debug data after the last section | CONFIRMED as data | [architecture.md](engine/architecture.md), `peinfo.py` |
| 6 | **The best renderer of the six**: Direct3D, with perspective-correct, filtered textures and real depth values. It is the only version that can reach modern resolutions without emulating a console | renderer CONFIRMED in code; the look HYPOTHESIS | [renderer.md](engine/renderer.md), [FEATURE_MATRIX.md](FEATURE_MATRIX.md#1-graphics) |
| 7 | **PC-only features worth keeping**: resolution and detail choosers, nine reassignable actions, six save slots | CONFIRMED as data / code | [menus.md](engine/menus.md) |
| 8 | **Easy to patch** (details in section 6):<br>• Windows always loads it at 0x00400000: there is no relocation table and no address-randomisation flag.<br>• Its checksum field is empty, and Windows does not check it for programs.<br>• Its header has room for 10 more sections.<br>• Every call into Windows goes through an import table in a writable section | CONFIRMED as data | `peinfo.py` |

So the PC program already is what a port of a console version would have to build first: the PS1
game on PC graphics, sound and input, built by the original developers. Everything the consoles do
better is either data or a small change to code the PC shares with them (section 5).

## 3. The candidates

Every program of an original release was considered. "Engine" here means the program. The data
files of every version can be used in any case, once converted (section 5).

| Candidate | What it is | For | Against | Verdict |
|---|---|---|---|---|
| **PC 1.0, CD (`win_iso`)** | the program above | section 2 | its own bugs (20 in the [bug count](BUG_LIST.md#count-2026-12-06-after-b38)); 1997 assumptions about Windows (the CD in a drive, CD-audio music, administrator rights, 16-bit 4:3 display modes, video memory below 2 GB); no frame cap. All are located in the code and can be patched (section 5) | **the base** |
| PC 1.2 (official patch, `NC_V12.EXE`) | a later build of the same program, known only from player reports | reported: works with more video cards; no longer runs too fast | not in our copies. Reported: choppy movement, and it starts in PowerVR mode unless launched with `-D3D`. Unknown whether it keeps the debug names | not the base; a possible donor of PC fixes (section 4) |
| PS1 Japan | the newest main-line program (1998-01): the fewest bugs (3), vibration, View Combos, retuned difficulty, two more fixes | the best console program | MIPS code for the PS1's hardware. On a PC it needs either a console emulator or a recompilation (see below the table) | donor: its fixes and rules are small code changes, and its level data converts (section 5) |
| PS1 Europe, Germany, USA | Europe is the PC's code and data on the PS1; Germany is Europe censored; the USA is an older snapshot | Europe's full `GOTHIK5`; the USA's stingers, level edits and logo video | as Japan, with more bugs (the USA has 21) | donors (music pieces, regional variants) |
| N64 | a separate port of the code to the N64 (MIPS code for the N64's processor and graphics chip), with Japan's data converted and edited | the most extras: an intro and an ending played in the engine (level 22), story pages, the `BONUS` song, Adrenaline, View Map, combo list, Rumble Pak | about 10 % fewer faces, character textures at half size, no videos, ADPCM sound. On a PC it needs an emulator or a recompilation (see below the table), on top of worse data | donor: its extras are data plus small code changes (section 5) |
| A new engine (Unity, Unreal, Godot, our own) | | | ruled out by the brief (rule 2) | excluded |

Why the console programs cannot be the base:

* **An emulator** replaces the engine's runtime; it is not a wrapper. Modern PS1 emulators add
  higher resolutions and perspective correction, but as workarounds on top of the console's own 2D
  rasteriser. Every later feature, co-op included, would become a change to MIPS code inside an
  emulator.
* **Recompiling the PS1 code** would also mean writing a new Windows layer for the PS1 libraries.
  That layer is exactly what the PC program already contains, written by Kalisto.
* **Recompiling the N64 code** (static recompilation) has been done for a few N64 games in recent
  years. It needs a replacement renderer and a new layer for the console's libraries (general
  knowledge, not tested here). That would be a new runtime, and it would carry the N64's weaker
  data.

## 4. Version 1.0 or the official patch 1.2

Our CD holds **1.0**: the setup data says `Version=1.0`, and the program was built 1997-12-04
(CONFIRMED). The official patch 1.2 replaces the program with `NC_V12.EXE`. It is not in our copies
and has not been downloaded: it is a game program, so it needs the user's own copy.

What players report ([BUG_LIST.md](BUG_LIST.md) section 7, R02 and R03):
* it helps with some video cards;
* it stops the game running too fast, but makes movement choppy;
* it may start in PowerVR mode unless launched with `-D3D`.

HYPOTHESIS from those reports: 1.2 ties the frame rate to the 16 ms clock step.

**Recommendation: build on 1.0.**

* It is the program we have analysed: every address, routine and bug in `docs/` is 1.0's.
* The problems 1.2 is said to address are already located in 1.0's code, and our own patches will
  fix them: the missing frame cap (B26) and the uneven 16 ms clock (B01). The video-card side is
  what the graphics wrapper takes over (section 6).
* 1.2 is the same engine. It cannot be a better *engine*, only a different set of fixes, and its
  reported choppy movement is a step back.

If the user has 1.2, comparing it with 1.0 (`bytediff.py`, the debug names, the changed routines)
is a small task. It could show PC fixes worth carrying over (HYPOTHESIS: the video-card checks, the
PowerVR choice). Nothing in the plan depends on it.

## 5. What the base lacks, and where it comes from

Drawn from the [feature matrix](FEATURE_MATRIX.md) (its "best so far" for each aspect) and the
[bug list](BUG_LIST.md). How each item gets in:
* **data**: a converter in `tools/` writes PC-format files from the user's own discs;
* **code**: a patch to the PC program (section 6).

Phases are the brief's.

| What | The base has | Better in | How it gets in | Phase |
|---|---|---|---|---|
| Running on today's Windows | 1997 assumptions: the CD in a drive, CD-audio music, settings in `HKLM`, saves in the install folder, 16-bit 4:3 modes only, video memory read as a signed number | – | code (no-CD, music from files, per-user settings and saves, the mode list) and a graphics wrapper | 3 |
| Speed and timing | no frame cap (B26); a clock 4 % fast (B01) | every console (`VSync(2)`) | code: a 30 fps cap and the right clock rate | 3 |
| Controls | remapping; the stick read as four on/off directions; the d-pad ignored (B27); no pause on the pad (B29); wrong key names (B30) | PS1 (its analog code, which the PC program carries unused); N64 (proportional turning); Japan and N64 (vibration) | code: report an analog pad, read the d-pad, a pad pause, rumble | 4 |
| Combat and AI | Europe's numbers and code | Japan (Easy and Hard rules, upgrade rewards, B38 fixed) | code (small; the routines are known) | 4 |
| Bugs | 20 counted | Japan has the fewest | code: each fix ported or written; level fixes as data | 4 |
| Levels | Europe's data | Japan's fixes (B21, B22); the USA and N64 edits as options | data: Japan's compact face records expand to the PC layout ([level-data.md](formats/level-data.md), regional layouts); the USA's older directory already converts (`lev_data.usa_directory_to_standard`) | 4, 5 |
| Graphics | Direct3D; subtract blending drawn wrongly (B35) | PS1 (all four blend modes right) | code; the method is open, because Direct3D 5 has no subtract mode | 4 |
| Music | CD audio (the same master as PS1 USA) | PS1 discs (clean rips); Europe's full `GOTHIK5`; the USA stingers; the N64's `BONUS` | data: music files from the user's discs, played by the music hook of Phase 3 | 3, 4 |
| Sound | 16-bit PCM; three sounds silent (B20) | – | fix (data or code) | 4 |
| Cutscenes | Kalisto's own codec, 5 bits per colour | PS1 (MDEC, 24-bit colour) | code: a new 24/32-bit path in the movie player that plays the PS1 videos from the user's discs (method HYPOTHESIS) | 4 |
| Menus | the PC's (resolutions, details, remapping, slots) | consoles: music volume, Screen Management, View Map, combo list, level names, View Combos, Adrenaline | data and code (all six programs share one menu-table layout) | 4, 6 |
| Extras | – | N64: the level 22 scenes, story pages, `BONUS`; Japan's prologue | data: converters for the N64 formats ([n64.md](formats/n64.md)); code for the scenes | 5 |
| Modern features | – | – | wide screens; higher frame rates (a fixed 30 Hz game step with interpolated drawing); then 2-player co-op | 6, 7 |

## 6. How the base will be patched

The rules (brief, rules 1, 2 and 6):
* never change `originals/`, and work on a copy of the user's own program;
* keep every change reversible and switchable;
* ship only tools, patches and documents.

**Route 1 (preferred): a proxy DLL that patches the program in memory.**

A proxy DLL is a small library that carries the name of a system DLL the game uses and sits in the
game folder. Windows loads it instead of the system copy. It loads the real DLL and passes every
call on, and in the meantime it can change the game. These facts make the route work here:

* **The DLL slot is free.** The game imports `WINMM.dll` (joypad and CD music), `DDRAW.dll`,
  `DINPUT.dll` and `DSOUND.dll`. None of the four is on Windows' list of protected system DLLs,
  which always load from the system folder (checked on this PC, `KnownDLLs` in the registry;
  CONFIRMED as data).
  - The graphics wrapper (dgVoodoo2) takes the `DDRAW.dll` place in the same way; ours would take
    `WINMM.dll`.
  - `ADVAPI32`, `KERNEL32`, `USER32` and `GDI32` are protected. Calls to them are redirected as
    in the next points.
* **Fixed addresses.** The program always sits at 0x00400000, so a patch written for one address
  is right on every PC.
* **A writable import table.** Calls into protected DLLs (the registry, files) can be redirected
  by changing their entries in memory.
* **The DLL's own imports are two Phase 3 problems.** The same DLL can answer the CD-music commands
  (`mciSendStringA`) with music files, and feed the joypad calls (`joyGetPosEx`) from a modern pad.

New code is written in C and compiled as 32-bit. The developers' names give it a header of routine
and variable addresses, generated from the COFF symbols. `NC.EXE` itself stays byte for byte the
user's copy, and each patch can be switched off in a settings file. **CONFIRMED by running
(2026-12-06, [PROXY.md](PROXY.md)):** the game loads our `WINMM.dll` from its folder, and the DLL
can redirect entries of the program's import table in memory before the game's own code runs (a
registry log, hooked that way, saw every registry call). Patches to the code itself are not tried
yet.

**Route 2 (fallback): a patched copy of `NC.EXE`.** A build script:
* copies the user's program, checked by its hash;
* writes byte patches, each after checking the original bytes;
* puts new code in an added section (the header has room for 10).

There are no large code caves inside the code section. The gaps between routines are 2,035 runs of
6 to 15 filler bytes (21,609 bytes in all): enough for a jump, not for code.

**Graphics: a wrapper.** dgVoodoo2 (2.87.6, in `tools/`) translates DirectX 5 to today's Direct3D
11/12; Windows' own DirectDraw is the comparison. HYPOTHESIS until Phase 3: the wrapper's
video-memory setting keeps the reported memory under 2 GB, and so avoids R04 even before our code
fix.

**Linux:** the same files under Wine or Proton (Wine's DirectDraw, or dgVoodoo2 on top of it),
started by a one-click launcher. This is a compatibility layer, and the documents will say so
(brief, Phase 3).

**Data:** converters in `tools/` read the user's own console discs and ROM and write PC-format
files into the built game folder. Git holds the converters, the patch sources and the build scripts,
never game data.

## 7. Risks and open questions (Phase 3 settles them)

| # | Question | What is known | Status |
|---|---|---|---|
| 1 | Does 1.0 start on Windows 10/11 at all? | Players run the PC version today with a wrapper, `-D3D` or a frame limiter ([BUG_LIST.md](BUG_LIST.md) section 7) | HYPOTHESIS |
| 2 | `GetDXVersion` probes for DirectX by loading DLLs (three tests). Could it misjudge today's Windows? | The calls are in the code. A patch can skip the probe | calls CONFIRMED in code; the outcome HYPOTHESIS |
| 3 | The video player uses a second thread: `LS_PlayMovie` starts a loader thread (`LoadData`), and `DcompressAnim` suspends and resumes it. Suspending a thread at an arbitrary point can hang a program on a multi-core PC | The game creates no other thread (the movie player's is the only `CreateThread` call). The planned PS1 video path replaces this player anyway | threads CONFIRMED in code; a hang HYPOTHESIS |
| 4 | 16-bit display modes | Windows 8 and later emulate them; the wrapper draws in its own format | HYPOTHESIS |
| 5 | Video memory of 2 GB or more rejects every mode (R04) | The fix is known | CONFIRMED in code |
| 6 | Settings and saves without administrator rights (R05) | `HKLM` and the install folder | CONFIRMED in code; what Windows does: HYPOTHESIS |
| 7 | The subtract blend (B35) under Direct3D 5 | DirectX 5 has no subtract mode: an approximation, or a change on the wrapper's side | HYPOTHESIS |
| 8 | Higher frame rates | 17 routines step once per drawn frame (B26). Above 30 fps needs a fixed 30 Hz game step with interpolated drawing (Phase 6) | effort HYPOTHESIS |
| 9 | 2-player co-op | The game knows one hero, and any base would need deep changes. The PC base is the only one where they can be written in C against named routines (Phase 7) | feasibility HYPOTHESIS |

## 8. What approving this means

Approving this document settles two things: **the base program** (section 1) and **the patching
approach** (section 6, route 1 first). The Phase 2 report and the stop the brief asks for come
next.

If Phase 3 is then approved, its first steps would be:
1. the reference captures (moved there from Phase 1);
2. the unpatched 1.0, run on a copy under dgVoodoo2 and under Windows' own DirectDraw;
3. the proxy DLL with the first fixes: no-CD, music from files, per-user settings and saves, the
   frame cap.

## Tool

`tools/inventory/peinfo.py PATH [--names] [--caves N]` shows the layout of a Windows program for
patching. Read-only. It lists:
* the header and the flags;
* the sections with their free space, and the room for more section headers;
* the overlay and the debug data;
* the imports;
* with `--caves`, the filler runs in the code.
