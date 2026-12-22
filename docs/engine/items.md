# Items: the 16 item slots

Found 2026-12-04 in the PC `NC.EXE` (developer names) and checked in the data and the PS1
programs. CONFIRMED = read from the code and checked as stated; what a player sees is HYPOTHESIS
until tried in an emulator.

## How the slots are defined (CONFIRMED)

`init_board_val` calls `set_it_board_defs` once per slot with: slot, object number (the level's
fixed object slots, `.003` 0x814 + 4 × object), use type, the hero's animation for using it, and
the start count. Slot *k* (1–13) uses object 347 + *k*. The selector cycles slots 0–13 only, so
slots 14–16 can never be selected. In the two demo-playback modes (`game_pref & 0x30`,
[game-flags.md](game-flags.md)) slots 2–13 start with 1 each. The flag `game_pref+4`
0x8000 takes the stock from the level file instead (`.003` 0xF4 and 0x110, same page): the
consoles' password checkers set it, the PC never does ([../formats/saves.md](../formats/saves.md)). All three PS1 programs (Europe, USA, Japan) make exactly the same
32 calls (checked 2026-12-04).

Pick-ups are level objects whose 8-letter name (OBJ +0x44) `check_collect_obj` turns into the
slot number ("FIOL" = French *fiole*, vial). The same 15 names are in all four PS1 programs. The
models were looked at in `tools/viewers/models.html` (PC levels).

| Slot | Object | Name | Model (looked at) | Use | What the code does |
|---|---|---|---|---|---|
| 1 | 348 | `FIOL_ATR` | flat emblem picture, 8-frame flip-book | thrown (`P00FIO03`) | a short-lived ground mine, see "ATR" below. **Placed in no level of any version, kept out of the "Unlimited" cheat and the demo stock: nobody can get it** (unused, [../UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L12) |
| 2 | 349 | `FIOL_EXP` | dark capsule and a ring of shards | thrown (`P00FIO04`) | explodes, damage around |
| 3 | 350 | `FIOL_REP` | dart-like piece and an animated green picture | thrown | 20 s in which enemies steer the wrong way, see "REP" below; only one at a time |
| 4 | 351 | `FIOL_FRZ` | snowflake | thrown | lands as a spreading frost wave; freezes enemies (`GT_SetPeopleFreezed`), who are then drawn with their alternative (icy) palette table ([level-data.md](../formats/level-data.md)); the PC refuses only hounds and demons, the N64 a per-type list ([n64-models.md](../formats/n64-models.md); damage-record byte 27, [combat.md](combat.md) 7.3) |
| 5 | 352 | `FIOL_CHC` (also `FIOL_CH2`) | red stick with a fuse (HYPOTHESIS: dynamite) | thrown | damage in a radius and blows an arm or leg off (`GT_PeopleFioleCHC`) |
| 6 | 353 | `FIOL_FLH` | jagged zig-zag (lightning) | thrown | flash: for 10 s enemies stop, see "FLH" below |
| 7 | 354 | `FIOL_NAP` | small burning flask | thrown (`P00FIO04`) | sets enemies on fire (`GT_SetPeopleBurned`) |
| 8 | 355 | `FIOL_GAT` | three metal barrels with a red part | animation 42, `P00GUNM1` | **does nothing**: no shot, no damage, not used up, see "GAT" below (the port can make it fire: `gat_gun`) |
| 9 | 356 | `FIOL_CUT` | flat spiral (spinning blade) | at once | for 18,000 units (15 s) every hit cuts a body part off (like the "Cut Body" cheat), weapon trail on |
| 10 | 357 | `FIOL_NRF` | red glowing orb with sparkles | at once | full health (not used up at full health) |
| 11 | 358 | `FIOL_NRP` | gold glowing orb with sparkles | at once | a third of full health; also what enemies drop when nothing else fits |
| 12 | 359 | `FIOL_ATO` | tied pouch | thrown | for 15 s enemies fight each other, see "ATO" below |
| 13 | 360 | `XTRA_AMO` | pistol | fired (animation 27, `P00DEG01`) | pistol shot, see "Pistol" below; the hero starts with 1 |
| 14 | 361 | `FIOL_LIV` | red heart | pick-up only | one more life |
| 15 | 362 | – | same pouch as 12 | – | the HUD shows it for item 12 while ATO is active |
| 16 | 361 | – | same heart as 14 | – | unused |

Use types (third value of `set_it_board_defs`): 0 = at once (slots 9–11, 14–16), 1 = gun
(slot 13 only), 4 = thrown (slots 1–8 and 12: the GAT gun is filed as a thrown item). Hero
animations: 31 `P00FIO03` (slots 1, 3–6, 12), 30 `P00FIO04` (2, 7), 42 `P00GUNM1` (8),
27 `P00DEG01` (13).

**Time units**: `myCurrentTime` counts 1,200 units a second on the consoles and 1,250 on the PC
([timing.md](timing.md)), so 12,000 = 10 s (PC 9.6 s), 18,000 = 15 s (PC 14.4 s), 24,000 = 20 s
(PC 19.2 s). Enemies flagged to drop an item (+0x2D0 0x8000) drop a life (+0x2D0 0x20000) or a
random kind the hero has already had (`set_perso_dead_item`).

## What the effects do (CONFIRMED in the PC code, 2026-12-04; what they look like: HYPOTHESIS)

Character flags these rules depend on:

* Perso +0x2C8 bit 0x1 = **the hero**: set on both hero records (type 0) in every level set and on
  no enemy record (checked on the PC data, MAP1, 5, 9, 13).
* Perso +0x2C8 bit 0x8000 = **the player is a monster**: set on the hero records of every level's
  third set, the "Play Monster" set ([../formats/level-files.md](../formats/level-files.md)). Such a
  player uses items at once, without a hand animation.
* Perso +0x2D0 bit 0x40000 = **caught by a trap** (object scripts 50 and 51, `make_game_trap`,
  [versions.md](versions.md)). Such enemies ignore all of the effects below (thrown items,
  flash, REP, ATO), and their blows on the hero do **double damage** (`GT_GetSubLiveVal`).

A thrown item is a flying object until it lands (`set_anm_obj_bounce`). Objects thrown by the hero
only touch enemies, and objects thrown by enemies (animation event 26 with an item number,
[../formats/events.md](../formats/events.md)) only touch the hero (`GT_IsPeopleFiole`).

### FLH (flash, slot 6)

On landing: an effect and a sound, then `game_pref+4` bit 0x40000000 is set for 12,000 units
(cleared by `set_board_cut`). This doesn't happen while `game_pref` bits 0x7800000 are set (meaning
open). While it is on, every enemy not caught by a trap:

