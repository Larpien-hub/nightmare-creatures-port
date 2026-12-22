# Phase 5 report (2026-12-14)

Labels as everywhere in `docs/`:
* **CONFIRMED**: in code, as data, or by running the game;
* **HYPOTHESIS**: a reading still to check.

"By running" means the real `NC.EXE` 1.0 on this PC with our `WINMM.dll`, driven by
`tools/port/run_game.py` and recorded (`reference/captures/win_iso/`, list in `PC_RUNS.md`). After
every run the test settings file and the game's registry key were restored and compared byte
for byte with the backups taken before it. Files a run made in the user's folders were deleted.

Phase 5 started on 2026-12-12, after the Phase 4 report, under the user's standing approval. It was
set aside for Phases 6 and 7 and taken up again with "Back to Phase 5". Task 4 was started on the
user's word ("Yes, start task 4"), as the brief asks.

## 1. In short

* **Off by default, except the level start kit and the screenshot key** (neither changes play as
  released). Each addition is a switch in `ncport.ini`, and most also have a Port Options row.
* **Task 1 (unused content): done.** Six pieces were restored as switches: the GAT gun, the ATR
  item, the top-down camera, the MAP20 developers' gallery, a level start kit and the screenshot
  key. Every other lead in `UNUSED_CONTENT.md` was either closed with a reason or moved to Phase 6.
* **Task 2 (scares): three events, all confirmed.** They use up everything the 1997 data left
  half-made. More events would have to be written from scratch.
* **Task 3 (progression, parry and dodge): built and confirmed, except the riposte.** The
  riposte has not been reached in a run and is still a HYPOTHESIS.
* **Task 4 (Manche Tube, extra characters): a recreated level and a playable Crowley.** Both are
  new content, marked as recreated, built from the player's own copy of the game.

## 2. What the brief asked, and where it stands

| Task | Where it stands | Details |
|---|---|---|
| 1. Restore unused content that works in the base engine | **done** (CONFIRMED by runs) | Six switches, below. Closed: the hero meshes have no unused parts (L4). The cut creature types left nothing but names (L5). MAP7's "tour" was never authored (L11). The USA-only MAP3 props would need new objects (L8). Moved to Phase 6: the N64 story pages, video subtitles (done there) and the analog stick (done there). `UNUSED_CONTENT.md` |
| 2. Extra scripted scare events | **3 events** (CONFIRMED by runs "scare 2", "garg 3", "demon 4") | All in Chelsea (MAP0). The werewolf leaps from behind a bush, with its unused camera shot 3. The gargoyle statue comes alive. The fourth winged demon wakes with its partner. Built from the engine's own object triggers and wake lists, by editing the level in memory at its start. `SCARES.md` |
| 3. Progression rework; optional parry/dodge mode | **built**: the progression parts CONFIRMED; parry and dodge CONFIRMED; the riposte HYPOTHESIS | `progression`: damage steps 125 / 150 / 200 % (was 120 / 140 / 150 %), the hero takes 90 / 80 / 70 % of each hit per weapon level, and a second upgrade of a level gives full health and +5 of every item (run "prog 13"). `parry`: a guard raised within 0.35 s parries any blow, and the first 0.45 s of a side or back jump dodges. `PROGRESSION.md` |
| 4. Manche Tube level and extra playable characters, as new content | **level done** (CONFIRMED, runs "manche 1"–"manche 9"); **Crowley playable** (CONFIRMED, runs "hit 12"–"hit 19" and "cam"/"item") | A new map in the engine's own sector format, built from the user's MAP1 by `tools/port/manche_tube.py` as map 22, with creatures, props and pick-ups. Crowley is the hero of map 23 (`--hero crowley`), chosen on the Port Options row. `MANCHE_TUBE.md`, `EXTRA_CHARACTERS.md` |

### Task 1: the restored switches

