#!/usr/bin/env python3
"""
sectors.py - WRITE map sectors (the walls, floors and ceilings of a level) in the engine's own
format, for new level content (Phase 5 task 4: the recreated Manche Tube level).

The format is decoded in docs/formats/map-sectors.md (all CONFIRMED there); this module is the
writer that goes with the reader tools/formats/lev_map.py. In short:

* A level has a fixed pool of 3,072 sector records of 36 bytes (.004, right after the map header).
  A record holds flags, "word 1" (number of outline edges, light levels, map-screen lines), the
  centre, the bounding box, the bounding radius, 4 wall bits per edge and two offsets (counted
  from the start of the records) to the sector's data: the outline with wall data, then the
  height block with the floor, second floor and ceiling polygons. Free records: flags 0x8000.
* A wall belongs to the sector on its high side: a solid block (no floor, no ceiling) carries a
  lower wall (part A) on each edge that faces a walkway; a sector whose ceiling is lower than its
  neighbour's carries an upper wall (part C) above its ceiling (read from MAP1, every edge type
  counted: docs/formats/map-sectors.md, "Part roles").
* The game finds sectors through a lookup grid (64 x 64 squares of 512 units); each square lists
  the sectors near it. We list every sector whose box, grown by 32 units, touches the square:
  that reproduces the original lists or a superset of them in every square of four levels tested.
* Values copied from the release's data (checked by tools on all 22 levels, 2026-12-13):
  the bounding radius (record +0x16) is the box's half diagonal, rounded (26,027 of 26,433
  sectors; it lets the ray test GT_IsNewWallInter skip sectors); record +0x08 is always 0;
  the winding of every floor quad is the opposite of every ceiling quad; wall quads run along
  the edge, top row first; edge normals are outward unit vectors in plain coordinates (4.12).

This first version writes rectangular sectors only (enough for a tunnel built on a 256-unit grid).
Heights grow upwards; x is plain (the writer stores -x where the format wants it).

Classes:
  Surface(height, tex, tile_fn, shade_fn)   a flat floor or ceiling
  WallPart(part, top, bottom, tile_fn)      part "A" (lower wall) or "C" (upper wall)
  Sector(x0, z0, x1, z1, ...)                rectangle; edges 0 west, 1 north (z1), 2 east, 3 south
  build(sectors, base) -> (records, data)    records = 3,072 x 36 bytes; data = the data blob,
                                             offsets counted from the records' start + base
  build_grid(sectors) -> bytes               the lookup-grid record ("V4.0", 4,096 offsets, lists)
"""
import math
import struct

POOL = 3072
F_FREE, F_FLOOR, F_CEIL = 0x8000, 0x4000, 0x2000
TILE = 128            # units per texture tile side (64 texels at 2 units per texel, as the release)


class Surface:
    """A flat floor or ceiling. tile_fn(x, z) -> (slot, palette, tu, tv) picks the 64 x 64 tile for
    the quad whose lower corner is (x, z); shade_fn(x, z, height) -> 0..255 (128 = full light)."""

    def __init__(self, height, tile_fn, shade_fn):
        self.height, self.tile_fn, self.shade_fn = height, tile_fn, shade_fn


class WallPart:
    """One part of an edge's wall. tile_fn(column, row, u_units, height) -> (slot, palette, tu, tv)."""

    def __init__(self, part, top, bottom, tile_fn, shade_fn):
        assert part in ("A", "C") and top > bottom
        self.part, self.top, self.bottom, self.tile_fn, self.shade_fn = part, top, bottom, tile_fn, shade_fn


class Sector:
    def __init__(self, x0, z0, x1, z1, floor=None, ceiling=None, flags=0, light=0, walls=None):
        assert x1 > x0 and z1 > z0
        self.x0, self.z0, self.x1, self.z1 = x0, z0, x1, z1
        self.floor, self.ceiling = floor, ceiling
        self.flags, self.light = flags, light
        self.walls = walls or {}          # edge number -> [WallPart, ...] (bottom part first)

    def corners(self):
        """Outline corners in order: (x0, z0) (x0, z1) (x1, z1) (x1, z0) (as the release's
        rectangles; edge k runs from corner k to corner k + 1)."""
        return [(self.x0, self.z0), (self.x0, self.z1), (self.x1, self.z1), (self.x1, self.z0)]


def _s16(*v):
    return struct.pack(f"<{len(v)}h", *[int(x) for x in v])


def _uv(u, v):
    return (int(u) & 255) | ((int(v) & 255) << 8)


