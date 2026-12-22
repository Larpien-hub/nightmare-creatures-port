#!/usr/bin/env python3
"""
lev_map.py - a level's architecture (its map sectors) as JSON plus a top-down picture.

The walls, floors and ceilings of a level are not stored as one mesh: .004 holds a pool of
3,072 SECTOR records (36 bytes each, after the map header), and the game builds the visible
sectors' polygons every frame (build_sector_walls / _first_floor / _second_floor /
_first_ceil). Format: docs/formats/map-sectors.md. In short:

  record +0x00 flags (0x4000 first floor, 0x1000 second floor, 0x2000 ceiling,
               0x100 second floor sloped, 0x200 ceiling sloped, 0x8000 free record)
         +0x04 bits 0-3 = number of outline edges (0 = free record)
         +0x0E..+0x14 bounding box (x min/max, z min/max), +0x18 4 flag bits per edge
         +0x1C -> outline: first corner, then per edge: end corner, normal, length
                  [+ wall data if the edge's flag bits are not 0]
         +0x20 -> heights / polygon blocks: [ceiling index, second-floor index,
                  first floor block (height, nv, ...)] then the ceiling and second-floor blocks
  polygon block: height, nv, nv vertices (x, z) or, when sloped, (x, z, -height),
                 triangle count, texture (bits 12-15 page slot, bits 0-9 palette), shade size,
                 nv shade bytes, triangles (a|b<<8, c, 3 texture coordinates),
                 quad count, quads (a|b<<8, c|d<<8, 4 texture coordinates)
  x is stored negated; this tool writes map coordinates: x, y = height (upwards), z.

  wall data (per outline edge with flag bits): up to 3 parts, each a vertex grid (columns =
                 start corner, points along the edge, end corner; rows = heights) plus free
                 vertices, shade bytes and four polygon lists (see wall_parts()).

Checks it prints: sectors read, the sector data chain, how many floor/ceiling polygon sets
cover exactly the outline's area, how many quads have texture coordinates that follow one flat
mapping (a test of the corner order), and for the walls: parts walked to exactly the stored
size, grid quads that follow the row/column pattern, free vertices in the edge's plane.

Output (game data, local only): work/viewers/maps/VERSION/LEVEL_EXT.json + .png, index.json
Usage:
  python -I tools/formats/lev_map.py VERSION LEVEL SET     e.g. win_iso MAP0 1
  python -I tools/formats/lev_map.py VERSION --all

The export also carries "light_levels" (the 10 grey light levels sector word 1 bits 9-16 name:
game data +0x57F8, the N64 structure file +0x1F4C) and "zone_hides" (per visibility zone 1-30,
word 1 bits 4-8, the zones hidden from it: the map header +0x30 + 8 * (zone - 1)), for every
version. docs/formats/map-sectors.md "Word 1".
  (VERSION n64_usa: the N64 level files from tools/formats/n64_rom.py extract, big-endian, one per
   level; their sectors get their PS1 numbers from the cartridge's own table (n64_sector_table),
   in MAP20 and MAP22, which have none, by matching outlines to PS1 Europe; unmatched = 10000 + record.
   N64 floors, second floors and ceilings have a 12-byte mapping record instead of texture
   coordinates; the export adds per surface "tile", "uv" (texels, the tile repeats), "tex_index"
   and "pal" (via the level's sector palette table, n64_texture_info; needs n64_tex.py export
   first). N64 walls keep the PS1 parts but texture them in groups (n64_wall_parts): the export
   writes one wall surface per group with "tile", "uv", "page" and "pal" like the floors.
   docs/formats/n64-textures.md)
"""
import argparse
import collections
import glob
import json
import os
import struct
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_data  # noqa: E402  (VERSION_RULES: which versions are RS-packed)
import lev_tex  # noqa: E402
from rs_unpack import rs_unpack  # noqa: E402

EXT = {1: ("001", "004"), 2: ("005", "008"), 3: ("009", "012")}
SCALE = 16          # world units per pixel in the top-down picture
F_FLOOR, F_FLOOR2, F_CEIL, F_SLOPE2, F_SLOPEC, F_FREE = 0x4000, 0x1000, 0x2000, 0x100, 0x200, 0x8000


class Data:
    """Reads 16- and 32-bit values; endian "<" (PC, PS1) or ">" (N64, whose level data is the same
    format stored big-endian, see n64_rom.py)."""
    def __init__(self, d, endian="<"):
        self.d, self.e = d, endian

    def h(self, o):
        return struct.unpack_from(self.e + "h", self.d, o)[0]

    def H(self, o):
        return struct.unpack_from(self.e + "H", self.d, o)[0]

    def I(self, o):
        return struct.unpack_from(self.e + "I", self.d, o)[0]


def uv_pair(v):
    return [v & 255, v >> 8]