* runs **no behaviour routine** (`GT_CombatPeople` skips `seb_doprg`, which calls each creature's
  own routine such as `do_Yeti`), and
* **doesn't turn toward its target** (`GT_AxePersoToPerso` returns at once).

So for 10 s the enemies stand still (HYPOTHESIS: dazzled). The hero is not affected. A second
flash test in `GT_AxePersoToPerso` (turn the other way) can never be reached: every enemy it
applies to has already left the routine.

### REP (slot 3)

On landing it becomes a ground effect: a wave that widens and spins (`set_anm_obj_rep` drawing
`play_efx_wave_zoomed` with model object 328, the animated green picture; in a level without that
object the vial just vanishes). It sets `game_pref+4`
bit 0x800 and a time stamp. After 24,000 units (20 s) the ring fades in 32 steps of 6 updates,
then clears the bit. While the bit is on:

* every enemy not caught by a trap **steers toward the mirror image of its target's direction**
  (`GT_AxePersoToPerso` uses the angle with its sign flipped), so it stops coming straight at
  the hero; this applies to enemies anywhere, not only near the ring;
* the ring itself hurts nobody (its damage test in `GT_IsPeopleFiole` is never reached);
* no second REP can be used (`GT_UseHeroBoardItem`);
* N64 only: a type whose damage-record byte 26 is 0 keeps steering normally (Crowley, the Thames
  creature, the Insect, the Faceless, the Banshee and the later demons, type 38; [combat.md](combat.md) 7.3).

