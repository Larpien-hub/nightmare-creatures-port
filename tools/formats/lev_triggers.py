#!/usr/bin/env python3
"""
lev_triggers.py - what sets each level object in motion (doors, gates, traps, crates, bridges ...).

Decoded from the PC program (NC.EXE: set_obj_disp, set_obj_move, add_break_obj and their callers)
and checked on every level's data; see docs/formats/level-data.md "Object triggers".

Every level object (OBJ, game data +0x814, 320 slots) that can change has a behaviour record S
(OBJ word 0). The game runs it as a small state machine, one step per trigger:

    idle --trigger--> state 1 --trigger--> state 2 --trigger--> removed

While in a state the object runs a numbered script every frame (S+0x34 idle, S+0x38 state 1,
S+0x39 state 2; the cases of set_obj_move): rise or sink to a height, fall, play its animation,
wait for characters to die, shake the camera ... Scripts that move the object start the next
state when they arrive. Entering a state can also: swap the model (S word 0 / 1), play a sound
(S+0x3A / 0x3B), wake a character (S+0x3D / 0x3E, character number + 1), break the walls of a
sector (S+0x40 / 0x42), free the object's own sectors, make it vanish, break the objects within
256 units, trigger or reset a linked object (S+0x44 / 0x46), cut the camera to a fixed shot
(S+0x36 = shot number; game data +0x1750, 20-byte records: camera words, then two times;
set_camera_mat), during which enemies and the life bar pause.
OBJ +0x2C (flags word 11) and +0x30 (word 12) switch these on; the bit table is in the docs.
OBJ +0x30 bit 0x1 = never goes past state 1; bit 0x2 = never removed.

What triggers an object (every call of add_break_obj):
  step       the hero walks into sector S+0x48 (OBJ +0x30 bit 0x2000; only while idle), on its
             lower floor; bit 0x2000 in S+0x48 = on its upper floor (hero Perso +0x2C8 bit
             0x10000), an option no level of any version uses
  strike     a blow on one of its sectors (+0x2C bit 0x10000; add_break_obj_kick)
  fire       fire or an explosion nearby (+0x2C bit 0x8000; GT_CheckWeaponsToObj, GT_SetHeroFire)
  object     another object entering a state (its +0x2C bit 0x20000 -> S+0x44 on state 1,
             0x40000 -> S+0x46 on state 2; with its +0x30 bit 0x100 / 0x200 it resets it instead)
  character  a character waking up (Perso +0x2D0 bit 0x80 -> object Perso +0x380, bit 0x800 ->
             Perso +0x382; GT_GestionStBy). A sleeping character (bit 0x20) with bit 0x100 wakes
             when the hero enters a sector of its list 0 (pointer at Perso +0x2B8)
  event 229  a character animation's event 229 whose value is the object's ID (OBJ +0x58)
  script     its own idle script: wait until characters with given IDs (Perso +0x386) are dead,
             or until the hero is in a given sector
  boss       the boss routines through the level's boss block (game data +0x6360, 24 object
             pointers): do_Jose (type 5), do_Yeti (type 7), do_Puit (type 28, the Snake)
  radius     a nearby object entering a state with +0x2C bit 0x80 / 0x100 (within 256 units)
  timer      +0x2C bit 0x8000000 / 0x10000000: the next state follows by itself after 10 frames
             (30 if the state triggers a linked object)
Follow-ups that advance an object already in motion: a moving script arriving (above), a falling
object landing (GT_GravitTombeObj), event 81 in its own animation, and event 70: animation events
55 / 57 / 58 make an object travel (rise / along z / along x, the event's value per frame;
GT_MoveAnimObj), and event 70 lists the sectors where it arrives: entering one starts its next
state (GT_CheckSectorObjAnm; 14 of the 16 moving objects' straight paths reach a listed sector).

Character start positions: Perso +0x27C / +0x284 hold x / z (x 256), CONFIRMED (all 535
characters of the PC levels lie inside a sector); the height is set at run time.

The N64 stores the same records in its own layout (N64Source below; docs/formats/n64-models.md
"Objects"); its sector numbers are translated to the PS1 numbers the map export uses.

Usage:
  python -I tools/formats/lev_triggers.py VERSION LEVEL [SET]   e.g. win_iso MAP0 1, n64_usa MAP22
  python -I tools/formats/lev_triggers.py VERSION --survey      counts over every level set
"""
import argparse
import collections
import glob
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_data  # noqa: E402
import lev_tex  # noqa: E402

