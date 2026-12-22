#!/usr/bin/env python3
"""
extend.py - add content to a level beyond the engine's own table sizes (the data side of the
port's `limits` patch, docs/engine/limits.md).

The engine keeps fixed-size tables in each level's directory (.003, `game_data`). This tool
writes what does not fit into the port's extension records, which the `limits` patch reads:

* Animations: the directory has 192 slots (game_data +0x0F00). Animations beyond them go into
  an extension list. Slot 191 (unused by every level of the game) links to a header shaped as
  an animation record the game fixes harmlessly:
      +0x00 "NCPXANM\\0"   +0x09 0 keys   +0x0A 0 events   +0x0B 0 channels
      +0x0C u16 size       +0x10 flags 0  +0x14..+0x20 no links
      +0x24 u32 count      +0x28 u32 state (0 in the file)   +0x2C count links to ANM records
  The patch searches the 192 slots, then this list (GT_AskNewAnim).
* Creatures: the character table (game_data +0x130) holds 40 creatures and the hero. More go
  into a second list in the same record, after the animation links:
      +0x2C + 4 n   u32 count     then count links to character (Perso, 0x3A0-byte) records
  and the size at +0x0C covers it. With `[limits] characters` (up to 127) the patch puts them in
  slots 40 and up before the loader fixes the table (docs/engine/limits.md section 5).

Level files are changed in place in the game folder; the first change of a file keeps the
original beside it as `<name>.orig`, and `--restore` puts every original back.

Library use (other tools import it):
    s = load_set(game, map_no, set_no)       # f001, f002, gd, lev, hdr, paths
    anims = anim_table(s)                    # {name: offset} of the directory and extension
    rec = take_anim(lev, offset)             # one animation, links made relative to its start
    add_anims(s, [rec, ...])                 # free slots first, then the extension
    add_creatures(s, [perso_record, ...])    # free character slots first, then the extension
    save_set(s)

Command line (tests):
    extend.py --test-hero-anims MAP     move every P00 animation of MAP's set 1 into the
                                        extension list (Ignatius then works only through it)
    extend.py --test-crowd MAP N        N copies of a creature of MAP's set 1 around it (its
                                        wake rules kept), past the 40 slots
    extend.py --restore                 put back every .orig file
"""
import argparse
import glob
import math
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "formats"))
import rs_pack                           # noqa: E402
from rs_unpack import rs_unpack          # noqa: E402

GAME = os.path.join(HERE, "..", "..", "port", "game")
ANM_DIR = 0x0F00
ANM_SLOTS = 192
EXT_SLOT = 191
EXT_NAME = b"NCPXANM\0"


def set_paths(game, map_no, set_no):
    folder = os.path.join(game, f"MAP{map_no // 2}")
    return [os.path.join(folder, f"MAP{map_no}.{4 * (set_no - 1) + k:03d}") for k in (1, 2, 3, 4)]


def load_set(game, map_no, set_no):
    paths = set_paths(game, map_no, set_no)
    f001, f002, f003, f004 = (open(p, "rb").read() for p in paths)
    lev = bytearray(rs_unpack(f004)[0])
    hdr = list(struct.unpack_from("<10I", f001, 0))
    assert hdr[7] == len(lev) and hdr[6] == len(f003), "the .001 header does not describe these files"
    return {"paths": paths, "f001": f001, "f002": f002, "gd": bytearray(f003), "lev": lev, "hdr": hdr}


def save_set(s):
    gd, lev = bytes(s["gd"]), bytes(s["lev"])
    packed = rs_pack.pack(lev)
    assert rs_unpack(packed)[0] == lev
    packed += bytes((-len(packed)) % 2048)
    wsum = lambda b: sum(struct.unpack_from(f"<{len(b) // 4}I", b)) & 0xFFFFFFFF  # noqa: E731
    hdr = list(s["hdr"])
    hdr[2], hdr[3], hdr[6], hdr[7] = wsum(gd), wsum(packed), len(gd), len(lev)
    n001 = struct.pack("<10I", *hdr) + s["f001"][40:]
    for path, data in zip(s["paths"], (n001, s["f002"], gd, packed)):
        if not os.path.exists(path + ".orig"):
            shutil.copyfile(path, path + ".orig")
        with open(path, "wb") as f:
            f.write(data)


