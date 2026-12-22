#!/usr/bin/env python3
"""
lev_diff.py - compare one level set between two versions, record by record, and say what differs.

Links (offset + 1) change whenever anything earlier in a file changes size, so they are never
compared; records are compared by their contents:

  header      the map header's start points (.004 +0x0C .. +0x2B)
  sectors     per sector number (lev_map.read_sectors), split into
                geometry    bounding box, outline, floor / ceiling heights, edge lengths and
                            directions, the vertices of floors, ceilings and walls
                properties  the sector flags and the type words (flag bits that changed are named)
                walls       which edges carry walls and how much wall data
                lighting    the shade values of floors, ceilings and walls
                texturing   texture slot and palette of each surface
  meshes      every mesh as a geometry fingerprint (vertices, face kinds, corners) and a texture
              fingerprint (codes, CLUT, TPAGE, texture coordinates, palette numbers, flat colours);
              the PS1 USA texture pages are packed differently, so its texture fingerprints differ
              even where the model is the same
  objects     the OBJ table (.003 0x814 + 4 x slot): position (+0x18 x, +0x1A height, +0x1C z),
              colour (+0x28), flags (+0x2C) and the geometry of the object's meshes; objects are
              matched between the versions by model and position, not by slot number
  characters  the hero and the Perso table (.003 0x130 ..): character type (byte 0x388) and model
  animations  the .003 animation directory: motion (key times, the angle triples of every channel at
              every key) and events (sound numbers compared by the sound's name in each version's bank)

Sector flag bits named so far: 0x800 = blocked for the hero (GT_TestCollHero treats it as a wall;
set at run time by object animation event 0x1F).

Usage:
  python -I tools/formats/lev_diff.py VERSION LEVEL SET [--against ps1_eur]   one set in detail
  python -I tools/formats/lev_diff.py VERSION --all [--against ps1_eur]       every set, one line each
"""
import argparse
import collections
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_data  # noqa: E402
import lev_anim  # noqa: E402
import lev_map  # noqa: E402
import lev_sound  # noqa: E402
from rs_unpack import rs_unpack  # noqa: E402

FLAG_NAMES = {0x800: "blocked"}


def fp(obj):
    return hashlib.blake2b(repr(obj).encode(), digest_size=8).hexdigest()


# ---------------------------------------------------------------- reading one version