OBJ_TABLE, N_OBJ = 0x814, 320          # run time 0x8ead54 .. 0x8eb254
CHAR_TABLE, N_CHAR = 0x130, 40         # run time 0x8ea670 .. 0x8ea710
ANIM_TABLE = range(0xF00, 0x1200, 4)
BOSS_BLOCK, N_BOSS = 0x6360, 24        # run time 0x8f08a0 .. 0x8f08fc
# boss routine per character type (seb_doprg) and the boss-block slots it reads
BOSS_SLOTS = {"do_Jose": set(range(13)), "do_Yeti": {0, 5, 6, 9} | set(range(15, 24)), "do_Puit": {0, 5, 10}}

# set_obj_move's scripts. Heights are absolute (height = -y); "then" = the next state starts when
# the object arrives (cur_obj_move calls add_break_obj). Sector numbers are hard-coded in the program.
SCRIPTS = {
    1: "rises to height 440, then the next state",
    3: "plays its animation",
    4: "slides along x (4 per frame) up to x 17974",
    5: "rises to height 1000, then the next state",
    6: "falls to the floor, then the next state",
    7: "falls and bounces, then the next state",
    8: "sinks to height 200, then the next state",
    9: "sinks to height 370, then the next state",
    10: "rises to height 650, then unblocks sectors 1643, 1864, 1645, 1646 and the next state",
    11: "rises to height 580, then unblocks sectors 1331, 1330 and the next state",
    13: "slides along x (16 per frame), killing the hero within 300 units",
    14: "waits for the hero in sector 2190, then fires and alerts the first Crowley",
    15: "rises to height 680 (unblocks sectors 102, 103, 221 above 516), then the next state",
    16: "rises to height 800, then the next state",
    17: "rises slowly without end, fading to dark",
    18: "sinks out of sight without end",
    19: "unblocks sectors 728, 725, 698, 700, 1043",
    20: "rises to height 730, then the next state",
    21: "sinks to height 64, then the next state",
    22: "rises to height 850, then the next state",
    23: "rises to height 890, then the next state",
    24: "rises to height 800 (8 per frame), then the next state",
    25: "rises to height 610 (5 per frame), then the next state",
    26: "rises to height 740 and unblocks sectors 292, 283, 160, 162, then the next state",
    27: "goes up to height 704 while object ID 2 is idle, down to 448 once it is triggered",
    28: "goes up to height 704 while object ID 22 is in state 1, down to 448 otherwise",
    29: "sinks to height 640 and blocks sectors 1370, 1373, 1381, 1389, then the next state",
    30: "waits until the characters with ID 32 and 35 are dead, then fires",
    31: "rises to height 1000 and unblocks sectors 1456, 1454, 1458, 1459, then the next state",
    32: "waits until the character with ID 21 is dead, then fires",
    33: "plays its animation (silently)",
    34: "rises to height 496 (6 per frame), then the next state",
    35: "slides along x by 128 per trigger, up to five times",
    36: "waits until the characters with ID 2, 3, 4 and 5 are dead, then fires",
    37: "sinks to height 336 and blocks sectors 200-205, then the next state",
    38: "waits until the characters with ID 32, 17 and 19 are dead, then fires",
    50: "sets a game trap (make_game_trap) and fires",
    51: "sets a game trap (make_game_trap) and fires",
    52: "clears game option bit 0x4000 and fires",
    # GT_GravitTombeObj variant bits: 1 = bounces on landing, 2 = the landing shakes the camera
    66: "falls to the floor (the camera shakes), then the next state",
    77: "falls and bounces (the camera shakes), then the next state",
    88: "falls to the floor (the camera shakes; variant 6), then the next state",
    99: "falls and bounces (the camera shakes; variant 7), then the next state",
    100: "shakes the camera",
}
SELF_FIRING = {14: "hero", 30: "kill", 32: "kill", 36: "kill", 38: "kill"}   # idle scripts that trigger the object
KILL_IDS = {30: [32, 35], 32: [21], 36: [2, 3, 4, 5], 38: [32, 17, 19]}
RUNS_AT_START = {3, 33, 27, 28}                                         # idle scripts that move it from the start


