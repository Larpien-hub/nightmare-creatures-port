# Inventory: what is in the source archives (Phase 0)

Written 2026-11-30, then updated the same day when the user added three regional PS1 discs
and PS1 BIOS dumps. Every statement is labelled:

* **CONFIRMED**: verified by a tool run or a byte comparison in this project (the tool is named).
* **HYPOTHESIS**: an interpretation that still needs testing (usually in Phase 1).

All tools are in `tools/` and must be run from the project root with the project venv:
`.venv\Scripts\python.exe -I tools\...`.

---

## 1. Short answer: which versions exist?

| ID | Platform | Region / serial | Dump quality |
|---|---|---|---|
| `ps1_usa` | **PlayStation** CD (26 tracks, one BIN per track) | **USA / NTSC-U**, `SLUS-00582` | Data track **= Redump**. Audio not checked against Redump. **CONFIRMED** |
| `ps1_eur` | **PlayStation** CD (11 tracks, single BIN) | **Europe / PAL**, `SCES-00582` | Data track **= Redump**. **CONFIRMED** |
| `ps1_ger` | **PlayStation** CD (11 tracks, single BIN) | **Germany / PAL**, `SCES-00684` | Data track **= Redump**. **CONFIRMED** |
| `ps1_jpn` | **PlayStation** CD (11 tracks, single BIN) | **Japan / NTSC-J**, `SIPS-60027` | Data track **= Redump**. **CONFIRMED** |
| `n64_usa` | **Nintendo 64** cartridge (`.z64`, 128 Mbit) | **USA / NTSC**, `NNCE`, version 1.0 | **Whole ROM = No-Intro**. **CONFIRMED** |
| `win_iso` | **Windows 95** CD (25 tracks, single BIN), Activision "Version=1.0" | English | Image **rebuilt in 2011**. Files intact, CD-audio ripped with jitter, cue points wrong (§4.6). **CONFIRMED** |
| `ps1_bios` | 4 PlayStation BIOS images (for emulators, not a game version) | USA ×2, Europe, Japan | **All 4 = known-good reference dumps** (§8). **CONFIRMED** |

### What is still missing

| Missing | Status |
|---|---|
| Other PS1 releases | **None.** The Redump database lists exactly USA, Europe, Germany and Japan for this game, and all four are now here. |
| N64 outside the USA | No-Intro lists **only** the USA cartridge. Nothing to add. |
| Other Windows releases / languages | Unknown; not checkable (redump.org refused connections). |
| Official patches, fix packs, manual scans, soundtrack, extras | **None** in the archives. The PC CD's WinHelp files are the only manual. |

All three platforms named in the plan are present (PS1, N64, Windows), and **every known PS1
regional variant is present**, including the German and Japanese discs needed for Phase 4.

### Languages

| Version | Evidence | Status |
|---|---|---|
| PS1 USA / Europe / Germany / Japan | All four main programs (`PSX2.EXE`) contain the same English interface strings ("Continue", "Difficulty : Hard", "GAME PAUSED"). No German, French, Spanish or Italian strings found in the code. | English strings CONFIRMED. Whether menus are translated (e.g. text drawn from pictures) is **unknown until Phase 1** |
| PS1 Japan | `LOADING.TIM` and `CREDITS.TIM` differ from the other regions (14–24% of bytes) | Japanese text in these pictures: HYPOTHESIS |
| PS1 Germany | `SCEE.TIM` (legal screen) and `CREDITS.TIM` differ from Europe | German text in these pictures: HYPOTHESIS |
| N64 | English credits strings | English CONFIRMED |
| Windows | installer `Language=0009` (English), English messages in `NC.EXE` | English CONFIRMED |

---

## 2. The source copies

The project works from the author's own copies of each version: disc images, a cartridge dump
and PS1 BIOS dumps for the emulator captures. They are unpacked into `originals/media/<ID>/`,
kept read-only and hashed in a local hash list that is not published.
`tools/inventory/hashtree.py` makes and checks such a list for your own copies.

