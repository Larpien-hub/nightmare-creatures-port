# Quick save and quick load (Phase 8 step 5)

The game saves only at a level's start: its progress record (Phase 4/6 saves) holds the level,
the hero's items and health, nothing of the level in play. Step 5 adds a quick save anywhere in a
level: **F5 saves, F9 loads**, one slot, written to `quick.ncs` beside the game's saves
(`Saved Games\Nightmare Creatures`, or the game folder when that is not set up).

Switch: `[patches] quick_save=1`, **off by default** (Phase 8 rule: new things are switches).
Code: `port/src/winmm/qsave.c`; the registration of our own state in `patches.c`
(`apply_quick_save`); the sound clean-up in `mixer.c` (`ncp_mx_after_load`).

Nothing of Kalisto's logic is changed: the save is a copy of the memory the game's own code works
on, taken and written back at one safe point of its main loop.

## 1. What a level's state is (CONFIRMED by the symbol table and by runs)

The PC build keeps the PlayStation code's globals and a level pool; the system layer (`berlin`,
`Libsys2`: Direct3D, DirectSound, the films, files) keeps its own. The COFF symbol table
(`work/ghidra/nc_pc/coff_symbols.tsv`) gives each static variable its source file, so the ranges
can be told apart by address:

| Range | Content | In the snapshot |
|---|---|---|
| 0x4B6070-0x4C0158 | the game's tables (`_tmdname`, `_maplist`, texts, ... `_game_pref`, `_game_speed`) | yes ("game tables") |
| 0x4C0158-0x4D0A40 | registry names, video and sound settings, the films' decoder (`Getbit.asm`) | no |
| 0x4D0A40-0x4D0C84 | the game's variables: `_control`, the pool (`_memoryPC`), `_randcpt`, the clock (`_myCurrentTime`, `_calls`), `_level` | yes ("game variables") |
| 0x4D0C88-0x8E77BC | the key table, the software GTE, the Direct3D renderer and **its texture cache**, sound, the C runtime | no |
| 0x8E77C0-0x93B9E0 | the game's block: `_SCam`, `_game_sp`, `_game_back`, characters, objects, camera, items, ... `_inverse_pal` | yes ("game block") |
| 0x93B9E0- | Glide / PowerVR stubs, sound streams, `LSI_Var`, the C runtime heap | no |
| the level pool | `memoryPC` 0x4D0A54, block list `MMU_List` 0x933704 (block: +0 size with head, +0xC free-after, +0x18 next) | yes, up to the last used block's end |

Plus 46 regions of our own (the moved limit tables, the companion, parries, the Japan rules,
records, rumble, the demo replay, the moved sound voices): every variable of the DLL that changes
with play is registered by name (`ncp_qs_add`).

The pool's other users (LS_GetMem's callers outside the game) are all system layer: textures,
sound files, palettes. They are made at the level's start from the same files, so a load needs
none of them.

## 2. The safe point

`game_main_loop` (0x426610) calls `get_pad` (0x43C740) at 0x426A1B, at the end of each pass:
nothing of the frame is half done. Our hook there takes or writes back the snapshot, then calls
`get_pad` as before. The level start is told by the restart hook (`on_level_start`, 0x4265D7);
the next pass takes a *reference image* (the state as the level was laid out).

## 3. Loading in the same level start, another level start, another run

* **Same run and same level start**: everything is written back (plain copy, 0 ms).
* **Another level start** (after Restart Level, the level played again, or in a new run from
  the file): the system layer made its objects again, maybe at other addresses. A word the
  game keeps that points at one of them must stay as it is now. The rule: a word whose value
  differs between the save's reference image and the current one, *and* whose current reference
  value points at committed memory outside the program, the pool and our regions, is kept as it
  is now. Everything else is written back.
* **Refused**: another level; the pool at another address; the level's pool blocks laid out
  otherwise (their places and sizes are compared from the two reference images: a different
  extension list, for example).

The pool is now asked for at 0x20000000 (`[limits] heap_mb`'s allocation; the system's choice if
that is taken), so it is at the same place in every run; the log says where ("memory pool: ... at").

After a load the sound is tidied (`ncp_mx_after_load`): looping sounds that were on at the save
start again, every other voice is let go. The game's menu sound plays after a save and after a
load (`[save] sound=0` turns it off).

## 4. The first try and the error it hit (CONFIRMED, run qs_a)

The first version copied the whole data section (0x4B6000-0x949730). Save and load worked and
the replay after the load matched the first pass, but 3 s later the game stopped with its own
error box: *Cache error: use of a removed texture*, from `D3D_LOCAL_TEXT::upload` under
`LOWCARD_UploadFrameTextures` / `DrawOTag`. The renderer's texture cache lives in the data section
too; the load had put back its list of 3 s earlier, which named textures it had since removed.
Hence the three ranges above (from qs_b on: no error in any run). The file write failed too:
`RtlCompressBuffer` answers STATUS_BUFFER_ALL_ZEROS (0x117) for an all-zero region, which counted
as a failure; such a region is now marked and stored as nothing.

## 5. Runs (2026-12-18)

| Run | What | Result |
|---|---|---|
| qs a | demos, save at frame 300, load at 600, whole data section | replay matched; error box 3 s after the load (above); file not written |
| qs b | the three ranges; load 3 times | 300 of 300 frames identical after each load (demo trace: hero, every character's position, health, phase, rand); no error |
| qs c, qs d | save in one run, load from the file in a new run | written (3.5 MB, 31-63 ms on a worker thread); after the load 345 of 345 frames identical to the frames after the save in the first run; 162 words differed between the two references and pointed at system memory, 8 of them kept as now (the others no longer held such a pointer and got the save's value) |
| qs e | Chelsea, new game: save at frame 300, Restart Level, load in the restarted level | hero back at 19210, -4, 11646 (as at the save); the zombie that had come up after the restart gone again (screen grabs); no error |
| qs f | Chelsea, new run, load the qs e file | hero at the saved place, no error |
| qs g | demos with the menu sound | replays still identical (the sound plays after the copy in both passes) |
| qs h | Chelsea with the sound recorded | peak −13 → −6 dB at the save: the menu sound plays (measured, not listened to) |

Timing: a save 0-16 ms on the game's thread (copy into memory), the file packed with LZNT1 and
written by a worker thread; a load 0-16 ms.

## 6. Limits and open points

* One slot. The CD music is not put back (the system layer plays it; it goes on as it was).
* **HYPOTHESIS**: every state that changes with play is in the three ranges, the pool and our
  regions. The demo replays after loads match frame by frame (characters, hero, random numbers),
  so nothing the logic reads was missed in those scenes; a state that only some scenes use (a
  boss's script, a lift, a film already seen) has not been tested yet.
* Not tried yet: a save while the pause menu is open (the keys are only read in the main loop's
  passes, so the pause menu's own loop never sees them), during the level's end, on a gamepad.
* Test aids (`[save]`): `test_save_at=N`, `test_load_at=M` (frames since the level start),
  `test_loads=K` (load K times), `test_load_after=S` (only after the S-th level start of the run),
  `test_survey=F` (at frame F, list the memory outside the snapshot that the game's words point at).
  Keys: `quick_save_key`, `quick_load_key` (Windows key codes, default 116 / 120 = F5 / F9).
