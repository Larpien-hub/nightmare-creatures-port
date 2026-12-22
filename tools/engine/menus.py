"""Print the menu screens of every version of the game, and compare two versions menu by menu.

Why
---
Every menu in the game (main menu, options, pause, saving, cheats, the PC's display and control
set-up) is data: one table of menu records in the game program, each pointing to a list of
entries. The table tells what each version lets the player set, where each screen leads, and
which screens no entry leads to. Read from the PC program first, where the routines that use it
have the developers' names (`init_menu_sel`, `build_menu_action`, `build_menu_move`,
`build_menu_disp`; docs/engine/menus.md), then found in the PS1 and N64 programs, which use the
same records.

Usage (project root)
--------------------
  .venv\\Scripts\\python.exe -I tools\\engine\\menus.py dump VER [--all]
  .venv\\Scripts\\python.exe -I tools\\engine\\menus.py compare VER_A VER_B
  .venv\\Scripts\\python.exe -I tools\\engine\\menus.py where VER

VER = pc, usa, eur, ger, jpn (the PS1 discs) or n64. `dump` prints every menu with its entries
(empty lines left out unless --all), the menus that lead to it, and the entries' flags by name;
`compare` lists every difference in texts, flags and targets; `where` prints where the table
lies in the program.

The records (CONFIRMED in the PC code, the same layout in all six programs)
---------------------------------------------------------------------------
Menu record, 12 bytes (PC `txt_menu`, 0x004BDC98):
  +0  u32  address of the entry list
  +4  s16  number of entries
  +6  s16  menu that the "back" button goes to (255 or 100 and up: none / special)
  +8  s16  not used by the routines read
  +10 s16  the entry under the cursor (set while the menu runs)
Entry, 28 bytes:
  +0  u32  address of the text (some texts are buffers the game rewrites: "Music : On")
  +4  u32  flags (below)
  +8  u16  y and +10 u16 x on screen (0 in the file: worked out when the menu opens, except the
           small in-game boxes, which keep a fixed y)
  +12 s16  the action number of a key set-up line (0..8)
  +14 s16  the menu this entry leads to (flag 0x4); 100 and up are actions (resume, start...)
  +16 s16  a value (on / off, level number, track number, slider position), +18 s16 a second one
  +20, +24 run-time fields (cleared when the menu opens)

How the table is found
----------------------
The text "GAME PAUSED" is the first entry of menu 1 in every version: its address leads to the
entry list, the entry list's address to menu 1's record, and the record before it is menu 0, the
start of the table. The table ends where the records stop making sense (a count above 60 or an
address outside the program). The PS1 programs load at the address in their PS-X EXE header
(+0x18) from file offset 0x800; the N64 program is the cartridge from 0x1000, loaded at
0x80000400, big-endian.

Flags (CONFIRMED in the PC routines, unless marked ?)
----------------------------------------------------
  0x1 cursor here · 0x2 selectable · 0x4 leads to the menu in +14 · 0x10 cursor starts here ·
  0x20 slider bar (value at +16, 0..128) · 0x40 music (PC: on / off; with 0x20: the music volume) · 0x80 brightness value ·
  0x100 / 0x200 / 0x400 statistics lines (items, monsters, time) · 0x800 / 0x1000 screen
  position x / y · 0x2000 level chooser · 0x4000 map view · 0x8000 another text colour ·
  0x20000 the slider sets the sound-effect volume · 0x40000 / 0x80000 fill in the saved games ·
  0x200000 difficulty switch · 0x400000 format the memory card · 0x800000 save (overwrite) ·
  0x1000000 small in-game box ? · 0x2000000 hidden · 0x4000000 cheat entry · 0x8000000 PC
  chooser (resolution, details, control type, key, save slot) · 0x10000000 track chooser ·
  0x20000000 heading (text only) · 0x40000000 (first entry) no band behind the menu.
Unnamed bits are printed in hex.

Limits
------
Only the table is read. What an entry does beyond its flags is in the code
(docs/engine/menus.md says what was read). Menus that the code opens directly (death, game over,
level chooser, messages) have no entry leading to them; `dump` marks them "(opened by code)" only
on the PC, where the decompiled C names `current_menu`, and only for plain "current_menu = N"
lines. Two PC routines open menus through a parameter that the decompiled C does not show:
`init_menu_add` (menus 31-34, read from the machine code) and `init_cheat_add` (the MAP20 test
room, menus 0-24); docs/engine/menus.md section 7 has the full list. Texts are printed as stored;
the PC and PS1 fonts draw the characters ~ } { | and 0x7F-0x87 as button pictures, the N64 font
0x80-0x96 (printed as {7F} and so on).
Game data stays in work/; this tool only reads the user's own copies.
"""
import argparse
import difflib
import os
import re
import struct
import sys

