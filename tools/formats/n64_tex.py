#!/usr/bin/env python3
"""
n64_tex.py - the N64 textures: 64 x 64 tiles in page files the levels share, one global palette file.

The PS1 and PC give every level its own archive of 256 x 256 texture pages with 16-colour palettes
(lev_tex.py). The N64's texture memory holds only 4 KB, so its textures were re-made: every page
is a set of 64 x 64 tiles, stored once for the whole cartridge, and the palettes are one global
list. (CONFIRMED: read from the program and checked on every level; RAM addresses below.)

1. Each level's TEXTURE-NAME FILE (the first file of its range, n64_rom.levels()["textures"]):
   up to 32 records of 20 bytes (big-endian):
     +0   name, 12 bytes ("T_01_01.TEX")
     +12  u16 0
     +14  u8  page slot, as on the PS1 (MAP0: 6-15 level pages, 16 the hero, 22-25 items, 26-30 creatures)
     +15  u8  0
     +16  u16 kind: 0 = item pages (INGAME0x), 1 = level pages, 0x100 = character pages
     +18  u16 the page file's number as the program counts (1-based: our file number + 1)
2. PAGE FILES: 32,768 bytes = 16 tiles (186 files) or 8,192 bytes = 4 tiles (23 files); 209 files,
   each named by one name, shared by every level that names it (MAP0's T_01_03 and T_01_04 are in
   the group stored before level 22, which uses them too). A TILE = 64 x 64 pixels at 4 bits
   (2,048 bytes, high nibble = left pixel): the display list loads a tile at segment 8 + tile
   number x 2,048 (RAM 0x80075DA8). Tile k of a 16-tile page is the PC/PS1 page's 64 x 64
   square at column k mod 4, row k / 4, colour number for colour number (2,879 of 3,040 tiles
   identical to PS1 Europe; a few tiles changed). The 4-tile character pages hold the PS1 page at
   half size, 2 x 2 tiles (HYPOTHESIS: scaled with some filtering).
3. The GLOBAL PALETTE FILE = the cartridge's last file (our 2197; the program asks for 0x896 with
   request word 0x89600001, RAM 0x8005F16C): 2,141 palettes x 16 colours in the PS1's colour format
   (5-bit red, green, blue, bit 15 = "STP"), but big-endian. 2,073 of them are PC palettes
   (ignoring STP; the PC's are also PS1 Europe's): the N64 colours are the PC's.
4. Each level's STRUCTURE FILE (the last file of its first range, 10,984 bytes, loaded at RAM
   0x800B4B70): +0x1254 u32 number of palettes the level uses, +0x1258 a bitmap of the global
   palettes it uses (bit i of byte i / 8, lowest bit first; 268 bytes). The loader (RAM 0x8005F13C)
   copies those palettes in order into the level's PALETTE LIST; RAM 0x80076204 converts every
   colour to the N64's RGBA 5551 (red << 11 | green << 6 | blue << 1 | alpha, alpha = STP or not
   black) and appends a grey copy of every palette (intensity = the brightest of red, green, blue,
   RAM 0x8007639C). The display list loads palette n from segment 0x0A + n x 32 (RAM 0x80075E08).
5. The renderer's batches (RAM 0x80075B70): a polygon names a page slot, a tile of that page (0-15)
   and a palette number; tile = the first tile of the slot's page (u16 table at RAM 0x800C4AB0)
   + the tile number.

Meshes name page file, tile and global palette in their drawing streams (n64_models.py; the
model viewer shows them in colour). Floors, second floors and ceilings name a page slot, a tile
and an entry of the level's sector palette table (game_data +0x1250) and map the tile with a
12-byte record instead of texture coordinates (lev_map.py; the level viewer shows them in
colour). Walls use another format, not decoded. This tool's pages are still shown in grey or
with a palette chosen by hand (colouring them "as in game" is open).

Usage:
  python -I tools/formats/n64_tex.py list       per level: pages (slot, kind, file, tiles), palettes
  python -I tools/formats/n64_tex.py compare    per level: page names against PS1 Europe (same,
                                                N64 only, PS1 only, other slot)
  python -I tools/formats/n64_tex.py export     work/viewers/textures/n64_usa/MAPk_001/ for
                                                tools/viewers/textures.html: every page as a 256 x 256
                                                grey picture of its tiles, 4 per row (pixel value =
                                                colour number), meta.json (names, the level's palette
                                                list), index.json (game data: local only)
"""
import argparse
import glob
import hashlib
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_tex  # noqa: E402  (ps1_colour, parse, SOURCES)
import n64_rom  # noqa: E402

PALETTE_FILE = 2197
TILE = 64
OUT = os.path.join("work", "viewers", "textures", "n64_usa")
KINDS = {0: "items", 1: "level", 0x100: "character"}


