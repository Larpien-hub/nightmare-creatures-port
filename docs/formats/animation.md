# Skeletons and animations (`Perso`, `MY_TREE`, `ANM`)

Status labels: **CONFIRMED** = read from `NC.EXE` (function names from the developers' debug
symbols) and checked on the data; **HYPOTHESIS** = still to test.
Tools: `tools/formats/lev_anim.py` (posing + checks), `tools/formats/lev_anims.py` (export),
viewer `tools/viewers/anims.html` (skeleton: joints and bones only).

## Skeleton (CONFIRMED)

* A character record (`Perso`) lists its skeleton nodes in **words 0x13 … 0x42** (48 links):
  link *k* is the node driven by **animation channel *k*** (`GT_SetPosPerso`).
  Node byte `+0x4C` = *k* + 1.
* The hierarchy is in the nodes (`MY_TREE`): **word 1 = first child, word 3 = next sibling**
  (`calc_perso_matrix` keeps the current node's matrix for word 1 and the parent's matrix for
  word 3). A first attempt with the two swapped gave joint gaps up to 143 units; corrected, the
  hero of MAP0 forms one tree (root = channel 0; channel 47 is a separate, unanimated root).
* Each node stores a **joint offset** (`+0x10`, `+0x12`, `+0x14`, signed 16-bit, in the
  parent's space; left/right joints are mirrored in z) and **three angles** (`+0x40`, `+0x44`,
  `+0x48`, 32-bit; the stored values are a rest pose).

## Posing (CONFIRMED, `calc_perso_matrix`, `MatrixANM`, `rotAllVertexObj`)

