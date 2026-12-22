#!/usr/bin/env python3
"""
manche_tube.py - build the RECREATED "Manche Tube" level (Phase 5 task 4) from your own copy.

What this is: Nightmare Creatures' designer said a level was cut, a building site of the tunnel
under the Channel ("Manche") on the way to Paris, and that it was never fully built (PROJECT_BRIEF,
Phase 5). Nothing of it survives in any release (docs/UNUSED_CONTENT.md). So this is NEW content,
made for this port in the engine's own level format, and marked as recreated everywhere: the
level name, the loading picture's caption, the Port Options row and docs/MANCHE_TUBE.md.

How it is built (nothing of the game is in this file; it reads YOUR installed MAP1 files):
* The base is MAP1 (the level-table entry "Sewer Snake"): its textures (.001), sounds (.002),
  characters, animations and objects (.003/.004) stay available; brick, planks, timber shoring,
  stone and cobbles suit a tunnel under construction.
* The architecture is replaced: the 3,072 sector records are rewritten (tools/level/sectors.py)
  from the plan below, and the sector data and the lookup grid are written where MAP1's own sector
  data was (from the end of the records up to the end of MAP1's grid: about 375 KB that only
  sector data uses, docs/formats/map-sectors.md). The unpacked file keeps MAP1's size exactly:
  the game unpacks levels inside one fixed heap of 0x3D08E4 bytes (MMU_InitHeap), and MAP1's size
  is known to fit.
* Of MAP1's objects, those in PROPS below (torches, barrels, crates and the pick-ups hidden in
  them) are moved into the tunnel; the game's templates (slots 320 and up) stay; the others are taken
  out of the level's table in .003 (every loop of the program skips empty entries). Of MAP1's characters, those in CREATURES below are moved into the tunnel and the others
  taken out of the table (MAP1 itself has empty character slots 33-39). The hero (slot 40, the same
  record as game data +0) stays.
* The map header gets the new start point and camera; game data +0x1704 the new grid; game data
  +0x5914 the exit list (a count, then sector numbers: GT_GameFinish ends the level when the hero
  steps into one of them, then menu 6, the level summary).
* .004 is packed again (tools/level/rs_pack.py) and the checksums and sizes in the .001 header are
  recomputed ([2] the .003 word sum, [3] the packed .004 word sum, [7] the unpacked size); the
  game checks them at every load (load_ffcd_checksum).
* All three sets are written (1 Ignatius, 2 Nadia, 3 Play Monster), as MAP22.001-.012 in
  port/game/MAP11/ (the program's own naming: MAP<n/2>\\MAP<n>.<ext>), plus PIC/IMAGE22.JPG, the
  loading picture: your IMAGE1.JPG with a "recreated" caption.
* The proxy's switch "manche_tube" (Port Options page 4) starts a new game there (docs/PROXY.md).

The plan (one character = one 256 x 256 cell; z grows down the page, x to the right):
  #  rock: a solid block (a sector only where it touches a walkway: it carries the wall)
  .  tunnel floor, cobbles       =  boards (planks; the footstep sound of wood)
  S  start                       L  a lamp (light falls off around it)
  u  a raised boardwalk (+64)    n  a low propped section (ceiling 512 instead of 768: timber lintels)
  E  the exit (boards)           (space) nothing

Usage:
  python -I tools/port/manche_tube.py [--game port/game] [--check]
    --check  build and check everything (sectors read back with tools/formats/lev_map.py,
             grid, packing) but write nothing
"""
import argparse
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "level"))
sys.path.insert(0, os.path.join(HERE, "..", "formats"))
import sectors as SX                     # noqa: E402
import rs_pack                           # noqa: E402
from rs_unpack import rs_unpack          # noqa: E402
import lev_map                           # noqa: E402

PLAN = [
    "  ###########",
    "  #.........#",
    "  #....S....#",
    "  #.........#",
    "  #L.......L#",
    "  ####...####",
    "     #...#",
    "     #...#",
    "     #L..######",
    "     #...=====#",
    "     #...=====#",
    "     #...######",
    "     #...#",
    "     #L..#",
    "     #...#",
    "     #...#",
    "     #...#",
    "     #...#",
    "     #L..#################################",
    "     #......L.......L......L.......L.....##",
    "     #..uuuuuuu.....nnnnn...........uu....#",
    "     #..uuuuuuu.....nnnnn...........uu....#",
    "     #######################.....##########",
    "                           #.....#",
    "                           #..L..#",
    "                          ##.....##",
    "                          #...L...#",
    "                          #.......#",
    "                          #==EEE==#",
    "                          #########",
]
CELL = 256
X0, Z0 = 8192, 8192                       # plain x, z of the plan's top left corner
FLOOR, HEIGHT = 512, 768                  # floor height and room height (heights grow upwards)
OPEN = set(".=SLunE")

