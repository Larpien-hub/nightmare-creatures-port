# Feature matrix: which version does each aspect best

Phase 2 deliverable (brief: "for every aspect (graphics, models, textures, camera, controls,
combat feel, enemy behavior and AI, level layout and content, difficulty, music, sound,
cutscenes, UI, bugs, extras), say which version does it best and why, with evidence").
**First version, 2026-12-04**: built from the Phase 1 findings only. Where they cannot answer,
the row names its **open check**, the Phase 2 step that will settle it ([NOTES.md](NOTES.md),
Phase 2 plan). **Updated 2026-12-05** with the menus and options of every version
([engine/menus.md](engine/menus.md)): Controls, Difficulty, UI, Extras and the PC's display
choosers; and the same day with the **cutscene quality** measurements and what the N64 shows
instead ([formats/videos.md](formats/videos.md), Quality and N64 sections): Cutscenes, Level
layout, Extras; and again with the **players' bug reports** and the PC code read to match them
([BUG_LIST.md](BUG_LIST.md) section 7, [engine/pc-system.md](engine/pc-system.md),
[engine/timing.md](engine/timing.md)): Graphics (PC renderers, modes, frame cap), Controls,
Bugs, Extras; and with the **model differences**, every N64 mesh paired with its PS1 Japan
counterpart ([formats/n64-models.md](formats/n64-models.md), "Compared with PS1 Japan"): Models;
and with the **controls code** of all six programs ([engine/controls.md](engine/controls.md)):
Controls. **Updated 2026-12-06** with the **combat numbers** of all six versions
([engine/combat.md](engine/combat.md)): Combat feel, Enemy behaviour and AI, Difficulty, Bugs.
The same day the base was recommended ([BASE_ENGINE.md](BASE_ENGINE.md)), and the last section
below now points to it.

Labels: **CONFIRMED** = the code or the data says so; **HYPOTHESIS** = a reading still to test.
Nothing has been run yet (the reference captures are the first step of Phase 3), so every
judgement of how something *looks, sounds or feels* is HYPOTHESIS. "Best so far" is the best
the evidence supports today, not a final choice: the final choices are made one by one in
Phase 4, against reference captures.

## Summary

