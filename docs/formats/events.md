# Animation events

Status labels: **CONFIRMED** = read from `NC.EXE` (the PC program, with the developers' debug
symbols) and checked on the PC data; **HYPOTHESIS** = a reading still to test in the running
game. Counts: every level set of the PC, each distinct character animation (by its stored name)
counted once, object animations per level. Tools: `tools/formats/lev_anims.py` exports the events
(`[type, time, value, extra]`), `tools/viewers/anims.html` lists them while an animation plays.
Related: [animation.md](animation.md) (records, easing, walking), [sound-banks.md](sound-banks.md)
(the sound events).

## Record and timing (CONFIRMED)

An animation (`ANM`) has byte 0x0A = number of events and a link at +0x1C to them, 8 bytes each:
s16 **type**, u16 **time**, s16 **value**, s16 extra (no reader of the extra field was found).

* Every frame `GT_ProceedMessages` hands out, in order, the events whose time the animation clock
  has passed; a handler acts on each: **`GT_GenObjectMessages`** for characters,
  **`GT_GenObjectMessagesObj`** for level objects (doors, traps …) and `GT_GenObjectMessagesMix`
  for a character's second animation layer (types 1, 9, 11, 12, 14, 41, 47, 48).
* When an animation starts, `GT_InitPersoAnim` (and `GT_InitPersoAnimMix` for the second layer)
  reads some types ahead (16, 17, 56–59, 220–228).
* Other readers: `RamassePerso3D` (22), `GT_MoveAnimObjSound` (1), `GT_GetOffsetTimeAnim` (11),
  `GT_CheckSectorObjAnm` (70).

## Character events

"Done" = what the program does (CONFIRMED); the last column is a reading (HYPOTHESIS).

