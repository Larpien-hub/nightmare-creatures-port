# Two players: what the engine assumes (Phase 7 investigation, 2026-12-13)

The brief asks first whether the engine has any second-player or multi-character support, and for
a list of every place that assumes "the player", before anything is changed. This is that list.
Labels: **CONFIRMED** = read in the PC code (`NC.EXE` 1.0, the decompiled program) or the data;
**HYPOTHESIS** = a reading or an estimate still to check.

## 1. Short answer

**There is no second player anywhere in the engine** (CONFIRMED). What exists is general
machinery for many characters (every creature is a `Perso` record run by the same animation,
movement and collision code), and on the consoles a second controller is read but used only for
"any button" tests ([controls.md](controls.md) §6). Everything that makes a character *the
player* hangs off one pointer, `game_data` (0x8EA540, the hero's record): 97 uses in 43 routines,
plus the hero's own fields next to it (0x8EA544–0x8EA66C) and the one-hero state block at
0x9334E0–0x9335B0.

## 2. Every place that assumes one player (CONFIRMED in code)

| Area | Where | What it assumes |
|---|---|---|
| **Level data** | `build_filename_cd` 0x4207D0; [../formats/level-files.md](../formats/level-files.md) | Each level is three complete copies, one per player character (Ignatius, Nadia, the level's monster). **Only one set is loaded**, so the other hero's model, animations and textures are not in memory. Two heroes at once needs a second hero record grafted into the loaded set (the Phase 5 Crowley prototype did a graft: it loads and draws, but is not playable; [../EXTRA_CHARACTERS.md](../EXTRA_CHARACTERS.md)) |
| **The main loop** | `game_main_loop` 0x426610 | Calls `GT_CombatHero`, `GT_PlayPerso` (input → moves), `GT_AnimPerso`, `GT_MoveAnimPerso`, `GT_PersoCol` once, for `game_data` only; every other character goes through `set_people_gestion` / `GT_AllPersoAct` (the creatures' logic) |
| **Input** | `GetControllers` 0x43C990, `GT_PlayPerso` 0x402B20 | One pad value; the PC never fills the second half (controller 2). `GT_PlayPerso` reads it for `game_data`, and its state (0x8EA544, combo timers 0x933504–0x93350E) is global |
| **Enemy AI** | `do_perso_phase_attak`, `do_perso_phase_defend`, `GT_CombatPeople`, `DistCoup` | Creatures choose, approach and strike `game_data`. A second hero would be ignored by every creature |
| **Combat** | `GT_CombatHero` 0x423C30, `GT_GetSubLiveVal` (nine calls), `GT_IsHeroCollideEnmy` | Blows on "the hero" are resolved against `game_data`; the hit counter, adrenaline and combos are one set of globals |
| **Collision** | `GT_GetAllSph`, `GT_IsObjCollidePerso`, `GT_CheckAllPersoCollPerso` | General between characters, but the hero-specific tests name `game_data` |
| **Camera** | `Seb_RunCam` 0x445200 (one call, the hero), `set_camera_mat` | One camera following one character; no rule for two |
| **HUD** | `set_board_live_regl`, `set_board_live_count`, `set_board_cut`, `set_board_show`, `set_board_obj`, `anm_board_live_tex` | One life bar, one item ring, one board state (0x9334E0–0x933560) |
| **Inventory and upgrades** | 0x933500, 0x933564 (counts), 0x9335A8 (kinds had), `set_hero_upgrade`, `GT_DoPickItem` | One inventory and one weapon level |
| **Level scripts** | `GT_GenObjectMessages`, `GT_AddPerso_SectorStack`, `GT_GetPerso_SectorStack` | Triggers, doors and traps react to the hero's sector stack (where the hero has stood) |
| **Level end and death** | `GT_GameFinish` (the hero's sector), `set_end_boss`, `GT_PersoLive` (main loop: the hero dead → game back 2), `GT_RebornHero`, `GT_RebornHeroRepos` | The level ends when the hero reaches the end; the game is lost when the hero's lives are gone; rebirth puts back one hero |
| **Saves** | `CARD_SaveOurGame` / `CARD_LoadOurGame` | One hero, one set of lives, health and items |
| **Effects and odds** | `set_perso0_prim`, `set_trainee_prim`, `GT_ligthtening`, `efx_add_knife`, the boss routines (`do_Jose`, `do_DemonBossCut`, `play_efx_flam_demonboss`) | Trails, lighting and the bosses' attacks aim at or follow `game_data` |
| **Menus and cheats** | `build_menu_prim`, `build_menu_view_map`, `check_cheat_txt`, `set_main_menu` | The map shows one hero; cheats change one hero |

## 3. What full co-op would take (HYPOTHESIS: estimates)

1. **A second hero in memory**: graft the other hero's record, model, animations and textures
   into the loaded level set (the Crowley prototype's path, which still fails at "playable").
2. **A second update path**: run `GT_PlayPerso`, `GT_CombatHero`, the animation and collision
   steps for the second record, with its own copy of every global they use (pad, combo and
   board state). Those routines read the globals directly, so either each is duplicated in the
   DLL or the globals are swapped in and out around a second call (fragile: dozens of fields).
3. **Creatures that see two heroes**: every AI routine that names `game_data` must pick the
   nearer hero (patch each read, about 20 sites).
4. **Damage, rebirth and the end of the level** for two: separate health and lives, a revive
   rule, the level ends when either reaches the end.
5. **A camera for two**: `Seb_RunCam` follows one point; a midpoint with a pull-in rule is new
   code.
6. **A second HUD**: a second life bar and item ring drawn by the port.
7. **Input**: the second pad's state (the port's XInput layer can read two pads; the game reads
   only one pad value).

Each of these is a project the size of a Phase 6 task, and items 1 and 2 are not proven
possible: the graft prototype does not yet play, and the hero routines' globals are not all
known. **Full two-human co-op is judged impractical in the patched engine for now** (HYPOTHESIS
on the size; the list above CONFIRMED).

## 4. Fallback: an AI companion only

The brief's own fallback. A companion could be **a friendly creature-type character** driven by
the engine's own creature logic, with the port deciding its target:
* the record: a creature already in the level's set (no graft needed), or a hero-looking graft
  once that works;
* its behaviour: `GT_AllPersoAct` already moves, animates and fights for every creature; the
  port would point its target at the nearest enemy instead of the hero, and keep it near the
  hero (Passive / Balanced / Aggressive = how far it strays to fight);
* creatures would still attack only the hero (item 3 above), so the companion would be safe:
  it helps, it never needs reviving;
* "call partner": move it next to the hero (the rebirth repositioning code shows how).

What is unknown (HYPOTHESIS): whether a creature can be made to fight other creatures without
breaking the combat code's hero/enemy split, and whether its blows damage creatures (the damage
path is built for creature → hero and hero → creature). A small test (one zombie in Chelsea
made to strike another) would settle it before any design work.

## 5. The companion test (2026-12-13, runs "comp 1"–"comp 8")

The user chose the AI companion test. Patch `companion` (off unless `[game] companion=1`):
* the companion is the **first creature to start a fight** in the level (the first to reach
  `do_perso_phase_attak` 0x416F80; its three calls 0x416BAC, 0x417250, 0x417331 are hooked);
* for that creature only, the ATO bit (`game_pref` word 1, 0x80000000) is set around the call, so
  the engine's own ATO rule picks the nearest *other* creature as its target;
* the engine's search (`GT_GetNearestPeople` 0x4213D0, calls 0x41706A and 0x417085) sees only
  creatures active on screen; when it finds none, the port picks the nearest living creature
  of the slot list;
* `companion=2` (test aid) also wakes that target: the flags 0x1100 cleared, then the engine's
  own `GT_People_Ask_Tree` and `GT_GestionStBy`, as `GT_GestionStBySect` does.
* `companion_sector=N,...` (test aid, runs "comp 11"–"comp 12"): the wake test in
  `GT_GestionStBySect` (its call of `GT_IsPersoOnSector` at 0x4413CC) also passes for these
  sectors, so creatures wake in the engine's own way without the hero going there.

**How creatures wake (CONFIRMED in code and by the runs).** A creature with +0x2D0 bit 0x100
waits; each frame `GT_GestionStBySect` compares the hero's sector number (hero +0x360, the map's
sector record number: 513 at Chelsea's start) with the creature's list at +0x2B8 (a count, then
sector numbers). Some creatures have an empty list (Chelsea's slot 0): something else wakes them.
**Creatures act only while the camera sees them**: `set_people_gestion` sets aside every creature
that `clip_perso_screen` puts off screen. That is why the companion always stopped about 900 units
short, and why woken creatures out of view stood still (runs "comp 5"–"comp 11").

What the runs showed (Chelsea, the hero standing still):

| Question | Answer |
|---|---|
| Can one creature be turned away from the hero? | **Yes, CONFIRMED**: the first zombie (slot 7) joined and the hero took no damage in 75 s (in run 1, where the patch had picked a sleeping creature instead, the hero took four hits in 5 s) |
| Does it go after another creature? | **Yes, CONFIRMED**: it walked about 1,600 units toward the port's pick (a werewolf, then a sleeping zombie) |
| Does it reach and hit it? | **Yes, CONFIRMED (run "comp 12")** when both are in view: the werewolf (slot 2) woken by `companion_sector=733` and its position written ahead of the hero; the companion zombie struck it ten times in 11 s (health 1927 → 327; picture at 46 s: the two fighting in front of the hero). Before that it stopped about 900 units short in every run: the target was off screen, and so frozen |
| Can the port wake a sleeping creature? | **Not usefully**: the flags change as the engine's own wake does (0x130 → 0x10), but the zombie did not move (HYPOTHESIS: it needs the camera or sector state that the hero's arrival brings) |
| Do creature blows hurt creatures? | **Yes, CONFIRMED** (run "comp 12": 160 per blow on the werewolf, as the ATO rule's full damage) |
| Does the companion ever turn on the hero? | **No** in every run. The engine puts the hero back as each creature's target between decisions, so the companion's target flips every frame, but each of its own decisions picks the other creature. The hero's later damage (59–65 s) came from the werewolf, which still hunts the hero (picture at 60 s) |

**What it means.** The core of an AI companion works in the unmodified engine: one creature
can be turned to the hero's side, it fights other creatures with the engine's own moves and
damage, and it leaves the hero alone. What a usable companion still needs (HYPOTHESIS: each a
step of its own):
1. **keep it in view**: it freezes off screen, so it must be kept near the hero (moved next to
   the hero when it falls behind: the "call partner" command, after `GT_RebornHeroRepos`);
2. **follow the hero** when there is nothing to fight (now it stands still);
3. **enemies that fight back**: now they ignore it and go for the hero; patching the enemies'
   own choice (the same routine) to pick the nearer of hero and companion;
4. **its health and death**: a companion that can be hurt needs a health bar and a rule
   (revive, or the next creature to fight joins);
5. **looks**: a creature (zombie, werewolf...) by default; a hero-looking companion needs the
   Phase 5 graft to work first;
6. Passive / Balanced / Aggressive = how far from the hero it goes to fight.

## 6. The companion, built (2026-12-13, runs "comp A"–"comp C")

Patch `companion`, off unless `[game] companion=1` (`[game] companion_mode`: 0 passive, 1
balanced, 2 aggressive). What it does, and how far each part is checked:

| Part | How | Status |
|---|---|---|
| Who | the first creature to start a fight in the level joins; when it falls, the next one to start a fight joins | CONFIRMED (runs; the "next one" rule in code only) |
| Fighting | the engine's ATO targeting for that creature only; nobody beyond the mode's range from the hero (1,000 / 2,000 / any in view) | CONFIRMED (run "comp A": werewolf 1927 → 1127); the modes' ranges in code only |
| Enemies fight back | every other creature's decision runs as it is; then, when the companion is nearer than the hero, it becomes the target | CONFIRMED (run "comp A": the werewolf struck the companion 803 → 563, and **the hero took no damage at all**) |
| Damage | the shared wrapper of the nine `GT_GetSubLiveVal` calls: the hero's blows do nothing to it, enemies do half | enemies' half CONFIRMED (40 a blow after the first); the hero's blows in code only |
| Staying with the hero | a trail of the hero's last 64 places (every 4th frame); out of view for 1 s, or beyond the leash (1,500 / 2,500 / 4,000) and not fighting: put on the newest trail place at least 250 units from the hero, then left 2 s | CONFIRMED (runs "comp A"–"comp C": brought back when the hero turned away; once the hero had moved, it walked back in view by itself) |
| Call partner | Alt + C, or the pad's Back + Left Shoulder: the same placement at once | Alt + C CONFIRMED (run "comp C": in front of the hero after the call); the pad in code only |
| Records | its death is not counted as a kill | in code only |

Limits found (CONFIRMED by the runs):
* the trail holds only places the hero walked, so a companion called while the hero faces a wall
  can land behind the camera, out of view (it is then brought again after 1 s; run "comp C" at
  51 s);
* when the hero stands still the trail is one spot; the companion is then put on the hero, and
  the characters' collision pushes them apart (run "comp A" at 59 s);
* it is a creature (a zombie, a werewolf...): whatever fought first. A hero-looking companion
  needs the Phase 5 graft;
* it does not walk after the hero by itself outside a fight; it is brought along instead.

Not done: a run through a whole level by hand (toured instead, §7).

**The revive** (runs "rev 1–3", 2026-12-14, CONFIRMED): `[game] companion_revives` 0–3 (default 1;
Port Options page 6 "Revives", from the next level) times a level the companion gets up at full
health beside the hero instead of dying. Every death goes through `GT_PersoKilled` (0x421580,
`__thiscall` with one pushed flag, `ret 4`; it sets the health to 0, the flag in +0x2C8 and starts
the fall), called at five places: 0x418383 (`do_Yeti`), 0x422135 (`GT_PersoCutedCheckPlay`, after
a blow: `GT_IsPersoCutedDead` 0x421770 says dead when the health is below 0, the head was hit, the
legs are cut, or by kind rules), 0x422A7C and 0x422A97 (`GT_PersoTouchePersoPower`) and 0x43BA1B
(`set_obj_move`). The five calls are hooked; for the companion with a revive left the kill is not
passed on. Cut limbs stay cut (HYPOTHESIS: a legless companion then dies at its next blow).
* rev 1 (one revive, its health poked to 100 before the werewolf): at 57.6 s "revived (flag
  0x80000; 0 left)", health 803 again, standing beside the hero in the pictures;
* rev 2 (none): "fell", passed on to the engine; the next creature to fight joined at once, and
  it was the werewolf that had killed it (the first-to-fight rule); its first target was the
  corpse. Fixed: the companion's target search skips dead creatures;
* rev 3 (none, with the fix): no corpse target. The dead zombie (slot 7, kind 4) got up again by
  itself 10 s later at full health, now an enemy, and the werewolf fought it: zombies rising is
  the engine's own (the kind-4 rule in `GT_IsPersoCutedDead`, `GT_IsPersoDeadAlive`);
* run "pages rev": page 6 shows "Revives : N"; two presses saved `companion_revives=2`.

**Its health bar** (runs "bar 1–2", 2026-12-14, CONFIRMED): a green bar under the hero's, 90 wide
like the hero's, grey for the health lost; shown while there is a companion. The HUD routine
`set_board_prim` calls `set_board_live_regl` (0x40A7B0) at 0x40B254, 0x40B399, 0x40B41A and
0x40B45A; the hooks run it and then add two flat rectangles (F4, the way `set_board_live_bar`
0x40A480 draws the hero's at x 30–120, y 210–215) at y 219–223. Full health is the kind's maximum
(the byte at 0x8F0650 + kind × 8, × 4,096 / 255), or the health it joined with when that is half
of it or more: Chelsea's slot 7 (kind 4) joins with 803 of 1,606 (why half: HYPOTHESIS, creatures
placed at half health). Run "bar 2": full at 803; 451 at 70 s, the bar 56 % green.

Port Options page 6, "Pad & Companion" (run "pages 6", CONFIRMED): Companion On / Off and Ally
Mode, both at once. The companion's hooks are in whenever the patch line is; without
`[game] companion=1` they pass everything through.

## 7. A tour of Chelsea (2026-12-13, runs "tour 1"–"tour 5")

A real play-through cannot be scripted with fixed key presses, so the runs **tour** the first
level: the hero is put (x, z written) on the wake sector of each creature group in turn, about
14 s each, without fighting back, and finally on the level's exit. Found on the way (CONFIRMED in
code, by logging and by the runs):
* the level ends when the hero's sector (+0x360) is in the list at 0x8EFE58 (count 0x8EFE54;
  Chelsea: sectors 798 and 799 at about 20,300, 25,440); `maphead` (the 36-byte sector records
  in memory) is at the pointer 0x8EA520;
* a character's height is +0x2DC (`GT_GetNearestPeople` skips characters more than 0xD0 apart in
  it, `GT_CalOtPerso` draws by it): moving a character means moving that and its sector (+0x360)
  too, or it stays set aside;
