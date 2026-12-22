# N64 animations and skeletons

Status labels: **CONFIRMED** = read from the N64 data (and program where stated) and checked
against PS1 Japan, the data the N64 descends from; **HYPOTHESIS** = interpretation still to test
(nothing has been run in an emulator yet). Tool: `tools/formats/n64_anims.py` (`export`, `compare`, `sounds`); viewer:
`tools/viewers/anims.html`, version "N64 (USA)". Exports are game data: they stay in
`work/viewers/anims/n64_usa/` and are never published. PS1 format: [animation.md](animation.md);
split level data and links: [n64-models.md](n64-models.md).

## Summary

* **The N64 animations are the PS1 Japan animations, unchanged in motion**: same key times, same
  angle triple for every channel at every key, in every animation the two have in common (the
  only exception is the `EMPTYANM` placeholder, whose name occurs several times). (CONFIRMED)
* Each animation is the PS1 `ANM` record **in a file of its own** (the `Pnnx…` files: "P" +
  character type + a name such as `ATT02`, `MAR06`; the objects' `PORT1_01` …). (CONFIRMED)
* Their **events** are the PS1's with two kinds of reference renumbered: sounds (to the global
  bank) and sectors (to the N64's sector records). Three animations got other sounds. (CONFIRMED)
* The **demon** is character type 38 on the N64 in five levels (type 22 on the PS1), and the N64's
  **MAP19 has one character more: Crowley** (type 6) with his animations. (CONFIRMED)

## The animation file (CONFIRMED on every level)

The level's `game_data` links to its animations in the PS1 table (0xF00–0x1200) with the N64's
cross-file links; each points to offset 0 of an animation file. Inside, everything is
big-endian and the record's own links are **plain offsets from the record's start** (not
offset + 1):

| Offset | Content |
|---|---|
| +0x00 | name, 8 bytes (the PS1 records carry the same names) |
| +0x09 / +0x0A / +0x0B | keyframes / events / channels |
| +0x0C | u16 the record's size (= the file's) |
| +0x10 | flags (0x80 = 1-byte triple numbers; other bits as on the PS1) |
| +0x14 / +0x18 / +0x1C / +0x20 | key times (u16), table of (x, y, z) triples (s16), events (8 bytes: type, time, value, extra), easing bytes |
| +0x24 + 4*k* | keyframe *k*: one triple number per channel |

The parts follow each other: header, keyframes, events, key times, easing bytes, triples.

## Skeletons: the character record changed (CONFIRMED)

The scene nodes (`MY_TREE`) keep their PS1 layout (big-endian, cross-file links: word 1 = first
child, word 3 = next sibling, +0x10 joint offset, +0x40 rest angles), but the character record
(`Perso`) does not:

| Field | PS1 | N64 |
|---|---|---|
| default animation | word 0x10 | word **0x0D** |
| skeleton: channel *k* drives the node in | word 0x13 + *k* | word **0x10** + *k* |
| extra scene-node links | words 0x99–0x9D | words **0xAA–0xAE** |
| character type | byte 0x388 | byte **0x3D0** |

Checked on every character of MAP0 and MAP12: the same node counts as PS1 Japan, default
animations with the same channel counts. (`n64_models.py` read the old offsets until this was
found and missed the first three body parts of the hero; corrected.)

## Compared with PS1 Japan (CONFIRMED, `n64_anims.py compare`)

* **Motion**: identical in every animation both have (apart from `EMPTYANM`).
* **Names**: the demon's animations are `P38…` instead of `P22…` in MAP12, 13, 14, 18 and 19
  (13 of 13 identical in MAP12), and the characters there are type 38 instead of 22 (MAP0 keeps
  type 22). MAP19 adds Crowley's set (`P06…`), which the PS1 has only in MAP1, 4, 5, 8, 11, 12, 14.
* **Events**: identical, except
  * sound numbers: the level bank's number on the PS1, the global bank's number + 1 on the N64;
    all 110 such events in MAP0 name the same sound;
  * sector numbers (door events, types 31/33/34): the PS1 sector → its N64 record, exactly as the
    cartridge's table gives it (MAP0 `PORT2_01`: 1236 → 1172, 1235 → 1171, 1237 → 1173);
  * **three changes**: MAP2's chain (`CHAIN_03`) has no event on the N64, so its sound `CHAIN` is
    never played; MAP11's `POPO1_12` gets a sound `LEV2` at time 467 after its six sector events;
    MAP15's `P28MORT2` (type 28's death) gets `GUN` at time 1721.

## Which N64 sounds are played (CONFIRMED in data)

Over all 60 level sets (6,679 animation records): animation events play 128 sounds, the level
sets' role files name 104 (each set has its own: the second hero's sets name `SHIRAIE` in slot
0x20, as on the PS1), the music uses 36. No call of the two play functions in the program passes
a fixed sound number. **The only bank sound that nothing names is `CHAIN`** (see above).
`BLAM`, `PLIC` and `VITRINE8` are played only through role slots ([n64-sound.md](n64-sound.md)).

## Open

* What Crowley does in the N64's MAP19, and why the demon became type 38 (palette or texture
  set? `_DEMON01` / `_DEMON02` pages); to check in the running game. The N64 program's
  type-name table (ROM 0x94A90) calls types 37 and 38 "Demon" (and 36 "Dyno", 39 "Chelsea"),
  where the PC/PS1 have no names for 36 and 37 and "Chelsea" for 38 (`level-data.md`).
* As on the PS1: root motion, the easing curve, which animation is which (the names help:
  `MAR` = *marche*, walk; `MOR` = *mort*, death; `ATT` / `ATA` = attacks; `SOT` = *saut*, jump).
