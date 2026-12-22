#!/usr/bin/env python3
"""
partner.py - put the other hero into a level as the player's partner (Nadia beside Ignatius in
set 1, Ignatius beside Nadia in set 2), for the port's AI companion (patch `companion`,
docs/engine/coop.md; this tool: docs/PARTNER.md).

Each level comes in sets, one per playable hero (.001-.004 Ignatius, .005-.008 Nadia), and a set
holds only its own hero. This tool grafts the other hero in:

1. The donor set's whole level data (.004, unpacked) is appended to the target's. Only the links
   the game's loader would fix from the donor hero's record are rebased (they are file offsets
   + 1; the walk mirrors add_lffcd_file_Perso / _MY_TREE / _MY_ATM / _OBJ / _ANM in NC.EXE), so
   the rest of the copy is dead weight the game never reads (about 0.8 MB of the port's 64 MB
   memory pool: patch `limits` must be on).
2. A creature of the target (a zombie where there is one) is cloned into a free character slot
   and given the donor hero's body: record bytes 0-0x17F (skeleton, trees, move table, objects),
   the reference nodes +0x264-0x277, the body measures +0x364-0x377 and the type (+0x388). It keeps
   the creature's own fields from 0x180 on, so the engine's creature logic drives it: hero and
   creature move tables share their meanings (0 idle, 5 walk, 32-35 attacks, 36-37 hit...).
   It is awake from the start and placed beside the hero.
3. The type's rows: its node trees (game data +0x1D4), damage (+0x5958) and life (+0x6110).
4. Its animations (`P00` / `P01`, 58 / 61) by name: free slots of the 192-slot directory, the
   rest in the extension list of patch `limits` (tools/level/extend.py).
5. Its texture page goes to a free page slot (extend.PC_SLOTS), its palettes are appended to the
   .001 and its faces are pointed at both.

Not carried over (HYPOTHESIS: to do): the donor's sounds (.002 is per set, so the partner's
animation sounds play the target set's samples of the same numbers).

Files are changed in place in the game folder (`.orig` kept; `tools/level/extend.py --restore`).

    partner.py MAP [MAP...]        build the partner into these levels (set 1 and set 2)
    partner.py --all               every level with both hero sets
    partner.py --set 1 MAP         only one set
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "level"))
sys.path.insert(0, os.path.join(HERE, "..", "formats"))
import extend as X                       # noqa: E402
import lev_data                          # noqa: E402

PERSO = 0x3A0
TREES, TREE_ROW = 0x1D4, 32
DMG, DMG_REC = 0x5958, 52
LIFE, LIFE_REC = 0x6110, 8
BOSSES = {5, 6, 7, 13, 22, 28, 37}       # kinds with their own logic in seb_doprg, or statues
HERO_SLOT = 40


class Rebase:
    """Walk the donor's records inside the copy (at base B of the target's data), adding B to
    every link the game's loader would fix. Each link field is changed once."""

    def __init__(self, lev, base):
        self.lev, self.B = lev, base
        self.fields = set()
        self.seen = {"tree": set(), "atm": set(), "anm": set(), "obj": set(), "perso": set()}

    def u32(self, o):
        return struct.unpack_from("<I", self.lev, o)[0]

    def fix(self, field):
        """Rebase the link stored at `field`; return the offset it points to (or None)."""
        v = self.u32(field)
        if not v:
            return None
        if field not in self.fields:
            self.fields.add(field)
            v += self.B
            struct.pack_into("<I", self.lev, field, v)
        return v - 1

    def anm(self, field):
        t = self.fix(field)
        if t is None or t in self.seen["anm"]:
            return t
        self.seen["anm"].add(t)
        for o in [0x14, 0x18, 0x1C, 0x20] + [0x24 + 4 * k for k in range(self.lev[t + 9])]:
            self.fix(t + o)
        return t

    def atm(self, field):
        t = self.fix(field)
        if t is None or t in self.seen["atm"]:
            return
        self.seen["atm"].add(t)
        for o in range(8, 0x24, 4):
            self.fix(t + o)

    def tree(self, field):
        t = self.fix(field)
        stack = [t] if t is not None else []
        while stack:
            node = stack.pop()
            while node is not None and node not in self.seen["tree"]:
                self.seen["tree"].add(node)
                for w in (0, 2, 0x0F):
                    self.fix(node + 4 * w)
                if self.u32(node + 4 * 0x0E):
                    self.atm(node + 4 * 0x0E)
                child = self.fix(node + 4 * 3)
                if child is not None:
                    stack.append(child)
                node = self.fix(node + 4 * 1)

    def obj(self, field):
        t = self.fix(field)
        if t is None or t in self.seen["obj"]:
            return
        self.seen["obj"].add(t)
        if self.u32(t + 4):
            self.tree(t + 4)
        self.fix(t + 8)
        sub = self.fix(t)
        if sub is None:
            return
        table = self.fix(sub + 0x10)
        if table is not None:
            for i in range(48):
                if self.u32(table + 4 * i):
                    self.tree(table + 4 * i)
        if self.u32(sub + 0x14):
            self.anm(sub + 0x14)
        for i in (0, 1):
            if self.u32(sub + 4 * i):
                self.obj(sub + 4 * i)
        for i in (2, 3):
            if self.u32(sub + 4 * i):
                self.tree(sub + 4 * i)

    def perso_body(self, p):
        """The links of a character record's body (what add_lffcd_file_Perso fixes, but the
        creature part +0x2B4-0x2C3, which the clone keeps from the target's creature)."""
        if self.u32(p + 0x40):
            self.anm(p + 0x40)
        self.fix(p + 0x48)
        for i in list(range(0x13, 0x43)) + list(range(0x99, 0x9E)):
            if self.u32(p + 4 * i):
                self.tree(p + 4 * i)
        for i in (3, 4, 5):
            if self.u32(p + 4 * i):
                self.obj(p + 4 * i)