def script_text(n):
    if n in SCRIPTS:
        return SCRIPTS[n]
    if 40 <= n <= 45:
        return "plays its sound (loop)"
    return f"script {n}: no such script, does nothing"


def anim_owner(name, names):
    """'P06COU33' -> 'a Crowley animation' (the Pnn prefix is the character type)."""
    m = re.match(r"P(\d\d)", name)
    if m and int(m.group(1)) < len(names) and names[int(m.group(1))]:
        return f"a {names[int(m.group(1))]} animation"
    return "an animation"


class PcSource:
    """Reads a PC / PS1 level set (lev_data.load_set): little-endian, one file, links = offsets."""
    OBJ_TABLE, ANIM_TABLE, BOSS_BLOCK = 0x814, range(0xF00, 0x1200, 4), 0x6360
    BOSS_TYPES = {5: "do_Jose", 7: "do_Yeti", 28: "do_Puit"}         # character type -> routine
    sector_key = "i"                                                  # how the map export numbers sectors

    def __init__(self, lv, names=None):
        self.lv, self.d, self.gd = lv, lv.d, lv.gd
        self.names = names if names is not None else lev_data.type_names()

    def _u(self, fmt, at):
        return struct.unpack_from("<" + fmt, self.d, at)[0]

    def _g32(self, o):
        return struct.unpack_from("<I", self.gd, o)[0]

    def sector(self, n):
        return n

    def objects(self):
        """slot -> the OBJ fields the trigger code reads (OBJ_TABLE: 320 links)."""
        out = {}
        for k in range(N_OBJ):
            ob = self.lv.link(self._g32(self.OBJ_TABLE + 4 * k))
            if ob is None:
                continue
            n_sec = self._u("H", ob + 0x38)
            out[k] = {"at": ob, "S": self.lv.link(self._u("I", ob)), "w11": self._u("I", ob + 0x2C),
                      "w12": self._u("I", ob + 0x30), "id": self._u("H", ob + 0x58),
                      "pos": list(struct.unpack_from("<3h", self.d, ob + 0x18)),
                      "cell": (self._u("H", ob + 0x34), self._u("H", ob + 0x36)),
                      "sectors": [self._u("H", ob + 0x3A + 2 * i) for i in range(min(n_sec, 5))]}
        return out

    # the behaviour record S (the same layout in every version)
    def b(self, S, off):
        return self.d[S + off]

    def s16(self, S, off):
        return self._u("h", S + off)

    def u16(self, S, off):
        return self._u("H", S + off)

    def has_link(self, S, off):
        return self.lv.link(self._u("I", S + off)) is not None

    def _events(self, a):
        n_ev, ev_at = self.d[a + 10], self.lv.link(self._u("I", a + 0x1C))
        return [struct.unpack_from("<4h", self.d, ev_at + 8 * i) for i in range(n_ev)] if ev_at is not None else []

    def anim_events(self, S):
        """[(type, time, value, extra)] of the object's own animation (S word 5)."""
        a = self.lv.link(self._u("I", S + 0x14))
        return self._events(a) if a is not None else []

    def anims(self):
        """[(name, events)] of the level's animation table."""
        out, seen = [], set()
        for o in self.ANIM_TABLE:
            a = self.lv.link(self._g32(o))
            if a is None or a in seen:
                continue
            seen.add(a)
            out.append((self.d[a:a + 8].split(b"\0")[0].decode("latin-1"), self._events(a)))
        return out

    def characters(self):
        """slot -> the Perso fields the trigger code reads."""
        out = {}
        for c in range(N_CHAR):
            p = self.lv.link(self._g32(CHAR_TABLE + 4 * c))
            if p is None:
                continue
            f, wake = self._u("I", p + 0x2D0), []
            if f & 0x100:                              # wakes when the hero enters a sector of list 0
                lst = self.lv.link(self._u("I", p + 0x2B8))
                if lst is not None:
                    wake = [self._u("H", lst + 2 + 2 * i) for i in range(self._u("H", lst))]
            out[c] = {"type": self.d[p + 0x388], "flags": f, "id": self._u("H", p + 0x386), "wake": wake,
                      "pos": [self._u("i", p + 0x27C) >> 8, self._u("i", p + 0x284) >> 8],
                      "walls": (self._u("H", p + 0x37C), self._u("H", p + 0x37E)),
                      "objects": (self._u("H", p + 0x380), self._u("H", p + 0x382))}
        return out

    def boss(self):
        """[(slot, object record or None)] of the boss block."""
        return [(i, self.lv.link(self._g32(self.BOSS_BLOCK + 4 * i))) for i in range(N_BOSS)]


