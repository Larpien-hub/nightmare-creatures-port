#!/usr/bin/env python3
"""
combat.py - the combat numbers of all six programs (PC, PS1 Europe, Germany, USA, Japan and the
N64): every character type's life record and damage record, read from the user's own copies and
compared with the PC's.

Why
---
Each level set carries two small tables with one row per character type. The **life record**
(8 bytes) says how much life the type has, how often it blocks, how long it burns and how big its
splash is. The **damage record** (one byte per "attack number": 52 on the PC and PS1, 53 on the
N64) says how hard its blows hit and how much each of the hero's attacks, items and objects hurts
it. Nearly all of the game's balance sits in these two tables plus one formula
(`GT_GetSubLiveVal`), so comparing them across the versions shows what each release changed.
Findings: docs/engine/combat.md.

Where the tables are
--------------------
* PC and PS1: in each level set's `game_data` file (MAPn.003 / .007 / .011 = sets 1, 2, 3, that is
  Ignatius, Nadia and "Play Monster"): damage records at +0x5958 (52 bytes x 38 types), life
  records at +0x6110 (8 bytes x 38 types). The PS1 USA files have an older layout and are converted
  first (lev_data.usa_directory_to_standard).
* N64: in each level set's structure file (the set's last cartridge file; RAM 0x800B4B70): damage
  records at +0x1F74 (53 bytes x 39 types), life records at +0x2788 (8 bytes x 39 types, the two
  16-bit fields big-endian). The N64 names a set by the character played: 0 Ignatius, 1 Nadia,
  any other number = the monster type of a Play Monster set. Tags here: "L<level>/<character>".
A level fills only the rows of the types it contains. Every enemy type has one record, the same in
every level; the hero rows change per set (row 0 of a Play Monster set holds the played monster's
numbers).

The life record (8 bytes)
-------------------------
  0     life: 255 = 4,096 internal points (GT_SetPersoLive: points = life x 4096 / 255, halved
        while the character's flag +0x2CC 0x400 is set)
  1     not seen read
  2     burn time (GT_SetPeopleBurned: napalm sets the life to 0 and starts this timer)
  3     a run-time counter into the random table
  4-5   splash size in water (GT_SetPloufWater; 256 for most, 600 for the Thames creature)
  6-7   block chance out of 256 (GT_IsPeopleAble_Protection: blocks when a random byte < value)

The damage record: how a byte is used (GT_GetSubLiveVal)
--------------------------------------------------------
* The hero hits an enemy: hero byte x 120 / 140 / 150 % at weapon level 1 / 2 / 3 (attacks 1-23
  only) / 100, then x the enemy's own byte / 100. So in an enemy's row, the bytes of the hero's
  attacks are "percent taken" (0 = immune, 255 = 2.55 x).
* An enemy hits the hero: the enemy's byte (34-38 are its blows); in the boss levels the hero's
  own byte instead; a trap's blow counts double.
* A hit with no attacker (objects, fire): the victim's own byte (39-51).
* An enemy hits an enemy (only under the ATO item, or by accident): the attacker's byte, halved
  without ATO.
Every result is then scaled like the life (x 4096 / 255), each step truncated. On Easy, enemies
take double damage (not in the demos; not in the boss levels, except in the PS1 USA).
ATTACKS below names every attack number.

Commands
--------
  types [VERSION]           one line per type: life, block, burn, splash and the blows 34-38
  record TYPE [VERSION ...] one type's damage record byte by byte, versions side by side
  diff [VERSION ...]        every value that differs from the PC, with the level sets where it does
  hits [VERSION] [--hero 0|1] [--attack N] [--level 0-3] [--easy]
                            how many hits of one hero attack kill each creature (damage only:
                            blocks, knock-downs and cut limbs are not modelled)
  export                    work/viewers/combat/combat.json for tools/viewers/combat.html
VERSION: pc, eur, ger, usa, jpn, n64 (default pc). A version whose files are not extracted yet is
skipped.

Usage (project root)
--------------------
  .venv\\Scripts\\python.exe -I tools\\engine\\combat.py types n64
  .venv\\Scripts\\python.exe -I tools\\engine\\combat.py record 13 pc usa n64
  .venv\\Scripts\\python.exe -I tools\\engine\\combat.py diff
  .venv\\Scripts\\python.exe -I tools\\engine\\combat.py hits pc --attack 1 --level 2
  .venv\\Scripts\\python.exe -I tools\\engine\\combat.py export

The export holds game data (the numbers of the user's copy): it goes to the git-ignored work/
folder and is never published.
"""
import argparse
import collections
import glob
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools", "formats"))
import lev_data                                            # noqa: E402 (after the path line)
import lev_tex                                             # noqa: E402

