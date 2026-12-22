# How each version draws: filtering, perspective, depth, blending, fog

Found 2026-12-05. Sources:

* the PC program `NC.EXE` (the 1997-12-04 build, with the developers' routine names), read in
  Ghidra and checked against the raw x86 instructions;
* the N64 program's display lists (the command lists its graphics chips follow);
* the PS1 programs (`PSX2.EXE` of each disc).

Labels as everywhere in `docs/`:

* **CONFIRMED in code / as data** = read in the program;
* **HYPOTHESIS** = a reading still to test.

Nothing has been run, so what a player sees is HYPOTHESIS until the reference captures.

Checking tool: [`tools/engine/renderer.py`](../../tools/engine/renderer.py). Usage is in section 7.

## Short answer

| | PS1 | PC software | PC Direct3D | N64 |
|---|---|---|---|---|
| Picture | 320 × 240 (USA, Japan), 320 × 256 (Europe, Germany) | the chosen mode | the chosen 16-bit 4:3 mode | drawn at **512 × 240** |
| Texture filtering | none (the console cannot filter) | none seen | **bilinear whenever the card can**; no switch | **bilinear** in 3D, none for the 2D list |
| Perspective-correct textures | no (the console cannot), so near polygons are cut up | **High** only; Low and Medium warp | **always** | **always** |
| Hidden surfaces | ordering table: far to near | ordering table | ordering table; a depth buffer only with a registry value | **depth buffer** |
| Distance fade | to **black**, from 3,050 to 4,074 (fights 1,750 to 2,774) | same | same | the graphics chip's fog, to **black** |
| The PS1's four blend modes | all four | not read | half and add right; **subtract and add-a-quarter wrong** | half only; **no add, no subtract** |

All CONFIRMED in code or as data, except the two PS1 hardware limits in the PS1 column. Those are
known behaviour of the console, not tested here.

The PC's third renderer, PowerVR, is covered in section 2.8. It needs an `SGL.DLL` and a PowerVR
card, so it does not matter for a modern port.

## 1. The PS1 (the reference look)

* **No filtering and no perspective correction**: the console's graphics chip cannot do either
  (known hardware behaviour). The game cuts **polygons near the camera** into smaller ones so the
  warping shows less.
  * The shared game code cuts walls whose ordering index is at most 150, and floors at most 350.
  * The PC copy of that code (section 2.7) can switch the cutting off; HYPOTHESIS: the PS1 always cuts.
* **No depth buffer**: the game sorts. Every polygon goes into an **ordering table**, a list of
  slots by depth: the slot is the depth ÷ 4, kept to 11 bits, and the PC copy has 2,283 slots.
  The table is drawn from far to near (the painter's method), so polygons that cross can show
  sorting errors.
* **Distance fade**: the geometry chip's depth cue fades colours towards a "far colour" by depth.
  * The **draw distance** is the depth where the fade starts: 3,050, or 1,750 in fights. The
    camera eases it towards these values ([camera.md](camera.md) step 8).
  * The fade is complete 1,024 further on.
  * Every frame, the map builder sets the far colour to **black**. CONFIRMED in code: the call at
    USA 0x80024A60 and Europe 0x80024B20 passes 0, 0, 0 to the routine that loads the geometry
    chip's far-colour registers.
* **Blend modes**: the PS1 chip has four ways to mix a see-through polygon with the picture
  behind it:
  * half and half;
  * **add**;
  * **subtract**;
  * add a quarter.
  Which effects use which mode has not been traced.

## 2. The PC

### 2.1 Which renderer, and what the registry must hold (CONFIRMED in code)

At start, `LoadDirect3DSetup` reads three values. They live in the folder `HAL` of the game's
registry key:

| Value | Global it sets | Effect |
|---|---|---|
| `EnableHAL` | `HAL_Enable` (starts at 0) | **the hardware renderers are listed only when this is set**. `InitDevice` always adds the software renderer, and adds Direct3D and PowerVR only if `-PC` was not given and `HAL_Enable` is on. Without the value the game runs on the **software renderer only** |
| `ZBuffer` | `HAL_ZBuffer_Enable` (starts at 0) | Direct3D draws with a depth buffer only when this is set (section 2.4) |
| `Animations` | `HAL_Enable_Animation` (**starts at 1**) | the value can only set it to 1, so **it changes nothing**. HYPOTHESIS: it once switched off the frame-by-frame updates of animated textures |

* The game's own `NCSETUP.EXE` ("Nightmare Creatures Setup") contains the names `EnableHAL`,
  `ZBuffer`, `Animations` and `HALSelection`. It also contains the routines that read
  `NCSETUP.INI`. That file gives `ZBuffer=1` to PowerVR and `ZBuffer=0` to every other card it
  lists: 3dfx, "Exxtreme", Matrox Mystique, ATI Rage Pro, Riva 128.
* HYPOTHESIS: the setup program writes these registry values from the card the user picks. Then
  a game that was copied without running the setup draws in software.

### 2.2 The Direct3D settings (CONFIRMED in code)

`D3_InitDirect3D` (0x463FA0) sets all of Direct3D's drawing settings once, at start. The game
keeps what the card reported in a card record (copy at 0x5B2EA8). A setting marked "if the card
can" depends on that record.

| Setting | Value | Meaning |
|---|---|---|
| texture filter (magnify, shrink) | **LINEAR if the card can filter linearly, else NEAREST** | bilinear filtering whenever the card offers it; no menu or registry switch; no mipmaps |
| perspective-correct texturing | **on** | always |
| depth test, depth write | on (test: nearer or equal) **only if a depth buffer was made**, else off | section 2.4 |
| culling | none | the game drops back faces itself, as on the PS1 |
| shading | Gouraud if the card can do coloured Gouraud, else flat | |
| blending | on; the card's best alpha blend (source alpha / one minus source alpha if it has them) | section 2.5 |
| stippled alpha | on only for cards that have nothing better (screen-door transparency) | |
| texture blend | texture × colour, with the texture's alpha if the card can | |
| texture address | wrap | |
| dithering | on if the card can | |

* The routine switches off wrapping in U **twice** and never touches V. It looks like a slip, but a
  harmless one: Direct3D starts with both off.
* `renderer.py pc` lists every call with its address. Where the code branches on the card record,
  it shows both values.

### 2.3 Vertices: perspective and depth (CONFIRMED in code)

* The PC version keeps the PS1's geometry code. It copies the PS1 geometry chip in software, and
  every transformed point also goes into a PC vertex record. The record holds:
  * screen x and y;
  * **w**: the projection distance ÷ depth, times the screen zoom;
  * the depth;
  * the texture coordinates;
  * the colour.
* The Direct3D renderer passes **w** as each vertex's perspective value. That makes the texturing
  perspective-correct. It writes the depth-buffer value as **1 − 0.04 × w**, an ordinary depth
  layout.
* Points closer than 0.5 are clipped. Polygons are then clipped to the screen edges.
* Under Direct3D the near-polygon cutting of section 1 is off. Its switch (`subdivflag`) starts at
  0, and only the software renderer's frame swap ever writes it.

### 2.4 Hidden surfaces (CONFIRMED in code)

The game still fills the PS1 ordering table and walks it from far to near. The Direct3D renderer
collects the polygons in face lists and draws them at the end of the frame:

* **No depth buffer** (the normal case: see `ZBuffer` above): every polygon is drawn in table
  order, far to near, exactly as on the PS1. The PS1's sorting errors come along.
* **With a depth buffer**:
  * the solid polygons are drawn first, with the depth test;
  * then the see-through ones, in table order.
  * On a card without Direct3D's "draw primitive" ability (device flag 0x400) the solid polygons
    take a triangle path, which first sorts them by texture to change textures less often (a
    Shell sort, `D3D_TriFace`).
* A depth buffer is made only when all of these hold:
  * `ZBuffer` is set;
  * the chosen mode left room for one (pc-system.md "Video modes");
  * the card reported a depth-buffer format.

### 2.5 Blending per polygon (CONFIRMED in code)

The PC maps the PS1's four modes onto what Direct3D 5 offers:

| PS1 mode | PC (Direct3D) |
|---|---|
| half and half | the card's alpha blend at half strength (vertex alpha 128) |
| add | **add** (one + one) if the card can add, else the alpha blend |
| subtract | **drawn as the half-strength alpha blend**: the darkening becomes a 50 % mix |
| add a quarter | **full add** (one + one); on a card that cannot add, a quarter-strength blend |

* Direct3D 5 has no subtract blend at all, so the third mode could not be done there. This is
  bug **B35**.
* The face-list routines switch only between the card's alpha blend and add, per polygon batch
  (`renderer.py pc --all`).

### 2.6 Draw distance and fade (CONFIRMED in code)

* The same rule as the PS1. The PC's copy of the geometry chip's depth cue (`gte_dpcs`) and the
  wall, floor, ceiling, effect and reflection builders compare each point's depth with the draw
  distance `distfade` (3,050, or 1,750 in fights).
* Beyond it they mix the colour towards the far colour by (depth − distance) × 4 / 4096, so the
  fade is complete 1,024 further on.
* `init_build_map` calls `MySetFarColor` every frame, which sets the far colour to black. Far
  walls fade to black.
* Direct3D's own fog is not used.

### 2.7 The software renderer and the "Details" option (CONFIRMED in code)

* The **Details** entry of Display Options exists only for the software renderer. It is the only
  renderer with more than one detail level: Low, Medium, High, starting at Medium. Direct3D and
  PowerVR report one level, so the menu hides the entry.
* What the levels change, for textured, coloured polygons:

| Level | Shading | Texturing | Near-polygon cutting |
|---|---|---|---|
| Low | flat (one averaged colour) | warps (no perspective correction) | on |
| Medium | Gouraud | warps (the "linear" clipper and span drawer) | on |
| High | Gouraud | **perspective-correct** (the "perspective" clipper; w passed per vertex) | off |

* See-through polygons always take the Low path.
* **F1, F2, F3** switch Low, Medium, High at any time while the software renderer draws. These
  are hidden keys, read in its frame swap, and no menu mentions them.
* The software renderer shows no sign of texture filtering. HYPOTHESIS: none; its span drawers
  were not read.

### 2.8 PowerVR (CONFIRMED in code, briefly)

* The PowerVR renderer hands its triangles to the PowerVR SGL library (`sgltri_triangles`,
  `sgltri_render`) through one drawing context.
* The game sets only the background colour and some per-list values in that context. The SGL
  field names were not checked.
* PowerVR chips remove hidden surfaces per pixel by design (known hardware behaviour), which fits
  `ZBuffer=1` in `NCSETUP.INI`. HYPOTHESIS for this game.

### 2.9 Hidden screenshots and developer switches (CONFIRMED in code)

* **Alt + S** saves the screen as `shot000.TGA`, `shot001.TGA` and so on (`LS_SaveTGA`), in the
  game folder, then waits until the keys are let go. **Correction (2026-12-13, CONFIRMED in
  code):** only the Direct3D renderer (`D3D_LOW_AfterDrawing`, test at 0x4578FE) requires
  `Master=FALSE` in the `[LIBSYS]` section of `WIN.INI` (read with `GetProfileStringA`, default
  `TRUE`); the software (`PC_LOW_AfterDrawing`) and PowerVR (`POWER_WaitForEndOfDraw`) renderers
  test the keys alone. `Master` (0x946EF4) also changes `LS_Message`, `LS_ShutDown`, `DrawSync`,
  the directory and sound set-up and the exception handler, so the port does not change it.
* **The port** (`screenshots`, on, `[game] screenshots=1`): drops only the Direct3D test
  (0x457905), so Alt + S works in the default renderer. Run "shots 4" (CONFIRMED): 640 x 480
  pictures of the game's own frame (`reference/captures/win_iso/shots_4_SHOT006.png`), named
  `SHOT000.TGA` and up.
* **Shift, Ctrl and Alt come from DirectInput** (CONFIRMED in code): `LSI_UpdateKeyboard`
  overwrites the Windows key state's entries 0x10–0x12 with the real keyboard's (DirectInput keys
  for the left and right Shift, Ctrl and Alt). A tool that sends keys to the game's thread can't
  hold them, so the test used the test value `screenshots=2` (S alone).
* With `Master=FALSE` three more switches are read:
  * `Debug=TRUE` runs the video set-up with flag 0x101 instead of 1 and needs a 16-bit desktop
    ("In order to debug, Windows must be set in 16 bits mode"). HYPOTHESIS: a windowed mode.
  * `Info` sets one more flag.
  * `Symbol` loads the debug symbols.
* The keys are Windows key codes from `GetKeyboardState`, not DirectInput codes.
* HYPOTHESIS until Phase 3: modern Windows still reads an unmapped `WIN.INI` section from
  `C:\Windows\win.ini`. If so, the screenshot key could serve the reference captures.

## 3. The N64 (CONFIRMED as data unless marked)

The N64 draws with Nintendo's F3DEX2 microcode. The game keeps its drawing settings in small
ready-made display lists; `renderer.py n64` decodes them and shows the code that uses each one.

Both set-up lists below are sent by one routine, 0x80074B20. It also builds the frame's opening
commands and has two callers. HYPOTHESIS: it runs once per frame.

* **RDP set-up list** (0x8009FFD0, used at 0x80074CAC):
  * one-cycle mode;
  * **perspective-correct texturing**;
  * **bilinear filtering**;
  * noise dithering;
  * fog colour **black**;
  * drawing limited to 512 × 240.
* **Frame-start list** (0x8009FFA0, used at 0x80074CBC):
  * the viewport: a **512 × 240** picture;
  * smooth shading;
  * the fog's depth scale: multiplier −5,120, offset 5,120.
* **Picture size**: the colour-image commands draw into a **512-pixel-wide**, 16-bit picture. The
  linked video tables are libultra's standard ones (320 or 640 wide).
  * How a 512-wide picture reaches the screen has not been read.
  * The PS1 draws 320 wide.
* **Depth buffer**:
  * a fill list (0x800A25D0) clears the depth buffer every frame with the usual "far" value;
  * solid 3D polygons use depth compare and update;
  * see-through ones compare only (the N64's "translucent" depth mode);
  * the frame code at 0x80074D34 also switches the depth buffer, shading and culling on.
* **The 3D mode lists** (0x800A24D8–0x800A2678), each switched in by the drawing code:

| List | Used at | Texture | Depth | Blend |
|---|---|---|---|---|
| 0x800A24D8 | 0x80075DA0 | yes | none | fog blend (fog switched on) |
| 0x800A2508 | 0x80076000 | yes | none | see-through, about half: the list sets an alpha of 128 that the combiner takes off the vertex alpha |
| 0x800A2538 | 0x80076D14 | no | compare + update | solid |
| 0x800A2568 | 0x80076E18 | yes | compare + update | fog blend (fog switched on) |
| 0x800A2598 | 0x800771E0 | yes | compare only | alpha blend |
| 0x800A2610 | 0x80077EF4 | yes, with palette | compare + update | solid; also points drawing back at the picture after the depth clear |
| 0x800A2650 | 0x800781A8 | yes, with the texture's alpha | compare only | alpha blend |

* **Fog**:
  * The N64 uses its geometry chip's fog. The chip writes a per-vertex fog value, and the blender
    mixes the polygon with the fog colour (black).
  * The −5,120 / 5,120 scale is the reverse of libultra's usual fog setting, worked back by
    arithmetic: the fog fills the last 2.5 % of the depth range (975 to 1,000 of 1,000).
  * HYPOTHESIS: in game units that is near the draw distance; the projection's near and far
    values were not read.
  * Whether the N64 also still runs the shared code's software fade is not checked.
* **No add, no subtract**: the whole ROM holds eight render modes. None adds to the picture behind
  (no "memory × 1" term), so the PS1's add, subtract and add-a-quarter effects must be drawn some
  other way.
  * The search was the whole ROM for ready-made mode commands, plus the code for built ones: one
    found, a solid mode.
  * HYPOTHESIS: they are drawn as plain alpha blends. Not seen yet.
* **Brightness in the combiner**: the textured lists compute (shade − environment colour) ×
  texture. The environment colour is the "Light Management" darkness ([options.md](options.md)
  section 4). The untextured list computes (1 − environment) × shade.
* The **2D list** at 0x800A0FF0 (666 commands, textured strips) switches filtering **off** (point
  sampling), and the depth buffer and fog off. The RDP set-up list switches filtering back on
  when it is next sent.

## 4. Comparison

* **Filtering and perspective**: the PC's Direct3D renderer and the N64 both filter and correct
  perspective; the PS1 does neither. The N64 skips filtering for its 2D list; the PC filters
  everything, its 2D overlays included (HYPOTHESIS: they look softer than on the PS1).
* **Sorting**: the PS1 and the PC (as normally set up) sort with the ordering table; the N64 uses
  a depth buffer, so its sorting errors should be gone. The PC can do the same with one registry
  value (untested).
* **Draw distance**: the same 3,050 / 1,750 rule on the PS1 and PC (shared code); the N64 adds
  hardware fog to black.
* **Blending**: only the PS1 has all four modes. The PC loses subtract and the quarter strength.
  The N64 has neither add nor subtract.
* **Resolution**: PS1 320 wide, N64 512 wide, PC any 16-bit 4:3 mode the card lists (640 × 480
  at least).

**Best for the port: the PC's Direct3D renderer** (CONFIRMED as a property of the code; the look
HYPOTHESIS until the captures):

* it already corrects perspective and filters;
* its vertices carry real depth values, so a depth buffer can be switched on;
* a wrapper can take it to modern resolutions.

Its one loss against the PS1 is the subtract and quarter-add blending (B35).

## 5. For the port

* **Write the registry values the setup program writes** (`HAL\EnableHAL`, a chosen `ZBuffer`),
  or patch the defaults. Without them the game falls back to the software renderer (section
  2.1). **Done** for `EnableHAL`: the port's `direct3d_default` makes `HAL_Enable` start at 1
  (`HAL_Enable` at 0x4D1CE8 is written only by `LoadDirect3DSetup` and read only by
  `InitDevice`; [../PROXY.md](../PROXY.md)).
* **Depth buffer**: try it on (Phase 3/4). It should remove the ordering-table sorting errors.
  HYPOTHESIS: flat decals that rely on drawing order (shadows, splashes) could then flicker;
  test in the captures.
* **Subtract and quarter-add blending** (B35): Direct3D 5 cannot do them. The fix needs our own
  drawing path for those polygons: a hook in `D3D_DrawFaceList` that sends them through a newer
  graphics interface, alongside a wrapper. Phase 4; feasibility HYPOTHESIS.
* **Filtering as an option** (Phase 6): point sampling for a PS1-like look, bilinear by default;
  2D overlays could stay unfiltered as on the N64. **Done instead** (Phase 6): dgVoodoo2 adds
  mipmaps, anisotropic filtering and 4× multisampling; HD texture replacement judged too large
  for now ([../PROXY.md](../PROXY.md) "Picture quality and HD textures").
* **Draw distance** (Phase 6): `distfade` is one global (eased by the camera), so a longer view is
  a small patch. Beyond the fade the level builders' own limits apply (not read).
* **Screenshots**: `WIN.INI` `[LIBSYS] Master=FALSE` turns on Alt + S; useful for the captures
  (HYPOTHESIS until tried).

## 8. The draw path, for a replacement renderer (Phase 8 step 2; CONFIRMED in code, 2026-12-18)

Phase 8 puts our own back end (Direct3D 11) under the engine's draw lists. This section is the
boundary it takes over.

**The frame** (Direct3D renderer, `D3D_LOW_*`):

1. `D3D_LOW_BeforeDrawing` (0x457880): empties the frame lists (`D3D_ResetFaceList`), uploads the
   frame's textures (`LOWCARD_UploadFrameTextures`), clears the picture (`D3_ClearBmap`).
2. The game draws as on the PS1: GPU primitives into the ordering table, walked by `DrawOTag` ->
   `EMUL_DrawPrim` -> `D3D_LOW_drawPOLY_F / G / FT / GT`, `drawSPRITE`, `drawTILE`, `drawLINE_F2`.
   These clip, look up each texture (`D3D_GetHandle`, below) and append to the frame lists. The
   HUD and the menu text go the same way (sprites).
3. `D3D_LOW_AfterDrawing` (0x4578E0): `D3D_DrawFaceList` (0x46E170) sends the lists to Direct3D,
   then the Alt+S screenshot test.
4. `D3D_LOW_SwapScreen` (0x457A50): `D3_ScreenSwitch`, the flip.

**The frame lists** (plain arrays in NC.EXE's data; the counts are zeroed each frame):

| What | Address | Record |
|---|---|---|
| vertices | 0x6CEF98 (room for 16,384), count 0x772F98 | `D3DTLVERTEX`, 0x20 bytes: screen x, y, z, rhw, colour, specular, u, v: already transformed, lit and faded |
| faces | 0x74EF98, count 0x772F9C | 0x14 bytes: texture handle (0 / -1 none), flags, (unknown), vertex count, first vertex; a triangle fan |
| see-through faces | 0x76CF98 (1,024), count 0x772FA0 | the same; used only with a depth buffer (section 2.4): without one every face, see-through ones too, is in the first list in table order |
| lines | 0x771F98 (1,024), count 0x772FA4 | first vertex of a pair; drawn with an index list at 0x76AF98 |

**Drawing** (`D3D_DrawFaceListPolygone` 0x46DB50, `...Transp` 0x46DD00, `D3D_DrawLineList`
0x46DEB0): the device is the `IDirect3DDevice2` at 0x5B3490, and only three of its methods are used
here: `SetRenderState` (+0x5C), `DrawPrimitive` (+0x74: triangle fan, TL vertices, flag 4) and
`DrawIndexedPrimitive` (+0x78, the lines). Render states are set when the handle or flags change
from the face before:

| Face flags | Meaning |
|---|---|
| (flags & 0x3E) == 0 | plain: texture blend 2 (modulate), the default source / destination blend |
| flags & 0x14 (and the card can add) | adding: source ONE, destination ONE |
| any other bit of 0x3E | the card's alpha blend; texture blend from 0x5B3550 |
| 0x40 | Gouraud shading, else flat |
| handle 0 / -1 | no texture |

**Textures**: `D3D_GetHandle` (0x461CB0, `__fastcall`: texture page, palette, &u, &v, &size, blend
mode) returns the Direct3D handle of a cached texture made from a PS1 texture page and palette.
In the normal mode the cache holds 64 x 64 tiles per (page, palette) and returns the tile's base
u, v and size (64 or 128), so a vertex's u = (PS1 u - base) / size. One handle = one tile (checked
on 50 handles of a frame). The pixels come from the PS1 video memory the game imitates:

* `LoadTPage` (0x451690, `__fastcall`: pixels, colour mode 0/1/2 = 4/8/16 bits, abr, x, y in 16-bit
  words, width and height in texels) and `LoadClut` (0x451730: 16 colours at x, y; palette word =
  x / 16 | y << 6) feed `TEXTURES::ajoute` (pages kept as 256 x 256 index pictures) and
  `PALETTES::ajoute` (only a Direct3D palette is kept). So a renderer that wants the PS1 data must
  copy it at those two calls; the capture patch keeps such a mirror (1024 x 512 words).
* The texture object (`D3D_LOCAL_TEXT`) makes one variant per PS1 blend mode by rewriting the
  16-colour palette (`D3D_LOCAL_TEXT::preprocess`; the palette in ARGB from
  `D3D_LOW_ajoutePalette`, colour 0x0000 = alpha 0, others alpha 255):

| Blend mode | PS1 | The Direct3D variant |
|---|---|---|
| -1 | opaque | as loaded |
| 0 | half and half | every visible colour alpha 0x80 |
| 1 | add | unchanged when the card can add (the face is drawn adding; on other cards alpha approximations) |
| 2 | subtract | **black, alpha = min(255, 2 x the brightest channel)**: the darkening stand-in for subtract (B35); the shadows use it |
| 3 | add a quarter | as 1 (full add on a card that can add) |

**Not in the lists**: `D3D_LOW_DrawBmap` / `DrawString` (DirectDraw bitmaps: HYPOTHESIS the
loading pictures and the system font) and the films.

**Checked with a capture** (run "rcap 1"; patch `render_capture`, `[render] capture_every`):
the lists were written just before `D3D_DrawFaceList` and the game's screenshot just after, for
six frames (the title menu, a demo in Highgate cemetery's crypt). `tools/render/rcap_view.py`
redraws a capture beside the screenshot: **the whole frame is there**, scene, characters, particles, mist, HUD and menu text, in the same places
and order. Every face's texture handle was among that frame's `D3D_GetHandle` answers (873 and
797 faces). 0 faces in the see-through list (no depth buffer). So a back end that draws these
lists draws the game.

**Textures too** (run "rcap 2"): with the video-memory mirror and the rules above (texel = tu x
size + base, perspective with rhw, texture x vertex colour / 255, the per-mode variants, the face
flags' blending), the redraw matches the game's screenshots to a mean difference of 5.0-6.9 colour
levels in 7 of 8 frames (92-96 % of pixels within 24 levels; untextured: 53-134), 10.9 in a close-up
of a wall. What is left is filtering: the game filters bilinearly, the viewer takes the nearest
texel. Shadows (subtract mode), the health bar (half), fire and mist (add) all come out as in the
game.

**The game's blend settings, read at run time (CONFIRMED, run "r11 b"):** source blend 5
(source alpha), destination 6 (inverse source alpha), texture blend for see-through faces 4
(modulate-alpha), "can add" 1. Plain faces use texture blend 2 (modulate) with that same blending,
so a texel's alpha always counts (colour 0 = see-through). The face flags (CONFIRMED in
`D3D_DrawFaceList` at 0x46F170): the PS1 blend mode 0/1/2/3 sets 0x2/0x4/0x8/0x10, and the PC
halves the colour of mode-3 faces; 0x20 = a cut-out face (opaque tile with see-through texels,
blended); 0x40 Gouraud; 0x1 set by this path.

### 8.1 Our Direct3D 11 drawer, first stage (`render_d3d11`, 2026-12-18)

`port/src/winmm/render11.c`. At the call of `D3D_DrawFaceList` (0x4578F4) it draws the same lists
with Direct3D 11 into an image of its own; the game still draws the screen (through dgVoodoo2).
How:

* **textures as a PS1 emulator's GPU renderer does it**: the video-memory mirror (1024 x 512
  16-bit words) goes to the GPU as one texture, re-sent when `LoadTPage` / `LoadClut` changed it;
  the pixel shader finds each texel (tile of the handle, 4/8/16-bit page, palette), filters
  bilinearly inside the tile (wrapping, as the game's 64/128 tiles do) and applies the rules. A
  handle's tile is recorded at each `D3D_GetHandle` answer (no handle went missing in any run);
* vertices: D3DTLVERTEX x, y + 0.5 (Direct3D 5 pixel centres are whole numbers, Direct3D 11's
  halves), w = 1/rhw put back so texture and colour are perspective-correct; fans become
  triangles; flat faces take the first vertex's colour; no depth buffer, list order kept;
* `[render] blend=pc` (default): the game's rules (above) exactly; `blend=ps1`: the four PS1
  modes for real (B/2+F/2, B+F, B-F with reverse-subtract blending, B+F/4), on texels whose
  colour has bit 15; the others of such a face drawn opaque first (two passes per face);
* `[render] scale` 1-8: the image at 1-8 times the game's resolution from the same lists (the
  positions have sub-pixel precision: 88-93 % of x values are fractional); `filter=nearest` to
  turn filtering off.

**Checks** (`tools/render/r11_compare.py`, ours brought to the game's size and 16-bit colour):

| Run | Settings | Mean difference to the game's screenshot | Pixels within 8 levels |
|---|---|---|---|
| r11 c | scale 1, blend pc | **0.46-1.62 levels** (8 frames) | 97.1-99.0 % |
| r11 d | scale 3, blend ps1 | 1.23-4.57 (the difference is the blend modes) | 82.7-98.0 % |

At scale 1 with the game's rules **our drawer reproduces the game's frames** (CONFIRMED): what is
left is a pixel line along some polygon edges (rounding between dgVoodoo2's rasteriser and ours).
With `blend=ps1` the hero shadows on the title screen (subtract mode) come out dark as on the PS1,
where the PC game shows them barely (CONFIRMED against a PS1 USA capture: the floor under Nadia,
`reference/captures/win_iso/r11d/shadow_cmp.png`): **B35's subtract fixed** in our drawer. The
mist in the crypt is dimmer than on the PC (add-a-quarter); that it matches the PS1 there is
HYPOTHESIS (no matching PS1 scene checked). At scale 3 the edges are clean and the 16-bit banding
is gone, same art.

### 8.2 On screen through the back buffer (`[render] output=backbuffer`, 2026-12-18)

What draws outside the lists (CONFIRMED in code): `D3D_LOW_BeforeDrawing` clears with the
viewport's Clear, the game fills the lists, `D3D_LOW_AfterDrawing` calls `D3D_DrawFaceList`, then
`D3D_LOW_SwapScreen` -> `D3_ScreenSwitch` flips (`LS_FlipBmapEx`). **Loading pictures**
(`D3D_LOW_DrawBmap`) copy a picture into the screen bitmap and flip by themselves: frames of their
own, never mixed with the lists. **Text** (`D3D_LOW_DrawString` -> `LS_DrawString`) is drawn by
software into the screen bitmap. **Films** (`BN_PlayMovie`) switch the video mode and run their
own player.

So the first on-screen route keeps all of that: at `D3D_DrawFaceList`'s call our drawer locks the
game's screen bitmap (`_BMAP` at [0x5B3458]: +0 bytes per row, +4 width, +8 height, +0xC pixels,
+0x1C bits, +0x2C format 4/8 = 5-5-5, 0x10 = 5-6-5; `LS_LockBmap` 0x456300 / `LS_UnlockBmap`
0x456370, bitmap in ecx), loads what it holds into our image, draws the faces over it, writes the
result back and skips `D3D_DrawFaceList`. dgVoodoo2 keeps the window and presents it. The game's
resolution and 16-bit colour stay (`scale` is ignored here).

Checks: run "r11 e" (demos, `blend=pc`): the screen at frames 150-1200 against the game's own
renderer in run "rcap 2": mean 0.46-1.62 levels, 61-90 % of pixels bit-identical, 97-99 % within
one 16-bit step (CONFIRMED). Run "r11 f" (`blend=ps1`, a new game into Chelsea): menus with the
heroes' shadows, character select, the menu fade, the level's briefing picture and play all on
screen as expected; 30.00 frames a second with 0-1 late frames, as without the drawer (CONFIRMED).

### 8.3 Our own window and swap chain (`[render] output=screen`, 2026-12-18)

**The display set-up, found on the way (CONFIRMED, runs "r11 h", "r11 i"):** with dgVoodoo2's
default `AppControlledScreenMode = true` the game's own request for exclusive full screen wins
over `FullScreenMode = false`: the display really switches to 640 x 480 (DXGI and the monitor
queries inside the game both said 640 x 480; a desktop screenshot showed only that). So the
earlier runs were in exclusive full screen, not "in a window" as Phase 3 wrote. In exclusive full
screen Windows composes no other window over the game. With `AppControlledScreenMode = false`
dgVoodoo2 keeps the game in a window (`test_install.py` now writes that; the drawer reads the
installed `dgVoodoo.conf` and falls back to `output=backbuffer` if it is still true).

How it works (`render11.c`, the presenter):
* **our window**: a disabled child window over the game window's inside (mouse passes through,
  `HTTRANSPARENT`), with a **flip-model** DXGI swap chain. A blit-model one does not show: a
  child window has no surface of its own and draws into the parent's, which dgVoodoo2's own
  flip-model swap chain covers (run "r11 i", black). If the game window is made anew, ours is.
* **the window's size** (`[render] window`): `game`, `2x` (default) ... `8x` (the game window's
  inside set to that, shrunk to fit the work area, aspect kept), or `desktop` (the game window
  made borderless over the whole monitor). At most 20 resizes, so it never fights anything.
* **at each flip** (`D3D_LOW_SwapScreen` 0x457A50, hooked; it also serves the loading pictures):
  a 3D frame (our drawer drew the lists; the game's `D3D_DrawFaceList` skipped) is shown from our
  image, drawn at `scale` (auto: the smallest whole number that fills the window's height, at most
  8) and filtered down or up into the window, 4:3 kept with black bars; a frame without lists is
  shown from the game's screen bitmap (read as for 8.2), filtered up; text the game wrote by
  software that frame (`D3D_LOW_DrawString` 0x457A90, hooked) is laid over our image (its black
  pixels left out; HYPOTHESIS that nothing else is written by software over 3D frames: the demos
  and the Chelsea start wrote none). `[render] vsync` (1) for the present.
* **films** (`BN_PlayMovie` 0x449ED0, hooked): our window hides while one plays and comes back after
  (the opening film in every run).

Checks:

| Run | Settings | Result |
|---|---|---|
| r11 k | demos, `window=2x` (1280 x 960, image 1280 x 960), blend pc | our frames brought to 640 x 480 against the game's renderer (run "rcap 2"): mean 0.79-1.16 levels, 98.3-99.3 % within one 16-bit step; frame rate as without the drawer |
| r11 l | new game, `window=desktop` (1920 x 1080; image 1920 x 1440 shown at 1440 x 1080), blend ps1 | title with the PS1 shadows, character select, the opening film, Chelsea, a fight with its HUD: all shown; 30.00 frames a second, 2-7 late frames per 30 s (0-1 without our window; the causes were the vertex buffer and records.ini, see 8.5, fixed) |

What the window recordings show (`reference/captures/win_iso/r11l/screens.png`, `detail.png`): the
same art, colours and darkness, with the edges drawn at the monitor's resolution.

### 8.4 Mipmaps and anisotropic filtering (`[render] filter`, 2026-12-18)

dgVoodoo2's mipmaps and 16x anisotropic filtering (Phase 6) work on the game's Direct3D textures,
so they never reached our drawer, which read each texel straight from the PS1 video-memory copy.
Now (`render11.c`, "the mipmap cache"):
* each tile a frame uses (texture page, palette, base u, v, size) is decoded once on the CPU, as the
  shader decodes it (palette look-up, colour 0 see-through), into one slice of a texture array per
  tile size (512 x 64, 256 x 128, 48 x 256 texels), with every smaller level made by 2 x 2
  averaging; colour and alpha are averaged as they are, so a see-through texel counts as the
  bilinear filter counts it (the game's own look, edges included); a second array holds the PS1
  semi-transparency bit for `blend=ps1`;
* the faces sample it with the hardware's anisotropic filter, wrapping in the tile like the game's
  textures; the PC blend-mode variants (half: alpha 0x80; subtract: black with alpha 2 x the
  brightest channel) are applied after filtering;
* when the game loads pixels or a palette (`LoadTPage`, `LoadClut`), the slices that read from that
  part of video memory are decoded again at their next use; the least recently used slice makes
  room when a size is full (then, if all are in use this frame, a face is drawn the old way).

`[render] filter` = `anisotropic` (default), `trilinear` (mipmaps, no anisotropy), `bilinear` (as
before: no mipmaps), `nearest`; `[render] anisotropy` = 1 ... 16 (16).

Checks (with `render_capture` on, each capture is drawn twice from the same lists: `R11Cnnnn.TGA`
with the cache, `R11Bnnnn.TGA` the old way, so the two are the very same frame):

| Run | Result |
|---|---|
| r11 n | a fault: tiles in the lower half of video memory (the HUD, gargoyles, the hero's head) came out as noise: the page's y was left out of the decoding. Fixed |
| r11 o | new game into Chelsea, 1920 x 1080 (image 1920 x 1440), blend pc: the same picture, brightness identical to 0.01 levels, mean difference 0.02-0.09 levels, 0.03-0.14 % of pixels moved by more than 8 levels; those are the far cobbles and far textures, now smoother (`reference/captures/win_iso/r11o/mip_cmp.png`, old left). Cache: 92 tiles at the title; then about 30 a second decoded again because the game reloads video memory as it plays (3804 in 125 s, none pushed out, no face drawn the old way); 30 frames a second |
| r11 p | demos, blend ps1: same picture as the old way (mean difference 0.04-0.15), the PS1 shadows on the title screen kept |

**Honest note:** at these resolutions the game's textures are mostly drawn larger than their own
texels (each texel covers several pixels), so the mipmaps only change distant surfaces, and the
game's darkness hides much of the distance. The gain is less shimmer on far floors and walls
while moving (HYPOTHESIS for the moving case: the captures are still frames). At `window=game`
(640 x 480, `scale` 1) it matters more.

### 8.5 Frame time: the late frames (2026-12-18)

A frame is "late" when the game's work between two frame-cap waits takes more than 1/30 s
(timing.c). With our window, runs had 2-9 late frames per 30 s, against 0-1 without it. The drawer
now logs every 900 flips how long its parts take (mean / longest / frames over 8 ms): our drawing,
split into the video-memory upload, the faces and tile decoding, and handing the draws to
Direct3D; our present; the game's own flip. Two causes, both CONFIRMED by measurement:

1. **The vertex buffer.** Each frame mapped all 5.6 MB of it with "discard", so the driver
   found a fresh buffer every time: handing the draws over took 3.3 ms a frame on average, with
   peaks of 9-22 ms (run "r11 r"). Now it is a ring: each frame writes after the last one
   (`NO_OVERWRITE`), and back at the front a GPU event query from the end of the last lap makes
   sure the GPU is past it, so no discard is needed. A discard on every wrap still cost 5-9 ms
   (run "r11 u"). Now our drawing takes 0.36-0.43 ms a frame on average and 1.2-2.9 ms at the
   longest during play (runs "r11 v", "r11 za").
2. **records.ini, not the renderer.** The late frames that were left came at the same moments in
   every run, about every 10 s, while none of our steps was slow. Logging each frame's work
   showed the cause: the `records` patch (Phase 6) saves the play time every 10 s with 13
   `WritePrivateProfileString` calls, and each call reads and rewrites the file. That took about
   20 ms on the game's thread, so those frames took 24-26 ms with the game's own renderer (run
   "r11 y base") and 33-47 ms with ours (run "r11 y"). Now the file is built in memory and written
   at once (to `records.tmp`, then moved over `records.ini`, so a game closed mid-write keeps the
   old file). The 10-second save runs on a worker thread; the others (a death, a level, an
   achievement) are still written at once.

Our present took 0.1-1.7 ms (the flip-model swap chain waits for nothing in a window), so vsync was
not a cause (the HYPOTHESIS in 8.3 was wrong). After both fixes: **0 late frames** in every 30 s of
play, at `window=desktop` (run "r11 z") and at `window=2x` with blend ps1 (run "r11 za"). The new
records file was read back at the next start (337 s played).

### 8.6 Widescreen with our renderer (2026-12-18)

The `widescreen` patch (widescreen.md) makes the game itself draw at a wide resolution: the frame
lists hold a wider screen (Hor+ 3D out to the edges, 2D 4:3 in the middle), and the game's
screen bitmap has the wide size. Our drawer takes its size from that bitmap and keeps its shape,
so it needed no change. Saved mode 1280 x 720 (registry `VideoMode\Mode`), CONFIRMED:

| Run | Settings | Result |
|---|---|---|
| ws r11 a | demos, `output=image`, `scale=1`, `filter=bilinear` (the game draws the screen; our image beside it) | our 1280 x 720 frames against the game's: mean difference 0.33-1.40 levels, 98.3-99.4 % within 8 levels, as at 4:3 |
| ws game | the same route as below with the game's renderer (a script slip kept `output=image`) | the reference recording: dgVoodoo2's 1280 x 720 picture |
| ws r11 b | new game into Chelsea, `output=screen`, `window=desktop`, captures every 400 frames | borderless 1920 x 1080, image 2560 x 1440 (scale 2), the picture filling the monitor at 16:9: title, character select, Chelsea and a fight as the game's own widescreen (the wider view, the HUD and text 4:3 in the middle); the briefing picture 4:3 with black sides. 2-3 restarted frames per 30 s, exactly at the captures (two 2560 x 1440 images saved each time) |
| ws r11 c | the same without captures, `window=2x` (1678 x 943: 2560 x 1440 shrunk to the work area), `blend=ps1` | **0 late, 0 restarted** in every 30 s of play; our drawing 0.42-0.46 ms a frame |
| ws r11 d | as "ws r11 c", 40 s; the game window's area alone grabbed from the screen at 25 s | the whole 16:9 title picture in the 1678 x 943 window (`ws_r11d_window.png`) |

A recording note: the window recording of "ws r11 c" is 1280 x 720, the top-left part of the
1678 x 943 window, so it looks zoomed in. The recorder took the window's size before our first
resize (at 0.5 s); in the 4:3 runs it happened to start after it. The window grab of "ws r11 d"
shows the picture itself is whole. HYPOTHESIS: a race between `run_game.py`'s recorder and our
resize; `window=game` or `desktop` avoid it.

### 8.7 Under Wine (Linux, 2026-12-18)

Tried in this PC's WSL 2 with Wine 10.0, started as `port/linux/ncport.sh` does it (Wine's own
DirectDraw, our `WINMM.dll` first) but without the virtual desktop (`--desktop off`), so that
`winekeys.exe` and the game share Wine's desktop (with a virtual desktop the second `explorer`
failed with an X error, `BadWindow` on `X_CreateWindow`). This WSL has only Mesa's software
OpenGL (llvmpipe), so Wine's Direct3D 11 is drawn by the CPU: the speeds below are not those of a
Linux PC with a GPU driver.

What was found and fixed (CONFIRMED by running):
1. **Wine's HLSL compiler** (vkd3d-shader) rejects `SampleGrad` on a texture array with 2-component
   gradients ("Can't implicitly convert from float2 to float3"); Microsoft's takes 2, as documented.
   The drawer now tries once more with `NCP_GRAD3` defined (3 components, 0 for the array index)
   when the first compile fails, and logs it. Before that the drawer switched itself off (run
   "linux r11 a").
2. **dgVoodoo.conf** is not read under Wine (`wine_get_version` in ntdll): the launcher uses Wine's
   DirectDraw, so the `AppControlledScreenMode` fall-back to `output=backbuffer` does not apply.
3. **Flicker**: under Wine a child window draws into its parent's X window, so the game's own flip
   (an empty frame: its face drawing is skipped) and our present took turns; half of the window
   grabs were black (run "linux r11 d"). Now when our window has shown the frame, the game's flip
   is left out (`D3D_LOW_SwapScreen` runs only its `UpdateCriticalEvent` call); frames we do not
   show (films, a failure) still flip. `[render] game_flip = 1` puts the flip back. Run "linux r11
   e": 11 of 11 grabs show the picture. On Windows the same saves 0.6 ms a frame (the hidden
   dgVoodoo2 present) and changes nothing seen (run "r11 zb": film, briefing, play, a fight;
   0 late frames).

| Run | Settings | Result |
|---|---|---|
| linux r11 a | `output=image`, captures every 10 frames | the shader did not compile (1. above); the game went on with its own renderer at 2.6-3.3 frames a second |
| linux r11 b | the same after fix 1 | our frames against Wine's own renderer: mean 0.0-2.5 levels, 99.2-100 % within 8 levels. The hallway mist is darker in Wine's own picture (7.8 against 11.5 with dgVoodoo2 on Windows) and the same in ours under Wine and on Windows (12.9 / 13.8): the difference is Wine's renderer, not ours (HYPOTHESIS for its cause) |
| linux r11 c, d | `output=screen` (window 2x: 1280 x 960) | our window and flip-model swap chain up under Wine; the loading picture, a demo, then (d) a new game: Chelsea's briefing, play and a fight shown by our renderer; 13-17 frames a second against 2.6-3.3 with the game's renderer (both on llvmpipe); half the grabs black (3. above) |
| linux r11 e | as "d" with the game's flip left out | no black grabs; 17-20 frames a second |

The window grabs (`reference/captures/win_iso/linux_r11*_*s.png`) are cut to the game window's
inside; nothing else of the screen was kept.

### 8.8 Multisampling (2026-12-18)

`[render] msaa` = 1 (off), 2, 4 (default) or 8 samples a pixel. The faces are drawn into a
multisampled image of their own and resolved (the samples of each pixel averaged) into the
drawer's image after the last face, so the captures, `output=backbuffer` and the presenter read
the same image as before. With `output=backbuffer` the game's screen is first drawn into every
sample (our faces go on top of it, as before). The drawer takes the most samples up to `msaa`
that the card reports for the format, and no more than 512 MB for the multisampled image; the log
says what it got ("image 640x480 ..., 4 samples a pixel"). 4 is the default because the port's
dgVoodoo2 already gives the game's own renderer `Antialiasing = 4x` (test_install.py): with it our
renderer has the edges the port already had. With `render_capture` a third picture,
`R11Annnn.TGA`, is the same frame drawn with one sample a pixel.

Only polygon edges are smoothed: the inside of a face (textures, PS1 shading) is drawn once a
pixel, so nothing else changes, and the cut-out edges inside textures (see-through texels
dropped by the pixel shader) stay as sharp as on the original (no alpha-to-coverage).

| Run | Settings | Result (CONFIRMED) |
|---|---|---|
| msaa a | `output=image`, scale 1, msaa 4, 8 captures from the title to a fight in Chelsea | multisampling changes 0.5-1.8 % of the pixels (edges; mean 0.12-0.38 levels); our image is closer to the game's own (with dgVoodoo2's 4x) on all 8 frames: mean 2.39-4.52 levels against 2.64-4.72 with one sample. `msaa_a/edges_6.png`: the stair-steps along the sleeves and collar gone |
| msaa b | `output=screen`, `window=desktop` (1920x1080, image 1920x1440 x 4 samples) | 0 late frames in play, 30 frames a second; our drawing 0.38-0.41 ms a frame on the CPU (0.39-0.44 without, run "r11 zb"), present 0.13-0.14 ms |
| msaa c | `output=backbuffer`, msaa 8 | the game's screen under our faces as before (menus, text, play); 8 samples a pixel; 0 late in play |