---

## 3. Reference hashes (identification)

Source: libretro mirrors of the Redump and No-Intro databases (DAT version 2026-11-14) and
libretro `System.dat` for the BIOS files. These mirrors list only **track 1** of PS1 discs, so
PS1 audio tracks are not verified against Redump. Per-track hashes are produced with
`cdimage.py info --hash-tracks`, which rebuilds Redump's track split from a single BIN.

| Item | CRC32 | SHA-1 | Result |
|---|---|---|---|
| PS1 USA track 1 (212,841,888 B) | `FA2CA7B0` | `67D9FB2A…F125` | = Redump SLUS-00582 **CONFIRMED** |
| PS1 Europe track 1 (208,375,440 B) | `71E41174` | `920F1BC3…0544` | = Redump SCES-00582 **CONFIRMED** |
| PS1 Germany track 1 (208,375,440 B) | `65EF371E` | `EBC7EBF6…FD7D` | = Redump SCES-00684 **CONFIRMED** |
| PS1 Japan track 1 (248,070,144 B) | `3E0F4826` | `FFC2B7B7…AD09` | = Redump SIPS-60027 **CONFIRMED** |
| N64 ROM (16,777,216 B) | `6A1EB795` | `BEA6C21B…EEA8` | = No-Intro "Nightmare Creatures (USA)" **CONFIRMED** |
| PC CD BIN (715,372,560 B) | `3CEC621D` | in the local hash list | no reference available |
| BIOS ×4 | see §8 | | = libretro `System.dat` **CONFIRMED** |

Full MD5/SHA-1 values are in the local hash list (not published).

---

## 4. Each version in detail

### 4.1 `ps1_usa`: PlayStation, USA

Tool: `tools/disc/cdimage.py extract`; output in `work/ps1_usa/disc/`. (**CONFIRMED**)

* License "Sony Computer Entertainment America"; boots `SLUS_005.82` ("for North America area").
* Data track: 90,494 sectors in Mode 2 XA (88,939 Form 1 + 1,555 Form 2); **0 sync, address or EDC errors**.
* File dates 1997-08-05 … 1997-09-26; volume created 1997-09-27.
* 276 directory entries: 251 files plus 25 CD-audio "shortcuts" in `PCMS/` that name the audio tracks.
* Only unused sectors: the normal 150 empty sectors at the end of the data track. **No hidden data.**

| Path | What |
|---|---|
| `SYSTEM.CNF`, `SLUS_005.82` (26 KB) | boot config and a small boot program (HYPOTHESIS: loads the others) |
| `PSX.EXE`, `PSX2.EXE` (489 KB), `STREAM1/2/3.EXE`, `CREDITS.EXE` | PS1 programs (HYPOTHESIS: `PSX2.EXE` = main game, `STREAM*` = video players); Psy-Q SDK 1995–96 |
| `CARDWARN.TIM`, `LOADING.TIM`, `CREDITS.TIM` | 640×256, 320×256, 960×512 16-bit pictures |
| `MAP0/`…`MAP10/` | 22 level slots (§5) |
| `MOVY/ACTI.STR`, `NITEDEF.STR`, `NCEND.STR`, `OVER.STR` | STR videos, stored as raw sectors (lossless) |
| `PCMS/*` | not files: CDDA entries `GOTHIK1–5`, `BOSS1–4`, `END1–15`, `3MIN.DMY` (= tracks 2–26) |

### 4.2 `ps1_eur`: PlayStation, Europe (SCES-00582)

(**CONFIRMED**, same tool; output `work/ps1_eur/disc/`)

* License "Sony Computer Entertainment Europe"; boots `SCES_005.82` ("for Europe area").
* Data track: 88,595 sectors (87,179 Form 1 + 1,416 Form 2); **0 errors**. 262 files in 13 folders.
* Volume date **1996-09-05**, but that is *not* the build date: it equals the oldest directory entry
  (`PCMS/3MIN.DMY`), so the mastering software reused an old project date (HYPOTHESIS for the why). Program
  files are dated **1997-09-15**; the newest file is dated 1997-11-20.
