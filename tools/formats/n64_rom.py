#!/usr/bin/env python3
"""
n64_rom.py - the contents of the Nintendo 64 cartridge (USA): file directory, levels, sound.

A cartridge has no file system; the game keeps its own (CONFIRMED: read from the loader at RAM
0x8005DB24, which reads the table below, and checked on every file):

  0x000000  header and boot code; the program is copied from ROM 0x1000 to RAM 0x80000400
  0x09CBB0  FILE DIRECTORY (RAM 0x8009BFB0): 2,199 big-endian u32. The program asks for a file
            by number (1-based, in the top 12 bits of a request word); file n uses entries n-1
            and n:
              start = 0xA56F0 + (entry & ~1)     (cartridge address 0xB00A56F0 + ...)
              end   = 0xA56F0 + (next entry & ~1)
              bit 0 of the entry = 1: packed with Kalisto's RS compression (rs_unpack.py, the
              same as the PC level files), 0: stored as is
            2,198 files: 2,115 packed, 83 stored as is. Below, files are numbered from 0
            (= the program's number - 1).
  0x0A56F0  the files (up to 0xCE5ED0)
  0x09EE0C  LEVEL-SET TABLE: 61 records of 5 big-endian u32 (level, player character, last
            file, first file, first file + 1): the files a level needs for one player character
            (0 = Ignatius, 1 = the second hero, other = the creature of "Play Monster", the same
            types as on the PS1). Levels 0-21 = the PS1's MAP0-MAP21; level 22 exists only here.
  0xCE5EE0  "N64 WaveTables": sound sample data         (n64_sound.py)
  0xF18E60  "N64 PtrTablesV2", wave bank "N64ST1.wbk": the sound list (0x104 = 260 sounds)
  0xF23D20  the nine music modules "U_XM"               (n64_music.py)
  0xF5E9F0  end of data (zeros up to 16 MB)

Inside a level's first file range (CONFIRMED on the data):
  "T.." file     the level's texture-page names (640 bytes, 40 x 16, as the PS1 .004 +0x160 list;
                 "T_01_04.TEX" ..., MAP13 "T14_1.TEX" ...)
  next file      188 bytes: the PS1 .002 header layout: two extra sound numbers where the PS1
                 keeps its count, then the 92 role slots; values = GLOBAL sound number + 1 (one
                 sound bank for the whole game: n64_sound.py)
  "V4.0" file    the level data: the PS1 .004 in big-endian, with only the real sector records
                 (header +4 = their number, e.g. 1,302 in MAP0, where the PS1 has a fixed 3,072)
  "V4.0 2000 .." a second V4.0 file (16-33 KB): a 64 x 64 grid over the level, per cell the N64
                 sector records inside it (lev_map / docs/formats/n64-textures.md)
  2 files later  3,072 u16: PS1 sector number -> N64 record, 3072 = none (not in MAP20, level 22)
  "Pnnx..." files the animations, one per file ("P" + character type + a name; n64_anims.py)
  last file      the level's structure file (10,984 bytes): +0x1254 count and +0x1258 bitmap of
                 the global palettes the level uses (n64_tex.py)
Texture pages are not in the ranges: 64 x 64-tile files of 32 or 8 KB stored once, in groups
before the level ranges, named by each level's texture-name file; the palettes are one global
file, the last (n64_tex.py).

Usage:
  python -I tools/formats/n64_rom.py list              the directory: number, place, packing, size, type
  python -I tools/formats/n64_rom.py levels            the level-set table and each level's main files
  python -I tools/formats/n64_rom.py extract           unpack everything to work/n64_usa/ (game data:
                                                       local only): files/NNNN.bin, files.tsv,
                                                       levels/MAPk.004 (level data), levels.json
"""
import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rs_unpack import rs_unpack  # noqa: E402

ROM = os.path.join("originals", "media", "n64_usa", "Nightmare Creatures (USA).z64")
OUT = os.path.join("work", "n64_usa")
DIRECTORY, ENTRIES, DATA = 0x9CBB0, 2199, 0xA56F0
LEVEL_TABLE, LEVEL_TABLE_END = 0x9EE0C, 0x9F2D0