def polygon_block(D, b, kind, sloped, height):
    """b = offset of the vertex count. Returns (surface or None, offset after the block)."""
    nv = D.H(b)
    if nv == 0:
        return None, b + 2
    w = 6 if sloped else 4
    verts = [[-D.h(b + 2 + w * j), -D.h(b + 6 + w * j) if sloped else height, D.h(b + 4 + w * j)]
             for j in range(nv)]
    p = b + 2 + w * nv
    nt, tex, skip = D.H(p), D.H(p + 2), D.H(p + 4)
    shade = list(D.d[p + 6:p + 6 + nv])
    t0 = p + 2 * (skip + 3)
    tris = []
    for t in range(nt):
        o = t0 + 10 * t
        ab = D.H(o)
        tris.append([ab & 255, ab >> 8, D.H(o + 2)] + sum((uv_pair(D.H(o + 4 + 2 * k)) for k in range(3)), []))
    q = t0 + 10 * nt
    nq = D.H(q)
    quads = []
    for t in range(nq):
        o = q + 2 + 12 * t
        ab, cd = D.H(o), D.H(o + 2)
        quads.append([ab & 255, ab >> 8, cd & 255, cd >> 8] + sum((uv_pair(D.H(o + 4 + 2 * k)) for k in range(4)), []))
    surf = {"kind": kind, "sloped": sloped, "slot": tex >> 12, "pal": tex & 0x3FF, "tex_bits10_11": (tex >> 10) & 3,
            "verts": verts, "shade": shade, "tris": tris, "quads": quads}
    end = q + 2 + 12 * nq
    if D.e == ">":
        # N64: no texture coordinates in the polygons; a 12-byte mapping record follows instead
        # (read by the floor/ceiling builders at RAM 0x80062D98 / 0x80063774 / 0x800640A8): t and s
        # of vertex 0 (texels), a byte, the tile/flag byte (tile = low 4 bits), and a 2 x 2 matrix
        # A B C D (s16): s = s0 + (dx A + dz B) / 4096, t = t0 + (dx C + dz D) / 4096, with dx, dz
        # = stored x and z relative to vertex 0 (the code scales by 1/64 into 10.6 fixed point).
        t0, s0, extra, flags = D.d[end:end + 4]
        A, B, C, Dm = (D.h(end + 4 + 2 * k) for k in range(4))
        x0, z0 = -verts[0][0], verts[0][2]
        surf["tex_index"] = tex & 0xFFF
        surf["n64"] = {"t0": t0, "s0": s0, "byte2": extra, "flags": flags, "matrix": [A, B, C, Dm]}
        surf["uv"] = [[round(s0 + ((-v[0] - x0) * A + (v[2] - z0) * B) / 4096, 3),
                       round(t0 + ((-v[0] - x0) * C + (v[2] - z0) * Dm) / 4096, 3)] for v in verts]
        end += 12
    return surf, end


def wall_parts(v, start, end, bits, endian="<"):
    """Decode the wall data of one outline edge.

    v = the edge record as s16 values (0-1 end corner, 2-3 normal, 4 length, 5 size, 6... parts),
    start/end = the edge's corners as stored (-x, z). Parts, stacked from the bottom: A = the lower
    wall (bit 1), B = the middle wall filling an opening (data if bit 2 or 8: bit 2 = standing, bit 8
    = the hero's blow breaks it, alone = broken), C = the upper wall (bit 4); docs/formats/
    map-sectors.md "Part roles". Each part: W (low byte = stepped rows - 1, 0x4000 extra top row,
    0x8000 extra bottom row), h1, h2, h3, step, npts, npts points along the edge, a vertex grid
    (rows x [start, points, end]) plus free vertices, shade bytes, then four polygon lists:
      G1: up to 2 groups (counts in low/high byte), header = texture rectangle (uvA, uvB),
          items = quad (a|b<<8, c|d<<8, texture word)
      G2: up to 2 groups, header = texture word, items = quad (a|b<<8, c|d<<8, uvA, uvB)
      K7: quads (a|b<<8, c|d<<8, texture word, uv0, uv1, uv2, uv3)
      K6: triangles (a|b<<8, c, texture word, uv0, uv1, uv2)
    Rectangle corners: 0 = (uA, vA), 1 = (uB, vA), 2 = (uA, vB), 3 = (uB, vB) (build_sector_walls).
    Returns a list of parts: {"part", "verts" (stored coordinates x, y, z with y = -height),
    "grid" (rows, cols), "shade", "quads": [a, b, c, d, uv0..uv3 (8 numbers), slot, pal, list name],
    "tris": [a, b, c, uv0..uv2 (6 numbers), slot, pal]}."""
    out = []
    s = 6
    for name, mask in (("A", 1), ("B", 10), ("C", 4)):
        if not bits & mask:
            continue
        w, h1, h2, h3, step, npts = v[s:s + 6]
        w &= 0xFFFF
        cols = [start] + [(v[s + 6 + 2 * j], v[s + 7 + 2 * j]) for j in range(npts)] + [end]
        rows = ([h1] if w & 0x4000 else []) + [(h2 if w & 0x4000 else h1) - k * step for k in range((w & 255) + 1)] + \
               ([h3] if w & 0x8000 else [])
        verts = [[x, y, z] for y in rows for (x, z) in cols]
        i = s + 6 + 2 * npts
        nfree = v[i]
        verts += [list(v[i + 1 + 3 * j:i + 4 + 3 * j]) for j in range(nfree)]
        i += 3 * nfree + 1
        n_shade = v[i]
        shade = list(struct.pack(f"{endian}{n_shade}h", *v[i + 1:i + 1 + n_shade]))[:len(verts)]
        i += 1 + n_shade
        quads, tris = [], []
        tex = lambda t: [(t & 0xFFFF) >> 12, t & 0x3FF]          # noqa: E731  page slot, palette
        rect = lambda a, b: uv_pair(a & 0xFFFF) + [b & 255, (a & 0xFFFF) >> 8] + [a & 255, (b & 0xFFFF) >> 8] + uv_pair(b & 0xFFFF)  # noqa: E731
        idx = lambda w1, w2: [w1 & 255, (w1 & 0xFFFF) >> 8, w2 & 255, (w2 & 0xFFFF) >> 8]  # noqa: E731
        g = v[i] & 0xFFFF
        i += 1
        for n in (g & 255, g >> 8):                               # G1 groups
            if n:
                ua, ub = v[i], v[i + 1]
                for t in range(n):
                    o = i + 2 + 3 * t
                    quads.append(idx(v[o], v[o + 1]) + rect(ua, ub) + tex(v[o + 2]) + ["G1"])
                i += 2 + 3 * n
        g = v[i] & 0xFFFF
        i += 1
        for n in (g & 255, g >> 8):                               # G2 groups
            if n:
                tw = v[i]
                for t in range(n):
                    o = i + 1 + 4 * t
                    quads.append(idx(v[o], v[o + 1]) + rect(v[o + 2], v[o + 3]) + tex(tw) + ["G2"])
                i += 1 + 4 * n
        n = v[i]
        i += 1
        for t in range(n):                                        # K7 quads
            o = i + 7 * t
            quads.append(idx(v[o], v[o + 1]) + sum((uv_pair(v[o + 3 + k] & 0xFFFF) for k in range(4)), []) + tex(v[o + 2]) + ["K7"])
        i += 7 * n
        n = v[i]
        i += 1
        for t in range(n):                                        # K6 triangles
            o = i + 6 * t
            tris.append([v[o] & 255, (v[o] & 0xFFFF) >> 8, v[o + 1] & 0xFFFF] +
                        sum((uv_pair(v[o + 3 + k] & 0xFFFF) for k in range(3)), []) + tex(v[o + 2]))
        i += 6 * n
        out.append({"part": name, "verts": verts, "grid": [len(rows), len(cols)], "shade": shade,
                    "quads": quads, "tris": tris})
        s = i
    return out, s


