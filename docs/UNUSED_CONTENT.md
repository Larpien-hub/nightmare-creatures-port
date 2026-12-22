# Unused-content hunt (Phase 1)

Status labels: **CONFIRMED** = verified (code read and checked on the data); **HYPOTHESIS** =
a lead that still has to be checked. Nothing here has been restored; that is Phase 5.
Each lead says what was found, how, and what is still to check.

## How we look

* **Levels**: which of the 22 level slots (`MAP0`–`MAP21`) the game can load. The level table
  in `NC.EXE` (0x004B61BC, 20 entries of 12 bytes: map number, music track, the "Play Monster"
  character type, name, plus a hidden 21st entry for MAP20) is read by `get_level_by_map`; the
  menus' level selects step through the 20 entries only.
* **Textures**: `tools/formats/lev_color.py` paints every texture area a decoded polygon uses:
  mesh faces, the map sectors' floors, ceilings and walls, the "broken wall" textures the game
  swaps in (`mes_break_walls`), and **every frame of the texture animations** (explosion,
  flames, smoke, splashes, item pictures: `docs/formats/effects.md`). Grey = nothing decoded
  uses it. **Unused art** = 16 × 16 squares that no polygon touches and that hold art (at least
  3 colour numbers, under 90 % colour 0), joined into regions; the texture viewer
  (`tools/viewers/textures.html`) outlines them in orange (effect frames in cyan).
* **Leftover or unused?** A level often carries a page whose art it only partly needs (e.g. a
  creature's page for that creature's flames only). So every unused-art square is also looked
  up in **all** level sets: if a square with the same pixels is used anywhere, it is a leftover
  copy, shown in the game elsewhere (`lev_color.py --candidates`, column
  "same_pixels_used_elsewhere"). A square with **no identical copy used anywhere** (column
  "no_identical_copy_used") is shown by no decoded polygon of any level: a page is the same in
  every level that carries it (CONFIRMED: every page name shared by several of the 59 PC sets
  has a single version, except MAP9's `A_10_1`). Corrected 2026-12-01: this used to say that
  each level's pages were converted to 16 colours separately (the hound's pixels "only 25–50 %
  equal" between levels), so that no match proved nothing; that came from misread texture
  archives (`docs/formats/level-files.md`).
* **Code**: the developers' own function names in `NC.EXE` (`docs/engine/architecture.md`).
* **Sounds**: `tools/formats/lev_sound.py report` (`docs/formats/sound-banks.md`). The game plays
  a sound only through the level's role table or an animation event (every play call checked),
  so for each bank it lists what is loaded but never played, which PC WAV files no bank names
  (never loaded), and which bank names have no PC file. The viewer `tools/viewers/sounds.html`
  plays every sound, PC and PS1 side by side.

**Blind spots of the texture search** (a grey area can still be used):
1. Anything drawn **without level polygons** (interface, fonts, sprites from other files).
2. Any **other run-time texture change** not found yet (`effects.md` says how the animations
   were searched for). The item "texture scroll" (`set_anm_obj_tex`) is settled: an 8-frame
   flip-book on `INGAME00` for the dropped item, object 348, painted since 2026-12-02.

(Until 2026-12-01 two more blind spots were listed. The effect frames are now painted. The "12 %
of mesh faces with wrapped texture coordinates" were a bug in our walker, now fixed
(`level-data.md`); the same check proved that no model is missing from the walk.)

## Leads

### L1. MAP20 is a hidden developers' gallery (CONFIRMED by running, 2026-12-13); MAP21 is the menu backdrop (CONFIRMED)

**Seen in the running PC game (2026-12-13, runs "map20 2"/"map20 3", "gallery 1"–"gallery 3"):**
with the nameless cheat's flag on (`game_pref+4` 0x4000), a new game loads MAP20 (music track
10). The "lit wall alcoves" are **framed portraits of faces**, hung along panelled walls. Walking
up to the first one opens, with the menus' flying-letters effect, **that person's own credits
page**: name and nickname, job (a level designer), a joke line and personal special thanks. So
the room is a hidden **portrait gallery of the development team**, not a menu test room (the
"test room" reading below was a HYPOTHESIS from the code and is **wrong**). The names are kept
as separate strings in `NC.EXE` (for example " Mickael Labat"); how the page numbers 0–24 lead to
credits pages instead of the ordinary screens of the same numbers: open. His nickname,
"Boulon", is the `BOULON` cheat code: HYPOTHESIS, the cheat codes are the team's nicknames.
Pause, Quit Level returns to the title as usual. **The port makes it reachable**: Port Options
page 3, "Gallery : Off / Next New Game" (one new game; [PROXY.md](PROXY.md)).

**Where the 25 pages come from (CONFIRMED in code and data, 2026-12-13):** not from `NC.EXE` but
from the level itself. MAP20's header file (`.003` Ignatius, `.007` Nadia; copied to `game_data`)
holds 25 page pointers at offset 0x63C4 (game address 0x8F0904). `load_ffcd_file` relocates them
into the level file (`.004` / `.008`) and subtracts 1 from every character of every page text:
the texts are stored with each byte +1, which is why plain-text searches missed them. On map 20,
`build_menu_prim` (0x43688E) takes menu *i* from this table instead of the menu table, so alcove
*i* shows page *i*; the page closes after 12 seconds (`DAT_0093354c` timer). Each page is an
ordinary menu record (10 entries of 28 bytes). `tools/engine/gallery.py` lists them from the
user's own files; Ignatius's and Nadia's copies are identical.

The pages, one per alcove (name and job as written; each page then has a personal note,
greetings or thanks, not copied here):

| Page | Person (job) | Page | Person (job) |
|---|---|---|---|
| 0 | Alain "Gu" Guyet (coach programmer) | 13 | Olivier "ZoZ" Bailly-Maitre (FMV post-production) |
| 1 | Sebastien Morin (coach programmer) | 14 | Patrick Vauchez (additional level design) |
| 2 | Cyrille Fontaine (game manager, original concept) | 15 | Philippe "Chico" Courdille (additional graphics) |
| 3 | Eric Thommerot (programmer) | 16 | Vincent "Vinz" Beaufrere (loading screens) |
| 4 | Mickael "Boulon" Labat (level designer) | 17 | Julien Duband (loading screens) |
| 5 | Michel Coulie (level designer) | 18 | Virginie Alteyrac (intro FMV) |
| 6 | Anthony "Tony" Desmazeau (level designer) | 19 | Benoit Milhorat (animation designer) |
| 7 | Pascal Barret (art coach) | 20 | Jean-Philippe "Pons" Savariault (additional animation) |
| 8 | Thierry Ardiller (level designer) | 21 | Jerome d'Aviau de Piolan (intro FMV) |
| 9 | Nicolas Gaume (producer) | 22 | Nicolas "Conex" Coquard (additional help) |
| 10 | Frederic "Moby" Motte (music and SFX) | 23 | Nicolas Sanchez (additional SFX) |
| 11 | Yi Moua Chong Yong (animation designer) | 24 | Hugues "Bolek" Giboire (end FMV) |
| 12 | Laurent "Beetroot" Beauvalet (original concept) | | |