def slot_link(gd, slot):
    return struct.unpack_from("<I", gd, 0x130 + 4 * slot)[0]


def pick_donor_creature(gd, lev):
    """A creature to clone (its logic, flags and speeds): a zombie (kind 4) if the level has
    one, else the first ordinary creature."""
    found = []
    for slot in range(40):
        link = slot_link(gd, slot)
        if link:
            kind = lev[link - 1 + 0x388]
            if kind not in BOSSES and kind not in (0, 1):
                found.append((kind != 4, slot, link - 1))
    if not found:
        return None
    return min(found)[1:]


# Where each hero exists as an ordinary character (a creature-style 3D tree and palette tables,
# which the creature drawing needs: a hero's own tree drawn that way fails, "Bad prim in addprim"):
# MAP21 (the title backdrop) set 1, slot 0 = Nadia. (map, set, slot) by the partner's type.
BODIES = {1: (21, 1, 0)}


def build(game, map_no, set_no, hero_body=False):
    """Graft the other hero of MAP map_no into its set set_no. Returns a report line.
    hero_body: take the body from the other set's hero even where BODIES knows another."""
    other = 2 if set_no == 1 else 1
    t = X.load_set(game, map_no, set_no)
    d = X.load_set(game, map_no, other)
    gd, lev, dgd, dlev = t["gd"], t["lev"], d["gd"], d["lev"]
    hero = slot_link(gd, HERO_SLOT) - 1
    dhero = slot_link(dgd, HERO_SLOT) - 1
    kind, dkind = lev[hero + 0x388], dlev[dhero + 0x388]
    assert {kind, dkind} == {0, 1}, f"MAP{map_no}: heroes are types {kind} and {dkind}"
    for slot in range(40):
        link = slot_link(gd, slot)
        if link and lev[link - 1 + 0x388] == dkind:
            return f"MAP{map_no} set {set_no}: already has the partner (slot {slot})"
    for st, h in ((lev, hero), (dlev, dhero)):               # both heroes Ignatius / Nadia (not
        mt = struct.unpack_from("<I", st, h + 0x48)[0] - 1    # MAP23's Crowley, for example)
        if bytes(st[mt:mt + 3]) not in (b"P00", b"P01"):
            return f"MAP{map_no} set {set_no}: a hero is not Ignatius or Nadia ({bytes(st[mt:mt + 3])}), skipped"
    free = [s for s in range(40) if not slot_link(gd, s)]
    if not free:
        return f"MAP{map_no} set {set_no}: no free character slot, skipped"
    pick = pick_donor_creature(gd, lev)
    if pick:
        cslot, creature = pick
        crec = bytes(lev[creature:creature + PERSO])
    else:                                                      # a boss level: Chelsea's zombie, whose
        c = X.load_set(game, 0, 1)                             # fields from 0x180 on hold no links
        cslot, creature = 0, slot_link(c["gd"], 0) - 1         # the clone keeps (+0x2B4-0x2C3 reset)
        crec = bytes(c["lev"][creature:creature + PERSO])
        assert crec[0x388] == 4
    bm, bs, bslot = BODIES[dkind] if dkind in BODIES and not hero_body else (map_no, other, HERO_SLOT)
    b = X.load_set(game, bm, bs)
    bgd, blev = b["gd"], b["lev"]
    body_at = slot_link(bgd, bslot) - 1
    assert blev[body_at + 0x388] == dkind

    # 1. the body's level data, appended; the links of the body rebased
    lev.extend(bytes((-len(lev)) % 16))
    B = len(lev)
    lev.extend(blev)
    rb = Rebase(lev, B)
    rb.perso_body(B + body_at)
    row = bytearray(bgd[TREES + TREE_ROW * dkind:TREES + TREE_ROW * (dkind + 1)])
    for i in range(4):
        v = struct.unpack_from("<I", row, 8 * i)[0]
        if v:
            struct.pack_into("<I", row, 8 * i, v + B)
            lev.extend(struct.pack("<I", v))                   # a scratch field to walk from
            rb.tree(len(lev) - 4)
            rb.fields.discard(len(lev) - 4)
            del lev[-4:]
    gd[TREES + TREE_ROW * dkind:TREES + TREE_ROW * (dkind + 1)] = row
    tables = []                                                # palette tables (normal, alternative)
    for base in (0x77C, 0x6E4):
        v = struct.unpack_from("<I", bgd, base + 4 * dkind)[0]
        if v:
            struct.pack_into("<I", gd, base + 4 * dkind, v + B)
            tables.append(B + v - 1)
    if not tables:                                             # a hero: its faces hold the normal look
        made = make_tables(lev, rb.seen["atm"])
        at = X.put_record(lev, made)
        for base in (0x77C, 0x6E4):                            # the frozen look = the normal one
            struct.pack_into("<I", gd, base + 4 * dkind, at + 1)
        tables.append(at)
    for base, size in ((DMG, DMG_REC), (LIFE, LIFE_REC)):     # the hero's own fighting rows
        gd[base + dkind * size:base + (dkind + 1) * size] = dgd[base + dkind * size:base + (dkind + 1) * size]

    # 2. the hero's move table and animations, from the other set of this level
    dtable = struct.unpack_from("<I", dlev, dhero + 0x48)[0] - 1
    names = [bytes(dlev[dtable + 8 * i:dtable + 8 * i + 8]) for i in range(64)]
    dir2 = {}
    for k in range(X.ANM_SLOTS):
        v = struct.unpack_from("<I", dgd, X.ANM_DIR + 4 * k)[0]
        if v and k != X.EXT_SLOT:
            dir2[bytes(dlev[v - 1:v + 7])] = v - 1
    have = X.anim_table(t)
    want = sorted({n for n in names if n in dir2 and n not in have})
    in_slots, in_ext = X.add_anims(t, [X.take_anim(dlev, dir2[n]) for n in want])
    voice = add_voice(t, d, want)
    table_at = X.put_record(lev, b"".join(names))
    first = X.anim_table(t)[names[0]]

    # 3. the partner: the creature's record with the body
    new = bytearray(crec)
    rb.fix(B + body_at + 0x2B4)                                # its colour list (count at +0x38D)
    body = lev[B + body_at:B + body_at + PERSO]
    new[0:0x180] = body[0:0x180]
    new[0x264:0x278] = body[0x264:0x278]
    new[0x364:0x378] = body[0x364:0x378]
    struct.pack_into("<I", new, 0x48, table_at + 1)
    struct.pack_into("<I", new, 0x40, first + 1)
    new[0x2B4:0x2B8] = body[0x2B4:0x2B8]                      # the body's colour list, used by
    new[0x38D] = body[0x38D]                                   # Init_perso0_prim (count +0x38D)
    struct.pack_into("<3I", new, 0x2B8, 0, 0, 0)               # no wake list or own palette tables
    new[0x388] = dkind
    flags = struct.unpack_from("<I", new, 0x2D0)[0] & ~0x1120     # awake, no wake list
    struct.pack_into("<I", new, 0x2D0, flags)
    hx, hz = (struct.unpack_from("<i", lev, hero + o)[0] for o in (0x27C, 0x284))
    struct.pack_into("<i", new, 0x27C, hx + (200 << 8))
    new[0x280:0x284] = lev[hero + 0x280:hero + 0x284]
    struct.pack_into("<i", new, 0x284, hz)
    new[0x2DC:0x2E0] = lev[hero + 0x2DC:hero + 0x2E0]
    new[0x360:0x362] = lev[hero + 0x360:hero + 0x362]
    at = X.put_record(lev, bytes(new))
    pslot = free[0]
    struct.pack_into("<I", gd, 0x130 + 4 * pslot, at + 1)

    # 4. texture pages and palettes
    note = add_pages(t, b, rb.seen["atm"], tables)
    X.save_set(t)
    return (f"MAP{map_no} set {set_no}: partner (type {dkind}) in slot {pslot}, cloned from slot {cslot} "
            f"(kind {crec[0x388]}{'' if pick else ', from MAP0'}), body from MAP{bm} set {bs}; {len(want)} animations "
            f"({in_slots} in slots, {in_ext} in the extension); {voice}; {note}")