class N64Source(PcSource):
    """Reads an N64 level (n64_models.N64Data; CONFIRMED in the N64 program and on all 22 levels,
    docs/formats/n64-models.md "Objects"): big-endian, records spread over files, links = (file,
    offset). The game_data tables moved: objects +0x83C, animations +0xF34, boss block +0x2A04.
    OBJ is laid out anew: +0x00 S, +0x04 tree, +0x0C x, y, z, +0x14 angles, +0x1C colour,
    +0x20 / +0x24 flags (PC +0x2C / +0x30), +0x28 sector count, +0x2A sectors, +0x38 state
    counter, +0x3A ID, +0x3C / +0x3E grid cell. Perso: the fields sit 0x44 bytes later than on
    the PC up to +0x37E, 0x48 from +0x380 (x / z +0x2C0 / +0x2C8, flags +0x314, wake lists
    +0x2FC, walls +0x3C0 / +0x3C2, objects +0x3C8 / +0x3CA, ID +0x3CE, type +0x3D0). Sector
    numbers are N64 records: translated to the PS1 numbers through the cartridge's table (as the
    N64 map export numbers its sectors, lev_map.n64_numbering); MAP20 and MAP22 have no table and
    keep record numbers (sector_key "n64_record")."""
    OBJ_TABLE, ANIM_TABLE, BOSS_BLOCK = 0x83C, range(0xF34, 0x1234, 4), 0x2A04
    BOSS_TYPES = {5: "do_Jose", 7: "do_Yeti", 27: "do_Puit"}         # N64 type numbers (27 = Snake)

    def __init__(self, data, level, names=None):
        import n64_anims                                # noqa: E402 (N64 only)
        import n64_models                               # noqa: E402
        self.data, self.n64_anims = data, n64_anims
        if not hasattr(data, "levels"):
            data.levels = data.rom.levels()
        e = data.levels[level]
        self.gd_file = e["sets"][0][2]
        self.gd = data.file(self.gd_file)
        self.names = names if names is not None else n64_models.type_names(data.rom.rom)
        self.table = None
        if "second_v4" in e and len(data.file(e["second_v4"] + 2)) == 6144:
            ps1 = struct.unpack(">3072H", data.file(e["second_v4"] + 2))
            self.table = {rec: n for n, rec in enumerate(ps1) if rec != 3072}
        self.sector_key = "i" if self.table else "n64_record"

    def _at(self, at, fmt, off):
        return struct.unpack_from(">" + fmt, self.data.file(at[0]), at[1] + off)[0]

    def _g32(self, o):
        return struct.unpack_from(">I", self.gd, o)[0]

    def sector(self, n):
        return n if self.table is None else self.table.get(n, 10000 + n)

    def objects(self):
        out = {}
        for k in range(N_OBJ):
            at = self.data.link(self._g32(self.OBJ_TABLE + 4 * k))
            if at is None:
                continue
            n_sec = self._at(at, "H", 0x28)
            out[k] = {"at": at, "S": self.data.link(self._at(at, "I", 0)), "w11": self._at(at, "I", 0x20),
                      "w12": self._at(at, "I", 0x24), "id": self._at(at, "H", 0x3A),
                      "pos": [self._at(at, "h", 0x0C + 2 * i) for i in range(3)],
                      "cell": (self._at(at, "H", 0x3C), self._at(at, "H", 0x3E)),
                      "sectors": [self.sector(self._at(at, "H", 0x2A + 2 * i)) for i in range(min(n_sec, 5))]}
        return out

    def b(self, S, off):
        return self.data.file(S[0])[S[1] + off]

    def s16(self, S, off):
        return self._at(S, "h", off)

    def u16(self, S, off):
        return self._at(S, "H", off)

    def has_link(self, S, off):
        return self.data.link(self._at(S, "I", off)) is not None

    def _events_of(self, at):
        try:
            return [tuple(e) for e in self.n64_anims.N64Anim(self.data, at).events]
        except (ValueError, struct.error):
            return []

    def anim_events(self, S):
        a = self.data.link(self._at(S, "I", 0x14))
        return self._events_of(a) if a is not None else []

    def anims(self):
        out, seen = [], set()
        for o in self.ANIM_TABLE:
            at = self.data.link(self._g32(o))
            if at is None or at in seen:
                continue
            seen.add(at)
            try:
                a = self.n64_anims.N64Anim(self.data, at)
            except (ValueError, struct.error):
                continue
            out.append((a.name, [tuple(e) for e in a.events]))
        return out

    def characters(self):
        out = {}
        for c in range(N_CHAR):
            p = self.data.link(self._g32(CHAR_TABLE + 4 * c))
            if p is None:
                continue
            f, wake = self._at(p, "I", 0x314), []
            if f & 0x100:
                lst = self.data.link(self._at(p, "I", 0x2FC))
                if lst is not None:
                    wake = [self.sector(self._at(lst, "H", 2 + 2 * i)) for i in range(self._at(lst, "H", 0))]
            out[c] = {"type": self.data.file(p[0])[p[1] + 0x3D0], "flags": f, "id": self._at(p, "H", 0x3CE), "wake": wake,
                      "pos": [self._at(p, "i", 0x2C0) >> 8, self._at(p, "i", 0x2C8) >> 8],
                      "walls": (self._at(p, "H", 0x3C0), self._at(p, "H", 0x3C2)),
                      "objects": (self._at(p, "H", 0x3C8), self._at(p, "H", 0x3CA))}
        return out

    def boss(self):
        return [(i, self.data.link(self._g32(self.BOSS_BLOCK + 4 * i))) for i in range(N_BOSS)]


