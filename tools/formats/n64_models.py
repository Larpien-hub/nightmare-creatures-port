#!/usr/bin/env python3
"""
n64_models.py - the N64 models: meshes with their faces and textures, for the model viewer.

The N64 level data is the PS1 format, big-endian, but split into many files and with every
mesh rebuilt for the N64's way of drawing (CONFIRMED: read from the loader, the mesh renderer and
its load-time fix-up, and checked on every mesh of every level; RAM addresses below).

LINKS ACROSS FILES. The PS1 stores a link as offset + 1 into its one .004 file. The N64 widens
it to (file number as the program counts << 20) | (offset + 1): the top 12 bits name the file
(1-based), the low 20 bits the offset + 1. So records point into other files (the hero's meshes
are in one shared file, each level's objects in another ...).

GAME_DATA. Each level's structure file (the last file of its first range, RAM 0x800B4B70) is the
PS1 .003 directory with these links: +0x0000 the hero, +0x0064 mesh links, +0x0130 character
links, +0x01D4 scene-node (MY_TREE) links ... at the PS1 offsets, but the object links moved to
+0x083C (OBJ_* below), the animation links to +0xF34 and the boss block to +0x2A04. MY_TREE keeps
its PS1 layout; OBJ keeps its links and moved its other fields (OBJ_* below); the character
record (Perso) has three words fewer at the start and more fields later (PERSO_* below).

OBJECTS. The export also carries the level's placed and animated objects in lev_models.py's
format (tree, animation, placement, sectors in the map export's numbering, "trigger" from
lev_triggers.N64Source), the trigger characters, the boss block and "sector_key" (how the map
export names sectors: "i", or "n64_record" for MAP20 and MAP22).

MESH (MY_ATM), big-endian:
  +0x00 u8  flat triangles   +0x01 u8 textured triangles   +0x02 u8 flat quads
  +0x03 u8  textured quads   +0x04 u8 vertices             +0x05 u8 flags
  +0x08 link vertices, 8 bytes each: x, y, z (s16), then t, s (u8): the texel in a 64 x 64 tile
        (byte 6 = t, down; byte 7 = s, across: the renderer makes them 10.6 fixed point)
  +0x10 link to 8 bytes (only when flags bit 0 is set; meaning unknown)
  +0x24 link to the DRAWING STREAM (below)
  +0x28 / +0x2C / +0x30 / +0x34 links: flat triangles, flat quads, textured triangles, textured
        quads, 4 bytes each:
          triangle: 3 vertex numbers (bytes) and a flag byte (0x00 / 0x08 / 0x28 seen)
          quad: 4 vertex numbers of 5 bits each from the top bit, corners in order round the edge
                (so it splits into corners 0-1-2 and 0-2-3; the PS1 order was a zig-zag); the low
                12 bits hold something else (not decoded)
  The PS1's face links (+0x14 ... +0x20) are 0: the faces were converted.

DRAWING STREAM (parsed at RAM 0x80066160): u16 (a size), u8 (0 or 1), u8 number of draw
records (the game reads neither: it stops when the mesh's faces are all drawn), then:
  0xFE r g b               colour of the following flat faces
  0xFF page palette flags  texture of the following textured faces (page and palette: u16
                           LITTLE-endian): page bits 0-13 = the page FILE (our 0-based number),
                           bits 14-15 = blend mode; palette = GLOBAL palette number (0xFFFF = none);
                           flags bits 0-3 = the tile in the page, bit 5 = semi-transparent
                           (HYPOTHESIS: the renderer tests it before the blend mode)
  0xFD x / 0xFC x          a one-byte setting each; only in the hero's cross-part mesh (16 flat
                           triangles joining body parts, as on the PS1), whose records then take
                           vertices from other parts (HYPOTHESIS); its faces are not exported
  other byte n             a DRAW RECORD: n, then the numbers of flat triangles, flat quads,
                           textured triangles and textured quads drawn with the next n vertices;
                           a face's vertex numbers count from the record's first vertex (the
                           renderer advances its vertex pointer by n x 8 per record, RAM 0x8006695C;
                           one hero mesh reaches into the next record's vertices that way)
At load time (RAM 0x80065A40) the game rewrites each texture command for its level: the page file
becomes the level's tile-table index (its texture record's slot - 1, blend bits moved to bits 5-6)
and the global palette its rank in the level's palette bitmap. The renderer then takes tile =
table[index] + (flags & 15) (RAM 0x80076AA4). The stream's palettes are final for the normal look,
so the export keeps them as they are. Only a FROZEN creature's palettes go through its type's
palette tables (game_data +0x7A0 normal -> +0x704 alternative, RAM 0x800660E4); the hero has no
tables (docs/formats/n64-models.md, "Character palette tables").

Output for tools/viewers/models.html (game data: local only, never published):
work/viewers/models/n64_usa/MAPk_001.json in the format of lev_models.py: per mesh its vertices,
textured triangles [a, b, c, page, palette, u0, v0, u1, v1, u2, v2, flags] with page = index in
the level's N64 page list and palette = index in its palette list (n64_tex.py export, which
must be run first: the textures come from work/viewers/textures/n64_usa/), texture coordinates
in the page picture (tile k at column k % 4, row k // 4), and flat triangles [a, b, c, r, g, b, flags].
A cross-part mesh is exported with its vertices only and "cross_part": the number of faces left out.

Usage:
  python -I tools/formats/n64_models.py export [--level K]   all levels, or one
  python -I tools/formats/n64_models.py compare               each level's meshes against PS1 Japan
                                                              (the data the N64 descends from):
                                                              matched by their set of vertex positions
"""
import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_data  # noqa: E402
import n64_rom  # noqa: E402
import n64_tex  # noqa: E402