**Not done yet / open:**
* a Linux PC with a real GPU driver (and Proton, DXVK) is still untested: HYPOTHESIS that our
  renderer runs at full speed there;
* lines (`D3D_DrawLineList`; none in any capture so far) and the see-through list (drawn by us,
  empty without a depth buffer).

### 8.9 2D: sharp sprites and the HUD at a wide screen's edges (2026-12-18)

**Telling 2D from 3D in the lists (CONFIRMED in 32 captures: menus, demos, Chelsea, widescreen):**
the HUD, menu letters and other sprites are faces whose vertices all carry the same rhw, about
22.8-23.1, with z just under 0.11 stepping down a little from one 2D face to the next; they come
last in the solid list. No 3D face came above rhw 6 (a few 3D faces with one rhw for every
vertex had 0.2-1.9). So a face is 2D when all its vertices have one rhw above 10 (`r11_is_2d`).
Nothing in the game had to be hooked for it.

**`[render] sharp_2d=1`** (off by default): a 2D face is sampled "sharp bilinear" from the exact
texels (not the mipmap cache): within a texel the colour is that texel's, and only over about one
screen pixel at its edges is it blended with the next (k = screen pixels a texel from the
gradients; at k <= 1 plain bilinear, so at the game's own size nothing changes). The game's own
pictures shown without lists (loading pictures, the level briefing) are filtered up the same way
(`ps_sharp`). Text the game writes by software was already laid over with point sampling. The
art is unchanged: the PS1 / PC sprites drawn at 4x stay as crisp blocks instead of a blur. Runs
"hud a" / "hud b" (Chelsea, `scale=4`, captures): `hud_b/hud_sharp_compare.png` (left off, right
on: health tube and bar); the combo hint "Triple Strike" sharp; no seams or bleeding seen.

**`[render] hud=edges`** (default `center`, off): with the `widescreen` patch the game keeps 2D in
a 4:3 area in the middle. The drawer groups each list's 2D faces (boxes that touch or come within
1/80 of the height, in the game's order; faces wider than half the 4:3 area neither join nor
move) and moves a group whose middle lies in the left or right third of the 4:3 area out by the
side bar's width; groups in the middle third (centred text, the message boxes) stay. Only in
play: not paused (`game_pref` word 0 bit 0x40, set by the main loop's pause at 0x426B95 and
cleared at 0x426C05: CONFIRMED in code) and `current_menu` 0, 31-34 (the in-play boxes; the
number stays after the box closes, seen as 33 after a combo hint) or 100 and up (actions such
as Resume: seen in run "menu watch"); title, option and level-end menus stay as drawn. 2D points
are left alone by tween, so the shift holds in the in-between pictures. Runs "hud c" (gate on the
menu number only: after Resume the number was 33 and the HUD went back to the middle) and
"hud d" (1280 x 720, `sharp_2d=1 hud=edges`, pause and Resume): the health tube and bar at the
left edge in play and after Resume, the pause menu centred (`hud_d/hud_edges_sheet.png`);
about 5,100 faces moved in 1,800 frames. HYPOTHESIS: a HUD element on the right (none in these
runs) goes to the right edge the same way; menus with columns are kept out by the gate, other
in-play text not seen yet.

## 6. Open

* Which effects use the PS1's subtract and add-a-quarter modes, and how the N64 draws them.
* The PS1's dithering; the software renderer's blending and span drawers; PowerVR's context
  fields.
* The N64: how the 512 × 240 picture is shown; the fog's distance in game units; whether its
  shared software fade still runs.
* What `NCSETUP.EXE` writes, and whether players' installs have the `HAL` values (Phase 3).
* Everything on screen: reference captures.

## 7. Tool

```
.venv\Scripts\python.exe -I tools\engine\renderer.py pc            the start-up Direct3D settings
.venv\Scripts\python.exe -I tools\engine\renderer.py pc --all      ... and the per-batch blending
.venv\Scripts\python.exe -I tools\engine\renderer.py n64           the N64 set-up lists, with users
.venv\Scripts\python.exe -I tools\engine\renderer.py n64 0x800A24D8 0x800A2678   any range
```