def make_tables(lev, atms):
    """A palette table for a body that has none (a hero's). A hero's faces store their CLUTs but
    no meaningful palette numbers (the hero is drawn without a table), while a character's draw
    rewrites each face's CLUT from table[its palette number] (GT_BuildTreePersoClut). So the
    distinct CLUTs are numbered, each face gets its number (triangle +20, quad +24) and the table
    lists them: the faces keep their look. (MAP21's Nadia, an ordinary character, is the hero
    model with exactly such numbers: same tree, meshes and flags.)"""
    lv = lev_data.Level(bytes(25668), bytes(lev))
    lv.atms = {a: None for a in atms}
    order = []
    for kind, a, r, code, clut, tpage, uv, corners, nv in lv.faces():
        if clut not in order:
            order.append(clut)
        struct.pack_into("<H", lev, r + (20 if kind == "tri" else 24), order.index(clut))
    return struct.pack(f"<{len(order)}H", *order)


SOUND_MAX = 90          # NC.EXE's Sound array (0x8F13C0, 12 bytes each) ends at the role table 0x8F1800


def bank_names(f002):
    n = struct.unpack_from("<I", f002, 0)[0]
    return [f002[0xBC + 48 * i + 0x20:0xBC + 48 * i + 0x30].split(b"\0")[0] for i in range(n)]