* Extra files: `SCEE.TIM`, `WARNING.TIM` (Sony Europe screens). No `ACTI.STR` (Activision logo video).
* Audio: 10 tracks (`GOTHIK1–5`, `BOSS1–4`, `3MIN.DMY`). **No `END` stingers.**

### 4.3 `ps1_ger`: PlayStation, Germany (SCES-00684)

(**CONFIRMED**, output `work/ps1_ger/disc/`)

* The **European master with edited files**: identical layout, file list, track list, sector counts and
  volume date. Boots `SCES_006.84`. Program files dated 1997-09-15.
* What differs from Europe is in §6.2 (main program rebuilt, small level-data edits, 2 pictures).
* Music: the same as Europe, with the audio shifted by ~12 samples (a different pressing).

### 4.4 `ps1_jpn`: PlayStation, Japan (SIPS-60027)

(**CONFIRMED**, output `work/ps1_jpn/disc/`)

* License "Sony Computer Entertainment Inc."; boots `SIPS_600.27` ("for Japan area").
* Data track: 105,472 sectors (102,193 Form 1 + **3,279 Form 2**); **0 errors**. 261 files.
* **The newest build:** volume 1998-01-14, programs dated **1998-01-16 … 1998-01-23** (USA programs:
  1997-09-26). A later build may include fixes (Phase 2 will check).
* Extra file `SCEI.TIM` (Sony Japan screen). No `ACTI.STR`, `SCEE.TIM` or `WARNING.TIM`.
* **Intro video `NITEDEF.STR` is 3× bigger** (90.8 MB vs 29.7 MB): different / longer intro.
* Audio: 10 tracks; the five main themes are **shortened edits**, boss themes as in Europe, no `END` stingers.

### 4.5 `n64_usa`: Nintendo 64, USA

Tool: `tools/inventory/n64rom.py`. (**CONFIRMED**)

| Field | Value |
|---|---|
| Internal name / code | `NIGHTMARE CREATURES` / `NNCE` (N = cartridge, NC = game, E = North America), version 0 |
| Size, byte order | 16,777,216 bytes = 128 Mbit, `.z64` big-endian |
| Boot chip | CIC-6102 (boot-code CRC32 `0x90BB6CB5`) |
| Header checksums | CRC1 `0x2857674D`, CRC2 `0xCC4337DA`, recomputed and **match** |
| Credits strings | "Kalisto Technologies.", "Activision, Inc." |
| Interesting strings | loader stages `LOAD_HERO`, `LOAD_ENMY`, `LOAD_MOTION`, `LOAD_TEXTURE_ANM`, `LOAD_FOG`, `LOAD_SOUND` … |

A cartridge has no file system; the game keeps its own file directory (decoded 2026-12-01:
`docs/formats/n64.md`, tool `tools/formats/n64_rom.py`): 2,198 files, almost all RS-packed, the levels
in the PS1 format but big-endian, plus an N64-only level 22.

### 4.6 `win_iso`: Windows CD (Activision)

Tool: `tools/disc/cdimage.py extract`; output `work/win_iso/disc/`. (**CONFIRMED**)

* Volume `NC_PC`, **created 2011-11-17**, files dated 1996-07 … 1997-12-04, so a **2011 rebuild**, not a
  sector copy of the pressed CD. Mode 1 data track: 82,771 sectors, **0 errors**. 1,290 files, 27 folders, no Joliet.

