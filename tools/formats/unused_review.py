#!/usr/bin/env python3
"""
unused_review.py - check the PC's unused-art candidates against every other version.

lev_color.py marks, per level set, the 16 x 16 squares of texture art that no decoded polygon,
effect frame or flip-book position shows, and lists them for set 1 of each PC level
(unused_candidates.tsv). This tool asks the other versions about every such square and puts it
in exactly one class (checked in this order):

  leftover   an identical square (same colour numbers) is used somewhere in the PC version:
             another level, set, page or place shows the same art
  regional   no PC use, but PS1 USA or PS1 Japan uses an identical square (PS1 Europe and
             Germany are not asked: their pages and palettes equal the PC's)
  n64        neither, but the N64 shows that spot: its page of the same name keeps the 64 x 64
             tile identical, and one of its mesh faces or floors covers the square. N64 floors
             repeat their tile, so a floor spanning 64 texels or more counts the tile's whole
             width or height (an approximation that errs towards "shown")
  unused     none of these: unused in every version. These are the real candidates.

Each square is counted once per distinct page: a page that several levels carry (identical
pixels) is one page, listed with all the level sets that carry it.

Needs (all local game data): lev_tex.py --all and lev_color.py --all for win_iso, ps1_usa and
ps1_jpn, lev_color.py win_iso --candidates, and for the N64 n64_tex.py export,
n64_models.py export and lev_map.py n64_usa --all.
Output (game data, local only): work/viewers/textures/win_iso/unused_review.json, read by
tools/viewers/textures.html (the review list and the coloured square marks).

Usage:
  python -I tools/formats/unused_review.py
"""
import collections
import csv
import glob
import hashlib
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lev_color import CELL, is_art, used_art_everywhere  # noqa: E402

TEX, MODELS, MAPS = "work/viewers/textures", "work/viewers/models", "work/viewers/maps"
CLASSES = ("leftover", "regional", "n64", "unused")


def fingerprint(blk):
    return hashlib.blake2b(blk.tobytes(), digest_size=12).digest()     # as lev_color.py


