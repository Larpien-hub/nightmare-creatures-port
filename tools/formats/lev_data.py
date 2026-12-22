#!/usr/bin/env python3
"""
lev_data.py - walk a level's data the way the game's loader does, and list its meshes.

A level is (see docs/formats/level-data.md):
  .003  game_data, 25,668 bytes: the level's directory - tables of links into .004
  .004  the level data (PC: RS-packed, see rs_unpack.py): structures that point to each
        other with "offset + 1" links (0 = nothing), fixed up at load time by
        set_lffcd_file(): pointer = start of .004 + value - 1.

Structures followed (from the loader functions add_lffcd_file_* in NC.EXE):
  OBJ      word 0 = sub-record S, word 1 = MY_TREE, word 2 = data, word 11 = flags
           S: word 0/1 = OBJ, word 2/3 = MY_TREE, word 4 = table of 48 MY_TREE, word 5 = ANM
  MY_TREE  word 0 = data, word 1 = first child, word 2 = data, word 3 = next sibling,
           word 14 = MY_ATM (the mesh), word 15 = data   (both links are walked, so the
           order does not matter here; see docs/formats/animation.md for the proof)
  Perso    words 0x13..0x42 = 48 MY_TREE, words 0x99..0x9D = MY_TREE, word 0x10 = ANM
  MY_ATM   (the mesh) byte 0 = flat triangles, byte 1 = textured triangles,
           byte 2 = flat quads, byte 3 = textured quads, byte 4 = vertices; links at
           +0x08 (vertices, 8 bytes: x, y, z, pad), +0x14 (flat triangles, 12 bytes),
           +0x18 (textured triangles, 24 bytes), +0x1C (flat quads, 16 bytes),
           +0x20 (textured quads, 28 bytes); +0x0C, +0x10 not decoded yet
           (drawing code: AddPolyFL3/TL3/FL4/TL4_Little, rotAllVertexPerso)
Directory tables inside .003 (byte offsets; from load_ffcd_file):
  0x0000 hero Perso; 0x0064-0x0094 MY_ATM (3 per row); 0x0130-0x01D4 Perso;
  0x01D4-0x0694 MY_TREE (first word of each 8-byte pair); 0x0814-0x0DC0 OBJ.

Textured face records (PS1 primitive fields copied as is):
  triangle (24 B): +3 code, +4 u0 v0 CLUT, +8 u1 v1 TPAGE, +12 u2 v2,
                   vertices: corner0 = +16, corner1 = +18, corner2 = +14,
                   +20 palette number (see below)
  quad     (28 B): +3 code, +4 u0 v0 CLUT, +8 u1 v1 TPAGE, +12 u2 v2, +16 u3 v3,
                   vertices: corner0 = +14, corner1 = +18, corner2 = +22, corner3 = +20,
                   +24 palette number
  (Until 2026-12-01 this tool read the quad's u3 v3 two bytes early, at +14 = corner 0's
  vertex number: that bug was the "12 % wrapped texture coordinates". AddPolyTL4_Little
  copies +16 into the primitive's u3 v3, CONFIRMED.)
  Palette number: set_clut_from_id and GT_BuildTreePersoClut rewrite a mesh's CLUT fields at
  run time as CLUT = table[palette number], with a table chosen per character.
Flat (untextured) face records (PS1 POLY_F3 / POLY_F4 fields):
  triangle (12 B): +0 r g b, +3 code (0x20), vertices corner0..2 = +4, +6, +8,
                   +10 colour number (used instead of r g b when the caller passes a table)
  quad     (16 B): +0 r g b, +3 code (0x28), vertices corner0..3 = +4, +6, +10, +8,
                   +12 colour number
TPAGE (PS1): bits 0-3 page x (x 64 halfwords), bit 4 page y (x 256), bits 5-6 blend mode,
             bits 7-8 colour depth (0 = 4-bit). CLUT (PS1): x = (id & 63) * 16, y = id >> 6.

Regional layouts (CONFIRMED on all 59 sets of each version; docs/formats/level-data.md):
  PC, PS1 Europe and Germany: as above (PC .004 RS-packed, PS1 raw).
  PS1 USA: the same .004 records, but an older, 120 bytes shorter .003 (25,548 bytes): it lacks
    the 80-byte work area at 0x10 (GT_Add/GetPerso_SectorStack: 20 x 0x0201, 20 x 0), the word
    at 0x12C and 36 bytes of run-time state at the end. usa_directory_to_standard() inserts
    them, so every table offset above holds for the USA too.
  PS1 Japan: .004 RS-packed (like the PC) and every face record 4 bytes shorter, with vertex
    numbers as single bytes:
      textured triangle (20 B): +4..+13 as above, +14 palette number, corners 0..2 = +16 +17 +18
      textured quad     (24 B): +4..+13 as above, corner0 +14, corner1 +15, +16 u3 v3,
                                corner3 +18, corner2 +19, +20 palette number
      flat triangle     (8 B):  +0 r g b code, corners 0..2 = +4 +5 +6, +7 colour number
      flat quad         (12 B): +0 r g b code, corners +4 (0) +5 (1) +7 (2) +6 (3), +8 colour number
    Meshes whose numbers do not fit a byte (46 meshes, all without own vertices) carry flag 0x40
    in byte 5 and append the high bytes (4 more bytes per record, same order as the low bytes).

Usage:
  python -I tools/formats/lev_data.py GAME_DATA.003 LEVEL.004 [--packed] [--compact] [--json OUT]
  (the .003 may be in the USA layout: it is converted automatically)
"""
import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rs_unpack import rs_unpack  # noqa: E402


