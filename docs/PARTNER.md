# The partner hero: Ignatius and Nadia together (2026-12-14)

The user's request: the box art and the artwork show Ignatius and Nadia investigating together,
but the game lets the player take only one, so make the other the player's companion through the
story. Labels as everywhere in `docs/`: **CONFIRMED** (a run, the code or the data) or
**HYPOTHESIS**.

## What it is

Play Ignatius and Nadia comes with you; play Nadia and Ignatius does. The partner is the port's AI
companion (Phase 7, [engine/coop.md](engine/coop.md)) with the other hero's body, moves and fighting
values: it fights beside you with the hero's own sword and strikes, keeps up with you, is brought
back when the camera loses it (and on Alt + C / Back + Left Shoulder), has its health bar under
yours and gets up again by the Revives setting.

* Port Options page 6: **Companion : On** and **Partner Hero : On** (default). Partner Off, or the
  companion off: the partner is left out of the level (and with the companion on, the first creature
  to fight joins as before). The partner switch applies from the next level; the companion switch at
  once (switching it off takes the partner out).
* The level files must be built once: `tools/port/partner.py --all` (needs the `limits` patch, on
  by default). `tools/level/extend.py --restore` puts every original level file back.

## How it is built (tools/port/partner.py)

Each level comes as three sets, one per playable character, and a set holds only its own hero
([formats/level-files.md](formats/level-files.md)). For each level and each hero set:

1. **A body**: for Nadia, the ordinary-character Nadia of MAP21 (the title backdrop, set 1 slot 0);
   for Ignatius, who exists nowhere as an ordinary character, his own hero record from set 1. The
   body's level data is appended to the target's `.004`, and only the links the loader would fix
   from the body are rebased (the walk mirrors `add_lffcd_file_Perso` / `_MY_TREE` / `_MY_ATM` /
   `_OBJ` / `_ANM`). The rest of the copy is never read (about 0.4-0.8 MB of the 64 MB pool).
2. **The character**: a creature of the level (a zombie where there is one) is cloned into a free
   character slot with the body's bytes 0-0x17F (skeleton, model, move table link), reference nodes
   (+0x264), body measures (+0x364), colour list (+0x2B4, count +0x38D) and type (+0x388: 0 / 1).
   From 0x180 on it keeps the creature's own fields, so the engine's creature logic drives it
   (`seb_doprg`'s default branch: `do_perso_phase_attak` / `_defend`). That works because hero and
   creature move tables share their meanings (CONFIRMED by listing them: 0 idle, 5 walk or run, 15
   fall, 16 get up, 17 death, 32-35 attacks, 36-37 hit, 40 thrust), and the attack logic asks for
   moves 5-8, 13, 32-35 and 40, which every hero has.
3. **Its type's rows** in game data: node trees (+0x1D4), palette tables (+0x77C normal, +0x6E4
   frozen), damage (+0x5958) and life (+0x6110: the hero's own rows from the other set).
4. **The moves**: the other set's hero move table and its animations (58 Ignatius, 61 Nadia),
   copied as records; the 192-slot directory takes what fits and the rest goes through the `limits`
   extension list (12 of them in Chelsea).
5. **Looks**: the body's texture page in a free page slot (`extend.PC_SLOTS`), the palettes its
   faces use appended to the `.001`, its faces pointed at both.

What the drawing needs (CONFIRMED, runs "nadia 1"-"nadia 6"):
* A character's draw rewrites every face's CLUT from **table[palette number]**
  (`GT_BuildTreePersoClut` 0x424680; the character's own tables +0x2BC / +0x2C0 win over the type's).
  A cloned creature's own tables painted Nadia with the zombie's palettes ("Bad prim in addprim").
* A hero has no tables and **its faces carry no meaningful palette numbers** (the hero is drawn
  without a table: number 0 with several CLUTs). The tool numbers the distinct CLUTs, writes each
  face's number (triangle +20, quad +24) and makes the table: run "nadia 6" drew the set-2 hero
  Nadia right that way. MAP21's Nadia is exactly the hero model (same 36 nodes, meshes and flags,
  node by node) with such numbers.
* The title level keeps its palettes on page 10 (x 640; it locks 10 screen pages), the levels on
  page 5 (x 320): CLUT ids are converted with each level's own palette page ("nadia 4": wrong
  colours before this).
