# First look at the executables (Phase 0 observations)

These notes come from file headers and from text strings inside the programs. No
disassembly has been done yet (that is Phase 1). A **CONFIRMED** item means "this
string or header field is in the file". What it *means* stays a **HYPOTHESIS** until
we see the code that uses it.

## Windows `NC.EXE` (from `win_iso/DATA/NC.EXE`, the unmodified CD copy)

| Observation | Status |
|---|---|
| 32-bit x86 PE, GUI, image base `0x400000`, built 1997-12-04 17:45:07 UTC | CONFIRMED (pefile) |
| Compiled with Microsoft Visual C++ (runtime string "Microsoft Visual C++ Runtime Library"); 6 sections, one unnamed | CONFIRMED |
| Static imports: DDRAW, DINPUT, DSOUND, WINMM, ADVAPI32, USER32, GDI32, KERNEL32 | CONFIRMED |
| Requires DirectX 5.0 (error text asks for it) | CONFIRMED (string) |
| Contains "LibSys" markers: `(LibSys Tools)`, `Libsys3D Error`, `LIBSYS`, `Libsys2`, `LIBSYS Error (DEBUG)` | CONFIRMED (strings). This is Kalisto's engine. |
| Kalisto bitmap format name `KALISTO_BMAP` | CONFIRMED (string) |
| **Glide (3dfx) renderer**, loaded at runtime: "Missing `_grGlideGetState@4`" etc. and the source path `D:\berlin\3dfx\Fxtext.cpp` | CONFIRMED (strings); runtime loading of `glide2x.dll` is a HYPOTHESIS. **Correction 2026-12-05**: the Glide start-up routine is never called, so the 1.0 program does not use Glide ([pc-system.md](pc-system.md)) |
| **PowerVR SGL renderer**, loaded at runtime: "Missing `sgl_get_versions`" | CONFIRMED (string) |
| **Direct3D renderer**: many `D3D …` error messages, `InitDirect3D`, `-D3D` | CONFIRMED (strings) |
| Per-card tweaks in `NCSETUP.INI` (PowerVR, 3DFX, Exxtreme, Mystique, RagePRO, Riva128: ZBuffer and Animations) | CONFIRMED (file) |
| Music through **MCI CD audio**: `open cdaudio wait`, `set cdaudio time format milliseconds`, `setaudio cdaudio volume to %d` | CONFIRMED (strings). On modern Windows this needs a CD-audio replacement (Phase 3) |
| JPEG decoding with IJG libjpeg ("Copyright (C) 1996, Thomas G. Lane") | CONFIRMED (string) |
| "Bad fast file version in %s": a packed-resource ("fast file") reader | CONFIRMED (string); what it reads is unknown |
| **Cheat system**: `make_cheat_on`, `set_cheat_on_off`, `clear_all_cheat`, `list_cheat` (MSVC-decorated symbol names) | CONFIRMED (strings); unused-content lead for Phase 1 |
| Debug leftovers: "Off : Debug", "[RETRY == Debug]", "In order to debug, Windows must be set in 16 bit", IMAGEHLP stack-walk messages | CONFIRMED (strings) |
| Internal project path `D:\berlin\…`. "berlin" might be an internal codename | path CONFIRMED, meaning HYPOTHESIS |

### LibSys file paths

The CD build contains paths such as `CDROM%d:>DATA>MAP0>Map0.001` and `CDROM%d:>crh>`.
**HYPOTHESIS:** LibSys uses its own path syntax: a *device* prefix (`CDROM0:`, `.` = current
folder) and **`>` as the folder separator**, translated to Windows paths
(`"%s\\%s"` appears right after these strings). Confirm in Phase 1 by finding the path
translation function.

### Video file names

`go.crh`, `end.crh`, `int.crh`, `act.crh` are stored next to a `" Map X%d Y%d"` format
string.

## PlayStation (`ps1_usa`)

| Observation | Status |
|---|---|
| `SLUS_005.82` is a PS-X EXE: load address `0x80010000`, entry `0x80010850`, 24 KB of code, stack `0x801FFF00` | CONFIRMED |
| Six more PS-X EXEs on the disc: `PSX.EXE`, `PSX2.EXE`, `STREAM1/2/3.EXE`, `CREDITS.EXE` | CONFIRMED |
| The small boot EXE loads the bigger ones (overlay/multi-EXE design) | HYPOTHESIS |
| Built with Sony Psy-Q libraries (`$Id: sys.c,v 1.126 1996/09/13 …`, `bios.c` 1996, `intr.c` 1995) | CONFIRMED (strings) |
| Few readable strings (651 in `PSX2.EXE`), so UI text is probably stored as data or graphics | HYPOTHESIS |

### PlayStation regional builds

| Region | Boot program | `PSX2.EXE` size | Program dates | Status |
|---|---|---:|---|---|
| Europe | `SCES_005.82` (20 KB) | 497,664 | 1997-09-15 | CONFIRMED |
| Germany | `SCES_006.84` (20 KB) | 497,664 (59% of bytes differ from Europe) | 1997-09-15 | CONFIRMED |
| USA | `SLUS_005.82` (26 KB) | 489,472 | 1997-09-26 | CONFIRMED |
| Japan | `SIPS_600.27` (22 KB) | 495,616 | 1998-01-16 / 01-23 | CONFIRMED |

All four contain the same English interface strings in `PSX2.EXE`. The German `PSX2.EXE` was
rebuilt from changed source (or settings), not hex-patched: same size, but differences spread
through the file (HYPOTHESIS for the why; check by diffing the disassembly in Phase 1).

## Nintendo 64 (`n64_usa`)

| Observation | Status |
|---|---|
| Entry point `0x80000400`, CIC-6102, 128 Mbit | CONFIRMED |
| Loader stage strings: `LOAD_HERO`, `LOAD_ITEMS`, `LOAD_TEXTURE_ANM`, `LOAD_FOG`, `LOAD_SOUND`, `LOAD_MOTION`, `LOAD_OBJECT`, `LOAD_ENMY` | CONFIRMED (strings). Likely the order in which a level is loaded (HYPOTHESIS) |
| Credits text naming Kalisto Technologies and Activision, Inc. | CONFIRMED (strings) |

## Cross-version facts

* PS1 and PC use **the same level file naming and set structure** (22 slots MAP0–MAP21, 1–3
  sets of 4 files). PS1 files are about 2× larger. CONFIRMED (file lists, see INVENTORY §5).
* PS1 and PC use **the same music master** (bit-identical audio). CONFIRMED (`audiomatch.py`).
* Release order by build dates: PS1 disc mastered 1997-09-27; PC `NC.EXE` built 1997-12-04.
  The N64 build date is not known yet.
