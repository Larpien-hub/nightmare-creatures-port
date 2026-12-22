#!/usr/bin/env python3
"""
lev_anim.py - animations (ANM) and posed characters, re-implemented from NC.EXE.

Sources in the game code (developers' names; see docs/formats/animation.md):
  GT_GetAnimTimePosi   find the two keyframes around a time, blend them (easing curve)
  GT_InterpolatePositionB/W   per channel: index into a table of (x, y, z) triples, blended
  GT_SetPosPerso       channel k -> node = link in word 0x13 + k of the character (Perso);
                       the triple is written into the node's angles (+0x40, +0x44, +0x48)
  calc_perso_matrix    angle -> 12-bit ((value + 2) >> 4 & 0xFFF, 4096 = one turn);
                       node rotation R from the three angles (formula below);
                       world rotation = parent world x R; world position =
                       parent world x node offset (+0x10, +0x12, +0x14) + parent position
  rotAllVertexObj      vertex in the world = node world rotation x vertex + node position

ANM record:  byte 9 = keyframes, byte 0x0B = channels, +0x10 flags (0x80 = 1-byte indices),
             +0x14 link -> key times (u16), +0x18 link -> table of (x, y, z) s16 triples,
             +0x20 link -> easing bytes, +0x24 + 4 k -> link to keyframe k (one index per channel)

Usage:
  python -I tools/formats/lev_anim.py GAME_DATA.003 LEVEL.004 [--packed] [--perso N] [--anm N] [--key K]
Prints the skeleton, the animation used and a joint-gap check (distance from each child mesh
to its parent mesh after posing: small = parts attached, as they must be).
"""
import argparse
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_data  # noqa: E402

TWO_PI = 2 * math.pi


def rotation(a40, a44, a48):
    """Node rotation exactly as built in calc_perso_matrix (rows of a 3x3 matrix)."""
    A, B, C = ((((v + 2) >> 4) & 0xFFF) * TWO_PI / 4096 for v in (a40, a44, a48))
    cA, sA, cB, sB, cC, sC = math.cos(A), math.sin(A), math.cos(B), math.sin(B), math.cos(C), math.sin(C)
    return [[cC * cB, -sC, -cC * sB],
            [sC * cB * cA - sB * sA, cC * cA, -(sC * sB * cA + cB * sA)],
            [sC * cB * sA + sB * cA, cC * sA, cB * cA - sC * sB * sA]]


def _base():
    """Standing orientation the game supplies for the root (CONFIRMED numerically: a -90 degree
    turn of the third angle stands 52 of 54 hero poses upright, against 3 of 54 without it;
    the animations' own channel-0 angles are (0, 0, 0) at key 0)."""
    return rotation(0, 0, -0x4000)


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mat_vec(m, v):
    return [m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2] for i in range(3)]


BASE = None   # set after the helpers are defined (below)


class Anim:
    def __init__(self, lv, off):
        d = lv.d
        self.off = off
        self.keys, self.channels = d[off + 9], d[off + 0x0B]
        self.flags = struct.unpack_from("<I", d, off + 0x10)[0]
        tp = lv.link(struct.unpack_from("<I", d, off + 0x14)[0])
        self.table = lv.link(struct.unpack_from("<I", d, off + 0x18)[0])
        self.times = list(struct.unpack_from(f"<{self.keys}H", d, tp)) if tp is not None and self.keys else []
        self.key_links = [lv.link(struct.unpack_from("<I", d, off + 0x24 + 4 * k)[0]) for k in range(self.keys)]
        self.lv = lv

    def triples(self, k):
        """Per channel (x, y, z) at keyframe k."""
        d, kp = self.lv.d, self.key_links[k]
        out = []
        for c in range(self.channels):
            idx = d[kp + c] if self.flags & 0x80 else struct.unpack_from("<h", d, kp + 2 * c)[0]
            out.append(struct.unpack_from("<3h", d, self.table + 6 * idx))
        return out


def anim_dict(lv, off):
    """An ANM record as the viewers use it: stored name, channels, key times, easing bytes (two per
    key segment), events [type, time, value, extra] and per key the (x, y, z) triple of every
    channel; None if the record does not decode."""
    d = lv.d
    a = Anim(lv, off)
    if not a.keys or a.table is None or any(k is None for k in a.key_links):
        return None
    ease_at = lv.link(struct.unpack_from("<I", d, off + 0x20)[0])
    n_ev, ev_at = d[off + 10], lv.link(struct.unpack_from("<I", d, off + 0x1C)[0])
    name = d[off:off + 8].split(b"\0")[0]
    return {"name": name.decode("latin-1") if name and all(32 <= c < 127 for c in name) else "",
            "channels": a.channels, "times": a.times,
            "ease": list(d[ease_at:ease_at + 2 * a.keys]) if ease_at is not None else [],
            "events": [list(struct.unpack_from("<4h", d, ev_at + 8 * i)) for i in range(n_ev)] if ev_at is not None else [],
            "keys": [[list(t) for t in a.triples(k)] for k in range(a.keys)]}