OUT = os.path.join("work", "viewers", "models", "n64_usa")
# The N64 Perso (character) record differs from the PS1's (CONFIRMED on every character of MAP0
# and MAP12 against PS1 Japan): default animation word 0x0D (PS1 0x10), skeleton links words
# 0x10-0x3F (PS1 0x13-0x42), extra scene-node links words 0xAA-0xAE (PS1 0x99-0x9D), character
# type byte 0x3D0 (PS1 0x388).
PERSO_DEFAULT_ANIM, PERSO_SKELETON, PERSO_EXTRA, PERSO_TYPE = 0x0D, 0x10, 0xAA, 0x3D0
# Level objects (OBJ; CONFIRMED in the N64 program and on all 22 levels, docs/formats/n64-models.md):
# game_data +0x83C, 320 objects then 46 templates; the record is laid out anew (OBJ_* offsets).
OBJ_TABLE, OBJ_SLOTS = 0x83C, 366
OBJ_POS, OBJ_ANGLES, OBJ_N_SECTORS, OBJ_SECTORS = 0x0C, 0x14, 0x28, 0x2A
# The N64 program's own character-type names: 40 big-endian pointers at ROM 0x94A90 (as the PC's
# tmdname, lev_data.type_names(), but reworked at the end: 36 "Dyno", 37 and 38 "Demon",
# 39 "Chelsea"). Read from the user's cartridge.
TYPE_NAMES_AT, TYPE_COUNT = 0x94A90, 40


def type_names(rom):
    """The N64 program's character-type names ('' where it has none)."""
    out = []
    for t in range(TYPE_COUNT):
        p = struct.unpack_from(">I", rom, TYPE_NAMES_AT + 4 * t)[0]
        o = p - 0x80000400 + 0x1000                    # RAM -> ROM (n64_rom.py)
        out.append(rom[o:rom.index(b"\0", o)].decode("latin-1") if 0x80000400 <= p and 0 <= o < len(rom) else "")
    return out
TEX = os.path.join("work", "viewers", "textures", "n64_usa")


class N64Data:
    """The cartridge's files with cross-file links."""

    def __init__(self, rom=None):
        self.rom = rom or n64_rom.N64Rom()
        self.cache = {}

    def file(self, n):
        if n not in self.cache:
            self.cache[n] = self.rom.file(n)
        return self.cache[n]

    def link(self, value):
        """Stored link -> (file, offset) or None."""
        if not value:
            return None
        f, off = (value >> 20) - 1, (value & 0xFFFFF) - 1
        if not 0 <= f < self.rom.count or not 0 <= off < len(self.file(f)):
            return None
        return f, off

    def u32(self, p, i=0):
        f, o = p
        return struct.unpack_from(">I", self.file(f), o + 4 * i)[0]


