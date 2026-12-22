#!/usr/bin/env python3
"""
model_compare.py - pair every N64 mesh with its PS1 counterpart and say what changed.

WHY PS1 JAPAN. The N64 levels descend from the Japanese PS1 data (docs/formats/n64.md), and
Japan's meshes are the PC's and Europe's (docs/FEATURE_MATRIX.md "Models"). So "the N64 against
PS1 Japan" also answers "what does the N64 have that our PC base lacks".

INPUT: the model exports of both versions (run these first):
  python -I tools/formats/lev_models.py ps1_jpn --all   ->  work/viewers/models/ps1_jpn/MAPk_001.json
  python -I tools/formats/n64_models.py export          ->  work/viewers/models/n64_usa/MAPk_001.json
Both label each mesh with its owner, found the same way in the level's directory: "hero: ...",
"character k: name (type t)", "object k", "mesh table k", "tree table k". Set 1 (the first hero,
Ignatius) is compared: on both machines it holds the whole level (characters, objects, tables).

PAIRING (by the level's structure first, by shape only as a last resort):
  1. Owners: the hero with the hero; characters by CREATURE: the same slot and creature (name
     or type number) first, then the same creature in another slot (MAP15: the N64 moved the
     Snake from slot 1 to slot 0), never two different creatures (a slot holding another
     creature is only reported); mesh table k with k, tree table k with k. Objects by
     PLACEMENT, because the N64 renumbered the objects of seven levels: the same position and
     facing (or within 16 units with the same facing). TEMPLATES (object slots 320 and up: items
     and effects the game places at run time; the PS1 has 43 slots, the N64 46) by shape: from
     slot 327 on, N64 slot k holds what PS1 slot k + 1 holds, and the N64's last slots are new, so
     numbers cannot be trusted; each N64 slot takes the PS1 slot whose meshes match best (cost
     below 0.5; a tiny preference for close slot numbers settles identical duplicates). Other
     objects without a placement: by number.
  2. Inside two paired objects whose scene trees have the same number of nodes: node by node.
     Otherwise: greedy by shape cost (below), so body parts find their counterparts in any order.
  3. Meshes still alone in both versions: paired across owners when their shapes clearly match
     (cost below 0.25), marked "by shape".
  Meshes left over are listed as "only N64" / "only PS1", with "copy_of" when the other version
  has a mesh with exactly the same positions elsewhere in the level (an extra copy of an
  existing model, not a new model).

SHAPE COST between meshes A and B: the mean distance from each position of one to the nearest
position of the other, both ways, divided by the PS1 mesh's radius (its farthest vertex from its
origin), plus 0.02 per position of difference in count. 0 = identical.

CATEGORIES (positions compared as sets, so the N64's extra vertices along texture seams do not
count; "positions" = distinct x, y, z):
  same        identical positions
  moved       the same positions shifted by one constant offset
  mirrored    the same positions with x negated
  trimmed     the N64 keeps a strict subset of the PS1 positions (vertices dropped)
  extended    the N64 has every PS1 position plus more
  nudged      same count, every position within 4 units of the other version's nearest one
  reshaped    otherwise, sharing at least 30 % of positions
  different   sharing less than 30 %
Per pair also: triangle counts (textured and flat; quads count as two triangles in both
exports), the largest distance from an N64 position to the PS1 shape and back, the radius.

FACES (the positions can be identical while the faces differ):
  Both exports write a quad as two triangles in a row, split along different diagonals (PS1: 0-1-2
  and 1-3-2 of its zig-zag order; N64: 0-1-2 and 0-2-3 round the edge), so faces are not compared as
  triangles. Each version's faces are first grouped into SURFACES (two consecutive triangles of the
  same kind sharing an edge = one quad). A face EXISTS in the other version when its three corners
  are corners of one surface there (a quad matches either split). N64 positions within 4 units of
  a PS1 position are moved onto it first, so nudged meshes compare face by face.
  Per pair: "faces" = same / fewer / more / changed (faces missing on the N64, new on the N64, both)
  / none on N64 (the N64 mesh has no faces at all) / not exported (an N64 cross-part mesh, see
  n64_models.py); the face numbers of both lists (index in tris + flats, for the viewer); faces
  flat-coloured on one machine and textured on the other; BACK faces: faces pointing against the
  N64 surface on the same corners (a second copy for the other side of a surface).
  An N64 cross-part mesh (faces not exported) is never paired by shape alone (step 3).

OUTPUT (game-derived numbers only; local, never published):
  work/viewers/models/compare/MAPk.json   pairs and unpaired meshes of level k, for the viewer
                                          tools/viewers/model_compare.html (side by side)
  work/viewers/models/compare/index.json  counts per level and category
  and a summary on screen: categories by owner kind, faces by owner kind, the pairs that lost the
  most faces and the pairs whose positions changed most.

Usage:
  python -I tools/formats/model_compare.py [--level K] [--top N]
"""
import argparse
import collections
import itertools
import json
import os
import re