def object_tree(lv, ob):
    """A level object's whole scene tree, for posing it with its animation. OBJ word 1 -> the root
    MY_TREE node; word 0 -> sub-record S, whose word 4 -> 48 node links (channel k drives that
    node) and word 5 -> the object's ANM. Returns (nodes, anim offset): nodes in tree order, each
    {"node": offset, "parent": index or -1, "channel": k or -1, "offset": joint offset (+0x10),
    "rest": rest angles (+0x40), "mesh": mesh offset (word 14) or None}. Nodes without a channel
    keep their rest angles (static parts such as a door frame)."""
    d = lv.d
    u = lambda o, w: struct.unpack_from("<I", d, o + 4 * w)[0]      # noqa: E731
    root, s = lv.link(u(ob, 1)), lv.link(u(ob, 0))
    if root is None:
        return [], None
    table = lv.link(u(s, 4)) if s is not None else None
    channel = {}
    if table is not None:
        for k in range(48):
            n = lv.link(u(table, k))
            if n is not None:
                channel.setdefault(n, k)
    nodes, index = [], {}
    stack = [(root, -1)]
    while stack:
        n, parent = stack.pop()
        while n is not None and n not in index:
            index[n] = len(nodes)
            nodes.append({"node": n, "parent": parent, "channel": channel.get(n, -1),
                          "offset": list(struct.unpack_from("<3h", d, n + 0x10)),
                          "rest": list(struct.unpack_from("<3i", d, n + 0x40)),
                          "mesh": lv.link(u(n, 14))})
            child = lv.link(u(n, 1))                       # first child: posed with this node
            if child is not None:
                stack.append((child, index[n]))
            n = lv.link(u(n, 3))                           # next sibling: same parent
    return nodes, (lv.link(u(s, 5)) if s is not None else None)


def skeleton(lv, perso_off):
    """Channel k -> node offset (word 0x13 + k), plus the parent of every node.
    In calc_perso_matrix, word 1 of a node is its FIRST CHILD (processed with this node's
    matrix) and word 3 its NEXT SIBLING (saved with the current parent's matrix). The first
    version of this tool had the two swapped (caught by the joint-gap check)."""
    d = lv.d
    nodes = [lv.link(struct.unpack_from("<I", d, perso_off + 4 * (0x13 + k))[0]) for k in range(48)]
    parent = {}
    for n in [x for x in nodes if x is not None]:
        c = lv.link(struct.unpack_from("<I", d, n + 4)[0])          # first child
        while c is not None and c not in parent:
            parent[c] = n
            c = lv.link(struct.unpack_from("<I", d, c + 12)[0])     # next sibling
    return nodes, parent


def pose(lv, perso_off, anim=None, key=0, upright=True):
    """World rotation and position of every skeleton node, and posed mesh vertices per node.
    upright=True applies the game's standing orientation to the root (see _base)."""
    d = lv.d
    nodes, parent = skeleton(lv, perso_off)
    angles = {}
    tri = anim.triples(key) if anim else None
    for k, n in enumerate(nodes):
        if n is None:
            continue
        if tri and k < len(tri):
            angles[n] = tri[k]
        else:
            angles[n] = struct.unpack_from("<3i", d, n + 0x40)
    world = {}

    def solve(n):
        if n in world:
            return world[n]
        p = parent.get(n)
        off = struct.unpack_from("<3h", d, n + 0x10)
        R = rotation(*angles.get(n, struct.unpack_from("<3i", d, n + 0x40)))
        if p is None:
            B = BASE if upright else [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
            world[n] = (mat_mul(B, R), mat_vec(B, off))
        else:
            pR, pT = solve(p)
            pos = [a + b for a, b in zip(mat_vec(pR, off), pT)]
            world[n] = (mat_mul(pR, R), pos)
        return world[n]

    meshes = {}
    for n in [x for x in nodes if x is not None]:
        R, T = solve(n)
        a = lv.link(struct.unpack_from("<I", d, n + 56)[0])
        if a is None or not d[a + 4]:
            continue
        vp = lv.link(struct.unpack_from("<I", d, a + 8)[0])
        if vp is None:
            continue
        verts = [struct.unpack_from("<3h", d, vp + 8 * i) for i in range(d[a + 4])]
        meshes[n] = [[x + t for x, t in zip(mat_vec(R, v), T)] for v in verts]
    return nodes, parent, world, meshes


BASE = _base()


def joint_gaps(parent, meshes):
    gaps = []
    for c, p in parent.items():
        if c in meshes and p in meshes:
            gaps.append(min(math.dist(a, b) for a in meshes[c] for b in meshes[p]))
    return sorted(gaps)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game_data")
    ap.add_argument("level")
    ap.add_argument("--packed", action="store_true")
    ap.add_argument("--perso", type=lambda s: int(s, 0), default=0, help="byte offset in .003 of the Perso link")
    ap.add_argument("--key", type=int, default=0)
    a = ap.parse_args()
    lv = lev_data.load(a.game_data, a.level, a.packed)
    p = lv.link(struct.unpack_from("<I", lv.gd, a.perso)[0])
    nodes, parent = skeleton(lv, p)
    used = [k for k, n in enumerate(nodes) if n is not None]
    anm_off = lv.link(struct.unpack_from("<I", lv.d, p + 0x40)[0])
    anim = Anim(lv, anm_off) if anm_off is not None else None
    print(f"Perso @0x{p:06X}: {len(used)} skeleton channels used (k = {used[0]}..{used[-1]}), "
          f"{len(parent)} parent links")
    if anim:
        print(f"default ANM @0x{anim.off:06X}: {anim.keys} keyframes, {anim.channels} channels, flags 0x{anim.flags:X}, "
              f"times {anim.times[:8]}")
    for label, an in (("stored angles (rest pose)", None), (f"animation key {a.key}", anim)):
        if label.startswith("animation") and an is None:
            continue
        _, _, _, meshes = pose(lv, p, an, a.key)
        g = joint_gaps(parent, meshes)
        if g:
            print(f"{label}: {len(g)} child/parent mesh pairs; gap median {g[len(g) // 2]:.1f}, "
                  f"90% {g[int(len(g) * 0.9)]:.1f}, max {g[-1]:.1f} (units)")


if __name__ == "__main__":
    main()
