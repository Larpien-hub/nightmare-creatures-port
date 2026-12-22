# Weapon and power progression (Phase 5, task 3)

The brief: "Weapon and power progression was added at the last minute and is underdeveloped.
Rework weapon and power progression, and add an optional parry/dodge combat mode kept separate
from the original combat so Classic mode stays faithful."

This page first describes the progression as the 1997 game has it, then the plan for the port.
Labels as everywhere: **CONFIRMED** (code, data or a run) / **HYPOTHESIS**.

## 1. How the game does it (CONFIRMED in the PC code and the PC levels, 2026-12-13)

* **One number**: the weapon level, 0 to 3 (`BoardItem` + 2, 0x933502). A fresh game sets it to
  0 (`init_board_val`, only when game_pref word 0 lacks 0x10000); it then carries over from
  level to level and goes into the save.
* **What raises it**: six pick-ups, which are characters of their own (types 30-32 "Bat II-IV",
  Ignatius's staff, in level sets 1 and 3; types 33-35 "Epe II-IV", Nadia's sword, in set 2).
  Square/Strike near one (`GT_RecupUpgrade`, 128 units, within 60°) takes it;
  `GT_RecalPersoUpgrade` then **sets** the level to the pick-up's own number
  (`GT_GetUpgradeNb`: types 30 and 33 → 1, 31 and 34 → 2, 32 and 35 → 3), plays the menu sound
  and shows "Weapon Upgraded" if the number changed, and `set_hero_upgrade` swaps the weapon's
  model parts.
* **Where they are**, in play order (the PC level table at 0x4B61BC; its entries' low byte is
  the MAP file: MAP 0, 1, 15, 2, 3, 4, 5, 8, 10, 9, 16, 6, 11, 7, 12, 13, 17, 14, 19, 18):

  | Level (play order) | MAP | Upgrade |
  |---|---|---|
  | 5 | MAP3 | 1 |
  | 8 | MAP8 | 1 |
  | 9 | MAP10 | 2 |
  | 14 | MAP7 | 2 |
  | 15 | MAP12 | 3 |
  | 18 | MAP14 | 3 |

  Each level is offered **twice**. For a player who took the first of a pair, the second does
  nothing at all (same number: no sound, no message). HYPOTHESIS: the second copy is there for a
  player who missed the first, or for games started later through the level chooser.
* **What a level gives**:
  * damage: the hero's blows (attacks 1-23) × 120 / 140 / 150 % at levels 1 / 2 / 3
    ([engine/combat.md](engine/combat.md) section 4);
  * cutting: which creature types a blow can cut off limbs from (combat.md section 6: level 0
    zombies only, 3 every type);
  * the weapon's look (model parts).
  Nothing else: no more life, no new moves, no item capacity.
* **PS1 Japan** added rewards to each upgrade (+5 to every item carried, a spare life at level
  3); the port already has them as a switch (`japan_upgrades`, Port Options page 2).

So the "underdeveloped" progression is: three small steps of damage (the last only +10 %), each
pick-up placed twice, and the second copy wasted.

## 2. The port's rework (off by default; Classic mode leaves the patch out)

Built 2026-12-13 as the `progression` patch, Port Options page 4 "Progression (New)":
* **Steps that matter** (point 2 below): CONFIRMED, run "prog 1" (Chelsea, weapon level set to
  3 in memory, kicks at the start zombie): the log shows a kick of 15 dealt as 30 (the PC: 22).
  The PC's multiplications are not constants but shift-and-add sequences, so the patch replaces
  the whole block (0x422728-0x42279B) with a call that does either table.
* **No wasted pick-up** (point 1): **CONFIRMED 2026-12-14, run "prog 13"** (Highgate Cemetery by
  the level chooser, weapon level poked to 1, item 1 to 3, the one creature near the level-1
  upgrade sent away, the hero put beside the upgrade on four sides with Strike pressed 8 times
  on each): at 60.0 s the log reads "an upgrade to level 1 at weapon level 1: full health and 5
  more of every item instead", health 3,519 → 4,096, item 1 3 → 8; the pictures show Ignatius
  taking the pole-arm. Why the earlier runs failed: `GT_RecupUpgrade` looks only through
  `peopledisp` (0x8E8600, count 0x4D0C54), the characters drawn this frame. An upgrade moved by
  a poke keeps its old sector and is never drawn (runs "prog 7"-"prog 10"), and even in place it
  is in the list only while the camera shows it (run "prog 12"). So it took several presses.
  The earlier runs, for the record: Runs
  "prog 2"-"prog 5" (Highgate Cemetery and City by the level chooser, weapon level written to
  1, the hero placed beside the upgrade on four sides, Strike on X) did not reach a pick-up:
  * **CONFIRMED in code**: Strike picks up an upgrade only out of fight mode. With an enemy
    near (hero +0x2C8 bit 0x8000) the strike branch of the hero's control routine tries vials
    only (`GT_RecupFiole`), never `GT_RecupUpgrade`. Highgate's upgrade (a standing pole-arm,
    seen in `prog_4`) is guarded: creatures attacked as soon as the hero arrived;
  * City's spot (10048, 23296) took the hero's health to 0 at once (HYPOTHESIS: a fall or water
    below the placed height).
  A test needs the hero to walk in and clear the guards first.