class Walker:
    """Collect a level's meshes from its game_data, with an owner label each (as lev_models.py)."""

    def __init__(self, data, gd_file):
        self.data, self.gd = data, gd_file
        self.owner = {}

    def tree_meshes(self, value):
        out, stack, seen = [], [self.data.link(value)], set()
        while stack:
            node = stack.pop()
            while node is not None and node not in seen:
                seen.add(node)
                mesh = self.data.link(self.data.u32(node, 14))
                if mesh:
                    out.append(mesh)
                child = self.data.link(self.data.u32(node, 3))
                if child:
                    stack.append(child)
                node = self.data.link(self.data.u32(node, 1))
        return out

    def claim(self, meshes, label):
        for m in meshes:
            self.owner.setdefault(m, label)

    def perso(self, value, label):
        p = self.data.link(value)
        if p is None:
            return
        for i in list(range(PERSO_SKELETON, PERSO_SKELETON + 48)) + list(range(PERSO_EXTRA, PERSO_EXTRA + 5)):
            v = self.data.u32(p, i)
            if v:
                self.claim(self.tree_meshes(v), label)

    def obj(self, value, label, seen):
        p = self.data.link(value)
        if p is None or p in seen:
            return
        seen.add(p)
        if self.data.u32(p, 1):
            self.claim(self.tree_meshes(self.data.u32(p, 1)), label)
        sub = self.data.link(self.data.u32(p, 0))
        if sub:
            table = self.data.link(self.data.u32(sub, 4))
            if table:
                for i in range(48):
                    if self.data.u32(table, i):
                        self.claim(self.tree_meshes(self.data.u32(table, i)), label)
            for i in (0, 1):
                if self.data.u32(sub, i):
                    self.obj(self.data.u32(sub, i), label, seen)
            for i in (2, 3):
                if self.data.u32(sub, i):
                    self.claim(self.tree_meshes(self.data.u32(sub, i)), label)

    def walk(self):
        gd = self.data.file(self.gd)
        g = lambda o: struct.unpack_from(">I", gd, o)[0]      # noqa: E731
        names = type_names(self.data.rom.rom)

        def typed(value, label):
            p = self.data.link(value)
            if p is None:
                return label
            f = self.data.file(p[0])
            if p[1] + PERSO_TYPE >= len(f):
                return label
            t = f[p[1] + PERSO_TYPE]
            a = self.data.link(self.data.u32(p, PERSO_DEFAULT_ANIM))       # default animation's file
            name = self.data.file(a[0])[a[1]:a[1] + 8] if a is not None else b""
            return f"{label}: {lev_data.type_label(t, names)}" + lev_data.played_type(name, t, names)

        if g(0):
            self.perso(g(0), typed(g(0), "hero"))
        for k, o in enumerate(range(0x130, 0x1D4, 4)):
            if g(o):
                self.perso(g(o), typed(g(o), f"character {k}"))
        seen = set()
        # the N64 object table: game_data +0x83C, 320 objects then 46 templates (the PC's +0x814; the
        # level loader's fix-up loops at RAM 0x800603C0). Until 2026-12-02 this read the PC range,
        # which labelled every object 10 slots too low and missed 439 template meshes.
        for k, o in enumerate(range(OBJ_TABLE, OBJ_TABLE + 4 * OBJ_SLOTS, 4)):
            if g(o):
                self.obj(g(o), f"object {k}", seen)
        for k, o in enumerate(range(0x1D4, 0x694, 8)):
            if g(o):
                self.claim(self.tree_meshes(g(o)), f"tree table {k}")
        for k, o in enumerate(range(0x64, 0x94, 4)):
            m = self.data.link(g(o)) if g(o) else None
            if m:
                self.claim([m], f"mesh table {k}")
        return self.owner