* the once-per-level combo hint (menu 33, on Easy) pauses the game until the combo is done;
  Return does not close it (tours 1–2), so tours 3–5 ran with `[game] combo_hints=2`.

Results:

| | Status |
|---|---|
| A real level end with the companion on | **CONFIRMED** (tours 1–5): menu 6, then the save screens (42, 28) and the next level; `records` logged "level 0 finished" and First Light, the Phase 6 item that had only been seen poked |
| The companion over four groups (stops 1–4) | **CONFIRMED** (tour 5): it fought werewolves 2 and 3 and zombie 5, was hurt 803 → 587, was brought back nine times, never hit the hero; the hero lost 1,042 of 4,096 (tour 4 without the height fix: 2,165) |
| Bring-back flood | **found and fixed** (tour 3): after a long jump every trail place was beyond the leash, and it was put back every frame; now a place within half the leash or the hero's own spot, then 2 s |
| Stops 5–7 | **not valid**: after the long jump to stop 5 the camera stayed at stop 4 (pictures at 95, 105 s), so the hero and the companion were both out of view. A limit of moving the hero by memory, not of the companion |

Not shown: a fall of the companion and the next creature joining; the modes' ranges; the
kind-22 creatures of the last part.

## 8. The question for the user

Full co-op as the brief describes it is not practical in this engine without a very large and
uncertain effort. The options:
1. the **AI companion** fallback (section 4), starting with the one-zombie test;
2. a **limited two-human mode** (a second human controls the companion of option 1, with the
   creature's moves, through the second pad);
3. stop Phase 7 here.