def restore(game):
    n = 0
    for orig in glob.glob(os.path.join(game, "MAP*", "*.orig")):
        os.replace(orig, orig[:-5])
        n += 1
    return n


def anim_links(lev, a):
    """Offsets inside the record of every link an animation holds (add_lffcd_file_ANM)."""
    return [0x14, 0x18, 0x1C, 0x20] + [0x24 + 4 * k for k in range(lev[a + 9])]


def take_anim(lev, a):
    """One animation record with its links made relative to its own start (+1, 0 = none)."""
    size = struct.unpack_from("<H", lev, a + 0x0C)[0]
    rec = bytearray(lev[a:a + size])
    for o in anim_links(lev, a):
        v = struct.unpack_from("<I", rec, o)[0]
        if v:
            assert a < v - 1 < a + size, "a link outside the record"
            struct.pack_into("<I", rec, o, v - 1 - a + 1)
    rec[0x10:0x14] = struct.pack("<I", struct.unpack_from("<I", rec, 0x10)[0] & ~0x100000)
    return bytes(rec)


def put_record(lev, rec, relative_links=()):
    """Append a record (4-byte aligned) and turn its relative links into links. Returns offset."""
    lev.extend(bytes((-len(lev)) % 4))
    at = len(lev)
    lev.extend(rec)
    for o in relative_links:
        v = struct.unpack_from("<I", lev, at + o)[0]
        if v:
            struct.pack_into("<I", lev, at + o, at + v)
    return at


def ext_lists(s):
    """(animation links, creature links, [(type, model link)], object links) of the extension
    record."""
    return ext_all(s)[:3]


def ext_objects(s):
    return ext_all(s)[3]


def ext_all(s):
    gd, lev = s["gd"], s["lev"]
    link = struct.unpack_from("<I", gd, ANM_DIR + 4 * EXT_SLOT)[0]
    if not link or bytes(lev[link - 1:link + 7]) != EXT_NAME:
        return [], [], [], []
    h = link - 1
    n = struct.unpack_from("<I", lev, h + 0x24)[0]
    size = struct.unpack_from("<H", lev, h + 0x0C)[0]
    anims = list(struct.unpack_from(f"<{n}I", lev, h + 0x2C))
    chars, models, objs = [], [], []
    if size >= 0x2C + 4 * n + 4:
        m = struct.unpack_from("<I", lev, h + 0x2C + 4 * n)[0]
        chars = list(struct.unpack_from(f"<{m}I", lev, h + 0x30 + 4 * n))
        at = h + 0x30 + 4 * n + 4 * m
        if size >= at - h + 4:
            k = struct.unpack_from("<I", lev, at)[0]
            v = struct.unpack_from(f"<{2 * k}I", lev, at + 4)
            models = [(v[2 * i], v[2 * i + 1]) for i in range(k)]
            at += 4 + 8 * k
            if size >= at - h + 4:
                j = struct.unpack_from("<I", lev, at)[0]
                objs = list(struct.unpack_from(f"<{j}I", lev, at + 4))
    return anims, chars, models, objs


def ext_list(s):
    return ext_lists(s)[0]


TREE_ROWS = 0x1D4           # game_data: per type 4 x {model link, owner} (38 types)


def tree_nodes(lev, root):
    """Every node of a model (tree): +0x04 sibling, +0x0C child (links), as the game's
    add_lffcd_file_MY_TREE walks it."""
    out, stack = [], [root]
    while stack:
        n = stack.pop()
        while n is not None:
            out.append(n)
            c = struct.unpack_from("<I", lev, n + 0x0C)[0]
            if c:
                stack.append(c - 1)
            nx = struct.unpack_from("<I", lev, n + 4)[0]
            n = nx - 1 if nx else None
    return out