def add_voice(t, d, names):
    """Give the copied animations their own sounds. A character's sound events (types 1 and 9:
    play / play by chance, value = 1-based number in the set's bank, sound-banks.md) were written
    for the other set's bank; each is renumbered by the sample's name, and the samples the
    target's bank lacks (on the PC a 48-byte header naming WAV/<name>.WAV) are appended to it."""
    f2t, f2d = bytearray(t["f002"]), d["f002"]
    tn, dn = bank_names(f2t), bank_names(f2d)
    table = X.anim_table(t)
    added = []
    changed = 0
    for name in names:
        a = table[name]
        lev = t["lev"]
        ev = struct.unpack_from("<I", lev, a + 0x1C)[0] - 1
        for i in range(lev[a + 0x0A]):
            ty, tm, val, ex = struct.unpack_from("<hhhh", lev, ev + 8 * i)
            if ty not in (1, 9) or not 1 <= val <= len(dn):
                continue
            s = dn[val - 1]
            if s not in tn:
                assert len(tn) < SOUND_MAX, "the level's sound bank is full (90)"
                tn.append(s)
                added.append(s)
                f2t[0xBC + 48 * (len(tn) - 1):0xBC + 48 * len(tn)] = f2d[0xBC + 48 * (val - 1):0xBC + 48 * val]
            struct.pack_into("<h", lev, ev + 8 * i + 4, tn.index(s) + 1)
            changed += 1
    struct.pack_into("<I", f2t, 0, len(tn))
    f2t = f2t[:0xBC + 48 * len(tn)]
    f2t += bytes((-len(f2t)) % 4096)
    t["f002"] = bytes(f2t)
    t["hdr"][1] = sum(struct.unpack_from(f"<{len(f2t) // 4}I", f2t)) & 0xFFFFFFFF
    t["hdr"][5] = len(f2t)
    return f"{changed} sound events, samples added: {', '.join(x.decode() for x in added) or 'none'}"


def pal_index(clut, x0=320):
    """A CLUT id -> the .001 palette number. The palettes are put 4 per line from x0, the first
    page get_free_clut finds free: page 5 (x 320) in the levels; page 10 (x 640) in MAP21, the
    title, which locks 10 screen pages (game_pref bit 0x20000000, 0x4421F6)."""
    return 4 * (clut >> 6) + ((clut & 63) * 16 - x0) // 16