DMG, LIFE, TYPES, REC = 0x5958, 0x6110, 38, 52             # PC / PS1 game_data
N64_DMG, N64_LIFE, N64_TYPES, N64_REC = 0x1F74, 0x2788, 39, 53
SET_OF_EXT = {"003": 1, "007": 2, "011": 3}
VERSIONS = collections.OrderedDict([                       # id: (lev_tex source, label)
    ("pc", ("win_iso", "PC")), ("eur", ("ps1_eur", "PS1 Europe")), ("ger", ("ps1_ger", "PS1 Germany")),
    ("usa", ("ps1_usa", "PS1 USA")), ("jpn", ("ps1_jpn", "PS1 Japan")), ("n64", (None, "N64"))])
OUT = os.path.join("work", "viewers", "combat", "combat.json")

# What each attack number (byte of the damage record) is used for, from the PC code
# (docs/engine/combat.md, "Attack numbers"). Group names are only for display.
ATTACKS = [("hold release (held character let go)", "hold")] + \
    [(f"blow, action {a}", "hero") for a in (5, 6, 7, 8)] + \
    [("blow, actions 38 / 39 (second layer)", "hero"), ("never produced", "hero")] + \
    [(f"combo, action {a}", "hero") for a in range(16, 29)] + \
    [("combo action 29: never produced (bug)", "hero"), ("combo, action 30", "hero"),
     ("combo, action 31", "hero"), ("stagger value (not an attack)", "stagger"),
     ("EXP blast (also the ATR / REP effect damage)", "item"), ("ATR effect: touched or not", "item"),
     ("REP effect: touched or not (N64: REP works)", "item"),
     ("FRZ: damage, then freeze (N64: freeze works)", "item"), ("source not found", "item"),
     ("NAP: N64 only, napalm works (PC: never read)", "item"), ("CHC blast", "item"),
     ("source not found", "item"), ("pistol shot", "item"), ("hero action 35; vial hit of value 0", "item"),
     ("enemy blow, other actions", "enemy"), ("enemy blow, action 6", "enemy"),
     ("enemy blow, action 7", "enemy"), ("enemy blow, action 8", "enemy"),
     ("blow, actions 13 / 14 (hero or enemy)", "enemy"), ("object with no owner", "object"),
     ("fire object", "object"), ("forced knock-down (source not traced)", "object"),
     ("thrown object, some fire", "object"), ("thrown by the Demon", "object"),
     ("MAP15 boss-level object", "object"), ("not seen produced", "object"),
     ("MAP16 boss-level object", "object"), ("not seen produced", "object"),
     ("MAP17 boss-level object", "object"), ("MAP17 fire object", "object"),
     ("MAP18 boss-level object", "object"), ("not seen produced", "object"),
     ("N64 only: the CUT vial works", "n64")]
assert len(ATTACKS) == 53
LIFE_FIELDS = [("life", "life (byte 0; 255 = 4,096 points)"), ("b1", "byte 1 (not seen read)"),
               ("burn", "burn time (byte 2)"), ("b3", "byte 3 (run-time counter)"),
               ("splash", "splash size (bytes 4-5)"), ("block", "block chance of 256 (bytes 6-7)")]
UPGRADE = {0: 100, 1: 120, 2: 140, 3: 150}                 # weapon level -> percent (attacks 1-23)
HERO_ATTACKS = [1, 2, 3, 4, 5] + list(range(7, 20)) + [21, 22, 32, 33, 38]   # the ones the hero makes