class N64Rom:
    def __init__(self, path=ROM):
        self.rom = open(path, "rb").read()
        self.entries = struct.unpack_from(f">{ENTRIES}I", self.rom, DIRECTORY)
        self.count = ENTRIES - 1

    def span(self, n):
        """(start, end, packed) of file n (0-based)."""
        return DATA + (self.entries[n] & ~1), DATA + (self.entries[n + 1] & ~1), bool(self.entries[n] & 1)

    def file(self, n):
        start, end, packed = self.span(n)
        raw = self.rom[start:end]
        return rs_unpack(raw)[0] if packed else raw

    def level_sets(self):
        """[(level, character, first file, last file)] from the level-set table."""
        out = []
        for p in range(LEVEL_TABLE, LEVEL_TABLE_END, 20):
            lvl, ch, last, first, first1 = struct.unpack_from(">5I", self.rom, p)
            out.append((lvl, ch, first, last))
        return out

    def levels(self):
        """level -> {"sets": [(character, first, last)], "level_file", "second_v4", "textures", "sounds"}."""
        out = {}
        for lvl, ch, first, last in self.level_sets():
            e = out.setdefault(lvl, {"sets": []})
            if (ch, first, last) not in e["sets"]:
                e["sets"].append((ch, first, last))
        for lvl, e in out.items():
            ch, first, last = e["sets"][0]
            for n in range(first, last + 1):
                d = self.file(n)
                if is_texture_names(d) and "textures" not in e:
                    e["textures"] = n
                    e["sounds"] = n + 1
                elif d[:4] == b"V4.0":
                    if d[4:8] == b"\x20\x00\x20\x02":
                        e.setdefault("second_v4", n)
                    else:
                        e.setdefault("level_file", n)
        return out


def is_texture_names(d):
    """The 640-byte list of a level's texture-page names (40 x 16 bytes, "T_01_04.TEX", "T14_1.TEX" ...)."""
    return len(d) == 640 and d[:1] == b"T" and b".TEX" in d[:16]


def kind_of(d):
    head = d[:4]
    if head == b"V4.0":
        return "V4.0 (second kind)" if d[4:8] == b"\x20\x00\x20\x02" else "V4.0 level data"
    if is_texture_names(d):
        return "texture-page names"
    if len(head) == 4 and head[:1] == b"P" and head[1:3].isdigit():
        return "P" + head[1:3].decode() + " (character file)"
    if len(d) == 32768:
        return "32 KB (texture page?)"
    return "?" + head.hex()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("list", "levels", "extract"))
    a = ap.parse_args()
    r = N64Rom()
    if a.command == "list":
        for n in range(r.count):
            start, end, packed = r.span(n)
            d = r.file(n)
            print(f"{n:4d}  0x{start:06X}  {'RS ' if packed else 'raw'}  {end - start:7,} -> {len(d):7,}  {kind_of(d)}")
    elif a.command == "levels":
        for lvl, e in sorted(r.levels().items()):
            lf = e.get("level_file")
            info = ""
            if lf is not None:
                d = r.file(lf)
                info = f"level data file {lf}: {struct.unpack_from('>I', d, 4)[0]} sectors, start {struct.unpack_from('>2i', d, 0x0C)}"
            sets = "; ".join(f"character {ch} files {f}-{l}" for ch, f, l in e["sets"])
            print(f"level {lvl:2d}: {info}\n          {sets}")
    else:
        os.makedirs(os.path.join(OUT, "files"), exist_ok=True)
        os.makedirs(os.path.join(OUT, "levels"), exist_ok=True)
        with open(os.path.join(OUT, "files.tsv"), "w", encoding="utf-8", newline="\n") as f:
            f.write("file\trom_offset\tstored\tpacked\tsize\tkind\n")
            for n in range(r.count):
                start, end, packed = r.span(n)
                d = r.file(n)
                open(os.path.join(OUT, "files", f"{n:04d}.bin"), "wb").write(d)
                f.write(f"{n}\t0x{start:06X}\t{end - start}\t{int(packed)}\t{len(d)}\t{kind_of(d)}\n")
        levels = r.levels()
        for lvl, e in levels.items():
            if "level_file" in e:
                open(os.path.join(OUT, "levels", f"MAP{lvl}.004"), "wb").write(r.file(e["level_file"]))
        json.dump({str(k): v for k, v in sorted(levels.items())}, open(os.path.join(OUT, "levels.json"), "w"), indent=1)
        print(f"wrote {r.count} files, {sum('level_file' in e for e in levels.values())} level data files to {OUT}")


if __name__ == "__main__":
    main()