* **Two pages hint at cheat codes** in pad symbols (font characters 0x84–0x87 = L1, R1, L2, R2):
  page 0 "Try L1 R1 L2 R2 And SELECT" = the PS1 code for **Cut Body**, page 1 "Try L1 L2 L2 L1 L2
  L2 L1 And SELECT" = **Play Blur** (both CONFIRMED against the PS1 code table,
  [engine/cheats.md](engine/cheats.md)). On the PC the codes are typed words and the same glyphs
  draw PC key pictures, so the hints are PS1 leftovers there.
* **The PC cheat codes are the team's nicknames** (now CONFIRMED by the pages): `GU` (Guyet, and
  his page hints his own cheat), `BOULON` (Labat), `CHICO` (Courdille), `MOBY` (Motte); `ALAIN
  GUYET`, the full name, unlocks everything.
* **The nameless cheat has a name**: cheat-menu entry 6 shows a row of dots until its code is
  typed; then `perso_water_plouf` (0x4384C0) decodes a hidden XOR-1 string into it: **"Team
  Greetings"** (CONFIRMED in code). The cheat that opens the gallery was always called that.
* The first portrait reached in run "map20 3" was alcove 4 (Labat), not alcove 0.

**The pages in the other versions (CONFIRMED as data, 2026-12-13; compared as decoded text):**
* **PS1 Europe, Germany, USA**: the same 25 pages, word for word, in their MAP20 `.004`.
* **PS1 Japan**: the same, plus one line on page 11 (Yi Moua Chong Yong's): a personal note added
  for that release.
* **N64**: **31 pages**, one small file each (`work/n64_usa/files/2161`–`2191`, +1 encoded like
  the others): the 25, with Japan's added line, then **six pages for the N64 team**: David
  "Major X" Gallardo (N64 programmer), Alain "Gu" Guyet (N64 coach programmer), Sebastien
  Mathivet (N64 product and game manager), Frederic "Moby" Motte (N64 music and SFX), Lionel
  Gischler and Frederic Lavignasse (N64 graphics). Six more portraits fit the N64's larger hidden
  room (39 sectors more than the PS1's, [formats/n64.md](formats/n64.md)); HYPOTHESIS until
  seen in an emulator. Its two cheat hints keep the same sequences with glyph numbers one higher
  (0x85–0x88; the N64 font) and still say "SELECT", a button the N64 lacks.
* So the N64 is the most complete gallery. Bringing its six pages to the PC would need six more
  alcoves in MAP20's floor data: not planned (Phase 5 HYPOTHESIS, low value).

Earlier reading, kept for the record:

* **Found**: MAP20 and MAP21 are complete level sets on the PC and PS1 discs (MAP20: two
  sets, MAP21: one) with sectors, start points, lookup grids and texture pages, but no entry
  among the 20 levels the game steps through.
* **How the PC game picks a map** (CONFIRMED from the machine code of `NC.EXE`): the variable
  that holds the map to load (0x008F09BC) is written in exactly three places:
  1. a game: `PSX_main` → `load_all_ingame` → `load_level` with
     `map = level table[level].map` (0x0044507D);
  2. the self-running demo: `set_self_running` looks the map up in the same table;
  3. the main menu: `set_main_menu` → `set_menu_map(21)` (`mov ecx, 0x15` at 0x004272C4).
* **So MAP21 is used**: it is the 3D scene behind the main menu (36 sectors, a small T-shaped
  area with a stair-like corridor). Not unused content.
* **Correction (2026-12-01): MAP20 IS reachable.** My first conclusion ("loaded by no code
  path") only followed the 20 table entries the menus step through. The level table has a
  **hidden 21st entry** (0x004B62AC: map 20, no name, no monster version), and `PSX_main`
  sets `level = 20` when a game starts while the **nameless cheat** (cheat-menu entry 6, typed
  code `LOVDIK`, flag `game_pref+4` 0x4000) is on; it keeps the chosen level in `chtlevel` and
  sends the player there when MAP20 ends with result 7 (`docs/engine/cheats.md`).
* **What MAP20 is**: 196 sectors (3D viewer, `tools/viewers/levels.html`): two halls whose walls
  are lined with lit alcoves, joined by a short stepped corridor. No creatures at all (no
  character besides the player, no palette tables). Every frame on MAP20 only,
  `check_cheat_txt` (called by `game_main_loop`) compares the player's sector (`Perso` +0x360,
  written by the floor code `FloorPerso3D` / `colle_au_sol`) with a list of 25 sector numbers
  and, on a match at position *i*, opens **menu *i*** of the game's menu table (`init_cheat_add`).
  The 25 sectors are exactly the wall alcoves (narrow 128 × 384 strips: 13 in the first hall
  for menus 0–12, 12 in the second for menus 13–24; CONFIRMED on the data). Menus 0–24 are the
  game's ordinary screens (pause menu, music options, "Congratulations", start game, character
  choice, controls, combo list …). HYPOTHESIS: a developers' room for checking every menu screen
  and its text (e.g. translations), left in the game behind the nameless cheat.
* **PS1** (CONFIRMED, 2026-12-01): the same room exists in `PSX2.EXE`. The hidden 21st level
  entry and the 25-sector list are in all four regions, and in the European program the nameless
  cheat (a shoulder-button code there) starts new games on level 20 and the sector check opens
  the menus exactly as on PC (`docs/engine/cheats.md`).
* **To check**: the N64 version; what menus 16–24 show (their entries start with empty text,
  filled at run time); the room itself in an emulator.

### L2. Texture art that no decoded polygon uses (HYPOTHESIS per region)

* **Coverage** (PC, all 59 level sets, 1,059 pages; mean of the pages): mesh faces alone colour
  31.4 % of the texels; with the map sectors' floors, ceilings and walls, the broken-wall swap
  and the effect frames, **65.6 %** (2026-12-02, with the dropped item's flip-book; 65.4 % after
  the 2026-12-01 texture-archive correction; before it: 59.8 % without the effect frames, 56.8 %
  before the quad fix). PS1 Europe gives the same totals, the USA nearly so.
  The swap rule checks out on the data (CONFIRMED): the 5 sectors with break bits, all in MAP4,
  each have exactly one middle-wall part and exactly one wall quad at the swappable position.
* **Page classes** (set 1 of each level, 379 pages; `lev_color.py VERSION --candidates` writes the
  full list to `work/viewers/textures/VERSION/unused_candidates.tsv`, local only):

  | Class | Pages | What grey means there |
  |---|---|---|
  | covered (10+ decoded polygons or effect frames) | 288 | **candidates**: 646 unused-art regions holding 12,137 art squares of 16 × 16 texels; **5,790 of them (48 %) have an identical copy used in another level set** (leftovers); **6,347 have none** (215 regions with 8+ such squares): shown by no decoded polygon anywhere (see "Leftover or unused?") |
  | interface (`INGAME00`–`03`, in every level) | 88 | partly drawn by the interface code itself: not judged (the pages are identical in all 59 sets) |
  | thin (1–9 polygons) | 2 | `T_16_6` (MAP17), `_SPID02` (MAP10), below |
  | untouched (no decoded polygon) | 1 | `A_10_1` (MAP9), below |

* **Pages a level only partly needs, explained (CONFIRMED on the data, 2026-12-01).** Every
  textured face list in the level data is reached (`level-data.md`) and every effect frame is
  painted (`docs/formats/effects.md`), so these are not decoding gaps:
  * `_HOUND01` in **MAP15 and MAP18**: neither level contains a hound (no character of type 16).
    The page is there for the **"boss1" flame** (object 346), whose 32 frames fill the page's
    lower half; the stored 32 × 32 quad at 0–31 × 128–159 is one of those frames. The upper
    half is the hound's body art (the hound uses the same layout in every level), so a leftover
    here: 119 of its 121 unused art squares have an identical copy used in another level.
  * `_DEMON01` in **MAP0**: MAP0's demons wear `_DEMON02`; `_DEMON01` is there for the **demon
    flame** (object 347, 28 frames in 64–255 × 128–255). All 117 unused art squares of the rest
    have an identical copy used in another level: a leftover.
  * In every hound level (MAP12, 13, 14, 19) the hound's page is now 89 % used: its lower half,
    grey before, is the flame.
  * `T_16_6` in **MAP17** (thin): 8 faces of `JOSE01`, a character found only in MAP17 (type 5),
    use 5.6 % of it; MAP15's walls use the same page (identical pixels; they looked different
    before the 2026-12-01 correction): all 224 unused art squares have an identical copy used
    there. A leftover.
  * `_SPID02` in MAP10 (thin): three large quads of an object (object 137) cover 41 % of it
    (they looked "wrapped" before the fix); 119 of its 136 unused art squares have an identical
    copy used elsewhere: mostly a leftover, not a second spider skin; 17 have none (to look at).
