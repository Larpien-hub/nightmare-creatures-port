# Phase 7 report (2026-12-14)

Labels as everywhere in `docs/`:
* **CONFIRMED**: in code, as data, or by running the game;
* **HYPOTHESIS**: a reading still to check.

"By running" means the real `NC.EXE` 1.0 on this PC with our `WINMM.dll`, driven by
`tools/port/run_game.py` and recorded (`reference/captures/win_iso/`, list in `PC_RUNS.md`). After
every run the test settings file and the game's registry key were restored and compared byte
for byte with the backups taken before it; the files the runs made in the user's Saved Games
folder (`records.ini`, once a save `NIGHTMARE.0`) were deleted, and that folder ended empty.

The user started this phase under the standing approval from Phase 6 and chose each step:
the companion test, two awake creatures, "build it", the Port Options rows, a whole-level run,
the health bar, the revive, and this report. The full study is
[engine/coop.md](engine/coop.md).

## 1. In short

* **Two human players are not possible in this engine without a very large and uncertain effort**
  (the list of every place that assumes one player is CONFIRMED; the size is a HYPOTHESIS). The
  engine has one hero pointer (`game_data`, 97 uses in 43 routines), loads only one hero's model
  and animations, and runs one camera, one HUD and one inventory.
* **Built instead, the brief's own fallback: an AI companion.** It is the first creature to start
  a fight in a level, turned to the hero's side by the port. It fights with the engine's own
  moves and damage, enemies fight it back, it never hurts the hero, it is kept with the hero, it
  can be called, it has its own health bar, and it can get up again.
* **One more patch, `companion`** (the patch table has 50 entries, 49 at the end of Phase 6; it loads but does nothing without
  `[game] companion=1`). One new hook point serves other patches too: `on_play_frame`, once per
  play frame (`records` moved to it).

## 2. What the brief asked, and where it stands

| Brief item | Where it stands |
|---|---|
| 2 humans on one screen, either hero, 2 pads or 2 keyboards | **not done: judged impractical** (coop.md §2–3). The second hero's data is never loaded (the Phase 5 graft loads and draws a character, but it cannot be played), and every hero routine reads one set of globals |
| An AI second player alone | **done, as a creature** (CONFIRMED by runs): it follows (put back on the hero's trail when out of view or too far), fights nearby enemies |
| Passive / Balanced / Aggressive | **done** (`companion_mode`; fight range 1,000 / 2,000 / any in view, leash 1,500 / 2,500 / 4,000). The three ranges are CONFIRMED in code only |
| "Call partner" | **done**: Alt + C, or the pad's Back + Left Shoulder (Alt + C CONFIRMED by a run; the pad in code only) |
| Avoids hazards, picks up items | **not done**: it is a creature; it does what the engine's creature logic does |
| A second human drops in with Start | **not done** (it would need the two-human mode) |
| Revive within a few seconds | **done, as an automatic revive** (CONFIRMED by runs): 0–3 times a level (default 1) the killing blow is skipped and it gets up at full health beside the hero. A revive by the partner's action is not possible: the hero cannot act on a creature |
| A shared camera for two | **not needed** for the companion: it is kept in the hero's view instead (creatures act only on screen, CONFIRMED) |
| Separate health | **done**: its own health and a green bar under the hero's (CONFIRMED by runs) |
| Separate inventory, enemy scaling, team attacks | **not done**: a creature has no inventory; enemies do half damage to it instead of scaling; no team attacks |

## 3. How to use it

* **Port Options page 6**, "Pad & Companion" (from page 5): Companion On / Off, Ally Mode
  Passive / Balanced / Aggressive, Revives 0–3. They save to `ncport.ini` at once; On / Off and
  the mode apply at once, Revives from the next level.
* In play: the first creature to attack joins you. It shows a green bar under yours. **Alt + C**
  (pad: Back + Left Shoulder) brings it to you. If it falls with no revive left, the next
  creature to attack joins.
* `ncport.ini`: `[game] companion`, `companion_mode`, `companion_revives`.

## 4. What the runs showed

* **Creature against creature works in the unmodified engine** (run "comp 12"): a zombie struck
  a werewolf ten times, 1927 → 327 health, with the engine's own blows.
* **Enemies fight it back and leave the hero alone** (run "comp A"): the werewolf hit the
  companion (803 → 563, half damage); the hero took no damage.
* **A tour of Chelsea** (runs "tour 1–5", coop.md §7): the hero moved from group to group and
  onto the exit; the companion fought two werewolves and a zombie, the hero lost a quarter of
  its health without fighting back, and **a real level end** came with the companion on
  (records counted it, First Light unlocked).
* **The health bar** (runs "bar 1–2") and **the revive** (runs "rev 1–3"): revived at 57.6 s at
  full health; with none left, it died and the next creature joined.

## 5. Bugs

Found in the port's own new code and fixed before the commits:
* the companion was put back every frame after a long jump of the hero (tour 3);
* it was left frozen after being moved: its height (+0x2DC) and sector (+0x360) now move with it
  (tour 4);
* a new companion could take a corpse as its target (rev 2);
* the bar showed half at full health (bar 1): creatures in Chelsea start at half their kind's
  maximum.

Seen and left as the engine's own behaviour:
* the once-per-level combo hint (menu 33) pauses the game until the combo is done; Return does
  not close it;
* a dead zombie gets up again by itself (and is an enemy again);
* the creature that kills the companion can be the next to join (first-to-fight rule).

## 6. Not done, and why

| Item | Why | What it would take |
|---|---|---|
| Two humans | One hero record, one set of globals, one hero's data loaded (coop.md §2–3) | A working graft of the second hero (Phase 5) and a second update path; not planned |
| A hero-looking companion | Needs the other hero in memory: the Phase 5 graft draws but does not move | The graft made playable |
| A second human on the companion | Possible in principle (the port reads two pads) but the creature's moves are the AI's: a human would steer a creature, not a hero | A per-creature input path; asked as option 2 in coop.md §8, not chosen |
| Hazards, items, inventory | Creature logic has none of these | Not planned |
| A hand play-through | Scripted key presses cannot play a level; the tour stands in for it | The user playing a level with it on |

Not seen in a run (CONFIRMED in code only): the three modes' ranges side by side, the pad's
call buttons, the hero's blows doing nothing to it, a revive after a death by a trap or a fall,
a legless companion after a revive (HYPOTHESIS: it dies at its next blow).

## 7. Next

Phase 7 is finished as far as this engine allows. Still open across the project: the Phase 5
items in `NOTES.md` (cut content), B48 (closing the window during a film), Linux on a real GPU,
a boss level end with `records`, and a hand play-through with the companion on.