class SetData:
    def __init__(self, version, level, set_no):
        self.lv = lev_data.load_set(version, level, set_no)
        files = lev_data.set_files(version, level, set_no)
        raw = open(files[1], "rb").read()
        self.d = rs_unpack(raw)[0] if lev_data.VERSION_RULES[version][0] else raw
        self.sectors = {s["i"]: s for s in lev_map.read_sectors(self.d)}
        bank = [p for lvl, s, p in lev_sound.bank_files(version) if lvl == level and s == set_no]
        self.sound_names = [x.name for x in lev_sound.Bank(bank[0]).sounds] if bank else []
        self.meshes = self._meshes()
        self.objects = self._objects()
        self.characters = self._characters()
        self.anims = self._anims()

    def u32(self, off):
        return struct.unpack_from("<I", self.lv.d, off)[0]

    def _meshes(self):
        lv, geo, tex = self.lv, collections.defaultdict(list), collections.defaultdict(list)
        for f in lv.faces():
            geo[f[1]].append((f[0], tuple(f[7])))
            tex[f[1]].append((f[3], f[4], f[5], tuple(map(tuple, f[6])), lv.palette_number(f[0], f[2])))
        for f in lv.flats():
            geo[f[1]].append((f[0], tuple(f[6])))
            tex[f[1]].append((f[3], f[4], f[5]))
        out = {}
        for a in lv.atms:
            n = lv.d[a + 4]
            vl = lv.link(self.u32(a + 8))
            verts = tuple(struct.unpack_from("<3h", lv.d, vl + 8 * i) for i in range(n)) if vl is not None else ()
            out[a] = (fp((verts, geo[a])), fp(tex[a]), len(geo[a]))
        return out

    def tree_meshes(self, value):
        lv, out, stack, seen = self.lv, [], [self.lv.link(value)], set()
        while stack:
            n = stack.pop()
            while n is not None and n not in seen:
                seen.add(n)
                a = lv.link(self.u32(n + 56))
                if a is not None:
                    out.append(a)
                c = lv.link(self.u32(n + 12))
                if c is not None:
                    stack.append(c)
                n = lv.link(self.u32(n + 4))
        return out

    def model(self, mesh_offsets):
        return fp(sorted(self.meshes[a][0] for a in mesh_offsets if a in self.meshes))

    def _objects(self):
        lv, out = self.lv, []
        for k in range(363):
            ob = lv.link(struct.unpack_from("<I", lv.gd, 0x814 + 4 * k)[0])
            if ob is None:
                continue
            x, y, z = struct.unpack_from("<3h", lv.d, ob + 0x18)
            tree = self.u32(ob + 4)
            meshes = self.tree_meshes(tree) if tree else []
            out.append({"slot": k, "pos": (x, y, z), "colour": self.u32(ob + 0x28), "flags": self.u32(ob + 0x2C),
                        "model": self.model(meshes), "faces": sum(self.meshes[a][2] for a in meshes if a in self.meshes)})
        return out

    def _characters(self):
        lv, out = self.lv, []
        roots = [(0, "hero")] + [(o, f"character {(o - 0x130) // 4}") for o in range(0x130, 0x1D4, 4)]
        for o, label in roots:
            p = lv.link(struct.unpack_from("<I", lv.gd, o)[0])
            if p is None:
                continue
            meshes = []
            for i in list(range(0x13, 0x43)) + list(range(0x99, 0x9E)):
                v = self.u32(p + 4 * i)
                if v:
                    meshes += self.tree_meshes(v)
            out.append({"label": label, "type": lv.d[p + 0x388], "model": self.model(set(meshes))})
        return out

    def _anims(self):
        """[(motion fingerprint, events fingerprint)]: motion = key times and every channel's angle
        triple at every key (lev_anim); events with sound numbers (types 1, 9, 62; objects 1, 2)
        are compared by the sound's name in this version's bank (the USA banks number differently)."""
        lv, d, out, seen = self.lv, self.lv.d, [], set()
        obj_anims = set()
        for k in range(363):
            ob = lv.link(struct.unpack_from("<I", lv.gd, 0x814 + 4 * k)[0])
            s = lv.link(self.u32(ob)) if ob is not None else None
            a = lv.link(self.u32(s + 0x14)) if s is not None else None
            if a is not None:
                obj_anims.add(a)
        for o in range(0xF00, 0x1200, 4):
            a = lv.link(struct.unpack_from("<I", lv.gd, o)[0])
            if a is None or a in seen:
                continue
            seen.add(a)
            anim = lev_anim.Anim(lv, a)
            try:
                motion = (anim.times, [anim.triples(k) for k in range(anim.keys)])
            except (struct.error, TypeError, IndexError):
                motion = ("unreadable", anim.keys, anim.channels)
            n_ev, ev = d[a + 10], lv.link(self.u32(a + 0x1C))
            events = []
            for i in range(n_ev if ev is not None else 0):
                t, time, value, extra = struct.unpack_from("<hhhh", d, ev + 8 * i)
                if t in ((1, 2) if a in obj_anims else (1, 9, 62)):   # sound events hold the number twice
                    value, extra = (self.sound_names[v - 1] if 0 < v <= len(self.sound_names) else v
                                    for v in (value, extra))
                events.append((t, time, value, extra))
            out.append((fp(motion), fp(events)))
        return out


# ---------------------------------------------------------------- comparing

