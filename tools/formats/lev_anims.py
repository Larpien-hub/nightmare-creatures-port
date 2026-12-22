#!/usr/bin/env python3
"""
lev_anims.py - export skeletons and animations of a level set for the skeleton viewer.

Per character (the hero at .003 offset 0 and the Perso table 0x130-0x1D4):
  nodes: channel k (word 0x13 + k of the Perso), parent channel, joint offset (+0x10 s16 x3),
         rest angles (+0x40 s32 x3)
  anims: indices of the level's animations whose channel count equals the character's
         default animation (Perso +0x40)
Per animation (directory table .003 0xF00-0x1200): its stored name (+0x00, "P00MAR00"), key
times, easing bytes (two per key segment), events ([type, time, value, extra]; type 0 = the
planted body part the viewer walks with) and, per key, the (x, y, z) angle triple of every
channel (indices resolved through the ANM triple table).
Formulas and sources: tools/formats/lev_anim.py, docs/formats/animation.md.

Output: work/viewers/anims/VERSION/LEVEL_SET.json (game data: local only, never published)

Usage:
  python -I tools/formats/lev_anims.py VERSION LEVEL SET      e.g. win_iso MAP0 1
  python -I tools/formats/lev_anims.py VERSION --all
"""
import argparse
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_anim  # noqa: E402
import lev_data  # noqa: E402
import lev_tex  # noqa: E402

EXT = {1: ("003", "004"), 2: ("007", "008"), 3: ("011", "012")}


def export(version, level, set_no):
    src = lev_tex.SOURCES[version]
    files = [glob.glob(f"{src}/MAP*/{level}.{e}") for e in EXT[set_no]]
    if not all(files):
        return None
    lv = lev_data.load_set(version, level, set_no)
    d, gd = lv.d, lv.gd

    anims, anim_index = [], {}
    for o in range(0xF00, 0x1200, 4):
        off = lv.link(struct.unpack_from("<I", gd, o)[0])
        if off is None or off in anim_index:
            continue
        a = lev_anim.Anim(lv, off)
        if not a.keys or a.table is None or any(k is None for k in a.key_links):
            continue
        ease_at = lv.link(struct.unpack_from("<I", d, off + 0x20)[0])
        anim_index[off] = len(anims)
        n_ev, ev_at = d[off + 10], lv.link(struct.unpack_from("<I", d, off + 0x1C)[0])
        events = [list(struct.unpack_from("<4h", d, ev_at + 8 * i)) for i in range(n_ev)] if ev_at is not None else []
        name = d[off:off + 8].split(b"\0")[0]
        anims.append({"slot": (o - 0xF00) // 4,
                      "name": name.decode("latin-1") if name and all(32 <= c < 127 for c in name) else "",
                      "channels": a.channels, "times": a.times,
                      "ease": list(d[ease_at:ease_at + 2 * a.keys]) if ease_at is not None else [],
                      "events": events,              # [type, time, value, extra]: 0 = reference body part
                      "keys": [[list(t) for t in a.triples(k)] for k in range(a.keys)]})

    characters, seen = [], set()
    roots = [(0, "hero")] + [(o, f"character {(o - 0x130) // 4}") for o in range(0x130, 0x1D4, 4)]
    for o, label in roots:
        p = lv.link(struct.unpack_from("<I", gd, o)[0])
        if p is None or p in seen:
            continue
        seen.add(p)
        a = lv.link(struct.unpack_from("<I", d, p + 0x40)[0])     # default animation: whose motion it is
        label = f"{label}: {lev_data.type_label(d[p + 0x388])}" + \
            lev_data.played_type(d[a:a + 8] if a is not None else b"", d[p + 0x388])
        nodes, parent = lev_anim.skeleton(lv, p)
        chan = {n: k for k, n in enumerate(nodes) if n is not None}
        default = lv.link(struct.unpack_from("<I", d, p + 0x40)[0])
        # channel count from the default animation; characters without one (Perso +0x40 empty)
        # are matched by skeleton size (22- and 28-node skeletons <-> 22/28-channel animations)
        n_chan = d[default + 0x0B] if default is not None else len(chan)
        out_nodes = []
        for k, n in enumerate(nodes):
            if n is None:
                continue
            out_nodes.append({"k": k, "parent": chan.get(parent.get(n), -1),
                              "offset": list(struct.unpack_from("<3h", d, n + 0x10)),
                              "rest": list(struct.unpack_from("<3i", d, n + 0x40))})
        characters.append({"label": label, "perso": p, "nodes": out_nodes, "channels": n_chan,
                           "default_anim": anim_index.get(default, -1),
                           "anims": [i for i, a in enumerate(anims) if a["channels"] == n_chan and n_chan]})
    out = {"version": version, "level": level, "set": set_no, "characters": characters, "anims": anims}
    os.makedirs(f"work/viewers/anims/{version}", exist_ok=True)
    path = f"work/viewers/anims/{version}/{level}_{EXT[set_no][0]}.json"
    json.dump(out, open(path, "w"), separators=(",", ":"))
    return path, len(characters), len(anims)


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
        path, nc, na = r
        index.append({"file": os.path.basename(path), "characters": nc, "anims": na})
        print(f"{lvl} set {s}: {nc} characters, {na} animations")
    if a.all:
        json.dump(index, open(f"work/viewers/anims/{a.version}/index.json", "w"))


if __name__ == "__main__":
    main()
