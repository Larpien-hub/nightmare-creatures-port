# Sound banks `MAPn.002 / .006 / .010` and the PC `WAV/` folder

Status labels: **CONFIRMED** = read from the code (PC `NC.EXE` with its debug names, PS1
`PSX2.EXE` by machine-code scans) and checked on the files of every version; **HYPOTHESIS** =
interpretation still to test in the running game. Nothing here has been heard in the game yet.
Tool: `tools/formats/lev_sound.py`; viewer: `tools/viewers/sounds.html` (listen to every sound,
PC and PS1 side by side).

## Summary

* Every level set has one **sound bank**: a **role table** (the level's fixed sounds) and a
  numbered list of **PS1 samples** ("VAG" headers). On the PS1 the sample data follows each
  header; on the PC the headers are kept, the data is removed and the PC plays
  `DATA/WAV/<name>.WAV` instead. (CONFIRMED)
* The PC sound engine is an imitation of the PS1 sound chip's library (`SpuSetVoiceAttr`,
  `SpuSetKey`, 24 voices, `SsUtGetVagAtr` ...) on top of DirectSound. (CONFIRMED)
* The game plays a sound only through the role table or an **animation event**; every call of
  the play functions was checked. So "loaded but never played" can be decided from the data.
  (CONFIRMED for the PC; the PS1 programs read the same role slots.)
* Findings: a **cut footstep feature** (9 sounds never played in any version), **3 sounds silent
  on PC** because their WAV files carry other names, **48 PC WAV files the game never loads**,
  **different boss voices** on PC and PS1, identical samples in all four PS1 regions, a USA bank
  layout with a checksum and extra leaf footsteps. Details below and in `docs/UNUSED_CONTENT.md`.

## File layout (CONFIRMED: `GT_Trans_BF_Sram`, `GT_WriteData`, `GT_SetSoundFlags`; all 295 banks)

| Offset | Size | Field |
|---|---|---|
| 0x00 | u32 | number of sounds N (50–82 per bank) |
| (0x04) | u32 | **PS1 USA only**: checksum = 32-bit sum of all little-endian words from the first VAG header to the end of the file (right in 59 of 59 USA banks); everything after moves 4 bytes |
| 0x04 | 92 × u16 | **role table** (`InterneSND`, copied to 0x008F1800 on PC, 0x800D9990 on PS1 Europe): sound numbers, 1 = the bank's first sound, 0 = none |
| 0xBC | N × sound | 48-byte VAG header, then (PS1 only) the sample data |

VAG header (the PS1's standard sample header, with one twist):

| Offset | Field |
|---|---|
| +0x00 | `VAGp` |
| +0x04, +0x08 | 0 |
| +0x0C | size of the sample data in bytes, **little-endian** (standard VAG files store it big-endian) |
| +0x10 | sample rate, big-endian: 11025 or 8000 |
| +0x14 | 12 zero bytes |
| +0x20 | name, 16 bytes, lower case (`paspave1`, `_torch2`, ...) |

* **PS1**: header, then `size` bytes of PS-ADPCM data, then the next header; files padded to
  2048-byte sectors.
* **PC**: the same headers back to back without data; files padded to 4,096 bytes (6,144 for
  PC `MAP3.002`, whose 82 headers do not fit). The role table and header list are byte-identical
  to the PS1 Europe bank.

### PS-ADPCM (the sample data)

16-byte blocks: byte 0 = shift (low 4 bits) and filter (high 4 bits), byte 1 = flags (1 = end
of the sample, 2 = repeat from the loop start, 4 = loop start is here), 14 bytes = 28 four-bit
samples, low nibble first. Sample = (nibble << 12) >> shift + (s₁·f₀ + s₂·f₁) / 64 with the
filter pairs (0, 0), (60, 0), (115, −52), (98, −55), (122, −60). Every sample starts with one
silent block. Decoder: `lev_sound.decode_adpcm` (CONFIRMED: decoded samples match the PC WAV
recordings, correlation > 0.95 for 209 of 218 names).

## How the PC loads and plays them (CONFIRMED)

1. `GT_Trans_BF_Sram` (named after the PS1 step "transfer buffer to sound RAM") copies the role
   table to `InterneSND` and, for each header, calls `GT_WriteData`, which builds
   `G:/MUSIC/GOTHIK/WAV/\VAG\<name>` (a developer path) and calls `LoadSoundFile`.
2. `LoadSoundFile` keeps only the file name, adds `.WAV` and loads `./WAV/<name>.WAV`. If the
   file does not exist the sound's handle stays empty, with no error message (silent;
   HYPOTHESIS until heard in the game).
