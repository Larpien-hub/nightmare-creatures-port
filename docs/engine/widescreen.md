# How the PC program builds its picture, and widescreen (Phase 6 task 1)

The Windows program draws as the PlayStation did: in a **320 x 240 screen of its own**, scaled
to the chosen display mode at the last moment. This note shows where that scaling happens and
what the port's `widescreen` patch changes. Addresses are NC.EXE 1.0.

## 1. The scaling (CONFIRMED in code, 2026-12-13)

| What | Where | How |
|---|---|---|
| The zoom | `UpDateGeom` 0x44CE70, `SetGeomOffset` 0x44CDB0 | `zoom = width x (1/320)` (the constant 0x4B4078), the **same** for both axes: `FACTEUR_ZOOM_X` 0x4C0D38, `FACTEUR_ZOOM_Y` 0x4C0D3C |
| The 3D centre | the same two routines | `CurrentOffset` (0x53412C x, 0x534128 y, PS1 units: 160, 120) times the zoom, kept as whole pixels (0x5339D8, 0x5339DC) and as floats (0x5339CC, 0x5339D0). With an x offset of 320 (the PS1's 640-wide modes) the x zoom is halved |
| 3D points | `GTELOW_pers` 0x44C260 (31 callers: every projection) | `x = centre + x/z x geom x zoom`; the point goes into the vertex list and the PS1 primitive gets a pointer to it (XOR 0xA5A5A5A5) |
| 2D points (HUD, menus, fades, sprites) | `EMUL_DrawPrim` 0x44F2B0 (30 places), `D3D_LOW_drawSPRITE` 0x46F680 (the x at 0x46F6C4; the second multiply, 0x46F70D, is the width) | `x = x x zoom`, **no offset** |
| Pictures (loading and briefing screens) | `D3D_LOW_DrawBmap` 0x457AF0, called by `BN_AffJpg` 0x4530C0 | the target rectangle times `width/320` and `height/240` (constants 0x4B40F0, 0x4B40F4), clipped to the screen. `BN_AffJpg` passes the whole screen in pixels, so the clip is what makes a picture fill the screen |
| The screen's edge flags | `MARQUE`, `put_flags`, the vertex list's own tests | against `RenderWidth - 1` (0x4C0D1C) and `RenderHeight - 1` (0x4C0D20) |

What draws nothing: the PS1 `TILE` primitives (codes 0x60-0x78) are skipped by `EMUL_DrawPrim`.
`clip_obj` (0x43B190) returns 0 at once, and `clip_perso_screen` (0x43ED20) culls characters
behind the camera and by one distance-like test, with **no left or right test** against the
screen's width (CONFIRMED in code). The level briefing captions ("Find the door to the
Workshop..." and the level name) are not text: they are part of the briefing JPEG.

Only 16-bit **4:3** modes are offered: `D3D_EnumVideoCALLBACK` (0x457610) keeps a mode only if
`width x 256 / height` is 0x154 or 0x155, and at most 16 modes.

## 2. What `widescreen` changes (CONFIRMED by running, runs "ws 3" to "ws 16")

* **The mode list.** 16-bit modes wider than 4:3, up to 21:9, at least 480 lines high, are
  offered too (the 4:3 test at 0x457621, 44 bytes, is a jump to ours; still at most 16). Under
  dgVoodoo2 on a 1920 x 1080 desktop the list became 15 modes: the five 4:3 ones and 720x480,
  1128x634, 1280x720, 1280x800, 1366x768, 1440x900, 1600x900, 1680x1050, 1760x990, 1920x1080.
* **The zoom and the centre** (`SetGeomOffset` and `UpDateGeom` replaced by ours, the same
  numbers at 4:3). In a wider mode the zoom is `height / 240`, the 3D centre moves to the middle
  of the screen, and the vertical view is unchanged: the view only widens at the sides
  ("Hor+"). At 1280 x 720: zoom 3, centre 640,360, a margin of 160 pixels each side.
* **2D** keeps its 4:3 shape in the middle: each of the 31 2D `fmul [FACTEUR_ZOOM_X]` is a call
  to ours that multiplies, then adds the margin. A point at or beyond the 4:3 picture's left or
  right edge goes to the screen's edge instead, so full-screen fades and backgrounds still cover
  the whole screen.
* **Pictures** keep their 4:3 shape in the middle with black sides (`DrawBmap` opens the video
  again before it draws, which clears the screen). A target given in 320 x 240 units would be
  scaled as 2D is (none was seen).

Seen in the runs (1280 x 720, window, dgVoodoo2): the title menu with more of its archway at
both sides and its text centred and undistorted; the loading and briefing pictures 4:3 in the
middle; Chelsea's streets drawn out to both edges; the health and adrenaline bars where a 4:3
screen has them, relative to the middle; the pause menu centred. A zombie standing in the
left margin is drawn there (run "ws 16"), so characters outside the 4:3 view are not culled.

`[video] widescreen=0` in ncport.ini keeps the game's 4:3 rules; the patch is left out in
Classic mode.

## 3. Bug B47: every mode above 640 x 480 was shown at 640 x 480 (CONFIRMED by running)

`LS_Main` always sets 640 x 480 first (0x4498C4), then `LoadConfiguration` picks the saved
mode and Direct3D opens in it, a second `SetDisplayMode`. dgVoodoo2 (2.87.6) keeps its output
at the first mode: in a window the whole picture was squeezed into 640 x 480 in the window's
top-left corner (runs "ws 3", "ws 4"; the same at 1024 x 768 with `widescreen=0`, run "ws 5",
so it is older than this patch); in full screen the display stayed at 640 x 480 and the
picture was squeezed into it (run "ws 9", a screen grab). dgVoodoo2's `ScalingMode` and
`WindowedAttributes = fullscreensize` did not help (runs "ws 6", "ws 7").

The fix is part of `video_modes`, so it is in Classic mode too: while `LS_Main` lists the
display modes (`EnumVideoCALLBACK`, its address at 0x44989B is ours), the patch notes whether
the saved mode (`VideoMode\Mode`, read where the game reads it) is there in 16 bits; if it is,
and the Direct3D list will accept it, the first mode is that one instead of 640 x 480 (run "ws 10"
as a test, runs "ws 11" to "ws 16" with the fix: the window and the picture are 1280 x 720).

A change of resolution in Display Options during a run had the same fault: `CheckVideoMode`
(0x453FA0) closes the renderer and opens it again in the new mode on the same DirectDraw
object, and the picture stayed squeezed into the old size (run "res 2": 1280x720 to 640x480,
the 640x480 menu drawn in the window's top-left corner). Fixed too: after the renderer's
`CloseVideo` (the call at 0x453FBE is ours), DirectDraw itself is released and created again
with the game's own `LS_ShutGraphicSystemEx` and `LS_InitGraphicSystemEx` (0x459110, 0x459090:
what the game does for a separate 3D card). CONFIRMED (runs "res 5", "res 6"): 1280x720 to
1128x634 to 1024x768 in the menu, each filling the window, and a new game afterwards at
1128x634, Hor+ and whole. Films do not change the mode (`BN_PlayMovie` switches only for a
separate 3D card).

## 3a. With the port's own renderer (Phase 8)

The Direct3D 11 drawer (`[patches] render_d3d11`, renderer.md 8.6) draws the same wide frame
lists and takes the wide screen size from the game: at 1280 x 720 its frames match the game's to
about 1 level, and in its own window (`output=screen`) the 16:9 picture fills a 1920 x 1080
monitor at full speed (runs "ws r11 a" to "ws r11 d", CONFIRMED). No change was needed.

## 4. Open

* The HUD stays in the middle 4:3 area. Moving its pieces to the screen's edges would need a
  rule per piece (HYPOTHESIS: a list of the HUD's own routines, `set_board_*`).
* The software and PowerVR renderers are unchanged (4:3 only).
