# Pictures in between the game's ticks (Phase 8 step 3)

The game runs its logic and builds its picture 30 times a second (the frame cap, `timing.md`).
On a 60, 100 or 144 Hz monitor every picture is shown 2-5 times. Step 3 adds pictures in between:
the logic stays at 30 ticks (Kalisto's, untouched); only the drawing is moved on between them.

Switch: `[render] tween=1`, with `render_d3d11=1` and `[render] output=screen` (our own window).
**Off by default** (Phase 8 rule: the original look is the default). Code: `port/src/winmm/tween.c`
(what moved where), `render11.c` (`r11_tween_draw`, `ncp_r11_between`), `timing.c` (the frame
cap's wait hands its time to the drawer first).

## 1. Where the 3D positions are (CONFIRMED in code and by run)

The PC build has no hardware transform: a software copy of the PS1's geometry chip (GTE).

| What | Where | Notes |
|---|---|---|
| chip rotation | 0x533938, 9 shorts (4.12 fixed point) | |
| chip translation | 0x533958, 3 ints | |
| `GTELOW_pers` | 0x44C260, `__fastcall(int *view, uint *out, float factor)` | projects one point; writes a record into the pool |
| the pool `pointsEcran` | 0x4D1EB0, records of 0x28 bytes, 10,000 | write pointer 0x533930; reset by DrawOTag after drawing |
| a pool record | [0] sx, [1] sy, [2] k (= rhw), **[3-5] view-space x, y, z (floats)**, [8] clip flags | primitives point at records XOR 0xA5A5A5A5 |
| camera matrix | 0x9270D8 (rotation +0, translation +0x14) | scaled, not orthonormal (values like -16380, 8032/1596) |
| SetRotMatrix | 0x44C7F0, `ecx` = MATRIX* | rotation and translation |
| SetTransMatrix | 0x44C840 | translation only |
| rotAllVertexObj / rotAllVertexPerso | 0x438F80 / 0x439250, `__fastcall(mesh, record, out)` | load rotation from record+0x18, translation from record+0x2C; node records in the heap |

Projection: `sx = currentGeom / z * FACTEUR_ZOOM_X * x + [0x5339CC]`, `sy` likewise with
`FACTEUR_ZOOM_Y` and `[0x5339D0]` (currentGeom 0x5339C8, zooms 0x4C0D38 / 0x4C0D3C). The tween code
checks this formula on every vertex it moves: in play it matched every one (run "tw g", 0 off the
projection after the first 30 s; 11,306 in the first 30 s are menus and the briefing, which then
stay where they are).

## 2. The study: can every vertex be told what moved it? (CONFIRMED, runs "tw a"-"tw f")

`[patches] tween_study=1` hooks the five loaders above and `GTELOW_pers`, and records for each
projected point which matrix the chip held: the camera's, an object record's, a skeleton node's.
Matrices are told apart **by value** at projection time (the chip's copy), records by address.

| Run | Method | Result |
|---|---|---|
| tw a | stretches of pool writes between matrix loads | 99.6 % "unknown": many writes come from routines that load the chip themselves |
| tw b | per point: rotation equal to the camera's? | 39-60 % camera, the rest unknown |
| tw c, d | samples, a histogram per caller | the characters (about 680 points a frame) unmatched |
| tw e | node records | in the heap (0x02C5xxxx), loaded per corner by `set_perso_lie` |
| tw f | registry of loaded records, by value | **unknown 0.0 %**: camera 39-60 %, object 0-22 %, node 27-59 %; 0.5-0.7 % of Direct3D vertices not from the pool (clipping); named records seen the frame before 99.6-100 %; Direct3D vertices traced back to pool records by screen position 93-97 % |

The bug that cost runs b-e: the matrix struct had two uninitialised padding bytes, so comparisons
by value failed. With them zeroed everything matched.

## 3. How the in-between pictures are made (CONFIRMED, runs "tw g", "tw h")

At the end of each frame (before our drawer, `ncp_tw_frame`) for every Direct3D vertex:

1. find its pool record by screen x, y (a hash); get its view-space position `v` (now);
2. find the motion back to last tick: `D = M_before · M_now⁻¹` (affine, rotation / 4096).
   `M_now` is the chip's matrix kept with the point when it was projected. `M_before` is found by
   the point's *name*: the record that loaded the matrix (object or node record, by address), or for
   a matrix built on the stack (the effects) the stack address, which is the same every frame for
   the same work. One name can carry many matrices in a frame (see 3a), so every matrix of every
   name is kept for one frame, and `M_before` is the one nearest to `M_now` (position first, then
   turn). The camera's own points, and anything without a match, use the camera's
   `Cam_before · Cam_now⁻¹`. For a still thing the object part cancels: this is exact.
   The result is worked out once for each run of points with the same matrix;
3. `v_before = D · v`. A jump of more than 1/6 of the distance in one tick is taken as a record
   reused for something else and replaced by the camera's motion;
4. vertices made by clipping (no record) follow the screen shift of a traced vertex of their face;
   2D (z = 1) stays.

A camera cut (a point 2000 ahead moving more than 800 in one tick) gives no in-between pictures.

The display is one tick late, as with any interpolation: at the game's flip our window shows the new
frame **at last tick's positions** (alpha 0), and while the frame cap waits it shows alpha
k·refresh/tick (k = 1, 2, ...), one picture a refresh: the swap chain keeps one waiting picture at
most (`SetMaximumFrameLatency(1)`), so each Present waits for the monitor. Positions are
interpolated in view space and projected again; rhw follows the new z. The new frame reaches its own
positions at the next flip. Text the game writes by software is laid over each picture.

Interpolated too: the picture's centre and zoom (0x5339CC/D0, the zoom factors), blended between
the two ticks. In the runs they never moved in play (the zoom once, at the start), so this changes
nothing seen so far.

Results:

* "tw g" (100 Hz monitor, `window=desktop`): 2.32-2.33 pictures in between a tick (of the 2.33
  possible), 0 late frames, 30.00 frames a second of logic. In play 2.4-2.7 million vertices moved
  every 900 frames: 85-90 % by their own record, 11-15 % by the camera's motion (no matrix last
  tick: things that just came into view), a few hundred "jumps" held to the camera. Recorded at 60
  fps, repeated frames went from 54.4 % (run "msaa b", no tween) to 27.7 %.
* "tw h" (8 consecutive frames captured, `R11Tnnnn.TGA` = the frame at alpha 0): against the
  previous frame's real picture (`R11C`) 0.01-0.4 % of pixels differ by more than 24 levels on
  frames 2-6, against 0.6-1.3 % between two real ticks; frames 7-8 differ by 1.2-1.3 % where a sword
  spark is. Looked at again in tw j and tw k: the spark is **new** on that tick (not in last tick's
  picture at all), so the difference is right: a thing that appears is shown from its first tick.

### 3a. Effects and shared records (CONFIRMED, runs "tw i"-"tw m")

The effects (hit sparks, flames, splashes: `efx_add_*`, drawn by `play_efx_zoomed` 0x41A8D0) are
not flat sprites: they are small 3D meshes projected through the chip with a matrix built on the
stack (`RotAverageNclip3/4`). Flat sprites (`D3D_LOW_drawSPRITE`, z fixed at 1.5) were only the
menus and the life bar in these runs; they stay where they are, as they should.

Run "tw i" logged why vertices fell back to the camera's motion: 250-400 a frame, almost all
**"two matrices"**: one record address carried several matrices in the same frame. The game reuses
one scratch record for all objects of a kind (`rotAllVertexObj` 0x4390A9, `GTELOW_rtpsX` caller
0x42A86D: lamps, railings, the bones of several characters). Effects (stack matrices) were 1-3
points a frame on that route. With the lists of matrices per name and the nearest match:

| Run | Fallback to the camera (vertices / 900 frames) | Work at frame end (ms mean / longest) | Late frames per 30 s in play | Effects moved by their own matrix |
|---|---|---|---|---|
| tw i (one matrix a name) | 132,590-393,577 | not measured | 0 | (none: fallback) |
| tw j (lists, nearest) | 113-1,255 | not measured | 2-6 (captures; the hero died) | |
| tw k (+ centre/zoom) | 113-1,131 | 0.39-0.55 / 5-16 | 0-7 | |
| tw l (once per matrix) | 113-1,337 | 0.29-0.35 / 1.4-10.5 | 0, 0, 0, 1 | |
| tw m | | 0.15-0.23 / 0.40-0.52 | 0 | 576-20,797 a 900 frames |

tw k's captures: frame at alpha 0 against last tick 0.02-0.4 % of pixels off on frames 2-7 (real
ticks 0.5-1.4 %); frame 8 = a new spark.

## 4. Not done yet / limits (honest)

* An effect's own animation (its size and frame, from a table each tick) is not blended: its
  position and turn are; its shape still changes 30 times a second, as in the original.
* A nearest match that is wrong (two things of one kind passing close) is caught only when it
  jumps more than 1/6 of the distance in one tick (then the camera's motion; "jumps" in the log,
  a few hundred to 2,900 vertices per 900 frames).
* Tested on one 100 Hz monitor; 60 and 144 Hz not yet run.
* Only with our own window (`output=screen`): the game's own renderer and `output=backbuffer` flip
  once a tick through dgVoodoo2.
* By eye: not yet watched by a person; the numbers above are from captures and a recording.
