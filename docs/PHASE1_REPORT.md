# Phase 1 report (2026-12-04)

> **Phase 1 closed on 2026-12-04** by the user's choice ("Start Phase 2", section 9, first
> option). The reference captures (section 8, item 1) were **not** made in Phase 1: they move to
> the start of Phase 3, when the base runs anyway. The other open items of section 8 stay open as
> listed. Nothing has been checked in a running game yet. The rest of this report is unchanged
> from the draft written while the user was away.

Labels as everywhere in `docs/`: **CONFIRMED** = verified in the code and the data;
**HYPOTHESIS** = a reading still to check (in most cases: in a running game).

## 1. In short

Every version of the game is open: the Windows version (`win_iso`),
the four PlayStation discs (USA, Europe, Germany, Japan) and the Nintendo 64 cartridge. Their
textures, models, skeletons and animations, level maps, objects and triggers, sounds, music and
videos are decoded, documented and viewable in our own viewers. The Windows program still carries
the developers' debug symbols, so the engine's own routine names are known. The four PS1
programs were compared routine by routine. The hunt for unused content found 14 leads, most
CONFIRMED in the code and the data. The main gap is the brief's reference footage: emulators are
installed, but no version has been run and captured yet. A smaller one: models and levels are
exported as JSON for our viewers, not as glTF or OBJ.

## 2. What the brief asked, and where it stands

| The brief (Phase 1) | Status | Where |
|---|---|---|
| Extractors and converters for **each version** into open formats | **Done** for the PC, the four PS1 discs and the N64: textures and pictures → PNG; sounds → WAV; N64 music → XM, WAV, OGG; videos → MP4 / PNG frames + WAV; levels, models, skeletons, animations, maps, objects, triggers → JSON | `tools/formats/` (20 tools), `docs/TOOLS.md` |
| (models as glTF or OBJ, levels likewise) | **Not done**: models and levels are JSON that our viewers draw. A glTF export (for Blender and other tools) is a small addition if you want it | section 8 |
| Windows first, then PS1 and N64, reusing what was learned | **Done** in that order: the PC's names taught the formats, the PS1 shares them, the N64 reworks them | `docs/NOTES.md` |
| Reverse engineer the executables (Ghidra or similar) | **PC: done** (Ghidra, 3,063 routines named from the debug symbols). **PS1: done** (all four programs exported and compared routine by routine). **N64: in parts** (loader, tables, the floor and wall code; no full export) | `docs/engine/`, `tools/ghidra/`, `tools/engine/` |
| Document file formats and engine internals | **Done**: 17 format documents, 7 engine documents | `docs/formats/`, `docs/engine/` |
| Verify with viewers | **Done**: textures, models, animations (skeletons), maps (top-down), levels (3D), sounds, music, videos; every version | `tools/viewers/` (start: launch config "viewers") |
| Reference footage and screenshots of each version running (emulators) | **Not started.** DuckStation, ares and dgVoodoo2 are installed and the BIOS images are here, but nothing has been run | section 8 |
| Unused-content hunt, logged with confidence and previews | **Done as far as code and data go**: 14 leads (L1–L14). Previews are our viewers (local only: game data stays out of git). Nothing seen in a running game yet | `docs/UNUSED_CONTENT.md` |
| Compare versions for content present in one, missing in another | **Done** for levels, textures, models, objects, sounds, music, videos and program code | `docs/engine/versions.md`, `docs/formats/regional-levels.md`, section 6 |

## 3. What is decoded, version by version

| | PC (Windows) | PS1 USA | PS1 Europe | PS1 Germany | PS1 Japan | N64 |
|---|---|---|---|---|---|---|
| Texture pages and palettes | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ (pages cut into 64 × 64 tiles) |
| Meshes (models), flat and textured faces | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Skeletons, animations, animation events | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Level maps: sectors, floors, ceilings, walls | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ floors; walls mostly (two details open) |
| Objects, object animations, triggers | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Sound banks and samples | ✔ (WAV files) | ✔ | ✔ | ✔ | ✔ | ✔ (one global bank) |
| Music | CD audio tracks | CD audio | CD audio | CD audio | CD audio | ✔ tracker songs → XM / OGG |
| Videos | ✔ own codec (CRH) fully decoded | ✔ (STR) | ✔ | ✔ | ✔ (longer intro) | none found (not looked for specifically) |
| Program | ✔ named (debug symbols) | ✔ compared | ✔ compared (reference) | ✔ compared | ✔ compared | in parts |

