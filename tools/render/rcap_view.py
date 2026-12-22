"""Draw back a frame captured from the PC Direct3D renderer (patch render_capture) and put it
beside the game's own screenshot of the same frame.

Why: Phase 8 step 2 replaces the renderer under the engine's draw lists. Before writing a new
back end we check that the lists hold the whole frame: if a redraw of the captured lists matches
the screenshot, every polygon the game draws passes through them (docs/engine/renderer.md
section 8).

A capture RCAPnnnn.BIN (written by the proxy just before D3D_DrawFaceList):
  header  8 dwords: "NCPRCAP1", frame number, vertices, solid faces, see-through faces, lines,
          handle answers
  vertices    D3DTLVERTEX, 0x20 bytes: sx, sy, sz, rhw (floats), colour, specular (ARGB),
              tu, tv (floats)
  solid faces, see-through faces   0x14 bytes: texture handle, flags, (unknown), vertex count,
              first vertex; each face is a triangle fan
  lines       first vertex of each two-vertex line
  handle answers  9 longs each: handle, texture page, palette, u and v asked, base u, base v,
              size, blend mode (every D3D_GetHandle answer of that frame)
  video memory    (newer captures) the proxy's mirror of the PS1 video memory, 1024 x 512
              16-bit words, kept from the game's LoadTPage and LoadClut calls

Texturing (when the capture has the video memory), as the PS1 and the game's Direct3D set-up
do it: a handle names one tile (texture page word, palette word, base u, v, size 64 or 128); a
vertex's texel is u = tu x size + base u (v likewise), interpolated with perspective (rhw). The
page sits at x = (page & 0xF) x 64, y = (page >> 4 & 1) x 256, its colour depth in bits 7-8
(4, 8 or 16 bits); 4- and 8-bit texels index the palette at x = (palette & 0x3F) x 16,
y = palette >> 6. Colour 0x0000 is transparent. Texture x vertex colour / 255 (Direct3D's
modulate). Each PS1 blend mode gets its own variant of the texture (D3D_LOCAL_TEXT::preprocess,
CONFIRMED in code): -1 as loaded; 0 (half) alpha 0x80; 1 and 3 (add, add a quarter) unchanged,
the face is drawn adding; 2 (subtract) black with alpha = min(255, 2 x the brightest channel),
the game's stand-in for subtract (B35). Faces then blend with that alpha.

Face flags, as D3D_DrawFaceListPolygone reads them (CONFIRMED in code): (flags & 0x3E) == 0 a
plain face; flags & 0x14 drawn adding (source ONE + destination ONE, on cards that can add);
any other bit of 0x3E the card's alpha blend; 0x40 Gouraud shading, else flat (the fan's first
vertex colour).

The redraw: faces in the game's order (the solid list, then the see-through one), adding faces
added, alpha-blended ones at half strength (the texture's alpha is not known without textures),
no textures yet (--by-texture tints each face by its texture
handle instead, to show how the frame is split into textures). RCAPnnnn.TGA is the game's own
screenshot of the frame, taken just after drawing.

Usage:
  python -I tools/render/rcap_view.py CAPTURE.BIN [--by-texture] [--out PNG]
Output: PNG next to the capture (CAPTURE_view.png): screenshot left, redraw right.
"""
import argparse
import collections
import os
import struct
import sys

import numpy as np
from PIL import Image


def read_capture(path):
    d = open(path, "rb").read()
    assert d[:8] == b"NCPRCAP1", "not a render capture"
    frame, nv, nf, nt, nl, nh = struct.unpack_from("<6I", d, 8)
    at = 32
    v = np.frombuffer(d, dtype=np.dtype([("sx", "<f4"), ("sy", "<f4"), ("sz", "<f4"), ("rhw", "<f4"),
                                          ("color", "<u4"), ("spec", "<u4"), ("tu", "<f4"), ("tv", "<f4")]),
                      count=nv, offset=at)
    at += 0x20 * nv
    face = np.dtype([("handle", "<i4"), ("flags", "<u4"), ("x", "<u4"), ("count", "<u4"), ("first", "<u4")])
    solid = np.frombuffer(d, dtype=face, count=nf, offset=at)
    at += 0x14 * nf
    transp = np.frombuffer(d, dtype=face, count=nt, offset=at)
    at += 0x14 * nt
    lines = np.frombuffer(d, dtype="<u4", count=nl, offset=at)
    at += 4 * nl
    handles = [struct.unpack_from("<9i", d, at + 36 * i) for i in range(nh)]
    at += 36 * nh
    vram = None
    if len(d) - at >= 1024 * 512 * 2:
        vram = np.frombuffer(d, dtype="<u2", count=1024 * 512, offset=at).reshape(512, 1024)
    return {"frame": frame, "v": v, "solid": solid, "transp": transp, "lines": lines, "handles": handles,
            "vram": vram}