* +0x2B4 is a colour list (count +0x38D) read by `Init_perso0_prim` for every character ("nadia 3"
  crashed with the zombie's count and no list).

## The patch side (`companion`)

At a level's first frame, a character of type 0 or 1 besides the hero is the partner: it is
woken and becomes the companion, and the "first creature to fight joins" rule stays off for the
level, even after the partner falls. New for every companion: **following** (`comp_follow`): with
nobody to fight, beyond 600 units from the hero it walks toward the hero the way creatures chase
(the hero as its target, `GT_PeopleDo_FWD` 0x4415E0), within 350 it stops the way the engine stops a
walk (`do_PuitRotat`'s reset of +0x39B, +0x39C, +0x38E, +0x38A, +0x330).

## Runs

| Run | What | Result |
|---|---|---|
| nadia 1 | Chelsea set 1, set-2 data appended, hero body | crash in `ajoute` (0x44ECB8): the `.001` header was written from the old copy (palette count, size, checksum); fixed |
| nadia 2 | the same, header right | "Bad prim in addprim (0)": the zombie's palette tables on Nadia's faces |
| nadia 3 | MAP21's body | crash in `Init_perso0_prim` (0x439E4D): +0x2B4 list zeroed, count kept |
| nadia 4 | + her colour list | **plays**: Nadia beside Ignatius, fights zombie 7, which falls; colours wrong (title palette page) |
| nadia 5 | + palette page 10 for MAP21 | **right colours** (dark hair, red ribbon and top, cream trousers), as on the title screen |
| nadia 6 | the set-2 hero body with made tables | right colours too |
| ign 1 | set 2 (Nadia) with Ignatius built in | **Ignatius partner drawn right, fights zombie 7** (803 → 563 from its blows) |
| lvl 3 | Highgate Cemetery (MAP3) by the level chooser | Nadia joins (health 1,606), fights zombie 23, follows, brought back; no crash |
| lvl 16 | level chooser index 16 = MAP17, the Jose boss | Nadia in the boss room, follows, **fights Jose** (kind 5) from 59.6 s |
| poff 1-2 | `[game] partner=0` (poff 1 ran the old DLL by mistake) | "left out"; no Nadia; the first zombie to fight joins, and follows too |
| nadia 7-9 | following | "nadia 9" at 90 s: 1,208 units behind, walking (state 6), 326 two seconds later and stopped; fights a werewolf (slot 2) and a zombie (slot 9); health 803 → 451 |

## Her own voice (CONFIRMED by logging; not listened to)

Sounds come from the set's bank (`.002`; [formats/sound-banks.md](formats/sound-banks.md)): a
character's animation events of type 1 and 9 play sample number *n* of the loaded bank, so the
animations copied from the other set named the wrong samples. `partner.py` (`add_voice`) now
renumbers those events by the sample's name and appends the samples the bank lacks (on the PC a
48-byte header naming `WAV/<name>.WAV`, every file shipped with the game): for Nadia `shir1`,
`shir2` (voice), `shirjmp` (jump), `wouf6`, `wouf7` (swings); for Ignatius `igna1`-`igna4`,
`ignajmp`, `chutigna`, `wouf5`. The `.001` header's `.002` checksum and size follow.

The engine holds at most **90 sounds a level** (the `Sound` array at 0x8F13C0, 12 bytes each, ends
at the role table 0x8F1800; 12 instructions and one loop end name it: a limit-adjuster target if
ever needed). The fullest bank (MAP3, 82) reaches 87, so it was not needed.

Test aid `[log] partner_sounds=1`: the two calls of `GT_KeyOn` (0x420C5B, 0x420CB1) go through a
wrapper that logs the sample numbers the companion plays (the bank's names are freed after the
load). Runs "voice 3" (Ignatius, Nadia partner): `shir2` and `wouf7` from the appended samples,
`wouf2` shared; "voice 4" (Nadia, Ignatius partner): `igna2` ×3 appended, `wouf`, `wouf2`.
("voice 1-2": the switch not read, a second `[log]` section; then empty names.)

## Which levels (`partner.py --all`, CONFIRMED by the tool's report)

Every level both ways (MAP0-20, the recreated Manche MAP22), the partner in a free character slot,
its page in page slot 1. Animations through the `limits` extension: 0 to 27 a level (MAP19 27,
MAP12 24, MAP10 15, Chelsea 12). MAP16 (only the Yeti) and MAP20 (no characters) have no creature
to clone: the clone takes Chelsea's zombie record there (built, not played). MAP23 (Crowley as the
hero) is left out. Played: MAP0 both ways, MAP3, MAP17 (runs above); the others are HYPOTHESIS
until played.

## Known limits

* **Hurt sound**: the "hero hurt" sound is a role-table slot (0x20, `ignaaie` in Ignatius's sets),
  not an animation event; whether the engine plays it for the partner is not checked.
* **Frozen look**: Ignatius's partner has no frozen palette (his alternative table = the normal one).
* **Story**: cut-scenes, the loading pictures and the end of the levels are the one-hero originals.
* It is the companion: enemies fight it when it is nearer than you, it cannot open doors, pick up
  items or end a level; you cannot switch to it.
* It keeps the cloned creature's speeds and reaction ranges (from 0x180 on).
* The "Partner Hero" menu row is built but its look on page 6 is not yet checked in a run.