| Folder | Files | Size | What |
|---|---:|---:|---|
| `/` | 2 | 28 KB | `AUTORUN.INF` (runs `Setup.exe`; menu: help, DirectX, registration), `SETUP.EXE` |
| `DATA/` | 527 | 73 MB | the game: `NC.EXE`, `NCSETUP.EXE`, `NCSETUP.INI`, `MAP0–10/`, `PIC/` (22 JPEG 640×480), `WAV/` (266 sounds) |
| `CRH/` | 4 | 51 MB | videos, unknown "CRH" format (§7) |
| `INSTALL/` | 21 | 6.3 MB | InstallShield 5.1 installer (§4.8) |
| `DIRECTX/` | 639 | 32 MB | Microsoft **DirectX 5.0** redistributable (DLL version 4.05.00.0155) |
| `SPLASH/` | 83 | 4.6 MB | autorun launcher and `register.exe` (65 BMPs, 6 WAVs) |
| `HELP/` | 14 | 0.5 MB | WinHelp manuals (`.HLP`, which Windows 10 cannot open natively) |

* **`NC.EXE`**: 32-bit x86, built **1997-12-04 17:45:07 UTC**, Microsoft Visual C++; imports DDRAW, DINPUT,
  DSOUND, WINMM, ADVAPI32 …; asks for DirectX 5. Details: [engine/first-look.md](engine/first-look.md).
* Setup data: `DATA.TAG` Company=Activision, Version=1.0; `value.shl` Language=0009 (English);
  `NCSETUP.INI` holds per-3D-card settings; registry key `HKLM\SOFTWARE\Activision\Nightmare Creatures`.
* **Music: tracks 2–25 = the USA PS1 master** (bit-identical audio, `END` stingers included), but the
  rip has **jitter** (alignment wanders −5…+4 samples) and the cue points are **~1.84 s late** from track 3 on.
  The PS1 discs are the clean source of the music.

### 4.8 Nested archives

| Item | Result |
|---|---|
| all four PS1 discs, PC CD | fully extracted: files, audio tracks, system area, orphan-sector scan **CONFIRMED** |
| `INSTALL/DATA1.CAB` (InstallShield 5.1) | contains **no files** (one placeholder): the installer copies `DATA/` directly |
| `INSTALL/_SYS1.CAB` | 4 InstallShield runtime files, extracted with exact sizes |
| `INSTALL/_USER1.CAB` | `value.shl` (language/version) plus 4 placeholders |
| `INSTALL/_INST32I.EX_` | **not extracted, on purpose**: InstallShield engine in an older compression (`2A AB 79 D8`), no game content |
| `DIRECTX/*` | not unpacked: Microsoft redistributable, no game content |
| N64 ROM | verified; internal layout is Phase 1 |
| PS1 discs | **no nested archives** (only PS1 programs, TIM pictures and Kalisto-format data) |

---

## 5. Level slots (same layout in every version)

(**CONFIRMED** from the file lists.) Each level `MAPn` is stored as up to three "sets" of four files
(`.001–.004`, `.005–.008`, `.009–.012`); folder `MAPk` holds levels `2k` and `2k+1`. **All four PS1
regions and the PC version have exactly the same 22 slots and set pattern:**

| Level file | Sets |
|---|:-:|
| MAP0 – MAP14 | 3 |
| MAP15 – MAP18 | 2 |
| MAP19 | 3 |
| MAP20 | 2 |
| MAP21 | 1 |

* PS1 level files are about **2× the size** of the PC ones.
* **Open questions for Phase 1:** what the sets are, how many slots the game uses, and why the USA level
  files differ so much from the other regions (§6.1).

---

## 6. Differences between the PS1 regions

Tools: `tools/inventory/comparetrees.py` (identical or not, per file; table in
`hashes/compare_ps1_regions.tsv`) and `tools/inventory/bytediff.py` (how many bytes differ; raw video
sectors compared by payload only, because every raw sector header contains its own disc address).

### 6.1 Overview (**CONFIRMED** byte statistics)