def n64_usage():
    """Per N64 page file: its colour numbers, its tile count and a 256 x 256 mask of the texels
    that some N64 mesh face or floor shows (meshes: the face outlines; floors: see docstring).
    Also page name -> N64 page files."""
    pix, tiles, used, files_of = {}, {}, collections.defaultdict(lambda: np.zeros((256, 256), bool)), \
        collections.defaultdict(set)
    for d in glob.glob(f"{TEX}/n64_usa/MAP*_001"):
        lev = os.path.basename(d)
        meta = json.load(open(os.path.join(d, "meta.json")))
        files = [n["file"] for n in meta["names"]]
        for k, n in enumerate(meta["names"]):
            files_of[n["name"]].add(n["file"])
            tiles[n["file"]] = meta["tiles_per_page"][k]
            if n["file"] not in pix:
                pix[n["file"]] = np.array(Image.open(os.path.join(d, meta["page_files"][k])))
        path = f"{MODELS}/n64_usa/{lev}.json"
        if os.path.exists(path):
            for mesh in json.load(open(path))["meshes"]:
                for t in mesh["tris"]:          # [a, b, c, page, pal, u0, v0, u1, v1, u2, v2, flags]
                    if 0 <= t[3] < len(files):
                        img = Image.new("1", (256, 256), 0)
                        ImageDraw.Draw(img).polygon([(t[5], t[6]), (t[7], t[8]), (t[9], t[10])], fill=1, outline=1)
                        used[files[t[3]]] |= np.array(img)
        path = f"{MAPS}/n64_usa/{lev.split('_')[0]}_004.json"
        if os.path.exists(path):
            for sec in json.load(open(path))["sectors"]:
                for sf in sec["surfaces"]:
                    if "tile" not in sf or not 0 <= sf.get("page", -1) < len(files):
                        continue
                    ox, oy = (sf["tile"] % 4) * 64, (sf["tile"] // 4) * 64
                    us, vs = [p[0] for p in sf["uv"]], [p[1] for p in sf["uv"]]
                    xs = list(range(64)) if max(us) - min(us) >= 63 else sorted({int(u) % 64 for u in np.arange(min(us), max(us) + 1)})
                    ys = list(range(64)) if max(vs) - min(vs) >= 63 else sorted({int(v) % 64 for v in np.arange(min(vs), max(vs) + 1)})
                    mask = used[files[sf["page"]]]
                    for y in ys:
                        mask[oy + y, [ox + x for x in xs]] = True
    return pix, tiles, used, files_of


def n64_shows(name, page, r, c, n64):
    """Does the N64 show square (r, c) of this PC page? Only where its tile is kept identical."""
    pix, tiles, used, files_of = n64
    ty, tx = (r * CELL // 64) * 64, (c * CELL // 64) * 64
    for f in files_of.get(name, ()):
        if tiles.get(f) != 16 or pix[f].shape[0] < ty + 64:
            continue                           # character pages are halved on the N64
        if (pix[f][ty:ty + 64, tx:tx + 64] == page[ty:ty + 64, tx:tx + 64]).all() and \
                used[f][r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL].any():
            return True
    return False


def main():
    pc = used_art_everywhere("win_iso")
    other = used_art_everywhere("ps1_usa") | used_art_everywhere("ps1_jpn")
    n64 = n64_usage()
    carriers = collections.defaultdict(list)             # (name, sha1) -> level sets carrying that page
    for d in sorted(glob.glob(f"{TEX}/win_iso/MAP*_0*"), key=lambda p: (len(p), p)):
        meta = json.load(open(os.path.join(d, "meta.json")))
        for n, sha in zip(meta["names"], meta["page_sha1"]):
            carriers[(n["name"], sha)].append(os.path.basename(d))
    rows = list(csv.DictReader(open(f"{TEX}/win_iso/unused_candidates.tsv", encoding="utf-8"), delimiter="\t"))
    pages, seen = {}, set()
    for row in rows:
        lev = row["level"] + "_001"
        meta = json.load(open(f"{TEX}/win_iso/{lev}/meta.json"))
        k = int(row["page"])
        page = np.array(Image.open(f"{TEX}/win_iso/{lev}/{meta['page_files'][k]}"))
        here = meta["used_squares"][k]
        if row["region (u x v)"] == "whole page":
            x0, x1, y0, y1 = 0, 256, 0, page.shape[0]
        else:
            a, b = row["region (u x v)"].split(" x ")
            (x0, x1), (y0, y1) = map(int, a.split("-")), map(int, b.split("-"))
        key = (row["name"], meta["page_sha1"][k])
        entry = pages.setdefault(key, {"name": row["name"], "sha1": key[1], "level": lev, "page": k,
                                       "class": row["class"], "levels": carriers[key],
                                       "squares": {c: [] for c in CLASSES}})
        for r in range(y0 // CELL, y1 // CELL):
            for c in range(x0 // CELL, x1 // CELL):
                if (key, r, c) in seen or (r < len(here) and here[r] >> c & 1):
                    continue
                blk = page[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL]
                if blk.shape != (CELL, CELL) or not is_art(blk):
                    continue
                seen.add((key, r, c))
                f = fingerprint(blk)
                cls = ("leftover" if f in pc else "regional" if f in other else
                       "n64" if n64_shows(row["name"], page, r, c, n64) else "unused")
                entry["squares"][cls].append([r, c])
    out = sorted(pages.values(), key=lambda e: (-len(e["squares"]["unused"]), e["name"]))
    totals = {c: sum(len(e["squares"][c]) for e in out) for c in CLASSES}
    path = f"{TEX}/win_iso/unused_review.json"
    json.dump({"version": "win_iso", "cell": CELL, "classes": list(CLASSES), "totals": totals, "pages": out},
              open(path, "w"), separators=(",", ":"))
    with_unused = [e for e in out if e["squares"]["unused"]]
    print(f"distinct candidate squares: {sum(totals.values())}: " + ", ".join(f"{c} {n}" for c, n in totals.items()))
    print(f"distinct pages with squares unused in every version: {len(with_unused)}")
    for e in with_unused[:20]:
        sets = ", ".join(e["levels"][:4]) + (f" (+{len(e['levels']) - 4})" if len(e["levels"]) > 4 else "")
        print(f"  {len(e['squares']['unused']):4}  {e['name']:14} {e['class']:9} in {sets}")
    for c in ("regional", "n64"):
        lst = sorted(((len(e["squares"][c]), e["name"], e["level"]) for e in out if e["squares"][c]), reverse=True)
        print(f"{c}: " + ", ".join(f"{lv} {nm} ({n})" for n, nm, lv in lst[:12]))
    print(f"written: {path}")


if __name__ == "__main__":
    main()
