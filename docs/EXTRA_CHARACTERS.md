# Extra playable characters: a study (Phase 5 task 4, second half)

> Any character made playable here would be **new content for this port**, not restored content.
> No cut playable character survives in any release ([UNUSED_CONTENT.md](UNUSED_CONTENT.md)).
> **Status (2026-12-14): Crowley is playable in the recreated Manche Tube (set 1, `[game]
> manche_hero=1`, runs "hit 12"-"hit 19"): he is drawn with his own body, walks, turns, throws his
> stick (it knocks creatures down; the game's own damage table makes it harmless), is hit, falls,
> gets up and dies, with Pepys's hit and death animations (section 7).** Nothing of it is on by
> default.
> The prototype's files are not built unless asked for.

Labels: **CONFIRMED** = verified in the data, the code or a run; **HYPOTHESIS** = not yet verified.

## 1. What the engine already does: three heroes per level (CONFIRMED)

Every level has three file sets, one per player character:

| Set | Files | Hero |
|---|---|---|
| 1 | `.001`–`.004` | Ignatius |
| 2 | `.005`–`.008` | Nadia |
| 3 | `.009`–`.012` | that level's monster, the **"Play Monster"** cheat |

`build_filename_cd` (0x4207D0) picks the set:
* **Set 3** when game flag word 1 has 0x1000 (the cheat), no demo is playing, and the level table's
  monster byte (entry +4) is not 38 ("none").
* **Set 2** when Nadia was chosen (0x8F09BE ≠ 0).
* **Set 1** otherwise.

The monster per map (from the level table, NC.EXE 0x4B61BC):

| Map | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 19 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Type | 14 Insect | 8 Werewolf | 9 Rat | 11 Docker | 20 Pepys | 4 Zombie | 15 Faceless | 10 Spider | 8 | 16 Hellhound | 12 Gargoyle | 20 | 17 Banshee | 14 | 8 | 20 |

So 11 creature types are playable in the release. **Never playable:**
* Crowley (6), Jose (5), Yeti (7), the Thames creature (13);
* the Boss (18), the Demon (22), the Snake (28), Chelsea (38).

Those are the candidates for "extra playable characters".

## 2. How a set-3 hero differs from a creature (CONFIRMED on the data)

**The record.** In MAP11's set 3, the Pepys hero (character slot 40) and a Pepys creature (slot 2)
have **identical bytes 0x000–0x17F**: the model's node trees (+0x4C, 48 links), the animation
(+0x40), the texture name (+0x2C) and the object links (+0x0C–0x14). The hero differs from 0x180
on, in:
* the current and next node (+0x264 / +0x268: entry 21 of the tree list);
* the start (+0x27C–0x284) and the angles;
* the links +0x2B4 / +0x2B8;
* **+0x2C8 = 0x8001**: bit 1 = hero, bit 0x8000 = "a monster player", which `GT_PlayPerso` and
  `GT_RecupFiole` test;
* +0x2D0 = 0 (no sleep or trigger bits);
* the speeds (+0x2E8 / +0x2EC / +0x2F0) and the body measures (+0x364–0x377), tuned for the
  hero, not the creature's;
* the state words (+0x29C–0x2A8, +0x330, +0x354, +0x36C);
* the type, slot and id (+0x386–0x389: type 0, slot 40).

**Game data.** Of the per-type tables in game data, only two have **row 0 (the hero) replaced by
the monster's row** in every level: the damage records (+0x5958, 52 bytes per type) and the life
records (+0x6110, 8 bytes per type). Found by scanning all 15 levels' sets 1 and 3 for blocks of
1, 2, 4, 8 and 52 bytes. The other differences between the sets are links (the files are laid out
differently) and the monster's own rows, which set 1 leaves empty when the level has no such
creature.

**Animations.** Crowley's list of 48 node trees and his animation slots are as full as the playable
Pepys's (compared slot by slot). Every tree of every hero and creature compared has its mesh.

## 3. The prototype (`tools/port/manche_tube.py --hero NAME`, off by default)

Built from the recreated Manche Tube level ([MANCHE_TUBE.md](MANCHE_TUBE.md)) as map 23. It is
chosen on Port Options page 4: the row "Manche (Recreated)" cycles Off → Ignatius → Crowley
(Crowley offered only when MAP23 is built), and the hero choice is saved as `[game] manche_hero`
(CONFIRMED 2026-12-14, runs "manchrow 3" and "manchrow 4": Crowley chosen in the menu, a new game
loads map 23 and he stands in the tunnel). For tests, `[game] manche_hero=1` with
`[game] manche_tube=2` still arms it at start. The loading picture says "playing as Crowley - a
recreated character", and the title menu's Extras page lists "Crowley As Hero" under "Recreated
Content :".

`make_hero` changes the following:
* the hero's bytes 0x000–0x17F := the donor creature's (MAP1 character 21 = Crowley, or 3 = a
  Pepys as the control);
* +0x264 / +0x268 := tree entry 21;
* +0x364–0x377 := the creature's;
* +0x2C8 |= 0x8000;
* the hero's damage and life rows := the creature's (row 0, or row 1 for Nadia's set).

| Run | Hero | Result |
|---|---|---|
| hero 1 | Crowley | **loads and is drawn as Crowley** (his model, the caption picture), but stands in one pose; Up moves him a little, Strike does nothing visible |
| hero 2 | a Pepys (control) | walks (790 units in a second), then the game **crashes** in `GT_IsEnmyCollide` at 0x415F58, reading +6 of a node's mesh link while an enemy checks its blows against the hero's 48 node trees |
| hero 3 | a Pepys, with every field from 0x180 on (but start, links, sector, slot) taken from MAP4 set 3's Pepys hero | stops at the first frame: "Bad prim in addprim (0)" |

All three were run with the ini and registry restored and compared identical afterwards (Strike
rebound to X for the runs).

**What this shows.**
* The hero record and the two type rows are not all a set-3 hero needs: something else in Kalisto's
  set 3 makes a creature hero work. **HYPOTHESIS**: the hero goes through a loader or set-up path
  of its own, one that fixes or builds data for the hero's trees which a creature never needs (the
  crash reads a mesh link that looks unfixed, although every tree in the file has a mesh).
* Run 3 shows the state words are tied to the rest of the set: copying them from another level
  breaks drawing.

## 5. Second attempt: on top of a working monster hero (2026-12-14, runs "mon 1"–"mon 11")

**The idea.** In set 3 the hero record is already a working monster player, set up by Kalisto
(MAP1's set 3: a werewolf). `manche_tube.py --hero` changes all three sets, so the Play Monster
cheat (game_pref word 1, 0x1000, poked in the runs) plays Crowley over that record instead of over
Ignatius.

**Found and fixed on the way** (CONFIRMED in code and by the runs):
* **The recreated level never loaded set 3** (run "mon 1": Ignatius with Play Monster on).
  `build_filename_cd` (0x4207D0) chooses set 3 only when it finds the loaded map number in the
  level table, and map 22 / 23 is not there (the search ends on the hidden map-20 entry, monster
  38 = none). Patch `manche_tube`: with Play Monster on, entry 1's map byte reads 22 / 23 during the
  load. Control run "mon 3": the werewolf hero plays the recreated level, strikes (each X: move 5
  asked, move 32 played), killed zombie 14 (803 → 0) and was hit (1927 → 1285; "mon 7").
* **Corrections to section 2**: +0x48 is one link to the **move table** (64 entries of 8 bytes,
  each an animation **name**, "P08ATA02" = type 08, action ATA, number 02; looked up by name in the
  level's 192 animations); +0x4C is the skeleton (48 node links), and +0x264 / +0x268 are the
  reference node set by animation event 0 (so its start value hardly matters). The start node of
  the native set-3 heroes differs by creature (list index 22, 21, 27, 21, 31 in MAP1, 4, 9, 11, 12).
* **Crowley did not strike** ("mon 6", "mon 8"): Strike (and the second attack button) of a monster
  player is move 35 (`GT_PlayPerso` → `GT_SetHeroWeapKick(hero, 0x23)`). The werewolf's 35 is its
  attack `P08ATA02`; Crowley's is the filler `P06OBS01`, his attack `P06ATA02` is move 32. The
  builder copies 32 to 35. Still nothing: `GT_SetHeroWeapKick` needs +0x330 bit 0x8000 ("mon 9":
  never set for Crowley; "mon 10": set for the werewolf at 36 s and after every strike).
* **+0x330 bit 0x8000 comes from animation event 63** (`GT_GenObjectMessages`; event 36 clears
  it); `GT_InitPersoAnim` sets +0x330 from the animation's flags (+0x10) without it. **Every
  animation of the playable werewolf has event 63** (idle at frame 1, runs at 4, attacks at their
  end); **none of Crowley's has**: a creature never made playable lacks the "player may act again"
  marks. The builder adds event 63 to the ten animations of Crowley's move table (idles and runs at
  frame 1, the attack at its end): an animation record holds its event count at +0x0A and a link to
  its events at +0x1C (fixed by the loader, `add_lffcd_file_ANM`), so the longer lists go at the
  end of .004. Run "mon 11": **X starts move 32, Crowley's attack** (the first time a strike of his
  as the hero).
* **His attack is a throw**: `P06ATA02` has event 26, "throw the item in hand" (for a creature its
  kind, Crowley's stick 5; for the hero the selected inventory item). At the second X the game
  stopped: access violation at 0x444E6C in `set_anm_obj_disp` (the animated objects) (HYPOTHESIS:
  the hero's thrown item, the pistol, drawn from Crowley's hand node 23). Crowley's animations are
  idles (`OBS`), runs (`COU`, from *courir*) and this throw; **he has no melee blow**.

**The throw, fixed** (runs "thr 1"–"thr 9", CONFIRMED): the crash was the hero's half of event 26:
`GT_PersoActFiole` (0x43FAF0) throws the hero's *selected item* (+0x3A1, 0 here: no object for
kind 0, then the null pointer in `set_anm_obj_disp`). Patch `manche_tube` now sends a monster
player's throw (+0x2C8 bits 1 and 0x8000) to the kind its own animation's event 26 names (5,
Crowley's stick), spends nothing, and gives the object a creature's speed (`add_new_anm_obj`
multiplies it by 4 only for creatures; at the hero's speed the stick landed behind him, "thr 7").
With it the stick flies about 650 units and explodes ("thr 8" trace: hero at z 8,850, blast at
9,504). Creatures in the blast are thrown down (state 13, then 14); **their health does not
change: byte 30 (CHC) of the damage table is 0 for every type in every set of MAP1**, so the blast
was made to knock down, not to hurt (it is the same when Crowley throws it at Ignatius). "thr 9":
120 s of walking and 30 throws, zombies knocked down 10 times, no crash. Not done: no damage
(giving the stick some would be invention, not restoration), no limit on throws.

Also seen: walking (about 1,070 units in 4 s), turning, no crash in 100 s while not attacking
("mon 4", "mon 5"); the zombies did not attack him in these runs.

**Correction (runs "hit 4", "hit 5")**: in all the "mon" and "thr" runs the hero was drawn with the
**werewolf's body** playing Crowley's animations, not with Crowley's (the pictures match the
control werewolf of "mon 7"). The hero keeps his type (+0x388 = 0), and his 3D tree is the first
of his type in the tree table (game data +0x1D4, 38 types x 4 links of 8 bytes;
`init_all_ingame`: hero +0x20 := that entry); in set 3, type 0 is the werewolf. See section 7.

## 7. Getting hit, falling and dying (2026-12-14, runs "hit 1"-"hit 19")

**Crowley's body as the hero.** Three tries in set 3 crashed (Bad prim in `AddPrim`, 0x44F182,
from `set_perso0_prim`, the hero's draw routine): type 0 given Crowley's tree link ("hit 6"; the
link was also converted twice, being listed twice), the two links swapped ("hit 7"), the hero's
type set to 6 ("hit 8"; the same in set 1, "hit 11"). What works is the first prototype's way:
**set 1, hero type 0** (Ignatius's tree in the table), and Crowley's record (bytes 0-0x17F, his
bone links) in the hero: he is drawn with his own body ("hit 12", CONFIRMED by the pictures;
HYPOTHESIS: Ignatius's hero tree is built for swapping body parts by bone link, a creature's is
not). So `manche_hero=1` now plays set 1, and the `manche_tube` patch keeps Play Monster's set 3
for map 22 only. Everything of section 5 works there too (the ready events, move 35, the throw:
"hit 12" knocks a zombie down twice).

**Why Crowley is never hit, and what the port does about it** (CONFIRMED in code and by runs):
* An enemy's blow is tested by `GT_IsEnmyCollide` (0x415C10): its weapon spheres against the
  target's per-bone collision spheres (bone +0x3C, the count at mesh +6). **Crowley's model has
  none** ("hit 17": 36 bones, 0 spheres; Ignatius 22, a zombie about 20). In "hit 16" a zombie
  stood in front of him with its blow live (+0x2CC bit 0x20) and nothing landed.
* `GT_PersoTouchePerso` (0x4222F0, which applies every hit) also returns at once for a victim of
  type 6. With the hero kept at type 0 this test does not apply.
* The patch: GT_PersoAct's call of `GT_IsEnmyCollide` (0x43FC4A) goes through `enemy_blow`. After
  the game's own test, if the target is a monster player (+0x2C8 bits 1 and 0x8000) without
  spheres, a blow lands within 280 units and 0xCF in height: `GT_PersoTouchePerso` is called as
  `GT_IsEnmyCollide` calls it (ecx the hit point, edx the victim; the attacker, the touched sphere,
  the cut result, 0 and the blow number by the enemy's action on the stack; `ret 0x14`), and the
  blow is spent (+0x2C8 & 0xF7FFFFF9). The enemy's striking part gives the hit point.
* **The animations**: Crowley has no hit, fall or death animation in any level of the PC game (his
  20 animations, over MAP1, 4, 5, 8, 11, 12, 14, are idles, runs, throws and story poses; a text
  search of the extracted console data found none either, HYPOTHESIS for data still packed). The
  builder gives him **Pepys's**, the other human of MAP1, at the move numbers of Pepys's own set-3
  hero (MAP4.011): 15 `P20CHU01` (fall), 16 `P20REL02` (get up), 17 `P20MOR02` (death), 21
  `P20KOO03`, 24 `P20TET01`, 29 `P20LOK05`, 36 `P20TOU03`, 37 `P20TOU02`. They keep their own
  events (a playable creature's: "ready" only where Pepys has it).

**Run "hit 18"** (Crowley put next to zombie 2, left alone): 12 hits in 45 s, 321 health each
(4,096 → 0: Crowley's own damage and life rows); each hit plays move 36, then the fall (15) and the
get-up (16); at 0, move 17, the death: he lies in his blood under the game's death camera
(pictures); at 104.8 s he is back at 4,096 (a life spent, the level again). "hit 19": 120 s with
throws and hits, no crash.

**Not done**: the hit test is a distance test, not his body's shape (a blow from behind a wall
corner within 280 units lands); the head cut (24) and knock-out (21) moves are mapped but not seen
in a run; Pepys's animations fit Crowley's skeleton by eye, not checked bone by bone.

## 6. What it would take now

1. ~~The throw~~ (done above; it knocks down, does no damage).
2. ~~Being hit, falling, dying~~ (done, section 7). ~~The camera, the HUD~~: checked, nothing to
   fix (runs "cam 0", "cam 1", "item 1", 2026-12-14, CONFIRMED):
   * **Camera**: the follow camera has no per-type setting (`Seb_RunCam`: the distance is the gap
     to a point 250 units ahead + 300). Standing at the start its eased distance (0x8E7858) is 409
     with Ignatius and 434 with Crowley, and the pictures frame both alike; Crowley is a little
     taller. An earlier comparison that looked closer was Ignatius after walking away.
   * **HUD**: the item box shows Ignatius's inventory, and that is right: a monster player's
     controls still call `GT_TestUseBoardItem` (`GT_PlayPerso`, as in Kalisto's own Play Monster,
     whose werewolf shows the same box), and Use Item (Enter) works for Crowley: the item changes
     and a shot or blast hits the zombie in front of him ("item 1", 45.2 s, pictures). The life bar
     shows his own life (4,096 = full).
3. A creature with melee blows would be simpler: of MAP1's characters only those (types 4, 6, 11,
   and the others placed) are available to the recreated level; the werewolf, zombie and docker
   are already playable in their own levels.

## 4. What it would take (2026-12-13, before section 5)

1. Find the hero's own load path: who reads game data +0 (the hero link) besides
   `add_lffcd_file_Perso`, and what `load_level` sets up for the hero (the HUD, the camera, the
   weapon objects +0x0C–0x14, the tree entries +0x264–0x274 that `GT_IsEnmyCollide` reads as the
   attacker's weapon trees).
2. Read the crash in run "hero 2" in memory: which tree entry, and whether its link was fixed.
3. Then a field-by-field bisection between run 1's and run 3's records, about ten groups of fields,
   one short run each.

This is days of work with an uncertain end. A playable new character is possible in principle,
because the engine already plays 11 creature types through the same mechanism. It is not done.
The Manche Tube level (task 4's first half) does not depend on it.
