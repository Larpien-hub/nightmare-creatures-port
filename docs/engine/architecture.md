# Engine architecture of the PC version (`NC.EXE`)

Source: the **COFF debug symbol table** that Kalisto left inside `NC.EXE` (8,103 symbols:
~3,060 function names, ~2,800 global-variable names, 471 source-file records). Extract it with
`tools/inventory/coffsyms.py` (output `work/ghidra/nc_pc/coff_symbols.tsv`) and apply it to
Ghidra with `tools/ghidra/ApplyCoffSymbols.java`.

Status: file and function **names are CONFIRMED** (they are in the file). What each module
*does* is inferred from its name: **HYPOTHESIS** until the code is read.

## Three layers

| Layer | Source folder (on the developers' PCs) | Role |
|---|---|---|
| Game | `D:/NC_cur/` (57 C files: `L_*.c`, `Main.c`, `S_camera.c`, `Creatdef.c`) | the game logic, apparently the same code as the PlayStation version |
| PC port layer | `D:/berlin/` (51 files) | Windows re-implementations of Sony's PS1 libraries plus the renderers |
| Engine library | `C:/Libsys2/High/` (25), `C:/Libsys2/Low/` (14), `C:/Libsys2/lsjpeg95/` | Kalisto's **LibSys 2**: files, memory, sound, timers, keyboard/mouse, palettes, image formats (PCX, TGA, GIF, IFF, JPEG) |

So the PC version is (HYPOTHESIS, strongly supported by the names) **the PS1 game code
compiled for Windows on top of an emulation of the PS1 libraries**. This matters for
Phase 2 (choice of base) and Phase 4 (porting PS1 behaviour into the PC build).
Phase 2 compared routines one by one (object scripts, triggers, controls, camera, combat): every
routine compared has a PS1 twin with the same logic and numbers (CONFIRMED for those routines; see
[versions.md](versions.md)). For the whole program the statement stays a strongly supported
HYPOTHESIS. It is the main reason the PC program was recommended as the base
([../BASE_ENGINE.md](../BASE_ENGINE.md)).

## Game modules (`D:/NC_cur/`)

| Area | Modules |
|---|---|
| Main loop, timing | `Main.c`, `L_vbl.c` (vertical blank = frame timing; key for Phase 6), `L_vars.c` |
| Levels and files | `L_ffcd.c` (level-file loading: `load_ffcd_file`, `load_ffcd_checksum`), `L_file.c`, `L_cdread.c`, `L_cdstrm.c`, `L_make.c`, `L_map.c`, `L_map2d.c`, `L_mapdis.c`, `L_tree.c` |
| 3D, display | `L_tmd.c` (**TMD = Sony's standard PS1 model format**), `L_disp.c`, `L_objdis.c`, `L_view.c`, `L_camera.c`, `S_camera.c`, `L_lgt.c` (lights), `L_efx.c` (effects), `L_bg.c`, `L_screen.c`, `L_tpclut.c` (texture pages and palettes) |
| Characters, enemies | `L_persos.c`, `L_people.c`, `Creatdef.c` (creature definitions), `L_animat.c`, `L_anm.c`, `L_interp.c` |
| Combat | `L_combat.c`, `L_cmb.c` (combos), `L_hfight.c`, `L_pfight.c`, `L_weapon.c`, `L_items.c` |
| World objects | `L_brkobj.c` / `L_brkwal.c` (breakable objects / walls), `L_board.c`, `L_col.c` (collision), `L_sph.c`, `L_grd.c`, `L_mov.c` |
| Sound | `L_cdsfx.c`, `L_gtsfx.c`, `L_sndmap.c` |
| Front end | `L_intro.c`, `L_menu.c`, `L_ingame.c`, `L_inf.c`, `L_print.c`, `L_pref.c` |
| Input, saves | `L_pads.c`, `L_paddle.c`, `L_card.c` (memory card, emulated on PC) |
| Other | `L_slfrun.c` (probably the self-running attract demo), `L_captur.c` (capture: debug feature?), `L_allocs.c` |

## PC port layer (`D:/berlin/`)

| Area | Files |
|---|---|
| PS1 library emulation | `high/Libgpu.cpp`, `high/Libgte.cpp`, `high/basic_gte.cpp`, `high/libapi.cpp`, `high/libcd.cpp`, `high/libpress.cpp` (PS1 MDEC video decoding), `high/libsnd.cpp`, `high/libspu.cpp`, `high/Libetc.cpp`, `high/Kernel.cpp`, `high/missing.cpp` |
| Renderers | Direct3D (`d3d/`), PowerVR (`pvr/`, `lib/lssgl.c`), 3dfx Glide (`3dfx/Fxtext.cpp`, `lib/Lsglidex.c`; compiled in but never called, CONFIRMED 2026-12-05, [pc-system.md](pc-system.md)), **software** (`pc/` + 21 assembly files in `./pc/Asm`: `pcmap*.asm`, `pcflat.asm` …) |
| Other | `Cache/memcache.cpp` (texture cache), `control/` (joystick, input), `ncmovie/` (`mymain.c`, `Stream.c`, `Uncomp.c`, `Ocp.c`, `Getbit.asm`: the CRH video player, CONFIRMED, `docs/formats/videos.md`), `high/playmovie.cpp`, `high/detail_level.cpp`, `high/local_text.cpp`, `high/CardText.cpp`, `Bn_nc_setup2.c`, `high/BN_setup.cpp` |

## How the symbol addresses were found (a correction)

The COFF standard stores a symbol's "value" as an offset inside its section, but this EXE
stores the full relative address (the section start is already included). The first
version of `coffsyms.py` added the section start twice, so every name landed 0x1000 bytes
too far (data names: 0xB6000 too far). The mistake was caught by checking names against the
strings their functions use (e.g. "open cdaudio wait" must be CD code); with the fix all
probes agree (`LSYS_InitCDSystem`, `FastFileInit`, `game_pause` …) and a data symbol sits
exactly on its string. `coffsyms.py` now detects the reading automatically (7,628 of 7,628
values fall inside their sections as relative addresses). Result in Ghidra: 3,063 named
functions, only 8 of 3,176 left unnamed. **CONFIRMED.** An earlier remark in this session
("`crunch_all_file` is not the unpacker") was based on the shifted names; with correct names
it turns out to be an empty function in the PC build, and the unpacker is `DecodeRS`.

## Function names worth following first

Addresses from the corrected Ghidra project (`work/ghidra/nc_pc/export/functions.tsv`).

| Function | Address | What it does / why |
|---|---|---|
| `load_level`, `load_global_level`, `load_all_ingame` | 0x00426450, 0x004264B0, 0x004263A0 | how a level is loaded |
| `load_ffcd_file` (1,880 bytes), `load_ffcd_fileHD` | 0x0041FF00, 0x0041F8D0 | level-file loading |
| `load_ffcd_checksum` | 0x0041FE90 | **CONFIRMED**: word-sum checksum of a loaded file, then `DecodeRS` if packed |
| `DecodeRS` | 0x00420670 | **CONFIRMED**: the RS LZ unpacker ([../formats/rs-compression.md](../formats/rs-compression.md)) |
| `crunch_all_file` | 0x00420660 | **CONFIRMED**: empty in the PC build |
| `get_clut_from_id`, `set_clut_from_id`, `make_free_clut`, `lock_vram_tpage` | 0x004432E0, 0x00443340, 0x00442260, 0x00442250 | texture palettes and pages |
| `clear_all_cheat`, `set_cheat_on`, `make_cheat_on`, `menu_check_cheat`, `check_cheat_txt` | 0x00436040, 0x004361B0, 0x00436370, 0x004364D0, 0x00438390 | cheat system (unused-content hunt) |
| `get_game_level_select`, `set_game_level_select` | 0x004345A0, 0x004345C0 | level select |
| `PSX_main` | 0x00444EC0 | the game's main routine (plays the intro video `go.crh` …) |
| `FastFileInit`, `LSYS_InitCDSystem`, `game_pause` | 0x0045D3D0, 0x0045A710, 0x00426AC0 | used to verify the symbol mapping |
