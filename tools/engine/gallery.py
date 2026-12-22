#!/usr/bin/env python3
"""
gallery.py - list the 25 pages of the hidden developers' gallery (MAP20) from your own game files.

What the gallery is (docs/UNUSED_CONTENT.md L1): MAP20 is a room hung with 25 portraits of the
team. Walking into portrait i's alcove opens page i, a small credits screen for that person
(name, job, a personal note). The pages are not in NC.EXE: they come with the level.

Where the pages are (CONFIRMED in the PC code, 2026-12-13):
  * The level's header file (.003, Ignatius; .007, Nadia) is copied to game_data (0x8EA540).
    At offset 0x63C4 it holds 25 pointers (game address 0x8F0904); load_ffcd_file relocates
    them into the level file (.004 / .008) and then subtracts 1 from every byte of every entry
    text: the texts are stored with each character +1, which is why a text search misses them.
  * Each pointer leads to a menu record of the game's usual kind (12 bytes: entries pointer,
    entry count as a 16-bit value, ...). Each entry is 28 bytes, the first word its text pointer.
    Pointers in the file are file offsets + 1.
  * build_menu_prim (0x43688E) takes the record from this table instead of the menu table
    when the map is 20, so page i replaces menu i only in that room.

Pad symbols in the texts are font characters; two pages hint at cheat codes with them:
  0x84 L1, 0x85 R1, 0x86 L2, 0x87 R2 (the PS1 shoulder buttons; the same sequences are the PS1
  cheat codes in docs/engine/cheats.md).

Usage (from the project root; the level files are packed, this unpacks them in memory):
  .venv\\Scripts\\python.exe -I tools\\engine\\gallery.py port\\game\\MAP10\\MAP20.003 port\\game\\MAP10\\MAP20.004
  add --names to print only each page's first two lines (name and job)
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "formats"))
from rs_unpack import rs_unpack  # noqa: E402

TABLE = 0x63C4          # offset of the 25 page pointers in the .003 (game address 0x8F0904)
PAGES = 25
SYMBOLS = {0x84: "[L1]", 0x85: "[R1]", 0x86: "[L2]", 0x87: "[R2]"}


def read_level(path):
    data = open(path, "rb").read()
    try:
        out = rs_unpack(data)[0]
        if len(out) > len(data):
            return out
    except Exception:
        pass
    return data  # already unpacked


def text_at(lev, ptr):
    """A page text: pointer = file offset + 1; each character stored +1."""
    o = ptr - 1
    end = lev.index(b"\0", o)
    out = []
    for c in lev[o:end]:
        c = (c - 1) & 0xFF
        out.append(SYMBOLS.get(c, chr(c) if 32 <= c < 127 else "{%02X}" % c))
    return "".join(out).strip()


def pages(hdr, lev):
    for i, p in enumerate(struct.unpack_from("<%dI" % PAGES, hdr, TABLE)):
        rec = p - 1
        entries, count = struct.unpack_from("<Ih", lev, rec)
        lines = []
        for k in range(count):
            tp = struct.unpack_from("<I", lev, entries - 1 + 28 * k)[0]
            if tp:
                t = text_at(lev, tp)
                if t:
                    lines.append(t)
        yield i, lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("header", help="MAP20.003 (or .007)")
    ap.add_argument("level", help="MAP20.004 (or .008)")
    ap.add_argument("--names", action="store_true", help="only name and job")
    a = ap.parse_args()
    hdr = open(a.header, "rb").read()
    lev = read_level(a.level)
    for i, lines in pages(hdr, lev):
        if a.names:
            print("page %2d: %s" % (i, " / ".join(lines[:2])))
        else:
            print("page %2d" % i)
            for t in lines:
                print("    " + t)


if __name__ == "__main__":
    main()
