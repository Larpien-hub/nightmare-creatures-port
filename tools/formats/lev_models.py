#!/usr/bin/env python3
"""
lev_models.py - export every mesh of a level set for the model viewer.

Meshes (MY_ATM records, see docs/formats/level-data.md) are stored in their own local
space: body parts are modelled around their joint, and a scene node (MY_TREE) does not
store a fixed position - characters are assembled at run time from their animation (ANM),
which is not decoded yet. So this exports each mesh on its own, grouped by its owner
(hero, other characters/creatures, objects, directory tables), and the viewer can lay the
parts of one owner out side by side.

Per mesh: vertices (x, y, z as stored: PS1 axes, y points down), textured triangles ("tris")
and flat-coloured triangles ("flats"). Quads are split into two triangles (corners 0-1-2 and
1-3-2, the PS1 drawing order). Every textured triangle carries: page (index into the .001
name table / page files), palette (index into the .001 palettes, see lev_color.py), its three
texture coordinates and flags:
  1 = semi-transparent (primitive code bit 1)
  2 = texture coordinates span more than 200 pixels: genuinely large faces, 0.05 % of all
      (until 2026-12-01 lev_data.py misread every quad's 4th texture corner, which made 12 %
      of the faces look "wrapped"; see docs/formats/level-data.md)
Faces whose page or palette cannot be resolved are kept with page = -1.
Every flat triangle carries its three corners, the stored colour (r, g, b) and flags (bit 1 =
semi-transparent). Flat triangles whose vertex numbers lie outside their mesh are not
exported (one vertexless hero mesh uses numbers like 0x2903, which look like
"body part x 256 + vertex"; HYPOTHESIS, counted as "cross-part flat faces").

Also exported: the level's placed and animated objects (doors, gates, chains, crates ...): per object
its scene tree (parent, channel, joint offset, rest angles, mesh id per node; lev_anim.object_tree),
its animation if any (lev_anim.anim_dict) and its placement (OBJ +0x18 x, y, z with height = -y;
+0x20 angles orienting the root; +0x38/+0x3A its sectors). tools/viewers/models.html assembles and
plays them; tools/viewers/levels.html puts them in the level. Each object also carries "trigger":
what sets it in motion and what each of its states does (lev_triggers.level_triggers; null for
objects without a behaviour record); invisible trigger objects (no meshes) are exported too.
"trigger_characters" lists the characters taking part (position, wake sectors, links) and
"boss_block" the level's boss-routine object slots.

Output: work/viewers/models/VERSION/LEVEL_SET.json  (game data: local only, never published)

Usage:
  python -I tools/formats/lev_models.py VERSION LEVEL SET      e.g. win_iso MAP0 1
  python -I tools/formats/lev_models.py VERSION --all
"""
import argparse
import collections
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_anim  # noqa: E402
import lev_data  # noqa: E402
import lev_tex  # noqa: E402
import lev_triggers  # noqa: E402

CLUT_X0, CLUT_Y0 = 320, 0
EXT = {1: ("001", "003", "004"), 2: ("005", "007", "008"), 3: ("009", "011", "012")}