GD_SIZE, USA_GD_SIZE = 25668, 25548


def usa_directory_to_standard(gd):
    """PS1 USA .003 (older layout, 25,548 bytes) -> the European / PC layout (25,668 bytes)."""
    if len(gd) != USA_GD_SIZE:
        return gd
    work_area = bytes([1, 2]) * 20 + bytes(40)          # European 0x10-0x5F (initial values)
    return gd[:0x10] + work_area + gd[0x10:0xDC] + bytes(4) + gd[0xDC:] + bytes(36)


# Which versions store what (see the docstring): RS-packed .004, compact face records
VERSION_RULES = {"win_iso": (True, False), "ps1_eur": (False, False), "ps1_ger": (False, False),
                 "ps1_usa": (False, False), "ps1_jpn": (True, True)}
SET_EXT = {1: ("003", "004"), 2: ("007", "008"), 3: ("011", "012")}

# The program's own names for the character types (Perso byte 0x388): NC.EXE's table `tmdname`
# (0x4B6120, 39 pointers; the energy bar shows them). The PS1 programs carry the same list; the
# N64 reworks its end (n64_models.py). Read from the user's copy, not stored here.
PC_EXE, TMDNAME, TYPE_COUNT = "work/win_iso/disc/fs/DATA/NC.EXE", 0x4B6120, 39
_type_names = None


def type_names():
    """The PC program's character-type names (types 23-27 are empty strings, 36 and 37 have none;
    docs/UNUSED_CONTENT.md L5), or [] when the pristine NC.EXE is not extracted."""
    global _type_names
    if _type_names is None:
        _type_names = []
        try:
            import pefile
            pe = pefile.PE(PC_EXE, fast_load=True)
        except Exception:                      # noqa: BLE001 - no program, no names
            return _type_names
        base, size = pe.OPTIONAL_HEADER.ImageBase, pe.OPTIONAL_HEADER.SizeOfImage
        for p in struct.unpack(f"<{TYPE_COUNT}I", pe.get_data(TMDNAME - base, 4 * TYPE_COUNT)):
            raw = pe.get_data(p - base, 32) if base <= p < base + size else b""
            _type_names.append(raw.split(b"\0")[0].decode("latin-1"))
    return _type_names