* **Untouched page**: `A_10_1.TEX`, only in MAP9, a different version in each of its three
  sets, used by none of them; it is the only page name whose pixels differ between level sets.
  **Probably not art** (looked at 2026-12-02): read as 4-, 8- or 16-bit pixels it is noise-like
  data (all 256 byte values; from row 16 on every row has ~64 % zero texels and all other
  colour numbers), with only a few small repeated marks in the top 16 rows; it is no PS1 ADPCM
  sound either (block flags do not fit). HYPOTHESIS: a buffer filled with unrelated data when
  the archive was built. The N64 dropped the page. (Until 2026-12-02 this was called the
  strongest single lead.)
* **Review across all versions** (2026-12-02, `tools/formats/unused_review.py`, CONFIRMED
  counts): every PC candidate square is checked against the PC itself, PS1 USA and Japan (PS1
  Europe and Germany equal the PC) and the N64 (its tiles are these pages' squares; its meshes
  and floors are decoded, its walls not), and counted once per distinct page:

  | Class | Squares | Pages |
  |---|---|---|
  | leftover: the PC shows an identical square elsewhere | 5,487 | |
  | used only by PS1 USA/Japan | 2 | MAP0 `T_01_08` |
  | shown only on the N64 | 47 | 16, e.g. MAP18 `T_B_3` (9), MAP10 `T_11_7` (8): N64 floors that repeat a whole tile where the PC floor shows part of the square |
  | **unused in every version** | **5,053** | **155** |

  The texture viewer lists the 155 pages (largest first), jumps to each, and draws the squares
  unused everywhere in the page's main palette with red outlines (blue = N64 only, magenta =
  PS1 USA/Japan only).
* **The largest, looked at by eye** (PC; HYPOTHESIS what they were for). Mostly whole pictures
  that nothing shows, not margins of used ones:
  * MAP16 `T_17_04` (223 squares): the level shows two small pictures in a corner; most of the
    page is one large mottled dark texture (rock, cave or cloud).
  * MAP16 `T_17_02` (143): an arched window outline and a large pale stone surface.
  * MAP17 `T_18_3` (132): the upper half, a dark surface with a red round emblem.
  * MAP10 `T_11_7` (108): wallpaper and stone patterns next to used reliefs and windows.
  * MAP1 `T_02_08` (104), MAP2 `T_03_7` (102): wall and plank textures.
  * MAP8 `T_09_7` (95): a carved panel with a winged beast, and a wreath.
  * MAP4 `T_05_3` (89): several iron railing and gate variants.
  * `_TRUIT01` (84; the same page in 15 level sets): parts of that creature's skin art.
  * MAP1 `T_02_05` (80): a carved diamond ornament; MAP8 `T_09_8` (80): facade pieces with
    windows.
  The small levels MAP16 and MAP17 leave large parts of their architecture pages unused.
* **Still possible uses** (so "unused in every version" is not yet proof): anything the program
  draws without level polygons, the N64's walls (format not decoded), and the interface pages
  (not judged).

### L3. Cheat system (decoded on PC, CONFIRMED from the code; not yet tried in the game)

Full description: `docs/engine/cheats.md`. In short: codes are **typed on any menu screen**
(11 codes, e.g. `EVERYWHERE` opens the system, `ALAIN GUYET` unlocks everything); finishing the
game unlocks the level chooser, `Unlimited` and `Play Monster`; each unlocked entry of the cheat
menu toggles on / off. For the unused-content hunt:
* **`Play Blur` is a dead entry on PC**: the menu offers it, but `play_efx_blur` is an empty
  function. A removed effect (to compare with the PS1 version).
* **The nameless entry (`LOVDIK`, a row of dots instead of a name) sends new games to MAP20**,
  the hidden menu test room (L1).
* **Hidden menu entries**: the music menu's `Track …` chooser (revealed by `MOBY`) and a
  `Screen Management` entry that no cheat reveals (to check).
* `Debug` draws an energy overlay; `Reduce` raises creature voices an octave (and more, to
  check). `Play Monster` and the level chooser are shipped features, not unused content.
* **PS1**: the same system, with codes made of the four shoulder buttons and confirmed with
  Select; identical in Europe, Germany and Japan, the USA differing only in the unlock-all code.
  `Play Blur` on the PS1 is still open: its switch also resets a camera value there, but no blur
  drawing was found (emulator test).

### L4. Hero meshes: no unused parts (CONFIRMED on the data, 2026-12-13)