* Angle → 12-bit: `((value + 2) >> 4) & 0xFFF`, 4096 = one turn (sine/cosine tables
  `TablSin`/`TablCos`, 14-bit values shifted to the PS1's 4.12 fixed point).
* With A, B, C = the angles at `+0x40`, `+0x44`, `+0x48` (c = cos, s = sin), the joint rotation is

  ```
  [ cC·cB                  -sC      -cC·sB                ]
  [ sC·cB·cA - sB·sA        cC·cA   -(sC·sB·cA + cB·sA)   ]
  [ sC·cB·sA + sB·cA        cC·sA    cB·cA - sC·sB·sA     ]
  ```
* world rotation = parent world rotation × joint rotation;
  world position = parent world rotation × joint offset + parent position;
  a mesh vertex in the world = node world rotation × vertex + node world position.

## Animation record `ANM` (CONFIRMED, `GT_GetAnimTimePosi`, `GT_InterpolatePositionB/W`)

| Offset | Content |
|---|---|
| 0x00 | name, 8 bytes (`P00OBS01`, `PORT2_01` …: "P" + character type + a name; CONFIRMED on PS1 Japan and the N64) |
| byte 0x09 | number of keyframes *n* |
| byte 0x0A | number of events (8 bytes each, link at 0x1C; `lev_sound.py`) |
| byte 0x0B | number of channels |
| 0x0C (u16) | size of the record in bytes (the next record follows; CONFIRMED on the data) |
| 0x0E (u16) | **attack reach**: 0 for every animation that is not an attack. An enemy chooses among the attacks whose reach is longer than its distance to the hero (`do_perso_phase_attak`, CONFIRMED in code). The PC's values differ by a few per cent from PS1 Europe's in 206 attacks of the six demo levels; Europe = Germany; the USA has a third set (CONFIRMED on the data, 2026-12-12) |
| 0x10 | flags: 0x80 = keyframes store 1-byte indices (otherwise 16-bit); 0x100000 = loader's mark |
| 0x14 | link → *n* key times (u16) |
| 0x18 | link → table of unique (x, y, z) angle triples (s16 each) |
| 0x20 | link → easing bytes (one per key segment, read through `GetBSplineValY`) |
| 0x24 + 4*k* | link → keyframe *k*: one triple index per channel |

Playback (CONFIRMED in the code): the animation clock advances by game time × 48 / 100
(`GT_MoveAnimPerso`) and wraps at the last key time. `GT_GetAnimTimePosi` finds the key segment
*k* around the time, takes *f* = (time − time*k*) × 1024 / (time*k*+1 − time*k*), turns it into
a factor *y* = 0…1024 with the easing curve (below), and `GT_InterpolatePositionW/B` writes
key *k* + (key *k*+1 − key *k*) × *y* / 1024 into the angles, the difference taken as a signed
16-bit value (angles take the short way round; 0x10000 = one turn). `GT_FollowPosition` then
moves the nodes toward that pose over a blend time (`Perso +0x30C`), so a change of animation
cross-fades instead of jumping (only where a node differs by less than half a turn);
per-channel flags at `Perso +0x10C` mask channels (e.g. to mix upper- and lower-body
animations). `Perso +0x40` = current/default animation.

## Easing curve (CONFIRMED in the code, `GetBSplineValY` 0x405E70)

Each key segment has two easing bytes, *b* = byte 2*k* and *c* = byte 2*k* + 1. With
θ = *f* × 32 (16-bit angle: 0 to half a turn across the segment) and H = (1 − cos θ) / 2:

* first half (θ < 90°): *y* = H·(2*c* + 512 − 2*b*) + 2*b*·sin θ
* second half: *y* = H·(2*c* + 512 − 2*b*) + (1 − cos(θ − 90°))·(512 − 2*c*) + 2*b*

(integer version with the game's 4,096-entry 1.14 sine/cosine tables in `anims.html`). *y* runs
from 0 to 1,024 for any bytes; *b* shapes the first half, *c* the second. (128, 128) is exactly
linear (0, 256, 512, 768, 1024 at *f* = 0, 256 … 1024); (0, 0) starts slowly (256 at the middle).
In the PC data (56,368 key segments, repeats across levels counted) 86 % are (128, 128), 11 %
(0, 0) and 3 % other pairs; 97 % have *b* = *c*.

## Events and moving through the level (CONFIRMED in the code; viewer: "walk")

An event is 8 bytes: s16 type, time, value, extra (`GT_ProceedMessages`, handled by
`GT_GenObjectMessages` when the clock passes its time). The types that move a character (all
types, with what each does: [events.md](events.md)):

| Type | Effect |
|---|---|
| 0 | **planted body part**: the value is a channel; that node becomes the reference (`Perso +0x264`) and its position relative to the character is stored (`CalcRelCoord`, +0x2A4 / +0x2A8) |
| 3 | forward speed: the value is added to `Perso +0x344` (`GT_CalcNewXSpeed`; values 150–950) |
| 4 | a second speed, `Perso +0x346` (values −1,000 … +1,400; HYPOTHESIS: vertical, for jumps) |
| 1, 9, 62 | sounds ([sound-banks.md](sound-banks.md)); 31, 33, 34 sectors (doors) |

`MovePerso3D` moves the character: while no speed is active, its velocity is the planted
node's change of position relative to the character, so **the planted foot (or hand) stays
still in the world and the body travels**; with a speed active, the speeds move it, turned to
its facing. 481 of the 526 distinct character animations of the PC (by name) have type-0
events, mostly naming channels 18–21 (the hero's feet: the walk `P00MAR00` plants 20, 19, 21,
18 in turn). The skeleton viewer reproduces the planting: in one loop the walk carries the hero
765 units (two steps; the N64 gives the same), the idle `P00OBS01`, the attack `P00ATT01` and
the pick-ups 0 units. Speed events are not simulated there, so jumps and falls show only their
planted part.

## Checks on the data (PS1 Europe MAP0 = PC data; CONFIRMED)

* Hero: 48 skeleton nodes, default animation with 7 keyframes and 47 channels.
* **Joint gaps** (smallest distance from each child mesh to its parent mesh, after posing):
  median ≈ 9 units, 90 % under ≈ 28, max ≈ 62, for parts 100–300 units long: attached.
* **Smoothness**: between consecutive keyframes joints move a median of ≈ 13–15 units,
  at most 34–80: no jumps.
* MAP0's directory lists 142 animations; channel counts 47 (27 animations, the hero's set),
  44, 34, 28, 22 (creature skeletons), and small ones (2–9 channels, objects).

## Open

* Exact code path of the standing orientation (see below): the effect is CONFIRMED, the place
  where the game sets it (root node angles from the character's world data in
  `set_people_gestion` / `set_hero_disp`) is only partly traced.

## Standing orientation (CONFIRMED numerically, 2026-12-01)

The animations do not stand the body up: channel 0 is (0, 0, 0) at key 0 in almost all hero
animations, and posed as decoded only 3 of 54 hero poses (key 0 and a middle key of all 27
animations) put the head clearly above the feet (head − feet y < −300; PS1 y points down).
The game supplies the body's orientation through the root: `calc_perso_matrix` is called with
the display/camera structure's matrix as the root's parent (`set_hero_disp`,
`set_people_*`), the root gets the character's world angles (`set_people_gestion`), and turning
changes the root's third angle (`GT_AnimPersoNormal`). Testing fixed root orientations, a
**−90° turn of the third angle** gives **52 of 54 upright poses**; every other candidate gives
0–3. The two exceptions are special poses: slot 13 key 5 (head below the feet) and slot 14
key 0 (lying; this animation carries its own root rotation). `lev_anim.py` and the skeleton
viewer apply this orientation.

* The special head/aim angles (`calc_perso_matrix` flag 0x10, globals at 0x008E8540); the
  speed events' units (the event types themselves: [events.md](events.md)).
* Which animation is which: the names are stored (+0x00) and shown in the viewer; their
  meaning is a reading of French abbreviations (HYPOTHESIS: `MAR` *marche* walk, `SOT` *saut*
  jump, `CHU` *chute* fall, `TOU` *touché* hit, `RAM` *ramasser* pick up, `FIO` *fiole* flask,
  `ATT` attack, `OBS` idle).