Formats: [formats/level-files.md](formats/level-files.md), [level-data.md](formats/level-data.md),
[map-sectors.md](formats/map-sectors.md), [animation.md](formats/animation.md),
[events.md](formats/events.md), [effects.md](formats/effects.md),
[sound-banks.md](formats/sound-banks.md), [videos.md](formats/videos.md),
[regional-levels.md](formats/regional-levels.md), [rs-compression.md](formats/rs-compression.md),
[cd-image.md](formats/cd-image.md), [installshield5-cab.md](formats/installshield5-cab.md), and for the
N64 [n64.md](formats/n64.md), [n64-textures.md](formats/n64-textures.md),
[n64-models.md](formats/n64-models.md), [n64-animations.md](formats/n64-animations.md),
[n64-sound.md](formats/n64-sound.md).

## 4. What is known about the engine

* **The engine**: the game code is the same on every platform. On the PC it sits on Kalisto's
  LibSys 2 library (files, memory, sound, timers, input), is built with MSVC and draws with
  DirectX 5 (DirectDraw / Direct3D), Glide or PowerVR SGL, chosen at run time; it imitates the
  PS1's sound chip and screen timing ([engine/first-look.md](engine/first-look.md),
  [engine/architecture.md](engine/architecture.md)).
* **The game clock** counts screen refreshes: 1,200 time units a second on every console; the PC
  imitates it from the Windows tick counter and runs **4 % fast** (CONFIRMED in code; whether it
  shows: HYPOTHESIS) ([engine/timing.md](engine/timing.md)).
* **Cheats**: 11 codes, a cheat menu with ten entries, all effects traced; "Play Blur" does nothing
  on the PC ([engine/cheats.md](engine/cheats.md)).
* **Items**: the 16 item slots, how each works, what the start stocks are
  ([engine/items.md](engine/items.md)).
* **Game flags**: every bit of the two global flag words, including bits the code reads but nothing
  sets ([engine/game-flags.md](engine/game-flags.md)).
* **Versions**: how the programs differ ([engine/versions.md](engine/versions.md), section 6).

## 5. Unused and cut content (details: [UNUSED_CONTENT.md](UNUSED_CONTENT.md))

| Lead | What | Status |
|---|---|---|
| L1 | MAP20: a hidden menu test room, reachable with a cheat; MAP21 = the menu backdrop | CONFIRMED (mechanism); not seen running |
| L2 | Texture art no polygon uses: 5,053 squares on 155 pages, unused in every version | CONFIRMED on the data (blind spots listed) |
| L3 | The cheat system and its hidden entries | CONFIRMED in code |
| L4 | The hero owns 32 meshes, more than one body needs | to examine |
| L5 | Cut creatures (Ratbos, Victor, Sphinx, Wasp, Janime, N64 "Dyno"): only names are left; the older name "Shirley" for the second hero | CONFIRMED |
| L6 | Footsteps by floor type (9 sounds never heard), 48 PC sound files never loaded, three PC sounds silent by a file-name bug, different boss voices | CONFIRMED |
| L7 | Japan's 3-minute illustrated prologue; an unused movie-subtitle feature in the PC program | CONFIRMED |
| L8 | Objects only the USA levels have (a prop line in MAP3, item placements) | CONFIRMED on the data |
| L9 | N64-only content: level 22, a 1-minute music piece, new sounds, pages, meshes and objects | CONFIRMED in the ROM; level 22 unused: HYPOTHESIS |
| L10 | Animation events handled but never used, and events nothing reads | CONFIRMED |
| L11 | Trap scripts no level uses, objects nothing sets off (a MAP7 camera tour), upper-floor step triggers | CONFIRMED |
| L12 | Item 1 (ATR, a ground mine) that nobody can get | CONFIRMED |
| L13 | Item 8 (GAT, a gun) that never fires | CONFIRMED |
| L14 | Game flags nothing switches on: a per-level starting kit, a second demo mode, a "no health drain" switch, a frozen clock and more | CONFIRMED in code; what they look like: HYPOTHESIS |

## 6. How the versions differ (input for Phase 2)