def texels(vram, tile, u, v):
    """RGB (n x 3) and alpha 0..1 (n) of texels u, v (int arrays) of a tile (page, palette, u0, v0,
    size, blend mode), as the game's Direct3D texture variant for that blend mode holds them."""
    page, clut, u0, v0, size, mode = tile
    u = np.clip(u, u0, u0 + size - 1)
    v = np.clip(v, v0, v0 + size - 1) & 255
    px, py, depth = (page & 0xF) * 64, ((page >> 4) & 1) * 256, (page >> 7) & 3
    cx, cy = (clut & 0x3F) * 16, (clut >> 6) & 511
    if depth == 0:
        w = vram[py + v, (px + (u >> 2)) & 1023]
        c = vram[cy, (cx + ((w >> ((u & 3) * 4)) & 15)) & 1023]
    elif depth == 1:
        w = vram[py + v, (px + (u >> 1)) & 1023]
        c = vram[cy, (cx + ((w >> ((u & 1) * 8)) & 255)) & 1023]
    else:
        c = vram[py + v, (px + u) & 1023]
    c = c.astype(np.int32)
    rgb = np.stack([(c & 31) << 3, ((c >> 5) & 31) << 3, ((c >> 10) & 31) << 3], axis=1).astype(np.float32)
    a = (c != 0).astype(np.float32)
    if mode == 0:
        a *= 128 / 255
    elif mode == 2:
        a = np.minimum(255, 2 * rgb.max(axis=1)) / 255 * a
        rgb[:] = 0
    return rgb, a


def tint(h):
    """A steady colour per texture handle."""
    x = (h * 2654435761) & 0xFFFFFFFF
    return np.array([64 + (x & 0x7F), 64 + ((x >> 8) & 0x7F), 64 + ((x >> 16) & 0x7F)], dtype=np.float32)


def draw_triangle(img, p, c, alpha=1.0, add=False, tex=None, alpha_blend=False):
    """Fill a screen triangle p (3 x 2) with colours c (3 x 3), blended in by alpha or added.
    tex: (vram, tile, uv (3 x 2 texture coordinates), rhw (3)) to texture it."""
    hgt, wid = img.shape[:2]
    x0, x1 = int(max(0, np.floor(p[:, 0].min()))), int(min(wid - 1, np.ceil(p[:, 0].max())))
    y0, y1 = int(max(0, np.floor(p[:, 1].min()))), int(min(hgt - 1, np.ceil(p[:, 1].max())))
    if x0 > x1 or y0 > y1:
        return
    (ax, ay), (bx, by), (cx, cy) = p
    den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(den) < 1e-9:
        return
    ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1].astype(np.float32) + 0.5
    w0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
    w1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
    w2 = 1 - w0 - w1
    m = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
    if not m.any():
        return
    col = w0[..., None] * c[0] + w1[..., None] * c[1] + w2[..., None] * c[2]
    region = img[y0:y1 + 1, x0:x1 + 1]
    col = col[m]
    if tex is not None:
        vram, tile, uv, rhw = tex
        a0, a1, a2 = w0[m] * rhw[0], w1[m] * rhw[1], w2[m] * rhw[2]
        q = a0 + a1 + a2
        tu = (a0 * uv[0, 0] + a1 * uv[1, 0] + a2 * uv[2, 0]) / q
        tv = (a0 * uv[0, 1] + a1 * uv[1, 1] + a2 * uv[2, 1]) / q
        size = tile[4]
        trgb, ta = texels(vram, tile, np.floor(tu * size).astype(np.int32) + tile[2],
                          np.floor(tv * size).astype(np.int32) + tile[3])
        col = trgb * col / 255.0
        keep = ta > 0
        sel = np.zeros_like(m)
        sel[m] = keep
        col, ta = col[keep], ta[keep]
        m = sel
        if add:
            region[m] = np.minimum(region[m] + col, 255)
        elif alpha_blend:
            region[m] = region[m] * (1 - ta[:, None]) + col * ta[:, None]
        else:
            region[m] = col
        return
    if add:
        region[m] = np.minimum(region[m] + col, 255)
    else:
        region[m] = region[m] * (1 - alpha) + col * alpha