# Code rules that change what the numbers do (CONFIRMED in code, docs/engine/combat.md):
#   easy_boss       Easy's double damage also in the boss levels MAP15-18 (others: demos and boss
#                   levels excluded; all: demos excluded)
#   easy_hero_half  Easy halves the damage the hero takes
#   easy_block_half Easy halves every type's block chance at level start (game_main_loop_init)
RULES = {v: {"easy_boss": v == "usa", "easy_hero_half": v == "jpn", "easy_block_half": v == "jpn"}
         for v in VERSIONS}


# ------------------------------------------------------------------------------------ reading

def _tables(ver):
    """(tag, life table, damage table, type count, record size) for every level set of a version."""
    if ver == "n64":
        import n64_rom
        rom = n64_rom.N64Rom()
        seen = set()
        for lvl, ch, first, last in sorted(rom.level_sets()):
            if (lvl, ch, last) in seen:
                continue
            seen.add((lvl, ch, last))
            gd = rom.file(last)
            yield (f"L{lvl}/{ch}", gd[N64_LIFE:N64_LIFE + 8 * N64_TYPES],
                   gd[N64_DMG:N64_DMG + N64_REC * N64_TYPES], N64_TYPES, N64_REC)
        return
    src = lev_tex.SOURCES[VERSIONS[ver][0]]
    if not os.path.isdir(src):
        raise FileNotFoundError(src)
    files = []
    for f in glob.glob(src + "/MAP*/MAP*.0*"):
        m = re.fullmatch(r"(MAP(\d+))\.(\d\d\d)", os.path.basename(f), re.I)
        if m and m.group(3) in SET_OF_EXT:
            files.append((int(m.group(2)), SET_OF_EXT[m.group(3)], m.group(1).upper(), f))
    for num, s, level, f in sorted(files):
        with open(f, "rb") as fh:
            gd = lev_data.usa_directory_to_standard(fh.read())
        if len(gd) != lev_data.GD_SIZE:
            raise SystemExit(f"{f}: {len(gd)} bytes, expected {lev_data.GD_SIZE}")
        yield f"{level}/{s}", gd[LIFE:LIFE + 8 * TYPES], gd[DMG:DMG + REC * TYPES], TYPES, REC


def life_fields(raw, ver):
    """The 8 life bytes -> [life, byte 1, burn, byte 3, splash, block] (N64 16-bit fields big-endian)."""
    splash, block = struct.unpack((">" if ver == "n64" else "<") + "2H", bytes(raw[4:8]))
    return [raw[0], raw[1], raw[2], raw[3], splash, block]


def set_role(ver, tag):
    """'ignatius', 'nadia' or 'monster' (a Play Monster set) for a set tag."""
    who = int(tag.split("/")[1])
    if ver == "n64":
        return {0: "ignatius", 1: "nadia"}.get(who, "monster")
    return {1: "ignatius", 2: "nadia"}.get(who, "monster")


def read_version(ver):
    """{type: [{"life": [6 fields], "dmg": [52 or 53 bytes], "sets": [tags]}]}, for each type the
    record found in most level sets first."""
    found = collections.defaultdict(dict)
    for tag, life_tab, dmg_tab, n, size in _tables(ver):
        for t in range(n):
            life = tuple(life_fields(life_tab[8 * t:8 * t + 8], ver))
            dmg = tuple(dmg_tab[size * t:size * (t + 1)])
            if any(life) or any(dmg):
                found[t].setdefault((life, dmg), []).append(tag)
    out = {}
    for t in sorted(found):
        out[t] = sorted(({"life": list(k[0]), "dmg": list(k[1]), "sets": v} for k, v in found[t].items()),
                        key=lambda r: -len(r["sets"]))
    return out


_names = {}


def type_names(ver):
    """The program's own type names ('type N' where it has none)."""
    key = "n64" if ver == "n64" else "pc"
    if key not in _names:
        if key == "n64":
            import n64_rom
            import n64_models
            _names[key] = n64_models.type_names(n64_rom.N64Rom().rom)
        else:
            _names[key] = lev_data.type_names()
    names = _names[key]
    return lambda t: (names[t] if t < len(names) and names[t] else f"type {t}")


def load_all(versions):
    """{version: records} for the versions whose files are there (a note for the others)."""
    out = collections.OrderedDict()
    for v in versions:
        try:
            out[v] = read_version(v)
        except FileNotFoundError as e:
            print(f"({VERSIONS[v][1]}: no files at {e}, skipped)", file=sys.stderr)
    return out