def sector_parts(s):
    """A sector split into the parts compared separately. Surface quads are [a, b, c, d, texture
    coordinates, (slot, palette, list name)] and triangles [a, b, c, texture ...] (lev_map): their
    vertex numbers count as geometry, the rest as texturing."""
    surf = s.get("surfaces", [])

    def shape(f):
        quads = [q[:4] + ([q[-1]] if isinstance(q[-1], str) else []) for q in f.get("quads", [])]
        return (f["kind"], f.get("edge"), f.get("part"), f.get("grid"), f["verts"], f.get("sloped"),
                quads, [t[:3] for t in f.get("tris", [])])

    def texture(f):
        return (f.get("slot"), f.get("pal"), f.get("tex_bits10_11"),
                [[x for x in q[4:] if not isinstance(x, str)] for q in f.get("quads", [])],
                [t[3:] for t in f.get("tris", [])])
    return {
        "geometry": fp((s["box"], s["outline"], s.get("floor"), s.get("ceiling"), s.get("floor2"), s["edges"],
                        [(e["normal"], e["length"]) for e in s["edge_info"]], [shape(f) for f in surf])),
        "properties": (s["flags"], s["word1"], s["type1"], s["type2"]),
        "walls": fp([(e["bits"], e.get("wall_words")) for e in s["edge_info"]]),
        "lighting": fp([f.get("shade") for f in surf]),
        "texturing": fp([texture(f) for f in surf]),
    }


def flag_text(a, b):
    out = []
    for name, x in (("flags", a[0] ^ b[0]), ("word1", a[1] ^ b[1]), ("type1", a[2] ^ b[2]), ("type2", a[3] ^ b[3])):
        if x:
            bits = []
            for bit in range(32):
                if x >> bit & 1:
                    on = (b[("flags", "word1", "type1", "type2").index(name)] >> bit) & 1
                    bits.append(("+" if on else "-") + FLAG_NAMES.get(1 << bit, f"0x{1 << bit:X}"))
            out.append(f"{name} {' '.join(bits)}")
    return "; ".join(out)


def match_objects(A, B):
    """Pair objects of A and B: same model and position, then same model (moved), then same
    position (other model). Returns (pairs, only_A, only_B)."""
    rest_a, rest_b, pairs = list(A), list(B), []
    for key in (lambda o: (o["model"], o["pos"]), lambda o: o["model"], lambda o: o["pos"]):
        idx = collections.defaultdict(list)
        for o in rest_b:
            idx[key(o)].append(o)
        keep = []
        for o in rest_a:
            cands = idx.get(key(o))
            if cands:
                best = min(cands, key=lambda c: sum(abs(p - q) for p, q in zip(c["pos"], o["pos"])))
                cands.remove(best)
                rest_b.remove(best)
                pairs.append((o, best))
            else:
                keep.append(o)
        rest_a = keep
    return pairs, rest_a, rest_b


