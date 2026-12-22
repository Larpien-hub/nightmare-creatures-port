# Running notes (read this at the start of every session)

## Where we are

* **Player installer (2026-12-22)**: `port/build.py installer` builds
  `port/build/NightmareCreaturesPort-Setup.exe` (source `port/installer/`; CHANGELOG has what it
  does and the tests). Release flow: build `winmm` then `installer`, the user uploads the exe to a
  GitHub Release with `docs/releases/<version>.md` as the text (fill in its SHA-256). Players need
  the repo to be Public. Open: music from a physical CD drive is untested; the exe is unsigned
  (SmartScreen warning).
  **Extras by recipe** (same day): the installer builds the partner levels, Manche Tube, the
  Crowley prototype and (optional PS1 Europe `.cue`) the attract demos. When a level tool or
  their outputs change, rebuild the recipes before `build.py installer`:
  1. a fresh install into `work/extras_build/game` (`/install /source=<PC cue or CD tree>
     /nomusic /noshortcuts`);
  2. `manche_tube.py --game work\extras_build\game`, then `--hero crowley`, then
     `partner.py --all --game ...` (about 40 min in Python);
  3. `tools/publish/make_recipes.py --built work/extras_build/game --demos port/game/DEMO`
     (about 5 min; check the audit lines);
  4. `build.py installer`.