def add_models(s, type_no, count):
    """Add `count` model instances for character type `type_no` (its 4 in game_data are the
    game's own limit of how many of that type act at once). Each is a copy of the type's second
    instance: a block of nodes (body parts) whose own links (+0x00 parent, +0x04 sibling, +0x08,
    +0x0C child, +0x3C extra data) point inside the block and move with it, while the meshes
    (+0x38) are shared by all instances and stay. Returns the number added."""
    gd, lev = s["gd"], s["lev"]
    roots = [struct.unpack_from("<I", gd, TREE_ROWS + 32 * type_no + 8 * i)[0] for i in range(4)]
    assert roots[1] and roots[2], f"type {type_no} has fewer than 3 model instances"
    a = min(tree_nodes(lev, roots[1] - 1))
    b = min(tree_nodes(lev, roots[2] - 1))
    assert a < b, "the instances are not in order"
    nodes = tree_nodes(lev, roots[1] - 1)
    assert all(a <= n < b for n in nodes)
    block = bytes(lev[a:b])
    anims, chars, models = ext_lists(s)
    for _ in range(count):
        lev.extend(bytes((-len(lev)) % 16))
        at = len(lev)
        lev.extend(block)
        d = at - a
        for n in nodes:
            for w in (0x00, 0x04, 0x08, 0x0C, 0x3C):
                v = struct.unpack_from("<I", lev, n + d + w)[0]
                if not v:
                    continue
                assert a <= v - 1 < b, f"node link +{w:#x} leaves the instance"
                struct.pack_into("<I", lev, n + d + w, v + d)
        models.append((type_no, roots[1] + d))
    write_ext(s, anims, chars, models)
    return count


def anim_table(s):
    gd, lev = s["gd"], s["lev"]
    out = {}
    for k in range(ANM_SLOTS):
        link = struct.unpack_from("<I", gd, ANM_DIR + 4 * k)[0]
        if link and k != EXT_SLOT:
            out[bytes(lev[link - 1:link + 7])] = link - 1
    for link in ext_list(s):
        if link:
            out[bytes(lev[link - 1:link + 7])] = link - 1
    return out


def write_ext(s, links, chars=None, models=None, objs=None):
    """Write the extension record (a new copy; the old one stays as unused data). chars=None /
    models=None / objs=None keep the record's creature / model / object lists. Sections, each
    present when a later one is: animations, creatures, models, objects."""
    gd, lev = s["gd"], s["lev"]
    old = ext_all(s)
    if chars is None:
        chars = old[1]
    if models is None:
        models = old[2]
    if objs is None:
        objs = old[3]
    if not links and not chars and not models and not objs:
        struct.pack_into("<I", gd, ANM_DIR + 4 * EXT_SLOT, 0)
        return
    size = 0x2C + 4 * len(links) + (4 + 4 * len(chars) if chars or models or objs else 0) + \
        (4 + 8 * len(models) if models or objs else 0) + (4 + 4 * len(objs) if objs else 0)
    assert size <= 0xFFFF
    h = bytearray(size)
    h[0:8] = EXT_NAME
    struct.pack_into("<H", h, 0x0C, size)
    struct.pack_into(f"<II{len(links)}I", h, 0x24, len(links), 0, *links)
    if chars or models or objs:
        struct.pack_into(f"<I{len(chars)}I", h, 0x2C + 4 * len(links), len(chars), *chars)
    if models or objs:
        at = 0x30 + 4 * len(links) + 4 * len(chars)
        flat = [x for pair in models for x in pair]
        struct.pack_into(f"<I{len(flat)}I", h, at, len(models), *flat)
    if objs:
        at = 0x30 + 4 * len(links) + 4 * len(chars) + 4 + 8 * len(models)
        struct.pack_into(f"<I{len(objs)}I", h, at, len(objs), *objs)
    at = put_record(lev, bytes(h))
    struct.pack_into("<I", gd, ANM_DIR + 4 * EXT_SLOT, at + 1)