def level_triggers(lv=None, names=None, src=None):
    """Return {"objects": {k: info}, "characters": {c: info}, "boss": [...], "sector_key": ...} for
    one level set: lv = a PC / PS1 set (lev_data.load_set), or src = a source (N64Source)."""
    src = src if src is not None else PcSource(lv, names)
    names = src.names
    raw = src.objects()
    by_off = {r["at"]: k for k, r in raw.items()}

    chars = {}
    for c, ch in src.characters().items():
        t, f = ch["type"], ch["flags"]
        chars[c] = {"index": c, "id": ch["id"], "type": t,
                    "label": f"character {c}: {names[t] if t < len(names) and names[t] else 'type'} (type {t})",
                    "pos": ch["pos"], "asleep": bool(f & 0x20), "wake_sectors": ch["wake"],   # translated by the source
                    "on_wake": {"object": ch["objects"][0] if f & 0x80 else None,
                                "walls": src.sector(ch["walls"][0]) if f & 0x40 else None},
                    "later": {"object": ch["objects"][1] if f & 0x800 else None,
                              "walls": src.sector(ch["walls"][1]) if f & 0x400 else None}}
    char_by_id = collections.defaultdict(list)
    for c, ch in chars.items():
        char_by_id[ch["id"]].append(c)

    ev229 = collections.defaultdict(list)              # object ID -> animation names with event 229
    for nm, evs in src.anims():
        for t, _, v, _ in evs:
            if t == 229 and nm not in ev229[v]:
                ev229[v].append(nm)

    boss_types = {ch["type"] for ch in chars.values()} & set(src.BOSS_TYPES)
    boss = []
    for i, p in src.boss():
        if p is not None:
            users = [src.BOSS_TYPES[t] for t in boss_types if i in BOSS_SLOTS[src.BOSS_TYPES[t]]]
            boss.append({"slot": i, "object": by_off.get(p), "routines": users})

    objects = {}
    for k, r in raw.items():
        S = r["S"]
        if S is None:
            continue
        w11, w12 = r["w11"], r["w12"]
        info = {"index": k, "id": r["id"], "pos": r["pos"], "sectors": r["sectors"], "flags": [w11, w12],
                "idle": None, "states": [], "triggers": [], "links": [], "kind": "none"}
        idle = src.b(S, 0x34)
        notes = []
        if idle:
            notes.append(script_text(idle))
        if w12 & 0x200000 and not w11 & 1:
            notes.append("harmful to touch")
        if w11 & 0x40000000:
            notes.append("a pick-up")
        info["idle"] = "; ".join(notes) or None
        stay1, stay2 = bool(w12 & 1), bool(w12 & 2)
        for n, (scr, alt, snd, wake, wbit, woff, free, gone, rad, lbit, loff, rbit, harm, spark) in enumerate((
                (0x38, 0x00, 0x3A, 0x3D, 0x80000, 0x40, 0x200000, 0x400000, 0x80, 0x20000, 0x44, 0x100, 0x400000, 0x10000),
                (0x39, 0x04, 0x3B, 0x3E, 0x100000, 0x42, 0x800000, 0x1000000, 0x100, 0x40000, 0x46, 0x200, 0x800000, 0x20000)), 1):
            if n == 2 and stay1:
                break
            eff = []
            sc = src.b(S, scr)
            if src.has_link(S, alt):
                eff.append("changes its model")
            if src.b(S, snd) and sc not in (7, 77, 99):
                v = src.b(S, snd)
                eff.append(f"sound {v}" if v < 10 else f"sound {v} (everywhere)" if v < 20 else "stops its sound loop")
            if src.b(S, wake):
                c = src.b(S, wake) - 1
                eff.append(f"wakes character {c}")
                info["links"].append({"to": "character", "index": c, "state": n})
            if w11 & wbit:
                s = src.sector(src.s16(S, woff))
                eff.append(f"breaks the walls of sector {s}")
                info["links"].append({"to": "walls", "sector": s, "state": n})
            if w11 & free:
                eff.append("frees its sectors")
            if w11 & gone:
                eff.append("vanishes")
            if w11 & rad:
                eff.append("breaks the objects within 256 units")
            if w11 & lbit:
                t = src.s16(S, loff)
                how = "resets" if w12 & rbit else "triggers"
                eff.append(f"{how} object {t}")
                info["links"].append({"to": "object", "index": t, "state": n, "how": how})
            if n == 1 and w12 & 0x1000 and src.b(S, 0x36):
                eff.append(f"cuts to camera shot {src.b(S, 0x36)}")
            if w12 & harm:
                eff.append("becomes harmful to touch")
            if w12 & spark:
                eff.append("sparkles")
            then = None
            if (w11 & (0x8000000 if n == 1 else 0x10000000)) and not (stay1 if n == 1 else stay2):
                then = f"after {30 if w11 & lbit else 10} frames: " + ("state 2" if n == 1 else "removed")
            info["states"].append({"n": n, "script": script_text(sc) if sc else None, "effects": eff, "then": then})
        if not stay1 and not stay2:
            fin = ["vanishes", "frees its sectors"] if not w12 & 0x2000000 else ["stays"]
            if src.b(S, 0x3F):
                fin.insert(0, f"sound {src.b(S, 0x3F)}")
            info["states"].append({"n": 3, "script": None, "effects": fin, "then": None})
        # incoming triggers that the object's own record shows
        if w12 & 0x2000:
            s = src.sector(src.u16(S, 0x48) & 0xDFFF)
            floor = "upper" if src.u16(S, 0x48) & 0x2000 else "lower"      # upper: used by no level
            info["triggers"].append({"kind": "step", "sector": s, "floor": floor,
                                     "text": f"the hero walks into sector {s}"
                                             + (" on its upper floor" if floor == "upper" else "")})
        if w11 & 0x10000:
            info["triggers"].append({"kind": "strike", "text": "a blow on one of its sectors"})
        if w11 & 0x8000:
            info["triggers"].append({"kind": "fire", "text": "fire or an explosion nearby"})
        if idle in SELF_FIRING:
            if idle == 14:
                info["triggers"].append({"kind": "script", "sector": 2190, "text": "the hero in sector 2190 (script 14)"})
            else:
                who = [c for i in KILL_IDS[idle] for c in char_by_id.get(i, [])]
                info["triggers"].append({"kind": "script", "characters": who,
                                         "text": f"the death of characters {', '.join(map(str, who)) or '(none here)'} (script {idle})"})
        if idle in RUNS_AT_START or 40 <= idle <= 45:
            info["triggers"].append({"kind": "start", "text": "runs from the start (" + script_text(idle) + ")"})
        for nm in ev229.get(r["id"], []):
            info["triggers"].append({"kind": "event229", "anim": nm, "text": f"event 229 of {nm} ({anim_owner(nm, names)})"})
        evs = src.anim_events(S)
        follow = []
        for t, tm, v, _ in evs:
            if t in (55, 57, 58):                      # GT_GenObjectMessagesObj: mode 3 / 1 / 2, speed = value
                follow.append({"kind": "travel", "axis": {55: "up", 57: "z", 58: "x"}[t], "speed": v,
                               "text": f"travels {'up' if t == 55 else 'along ' + {57: 'z', 58: 'x'}[t]} "
                                       f"({v} per frame) from animation time {tm}"})
            elif t == 81:
                follow.append({"kind": "advance", "text": f"its animation starts the next state at time {tm} (event 81)"})
            elif t == 82:
                follow.append({"kind": "vanish", "text": f"vanishes at animation time {tm} (event 82)"})
        e70 = [src.sector(v) for t, _, v, _ in evs if t == 70]
        if e70:
            follow.append({"kind": "arrive", "sectors": e70,
                           "text": f"arriving in sector {', '.join(map(str, e70))} starts its next state (event 70)"})
        if follow:
            info["follow"] = follow
        objects[k] = info

    # incoming triggers that other records show
    for k, info in objects.items():
        for ln in info["links"]:
            if ln["to"] == "object" and ln["index"] in objects and ln["index"] != k:
                objects[ln["index"]]["triggers"].append({"kind": "object", "index": k, "state": ln["state"], "how": ln["how"],
                                                          "text": f"object {k} entering state {ln['state']}" +
                                                                  (" (resets it)" if ln["how"] == "resets" else "")})
        w11 = info["flags"][0]
        for bit, n in ((0x80, 1), (0x100, 2)):
            if not w11 & bit:
                continue
            r0 = raw[k]
            for j, other in objects.items():
                r1 = raw[j]
                if j != k and abs(r1["cell"][0] - r0["cell"][0]) <= 1 and abs(r1["cell"][1] - r0["cell"][1]) <= 1 and \
                        (r1["pos"][0] - r0["pos"][0]) ** 2 + (r1["pos"][2] - r0["pos"][2]) ** 2 <= 256 ** 2:
                    other["triggers"].append({"kind": "radius", "index": k, "state": n,
                                              "text": f"object {k} breaking nearby (state {n})"})
    for c, ch in chars.items():
        for key, when in (("on_wake", "wakes"), ("later", "is woken again")):
            t = ch[key]["object"]
            if t is not None and t in objects:
                objects[t]["triggers"].append({"kind": "character", "index": c, "text": f"character {c} {when}" +
                                               (f" (it wakes when the hero enters sector {', '.join(map(str, ch['wake_sectors']))})"
                                                if key == "on_wake" and ch["wake_sectors"] else "")})
    for b in boss:
        if b["object"] in objects:
            objects[b["object"]]["triggers"].append({"kind": "boss", "slot": b["slot"], "routines": b["routines"],
                                                     "text": f"boss block slot {b['slot']} (" +
                                                             (", ".join(b["routines"]) or "no routine of this level reads it") + ")"})
    order = ["step", "strike", "fire", "character", "event229", "script", "boss", "object", "radius", "start"]
    for info in objects.values():
        kinds = [t["kind"] for t in info["triggers"]]
        # main kind (viewer colour); a hazard that hurts from the start needs no trigger
        info["kind"] = min(kinds, key=order.index) if kinds else \
            "hazard" if info["idle"] and "harmful to touch" in info["idle"] else "none"
    involved = set()
    for info in objects.values():
        for t in info["triggers"]:
            if t["kind"] == "character":
                involved.add(t["index"])
            if t["kind"] == "script":
                involved.update(t.get("characters", []))
        for ln in info["links"]:
            if ln["to"] == "character":
                involved.add(ln["index"])
    for c, ch in chars.items():
        if ch["on_wake"]["walls"] is not None or ch["later"]["walls"] is not None:
            involved.add(c)
    return {"objects": objects, "characters": {c: chars[c] for c in sorted(involved) if c in chars}, "boss": boss,
            "sector_key": src.sector_key}


