#!/usr/bin/env python3
"""
lev_color.py - colour a level's texture pages the way the game does.

The texture archive (.001) holds 4-bit pages and 16-colour palettes, but not which palette
goes where: every textured polygon in the level data (.004) names its own texture page and
palette (PS1 TPAGE and CLUT fields). This tool walks the level data (lev_data.py), paints the
area each face's texture coordinates cover with that face's palette, and leaves areas that
no polygon uses in grey (candidates for unused texture art).

Palette placement (CONFIRMED from GT_Trans_BF_Vram() plus the face data): palette n of the
.001 file sits in video memory at x = 320 + 16 * (n % 4), y = Y0 + n // 4 (4 per line, in
page slot 5). A face's CLUT id gives x = (id & 63) * 16 and y = id >> 6, so
n = 4 * (y - Y0) + (x - 320) / 16 with Y0 = 0 (CONFIRMED: the game's own palette -> CLUT table
at game_data +0x1204 lists exactly these ids, see docs/formats/map-sectors.md).

Painted: the textured faces of the meshes (lev_data.py) and every polygon of the map sectors
(floors, second floors, ceilings, walls; lev_map.py), plus the "broken wall" look that
change_tex_walls swaps in (K7 wall quads at u 0x40 / v 0x40 in sectors with break bits move
64 texels right; mes_break_walls), plus every frame of the texture animations (effects such as
explosions, splashes, flames and smoke, and the animated item pictures: lev_effects.py, which
holds the frame rectangles read from NC.EXE), plus the dropped item's flip-book: once the item
that monsters drop (object 348, game_data +0xD84; kind 1 of add_new_anm_obj) has bounced,
set_anm_obj_atr calls set_anm_obj_tex (0x444AA0) every 4th frame, which moves each face 16 texels
right while any corner is left of u = 112 and else 112 texels back: 8 positions, all painted (its
quad is INGAME00's 0-30 x 0-30 in every level set, so the strip is 0-142 x 0-30; CONFIRMED in the
code and the data). Not painted (so grey does not prove "unused"): anything the game draws
without level polygons (interface, fonts, sprites from other files) and any other run-time
texture change not found yet.
Polygons spanning more than 200 texels are painted like the others: the earlier
"wrapped" faces were a bug in lev_data.py (quads' 4th texture corner read two bytes early,
fixed 2026-12-01), and the 0.05 % of faces that still span that far are genuinely large.

Unused-art search: 16 x 16 squares that no polygon touches and that hold art (3+ colour numbers,
under 90 % colour 0), joined into regions; listed in meta.json ("unused_art_regions").
--candidates then checks every such square against all level sets: if a square with the same
pixels is used anywhere, it is a leftover copy, not unused content. A page is the same in every
level that carries it (only MAP9's A_10_1 differs between sets; CONFIRMED 2026-12-01), so a
square with no identical copy used anywhere is shown by no decoded polygon of any level.
(Until 2026-12-01 this said that each level's pages were converted to 16 colours separately;
that came from misread texture archives, see lev_tex.py.)

Usage:
  python -I tools/formats/lev_color.py VERSION LEVEL SET     e.g.  win_iso MAP0 1   (set 1 = .001-.004)
  python -I tools/formats/lev_color.py VERSION --all         every level and set of that version
  python -I tools/formats/lev_color.py VERSION --candidates  class the pages, list trustworthy candidates
Writes page_XX_color.png next to the grey pages in work/viewers/textures/VERSION/MAPn_00k/
and adds coverage numbers (with and without the sectors), the regions, the used squares and
each page's main palette (the one colouring the largest polygon area) to meta.json.
tools/formats/unused_review.py then checks the PC's candidates against the other versions.
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_data  # noqa: E402
import lev_effects  # noqa: E402
import lev_map  # noqa: E402
import lev_models  # noqa: E402
import lev_tex  # noqa: E402

CLUT_X0, CLUT_Y0 = 320, 0
CELL = 16          # square size (texels) for the "unused art" search


def palette_rgba(pal_bytes, n):
    out = np.zeros((16, 4), np.uint8)
    for i, c in enumerate(struct.unpack_from("<16H", pal_bytes, 32 * n)):
        out[i] = ((c & 31) * 255 // 31, ((c >> 5) & 31) * 255 // 31, ((c >> 10) & 31) * 255 // 31,
                  0 if c == 0 else 255)                   # 0x0000 = transparent on the PS1
    return out


def flip_positions(us, limit=0x70, step=0x70):
    """The u values set_anm_obj_tex (NC.EXE 0x444AA0, called as (mesh, 0x70, 0x70)) moves a face
    through: +16 while any corner is below `limit`, else -`step` (bytes), until a position repeats."""
    seen, cur = [], tuple(us)
    while cur not in seen:
        seen.append(cur)
        cur = tuple((u + 16) & 255 for u in cur) if min(cur) < limit else tuple((u - step) & 255 for u in cur)
    return seen


def colour_level(version, level, set_no):
    src = lev_tex.SOURCES[version]
    ext = {1: ("001", "003", "004"), 2: ("005", "007", "008"), 3: ("009", "011", "012")}[set_no]
    files = [glob.glob(f"{src}/MAP*/{level}.{e}") for e in ext]
    if not all(files):
        return None
    tex = open(files[0][0], "rb").read()
    info = lev_tex.parse(tex)
    pal_bytes = tex[info["palettes_at"]:info["data_at"]]    # after the PS1 story picture, up to the pixels
    n_pal = len(pal_bytes) // 32
    slot_to_page = {n["b"] & 0xFF: k for k, n in enumerate(info["names"]) if n["b"] & 0xFF}   # b = slot + 1
    outdir = f"work/viewers/textures/{version}/{level}_{ext[0]}"
    meta = json.load(open(os.path.join(outdir, "meta.json")))
    pages = [np.array(Image.open(os.path.join(outdir, f))) for f in meta["page_files"]]

    lv = lev_data.load_set(version, level, set_no)
    jobs = [[] for _ in pages]                    # per page: (area, palette, outline, source)
    stats = collections.Counter()

    def add(slot, n, poly, source):
        page = slot_to_page.get(slot + 1)
        if page is None or page >= len(pages) or not 0 <= n < n_pal:
            stats[f"{source} polygons skipped"] += 1
            return
        us, vs = [p[0] for p in poly], [p[1] for p in poly]
        if max(us) - min(us) > 200 or max(vs) - min(vs) > 200:
            stats[f"{source} polygons spanning > 200 texels (painted)"] += 1
        stats[f"{source} polygons used"] += 1
        area = abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                       for i in range(len(poly)))) / 2
        jobs[page].append((area, n, poly, source))

    # map sectors: floors, second floors, ceilings and walls (lev_map.py, docs/formats/map-sectors.md)
    for sec in lev_map.read_sectors(lv.d):
        breakable = (sec["word1"] >> 21) & 3
        for sf in sec["surfaces"]:
            wall = sf["kind"] == "wall"
            for t in sf["tris"]:
                slot, n = (t[9], t[10]) if wall else (sf["slot"], sf["pal"])
                add(slot, n, [(t[3], t[4]), (t[5], t[6]), (t[7], t[8])], "sector")
            for q in sf["quads"]:
                slot, n = (q[12], q[13]) if wall else (sf["slot"], sf["pal"])
                uv = [(q[4], q[5]), (q[6], q[7]), (q[8], q[9]), (q[10], q[11])]
                add(slot, n, [uv[0], uv[1], uv[3], uv[2]], "sector")
                if wall and breakable and q[14] == "K7" and uv[0] == (0x40, 0x40):
                    # mes_break_walls -> change_tex_walls(sector, 0x4040, 0x4080): the broken look sits 64 texels right
                    add(slot, n, [(u + 0x40, v) for u, v in (uv[0], uv[1], uv[3], uv[2])], "broken-wall swap")
    flip_meshes = {a for a, label in lev_models.owners(lv).items() if label == "object 348"}
    for f in lv.faces():
        kind, _, _, code, clut, tpage, uv = f[:7]
        slot = tpage & 31
        page = slot_to_page.get(slot + 1)
        cx, cy = (clut & 63) * 16, clut >> 6
        n = 4 * (cy - CLUT_Y0) + (cx - CLUT_X0) // 16
        if page is None or page >= len(pages) or not 0 <= n < n_pal or (tpage >> 7) & 3:
            stats["faces skipped"] += 1
            continue
        us, vs = [p[0] for p in uv], [p[1] for p in uv]
        if max(us) - min(us) > 200 or max(vs) - min(vs) > 200:
            stats["faces spanning > 200 texels (painted)"] += 1
        stats["faces used"] += 1
        poly = uv if kind == "tri" else [uv[0], uv[1], uv[3], uv[2]]       # PS1 quad outline order
        area = abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                       for i in range(len(poly)))) / 2
        jobs[page].append((area, n, poly, "mesh"))
        if f[1] in flip_meshes:                       # the dropped item's flip-book (docstring)
            for pos in flip_positions([p[0] for p in poly])[1:]:
                jobs[page].append((area, n, [(u, p[1]) for u, p in zip(pos, poly)], "item flip-book"))
                stats["item flip-book positions painted"] += 1

    # every frame of the texture animations (lev_effects.py): drawn on the animated face's page
    # with its palette; several quads of one item show the same frames, so each is painted once
    effect_frames, seen = [[] for _ in pages], set()
    for e in lev_effects.animations(lv):
        cx, cy = (e["clut"] & 63) * 16, e["clut"] >> 6
        n = 4 * (cy - CLUT_Y0) + (cx - CLUT_X0) // 16
        page = slot_to_page.get(e["page_slot"] + 1)
        for u0, v0, u1, v1 in e["frames"]:
            key = (e["page_slot"], n, u0, v0, u1, v1)
            if key in seen:
                continue
            seen.add(key)
            add(e["page_slot"], n, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], "effect frame")
            if page is not None and page < len(pages) and not any(f[:4] == [u0, v0, u1, v1] for f in effect_frames[page]):
                effect_frames[page].append([u0, v0, u1, v1, e["object"]])     # distinct rectangles (any palette)

    coverage, coverage_meshes, regions_all, counts, used_palettes, used_squares = [], [], [], [], set(), []
    main_palettes = []
    for k, page in enumerate(pages):
        h = page.shape[0]
        grey = np.stack([page * 17] * 3 + [np.full_like(page, 255)], -1).astype(np.uint8)
        grey[..., :3] = grey[..., :3] // 2 + 40                       # dim grey = not used by any polygon
        out = grey.copy()
        used = np.zeros((h, 256), bool)
        used_mesh = np.zeros((h, 256), bool)
        colours = {}
        # one polygon at a time, largest first, so that small precise ones win where polygons overlap;
        # each polygon is drawn only inside its own bounding box (much faster than whole pages)
        for area, n, poly, source in sorted(jobs[k], key=lambda j: -j[0]):
            x0, y0 = max(min(p[0] for p in poly), 0), max(min(p[1] for p in poly), 0)
            x1, y1 = min(max(p[0] for p in poly), 255), min(max(p[1] for p in poly), h - 1)
            if x1 < x0 or y1 < y0:
                continue
            m = Image.new("1", (x1 - x0 + 1, y1 - y0 + 1), 0)
            ImageDraw.Draw(m).polygon([(u - x0, v - y0) for u, v in poly], fill=1, outline=1)
            mm = np.array(m)
            if n not in colours:
                colours[n] = palette_rgba(pal_bytes, n)
            sub = out[y0:y1 + 1, x0:x1 + 1]
            sub[mm] = colours[n][page[y0:y1 + 1, x0:x1 + 1]][mm]
            used[y0:y1 + 1, x0:x1 + 1] |= mm
            if source == "mesh":
                used_mesh[y0:y1 + 1, x0:x1 + 1] |= mm
            used_palettes.add(n)
        counts.append([sum(1 for j in jobs[k] if j[3] == "mesh"),
                       sum(1 for j in jobs[k] if j[3] in ("sector", "broken-wall swap")),
                       len(effect_frames[k])])                       # distinct effect frame rectangles
        weights = collections.Counter()
        for area, n, _, _ in jobs[k]:
            weights[n] += area
        main_palettes.append(weights.most_common(1)[0][0] if weights else -1)
        Image.fromarray(out, "RGBA").save(os.path.join(outdir, f"page_{k:02d}_color.png"))
        coverage.append(round(100.0 * float(used.mean()), 1))
        coverage_meshes.append(round(100.0 * float(used_mesh.mean()), 1))
        regions_all.append(unused_art(page, used))
        # which CELL x CELL squares any polygon touches: one bit per square, one number per row
        used_squares.append([sum(1 << c for c in range(256 // CELL)
                                 if used[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL].any())
                             for r in range(h // CELL)])
    meta["color_files"] = [f"page_{k:02d}_color.png" for k in range(len(pages))]
    meta["coverage_percent"] = coverage
    meta["coverage_percent_meshes_only"] = coverage_meshes
    meta["unused_art_regions"] = regions_all
    meta["polygons_per_page"] = counts            # [mesh faces, sector polygons, effect frames] per page
    meta["effect_frames"] = effect_frames         # per page: [u0, v0, u1, v1, object slot] (lev_effects.py)
    meta["used_squares"] = used_squares           # per page, per row of 16 x 16 squares: bit c = square used
    meta["palettes_used"] = sorted(used_palettes)
    meta["main_palette"] = main_palettes           # per page: the palette colouring the largest polygon area
                                                  # (-1: none); the viewer shows unreviewed art in it
    meta["color_stats"] = dict(stats)
    json.dump(meta, open(os.path.join(outdir, "meta.json"), "w"))
    return stats, coverage, coverage_meshes, regions_all


def unused_art(page, used, cell=CELL):
    """Unused areas that hold art: CELL x CELL squares no polygon touches and that are not blank
    (at least 3 different colour numbers and under 90 % colour 0), joined with their 8 neighbours
    into regions. Returns [[x0, y0, x1, y1, number of squares], ...] in texels, biggest first."""
    h = page.shape[0]
    rows, cols = h // cell, 256 // cell
    cand = np.zeros((rows, cols), bool)
    for r in range(rows):
        for c in range(cols):
            blk = page[r * cell:(r + 1) * cell, c * cell:(c + 1) * cell]
            if used[r * cell:(r + 1) * cell, c * cell:(c + 1) * cell].any():
                continue
            cand[r, c] = len(np.unique(blk)) >= 3 and float((blk == 0).mean()) < 0.9
    seen, out = np.zeros_like(cand), []
    for r in range(rows):
        for c in range(cols):
            if not cand[r, c] or seen[r, c]:
                continue
            stack, cells = [(r, c)], []
            seen[r, c] = True
            while stack:
                y, x = stack.pop()
                cells.append((y, x))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = y + dy, x + dx
                        if 0 <= ny < rows and 0 <= nx < cols and cand[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            stack.append((ny, nx))
            ys, xs = [y for y, _ in cells], [x for _, x in cells]
            out.append([min(xs) * cell, min(ys) * cell, (max(xs) + 1) * cell, (max(ys) + 1) * cell, len(cells)])
    return sorted(out, key=lambda r: -r[4])


def is_art(blk):
    """The unused-art test for one square: at least 3 colour numbers and under 90 % colour 0."""
    return len(np.unique(blk)) >= 3 and float((blk == 0).mean()) < 0.9


def used_art_everywhere(version):
    """Fingerprints of every art square (CELL x CELL colour numbers) that some polygon uses in ANY
    level set of this version. The same picture can also sit on another page or elsewhere on the
    page; identical pixels = identical fingerprint. Not recognised (the test errs towards
    'unused'): art moved by a distance that is not a multiple of CELL."""
    used = set()
    for d in glob.glob(f"work/viewers/textures/{version}/MAP*_0*"):
        m = json.load(open(os.path.join(d, "meta.json")))
        for k, rows in enumerate(m.get("used_squares", [])):
            page = np.array(Image.open(os.path.join(d, m["page_files"][k])))
            for r, bits in enumerate(rows):
                for c in range(256 // CELL):
                    blk = page[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL]
                    if bits >> c & 1 and is_art(blk):
                        used.add(hashlib.blake2b(blk.tobytes(), digest_size=12).digest())
    return used


def candidates(version):
    """Class every texture page of set 1 of each level and list the unused-art regions that can be
    trusted, i.e. those on pages where enough is decoded (10+ polygons, not an interface page).
    Classes: "interface" (INGAME*: drawn by the game's interface/effect code), "untouched" (no
    decoded polygon at all), "thin" (1-9 polygons), "covered" (10+ polygons; mesh faces, sector
    polygons and effect frames all count). Every textured face list is reached (CONFIRMED
    2026-12-01), so a thin page is not a decoding gap.
    For each region (and each whole thin/untouched page) the art squares that no polygon uses on
    this page are split into "same pixels used elsewhere" (an identical square is used in some
    level set of this version: a leftover, not unused content) and "no identical copy used"
    (shown by no decoded polygon anywhere: the candidates).
    Writes work/viewers/textures/VERSION/unused_candidates.tsv."""
    used_fp = used_art_everywhere(version)
    classes, rows = collections.Counter(), []
    for d in sorted(glob.glob(f"work/viewers/textures/{version}/MAP*_001"), key=lambda p: (len(p), p)):
        m = json.load(open(os.path.join(d, "meta.json")))
        if "polygons_per_page" not in m:
            continue
        lvl = os.path.basename(d).split("_")[0]
        for k, (nm, counts) in enumerate(zip(m["names"], m["polygons_per_page"])):
            mesh, sect, eff = (list(counts) + [0, 0, 0])[:3]
            name = (nm or {}).get("name", "?")
            if name.upper().startswith("INGAME"):
                c = "interface"
            elif mesh + sect + eff == 0:
                c = "untouched"
            elif mesh + sect + eff < 10:
                c = "thin"
            else:
                c = "covered"
            classes[c] += 1
            if c == "interface":
                continue
            page = np.array(Image.open(os.path.join(d, m["page_files"][k])))
            here = m.get("used_squares", [[]] * (k + 1))[k]

            def split(x0, y0, x1, y1):
                """(art squares unused here, of which an identical copy is used elsewhere, of which not)"""
                n = elsewhere = 0
                for r in range(y0 // CELL, y1 // CELL):
                    for cc in range(x0 // CELL, x1 // CELL):
                        if r < len(here) and here[r] >> cc & 1:
                            continue
                        blk = page[r * CELL:(r + 1) * CELL, cc * CELL:(cc + 1) * CELL]
                        if blk.shape != (CELL, CELL) or not is_art(blk):
                            continue
                        n += 1
                        elsewhere += hashlib.blake2b(blk.tobytes(), digest_size=12).digest() in used_fp
                return n, elsewhere, n - elsewhere

            base = (lvl, k, name, c, mesh, sect, eff, m["coverage_percent"][k])
            if c in ("untouched", "thin"):
                rows.append(base + ("whole page",) + split(0, 0, 256, page.shape[0]))
            else:
                for x0, y0, x1, y1, _ in m["unused_art_regions"][k]:
                    rows.append(base + (f"{x0}-{x1} x {y0}-{y1}",) + split(x0, y0, x1, y1))
    path = f"work/viewers/textures/{version}/unused_candidates.tsv"
    with open(path, "w", encoding="utf-8") as f:
        f.write("\t".join(["level", "page", "name", "class", "mesh_faces", "sector_polygons", "effect_frames",
                           "page_coloured_%", "region (u x v)", "art_squares_unused_here",
                           "same_pixels_used_elsewhere", "no_identical_copy_used"]) + "\n")
        for r in sorted(rows, key=lambda r: (-r[11], -r[9])):
            f.write("\t".join(str(x) for x in r) + "\n")
    cov = [r for r in rows if r[3] == "covered"]
    print(f"page classes (set 1 of each level): {dict(classes)}")
    print(f"candidate regions on covered pages: {len(cov)}: {sum(r[9] for r in cov)} art squares unused there, "
          f"{sum(r[10] for r in cov)} of them with the same pixels used elsewhere, "
          f"{sum(r[11] for r in cov)} with no identical copy used anywhere ({sum(1 for r in cov if r[11] >= 8)} "
          f"regions with 8+ such squares)")
    print("thin/untouched pages: " + ", ".join(f"{r[0]} {r[2]} ({r[3]}: {r[9]} art squares unused here, "
                                                f"{r[11]} with no identical copy used)" for r in rows if r[3] != "covered"))
    print(f"written: {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", choices=sorted(lev_tex.SOURCES))
    ap.add_argument("level", nargs="?")
    ap.add_argument("set", nargs="?", type=int, default=1)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--candidates", action="store_true", help="only class the pages and list candidates (after --all)")
    a = ap.parse_args()
    if a.candidates:
        candidates(a.version)
        return
    jobs = []
    if a.all:
        for d in sorted(glob.glob(f"work/viewers/textures/{a.version}/MAP*_0*")):
            lvl, ext = os.path.basename(d).split("_")
            jobs.append((lvl, {"001": 1, "005": 2, "009": 3}[ext]))
    else:
        jobs.append((a.level, a.set))
    totals = collections.Counter()
    for lvl, s in jobs:
        r = colour_level(a.version, lvl, s)
        if r is None:
            print(f"{lvl} set {s}: files missing")
            continue
        stats, cov, cov_mesh, regions = r
        totals.update(stats)
        n_reg = sum(len(x) for x in regions)
        big = [(k, reg) for k, regs in enumerate(regions) for reg in regs if reg[4] >= 4]
        print(f"{lvl} set {s}: mesh faces {stats['faces used']}, sector polygons {stats['sector polygons used']}; "
              f"coverage % meshes only {cov_mesh} -> with sectors {cov}; unused art regions {n_reg} "
              f"({len(big)} of 4+ squares: {', '.join(f'page {k} {reg[:4]}' for k, reg in big[:6])})")
    print("totals:", dict(sorted(totals.items())))
    if a.all:
        candidates(a.version)


if __name__ == "__main__":
    main()