def _wall_part(p, start, end):
    """The s16 words of one wall part on the edge start -> end (plain coordinates)."""
    span = p.top - p.bottom
    full = span // TILE
    rest = span - full * TILE
    w = full                                   # stepped rows - 1 (rows at top, top - 128, ...)
    heights = [p.top - k * TILE for k in range(full + 1)]
    if rest:
        w |= 0x8000                            # an extra bottom row at h3
        heights.append(p.bottom)
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    ncol = max(1, round(length / TILE))
    cols = [(start[0] + (end[0] - start[0]) * k / ncol, start[1] + (end[1] - start[1]) * k / ncol)
            for k in range(ncol + 1)]
    words = [w, -p.top, -p.top, -p.bottom, -TILE, ncol - 1]
    for x, z in cols[1:-1]:
        words += [-round(x), round(z)]
    words.append(0)                            # no free vertices
    shade = bytes(max(0, min(255, int(p.shade_fn(x, z, h)))) for h in heights for (x, z) in cols)
    if len(shade) & 1:
        shade += b"\0"
    words.append(len(shade) // 2)
    words += list(struct.unpack(f"<{len(shade) // 2}h", shade))
    words.append(0)                            # G1: no groups
    nc = len(cols)
    quads = []                                 # (texture word, a, b, c, d, uvA, uvB)
    for r in range(len(heights) - 1):
        hgt = heights[r] - heights[r + 1]
        for c in range(ncol):
            slot, pal, tu, tv = p.tile_fn(c, r, c * length / ncol, heights[r])
            ua, va = tu * 64, tv * 64
            ub, vb = ua + 63, va + max(1, round(63 * hgt / TILE))
            a, b = r * nc + c, r * nc + c + 1
            quads.append(((slot << 12) | pal, a, b, a + nc, b + nc, _uv(ua, va), _uv(ub, vb)))
    texs = sorted({q[0] for q in quads})
    if len(texs) <= 2:                         # G2: up to two groups of one texture each
        groups = [[q for q in quads if q[0] == t] for t in texs]
        cnt = len(groups[0]) | ((len(groups[1]) << 8) if len(groups) > 1 else 0)
        assert all(len(g) < 256 for g in groups)
        words.append(cnt)
        for g in groups:
            words.append(g[0][0] - 0x10000 if g[0][0] >= 0x8000 else g[0][0])
            for _, a, b, c, d, uva, uvb in g:
                words += [a | (b << 8), c | (d << 8), uva, uvb]
        words += [0, 0]                        # K7, K6: none
    else:                                      # K7: one texture word per quad
        words += [0, len(quads)]
        for t, a, b, c, d, uva, uvb in quads:
            u0, v0, u1, v1 = uva & 255, uva >> 8, uvb & 255, uvb >> 8
            words += [a | (b << 8), c | (d << 8), t, _uv(u0, v0), _uv(u1, v0), _uv(u0, v1), _uv(u1, v1)]
        words.append(0)
    return [x - 0x10000 if x >= 0x8000 else x for x in words]


def _poly_block(surf, x0, z0, x1, z1, ceiling):
    """A flat polygon block: height, vertex count, vertices, triangles (none), quads."""
    xs = sorted({x0, x1} | set(range(x0 - x0 % TILE + TILE, x1, TILE)))
    zs = sorted({z0, z1} | set(range(z0 - z0 % TILE + TILE, z1, TILE)))
    nx = len(xs)
    verts = [(x, z) for z in zs for x in xs]
    out = _s16(surf.height, len(verts))
    for x, z in verts:
        out += _s16(-x, z)
    quads = []
    texs = set()
    for iz in range(len(zs) - 1):
        for ix in range(nx - 1):
            xa, xb, za, zb = xs[ix], xs[ix + 1], zs[iz], zs[iz + 1]
            slot, pal, tu, tv = surf.tile_fn(xa, za)
            texs.add((slot, pal))
            fu = lambda x: tu * 64 + round(63 * ((x - xa) / TILE if xb - xa == TILE else (x - xa) / (xb - xa)))  # noqa: E731
            fv = lambda z: tv * 64 + round(63 * ((z - za) / TILE if zb - za == TILE else (z - za) / (zb - za)))  # noqa: E731
            i = lambda x, z: zs.index(z) * nx + xs.index(x)  # noqa: E731
            if not ceiling:
                cs = [(xb, zb), (xa, zb), (xb, za), (xa, za)]
            else:
                cs = [(xa, zb), (xb, zb), (xa, za), (xb, za)]
            quads.append([i(*c) for c in cs] + [_uv(fu(c[0]), fv(c[1])) for c in cs])
    assert len(texs) == 1, "one texture per floor/ceiling block (the format has one texture word)"
    slot, pal = texs.pop()
    shade = bytes(max(0, min(255, int(surf.shade_fn(x, z, surf.height)))) for x, z in verts)
    if len(shade) & 1:
        shade += b"\0"
    out += _s16(0) + struct.pack("<HH", (slot << 12) | pal, len(shade) // 2) + shade
    out += struct.pack("<H", len(quads))
    for a, b, c, d, *uv in quads:
        out += struct.pack("<6H", a | (b << 8), c | (d << 8), *uv)
    return out


def _sector_data(s):
    """(outline bytes, heights bytes, edge bits, map lines) of one sector."""
    cs = s.corners()
    out = _s16(-cs[0][0], cs[0][1])
    bits = 0
    lines = 0
    for k in range(4):
        a, b = cs[k], cs[(k + 1) % 4]
        dx, dz = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dz)
        out += _s16(-b[0], b[1], round(-dz / ln * 4096), round(dx / ln * 4096), round(ln))
        parts = s.walls.get(k, [])
        if parts:
            nib = 0
            words = []
            for p in sorted(parts, key=lambda p: "ABC".index(p.part)):
                nib |= {"A": 1, "C": 4}[p.part]
                words += _wall_part(p, a, b)
            out += _s16(len(words) + 1, *words)
            bits |= nib << (4 * k)
            lines |= 1 << k
    blocks = []
    pos = 2                                    # index (in s16) after h[0], h[1]
    floor = b""
    if s.floor:
        floor = _poly_block(s.floor, s.x0, s.z0, s.x1, s.z1, False)
        pos += len(floor) // 2
    ceil = b""
    i_ceil = pos
    if s.ceiling:
        ceil = _poly_block(s.ceiling, s.x0, s.z0, s.x1, s.z1, True)
        pos += len(ceil) // 2
    heights = _s16(i_ceil, pos) + floor + ceil  # h[0] ceiling block, h[1] second floor (none: next free)
    if not s.ceiling:
        heights = _s16(pos, pos) + floor
    return out, heights, bits, lines


def build(sectors, base):
    """Records (3,072 x 36 bytes) and the data blob. base = the data blob's offset counted from the
    start of the records (the offsets stored in the records are base + position in the blob)."""
    assert len(sectors) <= POOL
    recs = bytearray()
    data = bytearray()
    for s in sectors:
        outline, heights, bits, lines = _sector_data(s)
        o_out = base + len(data)
        data += outline
        o_h = base + len(data)
        data += heights
        flags = s.flags | (F_FLOOR if s.floor else 0) | (F_CEIL if s.ceiling else 0)
        word1 = 4 | ((s.light & 15) << 9) | ((s.light & 15) << 13) | (lines << 23)
        xc, zc = (s.x0 + s.x1) // 2, (s.z0 + s.z1) // 2
        rad = round(max(math.hypot(x - xc, z - zc) for x, z in s.corners()))
        recs += struct.pack("<IIH7hIII", flags, word1, 0, -xc, zc, s.x0, s.x1, s.z0, s.z1, rad, bits, o_out, o_h)
    free = struct.pack("<I", F_FREE) + bytes(24) + struct.pack("<II", base, base)
    recs += free * (POOL - len(sectors))
    assert len(recs) == POOL * 36
    return bytes(recs), bytes(data)


def build_grid(sectors, margin=32):
    """The lookup-grid record: "V4.0", 4,096 u16 offsets (from the end of "V4.0"), the lists."""
    squares = {}
    for i, s in enumerate(sectors):
        for gx in range(max(0, (s.x0 - margin) // 512), min(63, (s.x1 + margin) // 512) + 1):
            for gz in range(max(0, (s.z0 - margin) // 512), min(63, (s.z1 + margin) // 512) + 1):
                squares.setdefault(gx + 64 * gz, []).append(i)
    lists = bytearray(b"\xff\xff")             # the shared empty list
    offs = [8192] * 4096
    for sq in sorted(squares):
        offs[sq] = 8192 + len(lists)
        lists += struct.pack(f"<{len(squares[sq])}H", *squares[sq]) + b"\xff\xff"
    assert 8192 + len(lists) < 65536
    return b"V4.0" + struct.pack("<4096H", *offs) + bytes(lists)