def object_tree(data, ob):
    """The N64 form of lev_anim.object_tree: a level object's scene tree for posing it. OBJ word 1
    -> root MY_TREE node, word 0 -> behaviour record S (word 4: 48 node links, channel k drives
    that node; word 5: the object's animation). Nodes: {"node", "parent", "channel", "offset"
    (+0x10, s16 x 3), "rest" (+0x40, s32 x 3), "mesh" (word 14)}, all big-endian with (file,
    offset) links. Returns (nodes, animation (file, offset) or None)."""
    root, s = data.link(data.u32(ob, 1)), data.link(data.u32(ob, 0))
    if root is None:
        return [], None
    table = data.link(data.u32(s, 4)) if s is not None else None
    channel = {}
    if table is not None:
        for k in range(48):
            n = data.link(data.u32(table, k))
            if n is not None:
                channel.setdefault(n, k)
    nodes, index, stack = [], {}, [(root, -1)]
    while stack:
        n, parent = stack.pop()
        while n is not None and n not in index:
            f = data.file(n[0])
            index[n] = len(nodes)
            nodes.append({"node": n, "parent": parent, "channel": channel.get(n, -1),
                          "offset": list(struct.unpack_from(">3h", f, n[1] + 0x10)),
                          "rest": list(struct.unpack_from(">3i", f, n[1] + 0x40)),
                          "mesh": data.link(data.u32(n, 14))})
            child = data.link(data.u32(n, 1))                # first child: posed with this node
            if child is not None:
                stack.append((child, index[n]))
            n = data.link(data.u32(n, 3))                    # next sibling: same parent
    return nodes, (data.link(data.u32(s, 5)) if s is not None else None)


def anim_dict(data, at):
    """An N64 animation in the viewers' format (lev_anim.anim_dict), or None."""
    import n64_anims                                    # noqa: E402 (n64_anims imports this module)
    try:
        a = n64_anims.N64Anim(data, at)
    except (ValueError, struct.error):
        return None
    return {"name": a.name, "channels": a.channels, "times": a.times, "ease": a.ease(),
            "events": [list(e) for e in a.events], "keys": [[list(t) for t in a.triples(k)] for k in range(a.keys)]}


def level_objects(data, gd_file, level, mesh_id):
    """The level's placed and animated objects in lev_models.py's format (tree, animation,
    placement, sectors in the map export's numbering, triggers) plus the trigger characters, the
    boss block and the sector key (lev_triggers.N64Source)."""
    import lev_triggers                                 # noqa: E402
    src = lev_triggers.N64Source(data, level)
    trig = lev_triggers.level_triggers(src=src)
    gd = data.file(gd_file)
    objects = []
    for k in range(OBJ_SLOTS):
        ob = data.link(struct.unpack_from(">I", gd, OBJ_TABLE + 4 * k)[0])
        if ob is None:
            continue
        nodes, anim_at = object_tree(data, ob)
        if not nodes and k not in trig["objects"]:     # invisible trigger objects are kept
            continue
        anim = anim_dict(data, anim_at) if anim_at is not None else None
        f, o = data.file(ob[0]), ob[1]
        n_sec = struct.unpack_from(">H", f, o + OBJ_N_SECTORS)[0]
        if anim is None and not n_sec:                  # a template the game places at run time
            continue
        objects.append({"label": f"object {k}", "index": k, "anim": anim, "trigger": trig["objects"].get(k),
                        "pos": list(struct.unpack_from(">3h", f, o + OBJ_POS)),
                        "angles": list(struct.unpack_from(">3h", f, o + OBJ_ANGLES)),
                        "sectors": [src.sector(s) for s in struct.unpack_from(f">{min(n_sec, 5)}H", f, o + OBJ_SECTORS)],
                        "nodes": [{"parent": n["parent"], "channel": n["channel"], "offset": n["offset"],
                                   "rest": n["rest"], "mesh": mesh_id.get(n["mesh"], -1)} for n in nodes]})
    return objects, list(trig["characters"].values()), trig["boss"], trig["sector_key"]


def quad_corners(e):
    v = int.from_bytes(e, "big")
    return [v >> s & 31 for s in (27, 22, 17, 12)]


