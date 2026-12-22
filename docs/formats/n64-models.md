# N64 models and the split level data

Status labels: **CONFIRMED** = read from the N64 program (MIPS, big-endian, no debug names; read
with capstone) and checked on the data of every level; **HYPOTHESIS** = interpretation still to
test (nothing has been run in an emulator yet). Tool: `tools/formats/n64_models.py` (`export`,
`compare`); viewer: `tools/viewers/models.html`, version "N64 (USA)" (needs `n64_tex.py export`
first). Comparison with the PS1: `tools/formats/model_compare.py`, viewer
`tools/viewers/model_compare.html` (both versions side by side). Exports are game data: they stay
in `work/viewers/models/` and are never published. Related: [n64.md](n64.md) (cartridge), [n64-textures.md](n64-textures.md),
[level-data.md](level-data.md) (the PS1 records).

## Summary

* **The N64 split the PS1's one level-data file into many files**, joined by links that name a
  file as well as an offset. The level's directory (`game_data`, the PS1 `.003`) is kept at the
  PS1 offsets, with these wider links. (CONFIRMED)
* **Every mesh was rebuilt for the N64**: texture coordinates moved into the vertices (texels of
  a 64 × 64 tile), the faces became 4-byte vertex lists, and a small "drawing stream" per mesh
  says which texture, palette and colour each run of faces uses. All 5,014 meshes of the 23
  levels decode; every textured face names its page, tile and palette. (CONFIRMED)
* Compared with PS1 Japan (the data the N64 descends from), mesh by mesh: **4,036 of 4,423
  paired meshes have exactly the same vertex positions**; the N64 draws **about 10 % fewer
  faces**, nine tenths of them back sides of double-sided surfaces; it textures 3,883 faces the
  PS1 draws flat; it re-cut a few models; and it has **two new templates (362, 363)** plus three
  small objects. Its extra Crowley in MAP19 is MAP11's model. (CONFIRMED counts; meanings:
  HYPOTHESIS; "Compared with PS1 Japan" below)
* **Level objects** keep their links but were laid out anew, their sector numbers became N64
  records, and seven levels renumbered them ("Objects" below). (CONFIRMED)
* The character record (`Perso`) is the one record whose layout changed: skeleton links at words
  0x10–0x3F (PS1 0x13–0x42), default animation word 0x0D, extra scene nodes words 0xAA–0xAE,
  type byte 0x3D0 ([n64-animations.md](n64-animations.md)). (CONFIRMED)

## Links across files (CONFIRMED)

A PS1 link is offset + 1 into `.004`. An N64 link is **(file number as the program counts, i.e.
our number + 1) << 20 | (offset + 1)**: the top 12 bits name the file, the low 20 bits the offset
+ 1. Example: the structure file's first word 0x24F002B9 = file 0x24F − 1 = 590, offset 0x2B8: the
hero's `Perso` record. Files that hold such records often begin with links to themselves.

## `game_data` (CONFIRMED)

The level's **structure file** (the last file of its first range, 10,984 bytes, loaded at RAM
0x800B4B70) is the PS1 `.003` with the wider links, at the same offsets: +0x0000 the hero's
`Perso`, +0x0064 mesh links, +0x0130 character links, +0x01D4 scene-node (`MY_TREE`) links,
+0x0704 / +0x07A0 the character palette tables ("Character palette tables" below), **+0x083C** object (`OBJ`) links (MAP0: 106, all into file 577; the PC's
+0x0814: "Objects" below), +0x0F34
animation links (into the animation files: the per-level `Pnnx…` files and shared ones), +0x123C
links to the level data, the sector grid and the sector-number table; +0x1254 / +0x1258 the
palette count and bitmap ([n64-textures.md](n64-textures.md)). The loader (RAM 0x8005F550)
copies it there, then the role file to 0x800B3E98 and the texture-name records to 0x800B9730.
`MY_TREE` keeps its PS1 layout, so the PS1 walker works with the new links; `OBJ` keeps its
links but moved its other fields, and `Perso` moved its skeleton, default-animation and trigger
words (summary and "Objects"). Not all tables stay at the PS1 offsets: objects, animations and
the boss block moved ("Objects").

## Objects (CONFIRMED in the N64 program and on all 22 levels, 2026-12-02)

