# Phase 2 report (2026-12-06)

> **Phase 2 closed on 2026-12-06**: the user approved the results and the base ("Approve, start
> Phase 3", section 9). Phase 3 started the same day. The rest of this report is unchanged.

Labels as everywhere in `docs/`:
* **CONFIRMED** in code, as data, or by running;
* **HYPOTHESIS**: a reading still to check, in most cases in a running game.

"By running" in this phase always means that one routine of a console program ran on chosen inputs
in our small MIPS interpreter (`tools/engine/mips_run.py`). **The game itself has not been run in
any version.** The reference captures are the first step of Phase 3.

## 1. In short

All three things the brief asks of Phase 2 are done.

* **[FEATURE_MATRIX.md](FEATURE_MATRIX.md).** For all 15 aspects: which version does it best, why,
  the evidence, the confidence, and what is still open.
* **[BUG_LIST.md](BUG_LIST.md).** 38 bugs (B01–B38), each marked yes / no / ? for the six versions,
  plus 11 reports from players matched against the code.
* **[BASE_ENGINE.md](BASE_ENGINE.md).** The recommended base is the Windows program `NC.EXE` 1.0
  from the CD, unmodified, patched through a proxy DLL, with the consoles as donors. This confirms
  the brief's expectation.

Every open check of the plan was settled from the code and the data. What none of them can settle
is how a version *looks, sounds or feels*: every such judgement stays HYPOTHESIS until Phase 3's
captures.

The findings that matter most:
* the PC program is the PS1 game code on Kalisto's own Windows version of the PS1 libraries;
* the players' most common complaint about the PC version ("runs too fast") is a missing frame cap;
* the PC, Europe, Germany and Japan agree in every combat number;
* Japan has the fewest bugs;
* the N64 has the most extras, but thinner models and textures and no videos.

## 2. What the brief asked, and where it stands

| The brief (Phase 2) | Status | Where |
|---|---|---|
| Feature matrix: for every aspect (graphics, models, textures, camera, controls, combat feel, enemy behaviour and AI, level layout and content, difficulty, music, sound, cutscenes, UI, bugs, extras), which version does it best and why, with evidence | **Done**: all 15 aspects, each with "best so far", the evidence, its confidence and what is still open. The open items need a running game | [FEATURE_MATRIX.md](FEATURE_MATRIX.md) |
| Bug list: every bug and glitch in each version, and whether other versions avoid it | **Done as far as code and data go**: 38 bugs with a mark per version. Also listed: limits to review, defects of our copies, problems on modern systems, and players' reports R01–R11. The N64 column keeps the most "?" marks, because only parts of its code were read | [BUG_LIST.md](BUG_LIST.md) |
| Recommend the base engine (one of the original engines), with justification; you approve before anything goes on | **Done, awaiting your approval**: the PC program 1.0 from the CD | [BASE_ENGINE.md](BASE_ENGINE.md) |
| Stop and report | this report | |

## 3. Which version does what best

The short form of the matrix. "Best so far" is the best the evidence supports today. The final
choices are made one by one in Phase 4, against reference captures.

| Aspect | Best so far | Confidence |
|---|---|---|
| Graphics | **PC** (Direct3D): the PS1's art, drawn perspective-correct, filtered and with real depth values. It loses the PS1's subtract blending (B35) | renderer CONFIRMED in code; the look HYPOTHESIS |
| Models | **PC = PS1 Europe = Japan**: the complete set. The N64 has about 10 % fewer faces | CONFIRMED |
| Textures | **PC = PS1 Europe = Japan**: full size, uncensored. The N64 halves the character pages | CONFIRMED |
| Camera | the same camera in all six. Best is the PC code with a 30 fps cap and its speed limit fixed, plus the N64's full fight draw distance as an option | CONFIRMED in code; feel HYPOTHESIS |
| Controls | **the PC's** remapping, plus one of: the PS1's analog stick code (in the PC program, unused) or the N64's proportional turning; vibration from Japan and the N64 | CONFIRMED in code; feel HYPOTHESIS |
| Combat feel | **PC = Europe** (the same numbers as Germany and Japan) with B36–B38 fixed. Japan's upgrade rewards as an option | CONFIRMED; feel HYPOTHESIS |
| Enemy behaviour and AI | **PC = Europe = Japan** (on Hard) | CONFIRMED for the PS1 and the PC; N64 open |
| Level layout and content | **Japan's data** with its fixes; the USA and N64 edits as options | CONFIRMED as data; the value of each edit HYPOTHESIS |
| Difficulty | **Japan**, plus the N64's Adrenaline and View Combos switches | CONFIRMED in code |
| Music | **PS1 CD audio**, mixed: Europe's full `GOTHIK5`, the USA's stingers, the N64's `BONUS` | CONFIRMED (measured); taste by ear |
| Sound | **PC** with B20 fixed (16-bit PCM, no ADPCM loss) | formats CONFIRMED; the audible gain HYPOTHESIS |
| Cutscenes | **the PS1's pictures**: 24-bit colour, where the PC's codec keeps 5 bits per colour and shows colour blocks. For the sound, no winner by measurement | CONFIRMED as data |
| UI | **the PC's menus**, with the console extras added | CONFIRMED |
| Bugs | **Japan** has the fewest (3); the USA (21) and the PC (20) have the most | CONFIRMED for the code read |
| Extras | **N64** (the most), **Japan** (vibration) | CONFIRMED |

## 4. Bugs

| | PC | USA | EUR | GER | JPN | N64 |
|---|---:|---:|---:|---:|---:|---:|
| Bugs marked **yes** | 20 | 21 | 11 | 11 | 3 | 9 |

The N64's count is low because most of its code has not been read, not because it is cleaner.

* **In all six**:
  - B03: the GAT gun does nothing;
  - B36: the hit counter never forgets a hit;
  - B37: one combo step of each hero hits nothing.
* **The main line, fixed by Japan**:
  - B04: an item can be used at a count of 0;
  - B05: map lines are joined across groups;
  - B38: the Cut Body cheat refuses the final Boss's only cuttable part (fixed by the N64 too);
  - B21, B22: sectors and an area that Japan's levels close or rebuild.
* **The PC only** (as far as the other versions were checked: B02 is still open on the consoles,
  and the N64 is unchecked for B01 and B26):
  - B01: the clock runs 4 % fast;
  - B02: Play Blur does nothing;
  - B07: a debug key;
  - B20: three silent sounds;
  - **B26: no frame cap**, the cause of the players' "runs too fast";
  - B27: the d-pad is never read;
  - B28: a crash changes the resolution;
  - B29: no pause on a game pad;
  - B30: wrong key names.

  B06 (skipping the logo skips the intro) may affect the USA too; B35 (two blend modes drawn wrong)
  affects the PC and the N64.
* **The USA only**: B08 and B09–B19, the fixes its older code lacks, and B34.
* **Passwords**:
  - B32: showing a password costs lives above 31 (USA, Europe, Germany, N64);
  - B33: one valid password is refused (Europe, Germany, N64).
* **The N64 only**:
  - B23: missing sector data;
  - B25: View Combos does not stay off;
  - B31: the save does not check that it worked.
* **Players' reports** (section 7 of the list), collected from public guides and speedrun forums:
  - explained by the code: R01 (too fast: B26), R04 (the resolution list), R05 (saves need
    administrator rights), R06 (Xbox pad: the triggers share one axis, and B27), R07 (no music
    without the CD);
  - R02 and R03 concern the 1.2 patch, which we do not have;
  - R08–R11 are not traced yet.

## 5. The base engine

Details: [BASE_ENGINE.md](BASE_ENGINE.md).

* **Recommended**: `NC.EXE` version 1.0 as it is on the game CD (`win_iso`; SHA-256 `15101c87…`).
  - The PC program is the PS1 main-line game code. Every routine compared has a PS1 twin with the
    same logic and numbers.
  - It runs on Kalisto's Windows version of the PS1 libraries, with Direct3D, DirectInput and
    DirectSound.
  - It has PS1 Europe's data and the developers' debug names.
* **Not the alternatives**:
  - not the 1.2 patch: not in our copies, and reported to move choppily;
  - not a PS1 or N64 program: running them means an emulator, or a recompilation onto a new
    runtime. They stay donors, and everything they do better is data or a small code change.
* **How it will be patched**:
  - **First choice**: our own `WINMM.dll` in the game folder patches the program in memory, so
    `NC.EXE` stays byte for byte your copy. It works because:
    - the game imports `WINMM`, and on this PC Windows does not protect that DLL;
    - the program always loads at one address;
    - its import table is writable.
  - **Fallback**: a patched copy with an added section.
  - **Graphics**: dgVoodoo2.
  - **Linux**: Wine or Proton, named honestly as a compatibility layer.
* **Risks** to settle in Phase 3: whether 1.0 starts on Windows 10/11 at all, the DirectX version
  probe, the movie player's second thread, 16-bit display modes, the subtract blend, higher frame
  rates, and co-op (all HYPOTHESIS).

## 6. What each check found

| Check | Main findings | Where |
|---|---|---|
| Menus and options | <ul><li>One menu-table layout in all six programs.</li><li>Europe, Germany and the USA start on **Hard**, the others on Easy.</li><li>The N64's "Adrenaline" option can switch the health drain off.</li><li>The combo hints and the first-level pickup help per version.</li><li>Japan's and the N64's options decoded from code.</li></ul> | [menus.md](engine/menus.md), [options.md](engine/options.md) |
| Cutscenes | <ul><li>The PS1's pictures are best: 24-bit colour against the PC's 5 bits, and the PC adds colour blocks and less saturation.</li><li>The PC's intro is graded brighter.</li><li>Japan's long intro holds the Western film re-encoded brighter.</li><li>The N64 has no videos: its intro is a scene in level 22.</li></ul> | [videos.md](formats/videos.md) |
| Players' reports | <ul><li>"Runs too fast": the PS1 waits for two screen refreshes per frame, while the PC's wait is empty and 17 routines step once per frame.</li><li>The PC's settings, saves, CD check and display-mode list.</li></ul> | [BUG_LIST.md](BUG_LIST.md) 7, [pc-system.md](engine/pc-system.md), [timing.md](engine/timing.md) |
| Models | <ul><li>Every N64 mesh paired with PS1 Japan's: 4,036 of 4,423 have identical positions.</li><li>The N64 has 10 % fewer faces (105,938 → 95,489), nine tenths of them back sides.</li><li>A few edits per creature.</li></ul> | [n64-models.md](formats/n64-models.md) |
| Hero palettes | <ul><li>The character palette tables are the **frozen look** of the freeze potion.</li><li>The N64 hero's dark colours are right.</li></ul> | [n64-models.md](formats/n64-models.md) |
| Camera | <ul><li>The same follow camera and numbers in all six; no player control in any.</li><li>The PC and the N64 tie its speed limit to the frame rate.</li></ul> | [camera.md](engine/camera.md) |
| Controls | <ul><li>All six run on the PS1's 16 button bits.</li><li>The PC always reports a digital pad, so its stick is four on/off directions, and the PS1's analog code sits unused in the PC program.</li><li>The N64 puts a translator in front of the PS1 code.</li></ul> | [controls.md](engine/controls.md) |
| Saves and passwords | <ul><li>One 384-byte save record in every version.</li><li>One password format, CONFIRMED by running each program's own encoder and checker on all 10,560 game states.</li><li>The N64 Controller Pak save decoded.</li></ul> | [saves.md](formats/saves.md) |
| Renderers | <ul><li>Direct3D is always perspective-correct and filtered where the card allows.</li><li>A depth buffer is used only when a registry switch asks for it, and the setup program turns that switch off for every Direct3D card.</li><li>Distant parts fade to black.</li><li>The N64 draws 512 × 240 with a depth buffer and hardware fog, and has no add or subtract mode at all.</li></ul> | [renderer.md](engine/renderer.md) |
| Combat | <ul><li>Every number is the same on the PC, Europe, Germany and Japan in all 59 level sets.</li><li>The USA has its own, older tuning.</li><li>Japan's Easy halves the enemies' block chance and the hero's damage taken.</li><li>The N64 makes some creatures immune to some items.</li></ul> | [combat.md](engine/combat.md) |
| Base | <ul><li>The PC program's layout and patch room.</li><li>The movie player's loader thread.</li><li>The DirectX probe.</li><li>The DLL route.</li></ul> | [BASE_ENGINE.md](BASE_ENGINE.md), [pc-system.md](engine/pc-system.md) |

Unused content grew from 14 to 20 leads ([UNUSED_CONTENT.md](UNUSED_CONTENT.md)):
* L15: menu screens no menu leads to;
* L16: an older camera and a top-down camera;
* L17: input leftovers;
* L18: a start-value routine nobody calls;
* L19: a PC screenshot key and debug settings;
* L20: combat leftovers.

## 7. Earlier statements that Phase 2 corrected

Corrected in every document that made them:

* **Glide** is compiled into the PC program but never called. The Phase 1 report listed it among
  the renderers chosen at run time.
* The N64 hero is **not** too dark because of unapplied palette tables: the tables are the frozen
  look.
* N64 **level 22 is used**: it holds the intro scene.
* Japan's intro film is the Western one **re-encoded brighter**, not re-cut.
* The settings bit `game_pref+4` 0x8000 is **not dormant**: it is the consoles' password start.
* The PC's `HAL` registry entry is a folder (`EnableHAL`, `ZBuffer`, `Animations`), not a value.
* The PC **never** shows the Easy pickup help.
* On the PS1, Select opens the **map**, not the item board.
* Japan's start values are Vibrations On and View Combos Off; the earlier guess had them otherwise.

## 8. Not done, and open

1. **Reference captures** (moved from Phase 1 to the start of Phase 3): every "how it looks, sounds
   or feels" HYPOTHESIS waits for them, and so do the effects of most bugs.
2. **The N64 program** is read only in parts (controls, saves, renderer, options, combat): its "?"
   bug marks and its AI code are open.
3. **Players' reports R08–R11** are not traced.
4. **The official 1.2 patch** is not in our copies. It is worth comparing only if you have it
   ([BASE_ENGINE.md](BASE_ENGINE.md) section 4).
5. **Emulator checks**:
   - B25: N64 View Combos;
   - B31: the N64 save with a full Pak;
   - B02: Play Blur on the consoles;
   - the N64's level 22 scenes.
6. **Phase 3 platform questions**:
   - what Windows, Wine and dgVoodoo2 report as video memory and display modes;
   - whether our DLL loads from the game folder;
   - the DirectX probe;
   - the movie player's thread.

## 9. What you are asked to approve

1. **The Phase 2 results**: the feature matrix and the bug list as they stand. Both keep growing in
   later phases.
2. **The base**: `NC.EXE` 1.0 from the CD, unmodified, with the patching approach of
   [BASE_ENGINE.md](BASE_ENGINE.md) section 6 (our own `WINMM.dll` first, a patched copy as the
   fallback, dgVoodoo2, Wine or Proton).

Then Phase 3 can start. Its proposed first steps:
1. the reference captures of every version;
2. the unpatched 1.0 on a copy, under dgVoodoo2 and under Windows' own DirectDraw;
3. our DLL with the first fixes: no CD needed, music from files, settings and saves per user, the
   frame cap.

Optional before or during Phase 3, if you want them:
* compare the 1.2 patch from your own copy;
* read more of the N64 program.

Neither changes the base.

## 10. Numbers

* Phase 2 ran 2026-12-04 to 2026-12-06: 14 commits before this report (the start of the phase
  and 13 steps).
* New documents:
  - the three deliverables (`FEATURE_MATRIX.md`, `BUG_LIST.md`, `BASE_ENGINE.md`);
  - 7 engine documents (menus, options, PC system, camera, controls, renderer, combat);
  - 1 format document (saves).

  There are now 18 format documents and 14 engine documents.
* New tools:
  - 6 engine tools (`menus`, `mips_run`, `passwords`, `options`, `renderer`, `combat`);
  - 2 format tools (`video_quality`, `model_compare`);
  - 1 inventory tool (`peinfo`);
  - 6 viewers (video quality, model comparison, camera timing, controls, saves, combat).

  There are now 22 format tools, 9 engine tools, 8 inventory tools, 5 Ghidra scripts and 14
  viewers.
* Bugs: 38 (24 in the first list, 14 found since), and 11 players' reports.
* Unused content: 20 leads (6 new).
* Originals verified unchanged on 2026-12-06 (589 files, 0 problems).
* Game data, previews and exports stay in `work/` (not in git).