def n64_wall_parts(v, start, end, bits):
    """The N64 form of wall_parts (CONFIRMED: the N64 wall builder, RAM 0x800644EC, and every wall
    of the 22 levels against PS1 Europe; docs/formats/n64-textures.md "Walls"). The parts keep the
    PS1 layout up to the vertices; then:
      * the PS1's shade block holds the shade bytes (one per vertex) AND, right after them, a byte
        stream: the number of GROUPS, one more byte (open), then per group 9 bytes: its number of
        vertices, a vertex MASK (u32, little-endian: bit k = the part's vertex k belongs to the
        group, numbered in order; bit 31 = the group gets its own vertices per quad, meaning open),
        the sector palette table index (u16 little-endian, as on the floors), the page slot (the
        texture record's slot - 1) and the TILE (0-15) of that page;
      * G1: one count word, two unused words, then quads (a|b<<8, c|d<<8, group): no texture
        coordinates of their own; G2: always empty; K7: quads (a|b<<8, c|d<<8, group, 4 texture
        words); K6: triangles (a|b<<8, c, group, 3 texture words). Vertex numbers count within the
        group's mask. A texture word holds s / 2 (low byte) and t / 2 (high byte), signed, texels of
        the 64 x 64 tile, which repeats. K7 and K6 write their corners into the group's shared
        vertices and every face of the group draws with them (G1 quads too); corners never
        disagree in the data. Quads split into (a, b, c) and (b, d, c) as on the PS1.
    Returns (parts, end): per part {"part", "verts", "grid", "shade", "groups"}, each group {"slot",
    "tex_index", "tile", "own", "verts" (the part's vertex numbers), "uv" ([s, t] texels per group
    vertex, None if no face gives it), "tris" (group vertex numbers)}."""
    s8 = lambda b: b - 256 if b > 127 else b                  # noqa: E731
    out = []
    s = 6
    for name, mask in (("A", 1), ("B", 10), ("C", 4)):
        if not bits & mask:
            continue
        w, h1, h2, h3, step, npts = v[s:s + 6]
        w &= 0xFFFF
        cols = [start] + [(v[s + 6 + 2 * j], v[s + 7 + 2 * j]) for j in range(npts)] + [end]
        rows = ([h1] if w & 0x4000 else []) + [(h2 if w & 0x4000 else h1) - k * step for k in range((w & 255) + 1)] + \
               ([h3] if w & 0x8000 else [])
        verts = [[x, y, z] for y in rows for (x, z) in cols]
        i = s + 6 + 2 * npts
        nfree = v[i]
        verts += [list(v[i + 1 + 3 * j:i + 4 + 3 * j]) for j in range(nfree)]
        i += 3 * nfree + 1
        n_shade = v[i]
        blk = struct.pack(f">{n_shade}h", *v[i + 1:i + 1 + n_shade])
        i += 1 + n_shade
        nv = len(verts)
        shade = list(blk[:nv])
        groups, p = [], nv + 2
        for _ in range(blk[nv] if len(blk) > nv else 0):
            if p + 9 > len(blk):                               # (3 parts of MAP0 and MAP7 end early)
                break
            m = int.from_bytes(blk[p + 1:p + 5], "little")
            groups.append({"slot": blk[p + 7], "tex_index": int.from_bytes(blk[p + 5:p + 7], "little"), "tile": blk[p + 8],
                           "own": bool(m >> 31), "verts": [b for b in range(31) if m >> b & 1], "faces": []})
            p += 9
        idx4 = lambda a, b: [a & 255, (a & 0xFFFF) >> 8, b & 255, (b & 0xFFFF) >> 8]   # noqa: E731
        g = v[i] & 0xFFFF
        i += 1
        if g:                                                   # G1: one count, two unused words, quads
            for t in range(g):
                o = i + 2 + 3 * t
                groups[v[o + 2]]["faces"].append((idx4(v[o], v[o + 1]), None)) if 0 <= v[o + 2] < len(groups) else None
            i += 2 + 3 * g
        g = v[i] & 0xFFFF                                       # G2: always empty on the N64
        i += 1
        for n in (g & 255, g >> 8):
            if n:
                i += 1 + 4 * n
        n = v[i]
        i += 1
        for t in range(n):                                      # K7
            o = i + 7 * t
            if 0 <= v[o + 2] < len(groups):
                groups[v[o + 2]]["faces"].append((idx4(v[o], v[o + 1]), [v[o + 3 + c] & 0xFFFF for c in range(4)]))
        i += 7 * n
        n = v[i]
        i += 1
        for t in range(n):                                      # K6
            o = i + 6 * t
            if 0 <= v[o + 2] < len(groups):
                groups[v[o + 2]]["faces"].append(([v[o] & 255, (v[o] & 0xFFFF) >> 8, v[o + 1] & 0xFFFF],
                                                  [v[o + 3 + c] & 0xFFFF for c in range(3)]))
        i += 6 * n
        for gr in groups:
            uv = [None] * len(gr["verts"])
            tris = []
            for corners, words in gr["faces"]:                  # K7 before K6, as the builder writes them
                if words:
                    for c, wd in zip(corners, words):
                        if c < len(uv):
                            uv[c] = [2 * s8(wd & 255), 2 * s8(wd >> 8)]
            for corners, _ in gr["faces"]:
                if max(corners) >= len(uv):
                    continue
                if len(corners) == 4:
                    a, b, c, d = corners
                    tris += [[a, b, c], [b, d, c]]
                else:
                    tris.append(corners)
            gr["uv"], gr["tris"] = uv, tris
            del gr["faces"]
        out.append({"part": name, "verts": verts, "grid": [len(rows), len(cols)], "shade": shade, "groups": groups})
        s = i
    return out, s