def owners(lv):
    """Map mesh offset -> owner label ("hero", "object 348" ...), using the same roots as the loader."""
    d, gd = lv.d, lv.gd
    found = {}

    def tree_atms(value):
        out, stack, seen = [], [lv.link(value)], set()
        while stack:
            n = stack.pop()
            while n is not None and n not in seen:
                seen.add(n)
                a = lv.link(struct.unpack_from("<I", d, n + 56)[0])
                if a is not None:
                    out.append(a)
                c = lv.link(struct.unpack_from("<I", d, n + 12)[0])
                if c is not None:
                    stack.append(c)
                n = lv.link(struct.unpack_from("<I", d, n + 4)[0])
        return out

    def claim(atms, label):
        for a in atms:
            found.setdefault(a, label)

    def perso(value, label):
        p = lv.link(value)
        if p is None:
            return
        for i in list(range(0x13, 0x43)) + list(range(0x99, 0x9E)):
            v = struct.unpack_from("<I", d, p + 4 * i)[0]
            if v:
                claim(tree_atms(v), label)

    g = lambda o: struct.unpack_from("<I", gd, o)[0]      # noqa: E731

    def typed(value, label):
        """label + the character's type with the program's name ("character 3: Zombie (type 4)")."""
        p = lv.link(value)
        if p is None or p + 0x388 >= len(d):
            return label
        a = lv.link(struct.unpack_from("<I", d, p + 0x40)[0])          # default animation (word 0x10)
        return f"{label}: {lev_data.type_label(d[p + 0x388])}" + \
            lev_data.played_type(d[a:a + 8] if a is not None else b"", d[p + 0x388])

    if g(0):
        perso(g(0), typed(g(0), "hero"))
    for k, o in enumerate(range(0x130, 0x1D4, 4)):
        if g(o):
            perso(g(o), typed(g(o), f"character {k}"))
    for k, o in enumerate(range(0x814, 0xDC0, 4)):
        v = g(o)
        if v and lv.link(v) is not None:
            ob = lv.link(v)
            if struct.unpack_from("<I", d, ob + 4)[0]:
                claim(tree_atms(struct.unpack_from("<I", d, ob + 4)[0]), f"object {k}")
    for k, o in enumerate(range(0x1D4, 0x694, 8)):
        if g(o):
            claim(tree_atms(g(o)), f"tree table {k}")
    for k, o in enumerate(range(0x64, 0x94, 4)):
        if g(o) and lv.link(g(o)) is not None:
            claim([lv.link(g(o))], f"mesh table {k}")
    return found