def played_type(anim_name, t, names=None):
    """', plays as Insect (type 14)' when the default animation's name ("P14ARR01": "P" + type)
    names another type than the character's own (the "Play Monster" sets), else ''."""
    import re
    m = re.match(rb"P(\d\d)[A-Z0-9_]", anim_name or b"")
    return f", plays as {type_label(int(m.group(1)), names)}" if m and int(m.group(1)) != t else ""


def type_label(t, names=None):
    """'Zombie (type 4)'; just 'type 23' where the program gives no name."""
    names = type_names() if names is None else names
    name = names[t] if 0 <= t < len(names) else ""
    return f"{name} (type {t})" if name else f"type {t}"


class Level:
    def __init__(self, gd, data, compact=False):
        self.gd, self.d = usa_directory_to_standard(gd), data
        self.compact = compact
        self.seen = collections.defaultdict(set)
        self.atms = {}
        self.problems = []

    def record_sizes(self, atm):
        """Sizes of a mesh's (flat triangle, textured triangle, flat quad, textured quad) records."""
        if not self.compact:
            return 12, 24, 16, 28
        extra = 4 if self.d[atm + 5] & 0x40 else 0        # high bytes appended
        return 8 + extra, 20 + extra, 12 + extra, 24 + extra

    def _vertex(self, rec, low, high_base, wide):
        """Compact layout: a vertex number from its low byte (+ high byte in wide meshes)."""
        return self.d[rec + low] | (self.d[rec + high_base] << 8 if wide else 0)

    def u32(self, off):
        return struct.unpack_from("<I", self.d, off)[0]

    def link(self, value):
        """Stored link -> offset in .004, or None."""
        if value == 0:
            return None
        off = value - 1
        if not 0 <= off < len(self.d) - 4:
            self.problems.append(f"link 0x{value:X} outside the file")
            return None
        return off

    def word(self, off, i):
        return self.u32(off + 4 * i)

    # --- walkers mirroring add_lffcd_file_* --------------------------------------
    def atm(self, value):
        off = self.link(value)
        if off is None or off in self.atms:
            return
        self.atms[off] = None

    def tree(self, value):
        stack = [self.link(value)]
        while stack:
            node = stack.pop()
            while node is not None and node not in self.seen["tree"]:
                self.seen["tree"].add(node)
                if self.word(node, 14):
                    self.atm(self.word(node, 14))
                child = self.link(self.word(node, 3))
                if child is not None:
                    stack.append(child)
                node = self.link(self.word(node, 1))

    def obj(self, value):
        off = self.link(value)
        if off is None or off in self.seen["obj"]:
            return
        self.seen["obj"].add(off)
        if self.word(off, 1):
            self.tree(self.word(off, 1))
        sub = self.link(self.word(off, 0))
        if sub is not None:
            table = self.link(self.word(sub, 4))
            if table is not None:
                for i in range(48):
                    if self.word(table, i):
                        self.tree(self.word(table, i))
            for i in (0, 1):
                if self.word(sub, i):
                    self.obj(self.word(sub, i))
            for i in (2, 3):
                if self.word(sub, i):
                    self.tree(self.word(sub, i))

    def perso(self, value):
        off = self.link(value)
        if off is None or off in self.seen["perso"]:
            return
        self.seen["perso"].add(off)
        for i in list(range(0x13, 0x43)) + list(range(0x99, 0x9E)):
            if self.word(off, i):
                self.tree(self.word(off, i))

    def walk(self):
        g = lambda o: struct.unpack_from("<I", self.gd, o)[0]      # noqa: E731
        if g(0):
            self.perso(g(0))
        for o in range(0x64, 0x94, 4):
            if g(o):
                self.atm(g(o))
        for o in range(0x130, 0x1D4, 4):
            if g(o):
                self.perso(g(o))
        for o in range(0x1D4, 0x694, 8):
            if g(o):
                self.tree(g(o))
        for o in range(0x814, 0xDC0, 4):
            if g(o):
                self.obj(g(o))

    # --- meshes -----------------------------------------------------------------------
    def faces(self):
        """Yield (kind, atm_offset, record_offset, code, clut, tpage, [(u, v)...], [vertex...])."""
        for a in sorted(self.atms):
            n_tri, n_quad, n_vtx = self.d[a + 1], self.d[a + 3], self.d[a + 4]
            tri, quad = self.link(self.u32(a + 0x18)), self.link(self.u32(a + 0x20))
            _, s_tri, _, s_quad = self.record_sizes(a)
            wide = self.compact and self.d[a + 5] & 0x40
            if n_tri and tri is not None:
                for k in range(n_tri):
                    r = tri + s_tri * k
                    u0, v0, clut, u1, v1, tpage, u2, v2 = struct.unpack_from("<BBHBBHBB", self.d, r + 4)
                    if self.compact:
                        corners = [self._vertex(r, 16 + i, 20 + i, wide) for i in range(3)]
                    else:
                        va, vb, vc = struct.unpack_from("<hhh", self.d, r + 14)
                        corners = [vb, vc, va]
                    yield ("tri", a, r, self.d[r + 3], clut, tpage, [(u0, v0), (u1, v1), (u2, v2)], corners, n_vtx)
            if n_quad and quad is not None:
                for k in range(n_quad):
                    r = quad + s_quad * k
                    # +4 u0 v0 CLUT, +8 u1 v1 TPAGE, +12 u2 v2, (+14 = a vertex number), +16 u3 v3
                    u0, v0, clut, u1, v1, tpage, u2, v2, u3, v3 = struct.unpack_from("<BBHBBHBBxxBB", self.d, r + 4)
                    if self.compact:                          # corners 0, 1, 2, 3 at +14, +15, +19, +18
                        # (high bytes of wide meshes: appended at +24.. like the other records;
                        #  no wide mesh has quads, so this part is untested)
                        corners = [self._vertex(r, lo, hi, wide) for lo, hi in ((14, 24), (15, 25), (19, 27), (18, 26))]
                    else:
                        q = struct.unpack_from("<hhhhh", self.d, r + 14)      # +14 +16(uv3) +18 +20 +22
                        corners = [q[0], q[2], q[4], q[3]]
                    yield ("quad", a, r, self.d[r + 3], clut, tpage, [(u0, v0), (u1, v1), (u2, v2), (u3, v3)],
                           corners, n_vtx)

    def palette_number(self, kind, rec):
        """The face's palette number (triangle +20, quad +24; compact: +14, +20): index into a run-time
        CLUT table."""
        if self.compact:
            return struct.unpack_from("<H", self.d, rec + (14 if kind == "tri" else 20))[0]
        return struct.unpack_from("<H", self.d, rec + (20 if kind == "tri" else 24))[0]

    def flats(self):
        """Yield (kind, atm_offset, record_offset, code, (r, g, b), colour_number, [vertex...], n_vertices)
        for the flat-coloured (untextured) faces: kind 'ftri' (12-byte records) or 'fquad' (16 bytes)."""
        for a in sorted(self.atms):
            n_f3, n_f4, n_vtx = self.d[a], self.d[a + 2], self.d[a + 4]
            f3, f4 = self.link(self.u32(a + 0x14)), self.link(self.u32(a + 0x1C))
            s_f3, _, s_f4, _ = self.record_sizes(a)
            wide = self.compact and self.d[a + 5] & 0x40
            if n_f3 and f3 is not None:
                for k in range(n_f3):
                    r = f3 + s_f3 * k
                    if self.compact:
                        va, vb, vc, colour = (self._vertex(r, 4 + i, 8 + i, wide) for i in range(4))
                    else:
                        va, vb, vc, colour = struct.unpack_from("<hhhH", self.d, r + 4)
                    yield ("ftri", a, r, self.d[r + 3], tuple(self.d[r:r + 3]), colour, [va, vb, vc], n_vtx)
            if n_f4 and f4 is not None:
                for k in range(n_f4):
                    r = f4 + s_f4 * k
                    if self.compact:                          # +4 +5 +6 +7 = the four u16 fields below
                        v4, v6, v8, v10 = (self._vertex(r, 4 + i, 12 + i, wide) for i in range(4))
                        colour = struct.unpack_from("<H", self.d, r + 8)[0]
                    else:
                        v4, v6, v8, v10, colour = struct.unpack_from("<hhhhH", self.d, r + 4)
                    yield ("fquad", a, r, self.d[r + 3], tuple(self.d[r:r + 3]), colour, [v4, v6, v10, v8], n_vtx)