* **The hero tougher per level** (point 3, changed): more health is impossible for Ignatius,
  whose life byte is already 255, the engine's most (combat.md section 7.1), and the bar is
  drawn for that. So instead **the hero takes 90 / 80 / 70 % of every hit** at weapon levels
  1 / 2 / 3: `GT_GetSubLiveVal`'s entry (0x422600) jumps to the port, which runs the routine
  through a trampoline and scales the hero's result; `japan_easy`'s halving stacks on top.
  CONFIRMED, run "prog 6" (Chelsea, weapon level 2, standing still): the zombie's hits 321 →
  257 and 160 → 128 points, the health falling by those amounts.

The plan as first written:

A switch `[game] progression` (0 = as released):
1. **No wasted pick-up**: an upgrade that does not raise the level (already at or above its
   number) gives a reward instead: the hero's life refilled, and Japan's +5 to every item
   carried. Made in `GT_RecalPersoUpgrade`'s "number unchanged" path.
2. **Steps that matter**: the damage steps become 125 / 150 / 200 % (from 120 / 140 / 150), so
   the last upgrade is felt. The three multipliers are constants in `GT_GetSubLiveVal`
   (to locate: three immediate values), changed in place, and back when switched off.
3. **More life with each upgrade** (power progression): the hero's maximum life rises with the
   weapon level (for example +10 % per level), through the life record's maximum. To check
   first how the maximum is stored (combat.md section 2: `GT_SetPersoLive` caps at the
   maximum).

The parry/dodge mode comes after, as its own switch: its design needs the block and side-jump
code read first (open: `docs/engine/controls.md` has the inputs, combat.md section 5 the hit
path).

## 3. Parry and dodge (the `parry` patch, `[game] parry`, off by default)

**How the released game defends (CONFIRMED in code, 2026-12-13):**
* Block (Circle; Left Shift on the PC keyboard) puts the hero in guard, state 3 (Perso +0x38A).
  `GT_PeopleDo_Protection` (0x441760) raises it and answers 1 on the frame it goes up.
* `GT_PersoTouchePerso` (0x4222F0), the routine every blow's touch goes through: against a
  character in guard, **every blow but the heavy ones (attacks 24-32) is stopped outright**: no
  damage, a spark, a sound and a push back. Heavy blows go through a guard. Timing plays no part:
  holding Block is enough.
* Side jumps (L1 / R1; Left Alt with Left / Right) are moves 21 / 22, started by
  `GT_SetHeroProtectionMove` (called at 0x402FDA / 0x402FF1); the back jump (Down in a fight) is
  move 5, started by `GT_SetHeroArriere` (0x4033ED). The move number is Perso +0x39B. In the
  release they only move the hero; a blow that still reaches him lands.

**What the mode adds (port content):**
1. **Parry**: a blow that lands within 0.35 s of the guard going up is parried: even a heavy blow
   is stopped, and the hero's next blow within 1.5 s is a **riposte** at double damage.
2. **Dodge**: for the first 0.45 s of a side jump or the back jump no enemy blow touches the hero.
3. The game tests a blow's touch on every frame of its swing, so a parried or dodged blow would
   still land a frame later (seen in run "parry 1"); that attacker's touches on the hero are
   spent for 0.5 s.

Built as an entry hook on `GT_PersoTouchePerso` (its first 6 bytes run in a trampoline), wrappers
of the five calls above, and the damage hook shared with `progression`.

**Runs "parry 1"-"parry 6"** (Chelsea by a new game, Block rebound to V, the side-jump key to S,
Strike to X, keys pressed on a timer):
* dodge CONFIRMED: "dodged attack 38 (move 21, 40/1200 s into it)" (run 1);
* parry CONFIRMED: "attack 35 parried 120/1200 s after the guard went up" (run 1), "attack 38
  parried 80/1200 s …" and "40/1200 s …" (run 4); after the fix of point 3 the parried blow no
  longer lands a frame later (run 4: the next hits come 0.7 s on, from new swings);
* the riposte: HYPOTHESIS. The hero's blows reach the check (run 5, a test log), but no run had
  one land within 1.5 s of a parry: keys pressed blindly on a timer either kill the start
  zombie quickly or parry nothing. Runs "parry 7"-"parry 10" (2026-12-14, the two start zombies
  given 3,000 or 30,000 health, Block on V and Strike on X in cycles of 0.2-0.3 s, up to 290 s):
  seven parries, the hero's own hits 480 points each and never within 1.5 s of a parry (the
  nearest 3.4 s after). The pictures after a parry (run 10, 180.6 s) show the hero still in his
  guard pose while the zombie recoils and comes back. HYPOTHESIS: with blind key cycles the
  guard pose eats the window; a player who lets go of Block and strikes at once may manage it,
  and if not, the window should open when the guard drops rather than at the parry. To try by
  hand.