def export(version, level, set_no):
    src = lev_tex.SOURCES[version]
    ext = EXT[set_no]
    files = [glob.glob(f"{src}/MAP*/{level}.{e}") for e in ext]
    if not all(files):
        return None
    tex = open(files[0][0], "rb").read()
    info = lev_tex.parse(tex)
    n_pal = info["palette_count"]
    slot_to_page = {n["b"] & 0xFF: k for k, n in enumerate(info["names"]) if n["b"] & 0xFF}
    lv = lev_data.load_set(version, level, set_no)
    d = lv.d
    owner_of = owners(lv)
    by_mesh, flats_of = collections.defaultdict(list), collections.defaultdict(list)
    for f in lv.faces():
        by_mesh[f[1]].append(f)
    for f in lv.flats():
        flats_of[f[1]].append(f)

    meshes, stats = [], collections.Counter()
    for a in sorted(lv.atms):
        nv = d[a + 4]
        vp = lv.link(struct.unpack_from("<I", d, a + 8)[0])
        if not nv or vp is None:
            stats["meshes without vertices"] += 1
            stats["cross-part flat faces"] += len(flats_of.get(a, []))
            continue
        verts = [list(struct.unpack_from("<3h", d, vp + 8 * i)) for i in range(nv)]
        tris = []
        for kind, _, _, code, clut, tpage, uv, corners, _ in by_mesh.get(a, []):
            page = slot_to_page.get((tpage & 31) + 1, -1)
            n = 4 * ((clut >> 6) - CLUT_Y0) + ((clut & 63) * 16 - CLUT_X0) // 16
            pal = n if 0 <= n < n_pal else -1
            us, vs = [p[0] for p in uv], [p[1] for p in uv]
            flags = (1 if code & 2 else 0) | (2 if max(us) - min(us) > 200 or max(vs) - min(vs) > 200 else 0)
            parts = [(0, 1, 2)] if kind == "tri" else [(0, 1, 2), (1, 3, 2)]
            for i, j, k in parts:
                tris.append([corners[i], corners[j], corners[k], page, pal,
                             uv[i][0], uv[i][1], uv[j][0], uv[j][1], uv[k][0], uv[k][1], flags])
            stats["faces"] += 1
            stats["wrapped faces"] += bool(flags & 2)
            stats["unresolved faces"] += page < 0 or pal < 0
        flats = []
        for kind, _, _, code, rgb, _, corners, _ in flats_of.get(a, []):
            if any(not 0 <= v < nv for v in corners):
                stats["cross-part flat faces"] += 1
                continue
            parts = [(0, 1, 2)] if kind == "ftri" else [(0, 1, 2), (1, 3, 2)]
            for i, j, k in parts:
                flats.append([corners[i], corners[j], corners[k], *rgb, 1 if code & 2 else 0])
            stats["flat faces"] += 1
        meshes.append({"id": len(meshes), "offset": a, "owner": owner_of.get(a, "other"),
                       "vertices": verts, "tris": tris, "flats": flats})
        stats["meshes"] += 1
    # animated level objects (doors, gates, chains ...): the scene tree to assemble their meshes
    # and the animation that moves it (lev_anim.object_tree / anim_dict); the model viewer plays them
    mesh_id = {m["offset"]: m["id"] for m in meshes}
    trig = lev_triggers.level_triggers(lv)           # what sets each object in motion (lev_triggers.py)
    objects = []
    for k, o in enumerate(range(0x814, 0xDC0, 4)):
        ob = lv.link(struct.unpack_from("<I", lv.gd, o)[0])
        if ob is None:
            continue
        nodes, anim_at = lev_anim.object_tree(lv, ob)
        if not nodes and k not in trig["objects"]:   # invisible trigger objects are kept (no meshes)
            continue
        anim = lev_anim.anim_dict(lv, anim_at) if anim_at is not None else None
        # placement (set_obj_disp; CONFIRMED on the data): +0x18 x, y, z (s16; height = -y), +0x20
        # three angles that orient the root (always 0x4000, 0x4000, facing), +0x38 number and
        # +0x3A list of the sectors it stands in (none: a template the game places at run time)
        n_sec = struct.unpack_from("<H", d, ob + 0x38)[0]
        if anim is None and not n_sec:
            continue
        objects.append({"label": f"object {k}", "index": k, "anim": anim, "trigger": trig["objects"].get(k),
                        "pos": list(struct.unpack_from("<3h", d, ob + 0x18)),
                        "angles": list(struct.unpack_from("<3h", d, ob + 0x20)),
                        "sectors": list(struct.unpack_from(f"<{min(n_sec, 5)}H", d, ob + 0x3A)) if n_sec else [],
                        "nodes": [{"parent": n["parent"], "channel": n["channel"], "offset": n["offset"],
                                   "rest": n["rest"], "mesh": mesh_id.get(n["mesh"], -1)} for n in nodes]})
        stats["animated objects" if anim else "placed static objects"] += 1
        stats["objects with a behaviour record"] += k in trig["objects"]
    out = {"version": version, "level": level, "set": set_no, "texture_dir": f"{level}_{ext[0]}",
           "meshes": meshes, "objects": objects, "trigger_characters": list(trig["characters"].values()),
           "boss_block": trig["boss"], "stats": dict(stats)}
    os.makedirs(f"work/viewers/models/{version}", exist_ok=True)
    path = f"work/viewers/models/{version}/{level}_{ext[0]}.json"
    json.dump(out, open(path, "w"), separators=(",", ":"))
    return path, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", choices=sorted(lev_tex.SOURCES))
    ap.add_argument("level", nargs="?")
    ap.add_argument("set", nargs="?", type=int, default=1)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    jobs = []
    if a.all:
        for dd in sorted(glob.glob(f"work/viewers/textures/{a.version}/MAP*_0*")):
            lvl, e = os.path.basename(dd).split("_")
            jobs.append((lvl, {"001": 1, "005": 2, "009": 3}[e]))
    else:
        jobs.append((a.level, a.set))
    index = []
    for lvl, s in jobs:
        r = export(a.version, lvl, s)
        if r is None:
            print(f"{lvl} set {s}: files missing")
            continue
        path, stats = r
        index.append({"file": os.path.basename(path), "meshes": stats["meshes"], "faces": stats["faces"],
                      "flat_faces": stats["flat faces"]})
        print(f"{lvl} set {s}: {dict(stats)}")
    if a.all:
        json.dump(index, open(f"work/viewers/models/{a.version}/index.json", "w"))


if __name__ == "__main__":
    main()