def read_sectors(d, endian="<"):
    """All real sectors (records with outline edges) of an unpacked .004 (endian ">" for the N64,
    whose list holds only the real records, so "i" is the record number there, not the PS1's)."""
    D = Data(d, endian)
    n = D.I(4)
    pool = (D.I(8) + 0x16) * 0x10
    out = []
    for i in range(n):
        c = pool + 36 * i
        flags, word1 = D.I(c), D.I(c + 4)
        n_edges = word1 & 15
        if n_edges == 0:
            continue
        edge_bits = D.I(c + 0x18)
        x0, x1, z0, z1 = struct.unpack_from(endian + "4h", d, c + 0x0E)
        p = pool + D.I(c + 0x1C)
        outline = [[-D.h(p), D.h(p + 2)]]
        edges = []
        q = p + 4
        walls = []
        for k in range(n_edges):
            nib = (edge_bits >> (4 * k)) & 15 if k < 8 else 0
            outline.append([-D.h(q), D.h(q + 2)])
            e = {"normal": [D.h(q + 4), D.h(q + 6)], "length": D.h(q + 8), "bits": nib}
            if nib:
                size = D.h(q + 10)
                e["wall_words"] = size
                v = list(struct.unpack_from(f"{endian}{5 + size}h", d, q)) + [0] * 8
                start, end = (-outline[k][0], outline[k][1]), (D.h(q), D.h(q + 2))
                if endian == ">":                         # the N64's own wall texturing (n64_wall_parts)
                    parts, stop = n64_wall_parts(v, start, end, nib)
                    for wp in parts:
                        for gr in wp["groups"]:
                            walls.append({"kind": "wall", "edge": k, "part": wp["part"], "grid": wp["grid"],
                                          "n64": {"slot": gr["slot"], "own": gr["own"]}, "slot": gr["slot"],
                                          "tex_index": gr["tex_index"], "tile": gr["tile"],
                                          "verts": [[-wp["verts"][j][0], -wp["verts"][j][1], wp["verts"][j][2]] for j in gr["verts"]],
                                          "shade": [wp["shade"][j] if j < len(wp["shade"]) else 128 for j in gr["verts"]],
                                          "uv": [u if u is not None else [0, 0] for u in gr["uv"]],
                                          "uv_missing": sum(u is None for u in gr["uv"]), "tris": gr["tris"], "quads": []})
                else:
                    parts, stop = wall_parts(v, start, end, nib, endian)
                    for wp in parts:
                        walls.append({"kind": "wall", "edge": k, "part": wp["part"], "grid": wp["grid"], "shade": wp["shade"],
                                      "verts": [[-x, -y, z] for x, y, z in wp["verts"]],
                                      "quads": wp["quads"], "tris": wp["tris"]})
                e["wall_walk_exact"] = stop == 5 + size
                q += 2 * (5 + size)
            else:
                q += 10
            edges.append(e)
        f = pool + D.I(c + 0x20)
        rec = {"i": i, "flags": flags, "word1": word1, "edges": n_edges, "type1": (word1 >> 9) & 15, "type2": (word1 >> 13) & 15,
               "box": [x0, x1, z0, z1], "outline": outline[:-1], "edge_info": edges, "surfaces": [],
               "data": [p, None], "outline_ends_at_heights": q == f}
        if f + 4 > len(d):                    # (N64 MAP2: the last sector's heights are not in the file)
            rec["heights_missing"] = True
            rec["data"][1] = f
            rec["surfaces"] += walls
            out.append(rec)
            continue
        i_ceil, i_floor2 = D.h(f), D.h(f + 2)
        end = f + 4
        if flags & F_FLOOR:
            rec["floor"] = D.h(f + 4)
            s, end = polygon_block(D, f + 6, "floor", False, rec["floor"])
            if s:
                rec["surfaces"].append(s)
        for kind, idx, flag, slope in (("ceiling", i_ceil, F_CEIL, F_SLOPEC), ("floor2", i_floor2, F_FLOOR2, F_SLOPE2)):
            if flags & flag:
                b = f + 2 * idx
                rec[kind] = D.h(b)
                s, e = polygon_block(D, b + 2, kind, bool(flags & slope), rec[kind])
                end = max(end, e)
                if s:
                    rec["surfaces"].append(s)
        rec["data"][1] = end
        rec["surfaces"] += walls
        out.append(rec)
    return out