| Aspect | Best so far | Why, in short | Confidence | Open check |
|---|---|---|---|---|
| [Graphics](#1-graphics) | PC (Direct3D) | the same art as the PS1, perspective-correct and filtered by PC 3D hardware, with real depth values; the only version a modern resolution can reach without emulation; loses the PS1's subtract blending (B35) | renderer CONFIRMED in code; the look HYPOTHESIS | on screen, in the captures; which effects use the subtract mode |
| [Models](#2-models) | PC = PS1 Europe = Japan | the complete, identical model set; the N64 has the same models with about 10 % fewer faces (mostly back sides), a few re-cut, two new templates | CONFIRMED | what uses the N64's templates 362/363 |
| [Textures](#3-textures) | PC = PS1 Europe = Japan | full-size pages, uncensored; N64 halves the character pages | CONFIRMED | the PC's 640 × 480 JPEG pictures |
| [Camera](#4-camera) | PS1 USA / Japan behaviour: the PC code with its 30 fps cap back and the speed limit fixed; the N64's full fight draw distance as an option | the same camera and numbers in all six programs; the PC and N64 tie the camera's tightness and speed to the frame rate | CONFIRMED in code; feel HYPOTHESIS | how it feels at 30 / 60 / 144 fps (Phase 3) |
| [Controls](#5-controls) | PC remapping, with the PS1's analog stick code switched on or the N64's proportional control; Japan's / the N64's vibration | only the PC reassigns actions (9, keyboard or joypad), but it reports a digital pad, so its stick is four on/off directions; the PS1 stick walks on a half push and runs on a full one; on the N64 the turning speed follows the push | CONFIRMED in code; feel HYPOTHESIS | how each feels (Phase 3); the real stick ranges |
| [Combat feel](#6-combat-feel) | PC = Europe (Classic) with B36–B38 fixed; Japan's upgrade rewards as an option | the same formulas everywhere; PC = Europe = Germany = Japan in every number; the USA (older tuning) and the N64 (item immunities, six creatures changed) differ | CONFIRMED as code and data; feel HYPOTHESIS | – (numbers done 2026-12-06); how fights feel (Phase 3) |
| [Enemy behaviour and AI](#7-enemy-behaviour-and-ai) | PC = Europe = Japan (Hard) | the same creature code on the main line | CONFIRMED (PS1, PC); N64 open | N64 AI code |
| [Level layout and content](#8-level-layout-and-content) | Japan's data (with fixes); USA and N64 extras as options | newest main-line edit; N64 and USA edits differ | CONFIRMED (data); value of each edit: HYPOTHESIS | look at the edits; N64 level 22 |
| [Difficulty](#9-difficulty) | Japan, plus the N64's "Adrenaline" switch and its View Combos switch for the combo hints | the widest Easy / Hard spread; the N64 can switch the health drain off and gives the hints on either difficulty | CONFIRMED as code | – (done 2026-12-05) |
| [Music](#10-music) | PS1 CD audio, mixed: Europe's full `GOTHIK5`, USA stingers, N64 `BONUS` | clean CD source; each region has a piece the others lack | CONFIRMED (measured); taste by ear | listening test (boss masters) |
| [Sound](#11-sound) | PC (with B20 fixed) | 16-bit PCM, no ADPCM loss, same recordings | CONFIRMED (formats); audible gain HYPOTHESIS | sample-rate survey; boss takes by ear |
| [Cutscenes](#12-cutscenes) | PS1 STR pictures (USA logo; USA = Europe = Germany otherwise), the full PS1 game-over clip; sound: no winner yet | 24-bit colour against the PC's 5 bits per channel, finest MDEC settings, no colour blocks; the PC also lowers the saturation | CONFIRMED as data; the intro's intended brightness HYPOTHESIS | the intro's grade (PC brighter); listening test; N64 scenes in an emulator |
| [UI](#13-ui) | PC menus, with console extras added | the PC alone has resolutions, details, remapping and slots; the consoles add a music volume slider, Screen Management, View Map, a combo list, level names | CONFIRMED as data / code | – (done 2026-12-05) |
| [Bugs](#14-bugs) | Japan fewest; USA and PC most | [BUG_LIST.md](BUG_LIST.md); players' reports matched to the code (section 7) | CONFIRMED for the code read; N64 code not checked | N64 program; reports R08–R11 |
| [Extras](#15-extras) | N64 (most), Japan (vibration) | story pages for every level, a song, rumble, Adrenaline switch, View Map, combo list, passwords | CONFIRMED as data / code; passwords by running | – (done 2026-12-05) |

## The six versions in one line each

| Version | Code | Level data |
|---|---|---|
| **PC** (`win_iso`, 1997-12-04, version 1.0) | the main line, with the developers' debug names; draws with Direct3D (DirectX 5), PowerVR SGL or software (its Glide renderer is never called) | = PS1 Europe (all 59 sets) |
| **PS1 Europe** (1997-09-15) | the main line, PAL (320 × 256, 50 Hz) | the reference |
| **PS1 Germany** | Europe's program with black blood, no menu band, two other sound-library routines | Europe's, re-saved |
| **PS1 USA** (1997-09-26) | an older snapshot without dozens of main-line fixes (HYPOTHESIS, strongly supported) | an earlier edit |
| **PS1 Japan** (1998-01) | the newest main line: newer Sony library, vibration, new options, retuned difficulty, two more fixes | Europe's plus fixes, re-encoded smaller |
| **N64** (date unknown) | own port of the code; only parts read (it uses Japan's two option bits for View Combos and vibration) | Japan's data, converted and edited, plus a level 22 |

Sources: [engine/versions.md](engine/versions.md), [formats/regional-levels.md](formats/regional-levels.md),
[formats/n64.md](formats/n64.md).

## 1. Graphics

| Version | What is known |
|---|---|
| PC | Draws through **Direct3D** (DirectX 5), **PowerVR SGL** or a **software** renderer, picked automatically (PowerVR whenever an `SGL.DLL` loads, else Direct3D); the **3dfx Glide** renderer is in the program but never called (CONFIRMED in code, [engine/pc-system.md](engine/pc-system.md)). `NCSETUP.INI` keeps per-card settings: `ZBuffer=1` only for PowerVR, `0` for 3dfx, Matrox Mystique, ATI Rage Pro, Riva 128 and "Exxtreme" (CONFIRMED in the file). Starts in and needs 640 × 480 at 16-bit; videos switch to 640 × 480 (CONFIRMED). Its "Display Options" menu offers the card's **16-bit, 4:3 modes, at most 16**, that leave over 1 MB of video memory ("Resolution : W X H"), and the card's detail levels ("Details : name") (CONFIRMED as code, [engine/menus.md](engine/menus.md)). **No frame cap**: the PS1 draws at most 30 frames a second (25 in Europe), the PC as many as the screen flip allows, which speeds up everything the game steps per frame (CONFIRMED in code, bug B26). **Renderer** (CONFIRMED in code, 2026-12-05, [engine/renderer.md](engine/renderer.md)): the hardware renderers are listed only when the registry value `HAL\EnableHAL` is set, else software only. Direct3D textures are **always perspective-correct** and **bilinear-filtered whenever the card can** (no switch, no mipmaps); polygons are drawn in the PS1's ordering-table order (far to near), with a **depth buffer only if `HAL\ZBuffer` is set**, which the setup file gives to no Direct3D card. Distance fade to **black** from 3,050 (1,750 in fights), complete 1,024 further on, as on the PS1. Of the PS1's four blend modes, **subtract becomes a 50 % mix and add-a-quarter a full add** (B35). "Details" exists only in the software renderer: Low = flat shading, Medium = Gouraud, High = Gouraud with perspective correction (hidden keys F1–F3) |
| PS1 | 320 × 240 at 60 Hz (USA, Japan); 320 × 256 at 50 Hz (Europe, Germany) (CONFIRMED in code). The console draws textures without perspective correction and without filtering (known behaviour of the hardware, not tested here); the game cuts near polygons smaller so the warping shows less, sorts with an ordering table, and fades far colours to **black** (far colour 0, CONFIRMED in code, [engine/renderer.md](engine/renderer.md)). All four blend modes (half, add, subtract, add a quarter) |
| N64 | Nintendo's F3DEX2 microcode (CONFIRMED); the PS1 textures as 64 × 64 tiles, character pages at half size (CONFIRMED); **lighting re-made brighter** (sector shade values about 220–255 against 100–140; CONFIRMED); a `LOAD_FOG` loading step (CONFIRMED as text; meaning HYPOTHESIS). Its "Light Management" option is the brightness slider every version has (CONFIRMED as data), but it works the other way round: it lowers a darkness value (128 − slider) that the graphics chip takes off the shade, where the PS1 and PC add the slider to the shade (CONFIRMED in code, [engine/options.md](engine/options.md); HYPOTHESIS: the brighter shades make up for it; to compare on screen). **Renderer** (CONFIRMED as data, 2026-12-05, [engine/renderer.md](engine/renderer.md)): draws a **512 × 240** picture (how it reaches the screen: not read); **bilinear** filtering and **perspective correction** in 3D, point sampling for its 2D list; a **depth buffer** for solid and see-through polygons; the graphics chip's **fog to black**; noise dithering. Its eight render modes have **no add and no subtract**: the PS1's glowing and darkening effects must be drawn as plain blends (HYPOTHESIS until seen) |

**Best so far: PC, Direct3D renderer** (renderer CONFIRMED in code; the look HYPOTHESIS until
the captures). It shows the same art as the PS1 at full size, perspective-correct and filtered,
with real depth values for an optional depth buffer, and it is the only version that a wrapper
(dgVoodoo2) can take to modern resolutions without emulating a console. Its loss against the
PS1 is the subtract and quarter-add blending (B35); the N64 lacks add and subtract altogether.
The N64's re-lit levels are a different look worth comparing in the captures; its lighting lives
in the sector data, so it could be carried over as data if preferred. The PC's frame rate must be
capped at 30 for its per-frame effects to run at the PS1's speed (B26), its mode list limits it
to 16-bit 4:3 until the renderer is patched, and the port must write the `HAL` registry values
the setup program writes. **Open check**: everything on screen (captures); which effects use the
PS1's subtract and quarter-add modes; the N64's 512-wide picture and fog distance.

## 2. Models

| Version | What is known |
|---|---|
| PC, Europe, Germany, Japan | the same meshes in every level set (CONFIRMED: PC = Europe in all 59 sets; Japan the same models in shorter records) |
| USA | the same, except a zombie part with 2 flat-coloured faces where Europe's are textured (CONFIRMED) |
| N64 | paired mesh by mesh with PS1 Japan (CONFIRMED, `model_compare.py`): 4,036 of 4,423 pairs with identical positions, the rest trimmed, nudged or re-cut (Faceless, Banshee, Pepys, Snake, Jose parts; about 210 object edits, most in one level); 105,938 faces become 95,489, nine tenths of the gap back sides of double-sided surfaces (16,790 → 7,394); 3,883 flat-coloured faces textured (hero 123 per level); new: templates 362/363 (MAP19, MAP21, about 1,200 faces) and three small objects; gone: MAP15's Zombie; the extra Crowley in MAP19 is MAP11's model |

**Best so far: PC = Europe = Japan**, the complete set (CONFIRMED identical): the N64 models are
the same ones, lighter (fewer faces, back sides dropped, a finer disc and an item mesh
simplified), and none is better made. The model-difference check is **done (2026-12-05)**:
side-by-side viewer `tools/viewers/model_compare.html`. The hero-palette check is **done
(2026-12-05)**: the N64 hero uses the PS1's palettes colour for colour (its dark look is right;
the character palette tables only give the frozen look), and its 2,706 textured faces look like
the PS1's flat ones (black or dark red; only two dark-red parts gain fold shading). Phase 4/5
candidates from the N64 (HYPOTHESIS until seen in the game): the few creature and object faces
whose textures really change the look (Spider, Insect, Boss, Banshee, Zombie, Faceless, 85 object
faces), and the new templates 362/363. **Open checks**: what places templates 362/363; whether
the N64 shows its single-copy surfaces from both sides.

## 3. Textures

| Version | What is known |
|---|---|
| PC, Europe, Germany, Japan | the same pages and palettes (21,270 of 21,270 palettes equal; CONFIRMED) |
| USA | the same pages (990 of 1,059 identical), other palettes (CONFIRMED) |
| Germany | 8 levels' story pictures changed, the blood darkened (CONFIRMED) |
| N64 | tiles identical to the PS1 pages in 2,879 of 3,040; **character pages at half size**; N64-only pages (the title's letters, a carcass picture in MAP9) (CONFIRMED) |
| Story and loading pictures | PS1: 320 × 512 16-bit pictures inside the level texture archives (CONFIRMED). PC: `DATA/PIC` has 21 JPEG pictures `IMAGE0`–`IMAGE20` and `LOADING.JPG`, 640 × 480; four of them (`IMAGE15`, `16`, `17`, `19`) are the same 12 KB file (CONFIRMED by size; HYPOTHESIS: the PC's story pictures at a higher resolution, one placeholder for four levels) |

**Best so far: PC = Europe = Japan** (full size, uncensored). **Open check**: view the PC JPEG
pictures beside the PS1 story pictures (resolution and content).

## 4. Camera

Full notes: [engine/camera.md](engine/camera.md); viewer `tools/viewers/camera_timing.html`
(checked 2026-12-05).

| Version | What is known |
|---|---|
| all six programs | the same follow camera (`Seb_RunCam`) with the same numbers: distances, heights, wall search, fight framing, draw distance. The player cannot move the camera in any version (CONFIRMED in code) |
| Europe, Germany | one camera step per frame at 25 fps, so the camera moves about 17 % slower in real time than in the USA and Japan (CONFIRMED in code) |
| Japan | 30 fps like the USA; the earthquake shake (`QuakeCam`) also stops the vibration (CONFIRMED) |
| USA | 30 fps; one USA-only part in `Seb_RunCam`: under a boss flag the camera code puts the hero on a fixed point facing a fixed way; the hero's slide stop that Europe adds there is missing (CONFIRMED) |
| PC | the main line, now compared routine by routine (the USA-only part is absent). The camera reads the clock but still eases once per drawn frame, and its speed limit grows with the frame rate (1,230 + 20.5 × fps units a second; PS1: 1,230). With no frame cap the camera follows tighter and moves faster on fast machines (CONFIRMED in code; how it feels HYPOTHESIS) |
| N64 | the PC's clock handling; keeps the full draw distance (3,050) when a fight is framed, where the others drop to 1,750; its own main-menu background camera; the old camera's distance 380 instead of 725 (CONFIRMED in code). Boss cameras not compared line by line |

**Phase 4, 2026-12-12:** the speed limit is fixed in the port (`camera_speed`, on by default;
[PROXY.md](PROXY.md)); with the 30 fps cap (`frame_cap`) the PC camera now runs on the PS1 USA /
Japan numbers (CONFIRMED in code). The N64's full fight draw distance is a switch (`fight_view`,
Port Options page 2), CONFIRMED by running.

Scripted camera shots are level data (game data +0x1750: position and angles, CONFIRMED). **Best
so far**: the PS1 USA / Japan behaviour. The PC code gives it back once its 30 fps cap is restored
(B26) and its speed limit is set to 41 units per 1/30 s (Phase 4). The N64's full fight draw distance
is an option. How the camera *feels* needs the running game (Phase 3).

## 5. Controls

Details and addresses: [engine/controls.md](engine/controls.md) (2026-12-05). CONFIRMED in code
unless marked; nothing has been played.

| Version | What is known |
|---|---|
| PC | keyboard or DirectInput joypad; **"SetUp Controls"**: Control Type KeyBoard / JoyPad and **nine actions to reassign** (the keyboard list has Next / Previous Item and a Side Jump modifier key, the joypad list Side Jump Left / Right and Browse Item), saved in the registry; movement fixed to the arrow keys and joystick 1. The game is told it has a **digital pad**, so a stick is four on/off directions that need 56 % of the travel, and the PS1's analog code (still in the program) never runs. **No joypad pause** (Escape only, B29), the **d-pad is never read** (B27), an Xbox pad's triggers can only be one control (R06), key names wrong or missing (B30) |
| PS1 Europe, Germany | the BIOS pad routines; **the analog stick moves the hero**: a half push walks carefully or turns at half speed, a full push runs or turns at full speed, with the limits from **"Controller Calibration"**; the right stick chooses the item, L3 blocks, R3 uses the item; fixed buttons |
| PS1 USA | as Europe, but a pulled-out controller pauses at once (B16), and with no pad-type test turning while blocking is always half speed on a digital pad (BUG_LIST section 3) |
| PS1 Japan | Sony's newer pad library; the analog stick as in Europe but **no right stick, L3 or R3**; calibration entry removed (screen left); **vibration** (14 effects, option "Vibrations : On / Off") |
| N64 | a translator turns the N64 pad into a PS1 analog pad for the old game code; **turning speed and walking follow the stick's push** (new code), a full diagonal push counts as full; Use Item on **L or Z**; the map only from the pause menu; **"Rumble Pak : On / Off"** on Japan's vibration bit; cheat codes entered with R, L, C-up, C-right and Z; calibration screen left but offered nowhere |

**Best so far**: the **PC as the base** for its remapping and joypad support, made analog: either
switch on the PS1's half / full push code the PC already contains (by reporting an analog pad), or
bring over the **N64's proportional control** (which feels better: HYPOTHESIS, a Phase 3 test).
Phase 4 adds the d-pad (B27), a joypad pause (B29), the key-name fixes (B30) and the PS1's
right-stick and stick-click extras as options. Vibration comes from Japan's 14 effects
([engine/versions.md](engine/versions.md)) or the N64's slots, with modern controllers in Phase 6.
**Open**: how each version feels (Phase 3 captures); the real stick ranges (on the PS1 a full
diagonal push may only walk: HYPOTHESIS).

## 6. Combat feel

| Version | What is known |
|---|---|
| PC, Europe, Germany | the main-line combat code and numbers (CONFIRMED), with three bugs: the hit counter never forgets (B36) and one combo per hero hits nothing (B37), both in all six programs; the Cut Body cheat refuses the final Boss's only cuttable part (B38) |
| Japan | the same, plus **weapon-upgrade rewards** (+5 to every item carried at each upgrade; at level 3 one return from death with full health) and a "View Combos" option; the PC's numbers in every level set; B38 fixed; on Easy the hero takes half damage and every creature blocks half as often (CONFIRMED as code and data) |
| USA | older tuning: vial pick-up reach 160 / 320 at any height (main line 170 / 200 within 207), hit margin 32 (24), characters push each other from further away, the nearest-enemy search also finds Crowley and the Boss; and bug B08 (CONFIRMED as code). **Older numbers**: a weaker combo for each hero in eight levels, a tougher MAP0 Gargoyle, a Thames creature that CHC cannot hurt, a Snake with twice the life, Nadia hurt 5 × harder by MAP18's objects; Easy doubles the damage in the boss levels too (CONFIRMED as data and code) |
| N64 | the main-line combat code and numbers, plus four "does it work on this type" switches (repellent, freeze, napalm, CUT vial): Crowley, the Hellhound, the Boss and others become immune to some items; the pistol does nothing to Zombies, Crowley, Dockers and Gargoyles; MAP18's objects hit the heroes 3 × harder; Japan's B38 fix; a second demon type (38) (CONFIRMED as code and data) |

All versions have the "Disable Combos" and "Cut Body" cheats. **Best so far: PC = Europe** as the
Classic base (the PC's own numbers) with B36–B38 fixed, and **Japan's upgrade rewards** as an
option (they change the balance: a Phase 4 decision). The N64's immunities and the USA's per-level
tuning are another game feel: options at most. Details:
[engine/combat.md](engine/combat.md). How it feels: captures.

## 7. Enemy behaviour and AI

| Version | What is known |
|---|---|
| all six | the same 100 object scripts with the same numbers, except one speed in the USA (below) (CONFIRMED) |
| PC, Europe, Germany, Japan on Hard | the same creature code (CONFIRMED by the routine comparison) |
| Japan on Easy | thrown knives and fireballs slower (HYPOTHESIS: the halved and 60 % values are speeds), two creature behaviours skipped (`do_Puit`, `do_Jose`), the block chance of all 38 character types halved at level start ([engine/combat.md](engine/combat.md)) (CONFIRMED as code) |
| USA | the AI's choice of direction (`GetBestAngle`) without the main line's bias; the Jose boss cycles 4 target points instead of 3; MAP11's barriers rise at 5 units a frame instead of 8 (CONFIRMED) |
| N64 | an extra Crowley in MAP19, the demon as type 38 in five levels, about 30 edited objects (CONFIRMED in the data); AI code not compared |

**Best so far: the main line** (PC = Europe = Japan on Hard); Japan's Easy as an assist option.
**Open checks**: the N64 creature code (its combat numbers and rules are checked:
[engine/combat.md](engine/combat.md)).

## 8. Level layout and content

| Version | What is known |
|---|---|
| PC, Europe, Germany | the same levels (CONFIRMED) |
| Japan | Europe's levels plus **14 sectors closed to the hero** (MAP0, MAP3, MAP9) and **a rebuilt MAP2 area** (CONFIRMED; HYPOTHESIS: fixes, bugs B21 and B22) |
| USA | an earlier edit: a prop line in MAP3 that Europe lacks, other item placements in MAP4, MAP12, MAP14, MAP15, other start points in five levels, 39 fewer sectors in MAP15 (CONFIRMED) |
| N64 | Japan's levels converted, with 73 re-shaped sectors in seven levels, re-cut floors and ceilings, brighter lighting, about 30 edited objects, a larger MAP20 room, and **level 22**, a small map no menu reaches: the N64's **intro scene** (CONFIRMED as code, 2026-12-05; it was thought unused). The play order puts the first boss arena one level later |

**Best so far: Japan's level data** (the newest main-line edit, with its fixes), the USA's extra
props and placements and the N64's edits as options once each is understood. **Open checks**:
look at the Japan, USA and N64 edits in the level viewer (what each changes for the player);
what the N64's intro scene (level 22) and ending scene (map 19) show, in an emulator (Phase 3).

## 9. Difficulty

| Version | What is known |
|---|---|
| all PS1, PC | "Difficulty : Easy / Hard" (`game_pref+4` bit 0x8000000, set = Hard). Easy: enemies take double damage (not in the boss levels, except in the USA), the health drain is 1.5 × slower (CONFIRMED in Europe, USA, PC), a help box on the first two pick-ups of the first level (Europe, Germany, USA; **not on the PC**, whose pickup routine no longer opens it: CONFIRMED as code, [engine/menus.md](engine/menus.md)), and a combo hint box once per level (Easy only, PC included). **Europe, Germany and the USA start on Hard**, the PC and Japan on Easy (CONFIRMED by running the start routines, [engine/options.md](engine/options.md)) |
| Japan | Easy also halves the damage the hero takes, slows knives and fireballs, skips two creature behaviours and halves every character type's block chance at level start; Hard locks some items at low weapon levels (three below level 2, two more at level 1) (CONFIRMED as code) |
| N64 | "Difficulty : Easy / Hard" (the same bit). **"Adrenaline : On / Off"** (`game_pref+0x22` bit 0x800, new): Off skips the whole block that draws the HUD's second bar and runs the health drain, so **no drain at all** (CONFIRMED as code). The PC can stop the drain only through a flag nothing sets ([engine/game-flags.md](engine/game-flags.md), word 1 bit 0x8); the N64 no longer tests that flag. **Its Easy / Hard effects are Europe's three** (double damage to enemies, slower drain, the first-level pickup help, here without needing View Combos) **and none of Japan's additions**; its View Combos switch (Japan's bit) gives the per-level combo hints on either difficulty. Starts on Easy with View Combos, Rumble Pak and Adrenaline On (CONFIRMED as code and by running, [engine/options.md](engine/options.md)) |

**Best so far: Japan** (the widest range: an easier Easy and a stricter Hard), **plus the N64's
Adrenaline switch** as an option (small to add: one test around the PC's existing drain code),
**plus a View Combos switch** for the combo hints (Japan and N64: the PC's hint routine would test
the option instead of Easy). The N64 adds nothing else here (checked 2026-12-05). Phase 6 adds an
assist mode anyway; Japan's rules are a ready design for it.
**Phase 4, 2026-12-12:** the Adrenaline switch is in the port (patch `adrenaline`, setting
`[game] adrenaline`, on the Port Options screen; [PROXY.md](PROXY.md)), CONFIRMED by running;
so is View Combos for the combo hints (patch `combo_hints`, `[game] combo_hints`: Easy only / On /
Off). PS1 Japan's difficulty rules are a switch too (`japan_easy`, "Difficulty Rules : PC / Japan"): half
damage to the hero and half the blocks CONFIRMED by running; knives, fireballs and the boss
helpers CONFIRMED in code. Japan's weapon-upgrade rewards are a switch too (`japan_upgrades`, "Upgrades : PC / Japan"):
the spare life CONFIRMED by running, the +5 items in code. Japan's Hard item lock is part of the
same switch (added 2026-12-12): the lock CONFIRMED by running (item 6 refused at weapon level 0
on Hard), its mark drawn as a flat red X over the item icon (Japan's is a semi-transparent
textured X that turns with the icon: an approximation).

## 10. Music

| Version | What is known (CONFIRMED by measurement, [INVENTORY.md](INVENTORY.md) §6.4) |
|---|---|
| PS1 USA | CD audio: `GOTHIK1–4`, `GOTHIK5` cut to 3:16, its own boss-theme master, **15 short `END` stingers** |
| PS1 Europe, Germany | the same `GOTHIK1–4`, **`GOTHIK5` in full (6:22)**, the other boss master, no stingers |
| PS1 Japan | the main themes in shorter edits, Europe's boss themes, no stingers |
| PC | the USA tracks (stingers included); our copy is a jittery rip with late cue points (a copy defect, [BUG_LIST.md](BUG_LIST.md) §4) |
| N64 | nine tracker songs: own edits of `GOTHIK1–4` and the boss themes, `GOTHIK4B` a semitone higher, no `GOTHIK5`, and **`BONUS`**, a 1-minute piece only the N64 has |

**Best so far: the PS1 CD audio, mixed**: Europe's full-length `GOTHIK5`, the USA's stingers (the
PC plays them too), the N64's `BONUS` as an extra, and the boss master chosen by ear. All tracks
come from the user's own discs; the PC needs a CD-audio replacement anyway (Phase 3). **Open
check**: a listening test of the two boss masters and the Japanese edits ([NOTES.md](NOTES.md)
lead 12).

## 11. Sound

| Version | What is known |
|---|---|
| PC | 266 WAV files, 16-bit PCM, 11,025 Hz, mono (CONFIRMED); 209 of 218 shared names are the same recordings as the PS1's (CONFIRMED); three sounds silent (B20); 48 files never loaded |
| PS1 (all regions) | the same samples in Sony's ADPCM (4 bits a sample) at 11,025 or 8,000 Hz (CONFIRMED); the USA puts the leaf footsteps in more levels |
| N64 | the same recordings in Nintendo's ADPCM, the PC's takes of the boss voices, the PS1's takes of `RAT` and `SOUL1_05`, three N64-only sounds (`BLAM`, `PLIC`, `VITRINE8`) (CONFIRMED) |
| Different takes | `ADAM1–3` (Crowley) and `JOSE1–3` (MAP17 boss): PC and N64 one take, PS1 another, the same lengths; `RAT`, `SOUL1_05`, `_HOMINS4` also differ (CONFIRMED) |

**Best so far: PC** with B20 fixed: uncompressed samples where the consoles store ADPCM
(HYPOTHESIS: audibly cleaner; the 8,000 Hz PS1 sounds gain nothing at 11,025 Hz). The boss-voice
takes are a listening choice. **Open check**: listen to the differing takes; compare the PC and
PS1 versions of a few samples by ear.

## 12. Cutscenes

| Version | What is known ([formats/videos.md](formats/videos.md)) |
|---|---|
| all | four videos (logo, intro, ending, game over), the same footage, 320 × 240 at 15 frames a second (CONFIRMED) |
| PS1 | Sony MDEC video, decoded and shown in 24-bit colour, at the finest settings (quantiser 1–3 on 99 % of the Western frames); a faint 8-pixel block grid; XA sound 18,900 Hz stereo (CONFIRMED as code / data) |
| PC | Kalisto's own codec: 5 bits per colour channel (17–29 distinct values per frame against the PS1's 120–225: banding in dark gradients), visible 20 × 20 colour blocks in the intro and ending, shown with saturation × 0.8; sound 22,050 Hz in a 2:1 delta code (coarse steps on 6.5–21.5 % of the samples); the game-over clip **without the white flash** and the black tail (CONFIRMED as code / data) |
| PC, intro | **graded brighter** than the PS1 USA intro (PS1 = PC^1.29; median brightness 17 against 5); in the other three videos the PC is 3–5 levels darker than the PS1 (CONFIRMED as data) |
| Japan | the intro is 4 min 55 s: the opening logos, a ~3-minute illustrated prologue (Japanese captions, coarser MDEC settings, clean to the eye), then the **Western cinematic frame for frame but re-encoded brighter** (lifted blacks) with Japanese subtitles, its own title card, and probably a narration added to the music (HYPOTHESIS); the ending is bit-identical to the USA's except its title card (CONFIRMED as data) |
| USA, PC | the Activision logo video (no other version has it) |
| N64 | **no videos**: the intro and the ending are scenes in the game engine (level 22, map 19) with a page of story text, and every level opens with a story page (CONFIRMED as code; what the scenes show: emulator) |

**Best so far: the PS1 pictures** (CONFIRMED as data): more than four times the colour
steps, no colour blocks, the finest MDEC settings, and no desaturating display table. The PS1's
game-over clip is the complete one. **Sound: no winner by measurement** (the PC's wider band
carries under 0.25 % of the energy; its delta code is coarse in loud passages; the PS1's ADPCM
error cannot be measured without a master). For the port this means a new 24/32-bit video path
in the PC movie player rather than converting the STR files to CRH (HYPOTHESIS, Phase 4).
**Open checks**: which intro brightness the artists meant (PC grade, PS1 grade or Japan's; an
option in the port is possible); a listening test; the N64's scenes in an emulator. Japan's
prologue is a regional extra (Japanese captions burned in); the N64's story pages are a
candidate extra (Phase 5/6).

## 13. UI

| Version | What is known |
|---|---|
| all | English interface text in every program (CONFIRMED); one menu-table layout in all six programs; **end-of-level statistics** (monsters %, items %, time) and a brightness slider ("Light Management") in every version (CONFIRMED as data, [engine/menus.md](engine/menus.md)). Start values differ: Europe, Germany and the USA start on **Hard**, the others on Easy; brightness starts at 0 (USA), 30 (Europe, Germany), 32 (N64) or 64 (Japan, PC) (CONFIRMED by running the start routines, [engine/options.md](engine/options.md)) |
| Europe | the reference set: passwords, music and sound volume sliders, Screen Management, Controller Calibration, two control help pages; menu texts the USA program lacks: "Use Combos Only !", a CD error screen (CONFIRMED as data) |
| USA | Europe's menus with an older screen-position prompt, no level-name line on the pause screen; level names in capitals (CONFIRMED) |
| Japan | no passwords, no calibration entry; options "Vibrations" (On at power-on) and "View Combos" (Off); level names in the level chooser and the pause screen; an extra bar on the HUD (CONFIRMED as code) |
| Germany | Europe's menus; no band behind the menu text; letters drawn opaque (CONFIRMED) |
| N64 | passwords and Controller Pak saves (with corrupt-Pak repair screens); **View Map** in the pause menu; a **combo list** before the control pages; options View Combos, Adrenaline, Rumble Pak (all three On at power-on); a level-name box; no Screen Management (CONFIRMED as data / code) |
| PC | Display Options (brightness, **resolution**, **detail level**), Music **On / Off only** (no volume), **SetUp Controls** (control type, nine reassignable actions), **six save slots**, Quit Game; no passwords, no calibration, no control help pages, no Easy pickup help (CONFIRMED as data / code) |

**Title menu left alone** (2026-12-06, [engine/game-flags.md](engine/game-flags.md),
[CAPTURES.md](CAPTURES.md)): after 750 menu frames without input (30 s in PAL, 25 s in NTSC) the
PS1 plays an **attract demo**, with the level's briefing picture and "Press Any Button", and
replays the intro only after the last one: **six demos** in Europe, Germany and Japan, **four**
in the USA, which also waits 1,250 frames after a button press (CONFIRMED in code, and by running
on all four discs). Each version has its own recordings, except that Germany's are Europe's.
The PC replays the intro every time: its demo player and demo table are unreachable and its
level files lost the recordings (CONFIRMED in code and as data; not yet run).

**Best so far: the PC's menus** as the base (they alone fit a PC: resolutions, details,
remapping, slots), with console extras added as new screens (the table layout is shared): the
music volume slider, Screen Management, the N64's View Map and combo list, Japan's level names,
the View Combos and Adrenaline options, and the PS1's **attract demos** (a Phase 4 candidate:
the PC level files lost the recordings, so they must come from the user's PS1 disc; Europe's
are the natural choice, since the PC's levels are Europe's data; that they replay the same on
the PC is HYPOTHESIS; a replay runs as fast as the game draws, so they need the frame cap, B26,
first). Passwords are optional (the PC still has their screens).

## 14. Bugs

Details: [BUG_LIST.md](BUG_LIST.md). On what has been read: **Japan has the fewest** (two fixes
beyond the main line and its level fixes), **the USA and the PC the most** (21 and 20: the USA lacks
the main line's fixes; the PC has a few of its own: silent sounds, fast clock, empty "Play Blur", a
debug key, and since the players' reports were matched: no frame cap, a dead d-pad, a resolution
that changes after a crash; since the controls code: no joypad pause, wrong and missing key names; since the combat code: B36–B38,
two of them in all six programs).
Players' reports are in section 7 of the list: the most common one ("runs too fast") is explained
by the code (B26). Most of the N64 code has not been checked.

## 15. Extras

| Version | What is known |
|---|---|
| all | the same 11 cheat codes and cheat menu (USA: another unlock-all code); the hidden MAP20 menu test room (CONFIRMED) |
| Japan | DualShock vibration (14 effects); "View Combos" (CONFIRMED as code) |
| N64 | intro and ending played as scenes in the engine (level 22, map 19) with story pages, and a story page before every level; the `BONUS` song, 3 more sounds, passwords and Controller Pak saves, Rumble Pak, the Adrenaline switch, View Map, the combo list (CONFIRMED as data / code) |
| PC | key remapping, resolution and detail choosers, six save slots; two leftover debug keys (V, X); an unused movie-subtitle feature (CONFIRMED in code) |
| Saving | One 384-byte save record in every version (a PS1 memory-card save: header, title, icon, then the game's data and a checksum); only the PS1 fills the icon, the N64 stores it big-endian ([formats/saves.md](formats/saves.md)). PS1: one save per memory card, region-specific names, passwords (USA, Europe, Germany; not Japan). N64: one Controller Pak note of 2 pages, plus passwords; it never checks that the write worked (B31). PC: six slots (menus 42 / 43), files `nightmare.0`–`5` in the install folder, through the memory-card module (`L_card.c`, `CardText.cpp` in the port layer); loading keeps the PC's own volume and brightness. Passwords: one format in all four programs (CONFIRMED by running on every game state); showing one lowers lives above 31 (B32); Europe, Germany and the N64 refuse one valid password (B33); the USA's finished-game password leaves the level counter at 20 (B34). (CONFIRMED in code; needs administrator rights on modern Windows: HYPOTHESIS) |

**Best so far: the N64** (the most extras), with Japan's vibration. Unused content is listed
separately in [UNUSED_CONTENT.md](UNUSED_CONTENT.md). For saving, the PC's six slot files stay
the base; the consoles' passwords could be offered as well (the format is fully known and the
PC keeps the screens), with B32 and B33 fixed.

## The base

**Recommended 2026-12-06: the PC program `NC.EXE` 1.0 from the CD, unmodified, patched through a
proxy DLL, with the consoles as donors.** [BASE_ENGINE.md](BASE_ENGINE.md) has the reasons, the
candidates and why not, the 1.0 / 1.2 question, what each donor brings and the risks. The rows
above support it. The PC is the main line, with the full uncensored art and the PS1's own game
code. Every console advantage found is either data (levels, music, sounds, textures, videos) or a
small code change (Japan's fixes and rules, switching on the analog code, vibration) that can be
carried over. Approved by the user on 2026-12-06.