def describe(info):
    """Readable lines for one object."""
    out = [f"object {info['index']} (ID {info['id']}) at x {info['pos'][0]}, z {info['pos'][2]}, height {-info['pos'][1]}"
           f"{', sectors ' + ', '.join(map(str, info['sectors'])) if info['sectors'] else ' (no sectors)'}"]
    out.append("  triggered by: " + ("; ".join(t["text"] for t in info["triggers"]) or "nothing found"))
    if info["idle"]:
        out.append("  idle: " + info["idle"])
    for f in info.get("follow", []):
        out.append("  its animation: " + f["text"])
    if info["triggers"] and not any(t["kind"] != "start" for t in info["triggers"]):
        return out                                   # nothing can move it past idle
    for st in info["states"]:
        parts = ([st["script"]] if st["script"] else []) + st["effects"]
        name = "removed" if st["n"] == 3 else f"state {st['n']}"
        out.append(f"  {name}: " + ("; ".join(parts) or "nothing visible") + (f"; {st['then']}" if st["then"] else ""))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", choices=sorted(lev_tex.SOURCES) + ["n64_usa"])
    ap.add_argument("level", nargs="?")
    ap.add_argument("set", nargs="?", type=int, default=1)
    ap.add_argument("--survey", action="store_true")
    a = ap.parse_args()
    n64 = None
    if a.version == "n64_usa":                         # the N64: one set per level, MAPk = level k
        import n64_models                               # noqa: E402
        n64 = n64_models.N64Data()
        n64.levels = n64.rom.levels()

    def load(level, set_no):
        if n64 is not None:
            return level_triggers(src=N64Source(n64, int(level[3:])))
        return level_triggers(lev_data.load_set(a.version, level, set_no), names)

    names = lev_data.type_names()
    if not a.survey:
        t = load(a.level, a.set)
        print(f"{a.level} set {a.set} ({a.version}): {len(t['objects'])} objects with a behaviour record")
        kinds = collections.Counter(info["kind"] for info in t["objects"].values())
        print("main trigger per object: " + ", ".join(f"{k} {n}" for k, n in kinds.most_common()))
        for info in t["objects"].values():
            if info["kind"] == "none" and not info["idle"] and not any(st["script"] or st["effects"] for st in info["states"][:2]):
                continue
            print("\n".join(describe(info)))
        for c, ch in t["characters"].items():
            bits = []
            if ch["wake_sectors"]:
                bits.append(f"wakes when the hero enters sector {', '.join(map(str, ch['wake_sectors']))}")
            for key, when in (("on_wake", "on waking"), ("later", "when woken again")):
                if ch[key]["object"] is not None:
                    bits.append(f"{when} triggers object {ch[key]['object']}")
                if ch[key]["walls"] is not None:
                    bits.append(f"{when} breaks the walls of sector {ch[key]['walls']}")
            print(f"{ch['label']}, ID {ch['id']}, at x {ch['pos'][0]}, z {ch['pos'][1]}: " + ("; ".join(bits) or "(named by a script)"))
        if t["boss"]:
            print("boss block: " + ", ".join(f"slot {b['slot']} -> object {b['object']} ({', '.join(b['routines']) or 'unread'})" for b in t["boss"]))
        return
    kinds, scripts, st = collections.Counter(), collections.Counter(), collections.Counter()
    lonely = []
    jobs = [(f"MAP{k}", 1) for k in sorted(n64.levels)] if n64 is not None else \
        [(os.path.basename(dd).split("_")[0], {"001": 1, "005": 2, "009": 3}[os.path.basename(dd).split("_")[1]])
         for dd in sorted(glob.glob(f"work/viewers/textures/{a.version}/MAP*_0*"))]
    for lvl, s in jobs:
        t = load(lvl, s)
        st["level sets"] += 1
        for info in t["objects"].values():
            st["objects with a behaviour record"] += 1
            scripts[info["kind"]] += 1
            for kd in {tr["kind"] for tr in info["triggers"]}:
                kinds[kd] += 1
            for f in {f["kind"] for f in info.get("follow", [])}:
                st[f"animation follow-up: {f}"] += 1
            if info["kind"] == "none":
                active = any(x["script"] or x["effects"] for x in info["states"][:2])
                st["no trigger, with something to do" if active else "no trigger, nothing to do"] += 1
                if active:
                    lonely.append(f"{lvl}/{s} object {info['index']}: " + " | ".join(x.strip() for x in describe(info)[2:]))
        st["characters with object or wall links"] += len(t["characters"])
        st["boss block entries"] += len(t["boss"])
    print(dict(st))
    print("objects with at least one trigger of each kind:", dict(kinds.most_common()))
    print("objects by main kind:", dict(scripts.most_common()))
    print("objects with something to do but no trigger found:")
    print("\n".join(lonely))


if __name__ == "__main__":
    main()