import numpy as np

MODELS = os.path.join("work", "viewers", "models")
OUT = os.path.join(MODELS, "compare")
PS1, N64 = "ps1_jpn", "n64_usa"
NEAR = 4.0                      # "nudged": every position within this many units
SHAPE_PAIR = 0.25               # step 3: cross-owner pairs need a cost below this
CATS = ("same", "moved", "mirrored", "trimmed", "extended", "nudged", "reshaped", "different")


def load(version, level):
    path = os.path.join(MODELS, version, f"MAP{level}_001.json")
    return json.load(open(path)) if os.path.exists(path) else None


def kind(owner):
    """Owner label -> owner kind (hero, character, object, mesh table, tree table, other)."""
    for k in ("hero", "character", "object", "mesh table", "tree table"):
        if owner.startswith(k):
            return k
    return "other"


def slot(owner):
    """'character 3: Zombie (type 4)' -> 'character 3'; 'hero: ...' -> 'hero'."""
    return owner.split(":")[0]


def creature(owner):
    """'character 3: Zombie (type 4)' -> ('Zombie', 4); 'character 2: type 37' -> ('', 37)."""
    rest = owner.split(": ", 1)[1] if ": " in owner else ""
    t = re.search(r"type (\d+)", rest)
    name = re.sub(r"\s*\(?type \d+\)?.*", "", rest).strip()
    return name, int(t.group(1)) if t else None


def character_map(p_by_owner, n_by_owner):
    """N64 character owner -> (PS1 character owner, how): same slot and creature first, then the
    same creature in another slot. Two different creatures are never paired."""
    pc = [o for o in p_by_owner if kind(o) == "character"]
    nc = [o for o in n_by_owner if kind(o) == "character"]

    def same(a, b):
        (na, ta), (nb, tb) = creature(a), creature(b)
        return (na and na == nb) or (ta is not None and ta == tb)
    out, used = {}, set()
    for b in nc:
        a = next((x for x in pc if slot(x) == slot(b) and same(x, b) and x not in used), None)
        if a:
            out[b] = (a, "slot")
            used.add(a)
    for b in nc:
        if b not in out:
            a = next((x for x in pc if same(x, b) and x not in used), None)
            if a:
                out[b] = (a, "same creature, other slot")
                used.add(a)
    return out


def positions(mesh):
    return np.array(sorted(set(tuple(v[:3]) for v in mesh["vertices"])), dtype=np.float64).reshape(-1, 3)


def nearest(a, b):
    """For each row of a: the distance to the nearest row of b."""
    if not len(a) or not len(b):
        return np.full(len(a), np.inf)
    d = np.sqrt(((a[:, None, :] - b[None, :, :]) ** 2).sum(-1))
    return d.min(1)


def radius(p):
    return float(max(np.sqrt((p ** 2).sum(1)).max(), 1.0)) if len(p) else 1.0


def cost(p, n):
    if not len(p) or not len(n):
        return 9.0
    r = radius(p)
    return float((nearest(n, p).mean() + nearest(p, n).mean()) / 2 / r + 0.02 * abs(len(p) - len(n)))