def decode_mesh(data, mesh):
    """{"vertices": [(x, y, z, t, s)], "faces": [...]} with faces as dicts: kind ("tri"/"quad"),
    textured (bool), corners (indices into the vertices), texture (page file, palette, flags,
    blend) or colour (r, g, b). Raises ValueError if the stream does not add up."""
    f, o = mesh
    d = data.file(f)
    ft, tt, fq, tq, nv = d[o:o + 5]
    L = lambda k: data.link(struct.unpack_from(">I", d, o + k)[0])      # noqa: E731
    vp = L(0x08)
    if not nv or vp is None:
        return None
    vd = data.file(vp[0])
    verts = [struct.unpack_from(">3hBB", vd, vp[1] + 8 * i) for i in range(nv)]
    lists = {k: L(k) for k in (0x28, 0x2C, 0x30, 0x34)}
    remaining = ft + tt + fq + tq
    if not remaining:
        return {"vertices": verts, "faces": []}       # vertices only (a few meshes have no faces)
    sp = L(0x24)
    if sp is None:
        raise ValueError("faces but no drawing stream")
    s = data.file(sp[0])
    i = sp[1] + 4                                     # (the header is not read: the game stops
    texture, colour, first = None, (255, 255, 255), 0  #  when all faces are drawn)
    pos = {k: 0 for k in lists}
    faces = []
    while remaining > 0:
        tag = s[i]
        if tag == 0xFF:
            page, pal = struct.unpack_from("<HH", s, i + 1)
            texture = None if page == 0xFFFF else (page & 0x3FFF, None if pal == 0xFFFF else pal, s[i + 5], page >> 14)
            i += 6
            continue
        if tag == 0xFE:
            colour = tuple(s[i + 1:i + 4])
            i += 4
            continue
        if tag in (0xFC, 0xFD):
            # only in the hero's cross-part mesh: its flat faces join several body parts, so its
            # records take vertices from other parts (HYPOTHESIS: FC = which part, FD = where)
            return {"vertices": verts, "faces": [], "cross_part": ft + fq + tt + tq}
        n, cft, cfq, ctt, ctq = s[i:i + 5]
        i += 5
        remaining -= cft + cfq + ctt + ctq
        for key, count, kind, textured in ((0x28, cft, "tri", False), (0x2C, cfq, "quad", False),
                                           (0x30, ctt, "tri", True), (0x34, ctq, "quad", True)):
            if not count:
                continue
            if lists[key] is None:
                raise ValueError(f"faces in list +0x{key:02X}, which the mesh does not link")
            lf, lo = lists[key]
            ld = data.file(lf)
            for m in range(count):
                e = ld[lo + 4 * (pos[key] + m):lo + 4 * (pos[key] + m) + 4]
                idx = list(e[:3]) if kind == "tri" else quad_corners(e)
                corners = [first + x for x in idx]
                if any(c >= nv for c in corners):
                    raise ValueError("vertex number outside the mesh")
                face = {"kind": kind, "textured": textured, "corners": corners}
                if textured:
                    face["texture"] = texture
                else:
                    face["colour"] = colour
                faces.append(face)
            pos[key] += count
        first += n
    if first != nv or (pos[0x28], pos[0x2C], pos[0x30], pos[0x34]) != (ft, fq, tt, tq):
        raise ValueError("stream totals differ from the mesh's counts")
    return {"vertices": verts, "faces": faces}


def level_meshes(data, textures, level):
    """[(mesh, owner, decoded or None, error)] of a level."""
    gd = textures.levels[level]["sets"][0][2]
    owner = Walker(data, gd).walk()
    out = []
    for mesh, label in owner.items():
        try:
            out.append((mesh, label, decode_mesh(data, mesh), None))
        except ValueError as e:
            out.append((mesh, label, None, str(e)))
    return out


