# The camera (all versions)

Phase 2 comparison, 2026-12-05. Every statement comes from reading the programs' code (PC through
Ghidra, the PS1 and N64 programs through our MIPS disassembler); **nothing was run**. "CONFIRMED"
below therefore means "confirmed in the code"; how it looks in the running game is a Phase 3 check.
Viewer: [`tools/viewers/camera_timing.html`](../../tools/viewers/camera_timing.html) (what the frame
rate does to the camera, computed from the rules below; no game data).

## In short

* **One camera, the same in all six programs.** The PC, the four PS1 programs and the N64 run the
  same follow camera with the same tuning numbers (distances, heights, angles, wall search, draw
  distance). CONFIRMED.
* **The player cannot move the camera** in any version: the camera code reads no controller input.
  CONFIRMED (and matches what reviews said about the N64 version).
* **The one real difference is time.** The PS1 moves the camera a fixed amount per frame (and caps the
  game at 30 frames a second in the USA and Japan, 25 in Europe and Germany). The PC and N64 read a
  millisecond clock, but the way they use it barely helps: the camera still eases once per drawn frame,
  and its speed limit grows with the frame rate. On an uncapped modern PC the camera follows much more
  tightly and moves faster than on the PS1. CONFIRMED in code; see [Time](#time-ps1-against-pc-and-n64).
* **N64 changes:** a different camera for the main menu's background (game state 3), the old hero
  camera's distance 380 instead of 725, and no shorter draw distance when a fight is framed.
  CONFIRMED in code.
* **Dead and dormant code:** an older camera (13 routines, no callers on the PC) and a top-down
  camera that no flag ever switches on. They are listed in [UNUSED_CONTENT.md](../UNUSED_CONTENT.md).

## Where the code is

Source file name in the PC program: `S_camera.c`. Each drawn frame `set_camera_mat` decides who places
the camera:

1. camera flag 0x04 (camera +0x16C): only the pitch and yaw change, through `rot_angle`; the position
   stays (HYPOTHESIS: a view turning on the spot);
2. camera flags 0x10 / 0x40: a timed shot. With 0x40 the camera stays on a character
   (`fix_camera_fixedpeople`); otherwise, once the shot's start time is reached, the 16 first bytes of
   the level's camera shot record (game data +0x1750, 20 bytes per shot) are copied into the camera:
   position x, y, z, pad, then the angles pitch, yaw, roll, pad. When the end time passes, the
   normal camera returns. This settles the format that [level-data.md](../formats/level-data.md)
   listed as a hypothesis. CONFIRMED in code;
3. otherwise `set_camera_game`: in play (game state 1, the PC's 0x008F09C4) with a hero to follow,
   `Seb_RunCam`, the follow camera described below; in game state 3 with game flag 0x2 (the main
   menu's background level), `camera_smooth`, which eases toward a fixed point while turning.

| Routine | PC | PS1 Europe | PS1 USA | PS1 Japan | N64 |
|---|---|---|---|---|---|
| `set_camera_mat` | 0x443A10 | 0x8002B500 | 0x8002B3D0 | 0x8002B2E8 | 0x80054E1C |
| `set_camera_game` | 0x4439C0 | 0x8002B478 | 0x8002B348 | 0x8002B260 | (inside the above, HYPOTHESIS) |
| `Seb_RunCam` (the follow camera) | 0x445200 | 0x8004884C | 0x80047948 | 0x80048880 | 0x800584E0 |
| `Do_mode_LikeLoaded` (top-down, dormant) | 0x4463D0 | 0x80049F90 | 0x80049120 | 0x80049FC4 | 0x80059E20 (no caller) |
| `AddStroem` (fight framing) | 0x446520 | 0x8004A180 | 0x80049310 | 0x8004A1B4 | 0x80059FF0 |
| `GetBestAngle` (wall search) | 0x4477B0 | 0x8004BF5C | 0x8004B0EC | 0x8004BF9C | 0x8005BBF8 |
| `GetNearFreeAngle` | 0x4467C0 | 0x8007BCD4 | 0x8007A0E0 | 0x8007C498 | 0x80085C0C |
| `Do_Cam_SPITAFIELD_II` (MAP15) | 0x448260 | 0x8004CD80 | 0x8004BEE8 | 0x8004CDC0 | 0x8005C900 |
| `Do_Cam_BOSS_2` (MAP16) | 0x448B20 | 0x8004D820 | 0x8004C988 | 0x8004D860 | 0x8005D5DC |
| `Do_Cam_BOSS_3` (MAP17) | 0x4486E0 | 0x8004D324 | 0x8004C48C | 0x8004D364 | 0x8005CFA0 |
| `get_pos_camera_hero` (old hero camera) | 0x4105B0 | 0x8004802C | 0x80047128 | 0x80048038 | 0x80014FB8 |

The PS1 and N64 addresses are the best fingerprint twins of the PC routines, checked by their
numbers. Germany's program has Europe's camera code (German code diff, [versions.md](versions.md)).
The fingerprint matcher once paired dead PC routines with `get_angle_perso`'s twins (same offsets,
different job); constants and call checks were used to rule that out.

## One frame of the follow camera (`Seb_RunCam`)

In this order (CONFIRMED in code unless marked):

1. **Clock** (PC and N64 only): milliseconds since the camera's last update. The first frame after the
   camera starts counts as 0 (camera flag 0x80 marks "already running").
2. **Boss levels** hand over to their own routine and stop here: game flag 0x800000 (MAP15)
   `Do_Cam_SPITAFIELD_II`, 0x1000000 (MAP16) `Do_Cam_BOSS_2`, 0x2000000 (MAP17) `Do_Cam_BOSS_3`.
3. **Orbit camera** when the hero is in move 0x0F, 0x10 or 0x17 (Perso +0x39B), or has state flag
   0x80000 or 0x200000 (+0x2C8), or game flag 0x80000000 is on (never set: dormant). The camera then
   circles the hero (600/65,536 of a turn per frame, pitch 0x400) and sets game flag 0x8000000 and
   word 1 bit 0x20. Flag 0x80000 is set when the hero drowns (`set_perso_water`) or is contaminated
   (`GT_SetHeroContamine`), and in one case by `GT_PersoLive`, which then clears the hero's +0x35A.
   Combat and potion targeting skip the same moves and flags. HYPOTHESIS: this is the death camera
   circling the fallen hero.
4. **Fight framing** (`AddStroem`, below): picks a creature to keep in view.
5. **Follow points**: the camera tracks three points: the hero, a second point (a little ahead of the
   hero in the direction it faces, from `get_angle_perso`; in a fight: the creature) and the midpoint
   of the two. Each closes **1/8** of its gap to its target per step.
6. **Distance**: the length between the first two points **+300** (−30 while running, +200 when
   attacking on the spot), eased **1/16** per step.
7. **Walls**: if the view is blocked, the camera searches for a free direction in steps of **15°**
   (0xAAA), trying up to 11 directions (`GetBestAngle`, `GetNearFreeAngle`).
8. **Draw distance**: eases **1/4** toward **3,050** (0xBEA), or 1,750 while a fight is framed (not
   on MAP18; not on the N64). The light level eases 1/4 too.
9. **Heights**: eye / look-at heights **270 / 120** normally, **330 / 150** running, **190 / 130**
   under a low ceiling (sector flag 0x2000, or an arch: `GT_IsArch`), **200 / 145** in a fight; a
   floor margin of **130** on sectors with flag 0x4000. Heights ease **6/100** per step.
10. **Speed limit**: the camera's sideways move per frame is cut to the limit (PS1 41 units; PC and
    N64 see [Time](#time-ps1-against-pc-and-n64)); the change of speed eases **1/2** per step.
11. **Angles**: pitch eases 1/8, yaw 1/2. `cal_camera_mat` then builds the view matrix.

A twelfth branch, `Do_mode_LikeLoaded`, runs instead of the normal placement when word 1 bit
0x800000 is on: the camera hangs 500 units plus the distance straight above the look-at point, looking
down (pitch 0x400, yaw 0). Nothing sets that bit in any version: **dormant**. HYPOTHESIS: the name
refers to *Loaded* (1995), a top-down game, and this was a test view.

### Tuning numbers (the same in all six programs, CONFIRMED)

| Value | Use |
|---|---|
| 1/8, 1/16, 1/4, 1/2, 6/100 | easing per step: follow points, distance, draw distance and light, speed change, heights |
| +300 / −30 / +200 | distance added: always / running / attacking on the spot |
| 270 / 120, 330 / 150, 190 / 130, 200 / 145 | eye / look-at height: normal, running, low ceiling, fight |
| 130 | floor margin (sector flag 0x4000) |
| 0xAAA (15°), 11 | wall search step and number of tries |
| 3,050 / 1,750 | draw distance: normal / fight framed (PC and PS1) |
| 600 per frame, 0x400 | orbit camera: turn step and pitch |
| 500 | top-down camera height (dormant) |
| 41 | speed limit unit (per frame on the PS1, per 1/30 s on PC and N64) |

## Fight framing (`AddStroem`)

* **Who:** the hero's current adversary (set by `GT_SetHeroAdvers`), or else the creature framed last.
  Creatures in some states are skipped (+0x2C8 flags 0x12080000 together with +0x330 bit 0x10 or
  0x40000000; HYPOTHESIS: dying or dead).
* **When:** it starts when the creature is within **300** units and at most **149** units higher or
  lower, and it holds until the creature is more than **650** units away. The end boss (type 18,
  `_ADAM01`) holds to **1,500**; the Demon (type 37) is never framed. The creature's +0x2CC bit 0x8000000
  marks "framed".
* **What changes:** the camera keeps its own direction and looks at the midpoint between hero and
  creature. Distance = their separation + 300 (+500 instead while a trap event runs, game flag 0x4000).
  The fight heights 200 / 145 apply, and on the PC and PS1 the draw distance drops to 1,750 (not on
  MAP18). The N64 keeps 3,050.

## No player control of the camera

No routine in the camera code reads the controller, in any version (CONFIRMED in code). There is no
camera button, no free look and no manual reset; the camera is fully automatic. The only effect the
player has is through the hero (running, attacking, fighting). Reviews of the N64 version also describe
a camera the player cannot control ([n-europe.com](https://n-europe.com/features/all-n64-games-157-nightmare-creatures),
[nerdybutflirty.com](https://nerdybutflirty.com/2014/11/03/nightmare-creatures-an-n64-horror-miss/),
[gamebits.net](https://www.gamebits.net/n64/nghtmare)).

## Time: PS1 against PC and N64

All CONFIRMED in code (PC `Seb_RunCam`, the PS1 twins, N64 0x800584E0, where the camera reads its
milliseconds from the global 0x800AF94C).

| | PS1 (all four) | PC and N64 |
|---|---|---|
| Clock | none: one step per drawn frame | milliseconds since the last update (PC: `LS_ReadTimer` = `GetTickCount`) |
| Ticks | | `(ms × 30 + 500) / 1000`: 1/30-second ticks, rounded |
| Easing steps per frame | 1 | 1, plus one per extra tick from 2 ticks (a frame of 50 ms or more); each extra step is the previous step × the easing share (1/8 of 1/8, …) |
| Speed limit per frame | 41 | `41 × (ms × 30 + 500) / 1000` (the PC writes it as `(ms × 1230 + 20500) / 1000`) |
| Frame rate | capped by `VSync(2)`: 30 (USA, Japan), 25 (Europe, Germany) | PC: no cap ([timing.md](timing.md)); N64: not measured |

What follows from it (worked out, and drawn by the viewer):

* **The catch-up for slow frames is too small.** Each extra step is a fraction of the one before, so
  even a very slow frame closes at most 1/7 of the gap (14.3 %) instead of 1/8 (12.5 %). In effect the
  camera eases **once per drawn frame** whatever the frame rate. HYPOTHESIS on intent: the extra steps
  were meant to repeat the full step, which would have made the easing independent of the frame rate.
* **The faster the frame rate, the tighter the camera.** Time to close 90 % of a sudden gap: 0.72 s on
  a European PS1, 0.60 s on a US PS1 (and the PC/N64 at 30 fps), 0.30 s at 60 fps, 0.13 s at 144 fps.
  A steadily moving hero is trailed by 7 frames' worth of movement: 0.23 s at 30 fps, 0.05 s at 144.
* **The speed limit grows with the frame rate.** The rounding term (+500) is multiplied by 41 too, so
  the limit is 41 per 1/30 s **plus 20.5 per frame**: 1,230 + 20.5 × fps units a second. That is 1,845
  at 30 fps (PS1: 1,230), 2,460 at 60 and 4,182 at 144. HYPOTHESIS: the +20.5 per frame is a slip, not
  a design choice.
* **European PS1 camera is ~17 % slower in real time** than the US and Japanese one (25 against 30
  steps a second), and its speed limit is 1,025 units a second.
* The boss cameras on the PC also read the clock; the PS1's do not. The N64's boss cameras were not
  compared line by line.
* `GetTickCount` moves in steps of about 15.6 ms, so on the PC single frames see 0, 15 or 16, 31 or
  32 ms; the per-second averages above hold, the frame-to-frame values jitter.

## Version differences

| | PS1 Europe, Germany | PS1 USA, Japan | PC | N64 |
|---|---|---|---|---|
| Follow camera, tuning numbers | same | same | same | same |
| Time handling | per frame (25 fps) | per frame (30 fps) | clock, see above | clock, same as the PC |
| Speed limit | 1,025 / s | 1,230 / s | 1,230 + 20.5 × fps | same as the PC |
| Draw distance while a fight is framed | 1,750 | 1,750 | 1,750 | 3,050 (no change) |
| Old hero-camera distance set at start (only the N64 still uses it) | 725 | 725 | 725 | 380, angles +0x128 / +0x12C = 0x400 |
| Main menu background (state 3) | `camera_smooth` | `camera_smooth` | `camera_smooth` | 0x8005458C: frames the hero with the old hero camera (`get_pos_camera_hero` twin 0x80014FB8, distance eased 1/4) |
| Boss cameras | per frame | per frame | clock | not compared |
| Earthquake shake (`QuakeCam`) | | Japan: also stops the vibration | | |
| While game flag 0x4000000 is on (MAP18) | | USA only: `Seb_RunCam` also puts the hero on a fixed point, facing a fixed way ([versions.md](versions.md)) | not there | not checked |
| Top-down camera | dormant | dormant | dormant | routine present, never called |
| Old camera routines | walk / run presets present and uncalled (the rest not checked) | same | present, no callers | partly reused (state 3) |

N64 Perso fields sit 0x44 bytes later than on the PC for many fields (type byte at 0x3D0), as in
[n64-models.md](../formats/n64-models.md). The N64's state-3 routine being the main menu's background
is a HYPOTHESIS (it runs in game state 3, which on the PC is that background).

## Dead and dormant code (CONFIRMED in code)

* **An older hero camera** on the PC: `AvCamera`, `StCamera`, `SetCameraHero`, `get_ang_camera_pos`,
  `set_rayon_camera_hero`, `get_view_angle`, `menu_camera`, `ColleCamera`, `init_camera_walk` (preset
  values 725 / 180 / 45, the first a distance), `init_camera_run` (1,107 / 390 / 102), `GT_GetDistCamPerso`,
  `GT_GetAngleToOBJCamera` and `GT_DirectionCamera`. None has a caller or a pointer to it. On the PS1 the
  walk and run presets are also uncalled. It looks like the camera before `Seb_RunCam` replaced it.
* **The top-down camera** (`Do_mode_LikeLoaded`, word 1 bit 0x800000): reachable in code, never
  switched on.
* **Game flag 0x80000000** would force the orbit camera; never set.

## For the port

* **Phase 3:** watch the camera at 30, 60 and 144+ fps on the PC base (does it feel stiff and fast as
  predicted?), and time the death camera (orbit) and the boss cameras.
* **Phase 4:** restoring the 30 fps frame cap (the baseline fix for B26, [timing.md](timing.md)) gives
  the PS1's easing back but keeps the PC's 1.5× speed limit. To match the PS1 exactly, also change the
  limit to 41 per tick (**done 2026-12-12**: the port's `camera_speed`, [../PROXY.md](../PROXY.md)). If a higher frame rate is ever offered, the easing must scale with time
  (for example close 1 − (7/8)^(ms / 33.3) of the gap) and the limit must be 41 per 1/30 s with no
  per-frame term.
* **Phase 4 choice:** keep the PC/PS1 fight draw distance (1,750) or take the N64's 3,050.
  **Done 2026-12-12** as a switch: the port's `fight_view` (default 1,750; [../PROXY.md](../PROXY.md)).
* **Phase 5:** the top-down camera and the old hero camera are candidates for a debug view.
* **Phase 7 (2-player co-op):** `AddStroem` already frames two characters (it looks at their midpoint
  and widens the distance by their separation). It is the natural starting point for a shared camera.

## Open

* The N64 boss cameras, line by line.
* Where `ColleCamera` sits in the PS1 and N64 programs (not found by its numbers; not needed).
* What the 22 drawing and effect routines that test word 1 bits 0x20 / 0x800000 change while the orbit
  or top-down camera is on ([game-flags.md](game-flags.md)).
* Whether the orbit camera is the death camera (Phase 3, by eye).
