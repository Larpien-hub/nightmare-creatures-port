# Tools: what this machine has and what we still need

Checked 2026-11-30 on Windows 10 Home 22H2 (build 19045), Intel i7-4790, 16 GB RAM,
AMD Radeon RX 580 (4 GB) + Intel HD 4600, 354 GB free on E:.

## Already installed

| Tool | Version | Where | We use it for |
|---|---|---|---|
| Python | 3.15.0 (64-bit) | `C:\Python315` | all our tools |
| Project venv | numpy 2.5.5, pillow 13.0.0, pefile 2024.8.26 | `.venv\` (from `tools\requirements.txt`) | run tools with `.venv\Scripts\python.exe -I` |
| Git | 2.56.0 | on PATH | version control |
| 7-Zip | 26.00 (x64) | `C:\Program Files\7-Zip\7z.exe` (**not on PATH**) | unpacking archives |
| WinRAR | x86, with `UnRAR.exe` / `Rar.exe` | `C:\Program Files (x86)\WinRAR` | RAR files (none needed so far) |
| Visual Studio Build Tools 2026 | 18.10, MSVC 14.51, **x86 + x64 compilers**, Windows SDK 10.0.26100 | `C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools` | proxy DLL, hooks, injected C code (Phase 3+). In use since 2026-12-06: `port/build.py winmm` finds it with `vswhere` and compiles `port/build/WINMM.dll` ([PROXY.md](PROXY.md)); `port/build.py tools` compiles `tools/port/regprobe.c`, the sound recorder `tools/capture/loopback.c` and the scripted XInput stand-in `tools/port/fakepad.c` (`fakepad.dll`) ([PC_RUNS.md](PC_RUNS.md), section 1) |
| Java | Temurin JDK 21.0.8 | on PATH | **too old for Ghidra 12** (needs Java 25+; corrected 2026-11-30, the first version of this file wrongly said 21 was enough). Ghidra uses a portable JDK 25 instead (below) |
| ffmpeg / ffprobe | 9.0.2 full build | on PATH (winget) | audio/video conversion; window capture (`gfxcapture`: one window, even when covered; also `ddagrab`, `gdigrab`). No loopback sound input (DirectShow lists only the microphone), checked 2026-12-06, so the PC's sound is recorded by our own `loopback.exe` (WASAPI loopback, built with MSVC) and muxed in by ffmpeg |
| Node.js | 24.21.0 | on PATH | optional local web server for the viewers |
| .NET SDK | 6.0, 8.0, 9.0 | on PATH | optional |
| WSL 2 | Ubuntu 26.04.1 LTS (default user: root) | `wsl.exe` | Linux / Wine testing (Phase 3) |
| Wine (in WSL) | 10.0 (Ubuntu `wine`, `wine64` 10.0~repack-12ubuntu1), plus `mesa-utils` | Ubuntu in WSL; prefix `~/.wine-ncport` | the Linux runs ([LINUX.md](LINUX.md)); installed 2026-12-11, approved by the user, from Ubuntu's archive with apt's signature checks (LINUX.md section 5) |
| Chocolatey, winget | 2.7.4 / present | on PATH | installing tools |
| capstone | 5.0.7 in the venv (`tools/requirements.txt`); 5.0.9 in your per-user Python | `.venv` | disassembly from scripts |

Not found: Ghidra, any emulator, a hex editor with format templates, MinGW/GCC (not
needed, since MSVC is installed).

## Installed for Phase 1 (2026-11-30, approved by the user)

All portable, in `tools/third_party/` (git-ignored), downloaded from the official GitHub
releases by `tools/setup/get_third_party.sh`, each checked against GitHub's published SHA-256.
Re-create them on another PC with `bash tools/setup/get_third_party.sh`.

| Tool | Version | Folder | Notes |
|---|---|---|---|
| Ghidra | 12.2 | `ghidra_12.2_PUBLIC/` | run through `tools/ghidra/analyze.sh` (see the notes in that script) |
| ghidra_psx_ldr | build for 12.2 (2026-11-29) | `ghidra_12.2_PUBLIC/Ghidra/Extensions/` | PS1 executables (works headless through `analyze.sh`; used 2026-12-04 for `PSX2.EXE` USA, Europe and Japan, 2–3 minutes each). Its "PsyQ Signatures" step names the Sony library routines (`VSync`, `LoadImage`, …) from the library version stamped in the program: Japan (4.0) automatically, 522 names; Europe and USA (3.6, read as "360", for which it has no folder) only with `-preScript SetProgramOptions.java "Program Information:PsyQ Version=3611"` (575 / 576 names; "3610" gives the same). It also adds helper routines for the geometry coprocessor at 0x2000xxxx. The pad library (`libpad`) is not in its signatures. Switching the step off as an analysis option does not work |
| N64LoaderWV | build for 12.2 | same | N64 ROMs |
| Java (Temurin JDK) | 25.0.5.1 | `jdk/` | used only by Ghidra (the system Java 21 is too old) |
| DuckStation | latest (2026-11-26) | `duckstation/` | PS1 reference captures. Portable mode (its settings, BIOS copies and videos stay in its own folder), set up by `tools/capture/duckstation_setup.py` (2026-12-06); driven by `tools/capture/ps1_capture.py`; its GDB server (debugger over TCP, switched on only for the run) by `tools/capture/ps1_trace.py` (2026-12-12) |
| ares | v148 | `ares/` | N64 reference captures |
| ImHex | 1.38.1 | `imhex/` | hex editor with format patterns |
| dgVoodoo2 | 2.87.6 | `dgvoodoo2/` | DirectX 5 / Glide wrapper for running the PC version. Put into the test install `port/game/` by `tools/port/test_install.py wrapper dgvoodoo2` (2026-12-06) |

Not available as GitHub releases, so **not installed** (only needed later; DuckStation and
ares have debugging features of their own): **Project64**, **PCSX-Redux**.

## Originally requested for Phase 1

| # | Tool | Why we need it | Licence / where from |
|---|---|---|---|
| 1 | **Ghidra** (current release) | disassemble and decompile `NC.EXE` (x86), the PS1 programs (MIPS) and the N64 ROM (MIPS). Our main reverse-engineering tool. | free, open source (NSA); official GitHub releases |
| 1a | Ghidra extensions **ghidra_psx_ldr** (PS1) and an **N64 ROM loader** | load PS1 executables with Psy-Q library signatures; load N64 ROMs at the right addresses | free, open source; versions must match Ghidra |
| 2 | **PCSX-Redux** | PS1 emulator with a debugger, memory/VRAM viewer, breakpoints and Lua scripts. Can run with its free *OpenBIOS*, so no Sony BIOS is needed for debugging | free, open source |
| 3 | **DuckStation** | most accurate PS1 emulator, for reference screenshots and footage of all four regions | free; needs a PS1 BIOS (now provided, see below) |
| 4 | **ares** | accurate N64 emulator, for reference footage | free, open source |
| 5 | **Project64** (3.x / dev build) | N64 emulator with a debugger, for reverse engineering | free, open source |
| 6 | **dgVoodoo2** | runs the 1997 DirectX 5 / Glide renderers on Windows 10, so we can capture PC reference footage (also the likely Phase 3 graphics wrapper) | freeware (not open source) |
| 7 | **ImHex** | hex editor with a pattern language: we describe a file format once, and every field is highlighted and named. Very good for seeing format discoveries yourself | free, open source |

Python packages to add to the venv when the work needs them: `capstone` (disassembly),
`keystone-engine` (assembling code patches; needs checking on Python 3.15).

## Project videos (2026-12-19)

| Tool | Where | Note |
|---|---|---|
| `tools/video/make_video.py`, `story.py` | ffmpeg + Pillow (already installed) | the devlog and trailer ([video/README.md](video/README.md)) |
| Windows speech (System.Speech) | built in: Microsoft David / Zira | stand-in narration for drafts |
| ElevenLabs connector | the user's account (free tier, 10,000 credits a month) | narration and music; generated files saved under `work/video/` |

## Later or optional

| Tool | When | Note |
|---|---|---|
| jPSXdec | Phase 1, optional | reference decoder for PS1 STR video / XA audio, to check our own decoder |
| CD-audio replacement for the PC game's MCI music | Phase 3 | e.g. an open-source `winmm` wrapper that plays OGG files; choice made in Phase 3 |
| OBS Studio | optional | nicer capture than ffmpeg |
| Blender | optional | cross-check exported 3D models (our viewers run in the browser) |
| WinHelp viewer or `helpdeco` | optional | Windows 10 cannot open the PC manual's `.HLP` files |
| unshield | not needed | replaced by our `tools/inventory/iscab.py` |

## Things only you can provide (legal)

* ~~A PS1 BIOS~~: **provided 2026-11-30** (`originals/media/ps1_bios/`): SCPH-1001 and SCPH-5501
  (USA), SCPH-5502 (Europe), SCPH-5500 (Japan). All four match the known-good reference dumps, so
  DuckStation can run every regional disc (INVENTORY §8). They are Sony firmware: they stay out of git.
* ~~The Europe, Germany and Japan PS1 discs~~: **provided 2026-11-30**, all Redump-verified.
