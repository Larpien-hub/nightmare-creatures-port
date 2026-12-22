# Combat: life, damage, blocking and cutting in every version

Phase 2 check "combat and difficulty numbers per version" (2026-12-06). Sources: the PC program's
own routine names (Ghidra and the COFF symbols of `NC.EXE`), the twins of those routines in the four
PS1 programs and the N64 (matched by fingerprints, then read), and the per-type tables of every
level set of all six versions, read with [tools/engine/combat.py](../../tools/engine/combat.py)
and shown by [tools/viewers/combat.html](../../tools/viewers/combat.html). Labels: **CONFIRMED in
code** (the routines were read), **CONFIRMED as data** (every level set compared), **HYPOTHESIS**
(a reading still to test). Nothing was run: how fights *feel* is for the Phase 3 captures.

Short version: **the PC, Europe, Germany and Japan have the same numbers in all 59 level sets**.
The **USA** has an older tuning in a few records, and the **N64** reads four bytes as
"this works on it" switches and changes the balance of six creatures. The formulas are the same
in all six programs, apart from three rule changes in the code (Easy in the USA and Japan, Japan's
fix for the "Cut Body" cheat). Three bugs are new: B36 and B37 in all six programs, B38 on the
main line ([../BUG_LIST.md](../BUG_LIST.md)).

## 1. Where the numbers are

| Version | File | Damage records | Life records |
|---|---|---|---|
| PC, PS1 | each level set's `game_data` (MAPn.003 / .007 / .011 = sets 1, 2, 3: Ignatius, Nadia, Play Monster); the USA's older layout is converted first | +0x5958: 52 bytes × 38 types (PC RAM 0x8EFE98) | +0x6110: 8 bytes × 38 types (PC RAM 0x8F0650) |
| N64 | each level set's structure file (its last cartridge file, RAM 0x800B4B70) | +0x1F74: 53 bytes × 39 types | +0x2788: 8 bytes × 39 types, 16-bit fields big-endian |

* A level set fills only the rows of the types it contains. **Every enemy type has one record,
  the same in every level** (CONFIRMED as data in all six versions; exceptions in the USA, section
  7). The hero rows change per set.
* **Row 0 of a Play Monster set is an exact copy of the played monster's record**: 11 such sets in
  every version, each equal to a creature's record of the same version (CONFIRMED as data). That
  is how a played Werewolf gets the Werewolf's life and blows.
* The N64 names its sets by the character played: 0 Ignatius, 1 Nadia, any other number the
  monster type of a Play Monster set (level 1 / character 8 = MAP1 played as the Werewolf). Its
  level numbers are the PC's MAP numbers: all 16 Play Monster levels play the same monster under
  the same number (CONFIRMED as data), and the creature lists agree apart from the demons (7.3).

## 2. The life record (8 bytes)