import pefile

PC_EXE = "work/win_iso/disc/fs/DATA/NC.EXE"
PC_C = "work/ghidra/nc_pc/export/decompiled.c"
PS1_EXE = "work/ps1_{}/disc/fs/PSX2.EXE"
N64_ROM = "originals/media/n64_usa/Nightmare Creatures (USA).z64"     # read only
VERSIONS = ("pc", "usa", "eur", "ger", "jpn", "n64")

FLAGS = [
    (0x1, "cursor"), (0x2, "selectable"), (0x4, "goto"), (0x10, "start-here"), (0x20, "slider"),
    (0x40, "music"), (0x80, "brightness"), (0x100, "stat-items"), (0x200, "stat-monsters"),
    (0x400, "stat-time"), (0x800, "screen-x"), (0x1000, "screen-y"), (0x2000, "level-chooser"),
    (0x4000, "map-view"), (0x8000, "colour2"), (0x20000, "effect-volume"),
    (0x40000, "saved-list"), (0x80000, "saved-list2"), (0x200000, "difficulty"),
    (0x400000, "format-card"), (0x800000, "save"), (0x1000000, "box?"), (0x2000000, "hidden"),
    (0x4000000, "cheat"), (0x8000000, "pc-chooser"), (0x10000000, "track-chooser"),
    (0x20000000, "heading"), (0x40000000, "no-band"),
]


def flag_names(f):
    out, rest = [], f
    for bit, name in FLAGS:
        if f & bit:
            out.append(name)
            rest &= ~bit
    if rest:
        out.append(hex(rest))
    return " ".join(out)


class Program:
    """The game program of one version, read as memory (address -> bytes)."""

    def __init__(self, ver):
        self.ver = ver
        if ver == "pc":
            pe = pefile.PE(PC_EXE, fast_load=True)
            self.base, self.mem, self.end = pe.OPTIONAL_HEADER.ImageBase, pe.get_memory_mapped_image(), "<"
            self.lo, self.hi = self.base, self.base + len(self.mem)
        elif ver == "n64":
            with open(N64_ROM, "rb") as f:
                d = f.read()
            self.base, self.mem, self.end = 0x80000400, d[0x1000:0x1000 + 0x100000], ">"
            self.lo, self.hi = self.base, self.base + len(self.mem)
        else:
            with open(PS1_EXE.format(ver), "rb") as f:
                d = f.read()
            self.base, self.mem, self.end = int.from_bytes(d[0x18:0x1C], "little"), d[0x800:], "<"
            self.lo, self.hi = self.base, self.base + len(self.mem)

    def ok(self, a):
        return self.lo <= a < self.hi

    def u32(self, a):
        return struct.unpack_from(self.end + "I", self.mem, a - self.base)[0]

    def s16(self, a):
        return struct.unpack_from(self.end + "h", self.mem, a - self.base)[0]

    def u16(self, a):
        return struct.unpack_from(self.end + "H", self.mem, a - self.base)[0]

    def text(self, a):
        if not self.ok(a):
            return None if a else ""
        o = a - self.base
        e = self.mem.index(b"\0", o)
        s = self.mem[o:e].decode("latin-1")
        return "".join(c if 0x20 <= ord(c) < 0x7F else "{%02X}" % ord(c) for c in s)

    def find_all(self, pattern):
        out, p = [], 0
        while True:
            q = self.mem.find(pattern, p)
            if q < 0:
                return out
            out.append(self.base + q)
            p = q + 1

    def words_equal(self, value):
        return [a for a in self.find_all(struct.pack(self.end + "I", value)) if a % 4 == 0]