def wall_checks(s, st):
    """Checks of one sector's walls (see checks())."""
    o = s["outline"]
    for w in s["surfaces"]:
        if w["kind"] != "wall":
            continue
        if "uv" in w:                                         # an N64 wall group (n64_wall_parts)
            st["N64 wall groups"] += 1
            st["N64 wall groups with their own vertices per quad (mask bit 31)"] += w["n64"]["own"]
            st["N64 wall triangles"] += len(w["tris"])
            st["N64 wall group vertices without texture coordinates"] += w["uv_missing"]
            continue
        st["wall parts"] += 1
        (x0, z0), (x1, z1) = o[w["edge"]], o[(w["edge"] + 1) % len(o)]
        ln = max(((x1 - x0) ** 2 + (z1 - z0) ** 2) ** 0.5, 1e-9)
        dx, dz = (x1 - x0) / ln, (z1 - z0) / ln
        rows, cols = w["grid"]
        for x, y, z in w["verts"][rows * cols:]:
            st["free wall vertices"] += 1
            st["free wall vertices in the edge's plane"] += abs((x - x0) * dz - (z - z0) * dx) <= 2
        plane = [((x - x0) * dx + (z - z0) * dz, y) for x, y, z in w["verts"]]   # (along the edge, height)
        for q in w["quads"]:
            st[f"wall quads {q[-1]}"] += 1
            if q[-1] in ("G1", "G2"):
                a, b, c, d = q[:4]
                g = rows * cols
                on_grid = max(a, b, c, d) < g and a // cols == b // cols and c // cols == d // cols and \
                    a % cols == c % cols and b % cols == d % cols
                st[f"wall quads {q[-1]} on the grid (row/column pattern)"] += on_grid
            else:
                pa, pb, pc, pd = (plane[k] for k in q[:4])
                det = (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pc[0] - pa[0]) * (pb[1] - pa[1])
                if det == 0:
                    continue
                st["wall quads K7 tested"] += 1
                ok = True
                for comp in (0, 1):
                    ua, ub, uc, ud = q[4 + comp], q[6 + comp], q[8 + comp], q[10 + comp]
                    s1 = ((ub - ua) * (pc[1] - pa[1]) - (uc - ua) * (pb[1] - pa[1])) / det
                    s2 = ((uc - ua) * (pb[0] - pa[0]) - (ub - ua) * (pc[0] - pa[0])) / det
                    ok &= abs(ua + s1 * (pd[0] - pa[0]) + s2 * (pd[1] - pa[1]) - ud) <= 2
                st["wall quads K7 with one flat texture mapping"] += ok
        st["wall triangles"] += len(w["tris"])


