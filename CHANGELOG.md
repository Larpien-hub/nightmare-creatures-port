# Changelog

All notable changes to this project. Newest first.

## After Phase 8

### 2026-12-22: the Reduce cheat no longer crashes (B49)
- New patch `reduce_slots` (on; kept in Classic mode): the Reduce cheat (`CHICO`) crashed every
  level start on Windows NT and later ("Exception (C0000005) at address $42059F"). Its type look-up
  in `load_ffcd_file` read `[slot + 0x388]` of empty character slots, address 0x388, which Windows
  95/98 left readable. 14 bytes at 0x42059B now skip empty slots. CONFIRMED: runs "reduce b"
  (crash without it) and "reduce c" (Chelsea plays with it); proxytest 198 checks, 0 failed.
  Docs: BUG_LIST B49, PROXY.md, engine/cheats.md, engine/sound.md, PC_RUNS.md.

### 2026-12-22: the extras in the player installer
- The installer now builds every extra the developers' game folder has, from the player's own
  files: the partner hero in all levels (MAP0-20, MAP22), the recreated Manche Tube (MAP22 with
  its loading picture), the Crowley prototype (MAP23) and, with an optional PS1 Europe `.cue`
  (`/ps1eur=`), the six attract demos with their reach tables.
- How: `tools/port/make_recipes.py` describes each built file as COPY ranges of the player's
  original files plus our own bytes (204 files, 242 sources, 966,419 new bytes; packed level files
  described unpacked), LZMS-compressed into `port/installer/extras.bin` (543 KB, git-ignored),
  embedded by `build.py installer`. `port/installer/extras.c` checks every source and result by
  SHA-256, packs with a C copy of `tools/level/rs_pack.py` (byte-identical, CONFIRMED on MAP0.004,
  MAP0.008, MAP10.004 by `/rstest=`; about 1 s a file against minutes in Python) and replaces a
  level's files only when all of them came out right. Loading pictures drawn with GDI / GDI+.
- Audit: the long runs of new bytes are only in MAP22/23 (our sector data, up to 8,195 bytes);
  elsewhere at most 243 (the animation directory's new links); the demos are pure copies.
- CONFIRMED (2026-12-22): a fresh build with the Python tools equals `port/game` (284 of 284
  files); an install from the PC `.cue` + PS1 Europe `.cue` gives 272 of 272 level and demo files
  identical to it, in 19 s for the whole install; the game starts (demos and Manche Tube found,
  run `win_iso_installer_02`); uninstall removes it all. Not run by a person yet.

### 2026-12-22: player installer
- `port/installer/installer.c` + `installer.rc`, built by `port/build.py installer` into
  `port/build/NightmareCreaturesPort-Setup.exe` (one file, about 620 KB, no administrator rights).
  It carries only the port's own `WINMM.dll` and `ncport.ini`. From the player's CD, `.cue`/`.bin`
  or `.iso` image, or a folder with the CD's files, it copies the game and its films, checks that
  `NC.EXE` is 1.0 by SHA-256, writes the music as `MUSIC\trackNN.wav` (from an image, or from a
  CD drive by raw read), gets dgVoodoo2 2.87.6 from its official release (SHA-256 checked;
  unpacked with Windows' tar.exe; full screen, `stretched_ar`, `AppControlledScreenMode = false`,
  no watermark), and makes shortcuts. Uninstall removes what `ncport_files.txt` lists and keeps
  saves and settings. Command-line mode `/install` / `/uninstall` for tests.
- Music from the 2011 rebuild of the CD image: each song's first sound is measured around its
  track mark; when most marks are 100-160 sectors late, tracks 3-25 start 140 sectors earlier.
  CONFIRMED: 23 of 23 detected; the PS1 master's songs then begin 0.032 s into each file (tracks
  3, 8, 11, 24, 25 compared), and no track ends with the next song's start.
- CONFIRMED by test (2026-12-22): from the PC `.cue` image, 527 game files and 4 films identical to
  `docs/hashes/work_win_iso_disc.tsv`, 24 tracks, 19 s; the game starts from the new folder (port
  loaded, NC.EXE 1.0, 24 music files, 4 of 4 films, run `win_iso_installer_01`); from a folder;
  a wrong `NC.EXE` refused; the dgVoodoo2 download; shortcuts; uninstall (a file of the user's
  kept). Music from a physical CD drive: **not tested** (no drive here).
- `docs/PLAYER_GUIDE.md` (install, play, report, uninstall, known limits), a GitHub bug-report
  form (`.github/ISSUE_TEMPLATE/`), release notes `docs/releases/0.1.0.md`; the public README
  points players to the Releases page. `tools/port/run_game.py` takes another game folder from
  `NCPORT_GAME`. The snapshot scan reads `.yml` and `.rc` files too.

### 2026-12-22: public snapshot
- `docs/PUBLISH_CHECK.md`: read-only audit of all commits before publishing (no game data, no
  decompiled code, no personal details; the notes naming the private source copies must stay out).