def find_table(prog):
    """Address of menu record 0 (see the docstring: GAME PAUSED -> entry list -> menu 1)."""
    for t in prog.find_all(b"GAME PAUSED\0"):
        for entries in prog.words_equal(t):
            for rec in prog.words_equal(entries):
                if 0 < prog.s16(rec + 4) <= 60:
                    return rec - 12
    raise SystemExit(f"{prog.ver}: menu table not found")


def read_menus(prog):
    base = find_table(prog)
    menus, a = [], base
    while True:
        ent, cnt, back = prog.u32(a), prog.s16(a + 4), prog.s16(a + 6)
        if cnt < 0 or cnt > 60 or (ent and not prog.ok(ent)) or (cnt and not ent):
            break
        entries = []
        for i in range(cnt):
            e = ent + 28 * i
            entries.append({
                "text": prog.text(prog.u32(e)), "flags": prog.u32(e + 4),
                "y": prog.u16(e + 8), "x": prog.u16(e + 10), "key": prog.s16(e + 12),
                "target": prog.s16(e + 14), "value": prog.s16(e + 16), "value2": prog.s16(e + 18),
            })
        menus.append({"addr": a, "entries_addr": ent, "back": back, "entries": entries})
        a += 12
    return base, menus


def code_opened(ver):
    """PC only: menu numbers the decompiled C assigns to current_menu directly."""
    if ver != "pc" or not os.path.exists(PC_C):
        return set()
    found = set()
    with open(PC_C, encoding="utf-8", errors="replace") as f:
        for m in re.finditer(r"current_menu = (0x[0-9a-f]+|\d+);", f.read()):
            found.add(int(m.group(1), 0))
    return found


def leads_to(menus):
    to = {}
    for n, m in enumerate(menus):
        for e in m["entries"]:
            if e["flags"] & 0x4:
                to.setdefault(e["target"], set()).add(n)
        if 0 <= m["back"] < len(menus):
            to.setdefault(m["back"], set()).add(f"{n}:back")
    return to


def entry_line(i, e):
    bits = flag_names(e["flags"])
    extra = []
    if e["flags"] & 0x4:
        extra.append(f"-> {e['target']}")
    if e["key"]:
        extra.append(f"key action {e['key']}")
    if e["value"] or e["value2"]:
        extra.append(f"value {e['value']}/{e['value2']}")
    if e["y"]:
        extra.append(f"y {e['y']}")
    return f"   {i:2d} {e['text']!r:44} {bits}" + (("   [" + ", ".join(extra) + "]") if extra else "")


def cmd_dump(ver, show_all):
    prog = Program(ver)
    base, menus = read_menus(prog)
    to, coded = leads_to(menus), code_opened(ver)
    print(f"{ver}: {len(menus)} menus, table at 0x{base:08X}")
    for n, m in enumerate(menus):
        src = sorted(to.get(n, []), key=str)
        how = ("from " + ", ".join(map(str, src))) if src else ""
        if n in coded:
            how += (" " if how else "") + "(opened by code)"
        back = m["back"] if 0 <= m["back"] < len(menus) else "-"
        print(f"menu {n} ({len(m['entries'])} entries, back {back}) {how}")
        for i, e in enumerate(m["entries"]):
            if show_all or e["text"] or e["flags"] & ~0x0:
                if not show_all and not e["text"] and e["flags"] == 0:
                    continue
                print(entry_line(i, e))


def signature(m):
    return {re.sub(r"\s+", " ", e["text"]).strip().lower() for e in m["entries"] if e["text"].strip()}


def similarity(a, b):
    sa, sb = signature(a), signature(b)
    if not sa and not sb:
        return 1.0 if len(a["entries"]) == len(b["entries"]) else 0.4
    return len(sa & sb) / len(sa | sb)


def align_menus(ma, mb, least=0.34):
    """Pair the menus of two versions by their texts (the numbering shifts between versions):
    the pairing with the highest total similarity that keeps both orders (dynamic programming)."""
    n, m = len(ma), len(mb)
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s = similarity(ma[i - 1], mb[j - 1])
            best = max(score[i - 1][j], score[i][j - 1])
            if s >= least:
                best = max(best, score[i - 1][j - 1] + s)
            score[i][j] = best
    pairs, i, j = [], n, m
    while i and j:
        s = similarity(ma[i - 1], mb[j - 1])
        if s >= least and abs(score[i][j] - (score[i - 1][j - 1] + s)) < 1e-9:
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif score[i][j] == score[i - 1][j]:
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