def area2(pts):
    return abs(sum(pts[j][0] * pts[(j + 1) % len(pts)][-1] - pts[(j + 1) % len(pts)][0] * pts[j][-1]
                   for j in range(len(pts)))) / 2


def checks(secs):
    """Structural checks; returns a Counter."""
    st = collections.Counter()
    spans = sorted(tuple(s["data"]) for s in secs)
    st["sectors"] = len(secs)
    st["sector data chained exactly"] = sum(a[1] == b[0] for a, b in zip(spans, spans[1:]))
    st["outline ends where heights begin"] = sum(s["outline_ends_at_heights"] for s in secs)
    for s in secs:
        wall_checks(s, st)
        st["edges with wall data"] += sum(1 for e in s["edge_info"] if e["bits"])
        st["edges whose wall data is walked exactly"] += sum(1 for e in s["edge_info"] if e.get("wall_walk_exact"))
        outline_area = area2(s["outline"])
        for f in s["surfaces"]:
            if f["kind"] == "wall":
                continue
            v = [[x, z] for x, _, z in f["verts"]]
            a = sum(area2([v[t[0]], v[t[1]], v[t[2]]]) for t in f["tris"]) + \
                sum(area2([v[t[0]], v[t[1]], v[t[2]]]) + area2([v[t[1]], v[t[3]], v[t[2]]]) for t in f["quads"])
            st[f"{f['kind']}s"] += 1
            st[f"{f['kind']}s covering exactly the outline area"] += abs(a - outline_area) <= max(2, outline_area * 0.001)
            if f["tex_bits10_11"]:
                st["texture field bits 10-11 set"] += 1
            for t in f["quads"]:
                # flat mapping test: the affine map (x, z) -> (u, v) of corners 0, 1, 2 must predict corner 3
                (xa, _, za), (xb, _, zb), (xc, _, zc), (xd, _, zd) = (f["verts"][k] for k in t[:4])
                det = (xb - xa) * (zc - za) - (xc - xa) * (zb - za)
                if det == 0:
                    continue
                st["quads tested"] += 1
                ok = True
                for comp in (0, 1):
                    ua, ub, uc, ud = t[4 + comp], t[6 + comp], t[8 + comp], t[10 + comp]
                    s1 = ((ub - ua) * (zc - za) - (uc - ua) * (zb - za)) / det
                    s2 = ((uc - ua) * (xb - xa) - (ub - ua) * (xc - xa)) / det
                    ok &= abs(ua + s1 * (xd - xa) + s2 * (zd - za) - ud) <= 2
                st["quads with one flat texture mapping"] += ok
    return st


def n64_sector_table(level):
    """N64 record -> PS1 sector number, from the cartridge's own table: the file two after the
    level's sector grid (its second V4.0 file) holds 3,072 big-endian u16, one per PS1 sector
    number: the N64 record, or 3072 = none. CONFIRMED: it agrees with every outline match in the
    21 levels that have it, and names the 73 sectors whose outline the N64 changed. None for MAP20
    and MAP22 (no such table) or when the cartridge is not extracted (n64_rom.py extract)."""
    try:
        levels = json.load(open(os.path.join("work", "n64_usa", "levels.json")))
    except OSError:
        return None
    e = levels.get(level[3:])
    if not e or "second_v4" not in e:
        return None
    path = os.path.join("work", "n64_usa", "files", f"{e['second_v4'] + 2:04d}.bin")
    if not os.path.exists(path) or os.path.getsize(path) != 6144:
        return None
    table = struct.unpack(">3072H", open(path, "rb").read())
    return {rec: ps1 for ps1, rec in enumerate(table) if rec != 3072}


def n64_numbering(level, secs):
    """N64 levels list only the real sectors, so their record number is not the PS1 sector number.
    Give each N64 sector its PS1 number from the cartridge's table (n64_sector_table); where a
    level has none, the number of the PS1 Europe sector with the same outline (in order); sectors
    with neither get 10000 + their record number."""
    table = n64_sector_table(level)
    if table:
        for s in secs:
            s["n64_record"] = s["i"]
            s["i"] = table.get(s["i"], 10000 + s["i"])
        return
    f = glob.glob(f"{lev_tex.SOURCES['ps1_eur']}/MAP*/{level}.004")
    if not f:
        return
    by_shape = collections.defaultdict(list)
    for p in read_sectors(open(f[0], "rb").read()):
        by_shape[json.dumps(p["outline"])].append(p["i"])
    for s in secs:
        twins = by_shape.get(json.dumps(s["outline"]))
        s["n64_record"] = s["i"]
        s["i"] = twins.pop(0) if twins else 10000 + s["i"]


def n64_light_levels(level):
    """The N64 level's 10 light levels (sector word 1 bits 9-16 name them): u32 grey colours in its
    structure file at +0x1F4C, read by the N64 floor code (RAM 0x8000A944: the character's colour,
    Perso +0x324). CONFIRMED: equal to the PC's game data +0x57F8 in all 22 levels that both have.
    None without the cartridge."""
    try:
        import n64_models
        data = n64_models.N64Data()
        gd = data.file(data.rom.levels()[int(level[3:])]["sets"][0][2])
    except (OSError, KeyError, ValueError):
        return None
    return [struct.unpack_from(">I", gd, 0x1F4C + 4 * t)[0] & 0xFF for t in range(10)]