- `LICENSE` (MIT, the project's own code and docs only) and `tools/publish/snapshot.py`, which
  exports HEAD to a folder outside the project, rewords or leaves out the source-copy notes, puts
  in a visitor README (`tools/publish/README_public.md`) and stops on any forbidden name or
  non-text file. First snapshot: `E:\Nightmare creatures Public`, 215 files, its own git
  repository with one commit; the DLL builds there and passes its 198 self-tests. Not pushed.
- `docs/video/scripts/too_fast_voiceover.md`: a voiceover script for the too_fast short.

### 2026-12-19: project videos
- `tools/video/story.py` (the script as data) and `tools/video/make_video.py` (ffmpeg + Pillow):
  a devlog of the whole project and a 2-minute trailer, built from the user's own captures, with
  narration, music, chapter cards, subtitles and chapter timestamps. Outputs stay in `work/video/`.
- `tools/video/anim.py`: animated vertical shorts from the game's own paintings, logo and sound effects (from the user's copy), with a quiet generated music bed or none (`--no-music`): `too_fast`.
- `tools/video/shorts.py`: free vertical shorts (no narration): `too_fast`, `dev_room`, `two_heroes`.
- `docs/video/README.md`: how they are made, what was generated (ElevenLabs narration and music
  on the user's account), and a draft YouTube description.

### 2026-12-19: Port Options page 8, "Modern Picture"
- Page 7 gets a tenth row, "Modern Picture", opening page 8 (menu 12, the PS1's first control
  page): Sprites (Original / Sharp, `[render] sharp_2d`) and HUD (Original / Wide,
  `[render] hud=edges`), both at once while our picture runs. "Set All To Original" clears them.
- Runs "pages 8a-b".

### 2026-12-18: sharp 2D and the HUD at a wide screen's edges (our renderer)
- `[render] sharp_2d=1` (off by default): with `render_d3d11`, the HUD, menu text and other
  sprites keep their texels crisp when drawn at 2-8x instead of blurring; the loading pictures
  too. 2D faces are told from 3D ones by their constant depth (32 captures checked).
- `[render] hud=edges` (off by default): with a wide video mode the HUD moves from the 4:3 area
  to the screen's edges while playing; centred text, pause and other menus stay where the game
  puts them (the pause flag and the menu number decide).
- Runs "menu watch", "hud a"-"hud d".

### 2026-12-18: Port Options page 7, "Modern Engine"
- A seventh Port Options page (menu 13, the PS1's second control page, never opened on the PC)
  with Phase 8's switches: Picture (Original / Modern), Blending (PC / PS1), Motion (Original /
  Smooth), Sound (Original / Modern / Surround), Quick Save, and **Set All To Original**, which
  puts every one back to the 1997 game. Rows that count from the next start say so; blending
  and surround change at once when the new renderer or mixer is running.
- Port Options rows on every page are centred again after a change: the game measures rows only
  when a menu opens, so longer texts grew to the right and a selected row could leave the screen.
- Fixed: Enhanced mode turned on the Phase 8 patches (renderer, mixer, quick save) and two test
  aids (`render_capture`, `tween_study`); they now keep their own `[patches]` lines.
- Runs "pages 7a-e", "mode enh2"; proxytest 194 checks.

## Phase 8 (done)

### 2026-12-18: the Phase 8 report
- `docs/PHASE8_REPORT.md`: steps 1-5 built behind switches (off by default), what the runs
  showed, what is left for a person to watch and hear, step 6 not started.

### 2026-12-18: quick save and quick load (Phase 8 step 5)
- `[patches] quick_save=1` (off by default): F5 saves anywhere in a level, F9 loads; one slot,
  `quick.ncs` beside the saves, packed and written by a worker thread. The snapshot is the game's
  own state (three data ranges told apart by the symbol table, the level pool, our registered
  variables), taken at the end of a main-loop pass; the system layer (textures, sound buffers,
  films) is left alone. Loads work after Restart Level and in a new run; refused for another level.
- The game's menu sound confirms a save or a load (`[save] sound=0` off). The level pool is now
  asked for at a fixed address (0x20000000) so that saves from another run fit.
- Runs "qs a"-"qs h": demo replays after a load identical frame by frame; the first try (whole
  data section) put back the renderer's texture cache and hit the game's "removed texture" error.

### 2026-12-18: sound round the side and behind (Phase 8 step 4)
- `[sound] surround=1` (with `sound_mixer=1`, off by default): the game folds a sound's angle
  into left / right, so a sound behind is heard as in front. The mixer works the angle out again
  with the game's own IAtan2 and undoes the fold; with rear speakers (quad, 5.1, 7.1) sounds
  round the side and behind move there, the PC's balance and loudness kept, straight ahead as before.
- `[sound] rear_filter=Hz` (off): sounds behind are muffled down to that cut-off (stereo and
  headphones too).
- Runs "snd j"-"snd o": ahead CONFIRMED by the hero's sounds; the 7.1 matrix and the filter
  measured. Not heard on real surround speakers yet. Test aids `test_where`, `test_channels`.

### 2026-12-18: more sound voices (Phase 8 step 4)
- `[sound] voices=N` with `sound_mixer=1` (24-127, default 64; 24 = the original): the game's
  voice table moves into the DLL and its sound module's 24-voice bounds become N (25 fields);
  the chip's one-bit-per-voice calls pass the voice's number instead, so voices past 32 work.
- Falls back to 24 and the game's own code if XAudio2 cannot start. Test aid `[sound] test_first=K`.
- Runs "snd f"-"snd i": voices 40-63 play; the game's "all busy" cut-off still works; real play
  used at most 10 voices (the attract demo's fight).

### 2026-12-18: our own sound mixer (Phase 8 step 4)
- `[patches] sound_mixer=1` (off by default): the PC's imitation sound chip plays through our
  XAudio2 mixer (`mixer.c`) instead of DirectSound. Each voice has its own source voice, so the
  same sound on two voices no longer cuts itself off; the chip's pitch is honoured as on the PS1
  (random footstep pitch, the Reduce cheat's double pitch); volume and pan follow the PC's own law.
- Falls back to the game's own sound if XAudio2 cannot start. Test aid `[sound] test_reduce=N`.
- Runs "snd a"-"snd e" (sound recorded): same loudness, double pitch confirmed in the recording.
- Found: Reduce on at a level's start crashes the game's own Reduce code (HYPOTHESIS: original).
- docs/engine/sound.md.

### 2026-12-18: effects and shared objects in the in-between pictures
- The effects (sparks, flames, splashes) are 3D meshes with matrices built on the stack: they now
  move by their own matrix, named by the stack address.
- One scratch record serves many objects of a kind each frame: every matrix of each name is kept
  for a frame and the nearest one is matched. Camera-only fallback: from 11-15 % of vertices to
  about 0.05 %.
- The picture's centre and zoom are blended too; the work is done once per run of points with one
  matrix (0.15-0.35 ms a frame). Runs "tw i"-"tw m".

### 2026-12-18: pictures in between the game's ticks (Phase 8 step 3)
- `[render] tween=1` (off by default; our own window, `output=screen`): the logic stays at 30
  ticks; the drawer shows the frame at last tick's positions at the flip and moves it on, one
  picture a monitor refresh, while the frame cap waits (`tween.c`, `ncp_r11_between`).
- Each Direct3D vertex is traced to the software GTE's point pool (view-space x, y, z) and moved
  back by the motion of the matrix that projected it (object record, skeleton node or camera).
- `[patches] tween_study=1`: the measuring that showed every point's matrix (0.0 % unknown).
- render_capture: `[render] capture_from`, and R11Tnnnn.TGA (alpha 0) with tween on.
- `tools/engine/calls.py`: every call to given routines in NC.EXE with the code before it.
- Runs "tw a"-"tw h"; docs/engine/tween.md. Sprites not interpolated yet.

### 2026-12-18: multisampling in our renderer
- `[render] msaa` = 1, 2, 4 (default) or 8 samples a pixel: polygon edges smoothed, the same 4x the
  port's dgVoodoo2 gives the game's own renderer. Faces drawn into a multisampled image and resolved
  into the drawer's image; with `output=backbuffer` the game's screen goes into every sample first.
- render_capture saves R11Annnn.TGA too: the same frame with one sample a pixel.
- Runs "msaa a" to "c": edges smoothed, closer to the game's picture, no late frames.

### 2026-12-18: our renderer under Wine
- Wine's HLSL compiler wants 3-component gradients for SampleGrad on texture arrays: the drawer
  compiles again with NCP_GRAD3 when the first try fails.
- Under our window the game's own flip is left out (`[render] game_flip=1` keeps it): under Wine
  the two took turns on screen (a flicker); on Windows it saves 0.6 ms a frame.
- dgVoodoo.conf is not read under Wine (Wine's own DirectDraw is used there).
- Runs "linux r11 a" to "e" (WSL, software OpenGL): 17-20 fps against 2.6-3.3 with the game's
  own renderer; run "r11 zb" on Windows.

### 2026-12-18: widescreen with our renderer
- Tried, no change needed: at 1280 x 720 the Direct3D 11 drawer's frames match the game's to about
  1 level, and in its own window the 16:9 picture fills a 1920 x 1080 monitor at 30 fps with no
  late frames (runs "ws r11 a" to "ws r11 d"; renderer.md 8.6).

### 2026-12-18: no more late frames with our renderer
- The Direct3D 11 drawer's vertex buffer is a ring (NO_OVERWRITE, a GPU event query per lap)
  instead of discarding 5.6 MB every frame: our drawing went from 3.5 ms to about 0.4 ms a frame.
- `records`: records.ini is built in memory and written at once (records.tmp, then moved over);
  the 10-second play-time save runs on a worker thread. It had cost ~20 ms on the game's thread
  every 10 s (13 WritePrivateProfileString calls), which made frames late.
- The drawer logs its frame-time split every 900 flips. Runs "r11 q" to "r11 za": 0 late frames.

### 2026-12-18: mipmaps and anisotropic filtering in our renderer
- `[render] filter` = anisotropic (default) / trilinear / bilinear / nearest, `[render] anisotropy`
  (16): tiles decoded from the PS1 video-memory copy into texture arrays with full mip chains,
  decoded again when the game loads over them. Same picture, smoother distant textures.
- With `render_capture`, each capture is also drawn the old way (R11Bnnnn.TGA) for comparison.
- Runs "r11 m" to "r11 p".

### 2026-12-18: our own window and swap chain
- `[render] output=screen`: our picture in a child window with a flip-model DXGI swap chain over
  the game window; `[render] window` = game / 2x ... 8x / desktop (borderless), `scale` auto (up
  to 8x), `vsync`. Loading pictures come from the game's screen bitmap, software text is laid over
  our image, our window hides during films.
- Found: with dgVoodoo2's default `AppControlledScreenMode = true` the game had been taking
  exclusive 640 x 480 full screen (Phase 3 said windowed). `test_install.py` now writes `false`;
  the drawer falls back to `output=backbuffer` if it finds `true`.
- Runs "r11 k" (demos at 2x, as the game's renderer) and "r11 l" (a new game at 1920 x 1080 with
  the PS1 blend modes).

### 2026-12-18: our renderer on screen
- `[render] output=backbuffer`: our Direct3D 11 drawer draws the game's screen (its picture
  written into the game's screen bitmap, the game's `D3D_DrawFaceList` skipped); text, loading
  pictures, films and the window stay as they were.
- Run "r11 e": the demos within about 1 colour level of the game's own renderer. Run "r11 f": a new
  game with `blend=ps1`, the PS1 blend modes on screen, full speed.

### 2026-12-18: Direct3D 11 back end, first stage
- New `port/src/winmm/render11.c` and patch `render_d3d11` (off by default): our Direct3D 11
  drawer draws the game's frame lists beside its renderer. Textures straight from the PS1
  video-memory mirror on the GPU (look-up in the shader); `[render] scale` 1-8, `blend` pc / ps1,
  `filter`.
- Run "r11 c": with the game's rules it matches the game's frames to about 1 colour level.
  Run "r11 d": `blend=ps1` draws the subtract shadows as on the PS1 (B35).
- The build checks the drawer's shaders with fxc; `tools/render/r11_compare.py`.

### 2026-12-18: textures in the render capture viewer
- `render_capture` keeps a mirror of the PS1 video memory (at `LoadTPage` / `LoadClut`) and adds it
  to each capture.
- `rcap_view.py` textures the redraw: tiles, palettes, perspective, the game's per-blend-mode
  texture variants (read from `D3D_LOCAL_TEXT::preprocess`). Run "rcap 2": the screenshots
  matched to about 6 colour levels; only the filtering differs.

### 2026-12-18: Phase 8 step 2 (renderer) started
- The Direct3D draw path read down to the device calls: the frame lists (vertices, faces, lines),
  the face flags, the texture look-up (docs/engine/renderer.md section 8).
- Test patch `render_capture` (off): the frame lists and a screenshot every N frames.
- `tools/render/rcap_view.py`: draws a capture back beside the screenshot. Run "rcap 1": the
  lists hold the whole frame.

### 2026-12-18: pick-ups past 320 tested
- `extend.py --test-objects MAP N --near`: copies only past slot 320, close to the start.
- `limits` patch: each pick-up is logged with its object's slot. Run "pick 1": five pick-ups taken
  from slots 322-331.

### 2026-12-18: objects past 320, a larger primitive buffer
- `limits` patch: `[limits] objects` moves the object table (112 sites; the eight reads by
  number shift template numbers, which the board's list uses); objects past 320 come from a fourth
  list in the extension record. `[limits] points_kb` moves the primitive buffer ("Trop de points",
  93 sites, hooks in `ok` / `ajoute`). Both off by default.
- `extend.py add_objects`, `--test-objects MAP N`. Chelsea with 300 more pick-ups drawn; the demos
  stay identical. Runs "h8 obj 1-3", "objs 1-3".

### 2026-12-18: more than 4 of one creature type in play
- Level data: a third list in the extension record, extra model instances per type;
  `extend.py add_models` copies a type's instance and moves its internal links;
  `--test-crowd MAP N --models K`.
- `limits` patch: the extra instances are fixed up with the game's own routine into a pool;
  `GT_People_Ask_Tree` / `GT_People_Free_Tree` wrapped so a pool instance is handed out by the
  game's own code when the type's 4 are taken; `make_game_trap` scales the pool too. Chelsea: 11
  creatures drawn at once (4 before); the demos stay identical. Runs "crowd 4-5", "h8 models 1".

### 2026-12-18: creatures past 40
- Level data: the `NCPXANM` extension record carries a creature list after its animations;
  `tools/level/extend.py` `add_creatures` (free slots first, then the list) and
  `--test-crowd MAP N`.
- `limits` patch: the list read into slots 40 and up before the loader's character loop; the
  three per-frame character lists of `set_people_gestion` (40, 48, 40 entries) moved to 128 each
  (17 instructions), which fixes the fault at 0x43E58F seen with 69 creatures. Chelsea with 69
  creatures plays; the demos stay identical. Found: 4 model instances per creature type cap how
  many of one kind act at once. Runs "crowd 1-3", "h8 lists 1".

### 2026-12-18: the comparison harness and the character table
- `tools/port/harness.py`: compares two runs' attract-demo traces frame by frame (clock, random
  counter, every character's position, health, type, phase); the port's trace now logs every
  character ("demo chars"). Baseline: two runs of the same build identical over 3,624 frames.
- `limits` patch, `[limits] characters` (40-127, 0 = off, the default): the character table
  (`game_data` +0x130: 40 creatures + the hero) moved to a larger one; 54 instructions retargeted
  (`port/src/winmm/chartab_sites.h`), the count compare, the fill after the `.003` copy and the
  clears. The demos are identical with it; a normal game with the partner works. The port's own
  readers go through one accessor. Runs "h8 base 1-2", "h8 chars 1-2", "h8 play 1".
- `harness.py` fix during the work: a different number of demos now counts as a difference.

### 2026-12-18: the plan
- `docs/PHASE8_PLAN.md`: modernize the original engine from the inside (memory and tables,
  a Direct3D 11 renderer, frame interpolation, a modern mixer, quick save), keeping the original
  look as the default and every feature; the user's rule recorded in NOTES.md and CLAUDE.md.

## Phase 5 (continued)

### 2026-12-14: Crowley as the hero, second attempt
- `manche_tube` patch: with the Play Monster cheat on, the recreated level now loads its set 3
  (build_filename_cd did not find map 22 / 23 in the level table).
- `manche_tube.py --hero`: Crowley's attack copied to the monster player's Strike move (35), and
  the "player may act" event (63) added to his animations; he walks, turns and starts his attack,
  but his attack is a throw and the hero's throw crashes (docs/EXTRA_CHARACTERS.md §5).
- `manche_tube` patch: a monster player's throw uses the kind its animation names (Crowley's
  stick) at a creature's speed, instead of the hero's selected item (which crashed with none
  selected). The stick knocks creatures down; the game's own damage table gives it no damage.
- Crowley as the hero can be hit: `manche_tube` patch `enemy_blow` gives a sphere-less monster
  player a distance hit test (his model has no collision spheres); `manche_tube.py --hero crowley`
  maps Pepys's hit, fall, get-up and death animations to his hit moves. `manche_hero=1` now plays
  set 1, where he is drawn with his own body (set 3 drew the werewolf's); Play Monster's set 3
  stays for the plain level only.
- Crowley's camera and HUD checked: the same follow camera as Ignatius's (no per-type setting),
  and the item box is right (a creature player uses Ignatius's items, as in Play Monster). No change.
- Progression's second-upgrade reward confirmed in a run (full health, +5 items). The parry
  riposte tried again in four runs: still not reached with keys on a timer (left as a hand test).
- Phase 5 report written (`docs/PHASE5_REPORT.md`): all four tasks reached; the riposte, an
  Extras line for the recreated content and a menu row for Crowley left as follow-ups.
- The partner hero speaks with its own voice: `partner.py` appends the samples its animations use
  (Nadia `shir1`, `shir2`, `shirjmp`...; Ignatius `igna1`-`igna4`, `ignajmp`, `chutigna`) to the
  level's sound bank and renumbers the sound events; test aid `[log] partner_sounds=1`. Runs
  "voice 1-4".
- The partner hero (`docs/PARTNER.md`): new tool `tools/port/partner.py` builds the other hero into
  each level (Nadia with Ignatius, Ignatius with Nadia: body, move table and animations, texture
  page and palettes, fighting values), and the `companion` patch makes that character the companion
  from the level's start (`[game] partner`, Port Options page 6 "Partner Hero"; left out when off).
  Every companion now walks after the hero when there is nobody to fight. Runs "nadia 1-9", "ign 1".
- New patch `limits`, a limit adjuster (`docs/engine/limits.md`): the memory pool from 4,000,000
  bytes to `[limits] heap_mb` (64 MB), and animations past the level's 192 slots through an
  extension directory; new tool `tools/level/extend.py` writes it (and moves texture pages into
  the 11 slots the PC leaves free), keeping each changed level file as `.orig`. Runs "heap 1-3",
  "ext 1", "page 1-2".
- The title menu's Extras page lists the recreated content (rows 5-7: "Recreated Content :",
  "Manche Tube Level", "Crowley As Hero"), as the brief asks of an in-game extras screen.
- Port Options page 4: the Manche row is now "Manche (Recreated) : Off / Ignatius / Crowley" (the
  old text ran off the screen); Crowley is offered when his map 23 is built, and the choice is
  saved as `[game] manche_hero`. Runs "extras 6", "manchrow 3", "manchrow 4".

## Phase 7 (investigation)

### 2026-12-14: Phase 7 report
- docs/PHASE7_REPORT.md: two humans judged impractical; the AI companion built (follow, fight,
  enemies fight back, call, health bar, revives, Port Options page 6).

### 2026-12-14: The companion's revive
- `[game] companion_revives` 0–3 (default 1; Port Options page 6 "Revives"): times a level the
  companion gets up at full health beside the hero instead of dying (hooks on the five calls of
  GT_PersoKilled).
- Fixed: a new companion could take a corpse as its target.

### 2026-12-14: The companion's health bar
- A green bar under the hero's shows the companion's health, grey for what it lost (hooks on the
  four calls of set_board_live_regl; docs/engine/coop.md §6). Runs "bar 1–2".

### 2026-12-13: A tour of Chelsea with the companion
- Fixed: the companion was put back every frame after a long jump of the hero; it now goes to a
  trail place within half the leash or the hero's spot, then waits 2 s.
- Fixed: its height (+0x2DC) and sector (+0x360) now move with it, so it is not left frozen.
- Runs "tour 1"–"tour 5": a real level end with the companion on (records: First Light), four
  creature groups fought (docs/engine/coop.md §7).

### 2026-12-13: Port Options page 6
- "Pad & Companion" (menu 7, Move Screen, unreachable before): Pad Start (moved from page 5),
  Companion On / Off and Ally Mode, at once. The companion's hooks are now in whenever its patch
  line is on.

### 2026-12-13: The AI companion
- Patch `companion` (off unless `[game] companion=1`; `companion_mode` 0 passive, 1 balanced,
  2 aggressive): the first creature to fight joins the hero; enemies fight it back; the hero's
  blows do not hurt it and enemies do half; it is brought back along the hero's trail when out
  of view or too far; Alt + C or the pad's Back + Left Shoulder calls it; when it falls the next
  creature to fight joins; its death is not counted as a kill.
- A shared once-a-play-frame hook (`on_play_frame`); the records patch now uses it.
- tools/port/run_game.py: the C key.

### 2026-12-13: Creature against creature confirmed
- Test aid `[game] companion_sector=N,...` wakes creatures by their own sector rule. Run
  "comp 12": the companion zombie struck a werewolf ten times (1927 → 327) and never the hero.
  Found: creatures act only while on screen (docs/engine/coop.md §5).

### 2026-12-13: The companion test
- Patch `companion` (off unless `[game] companion=1`): the first creature to fight takes the
  hero's side through the engine's own ATO targeting; it stops attacking the hero and walks
  toward other creatures. Creature against creature not yet seen (docs/engine/coop.md §5).

### 2026-12-13: Two players: what the engine assumes
- docs/engine/coop.md: no second-player support in the engine; every place that assumes one
  player listed; full co-op judged impractical for now; an AI-companion fallback proposed.

## Phase 6 (done, docs/PHASE6_REPORT.md)

### 2026-12-13: Records, achievements and Extras (Phase 6 task 7)
- New `records` patch: play time, creatures killed, levels, deaths and games finished, kept in
  records.ini in the saves folder; ten achievements, named on the level-end screen; the title
  menu's new "Extras" with a film gallery (films seen), a Records page and an Achievements page.
- The title-menu hook (set_main_menu at 0x444FD3) is now shared (`manche_tube` uses it too).
- Runs "rec 1"-"rec 6".

### 2026-12-13: Frame rate above 30 studied (Phase 6 task 6)
- Not safe: at 60 frames a second the game clock is right (60 steps a second) but everything the
  game moves once per frame runs twice as fast (title countdown 12.9 s instead of 24.7 s). The
  default stays 30; reasons in docs/engine/timing.md. Runs "fps 60", "fps 60 b", "fps 60 c".

### 2026-12-13: Compressed music and picture quality (Phase 6 task 5)
- The CD music may now be FLAC, MP3, M4A or WMA files (decoded by Windows' Media Foundation),
  in place of WAVs, mixed freely; exact FLAC lengths from the file's header. Runs "mf music 1"-"4".
- `test_install.py wrapper dgvoodoo2` sets 16x anisotropic filtering, generated mipmaps and 4x
  multisampling. Run "hq 1".
- HD texture replacement not done: what it needs is documented (PROXY.md); too large for now.

### 2026-12-13: Checkpoints and Restart Level (Phase 6 task 4)
- New `restart` patch: a checkpoint (the level-start state a save holds) is kept at every level
  start; the pause menu's new "Restart Level" row (with a "Restart Level ?" box) loads the level
  again with that state, at no cost of a life. Runs "restart 1"-"restart 3".
- Quick save not done: the engine never stores the world state; documented in PROXY.md.

### 2026-12-13: Assist mode, accessibility and subtitles (Phase 6 task 3)
- Port Options page 5, "Assist & Access" (menu 24, an unreachable password screen): Assist
  Mode, Screen Shake, Subtitles, Vibration, Pad Stick, Pad Start, saved to `ncport.ini` at once.
- New `assist` patch, `[game] assist`: the hero takes half or a quarter of the damage on either
  difficulty (shares `japan_easy`'s hook). Run "assist 1".
- New `shake` patch, `[access] shake`: the earthquake camera shake at 100, 25 or 0 %.
- New `subtitles` patch, `[access] subtitles`: the engine's unused movie-subtitle reader shows
  `SUBTITLE\<movie>.TXT`; the port draws the lines into each picture (white, outlined, wrapped)
  so the stretched picture no longer covers them. No subtitle files ship. Runs "sub 1"-"sub 6".
- New bug B48: the window cannot be closed while a movie plays (not fixed).

### 2026-12-13: Game pads and vibration (Phase 6 task 2)
- New `gamepad` patch and `[input]` section: XInput pads read directly, so both triggers are
  separate buttons and the d-pad works (R06, B27 for these pads); the PS1's analog stick code
  runs (half push walks, full push runs, right stick chooses items); a modern default joypad
  layout; keyboard and pad at once; B / Y go back in menus.
- Vibration after PS1 Japan's DualShock effect table (`pad.h`), driven by hits, death, shots,
  used items, the earthquake and explosions; `[input] vibration` strength.
- Start does not pause by default (B29 stays as the user decided); `[input] start_pauses=1`.
- New test aid `tools/port/fakepad.c` (`fakepad.dll`, a scripted XInput pad that logs the
  motors); `run_game.py` samples DLL stack words when the game does not quit.
- `proxytest`: 181 checks. Runs "pad 1"-"pad 12". Not tried with a real pad.

### 2026-12-13: Widescreen and the first display mode (Phase 6 task 1)
- New `widescreen` patch ([video] widescreen, on): Direct3D also offers 16-bit modes wider than
  4:3 (to 21:9). In one, the zoom comes from the height and the 3D view widens at the sides
  (Hor+); the HUD, menus and the loading and briefing pictures keep their 4:3 shape in the middle.
  Not in Classic mode. Runs "ws 11"-"ws 16" at 1280x720. New `docs/engine/widescreen.md`.
- B47 fixed in `video_modes`: the first display mode is the saved one, not always 640x480.
  Under dgVoodoo2 every mode above 640x480 had been shown squeezed into 640x480.
- B47 in a run: a resolution change in Display Options restarts DirectDraw after the renderer
  closes, so the new mode fills the window (runs "res 5", "res 6").

## Phase 5 (in progress)

### 2026-12-13: Extra playable characters studied (Phase 5 task 4)
- New `docs/EXTRA_CHARACTERS.md`: how the game's own "Play Monster" sets make 11 creature types
  playable, which types never are, and what a set-3 hero record changes. A prototype
  (`manche_tube.py --hero`, test switch `[game] manche_hero=1`) draws the hero as Crowley but is
  not playable yet (runs "hero 1"-"hero 3"); left off by default.

### 2026-12-13: Manche Tube version 3: props and pick-ups
- 36 of MAP1's objects moved into the tunnel: wall torches, barrels, crates, and 10 pick-ups
  (8 hidden in crates). Runs "manche 4"-"manche 9": all drawn; the heart picked up. The game's
  object templates are now kept (version 1 and 2 had emptied them).

### 2026-12-13: Manche Tube version 2: creatures
- Eight of MAP1's characters (zombies, Pepys, a sleeping Docker that wakes as the hero nears)
  are moved into the tunnel; the others are left out. Run "manche 3": a zombie attacks in the tunnel.

### 2026-12-13: The recreated Manche Tube level, version 1 (Phase 5 task 4)
- New tools: `tools/level/sectors.py` writes map sectors (walls, floors, ceilings, the lookup
  grid) in the engine's format; `tools/level/rs_pack.py` packs level data in the RS format, safe
  for the game's in-place unpacking; `tools/port/manche_tube.py` builds the level (map 22) from
  your own MAP1 files into `port/game/MAP11` with a captioned loading picture.
- New `manche_tube` patch and Port Options page 4 row "Manche Tube (Recreated)": the next new
  game starts there. New content, marked as recreated in game and in `docs/MANCHE_TUBE.md`.
  Version 1 is the architecture (a shaft, a long tunnel, a boardwalk, a propped section, the
  boring-face chamber), the start and the exit; runs "manche 1" and "manche 2".
- Format findings: the sector bounding radius, free records, the grid's margin, the level's exit
  list (game data +0x5914), the `.001` header's eight words, in-place unpacking and the heap limit.

### 2026-12-13: Parry & Dodge mode (Phase 5 task 3)
- New `parry` patch and Port Options page 4 row "Parry & Dodge (New)" (`[game] parry`, off by
  default): a guard raised just before a blow parries it, heavy blows too, and opens a
  double-damage riposte; the first moments of a side or back jump avoid blows. Parry and dodge
  confirmed in runs "parry 1"-"parry 6"; the riposte not yet seen in a run.

### 2026-12-13: Progression: the hero grows tougher
- With `progression` on the hero takes 90/80/70 % of every hit at weapon levels 1/2/3 (in place
  of the planned extra health: Ignatius already has the engine's maximum). Run "prog 6".

### 2026-12-13: Reworked weapon progression switch (Phase 5 task 3)
- New `progression` patch and Port Options page 4 row "Progression (New)" (`[game] progression`,
  off by default): an upgrade that would not raise the weapon level rewards full health and 5 of
  every item; blows deal 125/150/200 % at levels 1/2/3. Damage confirmed in run "prog 1".

### 2026-12-13: Weapon progression read (Phase 5 task 3)
- New `docs/PROGRESSION.md`: how the weapon level rises (six upgrade pick-ups that set it to 1,
  1, 2, 2, 3, 3 in play order, so each second copy does nothing), what it gives, and the plan
  for an optional rework.

### 2026-12-13: Third scare event: the fourth demon comes alive
- Chelsea's walled garden has four winged demon statues; in the release three wake and one
  (character 13, the game's only other prop character) stays stone. With `scares` on it wakes
  with its partner (demon 10's wake list). Runs "demon 1"-"demon 4". `scare_watch.py` no longer
  stops on a memory read that fails while a level loads.

### 2026-12-13: Second scare event: the gargoyle statue comes alive
- `scares` gets a second kind of event: a sleeping character given a wake-sector list. Event 2,
  Chelsea: the gargoyle statue on the terrace pedestal (character 8, an inert prop that never
  wakes in the release, Perso +0x2D0 bit 0x2000) leaps down when the hero steps onto the
  terrace. Runs "garg 1"-"garg 3".

### 2026-12-13: Port Options page 4, "New & More"
- Page 3's row 7 now opens page 4 (menu 35, the old "Choose Level" box, given a nine-row list
  of the port's own; its start-level action is switched off). It holds Level Start Kit (moved
  from page 3) and "Scares (New) : Off / On", which marks the port's new content in the game.
  Run "pages 4".

### 2026-12-13: First new scare event: the werewolf behind the bush (Phase 5 task 2)
- New patch `scares` (`[game] scares=1`, off by default; NEW content, `docs/SCARES.md`): at
  level start the port gives one level object a step trigger made of the engine's own parts.
  Event 1, Chelsea: stepping level with the bush (object 87) cuts to its authored but unused
  camera shot 3 and wakes werewolf 2 behind it. Seen in run "scare 2".
- New test aid `tools/port/scare_watch.py` (moves the hero once, watches the object and the
  creature).

### 2026-12-13: ATR mine works on an enemy (L12 done)
- Run "atr 27" (MAP0): thrown ATRs land as mines; three went off as the start zombie reached
  them, each with an explosion on the zombie. The cut ATR item is now complete with `atr_item` on.

### 2026-12-13: USA-only MAP3 props identified (L8, closed)
- The six props only the USA MAP3 has are one stone street post (bollard) in two rows of three;
  the later European edit (and the PC) removed them. Not restored (would need new level objects).

### 2026-12-13: ATR mine followed in memory (L12)
- New tool `tools/port/anm_watch.py`: prints the game's thrown objects (vials, the ATR) while a
  run goes; can move the hero aside when one lands.
- Runs "atr 23"–"atr 26": with the port's fill, a thrown ATR now lands as a mine and lies there
  about 2.6 s (seen in memory; on screen and on an enemy still to do).

### 2026-12-13: ATR mine given a model (L12)
- Throwing a collected ATR works (count 1 → 0), but as released the landed mine takes the model
  of level object 327, empty in every level of every version, so the throw vanished. With
  `atr_item` on, the port now fills that slot with FIOL_ATR's model at each level start. The
  mine on screen and its hit on an enemy are not yet seen.

### 2026-12-13: ATR pick-up seen working in play (L12)
- Run "atr 17" (MAP9, `atr_item=2`): a vial picked up gives an ATR; the ATR count goes 0 → 1.
- Corrected: vials are picked up with Strike (Square), not Kick; `GT_RecupFiole` also needs the
  vial drawn this frame and at about the hero's height. Earlier runs pressed the wrong button,
  and the test tool cannot press Ctrl (DirectInput), so Strike was bound to X for the test.

### 2026-12-13: MAP7's camera tour checked (L11)
- The eight untriggered camera-shot objects of MAP7 point at empty shot records (no position or
  angle): a tour that was set up but never authored. Nothing to restore.

### 2026-12-13: Hero meshes checked (L4, closed)
- All 32 of Ignatius's meshes in MAP0 are on his skeleton (body, staff, two coat tails, six
  flat-coloured coat panels): no unused parts. The 48 unused PC WAV files (L6) have no placement
  in any version either (the N64's bank lacks them too).

### 2026-12-13: Footsteps by floor type are not cut (L6, correction)
- The "never played" second footstep pair is played: sector flag 0x20000000 (second floors
  0x4000000) makes `GT_PlayStepSector` add 2 to the step sound number, which is always the pair in
  slots 0xB0/0xB2. Heard in nine levels; only the mud (MAP1, MAP15) and gravel (MAP11) steps and
  MAP6's wood are never heard (no floor marked in any version). Docs corrected: sound-banks,
  map-sectors (0x4000000 decoded), UNUSED_CONTENT L6.

### 2026-12-13: The gallery's 25 pages read (L1)
- New tool `tools/engine/gallery.py`: lists the 25 developers' pages of MAP20 from the user's
  own level files (page pointers in the `.003` at 0x63C4, texts in the `.004` stored +1 and
  decoded by `load_ffcd_file`). Found: two pages hint at PS1 cheat codes (Cut Body, Play Blur),
  the PC cheat codes are the team's nicknames, and the nameless cheat is "Team Greetings".
- Compared with the consoles: PS1 Europe, Germany and USA have the same pages; Japan adds one
  line; the N64 has 31 pages (six more for its own team).

### 2026-12-13: The developers' screenshot key (L19)
- New patch `screenshots` (`[game] screenshots`, 1 by default): Alt + S saves the screen as
  `SHOTnnn.TGA` in the game folder in the Direct3D renderer too (only Direct3D had the WIN.INI
  developers' test). Run "shots 4".
- `run_game.py`: `KEY+KEY` chords; `ALT`, `S` keys. Found: Shift / Ctrl / Alt come from
  DirectInput, so the tool can't hold them.

### 2026-12-13: The level's own starting kit (L14)
- New patch `level_kit` and setting `[game] level_kit` (1 by default): a game started on a later
  level through the hidden level chooser gets that level's item kit from its file, as the
  consoles' password starts, instead of the pistol alone. Port Options page 3 (now full). Run
  "kit 1".

### 2026-12-13: The developers' gallery (MAP20) in Port Options
- Found by running: MAP20, reached through the nameless cheat, is a hidden portrait gallery of the
  development team; each portrait opens that person's credits page (not a menu test room, as the
  code reading had guessed).
- Port Options page 3, "Gallery : Off / Next New Game": the next new game opens in the gallery
  (the cheat's own flag, cleared again at the gallery's start). Runs "map20 1–3", "gallery 1–3".
- ATR: four more test runs (normal camera); kicks lock onto the nearest enemy, so the crate near
  the start can't be kicked while the zombie is near. Still not tested in play.

### 2026-12-13: The cut ATR item as a switch (L12; not yet tested in play)
- New patch `atr_item` and setting `[game] atr_item` (0 by default): about half the REP pick-ups
  give the ATR, which no level of any version places. Hooked only when on at start. Port Options
  page 3, "ATR Item : Cut / In Levels". Six test runs could not reach a pick-up; documented.
- `run_game.py`: `--then KEY:SECONDS` holds a key; `--watch *PTR+OFF`; `--poke ...=@PTR+OFF`;
  the Left Ctrl key (`LCONTROL`).
- Found: each level's item-template table holds an ATR object (Chelsea), and an unknown
  `FIOL_OTA`; pick-ups are collected by kicking near them (`GT_RecupFiole`).

### 2026-12-12: The unused top-down camera as a switch (L16)
- New patch `top_down` (on) and setting `[game] top_down` (0 by default): the camera every
  version has but never uses, above the hero looking down. Port Options page 3, "Camera : Normal
  / Top-Down". Runs "topdown 1–2".

### 2026-12-12: The GAT gun fires (B03); Port Options page 3
- New patch `gat_gun` (on) and setting `[game] gat_gun` (0 by default): item 8, unfinished in
  every release, is filed as a gun after every level start and fires with the pistol's rules
  from its own count. The port's completion, not a restoration. Run "gat 1".
- `port_menu`: page 3, "Extra Options" (menu 37, the never-opened stick calibration; its
  send-back test disabled), opened from page 2's row 7: Blood (moved from page 2) and GAT Gun.
  Run "pages 3".

## Phase 4 (done 2026-12-12)

### 2026-12-12: Phase 4 report
- `docs/PHASE4_REPORT.md`: what the port has now (32 patches, 24 of them from Phase 4), the bugs
  fixed and the reasons for the open ones, the regional variants, what was not seen in play.

### 2026-12-12: Classic and Enhanced modes
- New setting `[game] mode`: 0 Custom (each `[patches]` line, as before), 1 Classic (only the
  patches the 1997 PC program needs to run on today's Windows; every fix and console feature
  off), 2 Enhanced (every patch on whatever `[patches]` says, except the two fight fixes). Port
  Options page 1, "Mode : Custom / Classic / Enhanced", from the next start. Runs "mode classic",
  "mode enhanced".

### 2026-12-12: PS1 Japan's Hard item lock; the railings heads looked for
- `japan_easy` now also brings Japan's one Hard rule: below weapon level 2 the flash, napalm and
  GAT gun cannot be used (at level 1 the freeze and ATO neither), and a red X over the item icon
  marks a locked item. The Port Options row is now "Difficulty Rules : PC / Japan". Runs
  "jlock 1–2".
- `tools/port/run_game.py --poke`: `*PTR+OFF` addresses and `|=` (to set a flag behind a
  pointer, such as Hard).
- The brief's "Japan removed the heads on the railings": not found in any version's data
  (docs/formats/regional-levels.md, "Railings heads"); no switch made.

### 2026-12-12: PS1 Germany's black blood
- New patch `black_blood` (on) and setting `[game] blood` (0 by default): the blood sprays and
  splats keep only the green part of their light colour, as in PS1 Germany. Port Options page 2,
  "Blood : Red / Black". Runs "blood 0–1" (the colour not yet seen on screen).

### 2026-12-12: PS1 Japan's invisible walls (B21)
- New patch `japan_walls` (on): the 14 sectors of Chelsea, Thames Tunnel and Smithfield that only
  PS1 Japan closes to the hero are closed at level start, each after a check of its box. Run
  "walls 1".
- The level-start patches (`japan_easy`, `japan_upgrades`, `japan_walls`) share one hook on
  `game_main_loop_init`'s call of `init_board_val`.

### 2026-12-12: PS1 Japan's weapon-upgrade rewards
- New patch `japan_upgrades` (on) and setting `[game] japan_upgrades` (0 by default): each upgrade
  adds 5 to every item carried; weapon level 3 gives a spare life (blue health bar), back at every
  level start and rebirth, as in PS1 Japan. Port Options page 2, "Upgrades : PC / Japan".
- `tools/port/run_game.py`: `--poke ADDR[:SIZE]=VALUE` and a POKE step in `--then`, to set a value
  in the test game's memory. Runs "upgrades 0–2".

### 2026-12-12: PS1 Japan's Easy rules
- New patch `japan_easy` (on) and setting `[game] japan_easy` (0 by default): on Easy the hero
  takes half damage, creatures block half as often, thrown knives fly half as fast, fireballs at
  60 %, and the Snake and the MAP17 boss call in no helpers, as in PS1 Japan; never in the attract
  demos. Port Options page 2, "Easy Rules : PC / Japan". Runs "japan 0–2".

### 2026-12-12: the N64's draw distance in fights
- New patch `fight_view` (on) and setting `[game] fight_view` (0 by default): at 1 the draw
  distance stays 3,050 while a fight is framed, as on the N64, instead of 1,750. Port Options
  page 2, "Fight View : Short / Full". Runs "fight view 0–1".

### 2026-12-12: Port Options gets a second page
- `port_menu`: page 1 (menu 26) keeps the four fixes and system settings and gains a "More
  Options" row that opens page 2 (menu 27, the PS1's unused screen-position screen) with
  Adrenaline and Combo Hints and four free rows. Run "pages 1".

### 2026-12-12: the camera's speed limit as on the PS1
- New patch `camera_speed` (on): `Seb_RunCam`'s limit becomes `(ms × 1230 + 500) / 1000`,
  41 units per 1/30 s as on the PS1, instead of 1.5 times that at 30 fps. Run "camera 1".

### 2026-12-12: View Combos (combo hints on any difficulty)
- New patch `combo_hints` (on) and setting `[game] combo_hints`: the once-per-level combo hint on
  Easy only (0, the PC's rule, default), on either difficulty (1, as Japan and the N64 with View
  Combos On) or never (2). A sixth Port Options row, "Combo Hints : Easy / On / Off". Runs
  "hints 1–5".

### 2026-12-12: the N64's Adrenaline switch
- New patch `adrenaline` (on) and setting `[game] adrenaline` (1 by default): at 0 the HUD's
  second bar and the health drain are skipped, as with the N64's "Adrenaline : Off". It is a
  fifth row on the Port Options screen and switches at once. Runs "adrenaline 1–4".
- `tools/port/run_game.py`: `--watch ADDR[:SIZE]` prints a value of the game's memory when it
  changes (read only); a `WAIT` step in `--then` lets time pass between presses.

### 2026-12-12: Port Options in the game's menus
- New patch `port_menu` (on): Options and the pause options get a "Port Options" screen (the
  unused menu 26) that switches Hit Counter Fix, Combo Damage Fix, Frame Rate 30 / 25 and Lower
  Res On Crash, saved to `ncport.ini` at once. The combat fixes and the frame rate change at
  once; the crash setting at the next start. `music_volume` and `port_menu` share one hook after
  `build_menu_action`. New `portmenu.h` and six proxytest checks (158 in all).
- Tested from the main menu and from a level's pause menu (runs "port menu 1-2").
- Docs: `PROXY.md`, `PC_RUNS.md`, `engine/menus.md`, `NOTES.md`.

### 2026-12-12: B29 left out
- The user decided: no game-pad button for the pause menu; Escape stays the only way, as in
  the original. No patch. Docs: `BUG_LIST.md`.

### 2026-12-12: B06 kept as is
- The user decided: skipping the Activision logo still skips the intro, as in the original;
  no patch. Docs: `BUG_LIST.md`.

### 2026-12-12: B36 and B37 stay off by default
- The user decided: `hit_counter` and `combo_29` stay off, so fights play as in every release;
  both remain switches in `ncport.ini`. Docs: `BUG_LIST.md`, `NOTES.md`, `PROXY.md`.

### 2026-12-12: Two combat fixes, off by default (B36, B37)
- New switches `hit_counter` (the count of loose hits starts again after 1.25 s, as the code
  means) and `combo_29` (the action-29 combo step deals attack 20). Both faults are in every
  release, so both are off until the user decides.
- Docs: `PROXY.md`, `BUG_LIST.md`, `engine/combat.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: Cut Body no longer protects the final Boss (B38)
- New patch `boss_cut` (on by default): PS1 Japan's test, which leaves MAP18 out of the Cut Body
  cheat's rule against cutting part 1.
- Docs: `PROXY.md`, `BUG_LIST.md`, `engine/combat.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: The map screen loses no wall piece (B05)
- New patch `map_lines` (on by default): PS1 Japan's rule for joining the map's line pieces
  (only within one group). In Spitalfield it closes a gap in a wall line.
- `run_game.py`: TAB and SUBTRACT in the key table.
- Docs: `PROXY.md`, `BUG_LIST.md`, `engine/versions.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: An item's count never goes below 0 (B04)
- New patch `item_count` (on by default): PS1 Japan's test before an item's count is lowered.
- `run_game.py`: NUMPAD1 in the key table.
- Docs: `PROXY.md`, `BUG_LIST.md`, `engine/versions.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: The d-pad of a game pad works (B27)
- New patch `dpad` (on by default): `JOY_Refresh` is replaced by a copy that writes a pressed
  d-pad into the stick's X and Y. The rule is in `port/src/winmm/pad.h`.
- `proxytest`: 10 checks of that rule (152 checks in all).
- Docs: `PROXY.md`, `BUG_LIST.md`, `engine/controls.md`, `engine/pc-system.md`, `PC_RUNS.md`,
  `NOTES.md`.

### 2026-12-12: The crate, pulley and barrel sounds load (B20)
- New patch `sound_names` (on by default): the sound banks' `caisse`, `poulie` and `tono` are
  loaded from the PC's `CAIS1_09.WAV`, `POUL1_09.WAV` and `TONO1_06.WAV`.
- `run_game.py`: `--type TEXT` and a `TYPE` step in `--then` type a cheat code into the game's
  window.
- Docs: `PROXY.md`, `BUG_LIST.md`, `formats/sound-banks.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: More keys can be chosen for the controls (B30)
- New patch `key_names` (on by default): the key-name table gets the right code for Right Alt
  and rows for F1-F12, the numpad's dot and the punctuation keys.
- `run_game.py`: F5, RALT and SEMICOLON in the key table.
- Docs: `PROXY.md`, `BUG_LIST.md`, `engine/controls.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: The debug key V no longer slows the game (B07)
- New patch `no_speed_key` (on by default): holding V no longer makes the clock count one step
  per frame (40 steps a second instead of 60 in a test; 60 with the patch).
- `run_game.py --steps`: the game's clock rate, read from its memory; V and X in the key table.
- Docs: `PROXY.md`, `BUG_LIST.md`, `engine/timing.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: A Music Volume slider, as on the PS1 (B42)
- New patch `music_volume` (on by default): Options and the pause options get a Music Volume
  slider in place of Music On / Off (the pause options in PS1 Europe's own layout); the value is
  saved with the other settings, and only 0 counts as off.
- Docs: `PROXY.md`, `BUG_LIST.md`, `engine/menus.md`, `engine/cd-music.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: The music resumes in place and fades as on the PS1 (B42 fades, B43, B44)
- New patch `music_resume` (on by default): after a pause or a lost focus the song goes on where
  it stopped (it started over before), and a once-only stinger is no longer turned into a loop.
- New patch `music_fades` (on by default): the volume the game computes (fades between songs and
  with the screen) reaches the music player; a song whose first seconds played silently during a
  load starts again when the picture comes, as on PS1 Europe.
- `run_game.py --focus-away`: a small window of the tool takes the focus when Windows leaves the
  minimised game in front.
- Docs: `PROXY.md`, `engine/cd-music.md`, `BUG_LIST.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: A registry value too long for the game is refused (B41)
- New patch `registry_bounds` (on by default): the game's registry reader knows each caller's
  real buffer and refuses a longer value instead of writing past it. A planted 300-byte value
  crashed the original at once; with the patch the game keeps its default and runs.
- Docs: `PROXY.md`, `BUG_LIST.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-12: A lost focus no longer ends the game (B40)
- New patch `focus_restore` (on by default): when DirectDraw answers "not in front", the
  surface is left for later instead of a fatal "Cannot restore primary"; a copy of
  `LSI_RestoreSurface` lets the drawing loops stop for the frame, so the window keeps
  answering. Tested by minimising the game during a film and during 3D play.
- `run_game.py`: `--focus-away AT [BACK]`, `--sample-stack` (where the game's thread is while
  its window does not answer); window titles read without waiting on the window.
- Docs: `PROXY.md`, `BUG_LIST.md`, `PC_RUNS.md`, `engine/pc-system.md`, `NOTES.md`.

### 2026-12-12: Who draws the random numbers in the attract demos
- `ps1_trace.py --draws` and the port's trace log the caller of every random number drawn;
  `trace_compare.py --draws` names them. Both traces also log the sectors coming into view.
- Found: `Myrand`'s table is the same in both programs; the effects (weather, blood,
  particles) draw most of the numbers, and the weather's drops follow the map sectors the
  renderer draws, which the PC culls differently from the PS1. The enemies draw from the same
  table, after the weather in each frame, so their choices drift. The user decided to keep
  the demos as they are (demos 1–3 to their end, 6 nearly).
- Docs: `PROXY.md`, `NOTES.md`.

### 2026-12-12: PS1 Europe traced frame by frame; the recordings' first entry
- New `tools/capture/ps1_trace.py`: runs PS1 Europe in DuckStation with its debugger (GDB
  server, switched on only for the run) and logs every attract-demo frame: clock, step, random
  counter, the hero's position and action. New `trace_compare.py` lines it up with the port's
  trace (`attract_demos_trace=1`, now every frame and the same fields).
- Found: the port skipped each recording's first entry (Europe's pointer lies 4 bytes before
  the block, and the reader steps forward before reading), so every input came one frame early.
  Fixed; the clocks now agree at every frame and demos 1–3 play to their end, 6 nearly.
- Still open: the number of random numbers drawn differs first (demo 5: one more on the PC).
- Docs: `PROXY.md`, `engine/timing.md` (Europe's addresses), `BUG_LIST.md`, `PC_RUNS.md`,
  `NOTES.md`, `TOOLS.md`.

### 2026-12-12: Keeping the attract demos in step
- Found why the demos drift: an enemy picks among attacks by their reach (word +0x0E of the
  animation record), and the PC's level files have slightly different reaches; Europe's
  program turns clock counts into game time at 50 a second, the PC's at 60; and the PC's
  camera moves by real time, which changed the random numbers the effects draw.
- `attract_demos` now, during a demo only: Europe's reaches (`test_install.py demos` writes
  `DEMO\MAPnn.RCH`), Europe's clock rate (`GetMyCurrentTime` replaced by an exact copy), and
  a camera clock of 17 ms per frame, which is exactly the PS1's camera.
- The replay is repeatable now; two of six demos play to the end. Fights still go
  differently from Europe's: open.
- New `[patches] attract_demos_trace` for comparing runs frame by frame.
- Docs: `PROXY.md`, `formats/animation.md`, `engine/timing.md`, `BUG_LIST.md`, `PC_RUNS.md`,
  `NOTES.md`; `test_install.py` docstring.

## Phase 3 (done 2026-12-11)

### 2026-12-11: The attract demos, from PS1 Europe (Phase 4, step 1)
- `test_install.py demos`: copies the six attract-demo recordings (1–2 KB each) from the
  extracted PS1 Europe disc into `port/game/DEMO`, checked against the hash list and per block.
- New patch `attract_demos` (on when the recordings are there): the title menu's countdown plays
  the six demos in turn, then the intro, as on PS1 Europe, with the PC's own demo player.
- Runs "demos 1–3": the first version got the level number wrong (the game's `level` is a
  table index); fixed, demo 1 replays the same course of play as Europe's capture. The full
  cycle runs, but demos 3 and 4 drift out of step and the hero dies: the cause is the next step.
- Docs: `PROXY.md`, `BUG_LIST.md`, `engine/game-flags.md`, `formats/level-data.md`,
  `PC_RUNS.md`, `NOTES.md`.

### 2026-12-11: Phase 3 closed, Phase 4 started
- The user approved Phase 3 ("Approve, start Phase 4"); its open items move into Phase 4.
- Phase 4 plan in `docs/NOTES.md`: the attract demos first, then Phase 3's open items, the
  open bugs, the feature matrix, the content selector and modes, the regional variants.

### 2026-12-11: Phase 3 report (plan step 8)
- New `docs/PHASE3_REPORT.md`: the brief's Phase 3 against what was done, the port's patches,
  Linux, the comparison with the captures, what is open, and what is asked for approval.
  Work stops here until the user approves.

### 2026-12-11: The port on Linux through Wine (plan step 7)
- Wine 10.0 installed in WSL (Ubuntu 26.04), with the user's approval, from Ubuntu's archive
  with apt's own signature and checksum checks (WSL has no network on this PC: a local copy of
  the signed index, `docs/LINUX.md` section 5).
- New `port/linux/ncport.sh`: starts the game folder under Wine with our WINMM.dll first and
  Wine's DirectDraw; `--software` for the game's software renderer; a Wine virtual desktop.
- New `tools/port/winekeys.c` (`build.py tools`): key presses from inside Wine.
- Runs "Linux 1–6": every patch applies; films, music, menus, the saves folder and level 1
  work; 30.00 frames and 60.00 clock steps a second with the software renderer. Direct3D
  crawls (2.75 frames a second) because this WSL has only software OpenGL; dgVoodoo2 crashes
  under Wine. Wine's DirectDraw reports 4095 MB, R04's case, handled by `video_modes`.
- Docs: new `LINUX.md`; `TOOLS.md`, `NOTES.md`.

### 2026-12-11: The port against the captures (plan step 6, first pass)
- Capture `win_iso_handsoff_04`: the port hands-off for 220 s, with sound; scenes named
  (`docs/captures/win_iso_handsoff_04.tsv`), so the viewer shows it beside the others.
- Measured against the unpatched PC and the PS1: the films keep their lengths; the title menu
  stays 24.7 s (750 frames) instead of 1.7 s, as on the consoles; menu fades take 0.4 s instead
  of 0.05 s (PS1 about 0.7 s, eased); the title music starts on the title screen, the PS1's
  with the menu.
- Docs: `CAPTURES.md`, `BUG_LIST.md` (B26), `PC_RUNS.md`, `NOTES.md`.

### 2026-12-11: Direct3D by default (plan step 5, last fix)
- New patch `direct3d_default` (on by default): the game's `HAL_Enable` starts at 1, so it
  offers Direct3D without the `HAL\EnableHAL` value that only the setup program wrote; a
  stored 0, or `-PC`, still chooses the software renderer. Nothing is written to the registry.
- Runs "D3D 1–3": Direct3D offered without the value; the original software-only with the
  patch off; the stored 0 respected.
- Plan step 5 (the first fixes) is complete.

### 2026-12-11: The mode list and the saved resolution (plan step 5, fifth fix)
- New patch `video_modes` (on by default): Direct3D's mode filter reads the video memory
  figures unsigned (capped at 1 GB), so 2 GB or more no longer rejects every mode (R04); and the
  saved resolution is kept at every start instead of stepping down, and wrapping to the
  largest, after a run that did not end normally (B28; `[video] crash_fallback=1` steps down
  without wrapping). It logs the memory and both mode lists.
- Runs "modes 1" to "6": five modes under dgVoodoo2 (320x240 to 1024x768); the resolution
  option works and is stored; with 2 GB reported the unpatched game ignores the saved mode
  and opens at 1024x768, the patched one works.
- Docs: `PROXY.md`, `BUG_LIST.md` (B28, R04), `engine/pc-system.md`, `PC_RUNS.md`, `NOTES.md`.

### 2026-12-11: The consoles' clock and frame cap (plan step 5, fourth fix)
- New patch `game_clock` (on by default, B01): `DrawSync` and `VSyncCallback` read a clock of
  ours (960 units a second from the performance counter) instead of `LS_ReadTimer`, so the game
  counts exactly 60 steps a second, evenly, instead of 62.5 in uneven steps.
- New patch `frame_cap` (on by default, B26, B46): the empty `VSync` waits as the
  PlayStation's does, so the game draws 30 frames a second (`[timing] fps`, 10–240; 25 as in
  Europe). High-resolution waitable timer, then a short spin; a late frame keeps or restarts
  the rhythm. Every 30 s the log gives frames and clock steps a second.
- New `port/src/winmm/timing.c`, compiled into the DLL and `proxytest.exe` (check 7; 142
  checks). `patch_jump` became `patch_code` (jump or call).
- Runs "timing 1" and "2": 30.00 frames and 60.00 steps a second in the menu and in level 1;
  every menu press works.
- Docs: `PROXY.md`, `engine/timing.md`, `BUG_LIST.md` (B01, B26, B46 fixed in the port),
  `PC_RUNS.md`, `NOTES.md`.

### 2026-12-11: Saves per user seen in the game; B46
- Runs "saves 9" and "10": `saves_per_user` made the saves folder at the first access, copied
  an old save into it once and the game read and listed it from there.
- B46: about half of the menu key presses are lost without a frame cap; with dgVoodoo2's
  frame limit at 60 all work (used for the test only, then set back).
- `run_game.py`: `--then KEY...` (keys once each after `--press-until`), `--then-every`,
  `--then-hold KEY` (until the end, so the game is in a menu when asked to quit) and `--hold`.
- Docs: `PROXY.md`, `PC_RUNS.md`, `BUG_LIST.md` (B46, PC count 27), `formats/saves.md` (the
  slot list shows hero and level), `NOTES.md`.

### 2026-12-11: Settings in HKCU (plan step 5, third fix), saves per user written
- New patch `settings_per_user` (on by default): the game's key
  `HKLM\SOFTWARE\Activision\Nightmare Creatures` and its folders are sent to
  `HKCU\Software\Activision\Nightmare Creatures` by the registry hooks. At the first moved
  call, if that key is missing, the old settings are copied into it once (the machine key,
  then UAC's per-user copy) with `RegCopyTreeW`. The old places are not changed. The game now
  runs where UAC's virtualisation is off (runs "settings 1" to "4").
- B45 found and fixed in the port: Windows may return the game's binary settings, stored as
  `REG_MULTI_SZ`, one byte longer, and the game then ignores them (lost volumes seen). In the
  moved key they are stored as `REG_BINARY`.
- New patch `saves_per_user` (on by default) and `[saves] folder` in `ncport.ini`: the hooks of
  `CreateFileA` and `DeleteFileA` send `NIGHTMARE.<n>` of the game folder to
  `Saved Games\Nightmare Creatures` (or the set folder), with the Unicode functions; the old
  saves are copied once when the folder is made. Checked outside the game; not yet run in it.
- New `port/src/winmm/peruser.c` (where calls go, the one-time copies), compiled into the DLL
  and into `proxytest.exe`, whose new check 6 tests it directly (132 checks, all pass). The
  DLL now links `advapi32.lib`; `registry_log` and `settings_per_user` share the hooks.
- `test_install.py registry --place port|virtualstore` (default: the port's key); `status`
  shows the port's key.
- Docs: `PROXY.md` (the two patches, the tests, the runs), `PC_RUNS.md`, `BUG_LIST.md` (B45,
  B41 note, PC count 26), `engine/pc-system.md`, `formats/saves.md` (the save menu does
  delete a slot's old file).

### 2026-12-06: The CD music from files (plan step 5, second fix), and sound recording
- New `port/src/winmm/music.c`, switched by `[music]` in `ncport.ini` (`enabled=1`,
  `folder=MUSIC`, `volume=100`):
  - it answers the game's commands for MCI's CD-audio device itself and plays
    `MUSIC\track02.wav` to `track25.wav` through `waveOut`, from a thread of its own;
  - it acts as a disc with the PC CD's data track, so track 2 starts at 1,107,613 ms;
  - it handles open, set, status, play (from, to, wait, notify, across tracks), pause, resume,
    stop, seek, setaudio, info and close, and gives MCI's error numbers;
  - without a usable `track02.wav` it leaves the device to Windows. `NC.EXE` is not changed.
- `proxy.c`: the `[music]` settings; `mciSendStringA` goes to `music.c` first (log suffix
  `[music files]`).
- `proxytest.c`: check 4, the music (64 more checks, 90 in all, all pass). It writes three test
  tones and plays them as `NC.EXE` sends its commands: pause, resume, the end of a play,
  `notify`, `wait`, seek and the errors. It also times the game's loop, the three commands sent
  again while the old play still sounds: under 2 ms (the check allows 50 ms).
- `test_install.py music`: copies tracks 2–25 of the user's PS1 USA disc (the same recordings as
  the PC CD's) into `port/game/MUSIC`, each checked against the hash list; `status` reports them.
- New `tools/capture/loopback.c` (WASAPI loopback recorder) and `port/build.py tools` (builds it
  and `regprobe.c`). New `tools/capture/soundcheck.py`: a recording's loudness, and where given
  music files play in it. Repeats of a song's own bars are counted apart from real plays, and
  digital silence no longer yields false matches.
- `run_game.py`: `--sound` (the PC's sound, recorded and put into the `.mp4`), and `--press KEY`
  with `--press-every`, `--press-until`, `--press-until-count`. The keys are pressed in the game
  thread's own key state (`AttachThreadInput` + `SetKeyboardState`), never through another
  window.
- Runs "music 1" to "music 4" (`win_iso_music_01`–`04`, the first PC captures with sound),
  CONFIRMED by running and in the recordings:
  - the title plays track 6 and the first level (Chelsea) track 2, from the files, at their exact
    speed;
  - a film or the quit stops the music;
  - **the loop works**: the game's own timer plays the track again one length later, and the new
    play starts 13–20 ms after the old one's end (runs 3 and 4, the title menu held up with UP);
  - with the focus, the game waits about 12 ms for a loop's commands (run 4, timed: 10 ms of it
    is `waveOutReset`); once, without the focus, 156 ms (run 3, cause unknown);
  - a close request in a level quits normally, saving the settings into the per-user key.
- Found in the code:
  - the title's track 6 comes from a status bit that `set_main_menu` sets. This corrects the
    earlier note "no title music";
  - the normal quit never closes the CD device;
  - `WIN_EventCD` only reacts to failures and never runs (correction);
  - new bugs B42 (the music volume is on/off only, its fades are lost), B43 (resuming restarts
    the track, and so does every focus switch) and B44 (a paused stinger loops for ever).
- Docs: new `engine/cd-music.md`. Updated: `PROXY.md` (`[music]`, the test, the runs),
  `PC_RUNS.md` (tools, run log, findings 11–13, finding 8's exception), `CAPTURES.md`,
  `BUG_LIST.md` (B42–B44, section 3, R07 fixed in the port), `engine/pc-system.md`, `TOOLS.md`,
  `NOTES.md`.

### 2026-12-06: No CD needed (plan step 5, first fix)
- `patches.c`: code patches (`patch_jump`: compares the old bytes, writes a jump, puts the
  protection back) and the patch **`no_cd`** (on by default). A jump at 0x401480 in `BN_Main`
  leads to a trampoline that skips the CD search and its "Please insert CD-ROM" exit, sets the
  film path to the game folder's `crh>` (a CD's, if the folder has no films) and carries on at
  0x40151D. Not applied when the game folder has no levels. `ncport.ini`: `no_cd=1`.
- `test_install.py films`: copies the CD's four films into `port/game/CRH`, each checked against
  the hash list; `status` counts them and says when the patch skips the CD check.
- Run "no CD 1" (capture `win_iso_nocd_01`, no CD drive at all): the game starts, plays its films
  from the game folder and reaches the title menu as run 2 did with the CD image; every scene
  border lies within 0.1 s of run 2's (CONFIRMED by running). Scene labels
  `docs/captures/win_iso_nocd_01.tsv`.
- Capture viewer: when two shown captures are of the same version, their titles also name the
  capture.
- Docs: `PROXY.md` (how a code patch works, `no_cd`, the run, the cases not tried yet),
  `PC_RUNS.md` (run log, finding 10; the image no longer needed), `CAPTURES.md`, `BUG_LIST.md`
  (section 5: the CD requirement fixed in the port), `engine/pc-system.md`, `NOTES.md`.

### 2026-12-06: The proxy WINMM.dll (plan step 4)
- New `port/build.py`:
  - `exports` generates the export list of this PC's 32-bit `winmm.dll` (193 exports; names and
    ordinals only) as `port/src/winmm/exports.h`, `exports.c` (one forwarding stub per export)
    and `winmm.def`;
  - `winmm` compiles `port/build/WINMM.dll` and `proxytest.exe` with MSVC x86;
  - `test` runs the test program.
- New sources `port/src/winmm/`:
  - `proxy.c`: loads the system's `winmm.dll` by full path and passes every call on. It logs to
    `ncport.log`, wraps the CD-music and joypad calls to log them, and counts every call;
  - `patches.c`: checks that the host is `NC.EXE` 1.0 (time stamp, image size, code CRC32), then
    applies the patches switched on in `ncport.ini`. The import-table hook mechanism and the first
    patch, `registry_log` (watch only);
  - `proxytest.c` (26 checks) and `ncport.ini` (defaults, commented).
- `test_install.py proxy on|off` and a status line; `run_game.py` prints the proxy's log and
  keeps a copy beside the capture.
- Findings (new `docs/PROXY.md`; CONFIRMED by running, two runs without the CD):
  - the game loads our `WINMM.dll` from its folder; the host check recognises 1.0;
  - the import table is filled before the DLL starts, so hooks set at its start hold;
  - at start: `open cdaudio wait`, joypads 0–4, then the registry reads (`HAL`, `VideoMode`),
    then the CD check stops the game ("Please insert CD-ROM and try again.").
- `engine/pc-system.md`: the start-up order corrected and completed (`LSI_Startup` with the
  CD-music open and the WinMM joypad probe; the CD stop at start does nothing), and the registry
  helpers in order. `BASE_ENGINE.md`: route 1's "loads from its folder" and the in-memory
  redirection are CONFIRMED by running.
- `BUG_LIST.md`: **B41**, a registry value longer than expected is written past the game's
  buffer (`LSYS_RegGetValue`; latent; CONFIRMED in the instructions). PC count 22.
- `PC_RUNS.md`: the proxy runs and finding 9; `TOOLS.md`: the compiler in use, capstone in the venv.

### 2026-12-06: First runs of the PC game (dgVoodoo2, in a window)
- System changes, each allowed by the user first: the CD's data track mounted with Windows' own
  mount (ejected again afterwards); the game's registry key in the per-user copy, with
  `HAL\EnableHAL` = 1 for the Direct3D run; the game started through Explorer.
- New `tools/port/run_game.py`: starts `port/game/NC.EXE` (directly or, with `--via-explorer`,
  as a double-click would), logs its windows, the focus and its message boxes, records its window
  (ffmpeg `gfxcapture`, picture only) into `reference/captures/win_iso/`, asks it to close after
  a set time (ends it by force 15 s later), then reports the files and registry values it wrote.
- New `tools/port/regprobe.c`: a 32-bit program without a manifest, like `NC.EXE`, that makes the
  game's registry calls and prints Windows' answers.
- `test_install.py registry create|hal on|hal off|remove`: the game's key in the per-user copy.
- Findings (`docs/PC_RUNS.md`):
  - programs started from our working session get no UAC registry virtualisation, so the
    unchanged game stops at its first settings read; started through Explorer it runs without
    administrator rights, with its key in the per-user copy (CONFIRMED by running);
  - run 2 (Direct3D): logo, intro, title, then **1.7 s of title menu** (B26: at least about
    440 frames a second) and the intro again instead of a demo (both CONFIRMED by running);
  - the software renderer shrinks the window to 320 × 240 during films under dgVoodoo2;
  - **B40**, new: losing the focus can end the game (the inactive repaint gets a DirectDraw
    refusal that LibSys treats as fatal; read in the code, seen once);
  - a close request is ignored while a film plays (bug list, section 3).
- `engine/pc-system.md`: new section "The window procedure" (focus, repaint, close, the window
  pinned at the top-left corner, screen saver refused).
- `BUG_LIST.md`: B40; B26, the missing attract demos and R05 updated with what the runs showed;
  count 21 for the PC.
- `CAPTURES.md`: the PC row and three PC captures (`win_iso_handsoff_01`–`03`). Scene labels for
  run 2 (`docs/captures/win_iso_handsoff_03.tsv`), so the side-by-side viewer shows the PC's
  title menu (1.7 s) next to the PS1's (25–30 s).

### 2026-12-06: Test install of the PC game, and what it needs to start
- New `tools/port/test_install.py`, read only towards the system:
  - `layout`: lays out `port/game/` (git-ignored) from our extracted copy of the CD, as the
    installer did (the CD's `DATA/` folder; 527 files, each checked against the CD hash list;
    `NC.EXE` stays build 1.0, unchanged);
  - `iso`: writes the CD's data track as `work/win_iso/nc_pc_data.iso`, for Windows' own mount;
  - `wrapper dgvoodoo2|none`: puts dgVoodoo2 into the game folder (drawing in a window), or takes
    it out;
  - `status`: shows what the program will find (files, wrapper, drives as the program numbers
    them, the CD check, the registry key in every place Windows may keep it).
- `engine/pc-system.md`, "What the program needs to start", read in the code:
  - the working folder is the install folder;
  - the drive numbering and the CD check, with no volume-name check;
  - the registry helpers create the key and its folders even when only reading, and store binary
    values as type 7;
  - the read order at start: `HAL` before the renderer list, and every setting stays at its
    default while `VideoMode\Mode` is missing;
  - what `NCSETUP.EXE` and the installer wrote;
  - developer switches in `WIN.INI` `[LIBSYS]` (a probably windowed debug mode, untested).
  - Correction: the saved settings are `VideoMode` (Mode, Gamma, Detail), `Sound` (CD, Effect) and
    `Control`; there is no `Device` value.
- New `docs/PC_RUNS.md`: the test install, this PC before the first run, the planned runs and the
  run log.

### 2026-12-06: Side-by-side viewer for the reference captures
- New `tools/viewers/captures.html`: plays the same scene of several captures at once, on one
  shared clock. It lines the scenes up at their start or end, steps 1/50 s, plays the sound of
  one capture, and can go on from scene to scene; a version without the scene says so.
- New `tools/capture/scene_index.py`: builds the page's index (`reference/captures/index.json`,
  git-ignored) from the scene-label files and the capture files.
- New `docs/captures/*.tsv`: the named scenes of the four PS1 captures (141 scenes; times and
  names only). `timeline.py --tsv` prints the skeleton of such a file.
- `tools/viewers/serve.py` also shows `reference/captures/` as `/captures/` (to this PC only).
- Sync, measured in the browser: once running, every capture stayed within 0–26 ms of the clock
  (about a frame), and the capture with the sound plays at its true speed.
- `CAPTURES.md`: "Looking at them side by side". `NOTES.md`: progress.

### 2026-12-06: Reference captures: the other PS1 discs, and the attract loop of every version
- New `tools/capture/timeline.py`: lists the scenes of a capture (all its parts in order) between
  black gaps found by ffmpeg's `blackdetect`, with times, lengths and each part's frame rate.
  `--sheet` writes one picture with a frame of every scene; `--markdown` prints the table for the
  docs.
- Three more hands-off captures (git-ignored), long enough for the whole attract loop: PS1 USA
  (22 min), Germany (22 min), Japan (28 min).
- The attract loop, read in the code of all five programs and CONFIRMED by running on the four
  PS1 discs: a demo after every 750 menu frames without input (30 s PAL, 25 s NTSC); six demos,
  then the intro, in Europe, Germany and Japan; four in the USA. Germany plays exactly like
  Europe. Each loop repeats: USA 9 min 31.9 s, Germany 14 min 31.3 s, Japan 18 min 30.0 s. The
  PC never starts a demo (CONFIRMED in code).
- The demo recordings: three different sets (USA; Europe = Germany; Japan). The PC's demo-level
  files are Europe's with the recording cut out (CONFIRMED as data). New section
  "Attract-demo recording" in `formats/level-data.md`; `UNUSED_CONTENT.md` L21.
- How fast the demos run: a replay's game clock follows the recording, so its speed on screen
  depends only on how fast the console draws. In DuckStation every demo ran 2–19 % faster than
  its recording says the game ran when it was recorded (why: HYPOTHESIS). So the captures are no
  reference for frame pacing in busy scenes, and a demo restored on the PC needs the frame cap
  (B26) first. New section in `CAPTURES.md`.
- B17 corrected: both versions fade out at the end of a demo; the difference is when the fade
  starts (the USA at the end marker, the main line up to 10 steps earlier).
  `engine/versions.md` and `BUG_LIST.md` follow.
- New bug B39 (cosmetic, Japan only): one briefing label reads "level 14" with a small l.
- `timeline.py` and `contact_sheet.py` round a time to a tenth before splitting off the minutes
  (one time had printed as "11:60.0").
- `CAPTURES.md`: the log and a scene table for every capture. `engine/game-flags.md`: "When the
  attract demo starts" for all five programs. `FEATURE_MATRIX.md` (UI) and `NOTES.md` (progress,
  findings, three gotchas) follow.

### 2026-12-06: Reference captures: the PS1 pipeline and the first capture
- New `tools/capture/`:
  - `duckstation_setup.py` sets up the portable DuckStation for faithful captures: the software
    renderer at the console's resolution and dithering, no enhancements, no on-screen messages,
    start paused, the recorder on F9, no update check. It also copies the BIOS images into its
    folder.
  - `winkeys.py` posts key presses to one window of a program we started (the method the user
    chose on 2026-12-06).
  - `ps1_capture.py` boots a PS1 disc, records N seconds with DuckStation's own recorder, closes
    it and files every recording part in `reference/captures/<version>/`.
  - `contact_sheet.py` makes one PNG with a frame every N seconds of a capture, all parts in
    order.
- New `docs/CAPTURES.md`: the capture plan, the log, and what each capture shows.
- First capture: PS1 Europe, hands-off, 7 minutes (git-ignored).
- Finding: PS1 Europe plays six attract demos in turn, one after every 750 menu frames (30 s),
  and replays the intro only after the sixth. The PC's menu replays the intro every time, so the
  unpatched PC shows no attract demos. CONFIRMED in code; the PS1 part also by running.
  Recorded in `engine/game-flags.md`, `formats/videos.md`, `BUG_LIST.md` (section 3) and
  `FEATURE_MATRIX.md` (UI).
- `NOTES.md`: progress, two decisions, three gotchas. `TOOLS.md`: the DuckStation setup and
  ffmpeg's capture inputs.

### 2026-12-06: Phase 2 closed, Phase 3 started
- The user approved the Phase 2 results and the base engine (`NC.EXE` 1.0 from the CD) and started
  Phase 3 (the base running on modern Windows and Linux).
- `docs/PHASE2_REPORT.md` is final; `BASE_ENGINE.md` and `FEATURE_MATRIX.md` record the approval.
- `CLAUDE.md` and `docs/NOTES.md` show the new phase status and the Phase 3 plan.

## Phase 2 (done 2026-12-06)

### 2026-12-06: Phase 2 report
- New `docs/PHASE2_REPORT.md`. It covers:
  - the brief's three Phase 2 deliverables and where each stands;
  - the feature matrix in short;
  - the bug count and the bugs by version group, with the players' reports;
  - the base recommendation;
  - the main findings of each check;
  - the earlier statements Phase 2 corrected;
  - what is still open;
  - what the user is asked to approve, with the proposed first Phase 3 steps;
  - numbers.
- Originals verified unchanged (589 files, 0 problems).
- `NOTES.md`, `CLAUDE.md`: Phase 2 is marked as reported and waiting for approval; Phase 3 does not
  start before it.

### 2026-12-06: Base engine recommended
- New `docs/BASE_ENGINE.md` recommends the PC program `NC.EXE` 1.0 from the CD, unmodified, as the
  base (for the user's approval). It covers:
  - the evidence (main line, the PS1's own game code on Kalisto's PS1 library layer, the data of
    PS1 Europe, the developers' debug names, the best renderer, a patch-friendly layout);
  - every candidate and why not (the unseen 1.2 patch, the four PS1 programs, the N64, a
    new engine);
  - 1.0 against 1.2;
  - what the base lacks and which donor brings it, by phase;
  - the patching approach: a proxy `WINMM.dll` patching in memory first, a patched copy with an
    added section as the fallback, dgVoodoo2, Wine or Proton;
  - the risks still to settle in Phase 3.
- New tool `tools/inventory/peinfo.py` shows a Windows program's layout for patching:
  - header, flags, sections and their free space, room for new sections, overlay and debug data;
  - imports, and with `--caves` the filler runs in the code.

  On `NC.EXE` it shows:
  - a fixed load address (no relocations, no ASLR or DEP flag) and an empty checksum;
  - 10 free section slots, and no code gap longer than 15 bytes;
  - 15,680 line-number records and 464 KB of debug data.
- `docs/engine/pc-system.md` gains every thread, timer and probe call by routine: one loader thread
  in the movie player, suspended and resumed; the `GetDXVersion` DLL probes; the CD and memory
  checks; WinMM for the joypad and the CD music.
- Checked on this PC: `WINMM`, `DDRAW`, `DINPUT` and `DSOUND` are not on Windows' `KnownDLLs`
  list, so a proxy DLL in the game folder can stand in for them.
- `FEATURE_MATRIX.md`: the base preview is replaced by the recommendation, and the intro notes the
  combat update. `engine/architecture.md` points to the routine-by-routine evidence. `NOTES.md`:
  step 4 is done.

### 2026-12-06: Combat numbers compared in all six versions
- New `docs/engine/combat.md`: where the per-type life records (8 bytes) and damage records (one
  byte per attack number: 52, on the N64 53) are in every version, what each byte is used for,
  where every attack number comes from, the damage formula (`GT_GetSubLiveVal`), what a hit does
  (`GT_PersoTouchePersoPower`), blocking, burning and cutting, the main-line values, and every
  difference per version in the data and in the code.
- New tool `tools/engine/combat.py`: `types`, `record`, `diff` (every value that differs from the
  PC, comparing same-set rows first), `hits` (hits to kill per creature with the game's formula)
  and `export` (JSON to the git-ignored `work/viewers/combat/`).
- New viewer `tools/viewers/combat.html`: life and block per type, every damage byte as a heatmap
  with the differences from the PC ringed, a hits-to-kill calculator both ways (weapon level,
  Easy, boss level), and the list of differences. It holds no game data; it reads the export.
- Findings (CONFIRMED in code / as data): the PC, Europe, Germany and Japan have the same numbers
  in all 59 level sets; enemy records are the same in every level, and a Play Monster set's hero
  row copies the played monster's record. The USA tunes the heroes per level and changes four
  creatures; it also doubles Easy's damage in the boss levels. Japan's Easy halves every type's
  block chance at level start (the "halved level-start value" left open in versions.md) and the
  damage the hero takes. The N64 reads four bytes as switches (repellent, freeze, napalm, and a new
  CUT byte), makes the pistol useless on four creatures, triples MAP18's object damage on the
  heroes and gives the later demons their own type (38). Its level numbers are the PC's MAP
  numbers. New bugs **B36** (the hit counter's time window never resets; all six programs), **B37**
  (one combo per hero hits nothing: action 28 is listed twice in the action table, 29 never; all
  six) and **B38** (the Cut Body cheat refuses the final Boss's only cuttable part; Japan and the
  N64 fixed it).
- Updated: `FEATURE_MATRIX.md` (summary rows, sections 6, 7, 9 and 14), `BUG_LIST.md` (B36–B38,
  count), `docs/engine/versions.md` (Japan's halved value explained, two USA rows),
  `docs/engine/options.md` (the USA's boss-level doubling), `docs/engine/items.md` (the N64's item
  switches), `docs/formats/n64-models.md` (the 53-byte records; open question answered),
  `docs/formats/level-data.md` (record bytes), `UNUSED_CONTENT.md` (L20), `docs/NOTES.md` (step 3
  finished, four gotchas).

### 2026-12-05: Renderers compared: filtering, perspective, depth, blending, fog
- New `docs/engine/renderer.md`: how the PS1, the PC (software, Direct3D, PowerVR) and the N64
  draw: texture filtering, perspective correction, hidden surfaces, the draw distance, the PS1's
  four blend modes, the software renderer's "Details" levels and the hidden screenshot key.
- New tool `tools/engine/renderer.py`: `pc` lists the Direct3D render states the PC sets at start
  (following the pushed values through the code's branches, so a setting that depends on the
  card shows both values); `pc --all` adds the per-batch blending of the face-list routines;
  `n64` decodes the N64's F3DEX2 set-up display lists (geometry mode, other-mode words, the
  blender formula, the colour combiner, fog) and shows the code that uses each list.
- Findings (CONFIRMED in code / as data): the PC lists its hardware renderers only when the
  registry value `HAL\EnableHAL` is set (else software only); Direct3D textures are always
  perspective-correct and bilinear-filtered whenever the card can; a depth buffer only with
  `HAL\ZBuffer`, which the setup file gives to no Direct3D card, so polygons are drawn in the
  PS1's ordering-table order; the draw distance is a fade to black (PS1 and PC) from 3,050
  (1,750 in fights); the PC draws the PS1's subtract mode as a 50 % mix and add-a-quarter as a
  full add (new bug **B35**); "Details" exists only in the software renderer (Low flat shading,
  Medium Gouraud, High perspective-correct; hidden F1–F3 keys); `-AGP` puts textures in AGP
  memory; Alt + S saves screenshots when `WIN.INI` `[LIBSYS] Master=FALSE` (`UNUSED_CONTENT.md`
  L19). The N64 draws a 512 × 240 picture with bilinear filtering, perspective correction, a depth
  buffer and hardware fog to black, and has no add or subtract render mode anywhere in the ROM.
- Updated: `docs/engine/pc-system.md` (correction: `HAL` is a registry folder, not a value; the
  `EnableHAL` gate; `-AGP`), `FEATURE_MATRIX.md` section 1 and the summary row,
  `BUG_LIST.md` (B35, a sorting row in section 3, the `EnableHAL` trap in section 5, count),
  `UNUSED_CONTENT.md` (L19), `docs/NOTES.md` (step 3 entry, five gotchas).

### 2026-12-05: Options compared: start values, Easy / Hard, hints, brightness, rumble
- New `docs/engine/options.md`: the settings block (`game_pref`) field by field, every version's
  start values, what Easy and Hard change per version, the "Use Item" pickup help, the per-level
  combo hints, what View Combos does, the brightness slider's two models, and the vibration /
  Rumble Pak code of Japan and the N64.
- New tool `tools/engine/options.py`: `defaults` **runs each console program's own start-value
  routine** in the MIPS runner and prints the block it leaves (`--unused` runs the uncalled copy
  in `PSX2.EXE`); `tests WORD BIT [VER...]` lists every routine that tests, sets, clears or
  toggles one settings bit, with the masks (lui + ori masks and clear masks included).
  `tools/engine/mips_run.py` can now run any program (`Machine(ver, prog=...)`) and
  `ps1_compare.Mips.ps1_file` opens any PS-X EXE of a disc.
- Findings (CONFIRMED by running / in code): the PS1 start values are set by the disc's **boot
  program**, not by `PSX2.EXE`, whose copy is never called (`UNUSED_CONTENT.md` L18). **PS1
  Europe, Germany and the USA start on Hard**; Japan, the N64 and the PC on Easy. Brightness
  starts at 0 (USA), 30 (Europe, Germany), 32 (N64), 64 (Japan, PC). Japan starts with Vibrations
  On and View Combos Off (versions.md's guess "Off, Off" corrected); the N64 with View Combos,
  Rumble Pak and Adrenaline On. **The N64's Easy is Europe's** (double damage to enemies except in
  the boss levels, 1.5 × slower drain, the pickup help) with none of Japan's additions: the
  FEATURE_MATRIX open check is done. The pickup help appears only **in the first level** (first
  two pickups) on every console. The per-level **combo hint** is Easy-only on the PC, Europe,
  Germany and the USA; Japan and the N64 show it with View Combos On on either difficulty. N64
  View Combos = the combo list and the hints, not the pickup help. **The N64 brightness slider
  takes a darkness (128 − slider) off the shade through the graphics chip's environment colour**,
  where the PS1 and PC add the slider to every vertex colour. Rumble: Japan's start routine is
  0x80071054, the N64's 0x8004702C with the same record layout; the N64 starts two effects (14,
  15) Japan does not have. Europe's routine 0x800673A4 is the password checker. Save record
  +0x12E = the item kinds the hero has had (enemy drops choose from them).
- Updated: `engine/menus.md` (short-answer rows, N64 start values, Light Management, B25's
  effect, Japan's View Combos), `engine/versions.md` (pickup help first level only, start values,
  the password checker), `FEATURE_MATRIX.md` (Difficulty row and section 9, N64 graphics row, UI),
  `BUG_LIST.md` (B25's effect), `formats/saves.md` (+0x12E), `engine/game-flags.md` (Hard at
  power-on, word 1 0x10), `UNUSED_CONTENT.md` (L18), `NOTES.md` (step done, five gotchas).

### 2026-12-05: Saves and passwords compared, the N64 Controller Pak decoded
- New `docs/formats/saves.md`: the 384-byte save record of every version (a PS1 memory-card save:
  header, Shift-JIS title, icon, then the game's data and a byte-sum checksum), where each version
  keeps it (PS1 one save per card under its regional name; N64 one Controller Pak note, company
  "52", game code "NNCE", "NGHTMR CREATURES", 2 pages; PC six files `nightmare.0`–`5`), the N64's
  Controller Pak wrappers and libultra routines, the save checks and menus, loading per version,
  and the password format.
- **Checked by running the original code** (new `tools/engine/mips_run.py`, a small MIPS
  interpreter): the N64's own save routine on marked values (every field lands at the PC's
  offset, big-endian; no icon; the 16-bit option word's bits mapped one by one; N64 Reduce = word 1
  0x800000), the N64's find routine (the note's identity and letter table), and the password
  encoders and checkers of PS1 Europe, Germany, USA and the N64 on all 10,560 game states and
  24,561 typed passwords (new `tools/engine/passwords.py check --all`): all match one format.
- The runner sets the PS1 `$gp` from the start-up code (the EXE header's field is 0) and clears
  the N64 variables area as the boot code does; both found while testing.
- Findings: the consoles' password start sets `game_pref+4` 0x8000, so the level file's item
  stock is used (corrected in `engine/game-flags.md`, `engine/items.md`, `UNUSED_CONTENT.md` L14:
  it was called dormant); the PC's load keeps its own volume and brightness by design; only the
  PS1 fills the save icon (the PC and N64 copy routines are empty).
- `docs/BUG_LIST.md`: new **B31** (the N64 save never checks the write or a free note slot),
  **B32** (showing a password lowers lives above 31 to 31), **B33** (Europe, Germany and the N64
  refuse one valid password), **B34** (USA: a finished-game password leaves the level counter at
  20). Counts USA 18, Europe 8, Germany 8, N64 6.
- Corrected: `engine/versions.md` `CARD_LoadOurGame` row (a saved level 20 means "finished", and
  the loader unlocks entries 8, 0 and 3 rather than switching cheats off); `engine/menus.md`
  (entry flag 0x100000 = the password field; the N64 option bytes are the save buffer; a loaded
  game keeps its View Combos setting).
- New viewer `tools/viewers/saves.html`: make a password, type one and see what each version
  does, read your own save files (PC files, PS1 memory card images, N64 Controller Pak images,
  single exports) in the browser, plus the version and layout tables. No game data inside;
  tested with made-up saves (the N64 one written by the N64's own save code).
- `docs/FEATURE_MATRIX.md` (Extras: the open check "N64 saving" done; Saving row),
  `engine/cheats.md`, `engine/pc-system.md`, `formats/n64.md`, `NOTES.md` (step done, three
  gotchas).

### 2026-12-05: Controls code compared in all six programs
- New `docs/engine/controls.md`: the buttons the game code sees, the PS1 controller routine and
  its stick limits, calibration, the hero's moves, the PC's pretend pad, bindings, defaults, fixed
  keys, key capture, DirectInput joypads and the Xbox trigger rule, the N64's translator,
  proportional control, button pictures and Rumble Pak, controller 2, a version table and port
  notes, with addresses in the PC, PS1 Europe / USA / Japan and N64 programs. Everything from the
  code and the help pages; nothing run.
- Findings (CONFIRMED in code): all six run the game on the PS1 controller's 16 button bits. **The
  PS1 analog stick moves the hero** (was an open check): a half push walks carefully or turns at
  half speed, a full push runs, with the calibration limits (same defaults in every version). **The
  PC always reports a digital pad**: a stick is four on/off directions from 56.25 % of its travel,
  and the PS1's analog code in the program never runs. The USA's hero code has no pad-type test
  (slow turn while blocking on a digital pad); Japan dropped the right stick and the stick clicks.
  The N64 puts a translator in front of the PS1 code and makes turning, walking and running follow
  the push; it uses an item with L or Z and opens the map only from the pause menu. Pressing L1 + R1
  is "Turn Back". Controller 2 is read everywhere but used only as "any button".
- `docs/BUG_LIST.md`: new **B29** (a PC game pad cannot open the pause menu: Escape only) and
  **B30** (the PC calls Right Ctrl "RIGHT ALT", and keys without a name cannot be assigned); section
  3: the USA's slow turn while blocking, PS1 diagonals (HYPOTHESIS), the PC's fixed movement keys;
  report **R06 explained**: the game reads one Z-axis direction, which Windows gives both Xbox
  triggers. PC count 14 → 16.
- `docs/engine/cheats.md`: the button names are now CONFIRMED in code, and a new column gives the
  N64 buttons for every code (R, L, C-up, C-right, confirmed with Z). Corrected: Select opens the
  map, not an item board.
- `docs/UNUSED_CONTENT.md` L17: the PC's dormant analog code, an uncalled sensitivity routine and
  key map, N64 leftovers.
- New viewer `tools/viewers/controls.html`: what each version does with a stick push of a given
  size, straight or diagonal (zones, a table view, a live readout), and the button table for every
  version. Pure calculation, no game data.
- `docs/FEATURE_MATRIX.md` controls row and section, bugs section; `engine/versions.md`,
  `engine/pc-system.md`, `engine/game-flags.md`, `engine/menus.md`, `formats/n64.md`,
  `NOTES.md` (step done, four gotchas).

### 2026-12-05: Camera code compared in all six programs
- New `docs/engine/camera.md`: how the camera works, one frame step by step (boss cameras, orbit
  camera, fight framing, follow points, distance, wall search, draw distance, heights, speed limit,
  angles), the tuning numbers, the routines' addresses in the PC, PS1 Europe / USA / Japan and N64
  programs, version differences, dead and dormant code, port notes. Everything from the code; nothing
  run.
- Findings (CONFIRMED in code): the same follow camera and numbers in all six programs; no player
  camera control in any. The PS1 eases a fixed step per frame and limits the camera to 41 units a
  frame. The PC and N64 read a millisecond clock, but their extra steps for slow frames are tiny,
  so the camera still eases once per drawn frame, and their speed limit, written
  `41 × (ms × 30 + 500) / 1000`, is 41 per 1/30 s plus 20.5 per frame (1,845 units a second at 30
  fps against the PS1's 1,230; 4,182 at 144). Added to B26 as evidence.
- N64 differences: no shorter draw distance when a fight is framed (3,050 against 1,750); its own
  main-menu background camera built on the old hero camera; that camera's distance 380 instead of
  725; the top-down camera routine is present but uncalled.
- Explained flags: word 1 bit 0x20 = the orbit camera is on (HYPOTHESIS: the death camera); word 1
  bit 0x800000 = the dormant top-down camera (`Do_mode_LikeLoaded`); word 0 0x8000000 is also set when
  the orbit starts; word 0 0x80000000 would force the orbit. `docs/engine/game-flags.md` updated.
- The camera shot record (game data +0x1750) is position + angles: CONFIRMED (was HYPOTHESIS in
  `docs/formats/level-data.md`).
- `docs/UNUSED_CONTENT.md` L16: 13 dead routines of an older camera on the PC; the top-down camera.
- New viewer `tools/viewers/camera_timing.html`: what the frame rate does to the camera (catch-up
  curves, speed limits, a table view, a frame-rate slider). Pure calculation, no game data.
- `docs/FEATURE_MATRIX.md` camera row and section, `engine/timing.md`, `engine/versions.md`,
  `BUG_LIST.md` B26 and NOTES (step done, two matcher gotchas) updated.

### 2026-12-05: Hero palettes checked; the character palette tables are the frozen look
- **Correction**: the model comparison said the viewer drew the N64 hero almost black because our
  export did not apply the character palette tables. Wrong: the hero has no such tables, and its
  palettes are the PS1's colour for colour, so its dark look is the real one. Corrected in
  `docs/formats/n64-models.md`, `docs/FEATURE_MATRIX.md`, the note of
  `tools/viewers/model_compare.html` and the docstring of `tools/formats/n64_models.py` (the export
  needs no change).
- New in `docs/formats/n64-models.md` "Character palette tables" (CONFIRMED in the code and on all
  22 levels): where the N64 keeps the tables (`game_data` +0x704 / +0x7A0, 39 types × 20
  palettes); 36,038 of 36,227 creature faces use their normal table; the alternative table is the
  **frozen look** (freeze potion → `GT_SetPeopleFreezed` → frozen bit → palettes swapped at draw
  time; bluer and darker for 58 of 64 differing tables, black for the bats); the PC refuses to
  freeze hounds and demons in code, the N64 reads a per-type byte (Crowley, hound, Boss, bats
  refused; the demon allowed); 189 N64 faces have no frozen colour (Yeti, Nadia, Jose).
- `docs/formats/level-data.md`: the open question "when the alternative tables are used" is
  answered (the frozen look, with the PC routines); `effects.md` and `engine/items.md` cross-link.
- Measured what the 3,883 flat → textured N64 faces add (texels under each face against the PS1
  flat colour): on the hero almost nothing (black stays black, dark red stays dark red; two parts
  gain fold shading); real changes only on the Spider, Insect, Boss, Banshee, Zombie, Faceless and
  85 object faces. Phase 4/5 candidates updated in FEATURE_MATRIX "Models".
- NOTES: step done, two gotchas (Ghidra hides `__fastcall` register arguments; compare palettes
  before blaming a dark model on a missing step).

### 2026-12-05: N64 and PS1 models compared mesh by mesh
- New `tools/formats/model_compare.py`: pairs every N64 mesh with its PS1 Japan counterpart (the
  hero; characters by creature, since MAP15 moved the Snake to slot 0; placed objects by position
  and facing; template slots by shape, since the N64 shifted them by one from slot 327), then
  compares positions (same / moved / trimmed / extended / nudged / reshaped / different) and faces
  (by corners, because the two exports split quads along different diagonals): faces in one
  version only, flat ↔ textured, back faces. Output for the viewer in `work/viewers/models/compare/`
  (`--level K` updates one level and keeps the others in the index).
- New viewer `tools/viewers/model_compare.html`: PS1 Japan and N64 side by side with one camera,
  faces of one version marked, flat faces marked, a whole owner on a grid, links by `#level=&item=`.
- `n64_models.py` export marks cross-part meshes (`cross_part`: faces not exported), so they are
  never paired by shape alone (one had been paired with a MAP17 object).
- Findings (`docs/formats/n64-models.md` "Compared with PS1 Japan", FEATURE_MATRIX "Models"):
  4,036 of 4,423 pairs have identical positions; the N64 has about 10 % fewer faces, nine tenths
  of them back sides of double-sided surfaces (16,790 → 7,394); 3,883 faces flat on the PS1 are
  textured on the N64 (the hero's 123 per level); edits on Faceless, Banshee, Pepys, Snake and Jose
  parts and about 210 objects; the only sizeable new models are templates 362/363 (MAP19, MAP21);
  MAP15's Zombie is gone; the N64's extra Crowley in MAP19 is MAP11's model. The PC base keeps
  the fuller models.
- NOTES: step done, two gotchas (compare faces by corners; reload an edited viewer with `?v=`).

### 2026-12-05: Players' bug reports, matched against the code
- `docs/BUG_LIST.md`: new section 7 **Reported by players** (R01–R11, each in our own words with
  its source: retrorenew.net's PC guide and comments, shoober420's install guide, speedrun.com's
  news and forum), plus notes on the official patch 1.2 (not in our copies; our PC program is
  version 1.0) and the community's PC patch (not downloaded). Three new PC bugs found in the
  code while matching them: **B26** no frame cap (the PS1 caps at 30 / 25 frames with
  `VSync(2)`, the PC's `VSync` is empty, and 17 routines step once per frame: the cause of
  "runs too fast"), **B27** the joypad's d-pad is never read, **B28** a crash or forced quit
  shifts the saved resolution. Section 5 rewritten from the code; new limit row (16-bit 4:3
  modes only). PC count 11 → 14.
- New `docs/engine/pc-system.md`: command-line switches (`-PC`, `-D3D`, `-AGP`), start-up order,
  renderer list and automatic choice (PowerVR whenever an `SGL.DLL` loads), the video-mode
  filter and its signed video-memory test, saved settings and the crash fallback, joypad
  reading, CD check, where saves and settings go.
- `docs/engine/timing.md`: new section "No frame cap on the PC" (what follows the clock and
  what steps per frame; a screen fade is 30 frames) and the port's baseline fix (cap at 30).
- Corrections: the 3dfx **Glide renderer is never called** in the 1.0 program (no call, no
  pointer): `docs/engine/first-look.md`, `architecture.md`, `FEATURE_MATRIX.md` and
  `BUG_LIST.md` said it was one of the renderers.
- `docs/FEATURE_MATRIX.md`: Graphics (renderers, modes, frame cap), Controls (d-pad), Bugs and
  Extras (where the PC saves) updated. `docs/NOTES.md`: step done, Phase 1 lead 1 mostly done,
  two new gotchas (sites that block automated reads; Ghidra's duplicate routine names).

### 2026-12-05: Cutscene quality, and what the N64 shows instead
- New tool `tools/formats/video_quality.py`: data per frame (`stats`: PS1 quantisers, bytes),
  picture measurements on frames matched between versions by correlation (`pictures`: colour
  steps, brightness and grade, colour strength, block edges, detail, likeness), sound
  measurements (`sound`) and matched stills (`stills`).
- New viewer `tools/viewers/video_quality.html`: the same frame in each version side by side
  (PS1, PC as stored, PC as shown), a magnified crop, a "brighten ×4" switch, and the tables.
- `docs/formats/videos.md`: new Quality section (PS1 pictures best: 24-bit against the PC's 5 bits
  per channel, the PC's 20 × 20 colour blocks and desaturating display table; sound: no winner
  by measurement) and N64 section (no videos: the intro and ending are scenes in level 22 and
  map 19 with story pages; a story page before every level).
- Corrections: Japan's intro is **not re-cut** but the Western cinematic frame for frame,
  re-encoded brighter (the brightness difference had hidden the match); the PC intro's
  brightness is a different grade, not an effect of the 5-bit planes; **N64 level 22 is used**
  (the intro scene), not unused (`docs/formats/n64.md`, `docs/UNUSED_CONTENT.md` L9).
- `docs/FEATURE_MATRIX.md`: Cutscenes filled in; Level layout and Extras updated for level 22
  and the N64's story pages.

### 2026-12-05: Menus and options of every version
- New tool `tools/engine/menus.py`: finds the menu table in any of the six programs and dumps it
  (`dump`), compares two versions screen by screen (`compare`, matched by their texts), and shows
  where a table sits (`where`).
- New `docs/engine/menus.md`: the shared table layout and flags, the table address in each
  program, every screen per version, the options decoded from code (Japan, N64), the leftover
  screens, and what this means for the port.
- `docs/FEATURE_MATRIX.md`: Controls, Difficulty, UI and Extras filled in; the statistics screen is
  in every version (not an N64 extra); the PC's resolution and detail choosers noted under Graphics.
- `docs/BUG_LIST.md`: B25 (N64: "View Combos : Off" is switched back On by menu jumps; cause
  CONFIRMED in code, effect HYPOTHESIS); two PC notes (no Easy pickup help; unreachable screens).
- Corrections: `docs/engine/versions.md` (the PC lacks the Easy pickup help), `docs/engine/cheats.md`
  (the N64's option bits), `docs/UNUSED_CONTENT.md` L15 (leftover screens).

### 2026-12-04: First bug list and feature matrix
- New `docs/BUG_LIST.md`: 24 bugs (B01–B24) found in Phase 1, each marked per version (has it,
  avoids it, not checked), with status and evidence; the USA program's missing main-line fixes
  listed one by one; limits to review, defects of our copies, Phase 3 compatibility items.
- New `docs/FEATURE_MATRIX.md`: the brief's 15 aspects, what each version does, the best version
  so far with its confidence, and the open check that will settle each row.

### 2026-12-04: Phase 1 closed, Phase 2 started
- The user approved closing Phase 1 and starting Phase 2 (compare versions, choose the base).
- `docs/PHASE1_REPORT.md` is no longer a draft: the reference captures move to the start of
  Phase 3; the other open items stay listed in its section 8.
- `CLAUDE.md` and `docs/NOTES.md` show the new phase status and the Phase 2 plan.

## Phase 1 (done 2026-12-04)

### 2026-12-04: Phase 1 report drafted
- New `docs/PHASE1_REPORT.md` (draft for review): the brief's Phase 1 items and their status,
  what is decoded per version, the engine, the 14 unused-content leads, version differences and
  bugs found so far (input for Phase 2), and what is still open (above all: no reference
  captures yet). Phase 2 not started.

### 2026-12-04: German program compared with Europe
- New local Ghidra export of the German `PSX2.EXE`; `ps1_diff.py eur ger --c` read change by change.
- `docs/engine/versions.md` "Germany against Europe": the black blood (the blood's light colour
  cut to its green part, in two routines), the menu band removed, two Sony library routines;
  5 of the 10 listed routines are only shifted routine boundaries.
- German level-file bytes explained (`.001` offset 12 = the `.004` checksum; `.004` bytes =
  run-time leftovers, HYPOTHESIS); `INVENTORY.md` §6.2 updated.

### 2026-12-04: The two game flag words mapped
- New tool `tools/engine/pref_bits.py`: lists which PC routines set, clear, toggle and test each
  bit of `game_pref+0` and `game_pref+4` (words, local copies, pointer copies, single bytes).
- New `docs/engine/game-flags.md`: meaning and status of every bit; the level flag word in `.003`
  (0x6320) with each level's value; the two demo modes; the level's own item stock.
- Corrected: the `game_pref & 0x30` modes are demo playback, not a 2-player mode (`items.md`,
  `level-data.md`, `versions.md`, `UNUSED_CONTENT.md`).
- `level-data.md`: `.003` 0xF4 / 0x110 (a starting item stock) and 0x6320 (level flags) added.
- `UNUSED_CONTENT.md` L14: flags the code reads but nothing switches on.

### 2026-12-04: GAT gun checked on every version
- PS1 USA and Japan animations exported (local data); `P00GUNM1` has the same four events and no
  throw or shot event on all six versions, and event 26 (throw, Crowley's CHC) is the same
  everywhere. The animation looked at in the skeleton viewer (one "bring it up" movement).
  `items.md`, `UNUSED_CONTENT.md` L13 and `events.md` updated.

### 2026-12-04: Item effects and the game clock
- New `docs/engine/timing.md`: the game clock counts 1,200 units a second on every PS1 version
  (×20 at 60 Hz for USA / Japan, ×24 at 50 Hz for Europe / Germany) and 1,250 on the PC, which
  imitates vsync from `GetTickCount` (16 ms steps, at most 3 per frame). Two leftover PC debug
  keys (V, X) and the `WIN.INI` `[LIBSYS]` switch. New row in `versions.md`.
- `items.md`: what FLH, REP, ATR, ATO, the GAT gun and the pistol do, with durations in seconds
  and the character flags they depend on (hero bit, "Play Monster" bit, trap flag). ATO
  corrected: enemies fight each other (not "enemies take full damage").
- `UNUSED_CONTENT.md`: new L13, the GAT gun never fires (its animation has no throw or shot
  event in any exported version); L12 gets ATR's effect.
- `events.md`: event 26 (throw; Crowley throws the CHC stick), 51 (the pistol shot), 40 (only in
  the GAT animation).

### 2026-12-04: Item pick-ups counted in every version
- `items.md`: placed pick-ups per kind for the PC, the four PS1 discs and the N64. PC = Europe =
  Germany = Japan; the USA swaps a few in seven levels; the N64 stores the kind in the object
  record (+0x34, also in `n64-models.md`) instead of a name and has 12 more lives in MAP20.
- Item 1 (`FIOL_ATR`) is placed in no level of any version and no code gives it: new entry L12
  in `UNUSED_CONTENT.md` (a cut item, Phase 5 candidate).

### 2026-12-04: The 16 item slots named
- New `docs/engine/items.md`: slot → object → developer name (`FIOL_EXP`, `FIOL_FRZ`, …,
  `XTRA_AMO`, `FIOL_LIV`) → model → what the code does, from the PC code, checked in the level
  data and in all three PS1 programs (identical slot table). Item 1 (`FIOL_ATR`) is never placed
  in a PC level (HYPOTHESIS: unused). Japan's Hard-mode lock and upgrade rewards re-read with the
  names (`versions.md`).

### 2026-12-04: PS1 Japan program compared with Europe, routine by routine
- New Ghidra pre-script `tools/ghidra/SetProgramOptions.java`: sets program options before the
  analysis. Used to give the Europe and USA programs the Psy-Q 3.6 signature set ("PsyQ Version"
  3611), so their Sony library routines get names like Japan's (the add-on reads their stamp as
  "360", a set it does not have). `analyze.sh` header and `docs/TOOLS.md` explain it.
- `tools/engine/ps1_diff.py`: library routines are shown and compared by their Sony names;
  `--c` ignores indentation (code that only moved into a new `if` is not a change); the GTE
  instructions that capstone skipped silently are now decoded and compared (the counts did not
  change).
- New Ghidra export of the PS1 Japan program (`work/ghidra/ps1_jpn`, not in git); Europe and USA
  re-exported with library names.
- Results in `docs/engine/versions.md` ("Japan against Europe"): 119 of Japan's 248 changed
  routines are a newer Sony library (Psy-Q 4.0 with the pad library). Japan-only game features:
  DualShock vibration with a "Vibrations" option, a "View Combos" option, more Easy / Hard
  effects (the difficulty option itself is on every version), weapon-upgrade rewards, level names
  in the level chooser and pause screen; the same game data laid out smaller (compact faces, RS
  unpacker: matches `level-data.md`); two fixes the PC lacks (Phase 4 candidates after an
  emulator test). The 55 routines both the USA and Japan changed are separated.
- `cheats.md`: Japan's option bits in `game_pref+0x22`; `level-data.md`: the code confirms the
  Japan layout.

### 2026-12-04: PS1 USA program compared with Europe, routine by routine
- New tool `tools/engine/ps1_diff.py`: compares two PS1 programs routine by routine (addresses,
  branch targets, stack offsets and register choice masked), pairs the routines, lists every
  change with its PC name; `--c` shows the changes as Ghidra's decompiled C. Routines include
  `main` (reached by a jump) and the entry point.
- Ghidra exports of the PS1 USA and Europe programs (`work/ghidra/ps1_usa`, `ps1_eur`, not in
  git): the PS1 loader works headless through `tools/ghidra/analyze.sh`.
- Results in `docs/engine/versions.md` ("USA against Europe"): Germany changes 10 routines, the
  USA 154, Japan 248. The USA differences are Europe's PAL adaptations (11), renumbering, dozens
  of fixes and refinements the USA program lacks (Europe, Japan and PC have them; 10 checked in
  `NC.EXE`) and a few USA-only bits. HYPOTHESIS: the USA program is an older snapshot of the code.
- The USA program names character type 1 "Shirley" (Nadia elsewhere; her texture page is
  `_SHIR01`): corrected in `level-data.md`, new note in `UNUSED_CONTENT.md` L5. Event 231 is not
  handled by the USA program (`events.md`); its `main` returns to level 0 after MAP20
  (`cheats.md`).

### 2026-12-04: PS1 programs checked against the PC
- New tool `tools/engine/ps1_compare.py`: finds the PS1 routine that matches a named PC routine
  (by the numbers both use), compares their flag bits, compares the object scripts of the PC, the
  four PS1 programs and the N64, and prints any script's code side by side.
- The object scripts are the same in every version (the same 56 numbers without code, the same
  heights, sectors and character IDs); the PS1 trigger and sector-flag code uses the PC's bits.
- PS1 USA alone differs: MAP11's three barriers rise at 5 units per frame instead of 8, two
  character flags (trap, set on fire by the hero) are numbered the other way round, and a
  body-part field sits one bit lower. New page `docs/engine/versions.md`.
- Found an unused trigger option: step triggers limited to the upper floor of their sector (no
  level of any version uses it); `lev_triggers.py` names it. Documented the pick-up state bit
  of object word +0x30.

### 2026-12-02: N64 light levels and zones
- Found the N64's light-level table (in its level directory, read by the floor code; equal to
  the PC's in every level) and its visibility zone lists (in the map file's header, where every
  version keeps them; the PC reads a copy).
- `lev_map.py` exports light levels and zone lists for every version; the level viewer's light
  and zone views now work on the N64 too.

### 2026-12-02: Floor types and sector word 1
- The "floor types" are light levels: an index into the level's grey light colours, which
  characters, objects and effects standing on the floor take. The rest of the sector's second
  word: visibility zones with hide lists (occlusion culling) and the edges the in-game map
  draws. Checked against the floors' shading, the walls and the zones' geometry.
- `lev_map.py` exports the light levels and zone lists; `levels.html` "highlight sectors" shows
  light levels, zones and map lines.

### 2026-12-02: Sector flags
- Decoded the sector flag word from every routine that tests it: floor materials (water, deep
  deadly water, fire floors, on both floors), obstacles (blocked for the hero; broken by a blow or
  by fire), barriers for the other characters, footprints, footstep sounds, hidden floors, drawing
  bits, and the break sound and message in the second word. Five bits remain without a reader.
- `levels.html`: "highlight sectors" outlines the sectors of a chosen meaning and counts them.

### 2026-12-02: Wall part roles
- Decoded what the three wall parts of an outline edge are: A = the lower wall, B = a middle wall
  filling an opening (it stands, or is broken; some the hero's blow smashes, others only a
  trigger), C = the upper wall (lintels, the sides under raised floors). Confirmed in the drawing,
  breaking and collision code and on the heights of every wall.
- `levels.html`: checkbox "wall parts" tints walls by role.

### 2026-12-02: N64 wall textures
- Decoded how the N64 textures its walls: the PS1 wall parts stay, but a byte stream after the
  shade bytes splits each part into texture groups (vertex mask, page, tile, palette), and the
  polygon lists name a group and carry texel coordinates. Checked on every wall against PS1
  Europe: nearly all quads map, tiles match, most coordinates match within 2 texels.
- `lev_map.py n64_usa` exports the N64 walls textured; `levels.html` draws them and now shades
  N64 surfaces with shade / 255 (they were drawn too bright).

### 2026-12-02: N64 objects
- Decoded the N64's level objects: the same records in a new layout, moved tables (objects,
  animations, boss block), sector numbers converted to the N64's own records, and the objects
  of seven levels renumbered with every reference carried along. Compared with PS1 Japan: 3,815
  of 3,839 objects match; about 30 gameplay edits, 24 objects added and 56 dropped.
- `lev_triggers.py` reads the N64 too; `n64_models.py export` writes the N64 objects (placement,
  trees, animations, triggers) for the viewers; `levels.html` shows them.
- Fixed `n64_models.py`: it walked the N64 objects at the PC's offset (object labels 10 slots
  off, 439 template meshes missing from the export).

### 2026-12-02: Object triggers
- Decoded what sets level objects in motion: each object's behaviour record is a small state
  machine (idle, state 1, state 2, removed) with a script per state; triggers are the hero
  stepping into a sector, blows, fire, other objects, characters waking, character animations,
  death scripts, the boss routines and timers. Character start positions and the camera shots
  objects cut to are decoded too. Corrected event 70: it marks where a moving object arrives.
- New tool `tools/formats/lev_triggers.py` (per-level listing and survey); `lev_models.py`
  exports the triggers; `levels.html` draws them (checkbox "triggers") with an explaining list.
- Unused-content leads: ten scripts no level uses (one crushes the hero), objects nothing sets
  off (MAP7's camera tour), dead references (UNUSED_CONTENT L11).

### 2026-12-02: Object placement
- Decoded where level objects stand: position, orientation (the stored angles stand every object
  up and give its facing), grid cell and sectors, checked against the map (objects rest on the
  floor to a median of 1 unit). Objects without sectors are templates placed at run time.
- `lev_models.py` exports every placed object with its placement; `levels.html` shows the objects
  in the 3D level (animated ones moving), `models.html` assembles static objects too.

### 2026-12-02: Animated level objects
- Decoded how level objects (doors, gates, chains, chests …) are built and animated: their scene
  tree, a channel table like a character's, and their own animation; they stand up with the
  characters' display turn (`docs/formats/level-data.md`).
- `lev_models.py` exports every animated object (tree and animation); `models.html` assembles and
  plays them, with their events listed.

### 2026-12-02: Animation event types
- Mapped every event type the PC data uses to what the program does with it, for characters,
  objects and the second animation layer, in `docs/formats/events.md`; found the types the
  program handles but no level uses, and the ones in the data that nothing reads
  (`UNUSED_CONTENT.md` L10).
- `anims.html` lists the current animation's events with their meaning and marks the ones that
  have passed.

### 2026-12-02: Animation details
- Decoded the easing curve (`GetBSplineValY`), the 16-bit angle blend and the pose cross-fade,
  and how characters move: animation events plant a body part (type 0) or add speeds (types 3, 4).
- `anims.html`: the game's easing (with a switch back to linear), a "walk" mode that keeps the
  planted body part still so the skeleton travels, and animation names for every version.
- `lev_anims.py` and `n64_anims.py` export each animation's name and events.

### 2026-12-02: Cut creatures
- Found the programs' own names for every character type (the energy bar's table `tmdname`):
  the types no level contains are Ratbos, Victor, Sphinx, Wasp, Janime, five unnamed slots and,
  on the N64 only, Dyno. Nothing else of them survives in any version; only the Wasp is still
  mentioned in the code.
- Types 30–35 are the weapon upgrades (`GT_GetUpgradeNb`), not hero look-alikes; set 3 of a level
  is its "Play Monster" set (the level table's byte 4, all 16 levels).
- The model and animation exports label characters with these names (read from the user's own
  `NC.EXE` and cartridge), including which monster a "Play Monster" hero plays.

### 2026-12-02: Unused-art review across versions
- New tool `tools/formats/unused_review.py`: checks every PC unused-art square against the PC,
  PS1 USA/Japan and the N64 and classes it once per distinct page (5,053 squares on 155 pages
  are unused in every version).
- `textures.html`: a review list that jumps to each candidate page, marks by class with the
  unused art drawn in the page's main palette, and a collapsible help text.
- Settled the item "texture scroll": `set_anm_obj_tex` is an 8-frame flip-book used only by
  object 348 on `INGAME00`; `lev_color.py` paints it and records each page's main palette.
- Docs: verdicts for the largest candidates in `UNUSED_CONTENT.md`; `A_10_1` downgraded
  (probably data, not art); `effects.md` corrected (only `set_anm_obj_bounce` starts the
  flip-book).

### 2026-12-01: N64 sector textures
- Decoded how the N64's floors, second floors and ceilings are textured: page slot and an entry
  of a per-level sector palette table in the texture word, and a 12-byte mapping record (tile,
  texel of vertex 0, 2 x 2 matrix) instead of texture coordinates (`docs/formats/n64-textures.md`).
- `lev_map.py` exports N64 surfaces with tile, texel coordinates and palette; `levels.html` draws
  them with the tile repeated across the surface (walls stay untextured: format not decoded).
- Checked against the PC: the N64 tiles are the PC/PS1 pages' 64 x 64 squares (2,879 of 3,040
  identical) and the N64 palettes are the PC's (2,073 of 2,141); the floors' named palettes equal
  the PC palettes in 693 of 696 uses. Corrected the N64 texture docs, which had called the tiles
  re-arranged and re-coloured (an artefact of our misread PC/PS1 pages).

### 2026-12-01: Texture archives read from the right place (correction)
- `lev_tex.py`: the pixel data starts right after the palettes (count at +0x20), and the PS1
  story picture sits between the name table and the palettes (its size at +0x24), as
  `GT_Trans_BF_Vram` in `NC.EXE` reads them; checked on all 295 archives of the five versions.
  Before, every exported PS1/PC page was shifted by up to a quarter tile plus some rows, the PS1
  palettes were story-picture pixels and the story pictures started 13,784 bytes late.
- `lev_color.py` and `lev_models.py` take the palette span and count from the header.
- Re-exported the textures, coloured pages and models of all five PS1/PC versions; recomputed the
  version comparison (PS1 Europe/Germany/Japan palettes = PC's; USA pages = Europe's in 990 of
  1,059, so the "repacked USA textures" finding is withdrawn) and the unused-art numbers.
- Withdrawn as artefacts of the misread start: "the USA packs its textures differently", "the
  interface pages are repacked per level" and "each level's pages were converted to 16 colours
  separately". A page is the same in every level that carries it (only MAP9's `A_10_1` differs),
  so unused art with no used copy anywhere is now a real lead (6,347 squares on the PC).
- Docs corrected: `level-files.md` (layout, header fields, `b` - 1 = video-memory page),
  `regional-levels.md`, `level-data.md`, `effects.md`, `UNUSED_CONTENT.md`, `NOTES.md`.

### 2026-12-01: N64 animations
- Decoded the N64 animation files (one PS1 `ANM` record per file, local offsets) and the N64's
  changed character record (skeleton, default animation, extra nodes, type byte), in
  `docs/formats/n64-animations.md`; `n64_models.py` now reads the hero's skeleton from the right
  words.
- New tool `tools/formats/n64_anims.py` (export for `anims.html`, compare with PS1 Japan, sound
  report); the skeleton viewer shows the N64 and every animation's stored name.
- Compared with PS1 Japan: identical motion in every shared animation; events renumber sounds and
  sectors; three sound changes (a chain sound dropped, `LEV2` and `GUN` added); the demon is type
  38 in five levels; the N64's MAP19 has an extra Crowley.
- `n64_sound.py` reads the role file of every level set (not only the first): only `CHAIN` is
  never played on the N64.

### 2026-12-01: N64 models
- Decoded how the N64 splits the level data into many files (links that name a file and an
  offset) and keeps the PS1 directory (`game_data`) at the PS1 offsets in the level's structure
  file (`docs/formats/n64-models.md`).
- Decoded the rebuilt N64 meshes: vertices with tile texture coordinates, 4-byte faces, and a
  drawing stream per mesh that names colour, page file, tile and global palette; confirmed in the
  renderer, its load-time fix-up and the triangle set-up code.
- New tool `tools/formats/n64_models.py` (export for `models.html`, compare with PS1 Japan); the
  model viewer shows all 23 N64 levels with their real textures and palettes.
- Compared with PS1 Japan: 3,943 meshes with the same vertex positions, 488 only N64, 523 only PS1.

### 2026-12-01: N64 textures
- Decoded the N64 texture storage (`docs/formats/n64-textures.md`): 64 × 64 4-bit tiles in 209
  page files stored once and shared by the levels (character pages with 4 tiles instead of 16),
  per-level texture-name records, one global file of 2,141 palettes in PS1 colours, and each
  level's palette bitmap; confirmed in the loader, the palette conversion and the display-list code.
- New tool `tools/formats/n64_tex.py` (list, compare, export); the texture viewer shows the N64
  pages (grey or with a palette of the level's list) and now pairs pages of two versions by name.
- Compared with PS1 Europe: 371 page names the same; N64-only `CREA.TEX` (the title's letters) and
  `_VIAN1_10`; reduced copies `_GARG01`, `_JOSE01`; the PS1's slot-21 page moved to slot 16.
- Found the N64 levels' sector grid (the second `V4.0` file) and the cartridge's table of PS1 sector
  numbers; `lev_map.py` uses it, so the 73 N64 sectors with changed outlines keep their PS1 numbers
  (`n64.md` and `regional-levels.md` corrected: they are re-shaped, not new).

### 2026-12-01: N64 sounds and music
- Decoded the N64 sound bank (`docs/formats/n64-sound.md`): 260 named sounds (name table in the
  program's data, Nintendo's wave records and codebooks, VADPCM sample data); new tool
  `tools/formats/n64_sound.py` (list, compare). The decoded sound effects equal the PC WAV files.
- Found: the N64 bank holds only the sounds the game loads, the PC's three silent sounds under
  their correct file names, the PC takes of `ADAM1–3`/`JOSE1–3` and the PS1 takes of `RAT` and
  `SOUL1_05`, and three N64-only sounds (`BLAM`, `PLIC`, `VITRINE8`) that the N64 role tables use.
- Decoded the nine N64 music modules ("U_XM", FastTracker 2 XM without samples) and the player's
  pitch code; new tool `tools/formats/n64_music.py` converts them back to XM, renders them with
  libopenmpt and compares them with the CD tracks (same key and octave for 7; `GOTHIK4B` a
  semitone higher; `BONUS` an N64-only piece).
- `lev_sound.py export` adds the N64 bank to the sound viewer (N64 button, N64 filters, role slots);
  new `tools/viewers/music.html` plays each N64 song next to the CD track of the same name.
- Fixed `n64_rom.py`: MAP13's texture-name file starts `T14_` and was not recognised (MAP13 had no
  role file in `levels()`).

### 2026-12-01: N64 cartridge opened
- Decoded the N64 ROM's own file directory (2,198 files at ROM 0xA56F0, entries at 0x9CBB0, bit 0 =
  packed with Kalisto's RS compression; confirmed in the loader code and on every file) and the
  level-set table (61 records: level, player character, file range).
- The N64 level data is the PS1 level format in big-endian with only the real sectors;
  `lev_map.py` reads it (endian option, `n64_usa` export, PS1 numbering by outline match) and the
  map viewer shows all 23 N64 levels.
- Found (`docs/formats/n64.md`): the N64 levels descend from the Japanese PS1 data (invisible
  walls, MAP2 rework) with further edits; an N64-only level 22 that nothing seems to request;
  MAP20 with 39 extra sectors; the cheat table equals the PS1 Europe codes; character names
  (second hero = Nadia, `sansvis` = Faceless); nine music tracks; a global bank of 260 sounds;
  the last sector's height data missing in 7 levels.
- New tool `tools/formats/n64_rom.py` (list, levels, extract).

### 2026-12-01: USA and Japan level data
- Decoded the two regional level layouts (`docs/formats/level-data.md`): the PS1 USA `.003` is an
  older, 120 bytes shorter directory (no sector-stack work area, one word and 36 tail bytes
  fewer); the PS1 Japan `.004` is RS-packed like the PC and stores every face record 4 bytes
  shorter (vertex numbers as bytes; flag 0x40 meshes append the high bytes). Checked on all 59
  sets: every Japanese face equals the European one; the USA data walks without a link problem.
- `lev_data.load_set()` reads every version; all level tools use it (`lev_map`, `lev_models`,
  `lev_anims`, `lev_color`, `lev_effects`, `lev_sound`). Map, level and model viewers show every
  version; `maps.html` can mark the sectors that differ from another version.
- New `tools/formats/lev_diff.py`: compares level sets record by record (sectors, meshes,
  objects, characters, animations, start points), never comparing links.
- Found (`docs/formats/regional-levels.md`): the PC levels equal PS1 Europe; Japan adds fixes
  (sector flag 0x800 = blocked for the hero, set on 14 sectors of MAP0/MAP3/MAP9; a rebuilt MAP2
  area); the USA levels are a different, probably earlier edit (100 USA-only objects including
  six MAP3 props Europe lacks, different items, sector and start-point changes, a zombie part
  with 2 flat faces). The USA's extra leaf footsteps are default steps of more levels.

### 2026-12-01: videos
- Decoded the PC video format `CRH` (Kalisto's own codec, `docs/formats/videos.md`): header,
  per-frame 2:1 delta sound (22,050 Hz stereo), three 5-bit picture planes in an LZ scheme against
  the previous frame, and a per-block colour model (one RGB channel stored, two predicted). Read
  from `NC.EXE` (`CP_UnCompressComposante`, `LS_ConvertHSIOCPToBmapRgb`, `SEB_TraiteZikFlip`);
  the decompiler mislabels the colour branches, so they were taken from the machine code.
- PS1 `STR` videos (MDEC + XA) read through ffmpeg. All versions compared frame by frame: same
  footage on PC and PS1; Japan's intro is 4:55 with a ~3-minute illustrated prologue and burned-in
  subtitles; the PC game-over clip lacks the PS1's white flash; the Japanese ending differs only
  in its title card.
- Found: skipping the PC logo also skips the intro; the PC shows videos at 0.8 saturation; a dead
  PS1-style STR player and an unused movie-subtitle feature in `NC.EXE`.
- New tool `tools/formats/video.py` (info, export, frame, compare) and viewer
  `tools/viewers/videos.html`; `tools/viewers/serve.py` now answers HTTP range requests so the
  browser can seek in videos and sounds.

### 2026-12-01: sounds
- Decoded the level sound banks (`MAPn.002/.006/.010`, `docs/formats/sound-banks.md`): a
  92-slot role table plus numbered PS1 "VAG" sample headers; the PS1 keeps the PS-ADPCM sample
  data in the bank, the PC only the list and plays `DATA/WAV/<name>.WAV`. The PC sound engine
  imitates the PS1 sound-chip library on top of DirectSound.
- Traced every play call in `NC.EXE`: sounds come only from the role table or from animation
  events (types 1/9/62 for characters, 1/2 for objects), so "loaded but never played" is now
  decidable from the data. The four PS1 programs read exactly the same role slots.
- Found: a cut feature (floor-type footsteps in role slots 0xB0/0xB2, read by no version; 9
  sounds never heard); a PC bug (`caisse`, `poulie`, `tono` are silent because the matching
  WAV files carry other names); 48 PC WAV files the game never loads; different PC and PS1 boss
  voices (`ADAM1-3`, `JOSE1-3`); identical samples in all PS1 regions; USA banks with a
  checksum field and extra leaf footsteps.
- New tool `tools/formats/lev_sound.py` (list, report, export with a PS-ADPCM decoder) and a
  sound viewer `tools/viewers/sounds.html` (PC and PS1 side by side, filters, bank view).

### 2026-12-01: PS1 cheats
- Found the PS1 cheat system in `PSX2.EXE` (MIPS code, no debug names) through what it shares
  with the PC: the same cheat-menu texts, code-table layout and checker logic. PS1 codes are
  sequences of the four shoulder buttons confirmed with Select (the checker accepts only mask
  0x0F01; button names follow the PC's bit order, to confirm in an emulator). All 11 codes
  decoded for the four regions: Europe, Germany and Japan identical; the USA program uses
  50-byte records and a shorter unlock-all code.
- The hidden MAP20 level entry and the MAP20 menu-test room exist on PS1 (all regions have the
  table and the sector list; the mechanism read in the European program).
- USA level table: MAP6's Play Monster type is 22 instead of 15; MAP11's flag byte differs.
- Play Blur on PS1: still open (the switch resets a camera value; no blur drawing found).

### 2026-12-01: the cheat system; MAP20 is a hidden menu test room
- Decoded the PC cheat system (`docs/engine/cheats.md`): 11 codes typed on any menu screen
  (`menu_check_cheat`, table `list_cheat` at 0x004BDEF0), the gate code `EVERYWHERE`, the
  unlock-all code, the three entries that finishing the game unlocks, and the effect of all ten
  cheat-menu entries, traced to the functions that read their flags.
- Found: `Play Blur` does nothing on PC (`play_efx_blur` is an empty function); `MOBY` reveals
  a hidden `Track` entry in the music menu; a `Screen Management` entry there stays hidden.
- **Corrected**: MAP20 is not unreachable. The level table has a hidden 21st entry (map 20),
  and the nameless cheat (`LOVDIK`) starts new games there; on MAP20 only, `check_cheat_txt`
  opens menu *i* when the player stands in the *i*-th of 25 sectors, which are the wall alcoves
  of its two halls. Earlier notes said "no code path"; `UNUSED_CONTENT.md` L1, `map-sectors.md`,
  `level-files.md` and the level viewers are updated.
- Menu table `txt_menu` (0x004BDC98, 50 menus) located; menu numbers named where known.

### 2026-12-01: effect frames; leftover art told apart from unused art
- Decoded the game's **texture animations** (`docs/formats/effects.md`): effects are level objects
  in fixed slots of the object table; `set_offset_polyTL4` and its 9 callers, the hound / boss1
  flame particles (inline) and `anm_text_chd_rep` (item pictures) step a face through frame
  strips. Frame counts read from where each counter stops. Checked: all 976 animated faces of
  the 59 PC level sets have their stored rectangle inside one of their decoded frames.
- New `tools/formats/lev_effects.py` (frame tables + resolver); `lev_color.py` paints every frame
  (new per-page count "effect frames", rectangles in `meta.json`); texture viewer: "outline
  effect frames" (cyan).
- Mean page coverage (PC, 1,059 pages) 59.8 % -> 65.5 %; PS1 Europe and Germany give the same
  totals.
- `lev_color.py --candidates` now looks every unused-art square up in all level sets: an
  identical copy used anywhere = leftover (46 % of the candidate squares). No match is not
  proof of unused art: each level's pages were converted to 16 colours separately (found on
  the hound: identical texture coordinates in four levels, only 25-50 % equal pixels).
- Explained: the lower half of `_HOUND01` is the hound's 32-frame flame (also the "boss1" flame,
  hence the page in MAP15 / MAP18 without a hound, and the flame of the player hound in MAP9
  set 3); MAP0 keeps `_DEMON01` for the demon flame.

### 2026-12-01: creature models - complete meshes, the three level sets, the cheat menu
- **No creature model is missing**: a brute-force scan of all 59 PC level sets finds no textured
  face list outside the walker's reach (216,489 face records reached; 622 isolated look-alikes,
  none linked from anywhere).
- **Fixed a reader bug** in `lev_data.py`: every quad's 4th texture corner was read from +14
  (a vertex number) instead of +16. This bug was the whole "12 % wrapped texture coordinates"
  question; models, the model viewer and texture coverage were wrong on those quads.
  Re-exported all models (PC, PS1 Europe, Germany) and re-ran the coverage.
- Decoded the **flat-coloured faces** of meshes (`MY_ATM` bytes 0 and 2, links +0x14 / +0x1C,
  12 / 16-byte records, from `AddPolyFL3/FL4_Little`): 8,076 faces; `lev_models.py` exports them,
  the model viewer draws them (toggle, magenta marking). The "unwrap" test is gone.
- Decoded the face **palette number** (+20 / +24) and the per-character **palette tables**
  (`game_data` +0x77C normal, +0x6E4 alternative; `GT_BuildTreePersoClut`, `set_clut_from_id`);
  stored palettes = the normal table, checked face by face.
- `Perso` byte 0x388 = **character type**; creature roster for all levels in `level-data.md`
  (types 2, 3, 19, 21, 23-27, 29, 36 appear nowhere: new lead L5).
- **The three level sets are the player character**: set 1 Ignatius, set 2 the second hero,
  set 3 the **"Play Monster" cheat**, where the player is the level's monster (type in byte 4 of
  the level table; 38 = none, MAP15-MAP18). Read from `build_filename_cd`, checked on the data.
- **Cheat menu decoded** (8 entries and their flags, `UNUSED_CONTENT.md` L3), including a
  nameless entry (row of dots) tied to `perso_water_plouf`.
- "Thin" texture pages explained: the creature the page was made for is not in that level
  (e.g. no hound in MAP15 and MAP18); only one sprite quad uses the page there.

### 2026-12-01: texture coverage with the map sectors; first unused-content list
- `lev_color.py` now also paints the map sectors' floors, ceilings and walls and the "broken
  wall" textures (`mes_break_walls` -> `change_tex_walls(sector, 0x4040, 0x4080)`): coloured
  texels over all 1,059 PC pages 29.5 % -> 56.8 %. Polygons are drawn in their own bounding box
  (9x faster: all 59 sets in under 3 minutes). New per page: polygon counts, mesh-only coverage,
  unused-art regions (16 x 16 squares with real art that no polygon touches); `--candidates`
  classes the pages and lists the trustworthy candidates.
- Texture viewer: outlines unused art, shows polygon counts per page.
- New `docs/UNUSED_CONTENT.md`: method, blind spots, leads L1-L4.
- Found: **MAP21 is the main menu's 3D backdrop** (`set_main_menu` -> `set_menu_map(21)`),
  not unused as first suspected; **MAP20 is loaded by no code path of the PC game** (the map
  variable is written in exactly three places). The menu's level select only covers the level
  table. Effects animate through texture strips at run time (`set_offset_polyTL4`), a known
  blind spot of the texture search.

### 2026-12-01: walls - the levels in full 3D
- Decoded the wall data on the sector edges (`docs/formats/map-sectors.md`): up to three parts
  per edge, each a vertex grid (points along the edge x stepped heights) plus free vertices,
  shade bytes and four textured polygon lists. Corner and texture order read from the machine
  code of `build_sector_walls` (the decompiler drops a `>> 12`). Checked on 22 levels: all
  31,789 edges walked to exactly their stored size, all 133,315 polygons valid, grid quads
  follow the row/column pattern (121,870 of 121,874), free vertices lie in their wall plane.
- `lev_map.py` exports the walls; `levels.html` draws them: every level can now be viewed in 3D
  with textured, shaded floors, ceilings and walls (MAP20, never used by the level table, is a
  complete two-hall level).

### 2026-12-01: sector outlines, floors and ceilings in 3D
- Decoded the sector outlines (corners, outward unit normals, lengths, wall-data sizes) and the
  floor, second-floor and ceiling polygon blocks (flat or sloped vertices, per-vertex shade,
  textured triangles and quads, page slot + palette). Checked on all 22 levels: every outline
  closes and spans its box; the 26,433 sectors' data form one gap-free chain; 93-95 % of the
  floor/ceiling polygon sets cover exactly their outline; 99.4 % of quads have one flat texture
  mapping; every page slot exists.
- Corrected: a sector is any record with edges. The first version counted only records with a
  floor/ceiling flag and missed 6,282 wall-only sectors (the solid rim around each level).
- Confirmed the palette placement through the game's own palette -> CLUT table in `.003`
  (+0x1204); `lev_color.py`'s "Y0 = 0" is no longer a hypothesis.
- `tools/formats/lev_map.py` rewritten (outlines, surfaces, checks); `tools/viewers/maps.html`
  draws true outlines; new `tools/viewers/levels.html`: 3D level with textured, shaded floors
  and ceilings (walls still to decode, shown as lines).

### 2026-12-01: map sectors and top-down map viewer
- `docs/formats/map-sectors.md`: the level architecture is a pool of 3,072 36-byte *sectors*
  (the developers' name; "map cells" before): flags, bounding box (checked: centre = box centre
  in 20,151 of 20,151 sectors), edge count, heights (first floor, second floor, ceiling; they
  grow upwards), outline layout from the code, and the 64 × 64 lookup grid (checked on 4 levels).
- `tools/formats/lev_map.py`: exports every level's sectors as JSON plus a top-down picture.
- `tools/viewers/maps.html`: top-down map viewer; hovering shows a sector's record.
- Found: MAP20 and MAP21 have real maps but no entry in the game's level table (lead for the
  unused-content hunt, still a hypothesis).

### 2026-12-01: standing orientation
- Found how the game stands a posed body up (root parent orientation, −90° on the third angle):
  52 of 54 hero poses upright instead of 3. Applied in `lev_anim.py` and the skeleton viewer;
  documented in `docs/formats/animation.md`.

### 2026-12-01: skeletons and animations
- `docs/formats/animation.md`: skeleton (channel → node), hierarchy, joint offsets, rotation
  formula and composition (from `calc_perso_matrix`), ANM record layout, playback.
- `tools/formats/lev_anim.py` (posing + joint-gap and smoothness checks),
  `tools/formats/lev_anims.py` (export), `tools/viewers/anims.html` (skeleton viewer: joints and
  bones, animation playback with linear blending).
- Fixed: MY_TREE word 1 is the first child and word 3 the next sibling (swapped in the earlier
  docs; the walker was unaffected).

### 2026-12-01: model viewer
- `tools/formats/lev_models.py`: exports every mesh of a level set (vertices, triangles with
  page, palette, texture coordinates and flags), grouped by owner.
- `tools/viewers/models.html`: self-contained WebGL viewer (no third-party library): orbit
  camera, textures built in the browser from pages + palettes, wireframe, back-face culling,
  highlight and "unwrap" test for faces with wrapped texture coordinates.
- `docs/formats/level-data.md`: scene nodes store no fixed transform; meshes are in local space;
  empty meshes.

### 2026-12-01: level data structure, textures coloured as in game
- `docs/formats/level-data.md`: how a level is loaded (`load_ffcd_file`), `.003` = `game_data`
  directory, `.004` records and links, map header (start points) and grid, mesh and textured
  face records, palette placement (4 per line in video-memory slot 5).
- `tools/formats/lev_data.py`: walks a level's records like the game's loader (PC MAP0: 252
  meshes, 3,724 textured faces, 0 broken links).
- `tools/formats/lev_color.py`: colours texture pages with the palettes the level's polygons
  choose; grey = not used by any decoded polygon. Viewer: "as in game" colour mode, coverage.
- `capstone` added to the tool requirements (disassembly where the decompiler loses arguments).

### 2026-11-30: symbols corrected, level files decoded further
- Fixed `coffsyms.py`: NC.EXE stores symbol values as relative addresses; the first version
  shifted every name by 0x1000 (caught by checking names against the strings each function
  uses). Ghidra project rebuilt: 3,063 of 3,176 functions carry the developers' names.
- Level checksums solved (32-bit word sums, from `load_ffcd_checksum`).
- `tools/formats/rs_unpack.py`: Kalisto "RS" LZ unpacker from `DecodeRS`; PC `MAP0.004`
  unpacks to the PS1 Europe raw file (99.99% identical).
- `lev_tex.py`: three header variants (USA, Europe/Germany/PC, Japan) found automatically;
  partial last pages; PS1 320x512 story pictures split off; page fingerprints. Exports all
  five versions.
- Texture viewer: version selector, "compare with" (orange frame on differing pages, click to
  flip), story pictures.
- `tools/ghidra/showfunc.py`; `analyze.sh` gains `REPROCESS=1`.

## Phase 0 addendum: regional PS1 discs and BIOS dumps (2026-11-30)

### Added
- `originals/`: the user's own Europe, Germany and Japan discs and PS1 BIOS dumps,
  unpacked to `media/ps1_eur`, `ps1_ger`, `ps1_jpn`, `ps1_bios`. Now 589 read-only, hashed files.
  The 575 earlier entries were re-verified unchanged before the manifest was rewritten.
- `tools/inventory/comparetrees.py`: per-file "same / different" table across several versions.
- `tools/inventory/bytediff.py`: how many bytes differ per file (raw video sectors by payload only).
- `cdimage.py info --hash-tracks`: Redump-style per-track hashes, also for single-BIN images.
- Extracted the three regional discs to `work/ps1_eur|ger|jpn/disc/`.

### Fixed
- `cdimage.py`: CUE `PREGAP` (gap not stored in the BIN) is now honoured; disc addresses of later
  tracks were 150 sectors off. The USA disc's results are unchanged (regression-tested).
- `cdimage.py`: the Japanese license text no longer runs on into the logo data.
- `audiomatch.py`: rebuilds disc B's audio area from the BIN, so images that store pregaps report
  correct positions and gaps; tracks that are not bit-identical are compared by loudness curve.

### Found
- All three regional data tracks match Redump; all four BIOS files match the reference dumps.
- Germany is the European master with a rebuilt main program and small, targeted level-data edits.
- Japan is the newest build (January 1998) with a 3× larger intro video and shortened main themes.
- Regional soundtracks differ (USA-only stingers, different `GOTHIK5` lengths, two boss-theme masters).

## Phase 0: unpack and inventory (2026-11-30)

### Added
- Project structure: `originals/`, `work/`, `tools/`, `docs/`, `reference/`, `port/`; git
  repository with a `.gitignore` that keeps all game data out of version control.
- `originals/archives/`: byte-identical copies of the 4 source archives; `originals/media/`:
  their unpacked contents (`ps1_usa`, `n64_usa`, `win_iso`). All 575 files
  read-only and hashed (in a local hash list).
- Tools:
  - `tools/inventory/hashtree.py`: CRC32/MD5/SHA-1/SHA-256 manifests, with `--verify`.
  - `tools/disc/cdimage.py`: BIN/CUE reader (ISO 9660 + CD-XA, lossless Form 2, EDC check,
    orphan-sector scan, audio tracks to WAV).
  - `tools/disc/audiomatch.py`: compares the CD-audio of two discs (same master? jitter? cue errors?).
  - `tools/inventory/n64rom.py`: N64 header decoder and CIC checksum verifier.
  - `tools/inventory/filetypes.py`: identifies files by content; PE details (imports, build date).
  - `tools/inventory/iscab.py`: InstallShield 5.1 cabinet reader.
- Extracted: PS1 disc and Windows disc (files, audio, system area), InstallShield cabinets.
- Docs: `INVENTORY.md`, `TOOLS.md`, `NOTES.md`, `engine/first-look.md`,
  `formats/cd-image.md`, `formats/installshield5-cab.md`, hash manifests and file-type surveys.

### Found
- PS1 USA data track and the N64 USA ROM match the Redump / No-Intro reference hashes.
- The Windows CD image was rebuilt in 2011. Its CD-audio is a jittery rip of the same master
  as the PS1 audio, and its cue points are about 1.84 s late.