# textures: (page slot, palette, tile u, tile v) of MAP1's pages (tools/... texture catalogue;
# the slots 6-15 are MAP1's T_02_01 ... T_02_10, docs/formats/level-data.md "Palettes")
T_COBBLE = (6, 0, 0, 2)
T_BOARDS = (9, 9, 2, 2)
T_BRICK = (9, 6, 3, 0)
T_SHORING = (9, 5, 0, 0)                  # vertical planks: timber shoring
T_CEILING = (10, 8, 2, 0)                 # boards
T_LINTEL = (10, 11, 1, 3)                 # a timber frame
LIGHT = 2                                 # light level (MAP1's table: 0x707070)

# The creatures: MAP1's own characters (slot in game data +0x130, its type to check), moved to a
# cell of the plan (column, row). A Perso's start is +0x27C / +0x284 (x, z times 256; the only copy
# in the record, checked); the height comes from the floor at run time. Characters with Perso
# +0x2D0 = 0x10 are awake from the start. A sleeper (+0x2D0 bit 0x20 with 0x100) wakes when the hero
# enters a sector of its list 0 (+0x2B8 links [count, sectors ...] lists): its list is written again
# in place with the plan's cells (it must fit the old list's room). Their links to MAP1's objects and
# walls (+0x2D0 bits 0x40, 0x80, 0x400, 0x800: break the walls of sector +0x37C / +0x37E, set off object
# +0x380 / +0x382 on waking) are cleared, since those objects and sectors are not in this level.
ZOMBIE, PEPYS, DOCKER = 4, 20, 11
CREATURES = [
    # slot, type, (column, row), wake cells (None = awake)
    (2, ZOMBIE, (7, 9), None),
    (14, ZOMBIE, (6, 14), None),
    (6, PEPYS, (16, 20), None),
    (15, ZOMBIE, (24, 19), None),
    (23, DOCKER, (36, 20), [(28, 19), (28, 20), (28, 21)]),
    (5, ZOMBIE, (29, 25), None),
    (17, ZOMBIE, (32, 26), None),
    (28, PEPYS, (30, 27), None),
]

