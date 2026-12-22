#!/usr/bin/env python3
"""
lev_tex.py - export the texture archive of a level (MAPn.001 / .005 / .009).

What we know (see docs/formats/level-files.md for the status of every field), PC and PS1 Europe:
  0x0000  4 x u32   checksums of the level's four component files (.001 .002 .003 .004)
  0x0010  4 x u32   sizes of the four component files
  0x0020  u32       NUMBER OF PALETTES (MAP0: 389)
  0x0024  u32       SIZE OF THE STORY PICTURE after the name table: PS1 0x50000 (327,680 bytes =
                    320 x 512 in 16-bit colour), 0 in MAP21; PC 0xFFFFFFFF = none (MAP21: 0)
  0x0028  32 x 16 B texture-page names: char name[12], u16 a, u16 b  (b = 7..31, a = 0)
  0x0228  (PS1 only) the story picture: the level's between-levels art, rows of 640 bytes
  then    count x 32 B  the 16-colour palettes (PS1 colour format)
  then    the PIXEL DATA: one 256 x 256 page per name, in name order, 4 bits per pixel (32 KB,
          low nibble = left pixel); then zero padding to a 2,048-byte CD sector.
CONFIRMED in NC.EXE (GT_Trans_BF_Vram, 0x442340): palettes from +0x228 plus the +0x24 field
(-1 read as 0), +0x20 of them, then the pages from right after the last palette, 0x8000 bytes
each (0x10000 for an 8-bit page, flagged by the high byte of b: no archive has one).
CONFIRMED in the data, on all 59 archives of each of the five versions: exactly one full page
per name, followed only by zero bytes; the PS1 Europe, Germany and Japan palettes read this way
equal the PC's (all 21,270; the older USA build has other palettes).
The PS1 USA and Japan discs move the name table and these two fields, nothing else:
  USA    0x0000  u32 count, u32 id, u32 picture size (no checksums / sizes); names at 0x0C
  Japan  4 x checksum, 4 x size, u32 1, u32 count, u32 picture size; names at 0x2C
The PC has no story pictures in its archives (it shows DATA/PIC JPEGs instead).

CORRECTED 2026-12-01: until then this tool took the palettes from names + 0x200 up to a fixed
names + 0x37D8 and the pixel data from there (0x3800 on the PC). On the PC that is 13,784 -
32 x count bytes too late (MAP0: 1,336): every page was shifted (48 pixels sideways mod 64,
plus some rows) and the palette list ended with ~40 "palettes" made of pixels. On the PS1 the
"palettes" were the first pixels of the story picture (so every PS1 colour shown was wrong,
dark brown), and the story picture was read 13,784 bytes late. Found because the N64's 64 x 64
tiles, which are these pages cut along the game's 64-texel grid, did not line up with our
pictures, and the N64's palettes matched the PC's but not what we had for the PS1.

Output folder (default work/viewers/textures/<version>/<level>/):
  screen.png       (PS1 only) the story picture in 16-bit colour
  page_00.png ...  greyscale PNG whose pixel values ARE the colour numbers 0..15
  meta.json        names, palettes (as #rrggbbaa), counts, layout, where the palettes and the
                   pixels start (palettes_at, data_at), the padding after the last page, SHA-1 of
                   every page and of the story picture (lets the viewer show which differ
                   between versions)

Usage:
  python -I tools/formats/lev_tex.py FILE.001 OUTDIR [--version ID]
  python -I tools/formats/lev_tex.py --all VERSION   (win_iso, ps1_usa, ps1_eur, ps1_ger, ps1_jpn
                                                      -> work/viewers/textures/VERSION/)
"""
import argparse
import glob
import hashlib
import json
import os
import struct

import numpy as np
from PIL import Image

# Three header variants exist (CONFIRMED). The name table and two fields move; after the name
# table come the story picture (PS1), the palettes (count x 32 bytes) and the pages.
#   USA PS1          : u32 count, u32 id, u32 picture size                       -> names at 0x0C
#   Europe/Germany/PC: 4 x u32 checksum, 4 x u32 size, u32 count, u32 picture size (PC -1) -> 0x28
#   Japan PS1        : 4 x checksum, 4 x size, u32 1, u32 count, u32 picture size -> names at 0x2C
AFTER_NAMES = 0x200                                 # the name table: 32 entries of 16 bytes
FIELDS = {"usa": (0x00, 0x08), "eur_pc": (0x20, 0x24), "jpn": (0x24, 0x28)}   # (count, picture size)
PAGE_BYTES = 32768                                  # one 256 x 256 page, 4 bits per pixel
SCREEN_BYTES = 512 * 640                            # the PS1 story picture, 320 x 512 x 16 bits
SOURCES = {
    "win_iso": "work/win_iso/disc/fs/DATA",
    "ps1_usa": "work/ps1_usa/disc/fs",
    "ps1_eur": "work/ps1_eur/disc/fs",
    "ps1_ger": "work/ps1_ger/disc/fs",
    "ps1_jpn": "work/ps1_jpn/disc/fs",
}


