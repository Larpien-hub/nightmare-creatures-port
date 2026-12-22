#!/usr/bin/env python3
"""
n64_anims.py - the N64 skeletons and animations, for the skeleton viewer, and their comparison
with the PS1.

What they are (CONFIRMED: read from the data of every level, checked against PS1 Japan):
  * Each animation is the PS1's ANM record (docs/formats/animation.md) in a FILE OF ITS OWN: the
    per-level "Pnnx..." files (P + character type + a name such as ATT02, MAR06) and the
    objects' ("PORT1_01" ...). The level's game_data (the structure file, n64_models.py) links to
    them in the PS1 table at 0xF00-0x1200, with the N64's cross-file links.
  * Inside the file everything is big-endian and the record's own links are plain offsets from
    the record's start (not offset + 1): the record (0x24 bytes + one link per keyframe), then the
    keyframes (one triple number per channel), the events, the key times, the easing bytes and the
    table of (x, y, z) triples. +0x00 the name (8 bytes, as on the PS1), +0x09 keyframes, +0x0A
    events, +0x0B channels, +0x0C u16 the record's size, +0x10 flags (0x80 = 1-byte triple
    numbers), +0x14 times, +0x18 triple table, +0x1C events, +0x20 easing, +0x24 + 4k keyframe k.
  * The motion is the PS1 Japan motion, unchanged: same key times, same triple of every channel at
    every key. The events too, except two kinds of reference the converter renumbered: SOUND
    numbers (the level bank's number on the PS1 -> the N64's global bank number + 1, the same
    sound by name) and SECTOR numbers (a door's events: the PS1 sector -> its N64 record, as the
    cartridge's table gives it).
  * Skeletons: MY_TREE keeps its PS1 layout (big-endian, cross-file links): word 1 = first
    child, word 3 = next sibling, +0x10 joint offset (s16 x 3), +0x40 rest angles (s32 x 3). The
    character record (Perso) does not: channel k drives the node in word 0x10 + k (PS1 0x13 + k),
    the default animation is word 0x0D (PS1 0x10), the type byte 0x3D0 (PS1 0x388)
    (n64_models.PERSO_*).

Output for tools/viewers/anims.html: work/viewers/anims/n64_usa/MAPk_001.json in the format of
lev_anims.py (names and events included); game data: local only, never published.

Usage:
  python -I tools/formats/n64_anims.py export             every level
  python -I tools/formats/n64_anims.py compare            per level against PS1 Japan, by name:
                                                          motion, events (sounds and sectors
                                                          compared by what they name)
  python -I tools/formats/n64_anims.py sounds             which N64 sounds the animations play,
                                                          and the sounds neither an animation nor
                                                          a level's role table names
"""
import argparse
import collections
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n64_models  # noqa: E402
import n64_tex  # noqa: E402

OUT = os.path.join("work", "viewers", "anims", "n64_usa")
SOUND_EVENTS = {1, 9, 62}      # character events that play a sound (lev_sound.py); objects: 1, 2
OBJECT_SOUND_EVENTS = {1, 2}


class N64Anim:
    """An ANM record at (file, offset) with its own offsets counted from the record."""

    def __init__(self, data, at):
        f, o = at
        d = data.file(f)
        r = d[o:]
        self.at, self.r = at, r
        self.name = r[:8].split(b"\0")[0].decode("latin-1", "replace")
        self.keys, self.n_events, self.channels = r[9], r[10], r[11]
        self.size = struct.unpack_from(">H", r, 0x0C)[0]
        self.flags = struct.unpack_from(">I", r, 0x10)[0]
        self.p_times, self.p_table, self.p_events, self.p_ease = struct.unpack_from(">4I", r, 0x14)
        if not (0 < self.keys < 128 and 0 < self.channels <= 48) or len(r) < 0x24 + 4 * self.keys:
            raise ValueError("not an animation record")
        self.p_keys = struct.unpack_from(f">{self.keys}I", r, 0x24)
        for p in (self.p_times, self.p_table, *self.p_keys):
            if not 0 < p < len(r):
                raise ValueError("offset outside the file")
        self.times = list(struct.unpack_from(f">{self.keys}H", r, self.p_times))
        self.events = [struct.unpack_from(">4h", r, self.p_events + 8 * e) for e in range(self.n_events)] \
            if self.n_events and 0 < self.p_events < len(r) else []

    def triples(self, k):
        r, p = self.r, self.p_keys[k]
        out = []
        for c in range(self.channels):
            idx = r[p + c] if self.flags & 0x80 else struct.unpack_from(">h", r, p + 2 * c)[0]
            out.append(struct.unpack_from(">3h", r, self.p_table + 6 * idx))
        return out

    def ease(self):
        return list(self.r[self.p_ease:self.p_ease + 2 * self.keys]) if 0 < self.p_ease < len(self.r) else []