# The props: MAP1's own objects (slot in game data +0x814, the start of its model name to check),
# moved to a point of the plan. An object's place is OBJ +0x18 / +0x1A / +0x1C (x, -height, z, s16),
# its facing +0x24, its 512-unit grid cell +0x34 / +0x36 and its sector list +0x38 (count) / +0x3A
# (docs/formats/level-data.md "Animated level objects"). Each point is (cell column, row, dx, dz,
# height above the floor, facing or None to keep the object's own); dx, dz count from the cell's
# north-west corner (its smallest x and z). MAP1's wall torches hang 200-230 units above the floor
# on the wall line, facing along the walkway's outline edge: west wall 0x4000, east 0xC000, the
# wall at the cell's small z 0 (measured on MAP1's 16 torches). Pick-ups that MAP1 hides in a
# crate sit 1 unit from the crate's point and on the floor, as there: they come out when the
# crate breaks. Every other placed object is taken out of the table (slots 320 and up, the
# game's templates for flames, blood, dropped items, stay).
W, E, N_ = 0x4000, 0xC000, 0                                       # facings: west wall, east, small-z
TORCH_H = 220
PROPS = [
    # slot, name, (col, row, dx, dz, height, facing)
    (2, "TOCH1", (3, 4, 0, 128, TORCH_H, W)),                    # the shaft chamber
    (13, "TOCH1", (11, 4, 256, 128, TORCH_H, E)),
    (17, "TOCH1", (6, 8, 0, 128, TORCH_H, W)),                   # the south tunnel
    (28, "TOCH1", (6, 13, 0, 128, TORCH_H, W)),
    (29, "TOCH1", (6, 18, 0, 128, TORCH_H, W)),
    (31, "TOCH1", (12, 19, 128, 0, TORCH_H, N_)),                # the east tunnel
    (155, "TOCH1", (20, 19, 128, 0, TORCH_H, N_)),
    (156, "TOCH1", (27, 19, 128, 0, TORCH_H, N_)),
    (157, "TOCH1", (35, 19, 128, 0, TORCH_H, N_)),
    (158, "TOCH1", (27, 26, 0, 128, TORCH_H, W)),                # the boring-face chamber
    (169, "TOCH1", (33, 26, 256, 128, TORCH_H, E)),
    (160, "TONO4", (3, 1, 64, 64, 0, None)),                     # barrels in the shaft chamber
    (161, "TONO4", (3, 1, 64, 192, 0, None)),
    (162, "TONO4", (4, 1, 64, 64, 0, None)),
    (73, "CASS1", (13, 9, 192, 64, 0, None)),                    # the plank store
    (34, "FIOL_", (13, 9, 193, 65, 0, None)),                    #   in crate 73
    (76, "CASS1", (12, 9, 192, 64, 0, None)),
    (62, "FIOL_", (12, 9, 193, 65, 0, None)),                    #   in crate 76
    (74, "CASS1", (13, 10, 192, 192, 0, None)),
    (120, "CASS1", (11, 9, 128, 64, 0, None)),
    (119, "CASS1", (6, 15, 64, 128, 0, None)),                   # the south tunnel
    (36, "FIOL_", (6, 15, 65, 129, 0, None)),                    #   in crate 119
    (52, "FIOL_", (8, 16, 128, 128, 0, None)),
    (77, "CASS1", (17, 21, 128, 192, 0, None)),                  # the east tunnel
    (47, "FIOL_", (17, 21, 129, 193, 0, None)),                  #   in crate 77
    (68, "TONO2", (24, 21, 128, 192, 0, None)),
    (147, "CASS1", (26, 21, 128, 192, 0, None)),
    (46, "FIOL_", (26, 21, 129, 193, 0, None)),                  #   in crate 147
    (121, "CASS1", (30, 21, 64, 192, 0, None)),
    (122, "CASS1", (30, 21, 192, 192, 0, None)),
    (54, "FIOL_", (30, 21, 193, 193, 0, None)),                  #   in crate 122
    (124, "CASS1", (27, 27, 64, 128, 0, None)),                  # the boring-face chamber
    (49, "FIOL_", (27, 27, 65, 129, 0, None)),                   #   in crate 124
    (57, "CASS1", (33, 27, 192, 128, 0, None)),
    (55, "XTRA_", (33, 27, 193, 129, 0, None)),                  #   in crate 57
    (45, "FIOL_", (30, 25, 128, 128, 0, None)),
]
TEMPLATES = 320

# Extra playable characters (a PROTOTYPE, docs/EXTRA_CHARACTERS.md): the same level with the hero
# turned into one of MAP1's creatures, as the game's own "Play Monster" sets (each level's set 3)
# turn him into that level's monster. --hero NAME writes it as its own map number.
# Play it with the game's Play Monster cheat (set 3: the hero there is already a working monster
# player; runs "mon 3"-"mon 8"). In set 1 / 2 (Ignatius / Nadia turned into it) it does not play
# (runs "hero 1"-"hero 3").
#   name: (map number, donor character slot in MAP1, its type, caption line, move copies)
# A character's +0x48 points to its move table: 64 entries of 8 bytes, each an animation name
# ("P08ATA02" = character type 08, action ATA, number 02). The hero code asks for fixed move
# numbers: Strike (and the other attack button) of a monster player is move 35 (GT_PlayPerso:
# GT_SetHeroWeapKick(hero, 0x23)). The werewolf's 35 is its attack P08ATA02; Crowley's 35 is
# the filler P06OBS01 and his attack P06ATA02 is move 32, so 32 is copied to 35 (to, from).
HEROES = {
    # Crowley has no hit, fall or death animation anywhere in the game (he is never hit: his model
    # has no collision spheres, and the engine skips any hit on type 6); he borrows Pepys's, the
    # other human of the level, at the move numbers of Pepys's own set-3 hero (MAP4.011): 15 fall,
    # 16 get up, 17 death, 21 knocked out, 24 head, 29 block, 36 and 37 hits. The hits themselves
    # come from the manche_tube patch (a distance test for a hero without spheres).
    "crowley": (23, 21, 6, "playing as Crowley - a recreated character",
                ((35, 32), (15, b"P20CHU01"), (16, b"P20REL02"), (17, b"P20MOR02"), (21, b"P20KOO03"),
                 (24, b"P20TET01"), (29, b"P20LOK05"), (36, b"P20TOU03"), (37, b"P20TOU02"))),
    "pepys": (23, 3, 20, "playing as a Pepys - a test of the method", ()),   # control: a playable type
}
DMG, LIFE, DMG_REC, LIFE_REC = 0x5958, 0x6110, 52, 8                # per-type tables in game data
F_WOOD = 0x20000000                       # first floor: the second footstep sound