| Content | Switch / row | Evidence |
|---|---|---|
| GAT, a gun item that never fired (L13) | `[game] gat_gun`, Port Options page 3 | run "gat 1": three shots land |
| ATR, an item nobody could get, and its mine (L12) | `[game] atr_item`, page 3 "ATR Item" | runs "atr 17" (pick-up) and "atr 27" (the mine on an enemy) |
| Top-down camera, `Do_mode_LikeLoaded` (L16) | `[game] top_down`, page 3 "Camera : Top-Down" | run "topdown 1" |
| MAP20, the hidden developers' portrait gallery (L1) | page 3 "Gallery : Next New Game" | runs "map20 1"–"3", "gallery 1"–"3" |
| Level start kit (L14: a game started on a later level through the hidden chooser gets that level's own item kit) | `[game] level_kit`, on by default, page 4 | run "kit 1" |
| Alt + S screenshot key (L19) | patch `screenshots`, always on | run "shots 4" |

## 3. How to use what is new

* **Port Options page 4, "New & More"**: Scares (New), Progression (New), Parry & Dodge (New),
  Manche (Recreated) : Off / Ignatius / Crowley, Level Start Kit. Page 3 holds the restored items, the
  camera and the gallery.
* **Manche Tube**: build its files once with
  `.venv\Scripts\python.exe -I tools\port\manche_tube.py`, then pick the row and start a new game.
* **Crowley**: build with `tools\port\manche_tube.py --hero crowley`, then choose "Crowley" on
  the same row (Enter cycles Off → Ignatius → Crowley) and start a new game.
* **Parry**: tap Block just before a blow lands. **Dodge**: side jump or back jump as the blow comes.

## 4. How the new content is marked

The brief asks that anything recreated be clearly marked in `docs/` and in the game.
* **In `docs/`**: `MANCHE_TUBE.md`, `EXTRA_CHARACTERS.md`, `SCARES.md` and `PROGRESSION.md` all open
  by saying the content is new and not from any 1997 release.
* **In the game** (CONFIRMED by runs):
  * the level is named "Manche Tube (Recreated)";
  * its loading picture says it is a recreated level and new content for this port;
  * Crowley's loading picture says "a recreated character";
  * the Port Options rows carry "(New)" or "(Recreated)";
  * the title menu's **Extras** page lists "Recreated Content : Manche Tube Level, Crowley As
    Hero" (added after the first version of this report; run "extras 6").

## 5. Findings on the way (CONFIRMED)

* **Upgrades are picked up only while they are drawn.** `GT_RecupUpgrade` searches `peopledisp`
  (0x8E8600), the characters drawn this frame. It works only out of fight mode, where Strike
  tries vials first.
* **Creature heroes.** Every level has a third file set for its monster (the Play Monster cheat).
  * Crowley's model has no collision spheres, so blows never touched him. The port adds a
    distance test for him.
  * He has only 10 animations, and none for being hit, falling or dying, so he borrows Pepys's.
  * His stick does no damage: the game's own damage table gives CHC 0.
  * His camera and HUD needed no change.
* **The game's half-made scares are used up.** Only two prop characters exist in the game, and
  only one staged object has no trigger.

## 6. Not done, and why

| Item | Why | What it would take |
|---|---|---|
| The parry riposte, seen in a run | Keys pressed on a timer never landed a hit within 1.5 s of a parry: 7 parries in runs "parry 7"–"10", the nearest hit 3.4 s later. HYPOTHESIS: the guard pose uses up the window | A hand test. If a player can't land it either, start the 1.5 s when the guard drops instead of at the parry |
| More scare events | The 1997 data has nothing else half-made | New events from the same parts: a free camera-shot slot (4–8), a step sector and a sleeping creature |
| Nadia's or other creatures as heroes elsewhere | Each needs its moves mapped and borrowed animations, as for Crowley; and a creature model under the hero's tree crashes the drawing (`AddPrim` "Bad prim") outside set 1 | Per character, as `EXTRA_CHARACTERS.md` §5–7 |
| A larger Manche Tube | The current plan is a short tunnel with three versions confirmed | More plan text in `manche_tube.py`, the user's call |
| The other three cut heroes of the 1997 plan | Nothing of them survives, not even names (L5) | Not possible as restoration. Only new characters, like Crowley |

Still to test by hand: the riposte; the progression's steeper damage in normal play (it is
confirmed only by a log line); dodging in a real fight.

## 7. Next

All four Phase 5 tasks have reached the point the brief asks for. The two small follow-ups of the
first version of this report are done (the Extras lines and the Crowley choice on the Manche
row, runs "extras 6", "manchrow 3", "manchrow 4"). Left: the hand tests in section 6, and the
riposte window if a hand test shows it cannot be used.