In MAP0 the hero owns 32 distinct meshes (`level-data.md`), which looked like more parts than one
body needs. **All 32 hang on the hero's skeleton** (`lev_anim.skeleton`: every one of them is the
mesh of one of the 48 channels; the other 16 channels carry empty placeholders): head, torso,
arms, hands and legs (mirrored pairs), the staff (channel 32, under a hand), **two coat tails**
of two visible parts each (meshes 113/114 and 121/122, channels 35–37 and 44–46) and **six
flat-coloured panels** around the waist (meshes 115–120, no texture: HYPOTHESIS, the coat's
skirt). So nothing is unused; Ignatius simply has a long coat, and Nadia (set 2) with 22 meshes
has none. Closed.

### L5. Cut creatures: character types that no level contains (names CONFIRMED; nothing else survives)

`Perso` byte 0x388 is the character type (table with the program's own names in
`level-data.md`). Types **2, 3, 19, 21, 23–27, 29 and 36 occur in no level set** of any version
(2026-12-02, every level set of the PC, PS1 USA and Japan, and the N64):

| Type | Name in the programs | What else exists |
|---|---|---|
| 2 | **Ratbos** | nothing |
| 3 | **Victor** | nothing |
| 19 | **Sphinx** | nothing |
| 21 | **Wasp** | one mention in the code: `GT_IsPeopleAble_Protection` handles it with Thames, Banshee, Demon and Snake (they skip the guard check; HYPOTHESIS: creatures without a normal guard stance) |
| 23–27 | (empty names) | nothing |
| 29 | **Janime** | nothing |
| 36 | (none; the N64: **Dyno**) | nothing |

* The names come from the type-name table the energy bar uses: `tmdname` in `NC.EXE`
  (0x4B6120), the same list in the PS1 USA, Europe, Germany and Japan programs (USA: "CHELSEA" in
  capitals), and a reworked one in the N64 program (ROM 0x94A90: 36 "Dyno", 37 and 38 "Demon",
  39 "Chelsea"). "Dyno" exists only on the N64.
* **Nothing else of them is left** (CONFIRMED): no animation named for these types ("P02…",
  "P19…" and so on, linked or not) in any level of any version; no palette tables; their life and
  damage records in `game_data` (+0x5958, +0x6110) are zero in all 59 PC level sets, as for every
  type a level does not contain; no texture pages; no type-specific code except the Wasp's
  mention above (Ratbos, Victor, Sphinx, Janime and the unnamed slots: none in `NC.EXE`; the PS1
  and N64 programs have no symbols and were not searched for code).
* Types 30–35, the old "hero look-alike" question, are the **weapon upgrades** "Bat II–IV" and
  "Epe II–IV" (`GT_GetUpgradeNb`, `level-data.md`). Type 38 ("Chelsea" on the PC/PS1) is the
  level table's "no Play Monster" value; the N64 uses 38 for its demon in five levels.
* **"Shirley", an older name for the second hero** (name CONFIRMED on the data 2026-12-04;
  meaning HYPOTHESIS): the PS1 USA program's name list calls type 1 "Shirley" where every other
  program says Nadia, and Nadia's texture page is `_SHIR01` in every version. The USA program is
  an older snapshot of the code (`docs/engine/versions.md`), so this looks like the name used
  before "Nadia". Whether the name shows anywhere in the USA game (the energy bar reads this
  list) needs an emulator check.
* What could still be found: concept art or design documents outside the game, which this
  project does not have; for restoration (Phase 5) there is nothing to restore but the names.

### L6. Sounds (CONFIRMED from the code and the data; nothing heard in the game yet)

Details and numbers: `docs/formats/sound-banks.md`.
* **Footsteps by floor type: not cut after all (correction, 2026-12-13, CONFIRMED in code and
  data).** The second footstep pair (slots 0xB0/0xB2) is played on floors whose sector has flag
  0x20000000 (second floors: 0x4000000): the step code adds 2 to the sound number, and those
  slots always hold sounds 3 and 4. Wood, paving slabs and `pasarai` are heard in nine levels.
  **Only the mud (`pasboue`, MAP1, MAP15) and gravel (`pasgrav`, MAP11) steps, and MAP6's wood,
  are never heard**: those levels mark no floor, in any version. Restoring them would mean
  guessing which floors are mud or gravel: not planned. Details: `docs/formats/sound-banks.md`.
* **48 PC WAV files that the game never loads** (no bank names them). About 40 exist in no PS1
  bank either, by name or by content: animal ambience (owl, crow, cat, duck, bats, wasps), a
  10-second leaves loop, a dripping loop, hero combo shouts `ICOMB1–4`, hero lines `SHIR3/4`,
  `WOLF`, `YETI4`, `ZOMBIE5` and more. Candidates for Phase 5 (where would they go?).
* **Bug, PC only: three sounds are silent** because the banks name `caisse`, `poulie` and `tono`
  but the files are `CAIS1_09.WAV`, `POUL1_09.WAV`, `TONO1_06.WAV` (same recordings, likeness
  ≥ 0.999). Crates and a pulley in MAP8, barrels in MAP3, MAP5 and MAP13. Phase 4 fix.
* **PC and PS1 boss voices differ**: `ADAM1–3` and `JOSE1–3` are different takes of the same
  length; `RAT`, `SOUL1_05`, `_HOMINS4` also differ. A choice for Phase 4 (listen in the viewer).
* **USA**: leaf footsteps in twice as many banks as elsewhere (partly in the unread slots); its
  MAP6 "Play Monster" bank has the demon's sounds (matches its level table).

### L7. Videos (CONFIRMED by frame comparison and code; `docs/formats/videos.md`)

* Every video file is played by its game (PC: logo, intro, ending, game over; PS1: the three
  `STREAMn.EXE` programs). No PS1 video has a hidden second sound channel.
* **Japan's intro adds a ~3-minute illustrated prologue** (sepia drawings, dates 1666 and 1834,
  Japanese captions) and re-cuts the cinematic with subtitles: regional content seen in no other
  version (a Phase 4 choice; the captions are burned into the pictures).
* **The PC game-over clip lacks the PS1's white flash** (8 frames) and its black tail.
* Dead code in the PC program: a PS1-style STR player (`PlayStream`) nothing calls, and a
  **movie-subtitle feature** (`LS_SetMovieSBT`) the game never enables: a possible hook for
  subtitles in Phase 6.

### L8. Objects that only the USA levels have (CONFIRMED on the data; `docs/formats/regional-levels.md`)