| Byte | Meaning | Read by |
|---|---|---|
| 0 | **life**: 255 = 4,096 internal points (points = life × 4,096 / 255, truncated; halved while the character's flag +0x2CC 0x400 is set) | `GT_SetPersoLive` (fills and refills, capped at the maximum), `set_board_live_regl` (life bar), `GT_AnimPersoWait` (below 30 % for 2,000 time units: another idle animation, HYPOTHESIS: a hurt stance) |
| 1 | not seen read | – |
| 2 | **burn time**: napalm sets the life to 0 (it kills outright) and copies this byte into the burning timer (+0x39F) | `GT_SetPeopleBurned` |
| 3 | a run-time counter: each block test steps it through the fixed 256-byte random table `_randtab` (0x4BA630), so all characters of a type share one sequence | `GT_IsPeopleAble_Protection` |
| 4–5 | **splash size** in water (256 for most, 600 for the Thames creature) | `set_perso_water` → `GT_SetPloufWater` |
| 6–7 | **block chance** out of 256: the character blocks when the next random byte is below it | `GT_IsPeopleAble_Protection` |

Blocking in detail (`GT_IsPeopleAble_Protection`, CONFIRMED in code): a character that has lost
body part 6 or 7 cannot block, except types 13, 17, 21, 22 and 28 (the N64 adds 38); a Zombie that
has lost part 1 cannot block; nothing blocks while flag +0x2CC 0x400 is set. The Thames creature
(13), the Demon (22) and the Banshee (17) never block at all, whatever their byte
(`GT_PeopleDo_Protection`). HYPOTHESIS: parts 6 and 7 are the arms.

## 3. Attack numbers: what each byte of the damage record is for

Every hit carries an "attack number"; the damage records have one byte per number. Where each
number comes from (PC code, CONFIRMED; the console twins pass the same numbers, CONFIRMED in code
for the hero table, the enemy blows and the pistol):

| Number | Source |
|---|---|
| 0 | `GT_RecalPersoFire`: a held character (+0x2C8 0x200, partner at +4) is let go within 300 units, and may lose a limb (parts 1, 4, 5, 3). HYPOTHESIS: a grab move |
| 1–5 | the hero's blows: action (+0x38A) 5, 6, 7, 8 → 1, 2, 3, 4; a second layer (+0x38B) 38 / 39 → 5 |
| 6 | **never produced** (the records still hold values: Ignatius 35) |
| 7–22 | the combos: actions 16–28 → 7–19, 30 → 21, 31 → 22. **20 is never produced**: action 29 is missing (B37). Ignatius's byte 20 is 15, Nadia's 5 |
| 23 | not an attack: a push value (+0x37A = byte 23 × 64 / the hit's byte + 16, at most 64; HYPOTHESIS: how far a hit pushes) and the threshold for the hero's heavy-hit reaction 0x22 |
| 24–26 | vials (`GT_IsPeopleFiole`, effect list 0x926E1C): the EXP, ATR and REP effects test the victim's byte 24, 25 or 26, then all hit as 24 (as 33 when the effect's value is 0) |
| 27 | FRZ: the hit, then `GT_SetPeopleFreezed` |
| 28, 31 | no source found (byte 31 is 0 in every record of every version) |
| 29 | never read on the PC (90 in nearly every record); the N64's napalm switch (section 7) |
| 30 | CHC |
| 32 | the pistol (`GT_SetHeroFire`; also hero action 32) |
| 33 | hero action 35; a vial effect of value 0 |
| 34–38 | enemy blows (`GT_IsEnmyCollide`): action 6 → 35, 7 → 36, 8 → 37, 13 / 14 → 38, any other → 34. The hero's actions 13 / 14 also give 38 |
| 39–51 | objects (`GT_PersoToucheObj`): 39 an object with no owner; 40 fire (`GT_IsPersoToucheObjFire`; 49 in MAP17); 42 other thrown objects and some fire; 43 the Demon's thrown objects; 44 / 46 / 48 / 50 the boss-level objects of MAP15 / 16 / 17 / 18. 45, 47 and 51 not seen produced |
| 41 | forces a knock-down; its source was not traced |
| 52 | N64 only: the CUT vial works on this type |

Action 0 (and any action not in the table) gives attack 0, and `GT_IsHeroCollideEnmy` then skips
the hit. A character with flag +0x2C8 0x8000 in state +0x39B = 0x13 hits as attack 1 (HYPOTHESIS:
the played monster's attack in Play Monster mode).

## 4. The damage formula (`GT_GetSubLiveVal`, PC 0x422600)

Every case ends with × 4,096 / 255, the same scale as the life; each step truncates.

| Who is hit, by whom | Value used | Extra rules |
|---|---|---|
| the hero, by a character | the attacker's byte | in the boss levels (MAP15–18, `game_pref` word 0 & 0x7800000) the hero's **own** byte instead; a trap's blow × 2 |
| the hero, with no attacker | the hero's own byte | attacks 24–32 halved; attack 39 ÷ 3 in Play Monster mode |
| an enemy, with no attacker | its own byte | 0 in MAP16 (word 0 & 0x1000000) |
| an enemy, by an enemy | the attacker's byte | halved, except while the ATO item is active (word 1 & 0x80000000) |
| an enemy, by the hero | the hero's byte × 120 / 140 / 150 % at weapon level 1 / 2 / 3 (attacks 1–23 only; the level is `BoardItem`+2), then × the enemy's own byte / 100 | – |

So in an enemy's row the bytes of the hero's attacks are **percentages** (100 = normal, 0 =
immune, 255 = 2.55 ×), bytes 34–38 the **damage its blows deal**, and 39–51 the damage objects do
to it. In a hero's row bytes 1–33 are the **damage the hero deals**, 34–38 matter only in the boss
levels, and 39–51 are what objects do to the hero. CONFIRMED in code (PC; the N64 twin at
0x8002E1E8 is the same formula; the PS1 twins, below).

Example (PC, computed with the formula, not checked in play): Ignatius's first blow (attack 1,
value 15) at weapon level 0 takes 15 × 100 % → 240 points from a Zombie (1,606 points): 7 hits.
A Demon (642 points) falls in 3, a Hellhound (10 %: 16 points a hit) needs 256, the Boss (0 %)
none. The viewer's "Hits to kill" works any case out.

## 5. What happens on a hit (`GT_PersoTouchePersoPower`, PC 0x422890)

* **Hit sound**: the damage, clamped to 100–300, picks a parameter 800 + 40 × damage for one of
  four random sounds (0x8F1804). Same in all versions (the PS1 writes it as 12,800 − (300 − d) ×
  40). HYPOTHESIS: the parameter is the pitch.
* **Easy**: enemies take double damage, except in the demo modes (word 0 & 0x30) and the boss
  levels (word 0 & 0x7800000). **The USA doubles in the boss levels too** (only the demo test, at
  0x8004EB38–0x8004EB78). CONFIRMED in code.
* Attacks 24–32 knock the victim down.
* **The hit counter** (+0x38C, time of the last counted hit +0x320; N64 +0x3D4 / +0x364) counts hits
  whose attacker is not in a combo (action 16–31). The hero staggers (reaction 10) on the 2nd
  counted hit from the front and is knocked down from behind; an enemy is knocked down by attack
  41 or on its 5th counted hit, except in MAP18. The counter is meant to clear when 1,500 time
  units (1.25 s) pass without a hit, but the code stores the time and then compares it with
  itself, so the test always fails (**B36**: PC 0x422B74–0x422B99; the PS1 and N64 compilers
  removed the dead test, so they behave the same). CONFIRMED in code; what it does in play:
  HYPOTHESIS (hits far apart still add up). In the port the fix is the switch `hit_counter`, off by
  default ([../PROXY.md](../PROXY.md)).
* Byte 23 (above) sets the push and the hero's heavy-hit reaction 0x22 (all versions).
* N64 only: attack 41 also starts a vibration (0x8004702C, effect 10).

## 6. Cutting limbs

* `GT_HeroCutBody` (PC 0x424CC0) refuses a cut: on characters with flag 0x21000000; on Crowley;
  in MAP15 on all but Zombies; in MAP16 on everyone; in MAP18 on all but the Boss's part 1 in
  state 14 with flag 0x8000; on part 0; on part 1 **while the Cut Body cheat is on** (word 0 &
  0x38 = 8); on parts already cut (+0x10C + 2 × part, mask 0x3E00; the USA 0x1F00).
* The final Boss can be cut at part 1 only, and only by attacks for which its own damage byte is
  not 0 (2, 4, 9, 11–14, 17, 22; `GT_IsHeroCollideEnmy` reads its record at the fixed address
  0x8F0240). The same bytes are the only attacks that hurt it.
* **B38**: with the Cut Body cheat on, the part-1 rule also refuses the Boss's only cuttable part.
  Japan (mask 0x4000038) and the N64 skip that rule in MAP18; the PC, Europe, Germany and the USA
  do not. The port does as Japan does (`boss_cut`, [../PROXY.md](../PROXY.md)). CONFIRMED in code; HYPOTHESIS: with the cheat on, the main line's final Boss cannot be
  finished the normal way.
* Which types the hero's blows can cut depends on the weapon level (`GT_IsEnmyCutAble`, PC
  0x424C40), CONFIRMED in code:

  | Weapon level | Types that can be cut |
  |---|---|
  | 0 | Zombie (4) |
  | 1 | + Pepys (20), Demon (22), Rat (9); the N64 also its second demon type (38) |
  | 2 | + Faceless (15), Banshee (17), Werewolf (8) |
  | 3 | + Docker (11), Gargoyle (12), Spider (10) |