def as_set(a):
    return set(map(tuple, a.astype(int).tolist()))


def classify(p, n):
    sp, sn = as_set(p), as_set(n)
    shared = len(sp & sn)
    out = {"pos_ps1": len(sp), "pos_n64": len(sn), "shared": shared,
           "max_n64_to_ps1": round(float(nearest(n, p).max()), 1) if len(n) else None,
           "max_ps1_to_n64": round(float(nearest(p, n).max()), 1) if len(p) else None,
           "radius": round(radius(p), 1)}
    if sp == sn:
        return "same", out
    if len(sp) == len(sn) and len(sp):
        first = min(sn)
        for q in sp:                                   # try each offset that maps a PS1 point onto it
            d = (first[0] - q[0], first[1] - q[1], first[2] - q[2])
            if {(x + d[0], y + d[1], z + d[2]) for x, y, z in sp} == sn:
                out["offset"] = list(d)
                return "moved", out
        if {(-x, y, z) for x, y, z in sp} == sn:
            return "mirrored", out
    if sn < sp:
        return "trimmed", out
    if sp < sn:
        return "extended", out
    if len(sp) == len(sn) and out["max_n64_to_ps1"] <= NEAR and out["max_ps1_to_n64"] <= NEAR:
        return "nudged", out
    return ("reshaped" if shared >= 0.3 * max(len(sp), len(sn)) else "different"), out


def tri_counts(mesh):
    return len(mesh["tris"]), len(mesh.get("flats") or [])


def surfaces(mesh, snap=None):
    """The mesh's faces as SURFACES: both exports write a quad as two triangles in a row, so two
    consecutive triangles of the same kind that share an edge count as one quad. Returns
    [(corner positions, kind 'tex' or 'flat', [face numbers])]; face number = index in tris + flats.
    snap: {position: position} applied to the vertices first (see face_changes)."""
    v = [tuple(x[:3]) for x in mesh["vertices"]]
    if snap:
        v = [snap.get(x, x) for x in v]
    faces = [(frozenset(v[i] for i in t[:3]), "tex") for t in mesh["tris"]] + \
            [(frozenset(v[i] for i in t[:3]), "flat") for t in mesh.get("flats") or []]
    out, i = [], 0
    while i < len(faces):
        s, k = faces[i]
        if len(s) == 3 and i + 1 < len(faces) and faces[i + 1][1] == k and len(s & faces[i + 1][0]) == 2:
            out.append((s | faces[i + 1][0], k, [i, i + 1]))
            i += 2
        else:
            out.append((s, k, [i]))
            i += 1
    return out


def corner_triples(surfs):
    """{3 corners: kinds} for every triangle a surface can be split into (a quad: either diagonal)."""
    out = collections.defaultdict(set)
    for s, k, _ in surfs:
        if len(s) >= 3:
            for t in itertools.combinations(sorted(s), 3):
                out[frozenset(t)].add(k)
    return out