# ------------------------------------------------------------------------------------ comparing

def differences(a, b):
    """[(field, index, value in a, value in b)] between two variants of a type."""
    out = [("life", i, x, y) for i, (x, y) in enumerate(zip(a["life"], b["life"])) if x != y]
    out += [("dmg", i, x, y) for i, (x, y) in enumerate(zip(a["dmg"], b["dmg"])) if x != y]
    if len(a["dmg"]) != len(b["dmg"]):
        longer = a if len(a["dmg"]) > len(b["dmg"]) else b
        out += [("dmg", i, a["dmg"][i] if longer is a else None, b["dmg"][i] if longer is b else None)
                for i in range(min(len(a["dmg"]), len(b["dmg"])), len(longer["dmg"]))]
    return out


def counterpart(variant, candidates):
    """The PC variant to compare a variant with: the one found in most of the same level sets (PS1:
    same file names), else the one with the fewest differing values (N64; its byte 52 ignored)."""
    if not candidates:
        return None
    mine = set(variant["sets"])
    shared = [c for c in candidates if mine & set(c["sets"])]
    if shared:
        return max(shared, key=lambda c: len(mine & set(c["sets"])))
    return min(candidates, key=lambda c: sum(1 for d in differences(variant, c) if None not in d[2:]))


def played_as(recs, variant):
    """For a hero row of a Play Monster set: the other types whose record it copies exactly."""
    return [t for t, vs in recs.items() if t not in (0, 1)
            and any(v["life"] == variant["life"] and v["dmg"] == variant["dmg"] for v in vs)]


def is_monster_row(ver, t, v):
    """Row 0 of Play Monster sets only (it copies the played monster's record)."""
    return t == 0 and all(set_role(ver, s) == "monster" for s in v["sets"])


def pc_ref(ver, pc, t, v, name, pc_name):
    """((type, variant index) of the PC record to compare a variant with, or None, note). Play
    Monster rows go with Play Monster rows; a type the PC lacks goes with the PC type of its name."""
    note = ""
    if is_monster_row(ver, t, v):
        cands = [(0, i) for i, c in enumerate(pc.get(0, [])) if is_monster_row("pc", 0, c)]
    elif t in pc:
        cands = [(t, i) for i in range(len(pc[t]))]
    else:
        same = [u for u in pc if pc_name(u) == name(t)]
        cands = [(u, i) for u in same for i in range(len(pc[u]))]
        if same:
            note = f"not in the PC data, compared with the PC's {name(t)} (type {same[0]})"
    best = counterpart(v, [pc[u][i] for u, i in cands])
    return next(((u, i) for u, i in cands if pc[u][i] is best), None), note


def field_label(field, i):
    if field == "life":
        return LIFE_FIELDS[i][1]
    return f"byte {i} ({ATTACKS[i][0]})"


def short_sets(sets, limit=8):
    return " ".join(sets[:limit]) + (f" ... ({len(sets)} sets)" if len(sets) > limit else "")


# ------------------------------------------------------------------------------------ damage

def points(v):
    """A life or damage byte in internal points (x 4096 / 255, truncated)."""
    return v * 4096 // 255