def n64_texture_info(level):
    """For an N64 level: (page record's slot -> index in its texture-page list, sector palette index ->
    index in its palette list). The pages and palettes are those of n64_tex.py export (needed
    first); the sector palette table is the file game_data +0x1250 links to (+0x124C entries, u16
    global palette numbers, 0xFFFF = none), which the loader converts to the level's palette list
    (RAM 0x80065930). Returns ({}, None) without the cartridge or the texture export."""
    meta_path = os.path.join("work", "viewers", "textures", "n64_usa", f"{level}_001", "meta.json")
    if not os.path.exists(meta_path):
        return {}, None
    meta = json.load(open(meta_path))
    try:
        import n64_models
        import n64_tex
        data = n64_models.N64Data()
        tex = n64_tex.N64Textures(data.rom)
    except OSError:
        return {}, None
    gd = data.file(tex.levels[int(level[3:])]["sets"][0][2])
    count = struct.unpack_from(">I", gd, 0x124C)[0]
    table_at = data.link(struct.unpack_from(">I", gd, 0x1250)[0])
    rank = {g: k for k, g in enumerate(meta["palette_global_numbers"])}
    table = []
    if table_at:
        td = data.file(table_at[0])
        for i in range(count):
            g = struct.unpack_from(">H", td, table_at[1] + 2 * i)[0]
            table.append(rank.get(g, -1) if g != 0xFFFF else -1)
    # the sector slot is the tile-table index = the page record's slot - 1 (loader RAM 0x8005FA24),
    # so key by the record's slot: the caller looks up sector slot + 1
    return {n["b"] - 1: k for k, n in enumerate(meta["names"])}, table