HYPOTHESIS: REP = *répulsif* (repellent).

### ATR (slot 1, the cut item)

On landing it becomes an emblem lying on the ground (the model of level object 327, which is
**empty in every level of every version**, so as released the throw is deleted on landing and
nothing happens; CONFIRMED 2026-12-13, UNUSED_CONTENT L12; the port fills it with `FIOL_ATR`,
and then the mine explodes on the first enemy that walks onto it: CONFIRMED in play, run "atr 27")
that grows, spins, changes picture every 4 updates and fades out over 16 steps of 6 updates (about
100 updates in all, a few more after bounces). While it lies there, **the first enemy that comes
within about 155 units takes a hit** (item damage kind 0x19 from its type table) and the emblem
disappears. No routine that steers enemies reads the thrown objects (only `GT_IsPeopleFiole`,
`GT_SetHeroBoardItem`, `get_new_anm_obj` and `set_anm_obj_disp` do), so nothing draws enemies to
it: in the code it is a short-lived mine. HYPOTHESIS: ATR = *attirer* (to attract), a lure that
was never finished.

### ATO (slot 12)

On landing: two sounds, the HUD switches to slot 15's picture, and `game_pref+4` bit 0x80000000
is set with a time stamp (a second pouch while one is active pushes the end back). For 18,000
units (15 s; `set_board_cut` then stops the looping sound and clears the bit), every enemy not
caught by a trap:

* **picks the nearest character as its target** instead of the hero (`do_perso_phase_attak` calls
  `GT_GetNearestPeople`, which also finds other enemies), so enemies attack each other;
* does **full damage to other enemies** instead of the usual half (`GT_GetSubLiveVal`: the
  half-damage rule only applies when neither side is the hero);
* after the first 12,000 units, also **cuts a body part off** the enemy it hits
  (`GT_IsEnmyCollide`).

The table above used to say "enemies take full damage instead of half": that was too broad, it is
enemy-on-enemy damage only. HYPOTHESIS: a frenzy or confusion potion.

### GAT (slot 8)

Using it sets the hero's action to use type 4 (a thrown item) and plays animation 42,
`P00GUNM1`. A thrown item leaves the hand on animation event 26 and the pistol fires on event 51,
but **`P00GUNM1` has neither**: its only events are a planted foot, two "re-attach a body part"
events and one "take the object off a body part" event (40, body part 28; for the hero it does
nothing visible in the code). So the hero plays the animation and **nothing is fired, nobody is
hurt and the count does not go down**; the only routines that lower a count are
`GT_UseHeroBoardItem` (use type 0), `GT_PersoActFiole` (event 26) and `GT_PersoAct` (event 51).
A monster player (bit 0x8000) skips the animation and goes straight to `GT_PersoActFiole`, which
takes one away but throws nothing for slots 8 and 13. The animation has the same four events in
all six versions (PC, the four PS1 discs, N64; checked on the exported data 2026-12-04). In the
skeleton viewer (`tools/viewers/anims.html`, 552 time units, 7 keyframes) it is one movement: from
the stance the hero pulls the arms in and the part re-attached at 458 ends pointing straight up;
no repeated recoil (HYPOTHESIS: "bring the gun up", with the firing never made). An unfinished weapon
([../UNUSED_CONTENT.md](../UNUSED_CONTENT.md) L13). HYPOTHESIS: a Gatling gun (the model has three
barrels).

### Pistol (slot 13)

Use type 1: `GT_SetHeroFire` looks for a target within an angle of 0x2AAA (60°) of where the
hero faces (a breakable object first, then the nearest visible character) and locks on
(`GT_SetHeroFire_Perso`; hero action 1 for creature types 8, 9 and 16, action 2 for the others:
HYPOTHESIS two aiming heights). Event 51 of `P00DEG01` takes one
shot away, and `GT_RecalPersoFire` lands the hit. A target within 300 units also loses the first
body part it still has of parts 1, 4, 5 and 3, with blood. With no target the shot goes to a
breakable object. In "Play Monster" mode two limits apply: FRZ can't be used while 2 frost waves
are out, CHC not while 4 of its objects are out (`GT_SetHeroBoardItem`).