Read from the level loader's link fix-up (RAM 0x8005F550, its loops at 0x800603C0; the object
fix-up at 0x8005E9EC) and the object routines (the strike check at RAM 0x80010B44, the radius
break at 0x80010C40, both calling `add_break_obj` at 0x8000FC80), then checked on every object
of every level against PS1 Japan. Tools: `n64_models.py export` (the objects go into the model
files, in `lev_models.py`'s format) and `lev_triggers.py n64_usa` (what sets them off); viewers:
`tools/viewers/levels.html` (objects and triggers in the level) and `models.html`.

**`game_data` tables** (N64 / PC): objects **+0x83C** / +0x814 (320 objects, then 46 / 43
templates: the items and effects the game spawns), animations **+0xF34** / +0xF00 (192 slots),
boss block **+0x2A04** / +0x6360 (24 slots), light levels **+0x1F4C** / +0x57F8 (read by the
N64 floor code at RAM 0x8000A944; equal in all 22 levels; [map-sectors.md](map-sectors.md)
"Word 1"). The visibility zones' hide lists the N64 reads from the map file's header (+0x30). The N64 structure file is 14,684 bytes shorter than
the PC's `.003` but ends the same 228 bytes after the boss block: the part between was taken out
(among it the PC's camera shots, game data +0x1750).

**`OBJ`, big-endian**: the links stay where the PS1 has them; the other fields moved.

| N64 | PC / PS1 | Content |
|---|---|---|
| +0x00 / +0x04 / +0x08 | same | links: behaviour record S, scene tree, a third record |
| +0x0C / +0x0E / +0x10 | +0x18 / +0x1A / +0x1C | x, y, z |
| +0x12 / +0x1A | +0x1E / +0x26 | copies of x and y (start values) |
| +0x14 / +0x16 / +0x18 | +0x20 / +0x22 / +0x24 | angles |
| +0x1C | +0x28 | colour |
| +0x20 / +0x24 | +0x2C / +0x30 | flags (words 11 and 12, the same bits: [level-data.md](level-data.md) "Object triggers") |
| +0x28 / +0x2A | +0x38 / +0x3A | number of sectors and their list (**N64 sector records**) |
| +0x34 | (PC +0x5A, written at load time from the name) | **item kind** of a pick-up (1–14, [../engine/items.md](../engine/items.md)); set on all 1,000 pick-ups (flag 0x40000000) and on no other object (CONFIRMED on the data, 2026-12-04) |
| +0x36 / +0x38 / +0x3A | +0x54 / +0x56 / +0x58 | a u16 (open), state counter, **ID** |
| +0x3C / +0x3E | +0x34 / +0x36 | grid cell |

The PC's three words at +0x0C and its name string at +0x44 are gone. The **behaviour record S**
keeps its layout: the fix-up treats words 0–5 as the PS1 does (models for states 1 and 2, two
trees, the 48-node table, the animation) and the bytes from +0x32 on compare equal; the N64 zeroed
the PC's left-over values in S+0x44 / 0x46 where no flag uses them. **`Perso`**: the trigger
fields sit 0x44 bytes later than on the PC up to +0x37E (start x / z +0x2C0 / +0x2C8, wake lists
+0x2FC, flags +0x314, +0x374, walls +0x3C0 / +0x3C2), 0x48 bytes later from +0x380 on (objects
+0x3C8 / +0x3CA, ID +0x3CE, type +0x3D0); matched on 154 characters of five levels.

**Sector numbers became N64 records** (through the cartridge's PS1 → N64 table, [n64.md](n64.md)):
the objects' sector lists, the walls that break (S+0x40 / 0x42: 1,338 and 1,344 converted), the
step sectors (S+0x48: 323), the characters' wake lists and walls and the arrival sectors of event
70, as in the doors' events ([n64-animations.md](n64-animations.md)). HYPOTHESIS: the N64
program's scripts number their hard-coded sectors the same way (not compared).

**Compared with PS1 Japan** (objects matched by position and facing): 3,815 of the N64's 3,839
objects have a PS1 twin (3,276 under the same number, 16 nudged by up to 16 units). The N64
dropped 56 objects and added 24, and **renumbered the objects of MAP5, 10, 11, 13, 15, 17 and
18**, carrying every reference along: all 263 object links and all 53 boss-block slots name the
same objects as on the PS1; links to dropped objects were cleared (5, in MAP15). Gameplay edits
are few, about 30 objects: in MAP1 five objects become harmful in a state and one is now set off
by a step; four MAP15 objects no longer wake a character; three step sectors changed (MAP13,
MAP18); MAP12 gave six objects a behaviour record; MAP17 added a sound loop; six objects of MAP2
and MAP14 lost an explosion bit. Objects only on the N64: 12 in MAP10, 6 in MAP20 (the larger
hidden room), single ones in five levels; dropped: 16 in MAP13, 13 in MAP18, 11 in MAP5, 6 in
MAP17, 5 in MAP15 and more. Triggers: `lev_triggers.py n64_usa --survey` (1,353 objects with a
behaviour record; ten levels identical to PS1 Japan record for record).

**Level 22**: 17 placed objects; one breaks with a blow; two creatures (a Faceless and a Spider)
wake when the hero enters one of four sectors (their wall link names sector 0: HYPOTHESIS, an
unfilled field).

**Correction**: until 2026-12-02 `n64_models.py` walked the objects at the PC's offsets. That
labelled every N64 object 10 slots too low and left out 439 template meshes (items and effects),
now in the export (totals below).

## Mesh (`MY_ATM`), big-endian (CONFIRMED)

| Offset | Content |
|---|---|
| +0x00 … +0x04 | numbers of flat triangles, textured triangles, flat quads, textured quads, vertices (bytes, as on the PS1) |
| +0x05 | flags (bit 0: the +0x10 block exists) |
| +0x08 | link → vertices, 8 bytes each: x, y, z (s16), then **t, s** (bytes): the texel in a 64 × 64 tile (byte 6 = t, down; byte 7 = s, across; the renderer makes them 10.6 fixed point) |
| +0x10 | link → 8 bytes (meaning unknown) |
| +0x14 … +0x20 | 0 (the PS1's face links) |
| +0x24 | link → the **drawing stream** |
| +0x28 / +0x2C / +0x30 / +0x34 | links → flat triangles, flat quads, textured triangles, textured quads, **4 bytes each** |

* **Triangle**: three vertex numbers (bytes) and a flag byte (0x00, 0x08, 0x28 seen).
* **Quad**: four vertex numbers of 5 bits each from the top bit; the low 12 bits hold something
  else (not decoded). The corners go **round the edge** (1,018 of 1,019 quads in MAP0 lie flat
  that way, 12 as the PS1's zig-zag), so a quad splits into corners 0-1-2 and 0-2-3.
* Vertices are split where a corner needs other texture coordinates, so N64 meshes have more
  vertices than the PS1's (MAP0's largest hero part: 49 against 29).

### Drawing stream (parsed at RAM 0x80066160)

A 4-byte header (u16 a size, a byte 0 or 1, a byte = number of draw records; the game reads
none of it: it stops when all of the mesh's faces are drawn), then:

| Byte | Length | Meaning |
|---|---|---|
| `0xFE` r g b | 4 | colour of the following flat faces |
| `0xFF` page palette flags | 6 | texture of the following textured faces: page and palette are u16 **little-endian**; page bits 0–13 = the **page file** (our numbering), bits 14–15 = blend mode; palette = **global** palette number (0xFFFF = none); flags bits 0–3 = **the tile** in the page, bit 5 = semi-transparent (HYPOTHESIS: the renderer tests it) |
| `0xFC` x, `0xFD` x | 2 | only in the hero's cross-part mesh (16 flat triangles that join body parts, as on the PS1; also one character mesh in MAP15 and in MAP21): HYPOTHESIS, they take vertices from other body parts; those faces are not exported |
| any other byte n | 5 | a **draw record**: n vertices, then the numbers of flat triangles, flat quads, textured triangles and textured quads drawn with them. A face's vertex numbers count from the record's first vertex: the renderer adds n × 8 to its vertex pointer after each record (RAM 0x8006695C). One hero mesh reaches into the next record's vertices that way |

Checked: in every mesh the records use exactly the mesh's vertices and faces.

### At load time and when drawing

* **Fix-up** (RAM 0x80065A40): the game rewrites every `0xFF` command for its level: the page
  file becomes the level's tile-table index (the texture record's slot − 1, blend bits moved to
  bits 5–6), the global palette its rank in the level's palette bitmap.
* **Drawing**: per triangle the routine builds three N64 vertices (`Vtx`: position, s and t, the
  `0xFE` colour) and carries palette, page and flags in their unused flag fields; a later stage
  (RAM 0x80062454) passes them to RAM 0x80076AA4 / 0x80076B50: tile = table[index] (RAM
  0x800C4AB0) + (flags & 15). The stream's palette is final, except for a **frozen** creature:
  then each palette is first swapped through its type's palette tables (next section). The
  graphics microcode is **F3DEX2** (matrix command 0xDA, segment command 0xDB).

### Character palette tables (CONFIRMED in the code and on all 22 levels, 2026-12-05)

* **Where**: `game_data` +0x704 (**alternative**) and +0x7A0 (**normal**), one link per character
  type 0–38 (the PS1 has 38 types at +0x6E4 / +0x77C, [level-data.md](level-data.md)). Each table is
  20 big-endian u16 global palette numbers; at load (RAM 0x8005F494–0x8005F510) every entry becomes
  the palette's rank in the level's list (RAM 0x80065930), as the stream's palettes do.
* **The normal table is what the files already draw**: 36,038 of the 36,227 textured creature faces
  use a palette from their type's normal table. The **hero has no tables** (both type-0 links are
  0); its 12 palettes (global 9–20) are shared by every level and are the PS1's colour for colour
  (MAP0: the most used one, global 11 = PS1 palette 84, a dark grey ramp, on 208 N64 and 129 PS1
  faces). So the export needs no extra step for the normal look.
* **The alternative table is the frozen look**. The freeze potion (`FIOL_FRZ`,
  [items.md](../engine/items.md)) calls the routine the PC names `GT_SetPeopleFreezed`. It sets the
  creature's frozen bit (`Perso` +0x2CC bit 0x20000000 on the PC; on the N64 +0x310, set at RAM
  0x80036458 and 0x80036B80). While the bit is on, the N64 draw code (RAM 0x8006A510 and
  0x8006B248) swaps every face palette through RAM 0x800660E4: the palette's position k in the
  normal table → entry k of the alternative table. Over the 22 levels, 64 type tables differ from
  their normal ones; 58 of them are bluer and darker (MAP0 Zombie: mean colour 136, 124, 114 → 68,
  115, 151). The other six belong to the bats (types 30–32), whose alternative palettes are black.
  The Hellhound's and the Demon's two tables are equal.
* **Who can be frozen differs**: the PC's routine refuses only types 16 (Hellhound) and 22
  (Demon), written into the code. The N64 reads a per-type byte instead (`game_data` +0x1F8F +
  53 × type, that is byte 27 of the type's damage record, [../engine/combat.md](../engine/combat.md)
  7.3; 0 = refuse; the PS1/PC structure file is 25,668 bytes and has no such table there).
  The byte is 0 for Crowley, the Hellhound, the Boss and the bats, and 255 for every other loaded
  type, the Demon included (its colours do not change). Whether the PC's potion can reach Crowley,
  the Boss or a bat at all is not traced (HYPOTHESIS: a gameplay difference to check in Phase 4).
* **Faces without a frozen colour (N64 only)**: 189 creature faces use a palette that is not in
  their normal table: the MAP16 Yeti (128), the MAP21 Nadia (53) and the MAP17 Jose (8). The swap
  routine answers -1 for them and the draw code passes that on as the palette. What a frozen Yeti
  shows there is not traced. On the PS1 and PC a face stores a position in the table, so every
  face has a frozen colour.
* The PS1's swap routine (`GT_BuildTreePersoClut`) survives at RAM 0x80031798 and is still called
  where the PC calls it, but the PS1-layout face lists it rewrites (mesh +0x18 / +0x20) are empty in
  N64 meshes: it changes nothing there. The N64 swaps at draw time instead.

## Compared with PS1 Japan (`model_compare.py`, 2026-12-05)

The first count (`n64_models.py compare`) matched meshes only by identical position sets: 4,036
the same, 784 only on the N64, 430 only on the PS1. `tools/formats/model_compare.py` now **pairs**
every N64 mesh with its counterpart through the level's structure: the hero with the hero,
characters by creature (name or type number; MAP15 moved the Snake from slot 1 to slot 0), placed
objects by position and facing (seven levels renumbered them), template slots by shape (from
slot 327 on, N64 slot k holds PS1 slot k + 1), then node by node or by shape inside each owner.
It then compares the positions and the faces of each pair (method in the tool's docstring). The
viewer `tools/viewers/model_compare.html` shows each pair side by side with one camera and marks
the faces that exist in one version only. All counts below are CONFIRMED (22 levels; MAP22 has no
PS1 counterpart); what the changes are for is HYPOTHESIS.

### Pairs and lone meshes

| Owner | same | moved | trimmed | extended | nudged | reshaped | different | only N64 | only PS1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| hero | 660 | 0 | 22 | 22 | 0 | 0 | 0 | 22 | 0 |
| characters | 1,661 | 0 | 17 | 0 | 0 | 4 | 5 | 33 | 17 |
| objects | 1,517 | 1 | 111 | 10 | 140 | 8 | 47 | 342 | 26 |
| mesh tables | 198 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **total** | **4,036** | **1** | **150** | **32** | **140** | **12** | **52** | **397** | **43** |

Categories compare the vertex positions: *same*; *moved* (one constant offset); *trimmed* (the N64
keeps a subset); *extended* (every PS1 position plus more); *nudged* (same count, each position
within 4 units); *reshaped* (at least 30 % shared); *different* (less). Of the 4,423 pairs, 91 %
have identical positions. Characters and templates repeat in every level that loads them, so the
distinct edits are fewer: 2 on the hero, 9 on characters, about 210 on objects (most in one level).

### Faces

| Owner | faces PS1 | faces N64 | only on PS1 | only on N64 | flat on PS1, textured on N64 | back faces PS1 | back faces N64 |
|---|---:|---:|---:|---:|---:|---:|---:|
| hero | 15,862 | 15,576 | 396 | 308 | 2,706 | 1,188 | 836 |
| characters | 38,539 | 35,794 | 682 | 324 | 1,092 | 5,297 | 2,769 |
| objects | 44,277 | 36,903 | 1,702 | 1,087 | 85 | 8,105 | 1,677 |
| mesh tables | 7,260 | 7,216 | 88 | 88 | 0 | 2,200 | 2,112 |
| **total** | **105,938** | **95,489** | **2,868** | **1,807** | **3,883** | **16,790** | **7,394** |
| of which pairs with identical positions | 93,154 | 84,293 | 1,081 | 378 | 3,883 | 14,493 | 6,255 |

The two exports split a quad along different diagonals, so faces are compared by their corners:
a face exists in the other version when its three corners are corners of a face there (a
triangle or a whole quad). A *back face* points against the N64 face on the same corners: a
second copy that shows the surface from the other side.

1. **The N64 has about 10 % fewer faces, and nine tenths of the gap are back faces**: 16,790 on
   the PS1, 7,394 on the N64. The faces pointing the main way agree (about 77,000 on each side in
   the identical-position pairs). HYPOTHESIS: the N64 shows those surfaces from both sides
   without a copy (its renderer can turn back-face culling off; the triangle flag byte 0x00 /
   0x08 / 0x28 is the first candidate), or they are one-sided on the N64. To settle in the N64
   renderer code or an emulator.
2. **3,883 faces that the PS1 draws in one flat colour are textured on the N64**, never the
   reverse: the hero's 123 in every level (2,706), 1,092 on characters, 85 on objects. Measured
   2026-12-05 (CONFIRMED): the texels under each N64 face against the PS1 face's flat colour.
   * **Hero**: almost no change. The PS1's flat black (most faces) or dark red (two mirrored
     parts, 19 faces each) becomes a near-black or dark-red texture: median 3 colours per face,
     median colour difference 4 on a 0–255 scale. The only visible gain is on the two dark-red
     parts, where the N64 carries the fold shading of their textured half over the whole part.
   * **Crowley** (763) and **Nadia** (67): mostly one or two colours, close to the PS1's.
   * **Real changes, on few faces**: the Spider (50), Insect (20) and Boss (24) faces become darker
     and detailed (10–14 colours); the Banshee's 28 flat black faces become a brown-grey texture;
     the Zombie's 96 and Faceless's 32 become lighter textures; the 85 object faces gain detail
     (median 12 colours).

   Corrected 2026-12-05: this finding used to say that the viewer drew the N64 hero almost black
   because our export did not apply the character palette tables. The hero has no such tables and
   uses the PS1's palettes colour for colour: Ignatius's dark look is the real one ("Character
   palette tables" above).
3. **Faces in one version only**: 2,868 PS1 faces have no N64 face on their corners, 1,807 N64
   faces none on the PS1, mostly in the edited meshes below (1,081 and 378 where the positions are
   identical).
4. **Four meshes keep their vertices but lost every face on the N64** (face counts 0 in the mesh
   header): MAP19 object 0 (two meshes of 17 faces each on the PS1), MAP14 object 207 (36 faces)
   and a 4-face part of MAP11 object 41. HYPOTHESIS: hidden on purpose.

### Edited models

* **Hero**, in every level: one flat-coloured part trimmed (6 → 5 positions), one extended
  (12 → 15 positions, 21 → 24 flat faces, three new corners up to 51 units out). Its cross-part mesh
  (16 flat faces joining body parts) is exported without faces, so it is listed as "only N64"
  (22 meshes, one per level; also one Snake mesh in MAP15 and one Nadia mesh in MAP21).
* **Characters** (9 edits): Faceless (one part cut from 46 to 12 positions and 32 to 24 faces,
  one from 46 to 41 positions, one re-cut to 105 faces from 112; MAP7, 9, 10, 14), Banshee (two
  parts 46 → 36 and 37 faces; MAP3, 4, 11, 19), Pepys (one part re-cut, 26 → 25 positions, corners
  up to 71 units apart; MAP1, 5, 11), Snake (two parts re-cut; MAP15), Jose (one part 197 → 133
  faces; MAP17).
* **Objects**: 98 nudged (corners moved by at most 4 units, often also fewer back faces), 46
  trimmed, 46 different (28 of them parts of MAP11 object 41, rebuilt slightly smaller and re-cut:
  best-fit scale 0.95 to 0.99 for most parts), 10 extended, 8 reshaped, 1 moved. In every level one
  item mesh (MAP0 object 4, template 348 and others) went from 68 positions and 32 faces to 48 and
  16, and template 325, a flat disc 168 units across, from 104 faces to 48 with the same outline.

### Content in one version only

* **New on the N64**: **templates 362 and 363**, 8 meshes each, about 1,200 faces per level, in
  MAP19 and MAP21: the only sizeable new models (no PS1 Japan mesh in any level or set comes close:
  the nearest shape cost is 0.18 or more, against at most 0.02 for real near-copies). What uses
  them: open (HYPOTHESIS: something of the N64's ending, as MAP19 also holds the N64's extra
  Crowley). Also three small flat objects: MAP5 object 240 (where the PS1's larger object 294
  stands, 86 units away), MAP10 objects 156 and 208.
* **Copies of models that exist**: the N64's extra Crowley in MAP19 (31 meshes) has exactly the
  positions of PS1 MAP11's Crowley; 229 more N64-only meshes have exactly the positions of another
  mesh of the same level (mostly templates holding item models that the PS1 keeps in placed
  objects); templates 364 and 365 hold a quad of PS1 MAP10, template 343 (MAP21) a mesh of PS1 MAP0.
* **Only on the PS1** (43 meshes): MAP15's Zombie (17 meshes; the N64 loads only the Snake
  there), the 104-face disc of template 325 (22, above), MAP17 objects 3 and 27, MAP15 object 10,
  MAP5 object 294.

**For the port (HYPOTHESIS)**: the PC base already has the fuller models (every PS1 face, both
sides of double-sided surfaces, the finer disc and item meshes). From the N64, two things are
worth a look in Phase 4/5: the few creature and object faces whose textures really change the
look (Spider, Insect, Boss, Banshee, Zombie, Faceless, 85 object faces; the hero's gain is too
small to matter) and templates 362/363 (once their use is known). The extra Crowley is a staging
change with an existing model (Phase 4, with the N64 ending).

## Totals of the export (CONFIRMED)

23 levels: 5,014 meshes with vertices (990 links lead to meshes without), 83,196 textured faces
(all with page, tile and palette), 1,280 flat faces, 432 cross-part flat faces not exported;
3,837 objects (253 animated, 1,349 with a behaviour record). Until the object-range fix of
2026-12-02: 4,593 meshes and 72,638 textured faces.

## Open

* Assembling characters with their animations in the model viewer (open for the PS1 too;
  the skeletons and animations are decoded: [n64-animations.md](n64-animations.md)).
* The +0x10 block, the quads' low 12 bits, the triangle flag byte (does it make a face
  two-sided? see "Faces" above), `0xFC`/`0xFD`.
* What places templates 362 and 363 (MAP19, MAP21); how the map sectors name their tiles and
  palettes.
* What a frozen Yeti, Nadia or Jose shows on its 189 faces that have no frozen colour (the N64
  passes palette -1 on). (Answered 2026-12-06: the 53-byte per-type records are the damage
  records, with four switch bytes 26, 27, 29 and 52; [../engine/combat.md](../engine/combat.md).)