def face_changes(pmesh, nmesh, p, n):
    """Faces drawn by only one version, and which way the faces point. N64 positions within NEAR units
    of a PS1 position are first moved onto it (so a nudged mesh compares face by face). A face EXISTS in
    the other version when its three corners are corners of one of that version's surfaces (a quad
    matches either split). A face is a BACK face when it points against the N64 surface on the same
    corners (the first N64 face there sets the direction): a second copy for the other side."""
    out = {}
    if nmesh.get("cross_part"):
        out["faces"] = "not exported"
        return out
    snap = {}
    if len(p) and len(n):
        d = np.sqrt(((n[:, None, :] - p[None, :, :]) ** 2).sum(-1))
        j = d.argmin(1)
        for k, q in enumerate(n.astype(int).tolist()):
            if d[k, j[k]] <= NEAR:
                snap[tuple(q)] = tuple(p[j[k]].astype(int).tolist())
    sp, sn = surfaces(pmesh), surfaces(nmesh, snap)
    tp, tn = corner_triples(sp), corner_triples(sn)
    sides = []
    for mesh, use_snap in ((pmesh, False), (nmesh, True)):
        v = [tuple(x[:3]) for x in mesh["vertices"]]
        if use_snap:
            v = [snap.get(x, x) for x in v]
        sides.append((np.array(v, dtype=np.float64).reshape(-1, 3), v, mesh["tris"] + (mesh.get("flats") or [])))
    direction = {}                                     # 3 corners -> normal of the N64 surface there
    nv = sides[1][0]
    for s, _, nums in sn:
        if len(s) >= 3:
            a, b, c = (nv[i] for i in sides[1][2][nums[0]][:3])
            for t in itertools.combinations(sorted(s), 3):
                direction.setdefault(frozenset(t), np.cross(b - a, c - a))
    only_p, only_n, backs, to_flat, to_tex = [], [], [0, 0], 0, 0
    for side, (surfs, others, only) in enumerate(((sp, tn, only_p), (sn, tp, only_n))):
        arr, v, faces = sides[side]
        for s, k, nums in surfs:
            for f in nums:
                corners = frozenset(v[i] for i in faces[f][:3])
                if len(corners) < 3:
                    continue                           # a degenerate face draws nothing
                kinds = others.get(corners)
                if not kinds:
                    only.append(f)
                    continue
                if side == 0 and k not in kinds:
                    to_flat += k == "tex"
                    to_tex += k == "flat"
                ref = direction.get(corners)
                if ref is not None:
                    a, b, c = (arr[i] for i in faces[f][:3])
                    backs[side] += float(np.dot(np.cross(b - a, c - a), ref)) < 0
    nf = len(nmesh["tris"]) + len(nmesh.get("flats") or [])
    pf = len(pmesh["tris"]) + len(pmesh.get("flats") or [])
    if pf and not nf:
        cat = "none on N64"
    else:
        cat = {(False, False): "same", (True, False): "fewer", (False, True): "more",
               (True, True): "changed"}[(bool(only_p), bool(only_n))]
    out.update({"faces": cat, "faces_only_ps1": only_p, "faces_only_n64": only_n,
                "tex_to_flat": to_flat, "flat_to_tex": to_tex, "backs_ps1": backs[0], "backs_n64": backs[1]})
    return out


def object_map(ps1, n64):
    """N64 object label -> PS1 object label, by placement (position and facing), else by number."""
    placed = {}
    for o in ps1["objects"]:
        if o.get("pos"):
            placed.setdefault((tuple(o["pos"]), o["angles"][2] if o.get("angles") else None), o["label"])
    ps1_objects = [o for o in ps1["objects"] if o.get("pos")]
    used, out, how = set(), {}, {}
    for o in n64["objects"]:
        if not o.get("pos"):
            continue
        facing = o["angles"][2] if o.get("angles") else None
        hit = placed.get((tuple(o["pos"]), facing))
        if hit is None or hit in used:
            best = None
            for q in ps1_objects:
                if q["label"] in used or (q["angles"][2] if q.get("angles") else None) != facing:
                    continue
                d = max(abs(a - b) for a, b in zip(q["pos"], o["pos"]))
                if d <= 16 and (best is None or d < best[0]):
                    best = (d, q["label"])
            hit = best[1] if best else None
            if hit:
                how[o["label"]] = "nudged placement"
        if hit:
            used.add(hit)
            out[o["label"]] = hit
    return out, how


TEMPLATE_FIRST, TEMPLATE_PAIR = 320, 0.5


def number(owner):
    return int(owner.split()[1]) if kind(owner) == "object" else -1


def template_map(p_by_owner, n_by_owner, ppos, npos):
    """N64 template slot label -> PS1 template slot label, by the best-matching meshes."""
    tp = [o for o in p_by_owner if number(o) >= TEMPLATE_FIRST]
    tn = [o for o in n_by_owner if number(o) >= TEMPLATE_FIRST]
    options = []
    for a in tp:
        for b in tn:
            c = min(cost(ppos[i], npos[j]) for i in p_by_owner[a] for j in n_by_owner[b])
            c += 0.05 * abs(len(p_by_owner[a]) - len(n_by_owner[b])) + 1e-4 * abs(number(a) - number(b))
            if c < TEMPLATE_PAIR:
                options.append((c, a, b))
    return {b: a for a, b, _ in greedy(options)}