def hero_hit(hero_dmg, victim_dmg, attack, level=0, easy=False):
    """Points one hero attack takes from an enemy (GT_GetSubLiveVal, hero -> enemy path), x 2 on
    Easy (GT_PersoTouchePersoPower; not in the demos or, except in the USA, the boss levels)."""
    d = hero_dmg[attack]
    if 1 <= attack <= 23 and level:
        d = d * UPGRADE[level] // 100
    d = points(d * victim_dmg[attack] // 100)
    return d * 2 if easy else d


def hits_to_kill(life_byte, damage):
    return None if damage <= 0 else -(-points(life_byte) // damage)


def hero_variant(records, ver, hero):
    """The hero's own record (type 0 in Ignatius's sets, type 1 in Nadia's) found in most sets."""
    role = "ignatius" if hero == 0 else "nadia"
    for v in records.get(hero, []):
        if any(set_role(ver, s) == role for s in v["sets"]):
            return v
    return None


# ------------------------------------------------------------------------------------ commands

def cmd_types(a):
    ver = a.version
    recs = read_version(ver)
    name = type_names(ver)
    print(f"{VERSIONS[ver][1]}: {len(recs)} types with records")
    print(f"{'type':>4} {'name':12} {'life':>4} {'block':>5} {'burn':>4} {'splash':>6}  blows 34-38       records")
    for t, variants in recs.items():
        for k, v in enumerate(variants):
            life, _, burn, _, splash, block = v["life"]
            blows = ",".join(f"{x:3}" for x in v["dmg"][34:39])
            where = f"{len(v['sets'])} sets" if k == 0 else short_sets(v["sets"], 6)
            print(f"{t if k == 0 else '':>4} {name(t) if k == 0 else '  (variant)':12} {life:4} {block:5} "
                  f"{burn:4} {splash:6}  {blows}  {where}")


def cmd_record(a):
    t = a.type
    data = load_all(a.versions or list(VERSIONS))
    cols = [(v, recs[t][0]) for v, recs in data.items() if t in recs]
    if not cols:
        raise SystemExit(f"type {t} has no record in these versions")
    name = type_names(cols[0][0])
    print(f"type {t} ({name(t)}), the record found in most level sets of each version")
    print(f"{'byte':>4}  {'meaning':44}" + "".join(f"{v.upper():>9}" for v, _ in cols))
    for i, (label, _) in enumerate(LIFE_FIELDS):
        vals = [c["life"][i] for _, c in cols]
        print(f"{'L' + str(i):>4}  {label[:44]:44}" + "".join(f"{x:9}" for x in vals) + ("   *" if len(set(vals)) > 1 else ""))
    for i, (label, _) in enumerate(ATTACKS):
        vals = [c["dmg"][i] if i < len(c["dmg"]) else None for _, c in cols]
        if all(x is None for x in vals):
            continue
        cells = "".join(f"{'-' if x is None else x:>9}" for x in vals)
        print(f"{i:4}  {label[:44]:44}{cells}" + ("   *" if len({x for x in vals if x is not None}) > 1 else ""))
    print("* = differs between versions. Other variants of this type:")
    for v, recs in data.items():
        for other in recs.get(t, [])[1:]:
            ds = differences(other, recs[t][0])
            print(f"  {VERSIONS[v][1]} {short_sets(other['sets'])}: "
                  + "; ".join(f"{field_label(f, i)} {y} -> {x}" for f, i, x, y in ds))


def cmd_diff(a):
    wanted = [v for v in (a.versions or list(VERSIONS)) if v != "pc"]
    data = load_all(["pc"] + wanted)
    pc = data.pop("pc")
    pc_name = type_names("pc")
    for ver, recs in data.items():
        name = type_names(ver)
        print(f"===== {VERSIONS[ver][1]} against the PC")
        lines = 0
        for t, variants in recs.items():
            for v in variants:
                ref, note = pc_ref(ver, pc, t, v, name, pc_name)
                p = pc[ref[0]][ref[1]] if ref else None
                if is_monster_row(ver, t, v):
                    mine, theirs = played_as(recs, v), (played_as(pc, p) if p else [])
                    if p is not None and [name(u) for u in mine] == [pc_name(u) for u in theirs]:
                        continue                   # the same monster: its own row reports any change
                    lines += 1
                    print(f"  Play Monster row [{short_sets(v['sets'])}]: plays as "
                          f"{', '.join(name(u) for u in mine) or 'its own record'}"
                          + (f" (PC [{short_sets(p['sets'], 3)}]: {', '.join(pc_name(u) for u in theirs)})" if p else ""))
                    continue
                note = f"; {note}" if note else ""
                if p is None:
                    print(f"  type {t} {name(t)}: not in the PC data; life {v['life'][0]}, block {v['life'][5]} "
                          f"[{short_sets(v['sets'])}]")
                    lines += 1
                    continue
                ds = differences(v, p)
                ds = [d for d in ds if not (d[0] == "dmg" and d[1] >= REC)]          # N64 byte 52: own list
                if not ds:
                    continue
                lines += 1
                label = name(t) if name(t) == pc_name(t) or note else f"{name(t)} / PC {pc_name(t)}"
                print(f"  type {t} {label} [{short_sets(v['sets'])}]  (PC: {short_sets(p['sets'], 3)}{note})")
                for f, i, x, y in ds:
                    print(f"      {field_label(f, i)}: PC {y} -> {x}")
        if ver == "n64":
            zero = [f"{name(t)}" for t, vs in recs.items() if len(vs[0]["dmg"]) > REC and vs[0]["dmg"][REC] == 0]
            print(f"  byte 52 (CUT vial works) = 0 for: {', '.join(zero)}")
        if not lines:
            print("  same numbers as the PC in every level set")


def cmd_hits(a):
    ver = a.version
    recs = read_version(ver)
    name = type_names(ver)
    hero = hero_variant(recs, ver, a.hero)
    if hero is None:
        raise SystemExit("no hero record found")
    atk = a.attack
    print(f"{VERSIONS[ver][1]}: {name(a.hero)} (record of {len(hero['sets'])} sets), attack {atk} "
          f"({ATTACKS[atk][0]}) = {hero['dmg'][atk]}, weapon level {a.level}{', Easy' if a.easy else ''}")
    print(f"{'type':>4} {'name':12} {'life':>5} {'taken %':>7} {'points':>6} {'hits':>5}")
    for t, variants in recs.items():
        if t in (0, 1):
            continue
        v = variants[0]
        d = hero_hit(hero["dmg"], v["dmg"], atk, a.level, a.easy)
        h = hits_to_kill(v["life"][0], d)
        print(f"{t:4} {name(t):12} {v['life'][0]:5} {v['dmg'][atk]:7} {d:6} {'never' if h is None else h:>5}")
    print("Damage only: blocks, knock-downs, cut limbs and the boss-level rules are not modelled.")


def cmd_export(a):
    data = load_all(list(VERSIONS))
    out = {"made_by": "tools/engine/combat.py export",
           "note": "game data from the user's own copy: local only, never published",
           "attacks": [{"n": i, "name": n, "group": g} for i, (n, g) in enumerate(ATTACKS)],
           "life_fields": [{"key": k, "name": n} for k, n in LIFE_FIELDS],
           "upgrade": UPGRADE, "hero_attacks": HERO_ATTACKS, "versions": []}
    pc, pc_name = data.get("pc", {}), type_names("pc")
    for ver, recs in data.items():
        name = type_names(ver)
        types = []
        for t, variants in recs.items():
            vs = []
            for v in variants:
                ref, note = pc_ref(ver, pc, t, v, name, pc_name)
                vs.append({"life": v["life"], "dmg": v["dmg"], "sets": v["sets"],
                           "roles": sorted({set_role(ver, s) for s in v["sets"]}),
                           "pc": list(ref) if ref else None, "note": note,
                           "plays_as": played_as(recs, v) if is_monster_row(ver, t, v) else []})
            types.append({"type": t, "name": name(t), "variants": vs})
        out["versions"].append({"id": ver, "label": VERSIONS[ver][1], "rules": RULES[ver], "types": types})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"wrote {OUT} ({os.path.getsize(OUT):,} bytes; versions: {', '.join(data)})")


def main():
    os.chdir(ROOT)
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("types")
    p.add_argument("version", nargs="?", default="pc", choices=list(VERSIONS))
    p = sub.add_parser("record")
    p.add_argument("type", type=int)
    p.add_argument("versions", nargs="*", choices=list(VERSIONS))
    p = sub.add_parser("diff")
    p.add_argument("versions", nargs="*", choices=list(VERSIONS))
    p = sub.add_parser("hits")
    p.add_argument("version", nargs="?", default="pc", choices=list(VERSIONS))
    p.add_argument("--hero", type=int, default=0, choices=(0, 1))
    p.add_argument("--attack", type=int, default=1, choices=HERO_ATTACKS)
    p.add_argument("--level", type=int, default=0, choices=(0, 1, 2, 3))
    p.add_argument("--easy", action="store_true")
    sub.add_parser("export")
    a = ap.parse_args()
    {"types": cmd_types, "record": cmd_record, "diff": cmd_diff, "hits": cmd_hits, "export": cmd_export}[a.cmd](a)


if __name__ == "__main__":
    main()