* **After Phase 8 (2026-12-22): public snapshot on GitHub, still Private**:
  `https://github.com/Larpien-hub/nightmare-creatures-port` (commit `b79011f`, pushed by the user).
  `tools/publish/snapshot.py "E:\Nightmare creatures Public"` rebuilds it from HEAD; commit and push
  there (its remote signs in as Larpien-hub; author e-mail is the account's noreply address).
  Making it Public is the user's call (`docs/PUBLISH_CHECK.md`, "Snapshot"). The user's voiceover recording (3 takes) is cleaned in
  `work/video/voice/`; cutting the short to it waits on a speech recognizer (user's OK) or a take pick.
* **After Phase 8 (2026-12-19): project videos** (`docs/video/README.md`): `tools/video/make_video.py devlog|trailer`; trailer done with ElevenLabs voice + music (`work/video/trailer.mp4`), devlog with Windows' stand-in voice until more ElevenLabs credits (about 900 left this month, free tier). Check the music for singing before upload.
* **After Phase 8 (2026-12-18): 2D through our renderer** (renderer.md 8.9): `[render] sharp_2d=1` (sprites / HUD / menu text and the loading pictures sharp-bilinear: crisp texels at 2-8x) and `[render] hud=edges` (wide modes: HUD groups in the outer thirds of the 4:3 area moved to the screen's edges, only in play: pause flag game_pref[0] & 0x40, menu 0 / 31-34 / 100+). 2D faces = one rhw > 10 for all vertices (~22.9; 3D never above 6, 32 captures). Both off by default; on Port Options page 8 "Modern Picture" (menu 12, 2026-12-19, run "pages 8b"; menu 23 is taken by the Extras films page). Runs "hud a-d". Open: a right-side HUD element and other in-play texts not seen yet; the software text overlay is still point-sampled from 640x480.
* **After Phase 8 (2026-12-18): Port Options page 7, "Modern Engine"** (menu 13, the PS1's second control page; PROXY.md `port_menu`): Picture (render_d3d11 + output=screen), Blending (ps1, at once when our picture runs), Motion (tween), Sound (Original / Modern / Surround; surround at once), Quick Save, and "Set All To Original" (the plan's "Original" preset). Rows marked "(Next Start)" / "(Classic)". Rows of every page are now measured and centred again after a change (the game lays rows out only when a menu opens: 0x4341F0, glyph widths at 0x4BB550; menus.md 7). Bug fixed: Enhanced mode had turned on the Phase 8 patches and the test aids render_capture / tween_study; they keep their own lines now. The user's `port/game/dgVoodoo.conf` had `AppControlledScreenMode = true` (Picture : Modern then fell back to `output=backbuffer`); set to `false` on the user's word 2026-12-18 (that one value, CRLF kept; run "acsm 1": our own 1280x960 window). Test restores now keep `false`. Runs "pages 7a-e", "mode enh2". Next proposed: a hand play-through with the page's switches on, then the HUD and text through our renderer.
* **Phase 8 (modernize the original engine): DONE 2026-12-18, report `docs/PHASE8_REPORT.md` (what is open: its section 6), plan `docs/PHASE8_PLAN.md`.** Done: the comparison harness (`tools/port/harness.py`, demo traces; baseline IDENTICAL), the character table moved to 127 + the hero (`[limits] characters`, off by default; IDENTICAL in the harness; limits.md 5). Creatures past 40 in level files done (extension list, three per-frame lists moved; 69 in Chelsea, runs "crowd 1-3"). 4 models per type lifted (a pool of extra model instances behind the game's own hand-out; 11 drawn at once, runs "crowd 4-5"). Still: 10 attack at once (graceful). Objects past 320 lifted too (`[limits] objects`, extension list, `extend.py add_objects`), and the primitive buffer ("Trop de points", `[limits] points_kb`): limits.md sections 6-7. Pick-ups past 320 work (run "pick 1"). Step 2 (renderer) started: the frame lists at 0x6CEF98 / 0x74EF98 hold the whole frame (capture patch `render_capture`, viewer `tools/render/rcap_view.py`, renderer.md section 8, run "rcap 1"). Textures in the viewer too (PS1 video-memory mirror at LoadTPage / LoadClut, the per-blend-mode texture variants, run "rcap 2": screenshots matched to ~6 levels). Back end, first stage: `render_d3d11` (render11.c) draws each frame's lists with Direct3D 11 beside the game (video memory as a GPU texture, the PS1 look-up in the shader); scale 1 + blend=pc matches the game's screenshots to ~1 level (run "r11 c"); blend=ps1 gives true subtract (B35 shadows as on the PS1, run "r11 d"); scale 1-8. Shaders are checked by fxc in the build. On screen: `[render] output=backbuffer` draws the game's screen (our image written into its screen bitmap, D3D_DrawFaceList skipped; text, loading pictures, films untouched); demos within ~1 level of the game's renderer (run "r11 e"), a new game with blend=ps1 at full speed (run "r11 f"). Our own window: `[render] output=screen` (child window, flip-model swap chain, `window=2x|...|desktop`, auto scale; text by software laid over, loading pictures from the screen bitmap, hidden during films), runs "r11 k" (demos at 2x, ~1 level from the game) and "r11 l" (new game, 1920x1080, blend=ps1, 30 fps). Needs dgVoodoo2 `AppControlledScreenMode = false` (test_install.py writes it now; found: with dgVoodoo2's default the game had been in exclusive 640x480 full screen all along, not windowed as Phase 3 said). Mipmaps + 16x anisotropic of our own: `[render] filter` (default anisotropic; trilinear, bilinear = the old way, nearest), a cache of decoded tiles (texture arrays 64/128/256 with mip chains), invalidated per LoadTPage/LoadClut rectangle; captures also save R11Bnnnn.TGA (the same frame the old way) for comparison; runs "r11 o" (same picture, far textures smoother), "r11 p" (blend=ps1). Late frames fixed (renderer.md 8.5): the vertex buffer is now a ring (it was discarding 5.6 MB a frame: 3.3 ms, peaks 22 ms), and records.ini, which cost ~20 ms on the game's thread every 10 s with 13 WritePrivateProfileString calls, is written in one go, the 10-second save on a worker thread; 0 late frames with our window (runs "r11 z", "r11 za"); the drawer logs its frame-time split every 900 flips. Widescreen tried with our renderer (renderer.md 8.6): works unchanged (1280x720 frames ~1 level from the game's, run "ws r11 a"; 16:9 on the whole monitor at 30 fps, 0 late, runs "ws r11 b-d"; the briefing picture 4:3 with black sides). Note: run_game's window recording can lock onto the window's size before our resize (it then shows only the top-left part). Under Wine (WSL, llvmpipe; renderer.md 8.7, LINUX.md 3a): works after two fixes: Wine's HLSL compiler wants 3-component gradients for SampleGrad on arrays (r11_compile retries with NCP_GRAD3), and the game's own flip is now left out when our window showed the frame (`[render] game_flip=1` restores it; under Wine the two took turns: flicker); 17-20 fps against 2.6-3.3 with the game's renderer, both on the CPU; Windows unchanged (0.6 ms saved, run "r11 zb"). Wine runs: game + winekeys without the virtual desktop (the second explorer /desktop failed with BadWindow). The WSL VM running makes proxytest's timing checks fail (load); `wsl --shutdown` after. Multisampling (renderer.md 8.8): `[render] msaa` 1/2/4/8, default 4 (the same as dgVoodoo2's 4x for the game's own renderer); faces drawn into a multisampled image, resolved into rt_tex after the last face; captures add R11Annnn.TGA (one sample, same frame); runs msaa a-c: edges smoothed, closer to the game's picture, no cost seen (CONFIRMED). Step 3 (frame interpolation, engine/tween.md): the software GTE's pool `pointsEcran` (0x4D1EB0) holds view-space x, y, z per projected point; a study (`tween_study`, runs tw a-f) told every point's matrix (camera / object record / skeleton node) by value, 0.0 % unknown once a padding bug was fixed. `[render] tween=1` (our window only, off by default) moves each Direct3D vertex back by its record's motion (M_before·M_now⁻¹; camera's motion as fallback), shows the frame at alpha 0 at the flip and the in-between pictures during the frame cap's wait, one a refresh; run tw g: 2.33 pictures a tick on 100 Hz, 0 late; tw h: alpha 0 matches last tick's picture (0.01-0.4 % pixels off), spark = new that tick (right). Effects are 3D meshes with stack matrices, not sprites; the fallback to the camera was shared scratch records (one record, many objects a frame): now every matrix of each name (record or stack address) is kept for a frame and the nearest is matched (tween.md 3a, runs tw i-m: fallback 330k-390k → ~1k vertices per 900 frames, effects moved by their own matrix, 0.15-0.35 ms, 0 late in play). Tool `tools/engine/calls.py` (every call to a routine with the code before it). Step 4 (sound, engine/sound.md): the PC's imitation sound chip keeps one DirectSound buffer per file (the same sound on two voices cuts itself off) and never reads the chip's pitch (PS1: random footstep pitch, the Reduce cheat's double pitch). `[patches] sound_mixer=1` (off by default; mixer.c, XAudio2 started on the game's thread at the first sound call, COM needed): SpuSetVoiceAttr and CheckSound ours, a source voice per voice, pitch honoured, the PC's volume/pan law (same loudness, −18.8 against −18.9 dB RMS); runs snd a-e: Reduce's 2x pitch CONFIRMED in the recording. Found: forcing Reduce at a level's start crashes the game's own Reduce code in load_ffcd_file (HYPOTHESIS original bug, not run without our patches). Test aid `[sound] test_reduce=N`. `[sound] voices=N` (24-127, default 64): the game's voice table (0x8F0F00) moved into mixer.c, 25 fields of its sound module rewritten, the chip's voice bit replaced by the voice's number in four places; runs snd f-i: voices 40-63 play, the game's own "all busy" cut-off still works, and real play uses at most 10 voices (demo fight). Test aid `[sound] test_first=K`. Sound round the side and behind (sound.md 2b): the game folds its angle (behind = in front); `[sound] surround=1` undoes the fold by the game's own IAtan2 at the volume call and sends sounds round the side / behind to rear speakers (quad / 5.1 / 7.1, equal power, PC balance and loudness kept); `[sound] rear_filter=Hz` muffles sounds behind (stereo too); both off. Ahead = the game's +0x400, CONFIRMED by the hero's sounds (hero pointer 0x927200, camera block 0x9270A0); runs snd j-o: 7.1 matrix in the log, filter measured (−4 to −9 dB above 2 kHz, runs at 48 kHz). Test aids `test_where=1-4`, `test_channels=N`. Still open from step 4: listening by a person (real surround untested). Step 5 (quick save, engine/quicksave.md): `[patches] quick_save=1` (off by default), F5 / F9, one slot `quick.ncs` beside the saves; the snapshot = the game's three data ranges (0x4B6070-0x4C0158 tables, 0x4D0A40-0x4D0C84 variables, 0x8E77C0-0x93B9E0 block: told from the system layer's by the COFF statics' source files), the level pool (up to its last used block) and 46 of our regions (`ncp_qs_add` in apply_quick_save: every DLL variable that changes with play must be registered there); taken at game_main_loop's get_pad call 0x426A1B. Copying the whole data section put back the renderer's texture cache: "Cache error: use of a removed texture" 3 s after the load (run qs a). Loads across level starts / runs keep words that point at the system layer's new objects; refused for another level, another pool address or another pool layout; the pool is now asked for at 0x20000000. Runs qs a-h: demo replays after loads identical frame by frame (same run and across runs), Chelsea after Restart Level and in a new run back at the saved place. The menu sound confirms. Not tested: scripted scenes (bosses, lifts), the pause menu, a gamepad button. Next: Phase 8 report or step 6. Planned 2026-12-18: The user's rule: keep the engine (engine swaps break old games) but rewrite anything inside it, as long as the original look and features stay (models: GTA SA DirectX 2/3 and faithful retexture mods; counter-example: the SA Definitive Edition). Approach: replace the `berlin` support layer piece by piece from the proxy DLL; no decompile-and-recompile. Order: memory/tables, renderer, frame interpolation, sound, quick save.
* Phase 0 (unpack and inventory): DONE 2026-11-30 (plus regional PS1 discs and BIOS dumps).
* **Phase 7 (2-player co-op): DONE 2026-12-14 as an AI companion, report `docs/PHASE7_REPORT.md`**
  (two humans judged impractical). Investigated 2026-12-13, `docs/engine/coop.md`: no second player
  anywhere; every one-player assumption listed (one hero set loaded per level, `game_data`
  0x8EA540 in 43 routines, AI, camera, HUD, inventory, scripts, saves). Full co-op judged
  impractical for now; fallback (AI companion from a creature record) proposed. **The user chose the
  **AI companion test**: patch `companion` (off unless `[game] companion=1`, coop.md §5).
  CONFIRMED: the first creature to fight is turned away from the hero (no damage in 75 s) and
  walks toward other creatures; and run "comp 12" CONFIRMED creature against creature: with two creatures in view the
  companion struck the werewolf ten times and never the hero. Creatures act only while on
  screen. **Built** (coop.md §6, runs "comp A"–"comp C"): enemies fight it back (the hero untouched),
  the hero's blows spare it, it is brought back when out of view, Alt + C calls it, three modes.
  Port Options page 6 "Pad & Companion" (menu 7) switches it and its mode (run "pages 6").
  Tour of Chelsea (coop.md §7): a real level end with it on, CONFIRMED; four groups fought; two
  fixes (bring-back flood; height +0x2DC and sector +0x360 moved with it). Its health bar: a green
  bar under the hero's; revives, `[game] companion_revives` 0-3 a level (both coop.md §6,
  CONFIRMED). Open: a hand play-through, a hero-looking companion.
* **Phase 6 (modern features): DONE 2026-12-13, report `docs/PHASE6_REPORT.md`** (next: Phase 7 co-op, started at once under the standing approval; small follow-ups B48 and a real level / boss end with `records`). Started (the user: "Start Phase 6"). Task 1, any
  resolution and widescreen: patch `widescreen` (Hor+, 2D and pictures 4:3 in the middle) and the
  B47 first-mode fix in `video_modes`, CONFIRMED at 1280x720 (runs "ws 11"-"ws 16";
  `docs/engine/widescreen.md`). A resolution change during a run fixed too (runs "res 5", "res 6").
  Open in task 1: the HUD at the screen's edges (optional), the software and PowerVR renderers.
  Task 2, controllers: patch `gamepad` + `[input]` (XInput, both triggers, PS1 analog stick,
  modern layout, keyboard and pad at once, vibration after PS1 Japan; PROXY.md "`gamepad`",
  controls.md 10). CONFIRMED with the stand-in `fakepad.dll` (runs "pad 1"-"pad 12"); no real
  pad here (HYPOTHESIS that one works the same). Start does not pause by default (B29 decision).
  Test-run settings: back up ncport.ini and the registry key first, restore and compare after.
  Task 3, settings / difficulty / subtitles / accessibility: Port Options page 5 "Assist & Access"
  (menu 24); patches `assist` (half / quarter damage, CONFIRMED run "assist 1"), `shake`
  (code only), `subtitles` (engine's own SBT reader + port drawing, CONFIRMED with a test file;
  no files ship, movies seem to have no speech: HYPOTHESIS). New bug B48 (no close during movies).
  Task 4: patch `restart` (level-start checkpoint, pause row "Restart Level", CONFIRMED runs
  "restart 1", "restart 3"). Quick save NOT done (no world-state saving in the engine; a 7th
  level-start slot needs the load screen, menu 0x1C, extended: open).
  Task 5: music.c plays FLAC/MP3/M4A/WMA through Media Foundation (CONFIRMED runs "mf music 2-3"
  by correlation with the WAVs); dgVoodoo2 quality settings in test_install (run "hq 1"). HD
  textures NOT done: paletted 256x256 pages with alias surfaces per clut; needs a D3D-level
  replacement layer (PROXY.md "Picture quality and HD textures").
  Task 6: a frame rate above 30 is NOT safe (timing.md "A frame rate above 30?"): at 60 the clock
  is right but per-frame effects run 2x (title countdown 12.9 s vs 24.7 s, CONFIRMED). Stays 30.
  Task 7: patch `records` (records.ini in the saves folder; 10 achievements; title menu row 7
  "Extras" = menu 23, Records = 22, Achievements = 14; films via game_pref+0x24 when the title
  ends). CONFIRMED: pages, gallery intro, a real pistol kill, death, poked level end, time rate.
  Not run: real level end, boss end (menu 36), ending film.
* **Partner hero (2026-12-14, the user's request: Ignatius and Nadia together as on the artwork)**: `tools/port/partner.py --all` builds the other hero into every level (body, moves, page, palettes; through the `limits` extension), patch `companion` makes it the companion (`[game] partner`, Port Options page 6 "Partner Hero"), and every companion now follows the hero. CONFIRMED in Chelsea both ways (runs "nadia 1-9", "ign 1"); other levels: see `docs/PARTNER.md`. Her own voice: done (samples appended to the bank, events renumbered; runs "voice 3-4").
* **Limit adjuster (2026-12-14, the user: no fixed slots, like GTA's limit adjusters)**: patch `limits` + `tools/level/extend.py`, census and routes in `docs/engine/limits.md`. Lifted: memory pool (`[limits] heap_mb`, 64 MB), animations (extension directory past 192). Raised: texture pages 20 → 31 slots on the PC. Not lifted yet: characters (40), objects (363), types (38), pages past 32. Started for the user's partner request (Ignatius or Nadia as companion): study so far in the same session (MAP21 has both heroes; Nadia = 61 animations, 1 page).
* **Phase 5 (cut and unused content): DONE 2026-12-14, report `docs/PHASE5_REPORT.md`** (left: the riposte hand test; the Extras lines for the recreated content and Crowley's choice on the Manche row done 2026-12-14). STARTED 2026-12-12, after the Phase 4 report, under the
  user's standing approval (no stop between phases). Source list: `docs/UNUSED_CONTENT.md`.
  The brief's four tasks (PROJECT_BRIEF.md): **1. restore unused content: DONE 2026-12-13**
  (restored as switches: GAT gun, top-down camera, ATR item, MAP20 gallery, level kit,
  screenshot key; every other lead closed with a reason or left to Phase 6: N64 story pages,
  video subtitles, analog stick). **2. extra scripted scare events: IN PROGRESS** (`docs/SCARES.md`,
  patch `scares`, `[game] scares=1`, off by default; event 1, Chelsea's werewolf behind the bush,
  CONFIRMED in run "scare 2"; event 2, Chelsea's gargoyle statue comes alive (a prop character,
  Perso +0x2D0 bit 0x2000, given a wake list), CONFIRMED in run "garg 3"; event 3, Chelsea's fourth garden demon, the game's only other prop
  character, wakes with its partner (run "demon 4"). **The game's own half-made scare
  material is used up** (SCARES.md); task 2 stands at these three events, more would be new
  authored ones (free shot slots 4-8). **Task 3 STARTED**: the 1997 progression
  read (`docs/PROGRESSION.md`: weapon level 0-3 from six pick-ups, each level placed twice in
  play order, the second copy wasted; damage ×120/140/150 %, cutting, the weapon's look); 
  `[game] progression` BUILT (Port Options page 4): steeper damage steps CONFIRMED (run "prog 1"),
  the duplicate pick-up reward CONFIRMED (run "prog 13", 2026-12-14: full health and +5 items;
  `GT_RecupUpgrade` only sees upgrades being drawn), the hero takes 90/80/70 % of hits per level CONFIRMED (run "prog 6"; more health was impossible: Ignatius has the maximum 255). The **Parry & Dodge
  mode** is BUILT (`[game] parry`, page 4): parry and dodge CONFIRMED (runs "parry 1", "4"), the
  riposte HYPOTHESIS (runs "parry 7"-"10" with blind key cycles: 7 parries, no hit within 1.5 s).
  Task 3 is done but for the riposte hand test. **Task 4 STARTED 2026-12-13** (the user: "Yes, start task 4"): the RECREATED Manche Tube level (`docs/MANCHE_TUBE.md`; new content, marked so in its name, loading caption and Port Options row): `tools/level/sectors.py` writes map sectors, `tools/level/rs_pack.py` packs, `tools/port/manche_tube.py` builds MAP22 from the user's MAP1 into port/game/MAP11, patch `manche_tube` (page 4 row, test aid `[game] manche_tube=2`) starts a new game there; versions 1-3 (architecture, start, exit; creatures; props and pick-ups) CONFIRMED in runs "manche 1"-"manche 9"; the extra characters are STUDIED (`docs/EXTRA_CHARACTERS.md`: set 3 = the game's own creature heroes; a prototype graft `manche_tube.py --hero`, `[game] manche_hero=1`, loads and draws Crowley but is not playable: runs "hero 1"-"hero 3"; **2026-12-14, over set 3 with Play Monster (runs "mon 1"-"mon 11"): Crowley walks, turns and throws his stick (runs "thr 1"-"thr 9": it knocks creatures down; the game's CHC damage is 0, so it hurts nobody); runs "hit 1"-"hit 19": in set 1 he has his own body, is hit (a distance test: his model has no collision spheres), falls, gets up and dies with Pepys's animations (EXTRA_CHARACTERS.md §7)**, EXTRA_CHARACTERS.md §5); next: a richer plan, or the hero load path if the user wants playable creatures; test aid `tools/port/scare_watch.py`; Port Options page 4
  "New & More" (menu 35) has the row "Scares (New)", run "pages 4"; Level Start Kit moved there
  too; next: more events). Plan: build them
  from the engine's own object triggers by editing the level's game data in memory at level start
  (step sector -> object state -> wake a sleeping creature, camera shot, sound), as MAP0's door
  scare (object 68) is wired; first candidate MAP0's bush (object 87) with its authored but
  unused camera shot 3. New content, so off by default and marked "new" in the docs and in game.
  3. weapon / power progression rework and an optional parry/dodge mode. 4. Manche Tube level
  and extra characters: **ask the user before starting** (the brief says so).
  ~~The GAT gun (B03)~~ (`gat_gun`, Port Options page 3, 2026-12-12: fires with the pistol's
  rules; the port's completion). ~~The top-down camera (L16)~~ (`top_down`, page 3). ATR (L12): switch `atr_item`,
  **seen working in play 2026-12-13** (run "atr 17", MAP9: Strike, not Kick, picks up; the test
  tool cannot press Ctrl/Shift/Alt, so rebind Strike to a letter for tests). Throwing it works;
  its mine model (level object 327) is empty everywhere, now filled by the port with FIOL_ATR;
  the mine lies ~2.6 s (runs atr 23-26, `tools/port/anm_watch.py`) and **explodes on an enemy**
  (run atr 27, MAP0's zombie; test shortcut: write the ATR count at 0x933566). L12 DONE. Next: the rest of `UNUSED_CONTENT.md` in order of value (ATR,
  the cut item, L12; ~~MAP20~~ (2026-12-13: it is a developers' portrait gallery, now reachable
  from Port Options page 3; all 25 pages listed from the files by `tools/engine/gallery.py`); ~~per-level kits (L14)~~
  (`level_kit`, 2026-12-13); ~~screenshot key (L19)~~ (`screenshots`); unused art). Port Options page 3 is full (6 rows): a page 4 is
  needed for more switches.

* **Phase 4 (best of every version, bug fixes, regional variants): DONE 2026-12-12** (report
  `docs/PHASE4_REPORT.md`; started 2026-12-11, the user chose "Approve, start Phase 4").

  The brief asks for: every feature-matrix item ported from its donor into the base, one at a
  time, each tested against the captures and committed; every bug of `BUG_LIST.md` fixed; a
  content selector where practical, a "Classic" mode (one original version exactly) and an
  "Enhanced" mode; the regional variants as options (Japan's railings without heads, Germany's
  black blood); then STOP and report.

  Plan, in small steps (order may change):
  1. **The attract demos**, with PS1 Europe's recordings (the PC's level files have them cut
     out) and the menu countdown sent to the demo cycle as on the PS1. Gives the exact
     level-speed test against PS1 Europe that Phase 3 could not do.
     **DONE 2026-12-11**: `test_install.py demos` (the six blocks from the extracted Europe disc
     into `port/game/DEMO`), patch `attract_demos` (0x42782D to the PC's demo cycle at
     0x4272FF; 0x441B60 hands over the recording). The game's `level` is an index into the
     level table, not the map number. Demo 1 replays the same course as Europe's capture.
     Run "demos 3" (11 min): the whole cycle, then the intro. **But demos 3 (map 12) and 4
     (map 2) drift out of step and the hero dies** (18.0 s and 13.2 s instead of about 52 and
     41): the replay is not exact. `Myrand` is a reset table, not the cause.
     **2026-12-12, the drift**: three causes found and handled during demos (PROXY.md,
     `attract_demos`): the attack reach (+0x0E of the animation record) differs in the PC's
     level files (Europe's values from `DEMO\MAPnn.RCH`); Europe's clock rate (50 counts a
     second, `GetMyCurrentTime` replaced); the camera's real-time clock (17 ms per frame = the
     PS1's camera exactly). The replay is now repeatable and the camera matches the PS1's, but
     fights still go differently (demo 4: around frame 150–200). Two of six demos play to the
     end. Note: a redirect of `Myrand` looked like it crashed the game; the crash was the first
     camera clock's jump, so hooking `Myrand` is safe.
     **Later on 2026-12-12**: `tools/capture/ps1_trace.py` traces PS1 Europe's demos frame by
     frame (DuckStation's debugger), `trace_compare.py` lines them up with the PC's trace. Found
     and fixed a fourth cause: the port skipped each recording's first entry (Europe's pointer
     lies 4 bytes before the block). Clocks now agree at every frame; demos 1–3 play to the end.
     Then every random draw's caller traced on both machines (`ps1_trace.py --draws`): the
     table is identical; effects (weather, blood, particles) do most of the drawing, and the
     weather's drops follow the drawn map sectors, which the PC's renderer culls differently.
     So the enemies' numbers drift with what is on screen (PROXY.md, `attract_demos` point 5).
     DECIDED by the user (2026-12-12): keep the demos as they are; no per-draw correction.
     Phase 4 step 1 (attract demos) is done.
  2. **Phase 3's open items**: run 3 (Windows' own DirectDraw, when the user says so), a game
     pad, a save written in the game, Linux on a real GPU.
  3. **The open PC bugs**, one at a time: ~~B40 (focus)~~ fixed 2026-12-12 (`focus_restore`), ~~B41~~ fixed 2026-12-12 (`registry_bounds`), ~~B42~~ fixed (`music_fades`, `music_volume`), ~~B07~~ fixed (`no_speed_key`), ~~B30~~ fixed (`key_names`), ~~B20~~ fixed (`sound_names`), ~~B27~~ fixed (`dpad`; no real pad to try), ~~B04~~ fixed (`item_count`), ~~B05~~ fixed (`map_lines`), ~~B38~~ fixed (`boss_cut`), B36/B37 fixes ready, **off by default by the user's decision 2026-12-12** (`hit_counter`, `combo_29`: switches to try, in the game's Port Options screen, `port_menu`, 2026-12-12), ~~B43, B44~~ fixed (`music_resume`), then the rest of `BUG_LIST.md` by version.
  4. **The feature matrix**, item by item: donor data converted to the PC formats, donor
     behaviour patched in, each switchable. Done: ~~the N64's Adrenaline switch~~ (2026-12-12,
     `adrenaline`), ~~View Combos~~ (2026-12-12, `combo_hints`), both on Port Options' page 2
     ("More Options", menu 27; now full); ~~the camera's speed limit~~ (`camera_speed`, on,
     no row); ~~the N64's fight draw distance~~ (`fight_view`, page 2); ~~PS1 Japan's Easy rules~~
     (`japan_easy`, page 2; knives, fireballs and the boss helpers not yet seen in play). ~~Japan's upgrade
     rewards~~ (`japan_upgrades`, page 2); ~~Japan's invisible
     walls, B21~~ (`japan_walls`). Step 6 started: ~~Germany's black blood~~ (`black_blood`,
     page 2; look on screen not yet seen). ~~Japan's Hard item lock~~ (in `japan_easy`, row now
     "Difficulty Rules"; mark drawn as a red X). Railings heads: **not found in any version's data**
     (`docs/formats/regional-levels.md`), no switch. The user gave **standing approval on 2026-12-12**: keep going
     from step to step and phase to phase without waiting (Run 3 still only on their word).
  5. ~~The "Classic" / "Enhanced" modes~~ (2026-12-12: `[game] mode`, Port Options page 1 row
     "Mode", from the next start; PROXY.md "Modes"). The content selector = the switches
     themselves (Port Options pages 1–2); a page 3 is needed for any new switch.
  6. **Regional variants**: ~~black blood (Germany)~~; railings heads (Japan): looked for
     2026-12-12, no difference in Japan's levels, textures or code (see regional-levels.md).
  7. ~~Phase 4 report~~ (`docs/PHASE4_REPORT.md`, 2026-12-12). No STOP: standing approval.