## Picking up (CONFIRMED in the code, and in run "manche 9", 2026-12-13)

Strike (Square) near a pick-up calls `GT_RecupFiole` (0x440610). It takes the nearest object whose
flags (+0x2C) have 0x80000000 (drawn this frame), 0x40000000 (a pick-up) and 4 (still there), that
lies within 0x2AAA of the hero's facing and within 170 units (distance² below 0x70E4; 200 for a
monster player). It refuses while a breakable object in the same sector (+0x3A) still covers it:
a pick-up in an unbroken crate. Its height must be within 0xCF of the hero's. `GT_PersoFiolCollect`
(0x440470) then clears bit 4 and gives the item.

## Placed pick-ups in every version (CONFIRMED on the data, all level sets)

| Kind | PC, PS1 Europe / Germany / Japan | PS1 USA | N64 |
|---|---|---|---|
| AMO / NRP / NRF | 164 / 157 / 147 | 158 / 157 / 144 | 164 / 157 / 147 |
| LIV | 102 | 99 | 114 (MAP20 has 6 more per set) |
| EXP / CUT / GAT / NAP / FLH | 69 / 62 / 54 / 54 / 47 | 69 / 62 / 54 / 57 / 47 | as the PC |
| CHC (+ CH2, only MAP16) | 41 + 8 | 41 + 8 | 49 (one kind) |
| ATO / REP / FRZ | 34 / 34 / 15 (FRZ: MAP9, 12, 13, 14 only) | 37 / 34 / 15 | as the PC |
| **ATR** | **0** | **0** | **0** |

The USA differences are swaps in seven levels (one more NAP in MAP3, one AMO less in MAP4, an
AMO turned ATO in MAP10, two more NRF in MAP12, one LIV and one NRF less in MAP14, one NRF less in
MAP15–17): its earlier level edit ([../formats/regional-levels.md](../formats/regional-levels.md)).
MAP20, the unused test room, holds a large stock of every kind except FRZ and ATR.
Totals: 988 pick-ups on the PC, 1,000 on the N64. **The N64 has no names**: its object record
stores the kind itself (a 16-bit field at +0x34, set on all 1,000 N64 pick-ups and on no other
object), where the PC writes the kind at load time (OBJ +0x5A) from the name.

## Japan's changes read with the names (versions.md, "Japan against Europe")

* Hard-mode lock (0x80056130): FLH, NAP and GAT cannot be used below weapon level 2; FRZ and ATO
  not at level 1 (yet allowed at level 0).
* Upgrade rewards: +5 to every kind the hero carries (slots 1–13); from weapon level 2
  `GT_RecalPersoFire` also takes from slot 13, the pistol ammunition.
* `GT_PersoAct` fix: a use never takes the count below 0. `GT_PersoActFiole` (PC) has the same
  unguarded decrement.

## The N64's per-type item switches (CONFIRMED in code and data, 2026-12-06)

The N64 lets each creature type opt out of four items through bytes of its damage record
([combat.md](combat.md) 7.3): **REP** (byte 26: see above), **FRZ** (byte 27: Crowley, the Hellhound
and the Boss are not frozen), **NAP** (byte 29: Crowley, the Thames creature, the Hellhound, the
Boss and both demon types do not burn) and **CUT** (byte 52: the vial does not cut Crowley, the
Docker or the Gargoyle). The PC and the PS1 have none of these tests; the PC refuses the freeze to
hounds and demons in its code instead.

## Open

* What ATR, REP, FLH, ATO and the GAT animation look like in play (emulator); what the letters
  CHC, ATR and ATO stand for.
* Enemies that throw items: in the PC data only Crowley does, kind 5 (CHC) in two animations
  ([../formats/events.md](../formats/events.md), event 26); how often he uses them: open.
* The durations in seconds rest on the video rates: time them in an emulator ([timing.md](timing.md)).
* The PS1 and N64 code for these effects was not re-read; their slot tables and the gun
  animations' events match the PC.