def export(version, level, set_no):
    if version == "n64_usa":                 # n64_rom.py extract: one big-endian level file per level
        f = [f"work/n64_usa/levels/{level}.004"] if os.path.exists(f"work/n64_usa/levels/{level}.004") else []
        endian = ">"
    else:
        src = lev_tex.SOURCES[version]
        f = glob.glob(f"{src}/MAP*/{level}.{EXT[set_no][1]}")
        endian = "<"
    if not f:
        return None, None
    raw = open(f[0], "rb").read()
    d = rs_unpack(raw)[0] if version != "n64_usa" and lev_data.VERSION_RULES[version][0] else raw   # RS: PC, PS1 Japan
    if d[:4] != b"V4.0":
        return {"error": f"not a V4.0 level file (starts {d[:4]!r})"}, None
    secs = read_sectors(d, endian)
    st = checks(secs)
    if version == "n64_usa":
        n64_numbering(level, secs)
    texture_dir = f"{level}_{EXT[set_no][0]}" if version != "n64_usa" else f"{level}_001"
    slot_pages, n64_palettes = {}, None
    tf = glob.glob(f"{src}/MAP*/{level}.{EXT[set_no][0]}") if version != "n64_usa" else []
    if tf:
        info = lev_tex.parse(open(tf[0], "rb").read())
        slot_pages = {nm["b"] & 0xFF: k for k, nm in enumerate(info["names"]) if nm["b"] & 0xFF}
    if version == "n64_usa":
        slot_pages, n64_palettes = n64_texture_info(level)
    for s in secs:
        del s["data"], s["outline_ends_at_heights"]
        for e in s["edge_info"]:
            e.pop("wall_walk_exact", None)
        for sf in s["surfaces"]:
            if sf["kind"] == "wall" and "uv" in sf:   # N64 wall group: page, palette and tile as on the floors
                sf["page"] = slot_pages.get(sf["slot"] + 1, -1)
                sf["pal"] = n64_palettes[sf["tex_index"]] if n64_palettes and sf["tex_index"] < len(n64_palettes) else -1
                st["N64 wall groups without a page or palette"] += sf["page"] < 0 or sf["pal"] < 0
                sf.pop("uv_missing", None)
                continue
            if sf["kind"] == "wall":                  # per polygon: slot -> page
                for poly in sf["quads"]:
                    poly[12] = slot_pages.get(poly[12] + 1, -1)
                    st["wall polygons without a texture page"] += poly[12] < 0
                for poly in sf["tris"]:
                    poly[9] = slot_pages.get(poly[9] + 1, -1)
                    st["wall polygons without a texture page"] += poly[9] < 0
                continue
            sf["page"] = slot_pages.get(sf["slot"] + 1, -1)
            st["surfaces without a texture page"] += sf["page"] < 0
            if n64_palettes is not None and "n64" in sf:
                sf["pal"] = n64_palettes[sf["tex_index"]] if sf["tex_index"] < len(n64_palettes) else -1
                sf["tile"] = sf["n64"]["flags"] & 15
                st["N64 surfaces without a palette"] += sf["pal"] < 0
    start = list(struct.unpack_from(endian + "2i", d, 0x0C))
    camera = list(struct.unpack_from(endian + "2i", d, 0x14))
    xs = [x for s in secs for x, z in s["outline"]]
    zs = [z for s in secs for x, z in s["outline"]]
    ext = [min(xs), max(xs), min(zs), max(zs)] if secs else [0, 1, 0, 1]
    floors = [s.get("floor", s.get("floor2")) for s in secs if "floor" in s or "floor2" in s] or [0]
    lo, hi = min(floors), max(floors)
    w, h = (ext[1] - ext[0]) // SCALE + 1, (ext[3] - ext[2]) // SCALE + 1
    img = Image.new("RGB", (w, h), (20, 20, 24))
    dr = ImageDraw.Draw(img)
    to_px = lambda x, z: ((x - ext[0]) / SCALE, (z - ext[2]) / SCALE)  # noqa: E731
    for s in sorted(secs, key=lambda s: s.get("floor", s.get("floor2", lo - 1))):
        pts = [to_px(x, z) for x, z in s["outline"]]
        hgt = s.get("floor", s.get("floor2"))
        if hgt is None:
            col = (90, 40, 40)                       # sector without floors (walls only)
        else:
            g = int(70 + 170 * (hgt - lo) / max(hi - lo, 1))
            col = (g, g, int(g * 0.85)) if "floor" in s else (int(g * 0.8), int(g * 0.9), g)
        dr.polygon(pts, fill=col)
    for s in secs:                                    # edges: light = carries wall data
        pts = [to_px(x, z) for x, z in s["outline"]]
        for k, e in enumerate(s["edge_info"]):
            dr.line([pts[k], pts[(k + 1) % len(pts)]], fill=(235, 200, 120) if e["bits"] else (45, 45, 55))
    sx, sz = to_px(*start)
    dr.ellipse([sx - 4, sz - 4, sx + 4, sz + 4], fill=(230, 80, 60))
    name = f"{level}_{EXT[set_no][1]}"
    os.makedirs(f"work/viewers/maps/{version}", exist_ok=True)
    img.save(f"work/viewers/maps/{version}/{name}.png")
    # sector word 1 tables (docs/formats/map-sectors.md "Word 1"): per visibility zone 1-30 the zones hidden
    # from it, in the map header at +0x30 + 8 * (zone - 1) (4 x u16; the PC/PS1 code reads an equal copy in
    # game data +0x581C + 8 * zone, the N64 code the header itself), and the light levels the floor types
    # name (u32 grey colours, 0x80 = neutral): game data +0x57F8 on PC/PS1, the N64 structure file +0x1F4C
    hides = {}
    for z in range(1, 31):
        lst = struct.unpack_from(endian + "4H", d, 0x30 + 8 * (z - 1))
        if any(lst):
            hides[z] = [y for y in lst if 0 < y < 31]
    light = None
    try:
        if version == "n64_usa":
            light = n64_light_levels(level)
        else:
            gd = lev_data.load_set(version, level, set_no).gd
            light = [struct.unpack_from("<I", gd, 0x57F8 + 4 * t)[0] & 0xFF for t in range(10)]
    except Exception:                                 # noqa: BLE001  (no game data for this set)
        pass
    out = {"version": version, "level": level, "set": set_no, "start": start, "camera": camera, "extent": ext,
           "scale": SCALE, "floor_range": [lo, hi], "image": f"{name}.png", "texture_dir": texture_dir,
           "light_levels": light, "zone_hides": hides, "sectors": secs}
    json.dump(out, open(f"work/viewers/maps/{version}/{name}.json", "w"), separators=(",", ":"))
    return out, st


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", choices=sorted(lev_tex.SOURCES) + ["n64_usa"])
    ap.add_argument("level", nargs="?")
    ap.add_argument("set", nargs="?", type=int, default=1)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    jobs = []
    if a.all and a.version == "n64_usa":
        for f in sorted(glob.glob("work/n64_usa/levels/MAP*.004"), key=lambda p: (len(p), p)):
            jobs.append((os.path.basename(f).split(".")[0].upper(), 1))
    elif a.all:
        for f in sorted(glob.glob(f"{lev_tex.SOURCES[a.version]}/MAP*/MAP*.0*"), key=lambda p: (len(p), p)):
            e = f[-3:]
            if e in ("004", "008", "012"):
                jobs.append((os.path.basename(f).split(".")[0].upper(), {"004": 1, "008": 2, "012": 3}[e]))
    else:
        jobs.append((a.level, a.set))
    index, total = [], collections.Counter()
    for lvl, s in jobs:
        r, st = export(a.version, lvl, s)
        if r is None or "error" in r:
            print(f"{lvl} set {s}: {r and r['error'] or 'missing'}")
            continue
        index.append({"file": f"{lvl}_{EXT[s][1]}.json", "sectors": len(r["sectors"]), "extent": r["extent"]})
        total.update(st)
        print(f"{lvl} set {s}: {st['sectors']} sectors, {st['floors']} floors, {st['ceilings']} ceilings, "
              f"{st['floor2s']} second floors, start {r['start']}")
    if a.all:
        json.dump(index, open(f"work/viewers/maps/{a.version}/index.json", "w"))
    print("checks:", dict(sorted(total.items())))


if __name__ == "__main__":
    main()