| Pair | Identical files | Different | Notes |
|---|---:|---:|---|
| Europe vs Germany | 127 | 124 | small, targeted edits (§6.2) |
| USA vs Europe | 2 | 247 | **all level files differ a lot** (20–97% of bytes, often at equal size); the 3 shared videos are identical |
| Europe vs Japan | 60 | 189 | Japan shares the `.002`/`.006`/`.010` level files with Europe exactly |

The USA–Europe level-file difference was answered on 2026-12-01 (`docs/formats/regional-levels.md`): both,
an older directory layout that shifts every link (hence the byte differences) and real content changes
(objects, sectors, start points, the zombie model); Japan = Europe re-encoded plus a few fixes. The
`.002/.006/.010` files (about 430 KB on PS1, 4 KB on PC) are **sound banks** (CONFIRMED 2026-12-01,
`docs/formats/sound-banks.md`): the PS1 keeps the samples in them, the PC only the list. The USA banks
differ by a checksum field and two extra footstep sounds; the sample data is identical in all regions.

### 6.2 The German edit (Europe → Germany)

| What changed | How much | Interpretation |
|---|---|---|
| `PSX2.EXE` (main program) | 59% of bytes, same size | **rebuilt**: a code change (CONFIRMED that it differs). Read 2026-12-04: blood colour cut to its green part (black blood), no band behind the menu text, two Sony library routines (`docs/engine/versions.md` "Germany against Europe") |
| `PSX.EXE` | 2 bytes | small patch (HYPOTHESIS: file name / region flag) |
| Every level's `.001/.005/.009` | 2–3 bytes at offset 12 | the checksum of the changed `.004` (CONFIRMED 2026-12-04, `docs/formats/level-files.md` header) |
| Every level's `.004/.008/.012` | 8–14 bytes near the end | the hero's `Perso` +0x2FC and a few palette-table words; HYPOTHESIS: values left by re-saving the levels, not content (`docs/engine/versions.md` "Germany against Europe"; the blood colour is in the program instead) |
| Level `MAP1` (`.001/.005/.009`) | ~10,860 bytes (1.1%) each | real content change in one level (HYPOTHESIS: textures with blood or heads) |
| `MAP2.007` | 2 bytes | unknown |
| `SCEE.TIM`, `CREDITS.TIM` | 7.4% / 0.5% | German legal screen and credits (HYPOTHESIS) |
| Videos, `STREAM*.EXE`, `CREDITS.EXE`, other pictures, music | **identical** | |

The project brief expects the German version to have black blood; this list shows *where* to look (Phase 1/4).

### 6.3 Region-specific files

| File | USA | Europe | Germany | Japan |
|---|:-:|:-:|:-:|:-:|
| Boot program | `SLUS_005.82` | `SCES_005.82` | `SCES_006.84` | `SIPS_600.27` |
| `MOVY/ACTI.STR` (Activision logo) | yes | – | – | – |
| `SCEE.TIM`, `WARNING.TIM` | – | yes | yes | – |
| `SCEI.TIM` | – | – | – | yes |
| `PCMS/END1–15` (15 short stingers) | yes | – | – | – |
| Main program `PSX2.EXE` size | 489,472 | 497,664 | 497,664 | 495,616 |
| Program build date | 1997-09-26 | 1997-09-15 | 1997-09-15 | 1998-01-16/23 |

### 6.4 Music across versions (`tools/disc/audiomatch.py`)

| Track | USA PS1 | Europe | Germany | Japan | Windows |
|---|---|---|---|---|---|
| `GOTHIK1–4` | 6:30–6:46 | **same recording** as USA | = Europe | **shortened edits** (5:52–6:09) | = USA (jittery rip) |
| `GOTHIK5` | **3:16 cut** | **full 6:22** | = Europe | 5:45 edit | = USA |
| `BOSS1–4` | own master/mix | one master | = Europe | = Europe (bit-identical) | = USA |
| `END1–15` | 15 stingers (11–15 s) | – | – | – | = USA |
| `3MIN.DMY` | 3:00 silence | 3:00 silence | 3:00 silence | 3:00 silence | – |