def ps1_colour(c):
    """PS1 16-bit colour (5 bits each of red, green, blue; bit 15 = 'STP' flag) -> #rrggbbaa.
    Colour 0x0000 is the PS1's 'transparent' value."""
    r, g, b = c & 31, (c >> 5) & 31, (c >> 10) & 31
    a = 0 if c == 0 else 255
    return "#%02x%02x%02x%02x" % (r * 255 // 31, g * 255 // 31, b * 255 // 31, a)


def find_names(d):
    """Offset of the page-name table: the first 16-byte entry whose name ends in '.TEX'."""
    for o in range(0, 0x80, 4):
        name = d[o:o + 12].split(b"\0")[0]
        if name.upper().endswith(b".TEX") and all(32 <= c < 127 for c in name):
            return o
    return None


def parse(d):
    names_at = find_names(d)
    layout = {0x0C: "usa", 0x28: "eur_pc", 0x2C: "jpn"}.get(names_at, "unknown")
    info = {"layout": layout, "size": len(d), "names_at": names_at}
    if layout not in FIELDS:
        return info
    count, picture = (struct.unpack_from("<I", d, o)[0] for o in FIELDS[layout])
    picture = 0 if picture == 0xFFFFFFFF else picture   # the PC's "none" (GT_Trans_BF_Vram reads -1 as 0)
    pal_at = names_at + AFTER_NAMES + picture           # the story picture (PS1) comes first
    data_at = pal_at + 32 * count                       # the pixels start right after the palettes
    info.update({"palette_count": count, "picture_bytes": picture, "palettes_at": pal_at, "data_at": data_at})
    if names_at >= 0x28:
        info["checksums"] = ["%08x" % x for x in struct.unpack_from("<4I", d, 0)]
        info["component_sizes"] = list(struct.unpack_from("<4I", d, 0x10))
    info["fields_before_names"] = list(struct.unpack_from(f"<{(names_at - (0x20 if names_at >= 0x28 else 0)) // 4}I",
                                                          d, 0x20 if names_at >= 0x28 else 0))
    names = []
    for i in range(32):
        o = names_at + 16 * i
        raw = d[o:o + 12].split(b"\0")[0]
        if raw:
            a, b = struct.unpack_from("<HH", d, o + 12)
            names.append({"slot": i, "name": raw.decode("latin-1"), "a": a, "b": b})
    info["names"] = names
    info["pages"] = (len(d) - data_at) // PAGE_BYTES   # full 32 KB pages after the palettes
    info["palettes"] = [[ps1_colour(c) for c in struct.unpack_from("<16H", d, pal_at + 32 * k)]
                        for k in range(count)]
    return info


def pages(d, data_at):
    """Yield arrays of colour numbers (0..15), 256 x 256, one per full 32 KB page from data_at
    (the zero padding after the last page is not a page)."""
    for k in range((len(d) - data_at) // PAGE_BYTES):
        rows = np.frombuffer(d, np.uint8, PAGE_BYTES, data_at + k * PAGE_BYTES).reshape(256, 128)
        px = np.empty((256, 256), dtype=np.uint8)      # 128 bytes = 256 pixels per row
        px[:, 0::2] = rows & 0x0F
        px[:, 1::2] = rows >> 4
        yield px


def export(path, outdir, version):
    d = open(path, "rb").read()
    info = parse(d)
    os.makedirs(outdir, exist_ok=True)
    files, hashes = [], []
    if "data_at" not in info:                      # not a texture archive we know
        with open(os.path.join(outdir, "meta.json"), "w", encoding="utf-8") as f:
            json.dump({**info, "version": version, "source": os.path.basename(path), "page_files": []}, f)
        return {**info, "page_files": []}
    data_at = info["data_at"]
    if info["picture_bytes"] == SCREEN_BYTES:      # PS1: the story picture between names and palettes
        at = info["names_at"] + AFTER_NAMES
        w = np.frombuffer(d, "<u2", SCREEN_BYTES // 2, at).reshape(512, 320)
        rgb = np.stack([(w & 31) * 255 // 31, ((w >> 5) & 31) * 255 // 31, ((w >> 10) & 31) * 255 // 31], -1)
        Image.fromarray(rgb.astype(np.uint8)).save(os.path.join(outdir, "screen.png"))
        info["screen_file"] = "screen.png"
        info["screen_sha1"] = hashlib.sha1(d[at:at + SCREEN_BYTES]).hexdigest()[:16]
    elif info["picture_bytes"]:
        info["unexpected_picture_size"] = info["picture_bytes"]     # not seen in any archive
    for k, page in enumerate(pages(d, data_at)):
        name = f"page_{k:02d}.png"
        Image.fromarray(page, mode="L").save(os.path.join(outdir, name))
        files.append(name)
        hashes.append(hashlib.sha1(page.tobytes()).hexdigest()[:16])
    end = data_at + PAGE_BYTES * len(files)
    info.update({"version": version, "source": os.path.basename(path), "page_files": files, "page_sha1": hashes,
                 "padding_bytes": len(d) - end, "padding_is_zero": not any(d[end:])})
    with open(os.path.join(outdir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(info, f)
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?")
    ap.add_argument("outdir", nargs="?")
    ap.add_argument("--version", default="unknown")
    ap.add_argument("--all", metavar="VERSION", choices=sorted(SOURCES))
    a = ap.parse_args()
    if a.all:
        root = f"work/viewers/textures/{a.all}"
        index = []
        for f in sorted(glob.glob(SOURCES[a.all] + "/MAP*/MAP*.0*"), key=lambda p: (len(p), p)):
            if f[-3:] not in ("001", "005", "009"):
                continue
            level = os.path.basename(f).upper().replace(".", "_")          # MAP0_001
            info = export(f, os.path.join(root, level), a.all)
            index.append({"level": level, "layout": info["layout"], "pages": len(info["page_files"]),
                          "names": len(info.get("names", [])), "palettes": len(info.get("palettes", []))})
        with open(os.path.join(root, "index.json"), "w", encoding="utf-8") as f:
            json.dump(index, f)
        layouts = sorted({x["layout"] for x in index})
        print(f"{a.all}: {len(index)} texture archives, {sum(x['pages'] for x in index)} pages, layout {layouts}")
        return
    info = export(a.file, a.outdir, a.version)
    print(json.dumps({k: v for k, v in info.items() if k not in ("palettes",)}, indent=1)[:2000])


if __name__ == "__main__":
    main()