* **One code line, one odd branch.** PC, PS1 Europe, Germany and Japan, and the N64 agree wherever
  compared. The PS1 **USA** program is an older snapshot of the code (HYPOTHESIS, strongly
  supported): it lacks dozens of fixes the others share. **Japan** is the newest branch: every
  European fix plus a newer Sony library, controller vibration, a "View Combos" option, retuned
  Easy / Hard rules, weapon-upgrade rewards and two fixes the PC lacks. **Germany** is Europe with
  black blood (the blood's light colour cut to its green part), no band behind the menu text and
  a different build of two sound-library routines (CONFIRMED in code, 2026-12-04).
* **Levels**: PC = Europe; Japan = Europe plus fixes (invisible walls on 14 sectors, a rebuilt
  MAP2 area); USA = a different, probably earlier edit; N64 = the Japanese data plus edits and an
  extra level.
* **Sound and music**: PC and PS1 boss voices are different takes; the N64 has its own tracker
  versions of the music, with one extra piece.
* **Video**: the same footage everywhere, except Japan's longer intro; the PC's game-over clip lacks
  the PS1's white flash.
* **Timing and screen**: Europe and Germany run at 50 Hz with 256 lines and a 24-unit clock step;
  the others at 60 Hz; the PC's clock runs 4 % fast.

## 7. Bugs found so far (input for `BUG_LIST.md` in Phase 2)

| Bug | Versions | Status |
|---|---|---|
| Three sounds are silent (crates, a pulley, barrels): the banks name files that are stored under other names | PC | CONFIRMED on the data |
| The game clock runs 4 % fast | PC | CONFIRMED in code; visible effect HYPOTHESIS |
| "Play Blur" cheat does nothing (its effect routine is empty) | PC | CONFIRMED in code |
| The GAT item can be picked up and used but does nothing | all six | CONFIRMED in code and data |
| An item used with a count of 0 is still counted down; map-screen line pieces joined across groups | PC, Europe, USA (Japan fixed both) | CONFIRMED in code; visible effect HYPOTHESIS |
| A combo flag read before it is set on one path | USA | CONFIRMED in code |
| Crowley's animation sets off an object ID that two of his levels don't have; one object names a script that does not exist | all | CONFIRMED on the data (harmless: nothing happens) |
| In 7 levels the file ends where the last sector's floor and ceiling data should begin | N64 | CONFIRMED on the data; HYPOTHESIS: an off-by-one in the converter; visible effect open |
| Skipping the PC logo video also skips the intro | PC | CONFIRMED in code; whether it is meant: open |

## 8. Not done, and open

1. **Reference captures** (brief, Phase 1): nothing captured yet. Needed: run the PC version
   (dgVoodoo2), the four PS1 discs (DuckStation, BIOS images present) and the N64 (ares), and save
   screenshots and footage to `reference/captures/` (not in git). This is also the first chance
   to check the many "what it looks like" HYPOTHESIS items, among them: Japan's option defaults and
   vibration, Easy / Hard, the USA lighting and reach values, the PS1 button names, Play Blur on
   PS1, the MAP20 room, the silent PC sounds, the floor footsteps, the German blood and menu, level
   22 on the N64, and the dormant game flags.
2. **glTF / OBJ export** of models and levels (optional; JSON is what our viewers use).
3. **N64**: two details of the wall textures (mask bit 31, the stream's second byte); no full
   program export.
4. Smaller leads: the hero's extra meshes (L4); what the removed German menu band shows; the
   game-flag map for the PS1 and N64 programs (only spot checks); whether the PS1 menus are
   translated anywhere (the programs hold English text only).

## 9. Proposed next step

Two choices for you:

* **Close Phase 1 now** and start Phase 2 (feature matrix, bug list, base recommendation), doing
  the reference captures at the start of Phase 3, when the base runs anyway; or
* **Do the reference captures first** (item 1 above), then close Phase 1.

Either way the evidence so far points to the expected base, the Windows x86 program (it has the
debug names and the European code line, and every console difference found so far can be carried
over as data or a patch), but that is Phase 2's question and is not decided here.

## 10. Numbers

* 17 format documents, 7 engine documents, `UNUSED_CONTENT.md` with 14 leads, `NOTES.md` with 44
  numbered steps.
* Tools: 20 format tools, 8 viewers, 3 engine tools, 5 Ghidra scripts, 7 inventory tools.
* Originals verified unchanged on 2026-12-04 (589 files, 0 problems).
* Game data, previews and exports stay in `work/` (not in git).