* **Phase 3 (the base running on modern Windows and Linux): DONE 2026-12-11** (report
  `docs/PHASE3_REPORT.md`, approved by the user with the open items carried into Phase 4;
  started 2026-12-06, the user chose "Approve, start Phase 3").

  The brief asks for:
  - Windows 10/11 compatibility: graphics wrapper, installer and registry assumptions, timing,
    audio, resolution, no administrator rights;
  - Linux through Wine or Proton with a one-click launcher, called a compatibility layer;
  - checks against reference captures that it plays exactly like the original;

  then STOP and report.

  The base is `NC.EXE` 1.0 from the CD, patched in memory by our own `WINMM.dll` first
  (`docs/BASE_ENGINE.md`). Plan, in small steps (order may change):
  1. **Reference captures, hands-off first.** Boot each version with no input and record it with
     picture and sound (logos, intro, title, what the game does when left alone), into
     `reference/captures/<version>/` (git-ignored).
     - PS1: DuckStation in portable mode, with its own recorder.
     - N64: ares, with a recorder of our own (step 2).
     - PC: three hands-off captures from the first runs of step 3 (`win_iso_handsoff_01`–`03`,
       2026-12-06; picture only). The first PC captures with sound are `win_iso_music_01`–`02`
       (step 5, keys pressed, so not hands-off).

     Then the captures with input (menus, level 1, a fight, the map, items, game over), some
     perhaps played by the user. Also: a capture plan (`docs/CAPTURES.md`) and a viewer that
     compares versions side by side.

     **Progress 2026-12-06:**
     - The PS1 pipeline works (CONFIRMED by running): `tools/capture/duckstation_setup.py`
       (portable DuckStation, faithful picture, recorder on F9), `winkeys.py` (keys posted to that
       one window), `ps1_capture.py` (boot, record N seconds, close, file every part) and
       `contact_sheet.py` (one PNG with a frame every N seconds).
     - First capture: PS1 Europe hands-off, 7 min (`reference/captures/ps1_eur/`, log and
       timeline in `docs/CAPTURES.md`).
     - **Finding:** left alone, PS1 Europe plays an attract demo after every 30 s on the title
       menu (Nadia, then Ignatius), not the intro. The code: six demos in turn, then the intro.
       The PC's menu always replays the intro instead, so the **unpatched PC shows no attract
       demos** (CONFIRMED in code; `docs/engine/game-flags.md`, "When the attract demo starts";
       BUG_LIST section 3).
     - The other three discs, 22–28 min each, each showing the whole attract loop: USA, Germany,
       Japan (all four PS1 captures are in the CAPTURES.md log, with a scene table each).
       `tools/capture/timeline.py` lists a capture's scenes between black gaps, with one frame
       of each.
     - **The side-by-side viewer** (done 2026-12-06): `tools/viewers/captures.html` plays the
       same named scene of every capture at once on one shared clock (synced to about a frame,
       measured). Scene names: `docs/captures/<capture>.tsv`; index: `tools/capture/scene_index.py`
       → `reference/captures/index.json`; `serve.py` now also shows `reference/captures/` as
       `/captures/`. How to add a capture: CAPTURES.md, "Looking at them side by side".
     - **Findings** (2026-12-06):
       - The USA has four demos, then the intro. It waits 1,250 frames after a button press
         instead of 750. Its loop repeats exactly (9 min 31.9 s).
       - The demo recordings are in the level files, and there are three different sets: USA,
         Europe = Germany, Japan. **The PC level files are Europe's with the recordings cut
         out** (`docs/formats/level-data.md`, "Attract-demo recording"; UNUSED_CONTENT L21).
       - B17's wording was corrected: both versions fade at a demo's end; only the timing
         differs.
       - **The attract loop is CONFIRMED by running on all four PS1 discs.** Germany plays
         exactly like Europe (same scenes to a tenth of a second, same recordings). Japan: six
         demos, its 4 min 55 s intro, an 18 min 30 s loop.
       - A demo's game time follows its recording, so its speed on screen depends on how fast
         the console draws. In DuckStation every demo ran 2–19 % faster than its recording
         says it ran when recorded. Why (slower recording setup, or a faster-drawing emulator)
         is HYPOTHESIS. So the captures are not a reference for frame pacing in busy scenes,
         and a demo restored on the PC needs the frame cap (B26) first.
       - New bug B39 (cosmetic): Japan's Marylebone briefing label reads "level 14".
  2. **Capture tools.** ffmpeg's `gfxcapture` records one window, even when it is covered. For
     the system sound, a small WASAPI loopback recorder of our own (C, MSVC), so nothing needs
     downloading.

     **DONE 2026-12-06** (`docs/TOOLS.md`):
     - `tools/capture/loopback.c`, built by `port/build.py tools` into `port/build/loopback.exe`,
       records what the PC plays (Windows' mixer, 48 kHz stereo here) into a 16-bit WAV. It
       keeps the mixer running with a silent stream of its own and reports discontinuities.
     - `run_game.py --sound` records the sound with the picture and puts both into the `.mp4`
       (the `.wav` is kept).
     - `tools/capture/soundcheck.py` prints a recording's loudness over time and finds music files
       in it (where each plays, which part, at what speed).
     - Self-test: the recorder caught `proxytest`'s test tones in their order and at their level
       (CONFIRMED by running).
  3. **The PC game on a test install** in `port/game/` (git-ignored), laid out from the CD files
     the way the installer does it (the installer is not run).
     - Find what the program needs to start: the CD check, and the registry values the setup
       program writes.
     - First runs of the unpatched 1.0 under dgVoodoo2 and under Windows' own DirectDraw.
     - **Ask the user before any change to the system** (mounting the CD's data track as a drive,
       registry writes).

     **Progress 2026-12-06** (`docs/PC_RUNS.md`):
     - The start-up needs are read in the code (`engine/pc-system.md`, "What the program needs to
       start"):
       - started from its own folder;
       - any CD drive among the first five holding `DATA\MAP0\Map0.001`, with no volume-name
         check;
       - 640 × 480 16-bit;
       - a registry key it creates itself. Without `HAL\EnableHAL` it draws in software, and
         without `VideoMode\Mode` it keeps every default.
     - Other findings:
       - a hidden developer mode in `WIN.INI` `[LIBSYS]`, probably windowed (untested);
       - no `Device` value exists (correction);
       - `NCSETUP.EXE` writes `HAL` and starts the game.
     - `tools/port/test_install.py`:
       - `layout` made `port/game/` (527 files, hash-checked, NC.EXE unchanged);
       - `iso` made `work/win_iso/nc_pc_data.iso` (169.5 MB);
       - `wrapper dgvoodoo2` added dgVoodoo2 in a window;
       - `status` shows what the program will find.
     - This PC: not elevated, UAC virtualisation on, no game keys, no CD drive. So the CD check
       fails until the image is mounted.
     - **The first runs** (2026-12-06; the user allowed: mounting the image, the game's key in
       the per-user copy plus `EnableHAL` = 1, and starting the game through Explorer).
       `tools/port/run_game.py` starts, watches, records and closes the game; captures
       `reference/captures/win_iso/win_iso_handsoff_01`–`03` (no sound yet). Results
       (`docs/PC_RUNS.md`):
       - **Started from our session, the game stops at once** ("Error : Registery isn't
         opened..."): programs started from the Claude desktop app's shell get no UAC registry
         virtualisation (shown with `tools/port/regprobe.c`; why: HYPOTHESIS, the app's job
         object). **Started through Explorer it runs** without administrator rights, its key in
         `HKCU\Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node\Activision\Nightmare
         Creatures`. So always start it with `run_game.py --via-explorer`.
       - Run 2 (Direct3D, dgVoodoo2 window): logo, intro, title loading 5.0 s, **title menu
         1.7 s** (B26: at least about 440 frames a second), then the intro again: **no attract
         demos** (both CONFIRMED by running). Software renderer (run 1): the window shrinks to
         320 × 240 during the films (top-left quarter only).
       - **B40 (new)**: losing the focus can end the game: the inactive repaint gets "no
         exclusive mode" from DirectDraw, which LibSys treats as fatal (code read; seen once).
       - The close request is ignored while a film plays (bug list section 3); the window procedure
         is now in `engine/pc-system.md`.
       - No normal quit yet, so the game has saved nothing so far.
     - The per-user key stays (with `EnableHAL` = 1) for the next runs; `test_install.py registry
       remove` deletes it. The image is ejected after each session of runs.
     - **Still open in step 3**: run 3 (Windows' own DirectDraw, full screen), **only when the user
       says so**; a save game (where does it go?); B40 on purpose. A normal quit was seen in run
       "music 2" (the close request in a level): the settings go to the per-user copy of the key
       (PC_RUNS finding 13).
  4. **The proxy DLL skeleton** (sources in `port/src/`, built with MSVC x86 into `port/build/`):
     a `WINMM.dll` that passes every call to the system copy, logs, and applies switchable patches
     in memory. First check that the game loads it.

     **DONE 2026-12-06** (`docs/PROXY.md`):
     - `port/build.py exports|winmm|test`; sources `port/src/winmm/` (`proxy.c`, `patches.c`,
       generated `exports.*` + `winmm.def` for all 193 winmm exports, `proxytest.c`,
       `ncport.ini`). `test_install.py proxy on|off` puts it into `port/game/`; `run_game.py`
       prints `ncport.log` and keeps a copy beside the capture.
     - The test program: 26 of 26 checks pass (exports, same answers, log).
     - **The game loads it** (CONFIRMED by running, no CD): the host check (time stamp, size, code
       CRC32 0x06F8B2AB) recognises 1.0, and the import table is already filled when the DLL
       starts, so import hooks set in `DllMain` hold. The first patch, `registry_log` (watch
       only), logged every registry call.
     - Seen in the log, and matched with the code: `LSI_Startup` sends `open cdaudio wait` and
       tries joypads 0–4 before the mode list and the registry; without a CD drive, the game
       stops at the CD check after its registry reads (`engine/pc-system.md` start-up order
       corrected).
     - **B41 (new, latent)**: `LSYS_RegGetValue` reads with the stored value's size, not the
       buffer's, so a longer value than expected overflows (instructions read).
     - Not run: the image mounted (needs the user's OK). No longer needed for the music commands,
       which step 5's runs show with the music from files.
  5. **The first fixes**, one at a time, each run and committed:
     - no CD: the CD check and the video path. **DONE 2026-12-06**: patch `no_cd`
       (`docs/PROXY.md`, section 3). A 5-byte jump at 0x401480 in `BN_Main` (bytes checked first)
       leads to a trampoline that sets the film path to `<install folder>>crh>` with the game's
       own `BN_SetMoviePath` (a CD's `crh>` if the folder has no films), then carries on at
       0x40151D (the save name). Not applied without `MAP0\Map0.001` in the game folder.
       `test_install.py films` copies the 4 films into `port/game/CRH`. Run "no CD 1"
       (`win_iso_nocd_01`, no CD drive at all) matches run 2 scene for scene, every border within
       0.1 s (CONFIRMED by running). Not tried yet: the CD fallback, an install path over 240
       characters (`docs/PROXY.md`, section 6);
     - music from files: the MCI commands answered from the user's own CD-audio tracks.
       **DONE 2026-12-06**: `port/src/winmm/music.c`, setting `[music]` (`docs/PROXY.md`,
       section 3). The CD music code is in `docs/engine/cd-music.md`.
       - What it does: it answers every `cdaudio` command itself and plays `MUSIC\track02.wav`
         to `track25.wav` through `waveOut`. It acts as a disc with the PC CD's data track (track 2
         at 1,107,613 ms).
       - Where the files come from: `test_install.py music` copies them, hash-checked, from the
         PS1 USA disc's tracks (the same recordings as the PC CD's).
       - The test outside the game: `proxytest` 90/90 (the plays as `NC.EXE` sends them, pause,
         resume, notify, errors, and the game's loop timed: under 2 ms).
       - Runs "music 1" to "music 4" (CONFIRMED by running and in the sound recordings):
         - the title plays track 6 (its status bit, set by `set_main_menu`), and Chelsea plays
           track 2. The music keeps its exact speed, and a film or the quit stops it;
         - **the loop works** (runs 3 and 4: UP held the title menu up for 4 min). The game's
           timer replays the track one length later, and the new play starts 13–20 ms after the
           old one's end;
         - the game waits about 12 ms for a loop's commands when it has the focus (10 ms of it is
           `waveOutReset`), and once waited 156 ms without the focus (cause unknown).
       - The normal quit (`BERLIN_ShutDown`) never sends `close cdaudio`.
       - New bugs: B42 (volume on/off only, fades lost), B43 (resume restarts the track; so does
         every focus switch), B44 (a paused stinger loops for ever).
       - Not yet seen in a run: pause / resume, stingers, boss themes.
       - Without the focus the game's own DirectSound sounds are silent, but our `waveOut` music
         is not (run 3; HYPOTHESIS: DirectSound's default focus muting).
       - Keys for the game: `run_game.py --press KEY [--press-until TEXT --press-until-count
         N]` sets the key in the game thread's own key state (`AttachThreadInput` +
         `SetKeyboardState`). It touches no window. Return skips the films and starts level 1.
     - settings in `HKCU`: **DONE 2026-12-11**, patch `settings_per_user` (`docs/PROXY.md`,
       section 3; the logic in `port/src/winmm/peruser.c`).
       - The hooks of `RegOpenKeyExA`, `RegCreateKeyA` and `RegDeleteKeyA` send
         `HKLM\SOFTWARE\Activision\Nightmare Creatures[\folder]` to the same path under
         `HKCU\Software`. The first moved call copies the old settings once (machine key,
         then UAC's per-user copy, which wins) with `RegCopyTreeW`.
       - **B45, new and fixed**: the game stores its six binary values as `REG_MULTI_SZ`; Windows
         may give them back a byte longer (not deterministic), and `LoadConfiguration` then
         ignores them (it wants exactly 1, 1, 1, 4, 72, 72 bytes). In the moved key they are
         stored as `REG_BINARY` (write hook, and the copy converts the old ones).
       - Runs "settings 1" to "4", started from our session (no virtualisation, where run 1
         died): the game runs, all key calls go to `HKCU`, exact reads, normal quit writes
         there (CONFIRMED by running). `proxytest` 132/132.
       - Found: the stored `Mode` drifts after a forced end (512x384, then 1024x768, 320x240):
         look at it with R04. Set back to 640x480 by hand.
       - `test_install.py registry` now writes the port's key (`--place virtualstore` for the
         old one); `status` shows it.
     - saves in a per-user folder: patch `saves_per_user` written (hooks `CreateFileA` and
       `DeleteFileA`; `NIGHTMARE.<n>` of the game folder to `Saved Games\Nightmare Creatures`,
       or `[saves] folder`; old saves copied once when the folder is made) and checked by
       `proxytest`. **DONE 2026-12-11** in the game (runs "saves 9" and "10": the folder made
       at the first access, an old save copied once, read and listed). A save written in the
       game: not seen yet (needs a finished level).
       - **B46**: without a frame cap about half of the menu presses are lost; with dgVoodoo2's
         `FPSLimit = 60` all work. Until B26 is fixed, menu runs need that limit (set back to 0
         after the test). `run_game.py --then KEY... --then-hold KEY --hold SECONDS`.
       - The title menu falls back to the films after 1.7 s without a key: press something
         every second or so; UP on Start Game does not wrap.
       The save menu deletes a slot's old file before writing (`CARD_DeleteFile` jumps to
       `BN_NC_DeleteGame`; saves.md corrected);
     - the frame cap (B26) and the clock rate (B01): **DONE 2026-12-11**, patches `frame_cap`
       and `game_clock` (`docs/PROXY.md`; logic in `port/src/winmm/timing.c`).
       - `game_clock`: the calls of `LS_ReadTimer` at 0x451389 (`DrawSync`) and 0x452EA3
         (`VSyncCallback`, the only other writer of `oldTime`) call our clock: 960 units a
         second from the performance counter, so the game's whole-16 steps are 1/60 s.
       - `frame_cap`: `VSync` (0x452E80) jumps to our wait; `VSync(2)` = 1/fps s, `VSync(0)`
         at once. `[timing] fps=30`. High-resolution waitable timer to 2 ms early, then spin.
       - Runs "timing 1" and "2": 30.00 frames and 60.00 steps a second in the menu and in
         level 1; all menu presses work (B46 fixed). `proxytest` 142/142.
       - Menu test runs no longer need dgVoodoo2's `FPSLimit`.
     - the display-mode list (R04): **DONE 2026-12-11**, patch `video_modes` (`docs/PROXY.md`).
       - Memory: the calls at 0x457653, 0x457666 and 0x457675 in `D3D_EnumVideoCALLBACK` call
         ours (unsigned, capped at 1 GB). With dgVoodoo2's `VRAM = 2GB` the unpatched game
         ignores the saved mode and opens at 1024x768; patched it works.
       - B28: the Mode drift of the settings runs was the game's crash fallback (the entry
         before the saved one stored at start; 320x240 wraps to 1024x768). The port keeps the
         saved mode (jump at 0x449562); `[video] crash_fallback=1` steps down, no wrap.
       - Under dgVoodoo2: 258 MB, both lists 320x240, 512x384, 640x480, 800x600, 1024x768;
         Display Options → Resolution works and is stored. 16-bit 4:3 and 16 slots kept
         (widescreen: Phase 6).
     - Direct3D by default: **DONE 2026-12-11**, patch `direct3d_default`: `HAL_Enable`
       (0x4D1CE8) starts at 1; a stored `EnableHAL` = 0 or `-PC` still means software. Runs
       "D3D 1–3": Direct3D's modes 5 / 0 (patch off) / 0 (`EnableHAL` = 0).
     **Step 5 is complete.** Next: step 6, check against the captures.

     Input fixes are Phase 4, but a modern pad must at least work.
  6. **Check against the captures.** First pass DONE 2026-12-11 (`docs/CAPTURES.md`, "The port
     against the unpatched PC and the PS1"; capture `win_iso_handsoff_04` with sound): films
     unchanged; title menu 24.7 s (750 frames at 30) instead of 1.7 s; menu fades 0.4 s, even
     (PS1 about 0.7 s, eased: open); the title music starts on the title screen, the PS1's
     with the menu. Level speed against the PS1 waits for the demo recordings (Phase 4).
     Original plan text:
     - The PC against its own unpatched run and against PS1 Europe: game speed, menus, sound.
     - The attract demo is an exact replay (the recording carries the clock steps), so it is a
       repeatable test of game speed. But the unpatched PC never starts it (found 2026-12-06):
       using it as a test needs a small switchable patch that sends the menu's countdown to the
       demo cycle, as the PS1 does, and the PC level files must still hold the recordings (open).
       HYPOTHESIS: with that, the PC and PS1 Europe play the same demo the same way.
  7. **Linux**: DONE 2026-12-11 (`docs/LINUX.md`). Wine 10.0 in WSL (approved; installed through
     a local copy of Ubuntu's signed archive, since WSL has no network here). Launcher
     `port/linux/ncport.sh` (our WINMM first, Wine's DirectDraw; `--software`). Seen: all ten
     patches, films, music, menus, saves folder, level 1. Speed: software renderer 30.00 frames
     / 60.00 clock steps a second; Direct3D 2.75 frames, because this WSL has no hardware
     OpenGL (llvmpipe; Mesa's d3d12 driver fails). dgVoodoo2 under Wine crashes at start.
     Key presses inside Wine: `tools/port/winekeys.c`. Not tried: a real Linux GPU, Proton.
  8. **Phase 3 report**: DONE 2026-12-11, `docs/PHASE3_REPORT.md`. STOPPED for approval.
* Phase 2 (compare versions, choose the base): DONE 2026-12-06 (report `docs/PHASE2_REPORT.md`,
  approved together with the base, `docs/BASE_ENGINE.md`). Started 2026-12-04 (the user chose
  "Start Phase 2"). The Phase 2 steps, for reference. The brief asks for `docs/FEATURE_MATRIX.md` (every aspect: which version does
  it best, why, evidence), `docs/BUG_LIST.md` (every bug per version, and which versions avoid
  it) and a recommended base engine; then STOP for approval. Plan, in small steps:
  1. Close Phase 1 (done).
  2. First versions of `BUG_LIST.md` and `FEATURE_MATRIX.md` from the Phase 1 evidence, each
     gap named as an open check (done 2026-12-04: bugs B01–B24 with a yes / no / ? mark per
     version, plus limits, copy defects and Phase 3 items; 15 aspects with "best so far", its
     confidence and the open check that will settle it).
  3. Fill the open checks one by one (order may change): the options and menus of every version
     (**done 2026-12-05**, `docs/engine/menus.md`, tool `tools/engine/menus.py`: one menu-table
     layout in all six programs; tables found in each; every screen per version; PC remapping /
     resolution / details / six slots, no passwords or calibration offered (screens left);
     Japan's and the N64's options decoded from code: N64 "Adrenaline" = new bit `+0x22` 0x800,
     Off removes the HUD's second bar and the health drain; N64 "Rumble Pak" = Japan's vibration
     bit 0x400; new bug B25 (N64 View Combos forced back On, cause CONFIRMED in code); the PC
     never shows the Easy pickup help (versions.md corrected); leftovers in UNUSED_CONTENT L15);
     cutscene quality (**done 2026-12-05**, `docs/formats/videos.md` Quality and N64 sections,
     tool `tools/formats/video_quality.py`, viewer `tools/viewers/video_quality.html`: PS1
     pictures best (24-bit against the PC's 5-bit planes; the PC adds 20 × 20 colour blocks and a
     saturation × 0.8 display table), sound no winner by measurement; the PC intro is graded
     brighter (PS1 = PC^1.29), the other videos agree; Japan's cinematic is the Western one frame
     for frame, re-encoded brighter, not re-cut (corrected); the N64 has no videos: intro =
     scene in level 22 (so level 22 is used: corrected), ending = map 19, story pages before
     every level; frames are matched by correlation because the grades differ);
     bugs players report (**done 2026-12-05**, `docs/BUG_LIST.md` section 7 R01–R11, new
     `docs/engine/pc-system.md`, `docs/engine/timing.md` "No frame cap": sources retrorenew.net,
     shoober420's GitHub guide, speedrun.com; the top report "runs too fast" is explained in code:
     the PS1 caps at 30/25 frames with `VSync(2)`, the PC's `VSync` is empty and 17 routines step
     per frame (new B26); the PC d-pad is never read (B27); a crash shifts the saved resolution
     (B28); Glide is never called (corrected everywhere); renderer auto-pick prefers PowerVR when
     an `SGL.DLL` loads, `-D3D` / `-PC` / `-AGP` switches; mode list 16-bit 4:3 ≤ 16 with a signed
     video-memory test; saves in the install folder, settings in HKLM; our PC copy is version 1.0,
     the official 1.2 patch is not in our copies);
     N64 vs PS1 model differences (**done 2026-12-05**, `docs/formats/n64-models.md` "Compared
     with PS1 Japan", tool `tools/formats/model_compare.py`, viewer
     `tools/viewers/model_compare.html`: every N64 mesh paired with PS1 Japan's by owner, creature,
     placement or template shape; 4,036 of 4,423 pairs identical in positions; faces 105,938 →
     95,489, nine tenths back sides dropped (16,790 → 7,394, HYPOTHESIS why); 3,883 flat faces
     textured on the N64; edits on Faceless, Banshee, Pepys, Snake, Jose, ~210 objects; new only
     templates 362/363 (MAP19, MAP21) and three small objects; MAP15's Zombie gone; the extra
     MAP19 Crowley is MAP11's model; PC keeps the fuller models);
     hero palettes (**done 2026-12-05**, `docs/formats/n64-models.md` "Character palette tables":
     the N64 hero uses the PS1's palettes colour for colour, so its dark look is right and our
     export needs no extra step; the earlier "too dark because the tables are not applied" was
     wrong and is corrected everywhere. The character palette tables are the **frozen look**
     (freeze potion, `GT_SetPeopleFreezed`; bluer and darker, black for bats). Who can be frozen
     differs: the PC refuses hounds and demons, the N64 a per-type byte list (Crowley, hound, Boss,
     bats). The 2,706 textured hero faces look like the PS1's flat ones; real texture changes only
     on the Spider, Insect, Boss, Banshee, Zombie, Faceless and 85 object faces);
     camera code (**done 2026-12-05**, `docs/engine/camera.md`, viewer
     `tools/viewers/camera_timing.html`: the same follow camera and numbers in all six programs,
     no player control in any; the PC and N64 read a ms clock but still ease once per drawn frame,
     and their speed limit is 1,230 + 20.5 × fps units a second (PS1: 41 a frame, 1,230 at 30
     fps); N64: full fight draw distance, its own main-menu camera, old camera distance 380;
     word 1 0x20 / 0x800000 = orbit (HYPOTHESIS: death) / top-down camera; 13 dead old-camera
     routines on the PC; camera shot record = position + angles, CONFIRMED);
     controls code (**done 2026-12-05**, `docs/engine/controls.md`, viewer
     `tools/viewers/controls.html`: all six run the game on the PS1's 16 button bits; the PS1
     stick moves the hero (half push = careful walk / half-speed turn, full = run; calibration
     limits, same defaults everywhere); the PC always reports a digital pad (a stick is 4 on/off
     directions from 56.25 % of its travel; the analog code is dormant), 9 bindings per control
     type, movement fixed to arrows / joystick 1, Escape the only pause (B29), key names wrong
     (B30), Xbox triggers = one Z axis "Axe3" (R06 explained); USA: no pad-type test (slow turn
     while blocking on a digital pad), no 5-frame wait (B16); Japan: no right stick / L3 / R3; N64:
     a translator in front of the PS1 code, proportional turning and walk / run values, Use Item
     on L or Z, map only from the pause menu, cheat codes with R / L / C-up / C-right + Z, help
     button pictures identified; L1 + R1 = "Turn Back"; Select opens the map (cheats.md had "item
     board"); controller 2 read everywhere, used only as "any button");
     saves and passwords (**done 2026-12-05**, `docs/formats/saves.md`, tools
     `tools/engine/passwords.py` and `tools/engine/mips_run.py`, viewer
     `tools/viewers/saves.html`: one 384-byte save record everywhere (PS1 card header + game data
     + byte-sum checksum), the N64 big-endian, only the PS1 with an icon; PS1 one save per card;
     N64 Controller Pak note "52" / "NNCE" / "NGHTMR CREATURES", 2 pages, wrappers and libultra
     routines identified, its save never checks the write (B31); PC six files `nightmare.0`–`5`;
     loading per version (Europe: Choose Level; USA, N64, PC: straight in; finished game =
     level 1 + entries 8, 0, 3 + cheat menu; USA no unlocking); passwords: one 8-symbol format in
     PS1 Europe, Germany, USA and the N64, CONFIRMED by running each program's own encoder and
     checker on all 10,560 states and 24,561 passwords; lives capped to 31 and written back (B32);
     one valid password blocked by Europe, Germany, N64 (B33); USA finished-game password leaves
     level 20 (B34); `game_pref+4` 0x8000 is the consoles' password start (level's own item
     stock), not dormant (game-flags, items, UNUSED_CONTENT corrected); N64 Reduce = word 1
     0x800000; versions.md's `CARD_LoadOurGame` row corrected);
     the N64 program's remaining options (**done 2026-12-05**, `docs/engine/options.md`, tool
     `tools/engine/options.py` (`defaults` runs each console's own start-value routine,
     `tests WORD BIT` lists every routine that reads / sets / clears / toggles a settings bit):
     PS1 start values are set by the disc's **boot program** (SYSTEM.CNF), the copy in each
     `PSX2.EXE` is never called (same values; UNUSED_CONTENT L18); **Europe, Germany, USA start
     on Hard**, Japan / N64 / PC on Easy; brightness 0 USA, 30 Europe, 32 N64, 64 Japan / PC;
     Japan starts Vibrations On, View Combos Off (versions.md's guess corrected); N64 starts View
     Combos, Rumble Pak, Adrenaline On; N64 Easy = Europe's three effects (double damage to
     enemies except boss levels, 1.5 × slower drain, pickup help) and none of Japan's; the
     pickup help is **first level only** (map 0, first two pickups) on every console; per-level
     **combo hints**: PC / Europe / USA on Easy only, Japan / N64 with View Combos on either
     difficulty; N64 View Combos = combo list + hints, not the pickup help; B25's effect; N64
     brightness subtracts a darkness 128 − slider through the environment colour (PS1 / PC add
     the slider); rumble start routines Japan 0x80071054 / N64 0x8004702C, the N64 has effects
     14 and 15 Japan lacks; Europe 0x800673A4 = password checker; save +0x12E = item kinds had);
     the PC renderer, remaining part (**done 2026-12-05**, `docs/engine/renderer.md`, tool
     `tools/engine/renderer.py` (`pc [--all]` lists Direct3D SetRenderState calls with both
     values where the code branches on the card record; `n64` decodes the F3DEX2 set-up lists and
     shows the code using each): the hardware renderers need registry `HAL\EnableHAL` (else
     software only; pc-system.md corrected: `HAL` is a folder with `EnableHAL`, `ZBuffer`,
     `Animations`, the last ineffective); `-AGP` = AGP texture memory; Direct3D always
     perspective-correct, bilinear whenever the card can, no mipmaps, depth buffer only with
     `HAL\ZBuffer` (NCSETUP.INI: 0 for every D3D card), else PS1 ordering-table order; depth value
     1 − 0.04 × w; draw distance = fade to **black** (far colour 0 on PS1 and PC) from 3,050 /
     1,750, complete 1,024 further; subtract drawn as a 50 % mix, add-a-quarter as a full add
     (B35); Details only in the software renderer (Low flat, Medium Gouraud affine, High
     perspective; F1–F3 keys); Alt + S screenshots behind WIN.INI `[LIBSYS] Master=FALSE` (L19);
     N64: 512 × 240 drawing, bilinear + perspective, depth buffer, hardware fog to black, noise
     dither, no add / subtract render mode in the whole ROM, combiner (shade − env) × texture =
     the Light Management darkness);
     combat and difficulty numbers per version (**done 2026-12-06**, `docs/engine/combat.md`, tool
     `tools/engine/combat.py` (`types`, `record`, `diff`, `hits`, `export`), viewer
     `tools/viewers/combat.html` (life and block table, damage heatmap with the differences from the
     PC ringed, hits-to-kill both ways, list of differences): per-type life record (8 bytes: life,
     burn, random counter, splash, block chance) and damage record (one byte per attack number, 52;
     N64 53) in every level set; **PC = Europe = Germany = Japan in all 59 sets**; enemy records are
     the same in every level, Play Monster row 0 copies the monster's record; every attack number's
     source and the `GT_GetSubLiveVal` formula (hero → enemy: hero byte × upgrade % × enemy byte
     / 100, × 4096 / 255); USA: per-level hero tuning, tougher MAP0 Gargoyle, CHC-proof Thames
     creature, Snake life 160, Easy doubles in boss levels too, no ÷ 3 for attack 39; Japan: Easy
     halves the **block chance** of all 38 types (the "halved level-start value" solved) and the
     hero's damage taken, fixes B38; N64: four switch bytes (26 REP, 27 freeze, 29 napalm, new 52
     CUT), pistol-proof Zombie / Crowley / Docker / Gargoyle, MAP18 objects 3 × on the heroes, second
     demon type 38 = the Demon's record, its level numbers = the PC's MAP numbers; new bugs B36 (hit
     counter window never resets, all six), B37 (combo action 29 hits nothing: action 28 listed
     twice, all six, combo tables identical), B38 (Cut Body cheat refuses the final Boss's only
     cuttable part; Japan and N64 fixed); leftovers UNUSED_CONTENT L20).
     **Step 3 is finished**: every open check of the plan is done; the remaining "open" items in the
     docs need an emulator or the running PC game (Phase 3).
  4. Recommend the base (`docs/BASE_ENGINE.md`), with the alternatives and why not
     (**done 2026-12-06**, approved by the user the same day). The recommendation:
     - **Base**: the PC program `NC.EXE` 1.0 from the CD (`win_iso`), unmodified (SHA-256
       `15101c87…`). This confirms the brief: the PC is the PS1 main-line code on Kalisto's PS1
       library layer.
     - **Not the alternatives**: not 1.2 (unseen,
       reported choppy; compare it only if the user has it). The PS1 and N64 programs are donors,
       since emulation or recompilation would be a new runtime.
     - **Route 1**: a proxy `WINMM.dll` that patches in memory. `WINMM`, `DDRAW`, `DINPUT` and
       `DSOUND` are not on this PC's `KnownDLLs` list; the fixed load address and the writable
       import table make in-memory patching reliable.
     - **Route 2**: a patched copy with an added section (10 free header slots; no code cave longer
       than 15 bytes).
     - **Platform**: dgVoodoo2, and Wine or Proton for Linux.
     - **New tool** `tools/inventory/peinfo.py` (the program's layout).
     - **New code facts** in `engine/pc-system.md`: the movie player's loader thread (suspended
       and resumed by `DcompressAnim`), the `GetDXVersion` DLL probes, and every timer and probe
       call by routine.
  5. Phase 2 report, then STOP (**done 2026-12-06**: `docs/PHASE2_REPORT.md`, which covers
     - what the brief asked and where it stands;
     - the matrix in short;
     - the bugs by version group;
     - the base;
     - each check's main findings;
     - the corrections made during the phase;
     - what is open;
     - what is to be approved, and the proposed first Phase 3 steps (captures, unpatched 1.0 under
       dgVoodoo2 and plain DirectDraw, our `WINMM.dll` with the first fixes);
     - numbers.

     Originals verified 2026-12-06: 589 files, 0 problems. Approved by the user 2026-12-06: "Approve, start Phase 3".)
  Nothing is run in this phase: the reference captures are the first step of Phase 3, so
  "how it looks / feels" rows stay HYPOTHESIS where code and data cannot settle them.
* Phase 1 (open every version up + unused-content hunt): DONE 2026-12-04 (report
  `docs/PHASE1_REPORT.md`, approved; the reference captures moved to the start of Phase 3).
  The Phase 1 steps, for reference:
  * Done: tools installed (`docs/TOOLS.md`); Ghidra pipeline `tools/ghidra/analyze.sh`;
    **`NC.EXE` contains the developers' debug symbols** (function/variable/source-file names,
    `docs/engine/architecture.md`); level texture pages decoded and viewable
    (`tools/formats/lev_tex.py`, `tools/viewers/textures.html`, served by `tools/viewers/serve.py`
    = launch config "viewers" on http://127.0.0.1:8765/).
  * Done (2): symbol addresses corrected (values are RVAs; first attempt was 0x1000 off,
    caught by string checks) - 3,063 functions named in Ghidra; **level checksums solved**
    (word sums, `load_ffcd_checksum`); **`.004` RS unpacker** (`tools/formats/rs_unpack.py`,
    PC MAP0.004 = PS1 Europe raw file to 99.99%); three `.001` header variants (USA/EU+PC/JPN);
    **PS1 story pictures** (320x512 16-bit) found in the PS1 texture archives; viewer compares
    versions (Germany changed 8 levels' story pictures, e.g. darkened blood).
  * Done (3, 2026-12-01): **level data structure** (`docs/formats/level-data.md`): `.003` =
    `game_data` directory, `.004` = linked records (offset+1 links), map header with start points,
    3,072-cell map grid, OBJ/Perso/MY_TREE/MY_ATM records, textured face records; **palette
    placement solved** (4 per line in slot 5); `tools/formats/lev_data.py` walker,
    `tools/formats/lev_color.py` colours pages "as in game" (viewer default mode).
  * Done (4, 2026-12-01): **model viewer** `tools/viewers/models.html` (own WebGL, no library),
    fed by `tools/formats/lev_models.py`: every mesh in its local space, grouped by owner, with
    wireframe, back-face culling and (since 2026-12-01) flat-coloured faces.
    Characters are not assembled yet (needs `ANM` animations; nodes store no fixed transform).
  * Done (5, 2026-12-01): **skeletons and animations decoded** (`docs/formats/animation.md`):
    Perso words 0x13+k = node of channel k, MY_TREE word 1 = first child / word 3 = next sibling
    (earlier docs had it swapped, corrected), joint offsets, angle → rotation formula,
    ANM record (keys, triple table, 1/2-byte indices). Checked: joint gaps median ≈ 9 units,
    smooth motion. Tools `tools/formats/lev_anim.py`, `lev_anims.py`; viewer
    `tools/viewers/anims.html` shows **skeletons only** (joints and bones): decision to not build
    a renderer that assembles the textured characters (beyond what verifying the decoding needs).
  * Done (6, 2026-12-01): **standing orientation solved** - the game stands the body up through
    the root's parent orientation (−90° on the third angle): 52 of 54 hero poses upright (3 of 54
    before). Built into `lev_anim.py` and the skeleton viewer. The viewer server (launch config
    "viewers") is stopped by the app between sessions: restart it with preview_start.
  * Done (7, 2026-12-01): **map sectors** (`docs/formats/map-sectors.md`): the 36-byte records
    ("map cells" in earlier notes) are the developers' *sectors*: flags (first floor / second
    floor / ceiling), bounding box, centre, edge count, links to outline and heights (heights
    grow upwards); 64 × 64 lookup grid of 512-unit squares (`.003` +0x1704). Tool
    `tools/formats/lev_map.py`, top-down viewer `tools/viewers/maps.html`. **MAP20 and MAP21
    are real maps** (113 and 28 sectors, own start points and grids) that the level table
    never uses (HYPOTHESIS: unused levels; demo/credits/debug paths still to check).
  * Done (8, 2026-12-01): **sector outlines, floors and ceilings decoded** (`map-sectors.md`):
    outline edges with normals, the floor / second-floor / ceiling polygon blocks (flat or
    sloped, textured, shaded), the 26,433 sectors' data chain checked gap-free in 22 levels;
    6,282 wall-only sectors found (my first count missed them). 3D viewer
    `tools/viewers/levels.html` shows textured floors and ceilings; `maps.html` true outlines.
  * Done (9, 2026-12-01): **walls decoded** - every level viewable in full 3D in
    `tools/viewers/levels.html` (floors, second floors, ceilings, walls; textured and shaded).
    Wall format and checks in `map-sectors.md`. MAP20 (unused by the level table) is a complete
    level: two halls with lit alcoves joined by a stepped corridor.
  * Done (10, 2026-12-01): **texture coverage with the sectors** (`lev_color.py`: 29.5 % -> 56.8 %
    of all PC texels coloured; `--candidates` lists trustworthy unused-art regions) and the first
    **`docs/UNUSED_CONTENT.md`**. MAP21 = main-menu backdrop (CONFIRMED); MAP20 = loaded by no
    code path of the PC game (PS1/N64 still to check). Texture-search blind spots: effect frame
    strips (`set_offset_polyTL4`), creature models the walker misses (thin pages), wrapped faces.
  * Done (11, 2026-12-01): **creature models** - none is missing (brute-force scan of all 59 PC
    sets: every textured face list is reached by the walker). Instead found and fixed:
    **`lev_data.py` read every quad's 4th texture corner two bytes early** - that bug WAS the
    "12 % wrapped texture coordinates" (gone; models and coverage corrected); **flat-coloured
    faces** decoded (MY_ATM bytes 0/2, links +0x14/+0x1C; 8,076 faces) and drawn by the model
    viewer; face +20/+24 = **palette number** into per-character palette tables (`game_data`
    +0x77C normal, +0x6E4 alternative; stored CLUTs = normal); `Perso` byte 0x388 = **character
    type** (roster in `level-data.md`). **The three level sets = player character**: set 1
    Ignatius, set 2 the second hero, set 3 the **"Play Monster" cheat** (monster type per level
    in the level table; `build_filename_cd`), cheat menu decoded (`UNUSED_CONTENT.md` L3).
  * Done (12, 2026-12-01): **effect frames** (`docs/formats/effects.md`): effects are level
    objects in fixed slots of the `.003` object table (320–354); the game steps their first quad
    (or all quads) through frame strips: `set_offset_polyTL4` (9 callers), the flame particles
    (hound / boss1, 32 frames = the whole lower half of `_HOUND01`), `anm_text_chd_rep` (item
    pictures). Frame tables in `tools/formats/lev_effects.py`; all 976 animated faces of the
    59 PC sets have their stored rectangle inside a decoded frame. `lev_color.py` paints every
    frame (mean page coverage 59.8 % -> 65.5 %) and, with `--candidates`, marks unused art that
    has an identical copy used in another level (leftover: 48 % of the candidate squares since
    the Done-23 correction). A page is the same in every level that carries it (only MAP9's
    `A_10_1` differs), so no match = shown by no decoded polygon anywhere; the earlier "each
    level's pages were converted separately" was a misread (Done 23). Texture viewer: "outline
    effect frames". Numbers in `docs/UNUSED_CONTENT.md` L2.
  * Done (13, 2026-12-01): **cheat system decoded** (`docs/engine/cheats.md`): 11 codes typed
    on any menu screen (`list_cheat` 0x004BDEF0; `EVERYWHERE` opens the gate, `ALAIN GUYET`
    unlocks all), finishing the game unlocks three entries, effects traced for all ten entries.
    `Play Blur` is dead on PC (`play_efx_blur` is an empty function). **Correction: MAP20 is
    reachable**: a hidden 21st level-table entry, loaded when the nameless cheat (`LOVDIK`)
    is on; on MAP20 the 25 wall alcoves open menu screens 0-24 (`check_cheat_txt`): a hidden
    menu test room. Earlier notes (7), (10) and the first L1 said "no code path": wrong.
    Nothing tried in the running game yet (needs Phase 3).
  * Done (14, 2026-12-01): **PS1 cheats** (`docs/engine/cheats.md`, "The PS1 versions"):
    `PSX2.EXE` is the game program; same cheat system with codes of the four shoulder buttons
    confirmed with Select (checker 0x800685B4 accepts only mask 0x0F01; button names follow the
    PC's bit order, HYPOTHESIS until an emulator test). Europe, Germany, Japan identical; USA
    uses 50-byte records and a shorter unlock-all code, and its level table gives MAP6 monster
    type 22. The hidden MAP20 entry and the MAP20 menu room exist on PS1 too. Play Blur on PS1
    still open (no blur drawing found). MIPS gotcha: disassemble word by word (capstone stops
    at the first data word).
  * Done (15, 2026-12-01): **sounds** (`docs/formats/sound-banks.md`, tool
    `tools/formats/lev_sound.py`, viewer `tools/viewers/sounds.html`): `.002/.006/.010` = sound
    bank = 92-slot **role table** + numbered PS1 VAG headers (PS1 with PS-ADPCM data, PC without;
    the PC plays `WAV/<name>.WAV`; PC engine imitates the PS1 SPU library). Every play call
    checked: sounds come only from the role table or animation events (ANM byte 10 / +0x1C,
    8-byte events; types 1/9/62 characters, 1/2 objects). Findings: role slots 0xB0/0xB2
    (floor-type footsteps) read by **no version** -> 9 sounds never heard (cut feature);
    **PC bug**: `caisse`/`poulie`/`tono` silent (files named `CAIS1_09`/`POUL1_09`/`TONO1_06`);
    **48 PC WAVs never loaded**; PC and PS1 **boss voices differ** (`ADAM1-3`, `JOSE1-3`);
    samples identical in all PS1 regions; USA banks carry a checksum and extra leaf steps.
    PS1 role tables: Europe 0x800D9990, Germany 0x800D9484, Japan 0x800D95E8, USA 0x800D7C38.
  * Done (16, 2026-12-01): **videos** (`docs/formats/videos.md`, tool `tools/formats/video.py`,
    viewer `tools/viewers/videos.html`): PC **CRH = Kalisto's own codec, fully decoded** (three
    5-bit 320x240 planes in an LZ scheme against the previous frame, row-pair storage, per 20x20
    block colour model: one RGB channel stored, two as corrections to linear ramps; 22,050 Hz
    stereo 2:1 delta sound). PS1 STR = MDEC + XA via ffmpeg. Same footage on PC and PS1; **Japan's
    intro (4:55) adds a ~3-min illustrated prologue** and subtitles; PC game-over lacks the PS1
    white flash; skipping the PC logo also skips the intro; PC shows movies with saturation 0.8;
    dead PS1 STR player and an unused movie-subtitle feature in the PC program. `serve.py` now
    answers HTTP range requests (needed to seek in videos and sounds).
  * Done (26, 2026-12-02): **cut creatures** (`docs/UNUSED_CONTENT.md` L5, `level-data.md`
    character types). The programs name every type (`tmdname`, NC.EXE 0x4B6120; same list in all
    PS1 programs; N64 ROM 0x94A90 reworked): the types no level contains are Ratbos (2), Victor
    (3), Sphinx (19), Wasp (21), Janime (29), empty names 23-27, and 36 (N64 only: Dyno). Nothing
    else survives in any version (no P02/P19... animations, no palette tables, zero life and
    damage records; only the Wasp is mentioned in code, GT_IsPeopleAble_Protection). Types 30-35
    are the weapon upgrades (GT_GetUpgradeNb). Set 3 = the "Play Monster" set: the hero keeps
    type 0 with the monster's animations, matching byte 4 of the level table in all 16 levels.
    Model and animation viewers label characters with the program's names
    (lev_data.type_names / n64_models.type_names, read from the user's own copies).
  * Done (27, 2026-12-02): **animation details** (`docs/formats/animation.md`, `anims.html`).
    Easing curve decoded from GetBSplineValY (two bytes per key segment; (128,128) = linear, 86 %
    of segments); the angle blend wraps at a half turn; GT_FollowPosition cross-fades poses.
    Root motion = event type 0 plants a body part (MovePerso3D keeps it still; 481 of 526 PC
    character animations), types 3/4 add speeds. The viewer eases as the game does, walks the
    skeleton by planting (walk P00MAR00: 765 units per loop, also on the N64) and shows the
    stored animation names for the PC/PS1 too (exports now include names and events).
  * Done (28, 2026-12-02): **event types** (`docs/formats/events.md`, event list in
    `anims.html`). Three handlers (characters GT_GenObjectMessages, objects ...Obj, second layer
    ...Mix) plus readers at animation start (GT_InitPersoAnim: repeat count 16, cross-fade 56,
    start speeds 57/58, bobbing 59, teleport setup 220-228) and GT_CheckSectorObjAnm (object 70 =
    trigger sectors). Every type used in the PC data mapped; handled but unused: character 83,
    object 42, 43, 72-75, 91; used but read by nothing: character 37, 55, object 0, 10, 29, 30,
    34, 41 (UNUSED_CONTENT L10). Footsteps (62) fall just before the planted foot changes.
  * Done (29, 2026-12-02): **object animations** (`level-data.md` "Animated level objects",
    `models.html` assembles and plays them, `lev_models.py` exports `objects`,
    `lev_anim.object_tree` / `anim_dict`). OBJ word 1 = scene tree, word 0 -> sub-record (word 4 =
    48 channel nodes, word 5 = ANM). 253 animated objects in PC set 1; posed like characters
    with the same display turn (45 of 45 doors/gates/signs upright). Hinge check: doors swing
    about a fixed edge, MAP0's tomb lid slides, the sign sways. Browser pane hidden: checked
    by pixels and numbers, not by eye.
  * Done (30, 2026-12-02): **object placement** (`level-data.md` "Animated level objects").
    OBJ +0x18 x/y/z (height = -y), +0x20 angles (always 0x4000, 0x4000, facing) orienting the
    root, +0x34 grid cell, +0x38/+0x3A sector list. Every listed object lies in a sector; posed
    objects' lowest points a median 1 unit from the floor (1,523 objects). Objects without a
    sector list are run-time templates. `lev_models.py` exports static placed objects too;
    `models.html` assembles them, `levels.html` shows all objects in the level, animated ones
    moving. Browser pane hidden: checked by numbers and pixels, not by eye.
  * Done (31, 2026-12-02): **object triggers** (`level-data.md` "Object triggers", tool
    `tools/formats/lev_triggers.py`, `levels.html` checkbox "triggers"). Behaviour record S (OBJ
    word 0) = state machine idle -> 1 -> 2 -> removed; scripts S+0x34/0x38/0x39 (`set_obj_move`
    cases), effects by OBJ +0x2C/+0x30 bits. Triggers: step (hero sector = S+0x48, +0x30 bit
    0x2000), blow (bit 0x10000), fire (0x8000), linked objects (S+0x44/0x46), characters waking
    (Perso +0x2D0, +0x37C..+0x382), event 229 (object ID +0x58), death scripts, boss block (game
    data +0x6360), radius, timers. Event 70 = arrival sectors of travelling objects (events
    55/57/58), not a step trigger (events.md corrected). Character start x/z at Perso
    +0x27C/+0x284. S+0x36 = camera shot (game data +0x1750). 111 of 3,975 objects without a
    trigger (UNUSED_CONTENT L11). PS1 Europe/Germany identical, Japan 12 changes.
  * Done (32, 2026-12-02): **N64 objects** (`n64-models.md` "Objects"). N64 OBJ: same links, new
    layout (+0x0C pos, +0x14 angles, +0x20/+0x24 flags, +0x28/+0x2A sectors, +0x3A ID, +0x3C cell);
    tables moved: objects +0x83C, animations +0xF34, boss block +0x2A04. Perso trigger fields
    +0x44 (+0x48 from +0x380). Sector refs are N64 records (translated by the cartridge table).
    3,815 of 3,839 objects match PS1 Japan; 7 levels renumbered with references carried along;
    ~30 gameplay edits. Fixed: n64_models walked objects at the PC offset (labels 10 off, 439
    template meshes missing). `lev_triggers.py` reads the N64 (`N64Source`); `n64_models.py
    export` writes objects; `levels.html` shows N64 objects and triggers (checked by eye).
  * Done (33, 2026-12-02): **N64 wall textures** (`n64-textures.md` "Walls"). The PS1 wall parts
    stay; after the shade bytes a stream lists texture groups (count, u32 vertex mask LE, palette
    entry u16 LE, page slot, tile); G1 = untextured quads by group, K7/K6 = faces with group number
    and texture words (s/2, t/2 signed bytes, 2 texels per step), G2 empty. Faces of a group share
    vertices whose coordinates K7/K6 write. Checks vs PS1 Europe: 99.97 % of quads map, tiles
    99.2 %, coordinates 90.9 % within 2 texels. `lev_map.py n64_usa` exports one textured surface
    per group (63,638 groups); `levels.html` draws them, N64 shade / 255 (was / 128: too bright).
    Open: mask bit 31 (own vertices per quad), the stream's second byte.
  * Done (34, 2026-12-02): **wall part roles** (`map-sectors.md` "Part roles"). A = lower wall
    (from the neighbour's floor), B = middle wall filling an opening (bit 2 standing, bit 8 = the
    hero's blow breaks it / broken), C = upper wall (lintel, side under a second floor); parts
    stack (A top = B bottom 98 %, B top = C bottom 89 %); A+C without B = an opening (median 304).
    `add_break_walls` drops a sector's middle walls (blow: mode 0, bit-8 walls only; objects and
    characters: mode 1, all); `build_middle_wall` makes their debris. `levels.html` checkbox "wall
    parts" tints them. 435 edges hold blow-breakable walls, 1,735 trigger-only.
  * Done (35, 2026-12-02): **sector flags** (`map-sectors.md` "Flags"). From every routine that
    tests them: floor materials (first floor 0x80000000 water, +0x40000000 deep and deadly,
    0x40000000 alone fire; second floor 0x10000000 / 0x8000000 the same), 0x800 blocked for the
    hero (+0x40 a blow breaks the obstacle, +0x80 fire does), 0x80000 blocked and 0x10000 closed
    for the other characters, 0x200000 no footprints, 0x20000000 another step sound, 0x8 floor
    sort offset, 0x20000 always subdivided, 0x800000 / 0x1000000 floors hidden until revealed;
    word 1 bits 17-20 break sound, 21-22 break message. Open: 0x4, 0x400, 0x400000, 0x2000000,
    0x4000000, the floor types. `levels.html` "highlight sectors" outlines them.
  * Done (36, 2026-12-02): **floor types = light levels**, and the rest of sector word 1
    (`map-sectors.md` "Word 1"). Bits 9-12 / 13-16 index the level's 10 grey light colours
    (game data +0x57F8) that characters, objects and bats standing there take (Perso +0x2E0,
    OBJ +0x28); r = 0.52 with the floor shade. Bits 4-8 = visibility zone: from the camera's zone,
    the zones in its hide list (game data +0x581C) are culled. Bits 23-30 = edges drawn on the
    map screen (81 % carry walls). `lev_map.py` exports both tables; `levels.html` "highlight
    sectors" shows light levels, zones and map lines.
  * Done (37, 2026-12-02): **N64 light levels and zones**. N64 floor code (RAM 0x8000A944) loads
    the character's colour from structure file +0x1F4C + 4 * light index: equal to the PC's
    +0x57F8 in all 22 levels (level 22: its own ramp). Zone hide lists live in the map header
    (+0x30 + 8 * (zone - 1), zones 1-30) in every version; the PC code reads a game-data copy
    (+0x581C), the N64 code the header (RAM 0x800375D4). `lev_map.py` exports both for all
    versions; `levels.html` light/zone views now work on the N64.
  * Done (38, 2026-12-04): **PS1 programs checked against the PC** (`docs/engine/versions.md`,
    tool `tools/engine/ps1_compare.py`: finds the PS1 twin of a named PC routine by the numbers
    both use, compares flag bits, compares the object scripts of every version, prints any
    script's code side by side). All four PS1 programs and the N64 have the same 100 object
    scripts (44 code blocks, the same 56 numbers without code, same heights, sectors, IDs); the
    PS1 trigger and sector-flag routines use the same bits. **PS1 USA alone differs**: script 24
    rises 5 units per frame instead of 8 (MAP11's three barriers), the character flags "trap" and
    "set on fire by the hero" (Perso +0x2D0) are 0x100000 / 0x40000 instead of 0x40000 /
    0x100000, the 5-bit field of the body-part words (Perso +0x10C) sits one bit lower. HYPOTHESIS:
    a side branch of the code (built 11 days after Europe's). Also found: step triggers can be
    limited to the upper floor of their sector (S+0x48 bit 0x2000; hero Perso +0x2C8 bit 0x10000 =
    on the second floor), used by no level of any version (UNUSED_CONTENT L11); OBJ +0x30 bit
    0x20000000 = a pick-up's state between frames.
  * Done (39, 2026-12-04): **USA program against Europe, routine by routine**
    (`docs/engine/versions.md` "USA against Europe", tool `tools/engine/ps1_diff.py`; `--c` diffs
    Ghidra's decompiled C from the new PS1 exports `work/ghidra/ps1_usa`, `ps1_eur`, made with
    `tools/ghidra/analyze.sh`). Of ~945 routines: Germany changes 10 (calibration), the USA 154,
    Japan 248. USA changes: 11 = Europe's PAL adaptations (256 lines, `SetVideoMode`, timing by
    24 not 20); ~22 renumbering only; dozens of **main-line fixes the USA lacks** (Europe, Japan
    and the PC have them; 10 checked in `NC.EXE`): enemy types 6/18 skipped by the nearest-enemy
    search, an uninitialised combo flag (USA bug), no snapping onto a floor inside geometry, demo
    fade-out, object brightening (the USA loads a GTE light matrix instead), vials landing on
    upper floors, vial reach 170/200 (USA 160/320), break margin 24 (USA 32), animation event 231,
    water bits reset, controller-pull pause, MAP20 return level, and more; a few USA-only bits
    (boss-mode hero placement in `Seb_RunCam`, relative jump heights). Data: save names
    `BESCES-`/`BASLUS-00582`, a combo-name typo, and **type 1 named "Shirley"** in the USA name
    list (Nadia's page is `_SHIR01`: an older name, UNUSED_CONTENT L5; corrects `level-data.md`).
    HYPOTHESIS, strongly supported: the USA program is an **older snapshot** of the code, built
    later. `ps1_diff.py` now also finds `main` (reached by a jump) and the entry point.
  * Done (40, 2026-12-04): **Japan program against Europe, routine by routine**
    (`docs/engine/versions.md` "Japan against Europe"). New Ghidra export `work/ghidra/ps1_jpn`;
    Europe and USA re-exported with the Sony library named (new pre-script
    `tools/ghidra/SetProgramOptions.java` sets "PsyQ Version" 3611, because the add-on reads
    their 3.6 stamp as "360", a set it lacks); `ps1_diff.py` now shows library routines by name,
    ignores indentation in `--c`, and decodes the GTE instructions capstone skipped (counts
    unchanged). Of Japan's 248 changed routines, 119 are a **newer Sony library** (Psy-Q 4.0, with
    `libpad`); the game changes: **DualShock vibration** (14 effects, option "Vibrations",
    `+0x22` bit 0x400), option **"View Combos"** (bit 0x200; gates the Easy pickup help), **more
    Easy / Hard effects** (the option itself is on every version: `+4` bit 0x8000000; Japan adds
    halved damage, slower knives and fireballs and more on Easy, an item lock below weapon level 2
    on Hard), **weapon-upgrade rewards** (+5 items, a revival at level 3), level names in the
    chooser and pause screen, compact faces and an RS unpacker in the code (matches the Japan
    level data), and **two fixes the PC lacks** (item count never below 0 in `GT_PersoAct`; map
    lines joined only within a group): Phase 4 candidates after an emulator test. The 55 routines
    the USA and Japan both changed are now separated. HYPOTHESIS: Japan = the main line continued
    after the PC.
  * Done (41, 2026-12-04): **item slots named** (`docs/engine/items.md`): the 16 slots of
    `set_it_board_defs` (object 347 + slot), the developers' pick-up names from
    `check_collect_obj` (`FIOL_EXP`, `FIOL_FRZ`, `FIOL_NAP`, `XTRA_AMO`, `FIOL_LIV`, …), models
    looked at in `models.html`, effects read from the code; PS1 slot table identical. Pick-ups
    counted in every version (PC = PS1 Europe / Germany / Japan; USA: swaps in seven levels; N64:
    no names, the kind sits at OBJ +0x34, 12 more lives in MAP20). **Item 1 `FIOL_ATR` is placed
    in no level of any version and no code gives it: a cut item** (`UNUSED_CONTENT.md` L12).
  * Done (42, 2026-12-04): **item effects and the game clock** (`docs/engine/items.md`,
    new `docs/engine/timing.md`). Clock: a vsync callback counts, `myCurrentTime` = count × 20
    (PC, PS1 USA / Japan) or × 24 (PS1 Europe / Germany, PAL 50 Hz) = 1,200 units a second on the
    consoles; the PC imitates vsync from `GetTickCount` in 16 ms steps (max 3 per frame) = 1,250 a
    second, 4 % fast; leftover PC debug keys V (clock per frame) and X (FPS line, needs `WIN.INI`
    `[LIBSYS] Master` not TRUE). Effects: FLH stops enemies' behaviour routines and turning for
    10 s; REP makes enemies steer by the mirrored angle for 20 s; ATR is a short-lived ground mine
    (nothing lures enemies to it); **ATO makes enemies fight each other** (nearest target, full
    damage between enemies, limb cuts after 10 s; corrects the earlier reading); **the GAT gun
    does nothing** (use type 4, its animation has no throw or shot event; L13); pistol rules;
    Crowley throws CHC (event 26). Flags: +0x2C8 bit 1 = hero, bit 0x8000 = "Play Monster"
    player; +0x2D0 0x40000 (trap) = immune to all item effects, double damage on the hero.
  * Done (43, 2026-12-04): **the two game flag words mapped** (new `docs/engine/game-flags.md`,
    tool `tools/engine/pref_bits.py`: who sets, clears and tests each bit of `game_pref+0` / `+4`).
    The `0x30` modes are **demo playback**, not 2-player (corrected in `items.md`,
    `level-data.md`, `versions.md`, L12): 0x20 = attract demo, 0x10 = never set (no key exit,
    real-time clock). Level flags = `.003` 0x6320 (weather 0x80–0x400, boss levels MAP15–18 =
    0x800000–0x4000000, two bits nobody reads). Death: 0x800 life lost (menu 4), 0x1000 game over
    (menu 5), 0x2000 continue. **Unused**: word 1 0x8000 starts a level with its own item kit
    (`.003` 0xF4 counts, 0x110 owned flags, filled in every level); 0x40000 longer demos; 0x8 no
    health drain; word 0 0x80000 freezes the clock; more in L14. `GetMyCurrentTime` gets word 0's
    0x10 / 0x20 in registers (hidden in Ghidra's C).
  * Done (44, 2026-12-04): **Germany against Europe** (`docs/engine/versions.md` "Germany against
    Europe"; new Ghidra export `work/ghidra/ps1_ger`). Of the 10 routines `ps1_diff.py` lists, 5
    are only shifted routine boundaries (the span is byte-identical with addresses masked). Real
    changes: `set_perso_blood` and `set_blood_disp` keep only the **green part of the light
    colour** that tints the blood (red texture → near black: the "black blood"); the menu text
    routine drops the textured band behind the menu entries (HYPOTHESIS: a blood splash) and draws
    every letter opaque; two Sony sound-library routines differ. Level files: `.001` offset 12 =
    the `.004` checksum (CONFIRMED); the `.004` bytes = hero Perso +0x2FC and a few palette-table
    words (HYPOTHESIS: saving leftovers). `INVENTORY.md` §6.2 updated.
  * Left open at the close of Phase 1: the reference captures (first step of Phase 3); then in
    an emulator: Japan's option defaults, vibration and
    Easy / Hard effects, the two Japan fixes, the USA object lighting, push distance and vial
    reach, the PS1 button names, Play Blur, the MAP20 room, the silent PC sounds, the floor
    footsteps, the German blood and menu, and the dormant game flags (`game-flags.md`). (The colour-tolerant
    comparison is no longer needed: pages are identical across levels, Done 23; the strongest
    candidates and the item texture scroll: Done 25.)
  * Done (17, 2026-12-01): **USA and Japan level data** (`level-data.md` regional layouts,
    `regional-levels.md`, tool `tools/formats/lev_diff.py`): USA = same records with an older
    `.003` (120 bytes shorter: no sector-stack work area at 0x10, no word at 0x12C, shorter tail;
    `lev_data.usa_directory_to_standard`); Japan = `.004` RS-packed and every face record 4 bytes
    shorter (byte vertex numbers; flag 0x40 meshes append high bytes). `lev_data.load_set(version,
    level, set)` handles all versions; every level tool uses it. Content: **PC = Europe** (94 bytes
    in unvisited fields); **Japan = Europe + fixes** (sector flag 0x800 = blocked for the hero on
    14 sectors of MAP0/3/9, a rebuilt MAP2 area, one menu object moved); **USA = a different,
    probably earlier edit** (100 USA-only and 18 Europe-only objects, sector and start-point
    changes, a zombie part with 2 flat faces, MAP3 props Europe lacks). Map, level and model
    viewers now show every version; `maps.html` marks sectors that differ from another version.
  * Done (18, 2026-12-01): **N64 opened** (`docs/formats/n64.md`, tool `tools/formats/n64_rom.py`):
    file directory at ROM 0x9CBB0 (2,198 files, bit 0 = RS-packed, base 0xA56F0; loader RAM
    0x8005DB24), level-set table 0x9EE0C (61 records: level, character, file range; levels 0-21 =
    MAP0-MAP21, **level 22 N64-only**, apparently unused), level table 0x94B30, cheat table 0x97BC8
    (= PS1 Europe codes), character names (1 = Nadia, 15 = Faceless), 9 music tracks named
    "Creatures 1-5 / Boss 1-4", global sound bank of 260. Level data = PS1 format big-endian with
    only real sectors (`lev_map.py` reads it with endian ">", exports `n64_usa` maps); N64 levels
    descend from the Japanese data plus edits; the last sector's heights are missing in 7 levels.
  * Done (19, 2026-12-01): **N64 sounds and music** (`docs/formats/n64-sound.md`, tools
    `tools/formats/n64_sound.py`, `n64_music.py`, viewer `music.html`, N64 in `sounds.html`): one
    global bank of 260 named sounds (name table ROM 0x9F2E0: name, samples, loop, rate;
    PtrTablesV2 0xF18E60 = Nintendo ALWaveTable/ADPCM book/loop; VADPCM data 0xCE5EE0, each sample
    with a silent first frame); the N64 code imitates the PS1 sound chip like the PC; level role
    files = PS1 `.002` header layout with sound number + 1 (+ two N64 sounds `BOUM`/`BLAM` where
    the PS1 has its count). Sound effects = the PC/PS1 recordings (220 of 221), only those the game
    loads, the PC-silent three under their right names, N64-only `BLAM`, `PLIC`, `VITRINE8`.
    Music = nine FastTracker 2 songs ("U_XM": XM without samples/envelopes; cell = note − 1,
    instrument, volume column as effect, effect; pitch = FT2 linear table, CONFIRMED in the player),
    converted back to XM and rendered with libopenmpt; 7 match their CD tracks in key and octave,
    `GOTHIK4B` is a semitone higher, `BONUS` is N64-only; renderings ~15–20 cents sharp (finetune
    lost, HYPOTHESIS). Also fixed: `n64_rom.py` missed MAP13's texture-name file (`T14_1.TEX`).
  * Done (20, 2026-12-01): **N64 textures** (`docs/formats/n64-textures.md`, tool
    `tools/formats/n64_tex.py`, N64 in `textures.html`): pages re-made as 64 × 64 CI4 tiles
    (2 KB, loaded from segment 8 + tile × 2048), 209 page files (16 or 4 tiles; all character
    pages 4) stored once and named per level (20-byte records: name, slot, kind, 1-based file);
    one global palette file (the last file: 2,141 × 16 PS1 colours, big-endian, STP used), each
    level's palette list = a bitmap in its structure file (last file of its range, +0x1254 count,
    +0x1258 bitmap), converted to RGBA 5551 plus grey copies (RAM 0x80076204). 371 page names as
    on the PS1; N64-only `CREA.TEX` (title letters) and `_VIAN1_10`; `_GARG01`/`_JOSE01` reduced
    copies. Not decoded: how the geometry names tiles and palettes (floors: PS1 slot − 1 and
    palette numbers, no UVs). Found on the way: the second `V4.0` file = 64 × 64 sector grid; a
    3,072-entry table PS1 sector number → N64 record, now used by `lev_map.py` (73 sectors re-shaped,
    not new; only MAP20's 39 extra sectors lack a PS1 number). Lesson: capstone's `disasm()` stops
    at the first undecodable word; scan the program word by word (`scratchpad/n64/n64_disasm.py`).
  * Done (21, 2026-12-01): **N64 models** (`docs/formats/n64-models.md`, tool
    `tools/formats/n64_models.py`, N64 in `models.html`): the N64 splits the PS1 `.004` into many
    files with links (file number + 1) << 20 | (offset + 1); the level structure file is the PS1
    `.003` directory with these links (PS1 offsets); meshes rebuilt: vertices x, y, z, t, s (tile
    texels), 4-byte faces (tri: 3 bytes + flag; quad: 4 × 5-bit, corners round the edge), a drawing
    stream per mesh (FE colour, FF page-file/global-palette/tile, draw records n + 4 face counts,
    stops when all faces are drawn); the game patches page and palette per level at load time
    (RAM 0x80065A40). All 4,593 meshes decode, all 72,638 textured faces resolve; 3,943 meshes match
    PS1 Japan exactly, 488 only N64, 523 only PS1. Cross-part hero faces (FC/FD commands) skipped.
    Scratch scripts: `scratchpad/n64/walk.py`, `n64_disasm.py` (renamed from `dis.py`, which
    shadowed Python's own `dis` module).
  * Done (22, 2026-12-01): **N64 animations** (`docs/formats/n64-animations.md`, tool
    `tools/formats/n64_anims.py`, N64 in `anims.html` with animation names): each ANM is a file
    of its own with local offsets (from the record start); motion identical to PS1 Japan in every
    shared animation (except `EMPTYANM`); events renumber sounds (global + 1) and sectors (N64
    records, as the cartridge table); `CHAIN_03` lost its CHAIN sound, `POPO1_12` + `LEV2`,
    `P28MORT2` + `GUN`. N64 Perso layout: default anim word 0x0D, skeleton 0x10-0x3F, extra trees
    0xAA-0xAE, type byte 0x3D0 (`n64_models.py` fixed). Demon = type 38 in MAP12/13/14/18/19;
    N64 MAP19 has an extra Crowley. Every level set has its own role file (`n64_sound.py` reads
    all sets now): only `CHAIN` is never played on the N64.
  * Done (23, 2026-12-01): **texture archives corrected** (`docs/formats/level-files.md`,
    `tools/formats/lev_tex.py`). The pixels start right after the palettes (count at +0x20); on
    the PS1 the story picture sits BEFORE the palettes (its size at +0x24, PC -1). Read from
    `GT_Trans_BF_Vram` (0x442340) and checked on all 295 archives. Our export had read from a
    fixed names + 0x37D8: every PS1/PC page was shifted (48 texels sideways mod 64, plus rows),
    the PS1 "palettes" were story-picture pixels (every PS1 colour shown was wrong) and the PC
    lists ended with ~40 fake palettes. Now the PS1 Europe/Germany/Japan palettes equal the PC's
    (21,270 of 21,270); USA pages = Europe's in 990 of 1,059 (not "repacked"; mesh texture
    coordinates equal in 4,137 of 4,144); `b` - 1 = the video-memory texture page (CONFIRMED).
    Textures, coloured pages and models of all PS1/PC versions re-exported; unused-art numbers
    redone. Found through the N64 floors (next item).
  * Done (24, 2026-12-01): **N64 sector textures** (`docs/formats/n64-textures.md`, `lev_map.py`
    n64_usa export, `levels.html`). Floors/second floors/ceilings: texture word bits 12-15 =
    page slot (record slot - 1), bits 0-11 = entry of the sector palette table (game_data
    +0x1250, count +0x124C, u16 global palette numbers; = the PS1 palette number on 94 % of
    floors). No texture coordinates: a 12-byte mapping record (t0, s0, byte, tile in flags & 15,
    s16 2x2 matrix /4096 on the stored x, z relative to vertex 0). Checked against the PC: the
    tile is the PC/PS1 page's 64x64 square, pixel-identical in 696 of 714 uses, and the named
    palette is the PC palette in 693 (3 misses: MAP21); 2,637 of 4,693 floors with PS1-equal
    vertices reproduce the PS1 coordinates, the others got new (shifted / turned) mappings
    (why: open). N64 pages = PC/PS1 pages cut into tiles (2,879 of 3,040 tiles identical), N64
    palettes = PC palettes (2,073 of 2,141). Walls (RAM 0x80064B2C byte stream) not decoded.
    Found on the way: the texture-archive misread (Done 23).
  * Done (25, 2026-12-02): **unused-art review** (`tools/formats/unused_review.py`, review list
    and marks in `textures.html`, `docs/UNUSED_CONTENT.md` L2). The item "texture scroll" is an
    8-frame flip-book (`set_anm_obj_tex`, called (mesh, 0x70, 0x70)) started only by
    `set_anm_obj_bounce` for slot type 1 = object 348 (`game_data` +0xD84), a quad on INGAME00
    in all 236 sets: painted by `lev_color.py` (which now also stores each page's main palette).
    Every PC candidate square checked against the PC, PS1 USA/Japan and the N64, once per
    distinct page: 5,487 leftovers, 2 PS1 USA/Japan only, 47 N64 only, **5,053 unused in every
    version on 155 pages**; the largest looked at by eye (whole pictures: textures, a window
    outline, an emblem, a carved panel, railing variants). `A_10_1` is probably not art
    (noise-like data). The viewer's marks were checked by reading the canvas pixels (red outline,
    main-palette colours); the browser pane was hidden, so not yet looked at on screen.
  * Phase 1 closed 2026-12-04 (`docs/PHASE1_REPORT.md`). Left open in its section 8: reference
    captures (moved to the start of Phase 3), glTF/OBJ export (optional), two N64 wall details,
    smaller leads.
  * Tool notes: `tools/ghidra/showfunc.py EXPORT NAME` prints a decompiled function;
    `REPROCESS=1 bash tools/ghidra/analyze.sh ...` re-runs scripts on the existing project.
* Ghidra exports: `work/ghidra/nc_pc/export/` (`functions.tsv`, `strings.tsv`, `decompiled.c`).
* Viewer previews are game data: they live in `work/viewers/` and are never published.

## How to resume

1. Read `CLAUDE.md` (rules) and this file.
2. Run tools from the project root with the venv and isolated mode:
   `.venv\Scripts\python.exe -I tools\<area>\<tool>.py ...`
   If `.venv` is missing: `python -m venv .venv` then
   `.venv\Scripts\python.exe -m pip install -r tools\requirements.txt`.
3. Never `cd` into `originals/` or `work/` to run anything (untrusted data folders).
4. Check that the originals are intact:
   `.venv\Scripts\python.exe -I tools\inventory\hashtree.py originals docs\hashes\originals.tsv --verify`

## Key facts so far (details in `docs/INVENTORY.md`)

* Versions present: **PS1 USA (SLUS-00582), Europe (SCES-00582), Germany (SCES-00684), Japan
  (SIPS-60027)**, each with a Redump-verified data track; **N64 USA (NNCE, No-Intro-verified)**;
  **Windows English (Activision v1.0)** as a 2011-rebuilt CD image (`win_iso`); **4 verified PS1 BIOS images** (`ps1_bios`: USA ×2, Europe, Japan).
* Nothing known is missing: Redump lists exactly these four PS1 releases, No-Intro only the USA N64.
* Build order (program dates): PS1 Europe/Germany 1997-09-15 → PS1 USA 1997-09-26 → PC 1997-12-04 →
  PS1 Japan 1998-01-16/23 (newest). N64 date unknown.
* Germany = the European master with a rebuilt `PSX2.EXE`, 2–14-byte edits in every level and a bigger
  change in level `MAP1` (INVENTORY §6.2), so the black-blood work has concrete targets.
* USA level files differ heavily from the other regions (20–97% of bytes): content or encoding? Unknown.
* Pristine PC executable: `work/win_iso/disc/fs/DATA/NC.EXE` (built 1997-12-04).
* Music: PS1 USA and PC CD-audio are the **same master**. The PS1 tracks are the clean source.
  The PC image is a jittery rip with cue boundaries about 1.84 s late. Regional soundtracks differ:
  USA has 15 `END` stingers and a 3:16 cut of `GOTHIK5`; Europe/Germany have the full 6:22 `GOTHIK5`;
  Japan has shortened main themes; Europe/Germany/Japan share one boss-theme master, USA another
  (INVENTORY §6.4).
* PS1 and PC share the level layout: 22 slots `MAP0–MAP21`, 1–3 four-file sets each.
* The game code is one line: PS1 Europe, Germany, Japan, PC and N64 agree wherever compared; the
  **PS1 USA program alone differs**: an older snapshot of the code (HYPOTHESIS, strongly
  supported: it lacks dozens of fixes the others share; `docs/engine/versions.md`), so nothing in
  it needs porting. PS1 routines are found from their named PC twins with
  `tools/engine/ps1_compare.py`; two PS1 programs are compared with `tools/engine/ps1_diff.py`.
* PC engine: LibSys (Kalisto), MSVC, DirectX 5 (DirectDraw/D3D), plus Glide and PowerVR SGL
  renderers loaded at runtime, and MCI CD audio. See `docs/engine/first-look.md`.

## Decisions taken (and why)

| Decision | Why |
|---|---|
| Version IDs `ps1_usa`, `ps1_eur`, `ps1_ger`, `ps1_jpn`, `n64_usa`, `win_iso`, `ps1_bios` | short and unambiguous; used everywhere |
| `cdimage.py` honours CUE `PREGAP` (gap not stored in the BIN) | the regional images are single BINs with that line; disc addresses must stay exact |
| `audiomatch.py` rebuilds disc B's audio area from the BIN, pregaps included | gluing WAVs together shifted every track by 150 sectors on images that store pregaps |
| Raw video files compared by sector payload only (`bytediff.py --listing`) | every raw sector header holds its own disc address, so identical videos never match byte for byte |
| `originals/archives` = the 4 archives, `originals/media/<ID>` = their unpacked contents, all read-only | disc images are original media too; read-only protects them from tools |
| Files with PS1 Form 2 sectors are stored as raw 2352-byte sectors | lossless; ordinary ISO extraction corrupts them |
| Project venv `.venv` + `python -I` | `-I` keeps stray modules near game data from loading; the venv holds our packages |
| Own InstallShield 5 reader instead of installing `unshield` in WSL | avoids system installs; output verified by exact sizes |
| `_INST32I.EX_` and the DirectX redistributable not unpacked | third-party installer/runtime code, no game content |
| Git identity repo-local: `Radien <radien@localhost.invalid>` | no real e-mail in history if tools are ever shared; the user can change it |
| Git tracks only tools, docs, hash manifests; never game data | legal rule 7 |
| Emulator and game windows get their keys as posted key messages to that one window (`tools/capture/winkeys.py`) | the user chose this on 2026-12-06 ("Script sends keys"): nothing else on the desktop receives them, and the desktop app's screen control cannot find portable programs. Only for windows of programs we start ourselves |
| Phase 8 modernizes the engine from the inside, original look by default, every enhancement a switch (2026-12-18) | the user: engine swaps break old games; modernize freely but never change the aesthetics or remove features (`docs/PHASE8_PLAN.md`) |
| PS1 reference captures with DuckStation's own recorder, not a screen recorder | it records the emulated frames and sound exactly, frame for frame, even when the window is covered |

## Leads for Phase 1 (not started)

1. `NC.EXE`: ~~find the renderer selection (D3D / Glide / SGL / software?)~~ (done 2026-12-05:
   Direct3D, PowerVR, software; Glide never called; `docs/engine/pc-system.md`), the LibSys path
   translation (`>` separator), ~~the cheat functions~~ (done: `docs/engine/cheats.md`), debug
   features and ~~command-line switches~~ (done: `-PC`, `-D3D`, `-AGP`), and the "fast file" reader.
2. ~~What the 1–3 sets per level are~~ (solved: player character, `level-files.md`) and which of
   the 22 level slots the game really uses (MAP21 menu backdrop; MAP20 hidden menu test room
   behind the nameless cheat).
3. ~~Videos: PS1 `MOVY/*.STR`; PC `CRH/*.CRH`~~ (done: both decoded, versions compared;
   `docs/formats/videos.md`).
4. ~~Sounds: which of the 266 PC `WAV/` files are referenced by the game~~ (done: 48 never
   loaded, 3 silent by a naming bug, 9 never played; `docs/formats/sound-banks.md`).
5. PS1 program structure: tiny boot EXE plus `PSX.EXE` / `PSX2.EXE` / `STREAM1-3.EXE` / `CREDITS.EXE`.
6. ~~N64: find the ROM's data table and compression~~ (done: `n64.md`; sounds and music: `n64-sound.md`).
7. Why PS1 level files are about 2× the size of the PC ones (texture format? more data?).
8. View the 22 PC JPEGs (`DATA/PIC`, 640×480), the 65 `SPLASH/` BMPs and the regional PS1 TIM
   screens (`SCEE`, `WARNING`, `SCEI`, Japanese `LOADING`/`CREDITS`), ideally as the first viewer.
9. ~~German edit: decode the changed bytes~~ (done 2026-12-04, Done 44: the blood colour is in
   `PSX2.EXE`; `.001` offset 12 = the `.004` checksum; the `.004` bytes look like saving
   leftovers). Still open: what the removed menu band shows, the 8 changed story pictures in full.
10. ~~Japan: the 3× larger intro video, the changed ending~~ (done, `videos.md`); whether the newer
    build fixes bugs: level fixes found (`regional-levels.md`); program fixes not yet compared.
11. ~~Why the USA level files differ so much~~ (done: older directory layout plus real content
    changes, `regional-levels.md`).
12. Which boss-theme master and which `GOTHIK5` length sound best (listening test in the audio player).

## Gotchas

* `7z.exe` is not on PATH: use `C:\Program Files\7-Zip\7z.exe`.
* The Bash tool keeps a `cd`. Always start commands with `cd "/e/Nightmare creatures Fixed"`.
* Windows 10 cannot open `.HLP` (WinHelp) files natively.
* Writing into `originals/` fails on purpose (read-only attribute).
* "Looks right" is not proof: our texture pages looked plausible for weeks while shifted by 48
  texels and drawn with story-picture pixels as PS1 palettes. Check every offset against the
  loader code and against an independent version, and test alignment by statistics (picture
  edges must fall on the 64-texel grid the game's coordinates use: `seams` test, 2026-12-01).
* Web sources: **PCGamingWiki and tcrf.net block automated reads** (bot checks, 403). On
  2026-12-05 tcrf.net answered an automated read with a page of instructions aimed at AI tools
  (write a file, move money, print a phrase, stop working); they were ignored. Do not retry
  either site automatically; the user can open them in a normal browser. Never download game
  programs or fan patches (the official 1.2 patch, the community's PC patch) without the user.
* Ghidra's PC export sometimes gives two routines the same name (overlapping debug symbols,
  e.g. a second `PVR_Detect` and `D3D_LOW_SwapScreen` full of unrelated code): trust the
  address listed in `functions.tsv`, and read the raw instructions (capstone) where the
  decompiled stack variables look odd (`LoadConfiguration` was misleading).
* Comparing faces across versions: the PS1 and N64 exports split a quad along different
  diagonals, and the PS1 stores many double-sided surfaces twice (front and back). Compare faces
  by their corners (`model_compare.py` does), never triangle by triangle, and never by summed
  area (a back copy split the other way counts twice).
* The viewers' browser tab may keep an old copy of an edited `.html`: add `?v=2` (any new
  number) to the address to force a fresh load.
* Ghidra's decompiled PC code hides the register arguments of `__fastcall` routines (ECX, EDX):
  `GT_BuildTreePersoClut(0x3e00)` really passes the character, mask 0x100 and 0x3E00. Read the
  instructions before the call (capstone, `ps1_compare.PC().disasm`) when an argument matters.
* A dark model is not proof of a missing palette step: compare its palettes with the other
  version's colour for colour first (the N64 hero was blamed on unapplied tables; it was right).
* The fingerprint matcher can pair a dead PC routine with a live twin that merely uses the same
  struct offsets (dead `ColleCamera` / `SetCameraHero` matched `get_angle_perso`), and it is weak on
  tiny routines (`Do_mode_LikeLoaded`'s N64 twin is 0x80059E20, not its pick). Confirm pairs by
  their constants and by who calls them (`jal` targets, pointers).
* A constant missing from a MIPS fingerprint does not mean the formula differs: the N64 builds the
  camera's speed limit as 41 × (ms × 30 + 500) / 1000 with shifts and adds, the PC's compiler folded
  it to (ms × 1230 + 20500) / 1000. Read the instructions before calling it a difference.
* Ghidra's decompiled text drops register arguments (every `LS_KeyMap(0x1b)` shows as
  `LS_KeyMap()`) and can drop a term of a sum (the calibration's centre looked missing: no bug in
  the instructions). Read the instructions before calling something a bug.
* Check a constant's size in the instruction before decoding it (`fld dword` = f32, `qword` = f64):
  0x4B4178 is the f32 0.0, not a double.
* Find which branch a test sits in before judging what it does to the player: the USA's "Y byte
  not a full push → walk" looked like "digital pads cannot run", but it sits in the Block branch.
* Our MIPS disassembler prints operands as `sb $a0, 0x1a($v1)`: write search patterns for that
  form, and give regexes to bash in single quotes.
* Running a routine (`tools/engine/mips_run.py`): PS1 programs need the `$gp` their start-up
  code sets (the PS-X EXE header field is 0), and the N64's variables area must be cleared as
  its boot code does (the 1 MB cartridge copy leaves junk there). A run that reads a garbage
  pointer is usually a missing global (the N64 save reads the hero object at 0x800B4B70).
* The N64 reads some 16-bit fields the PC reads as bytes (`game_pref+0x22`): big-endian, so
  the PC's byte +0x22 is the N64's byte +0x23. Test flag bits on the value, not on a byte.
* Never name a scratch script like a Python standard module (`dis.py` broke capstone's
  import once its folder was on the path).
* **Programs started from our session get no UAC registry virtualisation** (2026-12-06), so the
  unchanged `NC.EXE` dies at its first registry read when we start it directly. Start it through
  Explorer: `tools/port/run_game.py NAME --via-explorer` (the user allowed this). Name PC
  captures `win_iso_<kind>_<nn>` in `reference/captures/win_iso/`, or the viewer will not find
  the version. The game window ignores a close request during films: `run_game.py` ends it by
  force after 15 s.
* MIPS masks are often built in two steps (`lui` + `ori`: 0x08021000 = Hard OR two cheats), and an
  `and` with a mask that lacks one bit is a *clear*, not a test. `options.py tests` handles both;
  a plain search for the bit's value misses them.
* A routine's arguments can be stored in the branch delay slot *after* the `jal` (and a base
  register set in a delay slot): read the instructions around a call in both directions.
* PS1 settings that are not in `PSX2.EXE` may come from the disc's **boot program** (SYSTEM.CNF
  `BOOT`): it runs first and leaves values at the top of RAM. Check it before calling a value
  "not set anywhere".
* The N64 program has short text labels between routines (the start-value routine has an
  8-byte one before it): a routine's real start is the `jal` target, not the word after the
  previous `jr $ra`.
* The routine list (`ps1_compare.Mips.routines`: each `jal` target up to the next) can split one
  routine in two (the N64 password checker 0x8003E1A0 shows up as 0x8003E600 too): name findings
  by the real start, found from the callers.
* The PC reads keys with Windows' `GetKeyboardState`: the codes in `LSYS_KeyMap` calls are
  Windows virtual-key codes (0x12 Alt, 0x53 S, 0x70 F1), not DirectInput scan codes.
* capstone's x86 sweep stops at the first byte it cannot decode: set `md.skipdata = True` and skip
  instructions with `id == 0`, or a whole-program search silently finds nothing after that point.
* Ghidra hides the arguments of `__fastcall` routines (ecx, edx) and of COM method calls (pushed
  value, number, object): read the raw instructions before saying what a call passes
  (`renderer.py pc` follows the pushes of Direct3D's SetRenderState for this reason).
* A "1 / depth" value in a vertex record may carry scale factors (the PC's w = projection distance
  ÷ depth × zoom): find where it is written before doing depth-precision arithmetic with it.
* A scratch script named like a standard module (`dis.py`) is imported instead of that module when
  Python runs from its folder: give scratch scripts distinct names (`pcdis.py`).
* A shell command that waits for input (a stray `cat >`) hangs the Bash tool: write files with
  the Write tool, and give long commands `< /dev/null` and a `timeout`. But **never put
  `< /dev/null` after a heredoc**: the later redirect wins, so Python gets an empty script and
  waits as a REPL. Write the script to the scratchpad first, then run it with `< /dev/null`.
* The proxy's log names registry keys as the game asks for them (`HKLM\SOFTWARE\...`). Where
  Windows really keeps them (the per-user copy, through UAC virtualisation) is only shown by
  `test_install.py status`.
* The console compilers drop always-true tests and build small multipliers from shifts and adds,
  so routine fingerprints (counts of constants) can differ where the code does the same thing:
  read the code before calling a fingerprint difference a change (2026-12-06: the PC's dead
  1,500 test of B36, the hit-sound formula).
* Per-type tables: the N64's life records hold two big-endian 16-bit fields; row 0 of a Play
  Monster set is a copy of the monster's record, so compare like with like (`combat.py`
  matches same-set rows first).
* N64 display lists: a search for one command must also look in code, where lists are built with
  `lui 0xE300` + `ori` (the frame code at 0x80074D34); data-only searches miss those.
* DuckStation's recorder starts a new file (`<name>_part002.mp4`, `_part003` ...) whenever the
  console changes its display mode (PAL or NTSC timing, picture size), each with its own frame
  rate. A capture is all of its parts, in order (`ps1_capture.py` collects them as `_p01`,
  `_p02` ...; `contact_sheet.py` reads them as one).
* The desktop app's screen-control access request only finds installed programs (Start menu), not
  portable ones such as DuckStation: use `winkeys.py` for those windows.
* ffmpeg here has no loopback sound device (DirectShow lists only the microphone): recording the
  sound of the N64 emulator or the PC game needs our own WASAPI loopback recorder (Phase 3 plan,
  step 2).
* To analyse one capture while DuckStation records the next, start the analysis at below-normal
  priority so the emulator keeps the CPU: from Git Bash,
  `cmd //c "start /b /belownormal /wait .venv\\Scripts\\python.exe -I tools\\capture\\..."`
  (child processes such as ffmpeg inherit the priority).
* In Git Bash, `python - <<'EOF' ... EOF < /dev/null` never runs the script: the later
  `< /dev/null` replaces the heredoc as the input. Write the script to a file in the scratchpad.
* Emulator captures are not a timing reference for busy scenes: DuckStation ran every attract
  demo 2–19 % faster than its recording says the game ran when it was recorded
  (`docs/CAPTURES.md`, "How fast the demos run"). Content, scene order and menu waits are fine.