def compare(a, b):
    """Differences between two SetData as a dict of lists of text lines and a count summary."""
    out, count = collections.defaultdict(list), collections.Counter()
    ha, hb = struct.unpack_from("<8i", a.d, 0x0C), struct.unpack_from("<8i", b.d, 0x0C)
    if ha != hb:
        out["header"].append(f"start points {ha} -> {hb}")
        count["header"] += 1
    sa, sb = a.sectors, b.sectors
    for i in sorted(set(sa) - set(sb)):
        out["sectors"].append(f"sector {i} removed (box {sa[i]['box']})")
        count["sectors removed"] += 1
    for i in sorted(set(sb) - set(sa)):
        out["sectors"].append(f"sector {i} added (box {sb[i]['box']})")
        count["sectors added"] += 1
    for i in sorted(set(sa) & set(sb)):
        pa, pb = sector_parts(sa[i]), sector_parts(sb[i])
        changed = [k for k in pa if pa[k] != pb[k]]
        for k in changed:
            count[f"sectors: {k}"] += 1
        if changed and changed != ["texturing"]:
            extra = f" ({flag_text(pa['properties'], pb['properties'])})" if "properties" in changed else ""
            out["sectors"].append(f"sector {i} (box {sb[i]['box']}): {', '.join(changed)}{extra}")
    ma = collections.Counter(m[0] for m in a.meshes.values())
    mb = collections.Counter(m[0] for m in b.meshes.values())
    count["meshes only in A"] = sum((ma - mb).values())
    count["meshes only in B"] = sum((mb - ma).values())
    ga = {m[0]: m[1] for m in a.meshes.values()}
    gb = {m[0]: m[1] for m in b.meshes.values()}
    count["meshes: same geometry, other texturing"] = sum(1 for g in set(ga) & set(gb) if ga[g] != gb[g])
    pairs, oa, ob = match_objects(a.objects, b.objects)
    for x, y in pairs:
        what = []
        if x["pos"] != y["pos"]:
            what.append(f"moved {x['pos']} -> {y['pos']}")
        if x["model"] != y["model"]:
            what.append(f"other model ({x['faces']} -> {y['faces']} faces)")
        if x["colour"] != y["colour"]:
            what.append(f"colour {x['colour']:06X} -> {y['colour']:06X}")
        if x["flags"] != y["flags"]:
            what.append(f"flags {x['flags']:#x} -> {y['flags']:#x}")
        if what:
            out["objects"].append(f"object slot {x['slot']} / {y['slot']} at {y['pos']}: {'; '.join(what)}")
            count["objects changed"] += 1
    for o in oa:
        out["objects"].append(f"object slot {o['slot']} only in A, at {o['pos']} ({o['faces']} faces)")
    for o in ob:
        out["objects"].append(f"object slot {o['slot']} only in B, at {o['pos']} ({o['faces']} faces)")
    count["objects only in A"], count["objects only in B"] = len(oa), len(ob)
    ca = collections.Counter((c["type"], c["model"]) for c in a.characters)
    cb = collections.Counter((c["type"], c["model"]) for c in b.characters)
    for (t, m), k in (ca - cb).items():
        out["characters"].append(f"character type {t} (model {m[:6]}) x{k} only in A")
    for (t, m), k in (cb - ca).items():
        out["characters"].append(f"character type {t} (model {m[:6]}) x{k} only in B")
    count["characters differing"] = sum((ca - cb).values()) + sum((cb - ca).values())
    ma_, mb_ = collections.Counter(m for m, _ in a.anims), collections.Counter(m for m, _ in b.anims)
    count["animations: motion only in A"] = sum((ma_ - mb_).values())
    count["animations: motion only in B"] = sum((mb_ - ma_).values())
    ea, eb = collections.Counter(a.anims), collections.Counter(b.anims)
    same_motion_other_events = sum((ea - eb).values()) - count["animations: motion only in A"]
    count["animations: same motion, other events"] = max(0, same_motion_other_events)
    return out, +count


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version")
    ap.add_argument("level", nargs="?")
    ap.add_argument("set", nargs="?", type=int)
    ap.add_argument("--against", default="ps1_eur")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    if a.all:
        totals = collections.Counter()
        for i in range(22):
            for s in (1, 2, 3):
                if lev_data.set_files(a.against, f"MAP{i}", s) is None or lev_data.set_files(a.version, f"MAP{i}", s) is None:
                    continue
                _, count = compare(SetData(a.against, f"MAP{i}", s), SetData(a.version, f"MAP{i}", s))
                totals.update(count)
                print(f"MAP{i}/{s}: " + (", ".join(f"{k} {v}" for k, v in sorted(count.items())) or "identical"))
        print("TOTAL: " + ", ".join(f"{k} {v}" for k, v in sorted(totals.items())))
        return
    out, count = compare(SetData(a.against, a.level, a.set), SetData(a.version, a.level, a.set))
    print(f"{a.level} set {a.set}: A = {a.against}, B = {a.version}")
    print("summary: " + (", ".join(f"{k} {v}" for k, v in sorted(count.items())) or "identical"))
    for part in ("header", "sectors", "objects", "characters"):
        for line in out.get(part, [])[:60]:
            print(f"  [{part}] {line}")
        if len(out.get(part, [])) > 60:
            print(f"  [{part}] ... {len(out[part]) - 60} more")


if __name__ == "__main__":
    main()