def clut_id(n, x0=320):
    return ((x0 + 16 * (n % 4)) // 16) | ((n // 4) << 6)


def add_pages(t, b, atms, tables):
    """Point the body's faces and palette tables at the target's .001: pages the target has by
    name keep its slot, the others are added in free slots; the palettes used are appended."""
    f1, f2 = t["f001"], b["f001"]
    h1, h2 = list(struct.unpack_from("<10I", f1)), struct.unpack_from("<10I", f2)
    pic1 = 0 if h1[9] == 0xFFFFFFFF else h1[9]
    pic2 = 0 if h2[9] == 0xFFFFFFFF else h2[9]
    n1, n2 = h1[8], h2[8]
    pal1_at, pal2_at = 0x228 + pic1, 0x228 + pic2
    pages1_at, pages2_at = pal1_at + 32 * n1, pal2_at + 32 * n2
    names1, names2 = X.page_names(t), X.page_names(b)
    by_page2 = {bb - 1: (i, n) for i, (_, n, bb) in enumerate(names2)}
    slot1 = {n: bb for _, n, bb in names1}
    free = X.free_page_slots(t)
    added, page_map, extra, remap = [], {}, [], {}

    def pal(clut):
        p2 = pal_index(clut, x2)
        if p2 not in remap:
            remap[p2] = n1 + len(extra)
            extra.append(f2[pal2_at + 32 * p2:pal2_at + 32 * p2 + 32])
        return clut_id(remap[p2])

    lv = lev_data.Level(bytes(t["gd"]), bytes(t["lev"]))
    lv.atms = {a: None for a in atms}
    ids = [f[4] for f in lv.faces()]
    x2 = min((c & 63) * 16 for c in ids) // 64 * 64             # the donor's palette page
    faces, top = 0, 0
    for kind, a, r, code, clut, tpage, uv, corners, nv in lv.faces():
        top = max(top, lv.palette_number(kind, r))
        p = (tpage & 0xF) | ((tpage >> 4) & 1) << 4
        if p not in page_map:
            i2, name = by_page2[p]
            if name not in slot1:
                assert free, "no free page slot"
                slot1[name] = free.pop(0)
                added.append((i2, name, slot1[name]))
            page_map[p] = slot1[name] - 1
        q = page_map[p]
        struct.pack_into("<H", t["lev"], r + 10, (tpage & ~0x1F) | (q & 0xF) | ((q >> 4) & 1) << 4)
        struct.pack_into("<H", t["lev"], r + 6, pal(clut))
        faces += 1
    for tb in tables:                                          # the palette tables: one CLUT id per number
        for k in range(top + 1):
            c = struct.unpack_from("<H", t["lev"], tb + 2 * k)[0]
            assert c, f"palette table entry {k} is 0"
            struct.pack_into("<H", t["lev"], tb + 2 * k, pal(c))
    names = bytearray(f1[0x28:0x228])
    pages = []
    for k, (i2, name, bb) in enumerate(added):
        at = len(names1) + k
        assert at < 32
        e = bytearray(f2[0x28 + 16 * names2[i2][0]:0x28 + 16 * names2[i2][0] + 16])
        struct.pack_into("<H", e, 14, bb)
        names[16 * at:16 * at + 16] = e
        pages.append(f2[pages2_at + 0x8000 * i2:pages2_at + 0x8000 * (i2 + 1)])
    old_pages = f1[pages1_at:pages1_at + 0x8000 * len(names1)]
    body = f1[0x228:pages1_at] + b"".join(extra) + old_pages + b"".join(pages)
    body += bytes((-(0x228 + len(body))) % 2048)
    h1[8] = n1 + len(extra)
    h1[4] = 0x228 + len(body)
    h1[0] = sum(struct.unpack_from(f"<{len(body) // 4}I", body)) & 0xFFFFFFFF
    t["f001"] = struct.pack("<10I", *h1) + bytes(names) + body
    for i in (0, 4, 8):                                      # save_set writes its own header copy
        t["hdr"][i] = h1[i]
    return (f"{faces} faces, pages {', '.join(f'{n} in slot {bb}' for _, n, bb in added) or 'none added'}, "
            f"{len(extra)} palettes added")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("maps", nargs="*", type=int)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--set", type=int, choices=(1, 2))
    ap.add_argument("--hero-body", action="store_true", help="the body from the other set's hero (test)")
    ap.add_argument("--game", default=X.GAME)
    a = ap.parse_args()
    maps = a.maps
    if a.all:
        maps = [m for m in range(24) if all(os.path.exists(p) for s in (1, 2) for p in X.set_paths(a.game, m, s))]
    for m in maps:
        for s in ([a.set] if a.set else [1, 2]):
            print(build(a.game, m, s, a.hero_body), flush=True)


if __name__ == "__main__":
    main()