def add_anims(s, recs, slots=True):
    """Add animation records (from take_anim): into free directory slots while there are any
    (unless slots=False), the rest into the extension list. Returns (in slots, in extension)."""
    gd, lev = s["gd"], s["lev"]
    ext = ext_list(s)
    a = b = 0
    for rec in recs:
        at = put_record(lev, rec, anim_links(rec, 0))
        free = [k for k in range(ANM_SLOTS) if k != EXT_SLOT and
                not struct.unpack_from("<I", gd, ANM_DIR + 4 * k)[0]] if slots else []
        if free:
            struct.pack_into("<I", gd, ANM_DIR + 4 * free[0], at + 1)
            a += 1
        else:
            ext.append(at + 1)
            b += 1
    write_ext(s, ext)
    return a, b


CHAR_TABLE = 0x130          # game_data: 40 creature links, then the hero (slot 40)
PERSO = 0x3A0


def add_creatures(s, recs):
    """Add character records (bytes, links already file-relative as in the level): into free
    creature slots 0-39 first, the rest into the extension list. Returns (in slots, in extension)."""
    gd, lev = s["gd"], s["lev"]
    anims, chars, _ = ext_lists(s)
    a = b = 0
    for rec in recs:
        at = put_record(lev, rec)
        free = [k for k in range(40) if not struct.unpack_from("<I", gd, CHAR_TABLE + 4 * k)[0]]
        if free:
            struct.pack_into("<I", gd, CHAR_TABLE + 4 * free[0], at + 1)
            a += 1
        else:
            chars.append(at + 1)
            b += 1
    write_ext(s, anims, chars)
    return a, b


OBJ_TABLE = 0x814           # game_data: 320 level objects, then 43 effect templates
OBJ_SIZE = 0x5C


def add_objects(s, recs, ext_only=False):
    """Add level objects (0x5C-byte OBJ records with file-relative links): free slots of the
    table's 320 first, then the extension record's object list (slots 320 and up with
    [limits] objects). Returns (in free slots, in the extension)."""
    gd, lev = s["gd"], s["lev"]
    anims, chars, models, objs = ext_all(s)
    a = b = 0
    for rec in recs:
        assert len(rec) == OBJ_SIZE
        lev.extend(bytes((-len(lev)) % 4))
        link = len(lev) + 1
        lev.extend(rec)
        free = [] if ext_only else [i for i in range(320) if not struct.unpack_from("<I", gd, OBJ_TABLE + 4 * i)[0]]
        if free:
            struct.pack_into("<I", gd, OBJ_TABLE + 4 * free[0], link)
            a += 1
        else:
            objs.append(link)
            b += 1
    write_ext(s, anims, chars, models, objs)
    return a, b


def _inside(pt, poly):
    x, z = pt
    c = False
    for (x1, z1), (x2, z2) in zip(poly, poly[1:] + poly[:1]):
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
            c = not c
    return c