3. `GT_SetSoundFlags` derives flags from the header: name starting with `_` = looping sound, a
   second `_` adds another flag; 11025 Hz and 8000 Hz each set a flag (8000 Hz makes `GT_KeyOn`
   use a fixed pitch value 0x2E7).
4. All 266 PC WAV files are 16-bit mono PCM at 11025 Hz.

### Where sound numbers come from (CONFIRMED: every caller of `GT_KeyOn`, `GT_IntPlaySound`, `GT_IntPlaySound_Pitch`, `GT_AnmPlaySoundPerso(Rnd)` checked)

* The **role table** (directly, or handed on: `add_break_obj` → `add_obj_expl` →
  `add_explos_anim` passes slot 0x00; splashes go through `GT_SetPloufWater`).
* **Animation events** in the level data. ANM record byte 10 = number of events, +0x1C = link
  to the events; each event is 8 bytes: s16 type, s16 time, s16 value, s16 extra.
  * Characters (`GT_GenObjectMessages`): type **1** = play sound `value`; type **9** = play it by
    chance (31 in 64, `GT_AnmPlaySoundPersoRnd`); type **62** = footstep `value`
    (`GT_PlayStepSector`, which plays the role table's wet-floor steps instead on wet sectors).
  * Objects (`GT_GenObjectMessagesObj`): types **1** and **2** = play sound `value`.
  * Animations are listed in the `.003` directory (0xF00–0x1200); object animations
    (OBJ → word 0 → word 5) are in it too (checked on PC MAP0: 7 of 7).
  * Other event types drive movement, attacks and effects: [events.md](events.md).

## The role table (readers CONFIRMED; meanings from the readers' names and MAP0's sounds)

| Slot | PC readers | MAP0 sound | Meaning |
|---|---|---|---|
| 0x00 | `add_break_obj` → `add_obj_expl` | `boum` | something breaks / explodes |
| 0x04–0x0A | `GT_PersoToucheObj`, `GT_PersoTouchePersoPower` (array) | `impact`…`impact4` | hits |
| 0x0C, 0x0E, 0x10, 0x12, 0x14 | `set_anm_obj_bounce`, `set_anm_obj_fiol`, `set_anm_obj_onde`, `set_anm_obj_roll`, `GT_IsPeopleFiole` | `fiolboum`, `fiolklng`, `fiolfrez`, `fiolnapm`, `fiolchoc` | thrown flasks (explosive, clink, freezing, napalm, shock) |
| 0x18, 0x1A | `GT_HeroCutBody`, `GT_PlayBodyCuted(Bounce)` | `cutbody`, `bonkbody` | a limb is cut off / falls |
| 0x1C, 0x1E | `GT_SetObjDeadWater`, `set_perso_water`, `GT_BodyCutedInWater`, `set_anm_fiol_water` | `splh_eau`, `fiolsplh` | splashes |
| 0x20, 0x22 | `GT_IsPersoToucheObjFire`, `GT_PersoToucheObj`; `GT_PersoTouchePerso` | `ignaaie`, `par` | hero hurt; blow blocked (HYPOTHESIS) |
| 0x24, 0x26 | `set_people_disp_aff`, `play_efx_rat` | `rat`, `rat2` | rats |
| 0x2A | `GT_PersoActFrappeur` | `neutral` | |
| 0x2C, 0x2E, 0x30, 0x32 | `GT_SetPeopleFreezed`, `GT_PlayPeopleExplo`, `GT_SetPeopleBurned` | `freez1`, `freez2`, `burn1`, `burn2` | frozen / shattered, burned |
| 0x34, 0x36 | `build_menu_action`, `set_menu_disp`, `build_menu_prim` | `select`, `updown` | menu |
| 0x38 | `set_board_live_count` | `beat` | heartbeat at low health (HYPOTHESIS) |
| 0x3A | `DOFEU` | – | fire |
| 0x3C, 0x3E | menus, `do_Yeti`, `set_perso_dead_item`; `GT_UseHeroBoardItem`, `make_cheat_on`, `GT_PersoFiolCollect` | `appfiole`, `attfiole` | item appears; item taken |
| 0x40 | `GT_ligthtening` | – | thunder |
| 0x42, 0x44, 0x46 | knife effects, `play_efx_boule`, `set_board_cut` | –, –, `_chaos` | |
| 0x48, 0x4C | `set_main_menu`, `set_obj_move` (arrays) | – | |
| 0x50–0x63 | `add_break_walls`: 5 pairs (sound, on/off) | `vitrine0`, `vitrine1` | breaking walls / panes |
| 0x64, 0x78, 0x8A | `add_break_obj`, `set_obj_move`, `GT_GravitTombeObjBounce` (arrays) | `vitrine1`, `bout1_01`, `secr1_01`, `lev2`, `_torch2` | per kind of object |
| 0xAC, 0xAE | `GT_AnimPersoWait`, `GT_MoveAnimPerso`, `GT_PlayStepSector` | `paspave1`, `paspave2` | **default footsteps** |
| **0xB0, 0xB2** | none **by slot**, but heard: `GT_PlayStepSector` adds 2 to the step sound number on marked floors, which is always these two (below) | `paspave1`, `paspave2` | **the second floor-type footsteps** |
| 0xB4, 0xB6 | `GT_PlayStepSector` | `pasflak1`, `pasflak2` | footsteps on wet floor |

Slots 0x02, 0x16 and 0x28 are read by nothing and hold 0 in every bank. The extent of the array
slots up to the next named slot is assumed (HYPOTHESIS). PS1 role-table addresses: Europe
0x800D9990, Germany 0x800D9484, Japan 0x800D95E8, USA 0x800D7C38; each program reads exactly
the PC's slots (scan of all 16-bit reads with a fixed or indexed address, CONFIRMED).

## Findings

### The second footstep pair: played on marked floors, but not in every level (CONFIRMED in code and data, 2026-12-13)

**Correction.** Until 2026-12-13 this section said no version plays slots 0xB0/0xB2 (a "cut
feature"). That was wrong: the earlier scan looked for reads of the slots, but the game reaches
them by arithmetic. A step event carries the sound number 1 or 2 (left, right foot; the default
pair, slots 0xAC/0xAE, holds 1 and 2 in every bank), and `GT_PlayStepSector` (0x404370) **adds 2**
on a dry first floor whose sector has flag 0x20000000 (0x4045D2) or on a second floor with
0x4000000 (0x40444B). In every bank, slots 0xB0/0xB2 hold sounds 3 and 4, exactly that pair
(MAP0 and MAP20 repeat 1 and 2). Wet floors (0x80000000 / 0x10000000) play slots 0xB4/0xB6 by
slot instead. So the "footsteps by floor material" feature **exists and works**, with one second
material per level.

Which floors are marked (PC; Europe identical, the others below):

| Level | default steps (sounds 1, 2) | second pair (3, 4) | dry first floors with 0x20000000 | second floors with 0x4000000 |
|---|---|---|---:|---:|
| MAP0 | `paspave` | the same `paspave` | 38 of 928 | 0 |
| MAP1 | `paspave` | `pasboue` (mud) | **0** of 879 | 0 |
| MAP2 | `paspavr` | `pasbois` (wood) | 113 of 945 | 0 |
| MAP3 | `pasfeui` | `pasbois` | 187 of 1,192 | 30 |
| MAP4 | `pasherb` | `pasdall` (paving slabs) | 239 of 1,537 | 0 |
| MAP5 | `pasfeui` | `pasbois` | 26 of 1,224 | 46 |
| MAP6 | `paspave` | `pasbois` | **0** of 997 | 0 |
| MAP7 | `paspave` | `pasdall` | 75 of 1,188 | 0 |
| MAP8 | `paspave` | `pasbois` | 0 of 641 | 120 |
| MAP9 | `passnow` | `paspave` | 141 of 1,197 | 0 |
| MAP10 | `paspave` | `pasarai` | 626 of 1,390 | 0 |
| MAP11 | `pasherb` | `pasgrav` (gravel) | **0** of 999 | 0 |
| MAP12–14, 16–19 | `pasfeui` | `paspave` | **0** | 0 |
| MAP15 | `paspave` | `pasboue` | **0** of 101 | 0 |

* **Heard**: `pasbois` (MAP2, 3, 5, 8), `pasdall` (MAP4, 7), `pasarai` (MAP10, 45 % of its
  floor), `paspave` as the second pair of MAP9.
* **Never heard: only `pasboue1/2` (mud, MAP1 and MAP15) and `pasgrav1/2` (gravel, MAP11)**, plus
  MAP6's wood: those levels load a second pair but mark no sector. No version marks any (PS1
  Europe, USA, Japan checked). HYPOTHESIS: the marking was never done for them. The port could
  only restore them by guessing which floors are mud or gravel: not planned.
* Other versions: PS1 Europe = PC. Japan: MAP2 has 121 marked floors (PC 113). **USA**: MAP0 has
  159 (PC 38), where the USA bank's second pair is the leaf steps (below), and small differences
  in MAP3, 4, 7.

### Three sounds are silent on PC (CONFIRMED in data and code; to hear in the game)

| Bank name | Played by | Levels | PC file with the same recording |
|---|---|---|---|
| `caisse` (crate) | role 0x8C (falling objects) | MAP8, all sets | `CAIS1_09.WAV` (likeness 0.999) |
| `poulie` (pulley) | object animation event | MAP8, all sets | `POUL1_09.WAV` (1.000) |
| `tono` (barrel) | object animation events | MAP3, MAP5, MAP13, all sets | `TONO1_06.WAV` (0.999) |

The PC has no `CAISSE.WAV`, `POULIE.WAV` or `TONO.WAV`, so these sounds never load on PC.
The recordings ship under their working names. (MAP3, MAP5, MAP8, MAP13 are bank file names, not
the level table's map numbers: India Docks loads MAP1/MAP3.00x.) Fixed in the port by the patch
`sound_names`, which loads those three names from the PC's files without copying any
([../PROXY.md](../PROXY.md); `tono` CONFIRMED by running).

### 48 PC WAV files are never loaded (CONFIRMED)

No bank of any version names them, and the banks are the PC's only way to load a sound:
`ARMO2_15 BALCE_10 BATS3_05 CAIS1_09 CAIS2_09 CHAT COMB1_04 CRI2_14 CROW1_06 DOOR3_12 DOOR7_14
DUCK1_06 EBOULMT FEU1 FLAP1_06 GUN2 ICOMB1 ICOMB2 ICOMB3 ICOMB4 IMP_16 OWL PASFLK1 PASFLK2
PASTERR1 PASTERR2 POUL1_09 POUT2 POUT3 ROCK SEAU1_15 SEAU2_15 SHIR3 SHIR4 STAT3_12 TERR1_05
TOMB2_05 TONO1_06 VITRINE2 VITRINE3 WOLF WOUF4 WOUFF_10 YETI4 ZOMBIE5 _FEUIL01 _GUEPE _PLIC`.
Compared by content with every PS1 sample: three are the silent sounds above; `CAIS2_09` is a
near copy of `cais3_15` (0.97); `PASTERR1/2` (earth steps) are near copies of the grass steps
`pasherb1/2` (0.91–0.96); `IMP_16` resembles `impact2` (0.62). **The other ~40 exist in no PS1
bank, by name or by sound**: animal ambience (owl, crow, cat, duck, bats, wasps), a 10-second
rustling-leaves loop, a dripping loop, hero combo shouts `ICOMB1–4`, unused hero lines
`SHIR3/4`, `WOLF` (4.7 s), `YETI4`, `ZOMBIE5` and more. The `_NN` suffix seems to be the level
number the sound was made for (`CAIS1_09` in level 9 = MAP8; HYPOTHESIS).

### PC and PS1 recordings (CONFIRMED by measurement; quality judgement by ear still to do)

* **209 of 218** names that exist on both are the same recording (likeness > 0.95), but the PC
  files were not decoded from the PS1 data: they differ sample by sample and are shifted by one
  ADPCM block (separate conversions of the same masters).
* **Different recordings** (likeness < 0.9): `ADAM1–3` (Adam Crowley, MAP18/MAP19) and `JOSE1–3`
  (the MAP17 boss): completely different takes **with the same lengths** (±0.03 s); `RAT`
  (PC 0.78 s, PS1 1.21 s); `SOUL1_05` (re-edit, 0.43) and `_HOMINS4` (0.71). Which is better
  is a listening choice for Phase 4.
* The 20 sounds the PS1 stores at 8000 Hz are 11025 Hz files on PC, but these hold almost nothing
  above 4 kHz (0–3.4 % of the energy): no real quality gain.
* PC WAV metadata: edited with Cool Edit (1.33, 1.52, 95, 96); creation dates from 1995-11-14 to
  1997-08-27; one comment (in French) says the puddle step `PASFLK2` was taken from "Inferno"
  (a sound source not identified).

### Regional differences (CONFIRMED on the data)

* **Sample data**: all four PS1 regions hold identical samples for all 221 names.
* Europe, Germany, Japan and PC: identical bank lists and role tables.
* **USA**: the checksum field; 3,975 → 4,024 entries because **leaf footsteps** `pasfeui1/2`
  are in 50 banks instead of 25. In Europe they are the default steps of MAP3, MAP5, MAP12 and
  MAP13; the USA also puts them in MAP0 and MAP20 (as the second pair, slots 0xB0/0xB2: heard
  on MAP0's 159 marked floors, corrected 2026-12-13), as the default steps of more levels (MAP14 and others) and, in MAP1, played by one
  creature animation's footstep events (CONFIRMED 2026-12-01 with the USA level data decoded). The USA MAP6 "Play Monster" bank holds the demon's sounds instead of the
  `sansvis` creature's, matching the USA level table (MAP6 monster type 22 = demon).

## Open

* Hear the three silent PC sounds and the floor footsteps in the game (Phase 3+), and choose
  between the PC and PS1 boss voices by ear.
* ~~Whether a sector material exists~~: it does (flag 0x20000000 / 0x4000000, above).
* N64: decoded (one global bank of 260 sounds, CONFIRMED): [n64-sound.md](n64-sound.md). In short,
  the same recordings, the PC takes of `ADAM1–3`/`JOSE1–3`/`_HOMINS4` and the PS1 takes of
  `RAT`/`SOUL1_05`; only the sounds the game loads; the three PC-silent sounds under their correct
  file names; three N64-only sounds (`BLAM`, `PLIC`, `VITRINE8`).