def cells():
    grid = {}
    for r, row in enumerate(PLAN):
        for c, ch in enumerate(row):
            if ch != " ":
                grid[(c, r)] = ch
    return grid


def floor_of(ch):
    return FLOOR + (64 if ch == "u" else 0)


def ceil_of(ch):
    return FLOOR + (512 if ch == "n" else HEIGHT)


def make_shade(lamps):
    def shade(x, z, h, base=34, gain=150, reach=1100.0):
        v = base
        for lx, lz in lamps:
            d = math.hypot(x - lx, z - lz)
            if d < reach:
                v += gain * (1 - d / reach) ** 1.5
        # a little darker near the ceiling, as the release's tunnels
        v *= 1.0 - 0.25 * max(0.0, min(1.0, (h - FLOOR) / HEIGHT))
        return min(200, v)
    return shade


def make_sectors():
    grid = cells()
    for (c, r), ch in grid.items():
        if ch in OPEN:
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = grid.get((c + dc, r + dr))
                assert n is not None, f"walkway cell {c},{r} touches nothing at {c + dc},{r + dr}"
    lamps = [(X0 + c * CELL + CELL // 2, Z0 + r * CELL + CELL // 2) for (c, r), ch in grid.items() if ch == "L"]
    shade = make_shade(lamps)
    # edges: 0 west (x0), 1 north (z1 = the next row), 2 east (x1), 3 south (z0)
    nb = {0: (-1, 0), 1: (0, 1), 2: (1, 0), 3: (0, -1)}
    out, where = [], {}
    start = exits = None
    exits = []
    for (c, r) in sorted(grid, key=lambda k: (k[1], k[0])):
        ch = grid[(c, r)]
        x0, z0 = X0 + c * CELL, Z0 + r * CELL
        x1, z1 = x0 + CELL, z0 + CELL
        walls = {}
        if ch == "#":
            for k, (dc, dr) in nb.items():
                n = grid.get((c + dc, r + dr))
                if n in OPEN:
                    top, bottom = ceil_of(n) + 32, floor_of(n)
                    walls[k] = [SX.WallPart("A", top, bottom,
                                            lambda col, row, u, h, c=c, r=r, k=k: (T_SHORING if (c + r + col) % 5 == 0 else T_BRICK),
                                            shade)]
            if not walls:
                continue
            s = SX.Sector(x0, z0, x1, z1, flags=0, light=0, walls=walls)
        else:
            fh, chh = floor_of(ch), ceil_of(ch)
            for k, (dc, dr) in nb.items():
                n = grid.get((c + dc, r + dr))
                if n in OPEN:
                    nf, nc = floor_of(n), ceil_of(n)
                    parts = []
                    if fh > nf:                    # a step up into this sector
                        parts.append(SX.WallPart("A", fh, nf, lambda *a: T_SHORING, shade))
                    if chh < nc:                   # this ceiling is lower: a lintel above it
                        parts.append(SX.WallPart("C", nc, chh, lambda *a: T_LINTEL, shade))
                    if parts:
                        walls[k] = parts
            wood = ch in "=uE"
            ftex = T_BOARDS if wood else T_COBBLE
            s = SX.Sector(x0, z0, x1, z1,
                          floor=SX.Surface(fh, lambda x, z, t=ftex: t, shade),
                          ceiling=SX.Surface(chh, lambda x, z: T_CEILING, lambda x, z, h: shade(x, z, h) * 0.8),
                          flags=F_WOOD if wood else 0, light=LIGHT, walls=walls)
            if ch == "S":
                start = (x0 + CELL // 2, z0 + CELL // 2)
            if ch == "E":
                exits.append(len(out))
        where[(c, r)] = len(out)
        out.append(s)
    assert start and exits
    return out, start, exits, where


def check_sectors(recs, data, secs):
    """Read the written sectors back with the release's reader (tools/formats/lev_map.py)."""
    fake = bytearray(0x3E0) + recs + data
    fake[0:4] = b"V4.0"
    struct.pack_into("<II", fake, 4, SX.POOL, 40)
    back = lev_map.read_sectors(bytes(fake))
    st = lev_map.checks(back)
    problems = []
    if len(back) != len(secs):
        problems.append(f"{len(back)} sectors read back, {len(secs)} written")
    for key in ("outline ends where heights begin", "edges whose wall data is walked exactly"):
        want = len(secs) if key.startswith("outline") else st["edges with wall data"]
        if st[key] != want:
            problems.append(f"{key}: {st[key]} of {want}")
    if st["sector data chained exactly"] != len(secs) - 1:
        problems.append(f"data chain: {st['sector data chained exactly']} of {len(secs) - 1}")
    for kind in ("floor", "ceiling"):
        if st[f"{kind}s covering exactly the outline area"] != st[f"{kind}s"]:
            problems.append(f"{kind}s not covering their outline")
    if st["quads with one flat texture mapping"] != st["quads tested"]:
        problems.append("floor/ceiling quads without one flat mapping")
    for g in ("G2",):
        if st[f"wall quads {g} on the grid (row/column pattern)"] != st[f"wall quads {g}"]:
            problems.append("wall quads off the grid")
    return st, problems


def place_creatures(gd, lev, where):
    """Keep the CREATURES (moved into the plan), take every other character out (slots 0-39; slot 40
    is the hero). Returns a description for the report."""
    keep = {}
    for slot, typ, cell, wake in CREATURES:
        link = struct.unpack_from("<I", gd, 0x130 + 4 * slot)[0]
        assert link, f"character slot {slot} is empty in this set"
        p = link - 1
        assert lev[p + 0x388] == typ, f"character {slot} is type {lev[p + 0x388]}, expected {typ}"
        assert PLAN[cell[1]][cell[0]] in OPEN, f"character {slot}: cell {cell} is not a walkway"
        x, z = X0 + cell[0] * CELL + CELL // 2, Z0 + cell[1] * CELL + CELL // 2
        struct.pack_into("<i", lev, p + 0x27C, x << 8)
        struct.pack_into("<i", lev, p + 0x284, z << 8)
        flags = struct.unpack_from("<I", lev, p + 0x2D0)[0] & ~0xCC0
        if wake:
            assert flags & 0x120 == 0x120, f"character {slot} is not a sleeper with a wake list"
            q = struct.unpack_from("<I", lev, p + 0x2B8)[0] - 1
            n0 = struct.unpack_from("<H", lev, q)[0]
            n1 = struct.unpack_from("<H", lev, q + 2 + 2 * n0)[0]
            room = 2 + 2 * n0 + 2 + 2 * n1
            new = struct.pack(f"<H{len(wake)}HH", len(wake), *[where[c] for c in wake], 0)
            assert len(new) <= room, f"character {slot}: the wake list does not fit"
            lev[q:q + room] = new + bytes(room - len(new))
        struct.pack_into("<I", lev, p + 0x2D0, flags)
        keep[slot] = link
    gd[0x130:0x130 + 40 * 4] = bytes(40 * 4)                      # every other character out
    for slot, link in keep.items():
        struct.pack_into("<I", gd, 0x130 + 4 * slot, link)
    return f"{len(keep)} creatures"


def place_props(gd, lev, where):
    """Keep the PROPS (moved into the plan) and the templates, take every other object out."""
    keep = {}
    for slot, stem, (col, row, dx, dz, up, facing) in PROPS:
        link = struct.unpack_from("<I", gd, 0x814 + 4 * slot)[0]
        assert link, f"object slot {slot} is empty in this set"
        p = link - 1
        name = bytes(lev[p + 0x44:p + 0x50]).split(b"\0")[0].decode("latin1")
        assert name.startswith(stem), f"object {slot} is {name}, expected {stem}"
        ch = PLAN[row][col]
        assert ch in OPEN, f"object {slot}: cell ({col}, {row}) is not a walkway"
        assert 0 <= dx <= CELL and 0 <= dz <= CELL
        x, z = X0 + col * CELL + dx, Z0 + row * CELL + dz
        struct.pack_into("<3h", lev, p + 0x18, x, -(floor_of(ch) + up), z)
        if facing is not None:
            struct.pack_into("<H", lev, p + 0x24, facing)
        struct.pack_into("<2h", lev, p + 0x34, x // 512, z // 512)
        struct.pack_into("<6h", lev, p + 0x38, 1, where[(col, row)], 0, 0, 0, 0)
        keep[slot] = link
    for slot in range(TEMPLATES, (0xDC0 - 0x814) // 4):
        link = struct.unpack_from("<I", gd, 0x814 + 4 * slot)[0]
        if link:
            keep[slot] = link
            struct.pack_into("<h", lev, link - 1 + 0x38, 0)            # no sector list: not placed
    gd[0x814:0xDC0] = bytes(0xDC0 - 0x814)
    for slot, link in keep.items():
        struct.pack_into("<I", gd, 0x814 + 4 * slot, link)
    return f"{len(PROPS)} props"


ANM_LINKS = 0x0F00                        # .003: 192 links to the level's animation records


def add_ready_events(gd, lev, names):
    """Give the named animations the event that lets a player act again (type 63: Perso +0x330
    |= 0x8000 in GT_GenObjectMessages; GT_SetHeroWeapKick and the other hero moves need it).
    Every animation of a playable monster has one (the werewolf's idle and runs at frame 1-4, its
    attacks at their end); a creature never made playable has none, so as a hero it could walk
    but never strike (runs "mon 6"-"mon 9"). An animation record holds its event count at +0x0A
    and a link to its 8-byte events (type, time, value, extra; sorted by time) at +0x1C, which the
    loader turns into a pointer (add_lffcd_file_ANM); the longer lists go at the end of .004.
    Returns how many animations were changed."""
    done = 0
    for k in range(192):
        link = struct.unpack_from("<I", gd, ANM_LINKS + 4 * k)[0]
        if not link:
            continue
        a = link - 1
        if bytes(lev[a:a + 8]) not in names:
            continue
        n = lev[a + 0x0A]
        ev_at = struct.unpack_from("<I", lev, a + 0x1C)[0] - 1
        events = [struct.unpack_from("<hHhh", lev, ev_at + 8 * i) for i in range(n)] if n else []
        if any(e[0] == 63 for e in events) or n >= 255:
            continue
        attack = bytes(lev[a + 3:a + 6]) == b"ATA"
        when = max((e[1] for e in events), default=1) if attack else 1
        events.append((63, when, 0, 0))
        events.sort(key=lambda e: e[1])
        lev.extend(bytes((-len(lev)) % 4))
        new_at = len(lev)
        for e in events:
            lev.extend(struct.pack("<hHhh", *e))
        lev[a + 0x0A] = len(events)
        struct.pack_into("<I", lev, a + 0x1C, new_at + 1)
        names = names - {bytes(lev[a:a + 8])}
        done += 1
    return done


def make_hero(gd, lev, donor_slot, donor_type, moves=()):
    """Turn the hero (character slot 40) into the creature in donor_slot, the way the game's set-3
    heroes are made (measured on MAP11's set 3, whose Pepys hero and Pepys creatures are the same
    creature record but for the fields the hero needs):
    * bytes 0-0x17F come from the creature: its model, its animation list, its texture name;
    * the hero keeps his own record from 0x180 on (start, links, timers, hero speeds), but for
      the current and next animation (+0x264 / +0x268: list entry 21, as every set-3 hero starts),
      the body measures +0x364-0x377 (the creature's), and +0x2C8 bit 0x8000, "a monster player":
      the controls then work the creature's moves (GT_PlayPerso);
    * his rows of the per-type damage and life tables (his type: 0, Nadia 1; game data +0x5958 /
      +0x6110) become the creature's, as row 0 does in every set 3."""
    hl = struct.unpack_from("<I", gd, 0x130 + 4 * 40)[0] - 1
    dl = struct.unpack_from("<I", gd, 0x130 + 4 * donor_slot)[0] - 1
    ht = lev[hl + 0x388]                                          # 0 Ignatius (sets 1, 3), 1 Nadia (set 2)
    assert hl >= 0 and dl >= 0 and ht in (0, 1) and lev[dl + 0x388] == donor_type
    new = bytearray(lev[hl:hl + 0x3A0])
    new[0:0x180] = lev[dl:dl + 0x180]
    anims = struct.unpack_from("<60I", new, 0x48)
    first = anims[21] or next(x for x in anims if x)
    struct.pack_into("<2I", new, 0x264, first, first)
    new[0x364:0x378] = lev[dl + 0x364:dl + 0x378]
    struct.pack_into("<I", new, 0x2C8, struct.unpack_from("<I", new, 0x2C8)[0] | 0x8000)
    lev[hl:hl + 0x3A0] = new
    table = struct.unpack_from("<I", lev, dl + 0x48)[0] - 1       # the move table (shared with the creature)
    own = bytes(lev[table:table + 3])                              # the creature's prefix, "P06"
    for to, frm in moves:
        name = frm.ljust(8, b"\0") if isinstance(frm, bytes) else bytes(lev[table + 8 * frm:table + 8 * frm + 8])
        lev[table + 8 * to:table + 8 * to + 8] = name
    # borrowed animations keep their own events (a playable creature's: no "ready" in a hit)
    ready = add_ready_events(gd, lev, {bytes(lev[table + 8 * i:table + 8 * i + 8]) for i in range(64)
                                       if lev[table + 8 * i:table + 8 * i + 3] == own})
    for base, size in ((DMG, DMG_REC), (LIFE, LIFE_REC)):
        gd[base + ht * size:base + (ht + 1) * size] = gd[base + donor_type * size:base + (donor_type + 1) * size]
    return f"hero = character {donor_slot} (type {donor_type}), ready events added to {ready}"


def build_set(game, set_no, secs, start, exits, where, out_dir, write, hero=None):
    e = [4 * (set_no - 1) + k for k in (1, 2, 3, 4)]
    src = [os.path.join(game, "MAP0", f"MAP1.{x:03d}") for x in e]
    if not all(os.path.exists(p) for p in src):
        return f"set {set_no}: MAP1 files not found, skipped"
    f001, f002, f003, f004 = (open(p, "rb").read() for p in src)
    gd = bytearray(f003)
    lev = bytearray(rs_unpack(f004)[0])
    size = len(lev)
    hdr = list(struct.unpack_from("<10I", f001, 0))
    assert hdr[7] == size and hdr[6] == len(gd), "the .001 header does not describe these files"
    assert lev[:4] == b"V4.0" and struct.unpack_from("<I", lev, 4)[0] == SX.POOL
    pool = (struct.unpack_from("<I", lev, 8)[0] + 0x16) * 16
    old_grid = struct.unpack_from("<I", gd, 0x1704)[0] - 1
    offs = struct.unpack_from("<4096H", lev, old_grid + 4)
    region_end = old_grid + 4 + max(offs) + 2                     # MAP1's grid lists end
    while struct.unpack_from("<H", lev, region_end - 2)[0] != 0xFFFF:
        region_end += 2
    recs, data = SX.build(secs, SX.POOL * 36)
    grid = SX.build_grid(secs)
    data_at = pool + SX.POOL * 36
    grid_at = data_at + len(data) + (-len(data)) % 4
    end = grid_at + len(grid)
    if end > region_end:
        raise SystemExit(f"the new sectors need {end - data_at} bytes, MAP1's region holds {region_end - data_at}")
    lev[pool:data_at] = recs
    lev[data_at:region_end] = bytes(region_end - data_at)
    lev[data_at:data_at + len(data)] = data
    lev[grid_at:end] = grid
    cam = (start[0], start[1] - 640)
    struct.pack_into("<4i", lev, 0x0C, start[0], start[1], cam[0], cam[1])
    struct.pack_into("<4i", lev, 0x1C, start[0], start[1], cam[0], cam[1])
    struct.pack_into("<I", gd, 0x1704, grid_at + 1)
    assert len(exits) <= 32
    struct.pack_into("<i", gd, 0x5914, len(exits))
    struct.pack_into(f"<{len(exits)}h", gd, 0x5918, *exits)
    if hero:
        hero_note = make_hero(gd, lev, HEROES[hero][1], HEROES[hero][2], HEROES[hero][4])  # before its donor leaves
    who = place_creatures(gd, lev, where)
    who += ", " + place_props(gd, lev, where)
    if hero:
        who += ", " + hero_note
    struct.pack_into("<I", gd, 0x6320, 0)                         # level flags: no weather
    gd[0x6360:0x6360 + 24 * 4] = bytes(24 * 4)                    # boss block (MAP1 has none)
    packed = rs_pack.pack(bytes(lev))
    assert rs_unpack(packed)[0] == bytes(lev)
    packed += bytes((-len(packed)) % 2048)
    wsum = lambda b: sum(struct.unpack_from(f"<{len(b) // 4}I", b)) & 0xFFFFFFFF  # noqa: E731
    hdr[2], hdr[3], hdr[6], hdr[7] = wsum(bytes(gd)), wsum(packed), len(gd), len(lev)
    n001 = struct.pack("<10I", *hdr) + f001[40:]
    if write:
        os.makedirs(out_dir, exist_ok=True)
        for x, b in zip(e, (n001, f002, bytes(gd), packed)):
            with open(os.path.join(out_dir, f"MAP{HEROES[hero][0] if hero else 22}.{x:03d}"), "wb") as f:
                f.write(b)
    return (f"set {set_no}: {len(secs)} sectors, {who}, data {len(data)} + grid {len(grid)} bytes "
            f"(region {region_end - data_at}); .004 {size} bytes, packed {len(packed)}")


def make_picture(game, write, map_no=22, extra=None):
    """PIC/IMAGE<map>.JPG: your IMAGE1.JPG, blurred and darkened, with a caption that says what this level is."""
    src = os.path.join(game, "PIC", "IMAGE1.JPG")
    if not os.path.exists(src):
        return "PIC/IMAGE1.JPG not found: no loading picture (the game then shows none)"
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    im = Image.open(src).convert("RGB")
    im = im.filter(ImageFilter.GaussianBlur(9))              # the old caption must not be read
    im = ImageEnhance.Brightness(im).enhance(0.4)
    dr = ImageDraw.Draw(im)
    w, h = im.size
    try:
        big = ImageFont.truetype("arialbd.ttf", max(16, h // 12))
        small = ImageFont.truetype("arial.ttf", max(10, h // 28))
    except OSError:
        big = small = ImageFont.load_default()
    lines = [("MANCHE TUBE", big, h * 0.38), ("a recreated level - new content for this port,", small, h * 0.56),
             ("not part of the 1997 game", small, h * 0.63)]
    if extra:
        lines.append((extra, small, h * 0.72))
    for text, font, y in lines:
        tw = dr.textlength(text, font=font)
        dr.text(((w - tw) / 2 + 2, y + 2), text, font=font, fill=(0, 0, 0))
        dr.text(((w - tw) / 2, y), text, font=font, fill=(230, 210, 170))
    if write:
        im.save(os.path.join(game, "PIC", f"IMAGE{map_no}.JPG"), quality=92)
    return f"PIC/IMAGE{map_no}.JPG {w} x {h}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", default=os.path.join("port", "game"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--hero", choices=sorted(HEROES), help="also build the level with this hero (a prototype; "
                    "its own map number, chosen with [game] manche_hero=1)")
    a = ap.parse_args()
    secs, start, exits, where = make_sectors()
    recs, data = SX.build(secs, SX.POOL * 36)
    st, problems = check_sectors(recs, data, secs)
    print(f"plan: {len(secs)} sectors ({sum(1 for s in secs if s.floor)} walkways), start {start}, exits {exits}")
    print(f"read back: {st['sectors']} sectors, {st['wall parts']} wall parts, {st['floors']} floors, "
          f"{st['ceilings']} ceilings, {st['quads tested']} floor/ceiling quads; problems: {problems or 'none'}")
    if problems:
        return 1
    out_dir = os.path.join(a.game, "MAP11")
    for set_no in (1, 2, 3):
        print(build_set(a.game, set_no, secs, start, exits, where, out_dir, not a.check))
    print(make_picture(a.game, not a.check))
    if a.hero:
        for set_no in (1, 2, 3):
            print(a.hero + ": " + build_set(a.game, set_no, secs, start, exits, where, out_dir, not a.check, a.hero))
        print(make_picture(a.game, not a.check, HEROES[a.hero][0], HEROES[a.hero][3]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