def redraw(cap, by_texture=False, size=(640, 480), textured=True):
    img = np.zeros((size[1], size[0], 3), dtype=np.float32)
    v = cap["v"]
    tiles = {h[0]: (h[1], h[2], h[5], h[6], h[7], h[8]) for h in cap["handles"]}
    vram = cap["vram"] if textured and not by_texture else None
    rgb = np.stack([(v["color"] >> 16) & 255, (v["color"] >> 8) & 255, v["color"] & 255], axis=1).astype(np.float32)
    for faces in (cap["solid"], cap["transp"]):
        for f in faces:
            fl = int(f["flags"])
            add = bool(fl & 0x14)
            alpha = 0.5 if fl & 0x3E and not add and vram is None else 1.0
            tile = tiles.get(int(f["handle"])) if vram is not None else None
            idx = list(range(f["first"], f["first"] + f["count"]))
            for k in range(1, len(idx) - 1):
                tri = [idx[0], idx[k], idx[k + 1]]
                p = np.stack([v["sx"][tri], v["sy"][tri]], axis=1)
                c = rgb[tri] if fl & 0x40 else np.repeat(rgb[idx[0]][None], 3, axis=0)
                if by_texture and f["handle"] not in (0, -1):
                    c = c / 255.0 * tint(int(f["handle"])) * 2
                tex = None
                if tile is not None:
                    tex = (vram, tile, np.stack([v["tu"][tri], v["tv"][tri]], axis=1), v["rhw"][tri])
                draw_triangle(img, p, np.clip(c, 0, 255), alpha, add, tex, bool(fl & 0x3E) and not add)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def report(cap):
    out = []
    s, t = cap["solid"], cap["transp"]
    out.append(f"frame {cap['frame']}: {len(cap['v'])} vertices, {len(s)} solid faces, {len(t)} see-through, "
               f"{len(cap['lines'])} lines, {len(cap['handles'])} texture look-ups")
    known = {h[0] for h in cap["handles"]}
    for name, faces in (("solid", s), ("see-through", t)):
        if not len(faces):
            continue
        hs = collections.Counter(int(x) for x in faces["handle"])
        untextured = hs.get(0, 0) + hs.get(-1, 0)
        unknown = sum(n for h, n in hs.items() if h not in (0, -1) and h not in known)
        out.append(f"  {name}: {len(hs)} texture handles, {untextured} faces untextured, {unknown} faces with a "
                   f"handle not in this frame's look-ups; vertex counts "
                   f"{dict(sorted(collections.Counter(int(x) for x in faces['count']).items()))}; "
                   f"flags {dict(collections.Counter(hex(int(x)) for x in faces['flags']).most_common(6))}")
    pages = collections.Counter((h[1] & 0x1F, h[8]) for h in cap["handles"])
    out.append(f"  texture pages used (page, blend mode): {dict(sorted(pages.items()))}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("capture")
    ap.add_argument("--by-texture", action="store_true")
    ap.add_argument("--flat", action="store_true", help="no textures (vertex colours only)")
    ap.add_argument("--out")
    a = ap.parse_args()
    cap = read_capture(a.capture)
    print(report(cap))
    mine = redraw(cap, a.by_texture, textured=not a.flat)
    tga = os.path.splitext(a.capture)[0] + ".TGA"
    shot = Image.open(tga).convert("RGB") if os.path.exists(tga) else Image.new("RGB", mine.size)
    both = Image.new("RGB", (shot.width + mine.width, max(shot.height, mine.height)))
    both.paste(shot, (0, 0))
    both.paste(mine, (shot.width, 0))
    out = a.out or os.path.splitext(a.capture)[0] + ("_tex" if a.by_texture else "") + "_view.png"
    both.save(out)
    print("written", out)


if __name__ == "__main__":
    sys.exit(main())