def export(data, textures, level):
    meta_path = os.path.join(TEX, f"MAP{level}_001", "meta.json")
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {"names": [], "palette_global_numbers": []}
    page_of = {n["file"]: k for k, n in enumerate(meta["names"])}
    pal_of = {g: k for k, g in enumerate(meta["palette_global_numbers"])}
    stats, meshes, mesh_id = collections.Counter(), [], {}
    for (f, o), label, m, err in level_meshes(data, textures, level):
        if err:
            stats["meshes that do not decode"] += 1
            continue
        if m is None:
            stats["meshes without vertices"] += 1
            continue
        tris, flats = [], []
        verts = m["vertices"]
        stats["cross-part flat faces"] += m.get("cross_part", 0)
        for face in m["faces"]:
            c = face["corners"]
            parts = [(0, 1, 2)] if face["kind"] == "tri" else [(0, 1, 2), (0, 2, 3)]
            if face["textured"]:
                tex = face["texture"]
                page = page_of.get(tex[0], -1) if tex else -1
                pal = pal_of.get(tex[1], -1) if tex and tex[1] is not None else -1
                tile = tex[2] & 15 if tex else 0
                ox, oy = (tile % 4) * 64, (tile // 4) * 64
                flags = 1 if tex and tex[2] & 0x20 else 0
                for a, b, e in parts:
                    tris.append([c[a], c[b], c[e], page, pal,
                                 ox + verts[c[a]][4], oy + verts[c[a]][3], ox + verts[c[b]][4], oy + verts[c[b]][3],
                                 ox + verts[c[e]][4], oy + verts[c[e]][3], flags])
                stats["faces"] += 1
                stats["unresolved faces"] += page < 0 or pal < 0
            else:
                for a, b, e in parts:
                    flats.append([c[a], c[b], c[e], *face["colour"], 0])
                stats["flat faces"] += 1
        mesh_id[(f, o)] = len(meshes)
        meshes.append({"id": len(meshes), "offset": f"file {f} +0x{o:X}", "owner": label,
                       "vertices": [list(v[:3]) for v in verts], "tris": tris, "flats": flats})
        if m.get("cross_part"):
            meshes[-1]["cross_part"] = m["cross_part"]   # faces not exported (see 0xFC / 0xFD)
        stats["meshes"] += 1
    objects, characters, boss, sector_key = level_objects(data, textures.levels[level]["sets"][0][2], level, mesh_id)
    stats["objects"] = len(objects)
    stats["animated objects"] = sum(1 for x in objects if x["anim"])
    stats["objects with a behaviour record"] = sum(1 for x in objects if x["trigger"])
    out = {"version": "n64_usa", "level": f"MAP{level}", "set": 1, "texture_dir": f"MAP{level}_001",
           "meshes": meshes, "objects": objects, "trigger_characters": characters, "boss_block": boss,
           "sector_key": sector_key, "stats": dict(stats)}
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"MAP{level}_001.json")
    json.dump(out, open(path, "w"), separators=(",", ":"))
    return path, stats


def position_key(points):
    return tuple(sorted(set(tuple(p[:3]) for p in points)))


def cmd_compare(data, textures):
    import lev_data
    total = collections.Counter()
    for level in sorted(textures.levels):
        n64 = level_meshes(data, textures, level)
        keys = collections.Counter(position_key(m["vertices"]) for _, _, m, _ in n64 if m)
        try:
            lv = lev_data.load_set("ps1_jpn", f"MAP{level}", 1)
        except Exception:        # noqa: BLE001  (no PS1 level 22)
            lv = None
        if lv is None:
            print(f"MAP{level}: {len(n64)} meshes, no PS1 level")
            continue
        lv.walk()
        ps1 = collections.Counter()
        for a in lv.atms:
            nv, vl = lv.d[a + 4], lv.link(lv.u32(a + 8))
            if nv and vl is not None:
                ps1[position_key([struct.unpack_from("<3h", lv.d, vl + 8 * i) for i in range(nv)])] += 1
        both = sum((keys & ps1).values())
        only_n64, only_ps1 = sum((keys - ps1).values()), sum((ps1 - keys).values())
        bad = sum(1 for *_, e in n64 if e)
        total.update({"same": both, "n64": only_n64, "ps1": only_ps1, "bad": bad})
        print(f"MAP{level}: {sum(keys.values())} N64 meshes with vertices ({bad} not decodable), "
              f"{sum(ps1.values())} PS1 Japan: {both} with the same vertex positions, {only_n64} only N64, {only_ps1} only PS1")
    print("total:", dict(total))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("export", "compare"))
    ap.add_argument("--level", type=int)
    a = ap.parse_args()
    data = N64Data()
    textures = n64_tex.N64Textures(data.rom)
    if a.command == "compare":
        cmd_compare(data, textures)
        return
    index = []
    for level in sorted(textures.levels) if a.level is None else [a.level]:
        path, stats = export(data, textures, level)
        index.append({"file": os.path.basename(path), "meshes": stats["meshes"], "faces": stats["faces"],
                      "flat_faces": stats["flat faces"]})
        print(f"MAP{level}: {dict(stats)}")
    if a.level is None:
        json.dump(index, open(os.path.join(OUT, "index.json"), "w"))


if __name__ == "__main__":
    main()