def title(menus, n):
    if not 0 <= n < len(menus):
        return f"{n}"
    texts = [e["text"] for e in menus[n]["entries"] if e["text"].strip()]
    return f"{n} {texts[0]!r}" if texts else f"{n}"


def cmd_compare(va, vb):
    _, ma = read_menus(Program(va))
    _, mb = read_menus(Program(vb))
    pairs = align_menus(ma, mb)
    a2b = dict(pairs)
    print(f"{va}: {len(ma)} menus; {vb}: {len(mb)} menus; {len(pairs)} paired by their texts")
    shifted = [(i, j) for i, j in pairs if i != j]
    if shifted:
        print("numbering differs: " + ", ".join(f"{i}->{j}" for i, j in shifted))
    for i in sorted(set(range(len(ma))) - set(a2b)):
        print(f"only in {va}: menu {title(ma, i)}: " + "; ".join(e["text"] for e in ma[i]["entries"] if e["text"]))
    for j in sorted(set(range(len(mb))) - set(a2b.values())):
        print(f"only in {vb}: menu {title(mb, j)}: " + "; ".join(e["text"] for e in mb[j]["entries"] if e["text"]))
    for i, j in pairs:
        a, b = ma[i], mb[j]
        lines = []
        if a["back"] != b["back"] and a2b.get(a["back"], a["back"]) != b["back"]:
            lines.append(f"   back {a['back']} / {b['back']}")
        ta = [e for e in a["entries"] if e["text"] or e["flags"]]
        tb = [e for e in b["entries"] if e["text"] or e["flags"]]
        sm = difflib.SequenceMatcher(a=[e["text"] for e in ta], b=[e["text"] for e in tb], autojunk=False)
        for op, a0, a1, b0, b1 in sm.get_opcodes():
            if op == "equal":
                for ea, eb in zip(ta[a0:a1], tb[b0:b1]):
                    diff = []
                    if ea["flags"] != eb["flags"]:
                        diff.append(f"flags {flag_names(ea['flags'])} / {flag_names(eb['flags'])}")
                    if ea["flags"] & 0x4 and a2b.get(ea["target"], ea["target"]) != eb["target"]:
                        diff.append(f"leads to {title(ma, ea['target'])} / {title(mb, eb['target'])}")
                    if (ea["key"], ea["value"], ea["value2"]) != (eb["key"], eb["value"], eb["value2"]):
                        diff.append(f"key/value {ea['key']},{ea['value']},{ea['value2']} / "
                                    f"{eb['key']},{eb['value']},{eb['value2']}")
                    if diff:
                        lines.append(f"   {ea['text']!r}: " + "; ".join(diff))
                continue
            for e in ta[a0:a1]:
                lines.append(f"   - {va}: {e['text']!r} {flag_names(e['flags'])}")
            for e in tb[b0:b1]:
                lines.append(f"   + {vb}: {e['text']!r} {flag_names(e['flags'])}")
        if lines:
            print(f"menu {title(ma, i)} / {vb} {j}:")
            print("\n".join(lines))


def cmd_where(ver):
    prog = Program(ver)
    base, menus = read_menus(prog)
    end = base + 12 * len(menus)
    print(f"{ver}: menu table 0x{base:08X}-0x{end:08X} ({len(menus)} records); "
          f"entry lists from 0x{min(m['entries_addr'] for m in menus if m['entries_addr']):08X}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump")
    d.add_argument("ver", choices=VERSIONS)
    d.add_argument("--all", action="store_true", help="also print empty lines")
    c = sub.add_parser("compare")
    c.add_argument("a", choices=VERSIONS)
    c.add_argument("b", choices=VERSIONS)
    w = sub.add_parser("where")
    w.add_argument("ver", choices=VERSIONS)
    args = ap.parse_args()
    if args.cmd == "dump":
        cmd_dump(args.ver, args.all)
    elif args.cmd == "compare":
        cmd_compare(args.a, args.b)
    else:
        cmd_where(args.ver)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