def level_anims(data, gd_file):
    """[(slot, at, N64Anim)] of the level's animation table (game_data 0xF00-0x1200)."""
    gd = data.file(gd_file)
    out, seen = [], set()
    for o in range(0xF00, 0x1200, 4):
        at = data.link(struct.unpack_from(">I", gd, o)[0])
        if at is None or at in seen:
            continue
        try:
            a = N64Anim(data, at)
        except (ValueError, struct.error):
            continue
        seen.add(at)
        out.append(((o - 0xF00) // 4, at, a))
    return out


def skeleton(data, perso):
    """Channel k -> node (file, offset), and the parent of every node."""
    nodes = [data.link(data.u32(perso, n64_models.PERSO_SKELETON + k)) for k in range(48)]
    parent = {}
    for n in [x for x in nodes if x is not None]:
        c = data.link(data.u32(n, 1))                       # first child
        while c is not None and c not in parent:
            parent[c] = n
            c = data.link(data.u32(c, 3))                   # next sibling
    return nodes, parent


def export(data, textures, level):
    gd = textures.levels[level]["sets"][0][2]
    anims, index = [], {}
    for slot, at, a in level_anims(data, gd):
        index[at] = len(anims)
        anims.append({"slot": slot, "name": a.name, "channels": a.channels, "times": a.times, "ease": a.ease(),
                      "events": [list(e) for e in a.events],
                      "keys": [[list(t) for t in a.triples(k)] for k in range(a.keys)]})
    gdd = data.file(gd)
    characters, seen = [], set()
    names = n64_models.type_names(data.rom.rom)
    for o, label in [(0, "hero")] + [(o, f"character {(o - 0x130) // 4}") for o in range(0x130, 0x1D4, 4)]:
        p = data.link(struct.unpack_from(">I", gdd, o)[0])
        if p is None or p in seen:
            continue
        seen.add(p)
        f = data.file(p[0])                     # the type with the N64 program's name for it
        if p[1] + n64_models.PERSO_TYPE < len(f):
            t = f[p[1] + n64_models.PERSO_TYPE]
            a = data.link(data.u32(p, n64_models.PERSO_DEFAULT_ANIM))
            name = data.file(a[0])[a[1]:a[1] + 8] if a is not None else b""
            label = f"{label}: {n64_models.lev_data.type_label(t, names)}" + \
                n64_models.lev_data.played_type(name, t, names)
        nodes, parent = skeleton(data, p)
        chan = {n: k for k, n in enumerate(nodes) if n is not None}
        default = data.link(data.u32(p, n64_models.PERSO_DEFAULT_ANIM))
        n_chan = N64Anim(data, default).channels if default is not None and default in index else len(chan)
        out_nodes = []
        for k, n in enumerate(nodes):
            if n is None:
                continue
            nd = data.file(n[0])
            out_nodes.append({"k": k, "parent": chan.get(parent.get(n), -1),
                              "offset": list(struct.unpack_from(">3h", nd, n[1] + 0x10)),
                              "rest": list(struct.unpack_from(">3i", nd, n[1] + 0x40))})
        characters.append({"label": label, "perso": f"file {p[0]} +0x{p[1]:X}", "nodes": out_nodes, "channels": n_chan,
                           "default_anim": index.get(default, -1),
                           "anims": [i for i, a in enumerate(anims) if a["channels"] == n_chan and n_chan]})
    out = {"version": "n64_usa", "level": f"MAP{level}", "set": 1, "characters": characters, "anims": anims}
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"MAP{level}_001.json")
    json.dump(out, open(path, "w"), separators=(",", ":"))
    return path, len(characters), len(anims)


def ps1_anims(level):
    """name -> (lev_data.Level, offset) of PS1 Japan set 1's animations, or None."""
    import lev_data
    try:
        lv = lev_data.load_set("ps1_jpn", f"MAP{level}", 1)
    except Exception:            # noqa: BLE001
        lv = None
    if lv is None:               # (level 22 has no PS1 counterpart)
        return None, None
    out = collections.defaultdict(list)
    for o in range(0xF00, 0x1200, 4):
        off = lv.link(struct.unpack_from("<I", lv.gd, o)[0])
        if off is not None:
            out[lv.d[off:off + 8].split(b"\0")[0].decode("latin-1", "replace")].append(off)
    return lv, out


def cmd_compare(data, textures):
    import lev_anim
    import lev_sound
    import n64_sound
    bank = n64_sound.Bank()
    total = collections.Counter()
    for level in sorted(textures.levels):
        lv, ps1 = ps1_anims(level)
        n64 = {a.name: a for _, _, a in level_anims(data, textures.levels[level]["sets"][0][2])}
        if lv is None:
            print(f"MAP{level}: {len(n64)} animations, no PS1 level")
            continue
        sector_table = None
        e = textures.levels[level]
        if "second_v4" in e and len(data.file(e["second_v4"] + 2)) == 6144:
            sector_table = struct.unpack(">3072H", data.file(e["second_v4"] + 2))
        pb = glob.glob(f"work/ps1_jpn/disc/fs/MAP*/MAP{level}.002")
        ps1bank = lev_sound.Bank(pb[0]) if pb else None
        c = collections.Counter()
        for name, offs in ps1.items():
            if name not in n64:
                c["only PS1"] += len(offs)
                continue
            a, off = n64[name], offs[0]
            p = lev_anim.Anim(lv, off)
            same = p.keys == a.keys and p.channels == a.channels and p.times == a.times and \
                all([tuple(t) for t in p.triples(k)] == a.triples(k) for k in range(a.keys))
            c["same motion" if same else "other motion"] += 1
            evl = lv.link(struct.unpack_from("<I", lv.d, off + 0x1C)[0])
            pev = [struct.unpack_from("<4h", lv.d, evl + 8 * i) for i in range(lv.d[off + 10])] if evl is not None else []
            for x, y in zip(pev, a.events):
                if x == y:
                    c["event identical"] += 1
                elif x[:2] == y[:2] and x[0] in SOUND_EVENTS | OBJECT_SOUND_EVENTS and ps1bank and \
                        0 < x[2] <= len(ps1bank.sounds) and 0 < y[2] <= 260 and \
                        ps1bank.sounds[x[2] - 1].name.upper() == bank.sounds[y[2] - 1].name:
                    c["sound event, same sound"] += 1
                elif x[:2] == y[:2] and sector_table and 0 <= x[2] < 3072 and sector_table[x[2]] == y[2]:
                    c["sector event, same sector"] += 1
                else:
                    c["event differs"] += 1
            if len(pev) != len(a.events):
                c["other number of events"] += 1
        c["only N64"] = sum(1 for n in n64 if n not in ps1)
        total.update(c)
        print(f"MAP{level}: {len(n64)} animations: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items()) if v))
    print("total:", dict(total))


def cmd_sounds(data, textures):
    import n64_sound
    bank = n64_sound.Bank()
    played = collections.defaultdict(set)
    for level in sorted(textures.levels):
        for _, _, a in level_anims(data, textures.levels[level]["sets"][0][2]):
            for typ, time, value, extra in a.events:
                if typ in SOUND_EVENTS | OBJECT_SOUND_EVENTS and 0 < value <= 260:
                    played[value - 1].add(f"MAP{level}")
    roles = n64_sound.role_users()
    music = set()
    import n64_music
    for mod in n64_music.modules():
        music |= {i["sound"] for i in mod.instruments if i["sound"] is not None}
    never = [s.name for s in bank.sounds if s.num not in played and s.num not in roles and s.num not in music]
    print(f"{len(played)} sounds played by animation events; {len(roles)} named by role slots; "
          f"{len(music)} music instruments")
    for name in ("BLAM", "PLIC", "VITRINE8", "ADAMLAF"):
        s = bank.by_name[name]
        print(f"  {name}: events in {sorted(played.get(s.num, []))}, role slots {sorted(roles.get(s.num, {}))}")
    print(f"sounds that neither an event, a role slot nor the music names ({len(never)}): {never}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("export", "compare", "sounds"))
    a = ap.parse_args()
    data = n64_models.N64Data()
    textures = n64_tex.N64Textures(data.rom)
    if a.command == "compare":
        cmd_compare(data, textures)
    elif a.command == "sounds":
        cmd_sounds(data, textures)
    else:
        index = []
        for level in sorted(textures.levels):
            path, n_char, n_anim = export(data, textures, level)
            index.append({"file": os.path.basename(path), "characters": n_char, "anims": n_anim})
            print(f"MAP{level}: {n_char} characters, {n_anim} animations")
        json.dump(index, open(os.path.join(OUT, "index.json"), "w"))


if __name__ == "__main__":
    main()