The USA levels are a different, probably earlier edit (HYPOTHESIS). 100 objects exist only there and
18 only in Europe / PC. Most are extra copies of decoration both versions use, but **the USA MAP3 has
six copies of a prop (texture page `T_04_2`) that the European MAP3 does not contain at all**, lined
up along two streets, and items (page `INGAME03`) are placed differently (two more in the USA MAP12;
more in Europe's MAP4, MAP14, MAP15). Candidates for regional variants or restoration (Phase 4/5).
**Checked 2026-12-13 (CONFIRMED on the data, model viewer):** the six MAP3 props are one mesh
(USA mesh 13, 19 vertices, 30 triangles, pages of `T_04_2`): a **squat eight-sided stone post**
about 270 units high, a street bollard. They stand in two rows, three at x 13056 (z 14400, 15296,
16320) and three at z 9792 (x 23168, 24320, 25472). Europe and the PC have nothing within 400
units of those spots and no copy of the mesh anywhere in MAP3: the later edit removed the posts.
The other two USA-only MAP3 objects (50, 139) are props Europe also has, placed elsewhere.
Not restored: it would take new objects, a mesh and a texture page added to the PC's MAP3 files
(the port has no level-object injector), for six roadside posts. Closed unless such an injector
is built for something more valuable.
Japan's level changes are fixes, not unused content: invisible walls on 14 sectors in MAP0, MAP3 and
MAP9 and a rebuilt area of MAP2 (Phase 4 candidates).

### L10. Animation event features (CONFIRMED from the code; `docs/formats/events.md`)

* **Handled by the program but used by no animation** (PC): the character event 83 and the
  object events 42, 43 (object modes 4 and 5), **72–75** (clear sector flags 0x4000 / 0x1000 on a
  given or remembered sector, which would open a passage) and 91. Candidates for features the
  levels stopped using (Phase 5: which objects could have used them).
* **In the data but read by nothing found** (PC): character events 37 (16 events in the Thames
  creature's attacks `P13ATA…`) and 55, object events 0, 10, 29, 30, 34 (door sector numbers, which
  the N64 port renumbers) and 41. HYPOTHESIS: leftovers of an earlier build or the editor;
  whether the N64 program reads them is open.

### L11. Object trigger leftovers (CONFIRMED on the data; `docs/formats/level-data.md` "Object triggers")

* **Scripts no level uses** (PC and every PS1 version): `set_obj_move` cases 5 (rise to 1000), 9
  (sink to 370), 13 (slide along x, **crushing the hero within 300 units**), 21 (sink to 64), 35
  (slide 128 units per trigger, five times), 42–45 (sound loops; 40 and 41 are used) and 77 (fall,
  bounce, shake the camera). Candidates for cut traps (Phase 5).
* **Objects nothing sets off** (HYPOTHESIS: unused, or a trigger path not found yet): 60 objects
  of the 59 PC level sets have states with effects but no trigger. Among them: **MAP7's eight
  camera-shot objects** (shots 1–8, one of them a pick-up): a camera tour no trigger starts.
  **Checked 2026-12-13 (CONFIRMED on the data): the tour was never authored.** MAP7's eight
  shot records (game data +0x1750) hold position (0, 0, 0) and angles (0, 0, 0), only the default
  times (210, 195); compare MAP0, whose three used shots hold real positions such as (19166, 1100,
  −14061). The same objects and the same untriggered state exist in PS1 USA and Japan; MAP7 has
  no boss block (the other path that sets objects off by number). Nothing to restore;
  MAP0 object 87 (model change and camera shot 3; **checked 2026-12-13, CONFIRMED on the data**:
  a bush, `BOSQ2_01`, whose state-1 model is the same bush; it wakes no character and plays no
  sound, so setting it off would only cut to shot 3, an authored view about 870 units away
  looking at it (MAP0's shots 1-3 all hold real positions). A staged moment left half-made:
  nothing to restore by itself, but a ready camera angle for a new scare event (Phase 5 task 2):
  **used 2026-12-13** for the port's first scare event, the werewolf behind the bush (shot 3
  frames sleeping werewolf 2; [SCARES.md](SCARES.md));
  five model-changing objects in MAP14; four
  hazards in MAP12 whose states change nothing reachable; single ones in MAP1 and MAP2.
* **Upper-floor step triggers** (CONFIRMED in the code and the data, 2026-12-04): a step trigger
  normally fires when the hero walks on the lower floor of its sector; bit 0x2000 in the sector
  number (S+0x48) makes it fire on the upper floor instead (bridges, upper storeys). No step
  trigger in any version uses it (0 of 975 PC, 978 USA, 975 Europe and Japan, 327 N64): an engine
  feature the levels never needed, or one whose triggers were cut.
* **Dead references**: Crowley's animation `P06COU33` sets off object ID 237, which MAP11 and
  MAP14 do not have (the event does nothing there); MAP18's boss block names two objects but its
  boss routine (`do_DemonBossCombat`) reads none; MAP2 gives one object the script number 228,
  which does not exist.

### L12. Item 1, `FIOL_ATR`: an item nobody can get (CONFIRMED in the code and the data, 2026-12-04; `docs/engine/items.md`)

The first of the 16 item slots is complete in every version: its pick-up name `FIOL_ATR` in
the name test, its own model (object 348, a flat emblem with an 8-frame flip-book), its throwing
animation and its behaviour (it lands, stays on the ground animated and hurts enemies near it).
But **no level of any version places it** (PC, all four PS1 discs, N64: 0 of about 1,000 pick-ups,
MAP20's test stock included), the start stock and the demo stock leave it at 0 (so does the
unused per-level stock in `.003` 0xF4, [engine/game-flags.md](engine/game-flags.md)), the
"Unlimited" cheat skips exactly this slot, and enemies only drop kinds the hero has already had.
No other code that gives an item was found. A cut item; candidate for Phase 5 (it would only
need placing). What its letters stand for, and what it looks like in play: open.
Its effect, read later the same day: a short-lived ground mine that hurts the first enemy coming
near; nothing draws enemies to it, although the name suggests a lure (*attirer*).

**Phase 5, 2026-12-13: restored, CONFIRMED working in play (pick-up run "atr 17", mine on an enemy run "atr 27")** (patch `atr_item`,
`[game] atr_item=1`, Port Options page 3 "ATR Item : Cut / In Levels"). With it on, about half
the REP pick-ups give an ATR when collected: `GT_PersoFiolCollect` (0x440470) gets the pick-up's
kind from `check_collect_obj` at 0x440485, and the port changes that answer (REP pick-ups chosen
from the position of the broken object, so the same one always gives the same item). On the
ground they still look like REP vials. New findings on the way (CONFIRMED on the PC data, Chelsea
`MAP0.004`):
* every level's `.004` carries a table of item templates, one object per kind, and Chelsea's
  table **includes a `FIOL_ATR` object**, so the ATR's model is loaded with the level
  (HYPOTHESIS for the other levels; the name is in their files too). Placing real ATR objects
  is therefore possible later;
* the same table has a `FIOL_OTA` object that `check_collect_obj` does not know (an unused
  name; what it is: open);
* Chelsea's 14 placed pick-ups are records with flags 0x40000016 and their own positions; most
  sit inside crates.
* **How a pick-up happens** (CONFIRMED in code and in play): not by touch. **Strike (Square)**
  near a vial (pad bit 0x8000 in `GT_PlayPerso`; the kick, 0x4000, does not pick up: an earlier
  version of this note said Cross, wrongly) makes `GT_RecupFiole` (0x440610) look for one within
  170 units (distance² < 0x70E4) and 60 degrees of the hero's facing, **drawn this frame** (object
  flag 0x80000000, set by `set_obj_disp` for objects in view), at about the hero's height (hero
  +0x2DC at most the vial's |y| and within 207 of it), with no unbroken crate in its sector;
  the hero bends down, and animation event 0x35 sets the hero's flag 0x40 that makes
  `GT_RecalPersoFiol` collect it.

Not tested in play: six runs ("atr scout", "atr 1"-"atr 6") tried to reach a pick-up (walking in
the top-down view, moving the hero next to Chelsea's NRP by writing its position, kicking) but
the zombie near the start and the turned controls kept the hero from kicking a crate open. Four
more with the normal camera ("atr 7"–"atr 10") reached the start crates, but **kicks turn the
hero towards the nearest enemy**, so the crate can't be kicked while the zombie is near. So the
hook is only installed when the setting is on at start; with it off (the default), pick-ups run
the game's own code (run "atr off": Chelsea reached, the log says "not hooked"). The value 2 (a
test value) makes every pick-up give an ATR, for the next test.

**Seen working, 2026-12-13 (runs "atr 11"–"atr 17").** Runs 1–16 failed for two reasons found
on the way: the pick-up button is Strike, not Kick, and the test tool cannot press Strike's
default key, because the game reads Shift, Ctrl and Alt from DirectInput (controls.md 4.4). For
run 17 Strike was bound to X for the test only (registry `Control\Keyboard`, restored afterwards).
The test spot: MAP9 (level 9), object 38, an NRF vial on the lid of a crate at (14784, −276,
15744), sector 673, with no creature within 3,500 units (the only such loose vial in the 20
levels' set 1). The hero was placed 110 units south of it, facing angle 0. Log: "pick-up of kind
10 at 14784, 15744 gives kind 1", and the ATR count (0x933566) went from 0 to 1; the frame
`reference/captures/win_iso/atr_17_pickup.png` shows the bend-down.

**Using it (runs "atr 18"–"atr 22", 2026-12-13).** Next Item (numpad 1) and Use Item (Enter)
throw it: the HUD shows its picture (a green spiked ball), the hero throws, a green ball flies
(seen over the crate in "atr 19"/"atr 20") and the count goes from 1 to 0 (CONFIRMED). **But as
released the mine can never appear** (CONFIRMED in code and data): on landing,
`set_anm_obj_bounce` (0x444500) gives a thrown ATR the model of level object 327 (game data
0x8EB270) and deletes the throw if that slot is empty. Slot 327 sits among the items' effect
models (320–326 fire, ONDE_FRZ, SMOK_FRZ, ONDE_CHC, FLAM_NAP; 328 FUME_REP) and is **empty in
every level of every version** (PC, PS1 Europe, Germany, USA, Japan; MAP20 included): the ATR's
landing effect was never made. The port's `atr_item` now fills slot 327 with object 348,
`FIOL_ATR` (loaded in all 20 levels), at every level start (log: "level object 327 (the ATR's
mine) was empty; now FIOL_ATR's model"; the watch saw 0x8EB270 change from 0). The mine itself
was not seen on screen in "atr 22" (the throw lands out of view).
**Runs "atr 23"–"atr 26"** followed the throw in memory with `tools/port/anm_watch.py` (the
thrown-object table, 64 × 68 bytes at 0x925D60): the ATR flies about 330 units, then its record
switches to the landed branch (flags 0x0581, the model now FIOL_ATR's) and stays on the ground
for about 2.6 s before it is freed, as the code describes (CONFIRMED in memory: **the mine now
exists**). On screen it stayed hidden (behind the hero, or out of view after moving him), and it
has not been tried on an enemy.
**Run "atr 27" (MAP0, Chelsea; the ATR count written to 9 at 0x933566 instead of a pick-up;
`atr_item=1`): the mine works (CONFIRMED in play).** Seven throws straight ahead while the start
zombie walked up: four mines lay their 2.6 s and faded; three were freed at once (after 0.05,
0.4 and 0.05 s) as the zombie reached them, and each time **an explosion bursts on the zombie**
(frame `reference/captures/win_iso/atr_27_mine.png`). With `atr_item` on, the cut item is
complete: it can be collected, selected, thrown, and its mine hurts the first enemy that comes
near. L12 is restored (Port Options page 3, "ATR Item : In Levels").

### L13. Item 8, `FIOL_GAT`: a gun that never fires (CONFIRMED in the code and the data, 2026-12-04; `docs/engine/items.md` "GAT")

The opposite case to L12: 54 pick-ups in every version, the HUD can select it, and using it plays
the hero's animation 42 `P00GUNM1`. But the slot is filed as a thrown item (use type 4) and the
animation has no throw event (26) and no shot event (51), the two events that make an item act
or be spent. So **nothing is fired, nobody is hurt and the count never goes down** (in "Play
Monster" mode one is taken away and still nothing happens). The four events of `P00GUNM1` are
the same in all six versions (PC, the four PS1 discs, N64). Its own model (object 355, three
barrels) suggests a Gatling gun (HYPOTHESIS). In the skeleton viewer the animation is a single
"bring it up" movement with no recoil loop. An unfinished weapon; candidate for Phase 4/5 (a
shot event, or a use type of 1 with its own hit rules, would make it work). What it looks like
with the models in the running game: open (emulator).

**Phase 5, 2026-12-12: completed as an option** (patch `gat_gun`, `[game] gat_gun=1`, Port
Options page 3 "GAT Gun : As Released / Fires"). After every level start the port files slot 8
as a gun, the way the pistol is filed (use type 1, the pistol's animation 27 `P00DEG01`): the
hero aims with `GT_SetHeroFire`, event 51 fires, `GT_PersoAct` takes one from the GAT's own
count, and `GT_RecalPersoFire` lands the hit. CONFIRMED by running (run "gat 1", Chelsea: three
presses, three shots at the zombie, the count 3 → 0). This is the port's completion with the
pistol's rules, not the weapon the designers had in mind, which is unknown (a Gatling gun's
burst, its own damage or the `P00GUNM1` animation would all be guesses).

### L14. Game flags that nothing switches on (CONFIRMED in the PC code, 2026-12-04; `docs/engine/game-flags.md`)

The two flag words at the start of `game_pref` have bits that the code reads but nothing ever
sets. The code behind them is in the release but is never reached:

* **A per-level starting stock** (word 1, 0x8000): every level file carries 14 item counts and 14
  "owned" flags (`.003` 0xF4 and 0x110). The owned flags grow with the level order; the counts are
  a small kit (1 EXP, 1 REP, 1 NRF, 2 NRP, 2 pistol in most levels). With the bit on, a level
  starts with that kit. **Unused only on the PC** (corrected 2026-12-05): the consoles' password
  checkers set the bit, so a password start gets the level's kit (a password holds no items;
  `docs/formats/saves.md`). The PC has no password code. **Phase 5 (2026-12-13): the port gives
  the kit to games started on a later level through the level chooser** (`level_kit`, on by
  default; Port Options page 3 "Level Start Kit : Console / Pistol Only"; run "kit 1",
  CONFIRMED).
* **A second demo mode** (word 0, 0x10; also never set on PS1 Europe): plays a recording without
  stopping for keys or at its end, with the game clock running in real time instead of the
  recorded steps. HYPOTHESIS: what is left of the recording mode (no recorder is in the PC
  program).
* **A longer demo without the overlay** (word 1, 0x40000): in the demo modes, recordings up to
  64 times longer and no demo overlay.
* **No health drain** (word 1, 0x8): the timed health drain stops.
* **Frozen clock** (word 0, 0x80000): the game clock stops advancing.
* **No weapon trail** (word 1, 0x20000000).
* Bits read but whose effect is still open: word 0 0x200000 (main loop) and 0x80000000 (boss
  cameras, game end; in the follow camera it would force the orbit camera). Word 1 0x800000 is
  now known: the **top-down camera** (L16); what its 23 drawing and effect readers change is open.
* **Two level flags nothing reads** (word 0, 0x40000 and 0x400000; also unread on PS1 Europe):
  MAP0 and MAP12–15, 18, 19 set them. HYPOTHESIS: a dropped weather or lighting effect.

What each looks like in the running game: open (emulator, by setting the bit). The meanings
are HYPOTHESIS until then.

### L15. Menu screens no menu leads to (2026-12-05; `docs/engine/menus.md` section 7)

* **PC** (CONFIRMED as code: every place `NC.EXE` sets the menu number was listed): the screens
  for **passwords** (22–24), the **analog stick calibration** (37), Sound Management (26), screen
  position (27), the old "Choose Level" box (35), the pause-map help (8), the two PS1 control
  help pages (12, 13) and the Easy pickup help (14) are still in the menu table. No menu entry
  leads to any of them. 8, 12, 13, 14 and 22–24 open only in the MAP20 test room (L1); 26, 27,
  35 and 37 never open. "Move Screen" (7) sits behind a hidden entry of the pause options.
* **N64** (CONFIRMED as data; "never opened" HYPOTHESIS, a few computed menu numbers in its code
  were not traced): Move Screen (7), screen position (29), the stick calibration (40, its text
  only half converted to N64 buttons) and "The CD Appears To Be Dirty Or Damaged" (42).
* **PS1 Japan** (CONFIRMED as data): the password screens (23, 24) and the calibration screen (37)
  have no entry leading to them any more.
* **Placeholders** the code overwrites before showing a menu (CONFIRMED as code on the PC): the
  slot texts "Save Empty Sloot 1…" (shown as "Empty Slot n"), "KBDDEFAULT", the saved-games list's
  "BLABLABLAB_BILBO_EST_BETE" (a developers' joke). Not visible content.
* Use in the port (Phase 5, HYPOTHESIS): the PC's own password and calibration screens could be
  switched back on instead of being rebuilt.

### L16. An older camera and a top-down camera (CONFIRMED in code, 2026-12-05; `docs/engine/camera.md`)

* **An older hero camera** (PC): 13 routines with no caller and no pointer to them: `AvCamera`,
  `StCamera`, `SetCameraHero`, `get_ang_camera_pos`, `set_rayon_camera_hero`, `get_view_angle`,
  `menu_camera`, `ColleCamera`, `init_camera_walk` (distance 725), `init_camera_run` (1,107),
  `GT_GetDistCamPerso`, `GT_GetAngleToOBJCamera`, `GT_DirectionCamera`. The PS1's walk and run
  presets are uncalled too. HYPOTHESIS: the camera the game had before `Seb_RunCam`. The N64 reuses
  part of it for its main-menu background camera (and starts it at 380 instead of 725).
* **A top-down camera** (`Do_mode_LikeLoaded`, word 1 bit 0x800000, never set): the camera hangs
  500 units plus the normal distance above the hero, looking down. Present in every version; on the
  N64 the routine is there (0x80059E20) but nothing calls it. HYPOTHESIS: named after *Loaded*
  (1995), a top-down game; a test or debug view.
* **Game flag 0x80000000** would force the orbit camera (HYPOTHESIS: the death camera) at any time.
* Use in the port (Phase 5, HYPOTHESIS): the top-down camera as a debug or map view; nothing to
  gain from the older camera beyond reference.
* **Phase 5, 2026-12-12: the top-down camera is a switch** (patch `top_down`, `[game] top_down`,
  Port Options page 3 "Camera : Normal / Top-Down"). CONFIRMED by running (runs "topdown 1" with
  the bit set in memory, "topdown 2" from the setting): Chelsea plays from straight above, the
  hero and creatures move and fight normally; the HUD's item icon is not drawn while it is on.

### L17. Input leftovers (CONFIRMED in code, 2026-12-05; `docs/engine/controls.md`)

* **The PC's analog-pad code**: the PC's `GetControllers` and hero routine keep the PS1's analog
  stick handling (half pushes, calibration limits, right stick, L3 / R3), but the PC always reports
  a digital pad, so none of it runs. The calibration screen is kept too (L15).
* **`SB_FixGameControllerSensibility`** (PC): would set the joypad sensitivity to 0.8397 and the
  keys' to 5.05; never called (the joypad keeps 0.5).
* **`PadRead`** (PC 0x452F00): a fixed key-to-button map with no caller; the bindings replaced it.
* **N64**: uncalled copies of the walking and running formulas (0x8000421C, 0x8000428C); the hero
  routine still compares the stick with the PS1 calibration limits, without effect; four empty
  stand-ins for the PS1's pad routines; the stick is also copied into the right-stick bytes.
* Use in the port (Phase 4, HYPOTHESIS): the PC's dormant analog code is the cheapest way to give
  the PC half and full stick pushes (report an analog pad and fill in the stick bytes).

### L18. A start-value routine nobody calls (CONFIRMED in code, 2026-12-05; `docs/engine/options.md`)

* Every PS1 game program (`PSX2.EXE`) carries a copy of the routine that fills the settings block
  with its start values (USA 0x80072818, Europe 0x80074380, Germany 0x80073E74, Japan
  0x80073C3C; the twin of the PC's `init_pref`), but no instruction calls it: the disc's boot
  program runs its own copy before it loads the game program. HYPOTHESIS: a leftover of a time
  when the game program was started on its own. Its values equal the boot program's (CONFIRMED
  by running both, `tools/engine/options.py defaults --unused`).
* The N64's start routine sets the Hard bit and clears it again two instructions later
  (HYPOTHESIS: the trace of a change from a Hard to an Easy start, the default Europe, Germany and
  the USA still have).

### L19. PC developer switches: a screenshot key and debug settings (CONFIRMED in code, 2026-12-05; `docs/engine/renderer.md` 2.1, 2.7, 2.9)

* **Alt + S screenshots**: all three renderers save the screen as `shot000.TGA`, `shot001.TGA`
  and so on, but only when `WIN.INI` has `Master=FALSE` in a `[LIBSYS]` section. The default,
  `TRUE`, blocks it; no player-facing text mentions it. **Phase 5 (2026-12-13): on in the port**
  (`screenshots`; only Direct3D needed the switch, the other two renderers never did; run
  "shots 4", CONFIRMED on Windows 10).
* **More `[LIBSYS]` switches**, read only after `Master=FALSE`: `Debug=TRUE` (a different video
  set-up that needs a 16-bit desktop; HYPOTHESIS: windowed), `Info`, `Symbol` (loads the debug
  symbols).
* **F1, F2, F3** set the software renderer's detail level (Low, Medium, High) at any time. No menu
  or manual mentions them; the menu's "Details" entry does the same.
* **The registry value `HAL\Animations`** can only switch on a flag that is already on, so it
  changes nothing. HYPOTHESIS: it once switched off animated-texture updates on slow cards.

### L20. Combat leftovers (CONFIRMED in code and data, 2026-12-06; `docs/engine/combat.md`)

* **Attack numbers 6 and 20** have a byte in every damage record, with values set (Ignatius: 35
  and 15), but no code produces them. 20 was meant for combo action 29, which hits nothing because
  of a slip in the action table (bug B37).
* Damage-record byte 31 is 0 in every record of every version; no source was found for byte 28,
  and bytes 45, 47 and 51 were not seen produced.
* PC and PS1: byte 29 (90 in nearly every record) is never read; the N64 made it its napalm switch.
* Life-record byte 1 is not seen read.

### L21. The PC's attract demos (CONFIRMED in code and data, 2026-12-06; `docs/engine/game-flags.md`, `docs/formats/level-data.md`)

* The PC program still has the whole demo player (`GT_SelfDemo_Init`, `GT_GetPlayDemo`,
  `GT_PlayDemo_End`) and the PS1's six-level demo table, but its title menu never starts a demo
  (it replays the intro instead).
* The PC level files have **no recordings**: they are Europe's level data with the recording cut
  out. The recordings survive on the PS1 discs: three sets (USA four demos; Europe and Germany
  six; Japan six, recorded again).
* Restoring them on the PC (Phase 4 or 5) needs both: the menu's countdown sent to the demo
  cycle, and the recordings brought over from the user's own PS1 disc.

### L9. N64-only content (`docs/formats/n64.md`)

* **Level 22** (CONFIRMED in the ROM): a new 181-sector map with five creature types (wolf,
  spider, docker, faceless, banshee), in the level-set table but not in the level table or the
  level chooser. **Not unused** (CONFIRMED as code, 2026-12-05): it is the N64's **intro scene**,
  loaded at start-up with the `Intro` story page; map 19 serves as the ending scene
  (`docs/formats/videos.md`, N64 section). What the scenes show: emulator, Phase 3.
* **Story pages** (CONFIRMED as code): an English page of story text before every level and for
  the intro and the ending, shown by the N64 only (the texts are not in the PC or PS1 files).
  Candidates for a port option (Phase 5/6), e.g. as loading-screen text.
* The N64's MAP20 (hidden menu test room) has 39 sectors no PS1 version has; character files of a
  type 38; leftover PS1 CD error messages in the N64 program.
* **Sounds** (CONFIRMED, `docs/formats/n64-sound.md`): three N64-only sounds the N64 code plays from
  its role tables: `BLAM` and `PLIC` (no PC/PS1 recording) and `ADAMLAF` in a slot the PS1 leaves
  empty (what for: open); `VITRINE8`, a renamed copy of `ADAMLAF`, only in MAP20. The N64 has the
  three sounds the PC never finds (`CAIS1_09`, `POUL1_09`, `TONO1_06`) under their right names: a
  reference for the Phase 4 fix.
* **Music** (CONFIRMED, `docs/formats/n64-sound.md`, `tools/viewers/music.html`): nine tracker songs,
  own edits of the CD tracks (`GOTHIK4B` a semitone higher than the CD's `GOTHIK4`) and **`BONUS`, a
  1-minute piece that exists only on the N64** (in the slot of `GOTHIK5`). Candidates for an
  alternative soundtrack. Lead: 8,380 bytes of unknown 4-byte records after `BOSS4`'s tracks.
* **Textures** (CONFIRMED, `docs/formats/n64-textures.md`): the N64 cut every PC/PS1 page into
  64 × 64 tiles (95 % of the tiles identical) and uses the PC's palettes; character pages are
  halved (a quarter of the area). N64-only pages: `CREA.TEX`
  (the title's letters as tiles and a few surfaces: menu backdrop, MAP19, level 22) and
  `_VIAN1_10` (MAP9: one picture of a hanging carcass). The N64's MAP9 lacks the PS1's `A_10_1`
  and `T_10_10`, its MAP15 `_ZOMBY01`. Whether the N64 shows these new pictures: its meshes and
  floors are decoded (walls not yet), so this can now be counted. A few level tiles differ from
  the PC/PS1 (MAP18 `T_B_1`, MAP11 `T_12_6`, MAP17 `T_18_3` …): to look at side by side.
* **Models** (CONFIRMED counts, `docs/formats/n64-models.md`): 488 N64 meshes have no PS1 Japan twin
  with the same vertex positions (523 PS1 meshes none on the N64); in four levels, 91 share under
  30 % of their positions with any PS1 mesh. Lead: look at them side by side in `models.html`
  (rebuilt objects, or N64-only content?).
* **Objects** (CONFIRMED, `docs/formats/n64-models.md` "Objects"): 24 objects only the N64 has
  (12 in MAP10, 6 in MAP20's larger hidden room), 56 PS1 objects it dropped (16 in MAP13, 13 in
  MAP18, 11 in MAP5 …) and about 30 gameplay edits (objects that become harmful, wake-ups removed,
  changed step sectors). Level 22 has 17 placed objects, one breakable, and two creatures with
  wake sectors. To look at side by side in `levels.html` (PS1 Japan against the N64).
* **Characters and animations** (CONFIRMED, `docs/formats/n64-animations.md`): the N64's MAP19 has
  an extra **Crowley** (type 6) with his animation set, which the PS1's MAP19 lacks (HYPOTHESIS:
  for the N64's ending scene, which is played in map 19: `docs/formats/videos.md`); the demon is
  type 38 there and in MAP12, 13, 14, 18 (same animations, renamed `P38…`). Sounds: MAP2's chain
  animation lost its sound (`CHAIN` is never played on the N64); `LEV2` and `GUN` were added to two
  animations.

### Related, not unused: regional differences (CONFIRMED, `INVENTORY.md`)

USA-only Activision logo video (`ACTI.STR`) and 15 `END` music stingers (PS1 USA, also on the
PC disc); Japan's larger intro video and shortened themes; the German edits (blood colour and
more). These are regional variants for Phase 4, listed here so they are not mistaken for
unused content.