def load(gd_path, lev_path, packed, compact=False):
    gd = open(gd_path, "rb").read()
    raw = open(lev_path, "rb").read()
    data = rs_unpack(raw)[0] if packed else raw
    lv = Level(gd, data, compact)
    lv.walk()
    return lv


def set_files(version, level, set_no):
    """(.003 path, .004 path) of a level set of a version, or None."""
    import glob
    import lev_tex
    src = lev_tex.SOURCES[version]
    found = [glob.glob(f"{src}/MAP*/{level}.{e}") for e in SET_EXT[set_no]]
    return (found[0][0], found[1][0]) if all(found) else None


def load_set(version, level, set_no):
    """Load a level set of any version with that version's rules (packing, face layout, directory)."""
    files = set_files(version, level, set_no)
    if files is None:
        return None
    packed, compact = VERSION_RULES[version]
    return load(files[0], files[1], packed, compact)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game_data")
    ap.add_argument("level")
    ap.add_argument("--packed", action="store_true", help="the .004 is RS-packed (PC, PS1 Japan)")
    ap.add_argument("--compact", action="store_true", help="compact face records (PS1 Japan)")
    ap.add_argument("--json")
    a = ap.parse_args()
    lv = load(a.game_data, a.level, a.packed, a.compact)
    faces = list(lv.faces())
    bad_vtx = sum(1 for f in faces if any(not 0 <= v < max(f[8], 1) for v in f[7]))
    cluts = collections.Counter(f[4] for f in faces)
    tpages = collections.Counter(f[5] & 0x1FF for f in faces)
    print(f"reached: {len(lv.seen['obj'])} OBJ, {len(lv.seen['perso'])} Perso, {len(lv.seen['tree'])} tree nodes, "
          f"{len(lv.atms)} meshes; textured faces {len(faces)} "
          f"({sum(f[0] == 'tri' for f in faces)} tri, {sum(f[0] == 'quad' for f in faces)} quad); "
          f"faces with a vertex number outside the mesh: {bad_vtx}; link problems: {len(lv.problems)}")
    flats = list(lv.flats())
    wrapped = sum(1 for f in faces if max(p[0] for p in f[6]) - min(p[0] for p in f[6]) > 200
                  or max(p[1] for p in f[6]) - min(p[1] for p in f[6]) > 200)
    print(f"flat faces {len(flats)} ({sum(f[0] == 'ftri' for f in flats)} tri, {sum(f[0] == 'fquad' for f in flats)} quad), "
          f"codes {sorted(set(f[3] for f in flats))}; with a vertex number outside the mesh: "
          f"{sum(1 for f in flats if any(not 0 <= v < max(f[7], 1) for v in f[6]))}; "
          f"textured faces whose coordinates span > 200 texels: {wrapped}")
    xs = collections.Counter((c & 63) * 16 for c in cluts)
    ys = [c >> 6 for c in cluts]
    print(f"palette IDs used: {len(cluts)} distinct; x positions {sorted(xs)}; y range {min(ys) if ys else '-'}..{max(ys) if ys else '-'}")
    print("texture pages used (slot, depth): " + ", ".join(f"{t & 31}/{(t >> 7) & 3}" for t in sorted(tpages)))
    if a.json:
        json.dump({"faces": [{"kind": f[0], "clut": f[4], "tpage": f[5], "uv": f[6], "code": f[3]} for f in faces]},
                  open(a.json, "w"))


if __name__ == "__main__":
    main()