* The CUT vial (hero flag +0x2CC 0x2000) makes every hit cut. On the N64 it needs byte 52 ≠ 0
  (0x8001C0D0; 0 for Crowley, the Docker and the Gargoyle).

## 7. The numbers

### 7.1 The main line (PC = Europe = Germany = Japan, CONFIRMED as data)

Heroes: Ignatius 255 life, Nadia 192; both have block value 255. Their attack bytes run from 5
(Nadia's unused attack 20) to 55, pistol 255. Objects with no owner (byte 39) do 80 to them, the
MAP18 objects (byte 50) 10.

| Type | Creature | Life | Block (of 256) | Burn | Blows 34–38 | Takes % of attack 1 | Takes % of the pistol |
|---|---|---:|---:|---:|---|---:|---:|
| 4 | Zombie | 100 | 20 | 14 | 10, 10, 20, 10, 20 | 100 | 255 |
| 5 | Jose | 255 | 255 | 14 | 10, 10, 10, 10, 60 | 30 | 130 |
| 6 | Crowley | 255 | 255 | 14 | 10, 10, 10, 10, 20 | 100 | 80 |
| 7 | Yeti | 255 | 128 | 14 | 10, 10, 10, 10, 60 | 30 | 130 |
| 8 | Werewolf | 120 | 120 | 14 | 20, 15, 20, 10, 20 | 75 | 255 |
| 9 | Rat | 170 | 230 | 14 | 30, 40, 10, 20, 20 | 50 | 80 |
| 10 | Spider | 250 | 255 | 14 | 10, 20, 20, 40, 20 | 40 | 80 |
| 11 | Docker | 255 | 250 | 14 | 10, 20, 10, 10, 30 | 30 | 130 |
| 12 | Gargoyle | 190 | 230 | 14 | 20, 30, 40, 40, 40 | 40 | 80 |
| 13 | Thames creature (splash 600) | 120 | 50 (never blocks) | 3 | 20, 20, 20, 20, 20 | 100 | 255 |
| 14 | Insect | 130 | 255 | 30 | 10, 15, 20, 10, 40 | 100 | 255 |
| 15 | Faceless | 204 | 255 | 14 | 10, 20, 30, 40, 20 | 20 | 80 |
| 16 | Hellhound | 255 | 255 | 14 | 40, 40, 40, 60, 50 | 10 | 80 |
| 17 | Banshee | 150 | 0 | 30 | 20, 30, 25, 30, 40 | 100 | 255 |
| 18 | Boss | 255 | 255 | 14 | 10, 10, 10, 10, 20 | 0 | 0 |
| 20 | Pepys | 255 | 255 | 14 | 20, 30, 40, 20, 50 | 100 | 80 |
| 22 | Demon | 40 | 0 | 7 | 10, 10, 10, 10, 20 | 100 | 80 |
| 28 | Snake | 80 | 255 | 14 | 40, 40, 40, 40, 40 | 50 | 80 |
| 37 | (no PC name; the N64's "Demon"), MAP18 | 200 | 255 | 7 | 10, 10, 10, 10, 20 | 100 | 80 |

Splash 256 unless noted. The full records are in your copy: `combat.py record TYPE`.

### 7.2 PS1 USA (CONFIRMED as data)

| What | USA | Main line |
|---|---|---|
| Ignatius, byte 39 (objects with no owner), all levels | 100 | 80 |
| Ignatius, byte 17 (combo action 26), MAP7, 9, 11, 12, 13, 14, 18, 19 | 25 | 55 |
| Nadia, byte 17 (combo action 26), the other levels | 55 | 45 |
| Nadia, byte 22 (combo action 31), MAP7, 9, 11, 12, 13, 14, 18, 19 | 25 | 55 |
| Nadia, byte 50 (MAP18 objects), all levels | 50 | 10 |
| Gargoyle life / block, in MAP0 (all sets) and the Play Monster sets of MAP7, 10, 12, 19 | 230 / 255 | 190 / 230 |
| Thames creature, byte 30 (CHC) | 0 | 255 |
| Snake life (MAP15) | 160 | 80 |
| MAP6 Play Monster | the Demon's record | the Faceless's |

So the USA tunes the heroes per level (a weaker combo in eight levels) and makes the MAP0
Gargoyle tougher; the main line evened these out. HYPOTHESIS: older tuning, like the rest of the
USA program, which was built from an older snapshot of the code ([versions.md](versions.md)).

### 7.3 N64 (CONFIRMED as data; the switch meanings CONFIRMED in code)

* **Four switch bytes**, where 0 means "does not work on this type":

  | Byte | Switch | 0 for |
  |---|---|---|
  | 26 | the repellent (REP) works (0x8003075C, after the word-1 0x800 test at 0x80030EA0) | Crowley, Thames creature, Insect, Faceless, Banshee, the second demon (38) |
  | 27 | the freeze works (it is also the FRZ damage, as on the PC) | Crowley, Hellhound, Boss |
  | 29 | napalm works (read in six routines, 0x8002D4D0 … 0x8004DB20; 90 elsewhere, 255 for the Zombie) | Crowley, Thames creature, Hellhound, Boss, both demons (22, 38) |
  | 52 | the CUT vial works (new byte, 0x8001C0D0) | Crowley, Docker, Gargoyle |

  On the PC, byte 26 is 0 everywhere (its only reader sits in an effect that never reaches it,
  [items.md](items.md)) and byte 29 is never read; the PC refuses the freeze to hounds and demons
  in code instead.
* **Balance changes**: the pistol (byte 32) does nothing to the Zombie, Crowley, the Docker and the
  Gargoyle (they are still knocked down, attack 32 being one of 24–32); byte 0 (the hold release)
  is 0 for the same four and 17 (34) for the Hellhound; Crowley also takes nothing from the EXP
  blast, the freeze, bytes 28 and 33; both heroes' byte 50 is 30 (10): MAP18's objects hit them 3 ×
  as hard.
* **The demons**: the N64 keeps type 22 only in level 0 and uses **type 38** for the demons of five
  later levels. Its record is the Demon's, except the REP switch (0: the later demons cannot be
  repelled). The code treats 38 as a demon too (it can be cut from weapon level 1, it skips the
  limb test for blocking).
* Life values, blows and percentages are otherwise the main line's.

## 8. Code differences

| Program | Combat code | Status |
|---|---|---|
| Europe, Germany | the main line (Germany = Europe) | CONFIRMED in code |
| USA | Easy doubles enemy damage in the boss levels too; no ÷ 3 for attack 39 in Play Monster mode; limb mask 0x1F00 (an older part-state layout); otherwise the same formulas, upgrades, ATO and boss rules | CONFIRMED in code |
| Japan | Easy also **halves the damage the hero takes** (`GT_GetSubLiveVal`) and **halves the block chance of all 38 types at level start**, outside the demos (`game_main_loop_init`, 0x8006EF58–0x8006EF8C: bytes 6–7 of each life record); the Cut Body cheat's part-1 rule skipped in MAP18 (B38 fixed) | CONFIRMED in code |
| N64 | twins of the main line (`GT_GetSubLiveVal` 0x8002E1E8, `GT_PersoTouchePersoPower` 0x8002E530) plus the vibration on attack 41, the switch bytes, type 38 in the cutting and blocking rules, and Japan's Cut Body fix (0x80031F34); none of Japan's Easy additions | CONFIRMED in code |

Japan's level-start halving answers the open question in [versions.md](versions.md) and
[options.md](options.md) ("one value of each of 38 character types is halved"): it is the block
chance. On Easy, Japan's creatures block half as often. Whether the hero's own value (255) is used
anywhere, so that the halving would also touch the hero, was not checked.

## 9. Combos and the action-29 slip (B37)

The combo table `_Enchaine` (PC 0x4BB190; 2 heroes × 18 entries × 20 bytes: from action,
alternative from action (65534 = none), button mask (32-bit), a second mask (meaning open),
resulting action, …) is identical in the PC and the four PS1 programs (CONFIRMED as data). The
N64's is the same except one of Nadia's inputs (entry 12, action 24 → 28: mask 0x1000 instead
of 0x4000 plus 0x4000; CONFIRMED as data, effect HYPOTHESIS).

Entry 10 of both heroes turns the first or second blow (actions 5 / 6) plus Cross (0x4000, the kick,
[controls.md](controls.md)) into **action 29**, and two more entries chain on from 29. But the
table that turns actions into attack numbers (24 pairs) lists **action 28 twice** (→ 19 and →
20) and **29 never**, so action 29 gives attack 0 and hits no character; objects can still break.
By the pattern, 29 → 20 was meant (attack 20 is never produced; its bytes are set). The PS1 and
N64 programs copy the same 24 pairs from their data into a local array (PS1 0x80018548, N64
0x80000858) and search it the same way, with no special case: **the same slip in all six
programs** (CONFIRMED in code and data). Fix: one byte (the second "28" → 29); in the port as the
switch `combo_29`, off by default ([../PROXY.md](../PROXY.md)).

## 10. Unused

* Attacks 6 and 20 are never produced, though every record has bytes for them (CONFIRMED in code).
* Byte 31 is 0 in every record; no source found for byte 28; bytes 45, 47 and 51 not seen produced.
* PC: byte 29 is never read (the N64 made it the napalm switch); the REP ring's damage test is
  never reached (known, [items.md](items.md)).

## 11. For the port

* **Base: the main-line numbers** (they are the PC's own data; nothing to convert). B36, B37 and
  B38 are small code or data patches: compare the hit time with the *previous* time (B36), one
  table byte (B37), Japan's mask (B38).
* **Japan's Easy** (half damage to the hero, half the enemies' blocks) is a ready assist design
  (FEATURE_MATRIX section 9).
* **The N64's balance** (the switch bytes, the pistol-proof Zombies, Crowley's immunities) and the
  **USA's per-level tuning** are a different game feel: options at most, a Phase 4 decision. The
  switch bytes would need the N64's extra code (four tests), not only data.

## 12. Open

* The source of attack 41 (forced knock-down) and of bytes 28, 45, 47 and 51; byte 1 of the life
  record; what flag +0x2CC 0x400 is (it halves the life and stops blocking).
* Which row a vial hit uses (the thrower's or the victim's own).
* Whether the hit counter (B36) is cleared somewhere else, for example after the reaction.
* How fights feel in each version, and Japan's Easy blocking, in an emulator (Phase 3).

## Tool

`tools/engine/combat.py`: `types`, `record`, `diff`, `hits` and `export` (see its docstring).
`tools/viewers/combat.html`: life and block per type, every damage byte as a heatmap with the
differences from the PC ringed, a hits-to-kill calculator for both directions (weapon level,
Easy, boss level), and the list of differences. Both read your own copies; the export goes to the
git-ignored `work/viewers/combat/`.