def test_objects(game, map_no, n, donor_slot=None, near=False):
    """Test level: n copies of one pick-up (an object with no behaviour sub-record and no word-2
    link, flags bit 0x10) on rings around the hero's start, each in the sector under its point
    and at the donor's height above that sector's floor. The copies share the donor's model tree
    (static objects may: slots 12 and 13 of MAP0 do); each gets its own ID (+0x58, 1000 + k) and
    grid cell. Nothing else of the level changes. near=True: all of them in the extension list
    (slots 320 and up), six to a ring of 80 units around the start, for a pick-up test."""
    sys.path.insert(0, os.path.join(HERE, "..", "formats"))
    import lev_map
    s = load_set(game, map_no, 1)
    gd, lev = s["gd"], s["lev"]
    secs = {r["i"]: r for r in lev_map.read_sectors(bytes(lev)) if "floor" in r}
    u = lambda o, w: struct.unpack_from("<I", lev, o + 4 * w)[0]          # noqa: E731
    links = struct.unpack_from("<320I", gd, OBJ_TABLE)
    if donor_slot is None:
        donor_slot = next(i for i, l in enumerate(links) if l and not u(l - 1, 0) and u(l - 1, 1)
                          and not u(l - 1, 2) and u(l - 1, 11) & 0x10
                          and struct.unpack_from("<h", lev, l - 1 + 0x38)[0] == 1)
    d = links[donor_slot] - 1
    dx, dy, dz = struct.unpack_from("<3h", lev, d + 0x18)
    dsec = struct.unpack_from("<h", lev, d + 0x3A)[0]
    assert dsec in secs and _inside((dx, dz), secs[dsec]["outline"]), "the donor is not in its listed sector"
    above = -dy - secs[dsec]["floor"]
    hero = struct.unpack_from("<I", gd, 0)[0] - 1
    hx, hz = (struct.unpack_from("<i", lev, hero + o)[0] // 256 for o in (0x27C, 0x284))
    recs, k, ring = [], 0, 1
    while len(recs) < n and ring < 40:
        r_ = 80 * ring if near else 160 * ring
        for j in range(6 if near else 6 * ring):
            if len(recs) >= n:
                break
            a = 2 * math.pi * j / (6 * ring)
            x, z = int(hx + r_ * math.cos(a)), int(hz + r_ * math.sin(a))
            here = [i for i, sc in secs.items() if _inside((x, z), sc["outline"])]
            if len(here) != 1:
                continue
            rec = bytearray(lev[d:d + OBJ_SIZE])
            struct.pack_into("<3h", rec, 0x18, x, -(secs[here[0]]["floor"] + above), z)
            struct.pack_into("<2h", rec, 0x34, x // 512, z // 512)
            struct.pack_into("<6h", rec, 0x38, 1, here[0], 0, 0, 0, 0)
            struct.pack_into("<H", rec, 0x58, 1000 + k)
            recs.append(bytes(rec))
            k += 1
        ring += 1
    a, b = add_objects(s, recs, ext_only=near)
    save_set(s)
    return (f"MAP{map_no} set 1: {len(recs)} copies of object {donor_slot} (flags {u(d, 11):#x}) around the "
            f"hero's start ({hx}, {hz}): {a} in free slots, {b} in the extension")


def test_crowd(game, map_no, n, models=0):
    """N copies of one ordinary creature of MAP's set 1 (the first non-boss, non-hero kind) on
    rings around it, each kept as the creature is (its wake rules, height and sector): they wake
    with it and, like every creature, act only while they hold one of their type's 4 model slots
    (GT_People_Ask_Tree; docs/engine/limits.md section 5)."""
    import math
    s = load_set(game, map_no, 1)
    gd, lev = s["gd"], s["lev"]
    donor = None
    for k in range(40):
        link = struct.unpack_from("<I", gd, CHAR_TABLE + 4 * k)[0]
        if link and lev[link - 1 + 0x388] not in (0, 1, 5, 6, 7, 13, 22, 28, 37):
            donor = link - 1
            break
    assert donor is not None, "no ordinary creature in this level"
    dx, dz = (struct.unpack_from("<i", lev, donor + o)[0] for o in (0x27C, 0x284))
    recs = []
    for i in range(n):
        ring, k = divmod(i, 12)
        r = (150 + 120 * ring) << 8
        ang = 2 * math.pi * (k + 0.5 * ring) / 12
        new = bytearray(lev[donor:donor + PERSO])
        struct.pack_into("<i", new, 0x27C, dx + int(r * math.cos(ang)))
        struct.pack_into("<i", new, 0x284, dz + int(r * math.sin(ang)))
        recs.append(bytes(new))
    a, b = add_creatures(s, recs)
    if models:
        add_models(s, lev[donor + 0x388], models)
    save_set(s)
    used = sum(1 for k in range(40) if struct.unpack_from("<I", gd, CHAR_TABLE + 4 * k)[0])
    return (f"MAP{map_no} set 1: {n} copies of kind {lev[donor + 0x388]} around ({dx >> 8}, {dz >> 8}): "
            f"{a} in free slots, {b} in the extension; {used} + {len(ext_lists(s)[1])} creatures; "
            f"{len(ext_lists(s)[2])} more models")


def test_hero_anims(game, map_no):
    """Move every P00 (Ignatius) animation of set 1 from the directory into the extension list."""
    s = load_set(game, map_no, 1)
    gd, lev = s["gd"], s["lev"]
    ext = ext_list(s)
    moved = 0
    for k in range(ANM_SLOTS):
        link = struct.unpack_from("<I", gd, ANM_DIR + 4 * k)[0]
        if k != EXT_SLOT and link and bytes(lev[link - 1:link + 2]) == b"P00":
            ext.append(link)                      # the record stays where it is
            struct.pack_into("<I", gd, ANM_DIR + 4 * k, 0)
            moved += 1
    write_ext(s, ext)
    save_set(s)
    return moved


def page_names(s):
    """The .001 name table: [(index, name, b)], b - 1 = the video-memory page it is loaded to."""
    out = []
    for i in range(32):
        e = s["f001"][0x28 + 16 * i:0x28 + 16 * i + 16]
        name = e[:12].split(b"\0")[0].decode("latin1")
        if name:
            out.append((i, name, struct.unpack_from("<H", e, 14)[0]))
    return out


# Page slots (b) a level may use on the PC. The game's own levels use 7-16 and 22-31; 1-5 and
# 17-21 were the PS1's screen and 32 is free: the PC draws to Direct3D, not into this memory.
# CONFIRMED by moving Chelsea's pages there (runs "page 1", "page 2": 1, 2, 3, 17 seen right;
# 4, 5, 18-21 and 32 are HYPOTHESIS until a page there is seen). Slot 6 holds the palettes.
PC_SLOTS = list(range(1, 6)) + list(range(7, 17)) + list(range(17, 22)) + list(range(22, 33))


def free_page_slots(s):
    used = {b for _, _, b in page_names(s)}
    return [b for b in PC_SLOTS if b not in used]


def move_page(s, name, new_b):
    """Load the page `name` to slot new_b and point every character face on it there (TPAGE bits
    0-3 x, bit 4 y). Returns the number of faces changed."""
    import lev_data
    ent = [e for e in page_names(s) if e[1] == name]
    assert ent, f"no page {name}"
    i, _, old_b = ent[0]
    f001 = bytearray(s["f001"])
    struct.pack_into("<H", f001, 0x28 + 16 * i + 14, new_b)
    s["f001"] = bytes(f001)
    lv = lev_data.Level(bytes(s["gd"]), bytes(s["lev"]))
    lv.walk()
    old_p, new_p = old_b - 1, new_b - 1
    n = 0
    for kind, a, r, code, clut, tpage, uv, corners, nv in lv.faces():
        if (tpage & 0xF) | ((tpage >> 4) & 1) << 4 == old_p:
            tpage = (tpage & ~0x1F) | (new_p & 0xF) | ((new_p >> 4) & 1) << 4
            struct.pack_into("<H", s["lev"], r + 10, tpage)
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--game", default=GAME)
    ap.add_argument("--test-hero-anims", type=int, metavar="MAP")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--test-crowd", nargs=2, type=int, metavar=("MAP", "N"))
    ap.add_argument("--test-objects", nargs=2, type=int, metavar=("MAP", "N"),
                    help="N copies of a pick-up around the hero's start (objects past 320)")
    ap.add_argument("--near", action="store_true",
                    help="with --test-objects: all past slot 320, six to a ring of 80 units")
    ap.add_argument("--models", type=int, default=0, metavar="K",
                    help="with --test-crowd: K more model instances of the crowd's type")
    ap.add_argument("--test-move-page", nargs=3, metavar=("MAP", "PAGE", "SLOT"),
                    help="load a page of MAP's set 1 to another slot (b) and point its faces there")
    a = ap.parse_args()
    if a.restore:
        print(f"{restore(a.game)} files put back")
    if a.test_move_page:
        m, name, slot = int(a.test_move_page[0]), a.test_move_page[1], int(a.test_move_page[2])
        s = load_set(a.game, m, 1)
        print(page_names(s))
        n = move_page(s, name, slot)
        save_set(s)
        print(f"MAP{m} set 1: {name} moved to slot {slot}, {n} faces changed")
    if a.test_objects:
        print(test_objects(a.game, *a.test_objects, near=a.near))
    if a.test_crowd:
        print(test_crowd(a.game, *a.test_crowd, models=a.models))
    if a.test_hero_anims is not None:
        n = test_hero_anims(a.game, a.test_hero_anims)
        print(f"MAP{a.test_hero_anims} set 1: {n} hero animations moved into the extension list")


if __name__ == "__main__":
    main()