* Same-recording results are **CONFIRMED** (bit-identical audio at a constant lag; dumps differ only by
  small sample offsets: Europe ~94 samples vs USA, Germany ~12 samples vs Europe).
* USA vs Europe boss themes are *not* bit-identical; their loudness curves correlate at r = 0.82–0.93, so
  they are probably the same compositions in a different master or mix (HYPOTHESIS, to confirm by listening).
* **N64**: no CD audio; nine FastTracker 2 songs on the cartridge (`GOTHIK1B–4B`, `BONUS`, `BOSS1–4`):
  own edits of the same compositions (same key and octave as the CD tracks except `GOTHIK4B`, a
  semitone higher), and `BONUS` an N64-only piece in place of `GOTHIK5` (CONFIRMED by measurement,
  `docs/formats/n64-sound.md`).
* The Europe disc's pregaps contain the last ~8 samples of the previous song (offset artifact). Not extra content.

---

## 7. Videos

| Video | USA PS1 | Europe / Germany | Japan | Windows (`CRH/`) | Probably (HYPOTHESIS, from names) |
|---|---|---|---|---|---|
| Activision logo | `ACTI.STR` 4.6 MB | – | – | `ACT.CRH` 7.4 MB | publisher logo |
| Intro | `NITEDEF.STR` 29.7 MB | same content as USA | **90.8 MB, different** | `INT.CRH` 28.4 MB | intro |
| Ending | `NCEND.STR` 13.8 MB | same as USA | last ~12% differs | `END.CRH` 11.5 MB | ending |
| Game over | `OVER.STR` 2.8 MB | same as USA | same as Europe | `GO.CRH` 4.0 MB | game over |

The N64 cartridge has no FMV files that we know of (Phase 1 will check). **Decoded 2026-12-01**
(`docs/formats/videos.md`): CRH is Kalisto's own codec (320 × 240, 15 fps, 22,050 Hz stereo sound),
STR is Sony's MDEC + XA. Same footage on PC and PS1; the Japanese intro adds a ~3-minute illustrated
prologue and Japanese subtitles; the PC game-over clip lacks the PS1's white flash. The "different"
Japanese ending is only its final title card.

---

## 8. PlayStation BIOS dumps (`ps1_bios`)

All four files are 524,288 bytes and **match the known-good reference dumps** in libretro `System.dat`
(CRC32, MD5, SHA-1). The version strings were read from inside each file. **CONFIRMED**

| File | Version string inside | Region | Emulator use |
|---|---|---|---|
| `SCPH1001.BIN` | System ROM Version 2.2 12/04/95 **A** | America | USA disc |
| `scph5501.bin` | System ROM Version 3.0 11/18/96 **A** | America | USA disc |
| `scph5502.bin` | System ROM Version 3.0 01/06/97 **E** | Europe | Europe and Germany discs |
| `scph5500.bin` | System ROM Version 3.0 09/09/96 **J** | Japan | Japan disc |

BIOS images are Sony firmware: they stay in `originals/` (not in git) and are never redistributed.

---

## 9. Where the extracted data is

| Path | What |
|---|---|
| `work/ps1_usa/disc/`, `work/ps1_eur/disc/`, `work/ps1_ger/disc/`, `work/ps1_jpn/disc/` | `fs/` (files), `audio/trackNN.wav`, `system_area.bin`, `listing.tsv`, `disc_info.json` |
| `work/win_iso/disc/` | same layout (`audio/track02–25.wav`) |
| `work/win_iso/installer_cabs/` | contents of the InstallShield cabinets |
| `originals/media/n64_usa/`, `originals/media/ps1_bios/` | used directly (no extraction needed) |

Hash manifests and surveys (text, kept in git) are in `docs/hashes/`: `work_<ID>_disc.tsv`,
`work_win_iso_installer_cabs.tsv`, `filetypes_<ID>.tsv`, `compare_ps1_regions.tsv`.