class N64Textures:
    def __init__(self, rom=None):
        self.rom = rom or n64_rom.N64Rom()
        self.levels = self.rom.levels()
        self.palettes = np.frombuffer(self.rom.file(PALETTE_FILE), ">u2").reshape(-1, 16)

    def names(self, level):
        """[(name, slot, kind, file)] of a level (file = our 0-based number)."""
        d = self.rom.file(self.levels[level]["textures"])
        out = []
        for i in range(32):
            rec = d[20 * i:20 * i + 20]
            if not rec.strip(b"\0"):
                continue
            _, slot, _, kind, number = struct.unpack_from(">HBBHH", rec, 12)
            out.append((rec[:12].split(b"\0")[0].decode("latin-1"), slot, kind, number - 1))
        return out

    def structure_file(self, level):
        ch, first, last = self.levels[level]["sets"][0]
        return self.rom.file(last)

    def palette_list(self, level):
        """Global numbers of the palettes a level uses, in the order of its palette list."""
        d = self.structure_file(level)
        count = struct.unpack_from(">I", d, 0x1254)[0]
        bits = d[0x1258:0x1258 + (len(self.palettes) + 7) // 8]
        used = [i for i in range(len(self.palettes)) if bits[i >> 3] >> (i & 7) & 1]
        if len(used) != count:
            raise ValueError(f"level {level}: bitmap names {len(used)} palettes, header says {count}")
        return used

    def tiles(self, file_no):
        """(n, 64, 64) array of colour numbers of a page file."""
        b = np.frombuffer(self.rom.file(file_no), np.uint8)
        px = np.empty(len(b) * 2, np.uint8)
        px[0::2], px[1::2] = b >> 4, b & 0x0F
        return px.reshape(-1, TILE, TILE)


def page_picture(tiles):
    """The tiles 4 per row in a 256 x 256 picture (a 4-tile file fills the first row)."""
    out = np.zeros((256, 256), np.uint8)
    for k, t in enumerate(tiles[:16]):
        out[(k // 4) * TILE:(k // 4 + 1) * TILE, (k % 4) * TILE:(k % 4 + 1) * TILE] = t
    return out


def ps1_names(level):
    """[(name, slot)] of PS1 Europe MAPk.001, or None."""
    paths = glob.glob(os.path.join(lev_tex.SOURCES["ps1_eur"], "MAP*", f"MAP{level}.001"))
    if not paths:
        return None
    return [(n["name"], (n["b"] & 0xFF) - 1) for n in lev_tex.parse(open(paths[0], "rb").read())["names"]]


def cmd_list(t):
    for lvl in sorted(t.levels):
        names = t.names(lvl)
        print(f"MAP{lvl}: {len(names)} pages, {len(t.palette_list(lvl))} palettes")
        for name, slot, kind, f in names:
            print(f"    slot {slot:2d}  {name:14s} {KINDS.get(kind, hex(kind)):9s} file {f:4d} ({len(t.tiles(f))} tiles)")


def cmd_compare(t):
    total = {"same": 0, "n64": 0, "ps1": 0, "slot": 0}
    for lvl in sorted(t.levels):
        n64 = {n: s for n, s, _, _ in t.names(lvl)}
        ps1 = ps1_names(lvl)
        if ps1 is None:
            print(f"MAP{lvl}: no PS1 level; N64 pages: {sorted(n64)}")
            continue
        ps1 = dict(ps1)
        only_n64, only_ps1 = sorted(set(n64) - set(ps1)), sorted(set(ps1) - set(n64))
        moved = sorted(f"{n} {ps1[n]}->{n64[n]}" for n in set(n64) & set(ps1) if n64[n] != ps1[n])
        total["same"] += len(set(n64) & set(ps1)); total["n64"] += len(only_n64); total["ps1"] += len(only_ps1)
        total["slot"] += len(moved)
        print(f"MAP{lvl}: {len(set(n64) & set(ps1))} same names" + (f"; only N64 {only_n64}" if only_n64 else "")
              + (f"; only PS1 {only_ps1}" if only_ps1 else "") + (f"; other slot {moved}" if moved else ""))
    print("total:", total)


def cmd_export(t):
    os.makedirs(OUT, exist_ok=True)
    index = []
    for lvl in sorted(t.levels):
        key = f"MAP{lvl}_001"
        out = os.path.join(OUT, key)
        os.makedirs(out, exist_ok=True)
        names = t.names(lvl)
        files, hashes, tiles_per_page = [], [], []
        for k, (name, slot, kind, f) in enumerate(names):
            tl = t.tiles(f)
            fn = f"page_{k:02d}.png"
            Image.fromarray(page_picture(tl), mode="L").save(os.path.join(out, fn))
            files.append(fn)
            hashes.append(hashlib.sha1(tl.tobytes()).hexdigest()[:16])
            tiles_per_page.append(len(tl))
        pal = t.palette_list(lvl)
        meta = {"version": "n64_usa", "source": f"N64 level {lvl}", "layout": "n64_tiles",
                "names": [{"slot": k, "name": n, "a": kind, "b": s + 1, "file": f} for k, (n, s, kind, f) in enumerate(names)],
                "palettes": [[lev_tex.ps1_colour(int(c)) for c in t.palettes[i]] for i in pal],
                "palette_global_numbers": pal, "page_files": files, "page_sha1": hashes,
                "tiles_per_page": tiles_per_page, "pages": len(files)}
        with open(os.path.join(out, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh)
        index.append({"level": key, "pages": len(files)})
        print(f"MAP{lvl}: {len(files)} pages, {len(pal)} palettes")
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("list", "compare", "export"))
    a = ap.parse_args()
    t = N64Textures()
    {"list": cmd_list, "compare": cmd_compare, "export": cmd_export}[a.command](t)


if __name__ == "__main__":
    main()