def greedy(pairs_cost):
    """[(cost, a, b)] -> chosen [(a, b, cost)], cheapest first, each a and b once."""
    chosen, ua, ub = [], set(), set()
    for c, a, b in sorted(pairs_cost):
        if a not in ua and b not in ub:
            chosen.append((a, b, c))
            ua.add(a)
            ub.add(b)
    return chosen


def compare_level(level):
    ps1, n64 = load(PS1, level), load(N64, level)
    if ps1 is None or n64 is None:
        return None
    pm, nm = ps1["meshes"], n64["meshes"]
    ppos = {m["id"]: positions(m) for m in pm}
    npos = {m["id"]: positions(m) for m in nm}
    p_by_owner, n_by_owner = collections.defaultdict(list), collections.defaultdict(list)
    for m in pm:
        p_by_owner[m["owner"]].append(m["id"])
    for m in nm:
        n_by_owner[m["owner"]].append(m["id"])
    objmap, objhow = object_map(ps1, n64)
    tmap = template_map(p_by_owner, n_by_owner, ppos, npos)
    cmap = character_map(p_by_owner, n_by_owner)
    p_slot = {slot(o): o for o in p_by_owner}
    pairs, left_p, left_n = [], set(m["id"] for m in pm), set(m["id"] for m in nm)

    def add(a, b, how, c=None):
        cat, info = classify(ppos[a], npos[b])
        pt, pf = tri_counts(pm[a])
        nt, nf = tri_counts(nm[b])
        pairs.append({"ps1": a, "n64": b, "owner_ps1": pm[a]["owner"], "owner_n64": nm[b]["owner"],
                      "kind": kind(nm[b]["owner"]), "how": how, "category": cat,
                      "cost": round(cost(ppos[a], npos[b]) if c is None else c, 3),
                      "tris_ps1": pt, "flats_ps1": pf, "tris_n64": nt, "flats_n64": nf, **info,
                      **face_changes(pm[a], nm[b], ppos[a], npos[b])})
        left_p.discard(a)
        left_n.discard(b)

    p_objects = {o["label"]: o for o in ps1["objects"]}
    n_objects = {o["label"]: o for o in n64["objects"]}
    for owner_n, ids_n in n_by_owner.items():
        k = kind(owner_n)
        if k == "object" and number(owner_n) >= TEMPLATE_FIRST:
            owner_p, how = tmap.get(owner_n), "template"
        elif k == "object":
            owner_p = objmap.get(owner_n) or (owner_n if owner_n in p_by_owner and owner_n not in objmap.values() else None)
            how = objhow.get(owner_n, "placement" if owner_n in objmap else "number")
        elif k == "character":
            owner_p, how = cmap.get(owner_n, (None, None))
        else:
            owner_p, how = p_slot.get(slot(owner_n)), "slot"
        if owner_p is None or owner_p not in p_by_owner:
            continue
        ids_p = p_by_owner[owner_p]
        on, op = n_objects.get(owner_n), p_objects.get(owner_p)
        if on and op and len(on["nodes"]) == len(op["nodes"]):
            for a_node, b_node in zip(op["nodes"], on["nodes"]):
                a, b = a_node["mesh"], b_node["mesh"]
                if a >= 0 and b >= 0 and a in left_p and b in left_n:
                    add(a, b, how + ", node")
            continue
        options = [(cost(ppos[a], npos[b]) + 1e-6 * (i + j), a, b)
                   for i, a in enumerate(ids_p) if a in left_p for j, b in enumerate(ids_n) if b in left_n]
        for a, b, c in greedy(options):
            add(a, b, how + ", shape" if len(ids_p) != len(ids_n) else how, c)
    # step 3: leftovers paired across owners when their shapes clearly match (not a cross-part
    # mesh: its faces are not exported, so a match by vertices alone proves nothing)
    options = [(cost(ppos[a], npos[b]), a, b) for a in left_p for b in left_n
               if len(ppos[a]) and len(npos[b]) and not nm[b].get("cross_part")
               and abs(len(ppos[a]) - len(npos[b])) <= max(4, len(ppos[a]) // 4)]
    for a, b, c in greedy([o for o in options if o[0] < SHAPE_PAIR]):
        add(a, b, "by shape", c)
    p_keys = collections.defaultdict(list)
    for i, p in ppos.items():
        p_keys[frozenset(as_set(p))].append(i)
    n_keys = collections.defaultdict(list)
    for i, p in npos.items():
        n_keys[frozenset(as_set(p))].append(i)

    def only(ms, ids, pos, other_keys, other_ms):
        out = []
        for i in sorted(ids):
            twins = other_keys.get(frozenset(as_set(pos[i]))) if len(pos[i]) else None
            out.append({"id": i, "owner": ms[i]["owner"], "kind": kind(ms[i]["owner"]),
                        "positions": len(pos[i]), "tris": len(ms[i]["tris"]), "flats": len(ms[i].get("flats") or []),
                        "copy_of": {"id": twins[0], "owner": other_ms[twins[0]]["owner"]} if twins else None,
                        **({"cross_part": ms[i]["cross_part"]} if ms[i].get("cross_part") else {})})
        return out
    slots = []
    for owner_n in n_by_owner:
        if kind(owner_n) in ("hero", "character") and slot(owner_n) in p_slot and p_slot[slot(owner_n)] != owner_n:
            slots.append({"slot": slot(owner_n), "ps1": p_slot[slot(owner_n)], "n64": owner_n,
                          "paired_with": cmap.get(owner_n, (None,))[0]})
    return {"level": level, "pairs": pairs, "ps1_only": only(pm, left_p, ppos, n_keys, nm),
            "n64_only": only(nm, left_n, npos, p_keys, pm),
            "slot_changes": slots, "objects_renumbered": sum(1 for a, b in objmap.items() if a != b)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--level", type=int)
    ap.add_argument("--top", type=int, default=25, help="list this many of the most changed pairs")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    levels = [a.level] if a.level is not None else range(23)
    index, by_kind, every = [], collections.defaultdict(collections.Counter), []
    face_kind = collections.defaultdict(collections.Counter)
    for level in levels:
        r = compare_level(level)
        if r is None:
            n64 = load(N64, level)
            if n64:
                print(f"MAP{level}: {len(n64['meshes'])} N64 meshes, no PS1 level")
                index.append({"level": level, "n64_meshes": len(n64["meshes"]), "no_ps1": True})
            continue
        json.dump(r, open(os.path.join(OUT, f"MAP{level}.json"), "w"), separators=(",", ":"))
        c = collections.Counter(p["category"] for p in r["pairs"])
        for p in r["pairs"]:
            by_kind[p["kind"]][p["category"]] += 1
            every.append((level, p))
            for f in (face_kind[p["kind"]], face_kind["(same positions)"] if p["category"] == "same" else None):
                if f is None:
                    continue
                f[p["faces"]] += 1
                f["faces PS1"] += p["tris_ps1"] + p["flats_ps1"]
                f["faces N64"] += p["tris_n64"] + p["flats_n64"]
                f["only PS1"] += len(p.get("faces_only_ps1", []))
                f["only N64"] += len(p.get("faces_only_n64", []))
                f["tex->flat"] += p.get("tex_to_flat", 0)
                f["flat->tex"] += p.get("flat_to_tex", 0)
                f["backs PS1"] += p.get("backs_ps1", 0)
                f["backs N64"] += p.get("backs_n64", 0)
        for x in r["n64_only"]:
            by_kind[x["kind"]]["only N64"] += 1
            by_kind[x["kind"]]["N64 copies"] += bool(x["copy_of"])
        for x in r["ps1_only"]:
            by_kind[x["kind"]]["only PS1"] += 1
            by_kind[x["kind"]]["PS1 copies"] += bool(x["copy_of"])
        index.append({"level": level, "pairs": len(r["pairs"]), "categories": dict(c),
                      "faces": dict(collections.Counter(p["faces"] for p in r["pairs"])),
                      "n64_only": len(r["n64_only"]), "ps1_only": len(r["ps1_only"]),
                      "slot_changes": len(r["slot_changes"]), "objects_renumbered": r["objects_renumbered"]})
        print(f"MAP{level}: {len(r['pairs'])} pairs " + ", ".join(f"{k} {c[k]}" for k in CATS if c[k]) +
              f"; only N64 {len(r['n64_only'])}, only PS1 {len(r['ps1_only'])}" +
              (f"; slots with another character: {len(r['slot_changes'])}" if r["slot_changes"] else ""))
    index_path = os.path.join(OUT, "index.json")
    if a.level is not None and os.path.exists(index_path):      # one level: keep the others' entries
        index = [x for x in json.load(open(index_path)) if x["level"] != a.level] + index
        index.sort(key=lambda x: x["level"])
    json.dump(index, open(index_path, "w"), indent=1)
    cols = list(CATS) + ["only N64", "N64 copies", "only PS1", "PS1 copies"]
    print("\n(only N64 / only PS1: meshes without a counterpart; 'copies' of them have exactly the same positions as\n"
          " some mesh of the other version elsewhere in the level)")
    print("kind".ljust(12) + "".join(c.rjust(11) for c in cols))
    total = collections.Counter()
    for k in ("hero", "character", "object", "mesh table", "tree table", "other"):
        if by_kind[k]:
            total.update(by_kind[k])
            print(k.ljust(12) + "".join(str(by_kind[k][c]).rjust(11) for c in cols))
    print("total".ljust(12) + "".join(str(total[c]).rjust(11) for c in cols))
    fcols = ["same", "fewer", "more", "changed", "none on N64", "not exported", "faces PS1", "faces N64",
             "only PS1", "only N64", "tex->flat", "flat->tex", "backs PS1", "backs N64"]
    print("\nFACES of the pairs ('only PS1' = faces whose corners are not a surface of the N64 mesh, and back;\n"
          " 'backs' = faces pointing against the N64 face on the same corners: copies for the other side):")
    print("kind".ljust(17) + "".join(c.rjust(11) for c in fcols))
    ftotal = collections.Counter()
    for k in ("hero", "character", "object", "mesh table", "tree table", "other", "total", "(same positions)"):
        f = ftotal if k == "total" else face_kind[k]
        if k != "total" and not f:
            continue
        if k not in ("total", "(same positions)"):
            ftotal.update(f)
        print(k.ljust(17) + "".join(str(f[c]).rjust(11) for c in fcols))
    lost = sorted(((lv, p) for lv, p in every if p.get("faces_only_ps1")), key=lambda x: -len(x[1]["faces_only_ps1"]))
    print(f"\npairs whose PS1 faces are most often missing on the N64 (of {len(lost)}):")
    for lv, p in lost[:a.top]:
        print(f"  MAP{lv:<2} {p['category']:9} {p['owner_n64'][:38]:38} PS1 mesh {p['ps1']:<4} N64 mesh {p['n64']:<4}"
              f" faces {p['tris_ps1'] + p['flats_ps1']}->{p['tris_n64'] + p['flats_n64']}: {len(p['faces_only_ps1'])} PS1 faces"
              f" missing, {len(p['faces_only_n64'])} N64 faces new")
    changed = [(lv, p) for lv, p in every if p["category"] not in ("same", "moved")]
    changed.sort(key=lambda x: -x[1]["cost"])
    print(f"\nmost changed pairs (of {len(changed)} that are neither same nor moved):")
    for lv, p in changed[:a.top]:
        print(f"  MAP{lv:<2} {p['category']:9} cost {p['cost']:<6} {p['owner_n64'][:38]:38} PS1 mesh {p['ps1']:<4} N64 mesh {p['n64']:<4}"
              f" positions {p['pos_ps1']}->{p['pos_n64']}, triangles {p['tris_ps1'] + p['flats_ps1']}->{p['tris_n64'] + p['flats_n64']}")


if __name__ == "__main__":
    main()