| Type | Done | PC data | Reading |
|---|---|---|---|
| 0 | the **planted body part** (value = channel): `MovePerso3D` keeps it still and moves the body | 1,042 in 482 animations | walking |
| 1 / 9 | a sound / a random sound (value = the level bank's sound) | 386 / 50 | |
| 62 | a footstep sound for the floor under the character | 118 in 63 | value 1, 2: left, right |
| 3 / 4 / 5 | add the value to the forward speed / a second / a third speed | 317 / 283 / 46 | 4 vertical (jumps), 5 sideways (side steps `PCG`/`PCD`) |
| 57 / 58 | starting speeds 2 and 3, read at the start when the animation's flag 0x2000 is set | 25 / 0 | jump launch |
| 6 | landing: checks the floor, ends the jump, detects water (and drowning) | 314 in 251 | |
| 11 / 12 | attack on / off (`GT_AddPersoAct` / `GT_DelPersoAct`; 11 also read by `GT_GetOffsetTimeAnim`) | 199 / 187 | the window in which a blow hits |
| 14 / 41 | the striking body part / a second one (value = channel) | 197 / 123 | weapon, hand, claw |
| 51 / 52 | a flag on / off (Perso +0x2C8 bit 0x4), also marking the striking part; `GT_PersoAct` fires the hero's pistol on this bit (`P00DEG01`: 51 at the shot, [../engine/items.md](../engine/items.md)) | 23 / 2 | the moment the action happens; the weapon trail (HYPOTHESIS) |
| 16 | a repeat count, read at the start, counted down at the end | 16 | e.g. holding a guard |
| 17 | a value for the second animation layer, read at its start | 12 | |
| 56 | the cross-fade time to this animation (default 200), read at the start | 19 | |
| 59 | the size of a bobbing wave added to the height, read at the start | 4 | the Insect's hovering (`P14…`) |
| 27 | four effects at a body part and a camera shake | 14 in 8 | a heavy impact |
| 40 / 39 / 22 | grab an object into a body part / get ready / release it (22 also read by `RamassePerso3D`) | 1 / 1 / 1 | picking up and throwing; the one 40 is in `P00GUNM1`, the GAT gun animation that does nothing ([../engine/items.md](../engine/items.md) "GAT") |
| 26 | throw the item in hand: the hero always (`GT_PersoActFiole` then spends and launches the selected item); other characters only with a value of 1–13, the item kind they throw | 6 (the same 6 with the same values in all six versions, CONFIRMED on the data 2026-12-04) | the hero's throws `P00FIO03`/`04` and `P01FIO01`/`02`; **Crowley** (`P06ATA02`, `P06SPE04`, by the prefix) throws kind 5, the CHC stick |
| 101 | re-attach a body part under another (value = two channels) | 16 in 8 | passing a weapon from hand to hand |
| 65, 88 / 66 | start an effect between two body parts / stop the character's effects | 2, 2 / 2 | |
| 80 | a grey effect at the feet | 16 | dust |
| 205 | an effect on the character, with a flag | 1 | |
| 84 / 85 | the camera onto this character / back | 2 / 2 | a short cut-scene view |
| 200 / 201 / 202 | mark a body part / spawn two kinds of effects where it was (by two game settings) / unmark | 23 / 18 / 10 | **cut-off limbs and blood** (Jose's `P05LAM…`, the Yeti's `P07JET…`) |
| 220, 222–228 / 221 | teleport setup read at the start (222, 223 target x and z; 225 facing in degrees; 228 a list of sectors cleared of characters) / the teleport itself | 3 each / 3 | Crowley's teleports (`P06COU13/15/16`) |
| 229 | set off the object whose ID (OBJ +0x58) is the value (`get_obj_rotide_id`, `add_break_obj`; [level-data.md](level-data.md) "Object triggers") | 2 | Crowley's `P06COU33` sets off object ID 237 (MAP11 and MAP14 have no such object: there it does nothing); the Snake's `P28DEG02` ID 16 |
| 45, 204 | global effects (a flag and a 30-tick counter; a trigger) | 2, 1 | |
| 18, 36, 44, 46, 47, 48, 53, 61, 63, 90, 92, 230, 231 | set or clear the character's state flags (230 sets "no collision", 231 clears it; the PS1 USA program has no 231, so there the state stays: `docs/engine/versions.md`) | 1–293 each | open |

* **Handled but used by no animation**: 83 (clears a state flag).
* **In the data but read by nothing found**: 37 (16 events, the Thames creature's attacks
  `P13ATA…`, values 300–650) and 55 (1 event). Searched: the three handlers, every routine
  that reads the event list, and every 16-bit compare with these numbers in the program.

Check: in the walk `P00MAR00` the footstep sounds (62) come at times 152 and 472, each just
before the planted foot changes (160, 480): the sound plays as the new foot comes down.

## Object events

| Type | Done | PC data | Reading |
|---|---|---|---|
| 1 / 2 | a sound placed at the object / a plain sound | 85 / 8 | |
| 11 / 12 | an object flag on / off | 24 / 6 | the moment a trap hurts |
| 14 | the object's active part (value = channel) | 17 | |
| 27, 87 | four effects at a part; 27 also shakes the camera | 44 / 3 | |
| 31 | block a map sector for the hero (sector flag 0x800, [map-sectors.md](map-sectors.md)) | 6 | doors closing |
| 33 | remember a sector (up to five) for types 74 and 75 | 22 | |
| 70 | **arrival sectors**: if the animation's flag 0x40000 is set, `GT_MoveAnimObj` gives `GT_CheckSectorObjAnm` the sector at the object's own position every frame; a listed sector requests the object's next state (OBJ +0x30 bit 0x8000000) | 15 in 10 | where a travelling object stops: 14 of 16 paths reach a listed sector (read until 2026-12-02 as a step trigger: wrong) |
| 55, 57, 58 | set the object's travel mode (S+0x35) to 3, 1, 2 and its speed (S+0x4C) to the value: `GT_MoveAnimObj` then moves it every frame (up, along z, along x) | 1 / 4 / 6 | boats, carts, rolling things |
| 80 | a grey effect | 7 | dust |
| 81 / 82 | request the object's next state at this time / make it vanish (OBJ +0x2C bit 0x4 cleared) | 3 / 1 | |
| 89 | stop here and hold the pose at this time | 3 | |

* **Handled but used by no animation**: 42, 43 (mode 4, 5), **72–75** (clear the sector flags
  0x4000 and 0x1000 on a given or remembered sector: opening a passage) and 91.
* **In the data but read by nothing found**: 0 (1 event), 10 (11, values 40–200), 29 (5), 30
  (3), **34** (24 events in 8 doors: sector numbers, which the N64 port renumbers to its own
  sector records, so the N64 program may use them) and 41 (1).

## Open

* What the state flags do; the speed units; whether the N64 program reads type 34; the extra
  field; the second layer's type 17.
