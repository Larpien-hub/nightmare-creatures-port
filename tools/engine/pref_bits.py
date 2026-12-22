#!/usr/bin/env python3
"""
pref_bits.py - list, for every bit of the two game flag words, which PC routines set, clear,
toggle and test it.

Why
---
The game keeps its global state in a small structure the PC program calls `game_pref` (on the PS1
it sits at the top of RAM, 0x801FFF80). Its first two 32-bit words are flag words: word 0
(`game_pref+0`: modes, level flags, pause, death, boss levels ...) and word 1 (`game_pref+4`:
cheats, difficulty, item effects ...). To name a bit you need to see every routine that touches
it, and the decompiled C writes those uses in several shapes. This tool finds them in the Ghidra
export of NC.EXE (which has the developers' routine names) and prints one line per bit.
The meanings found with it are in docs/engine/game-flags.md.

What it recognises (one line of C at a time)
--------------------------------------------
* the word itself: `*(uint *)game_pref`, `*game_pref` (byte 0 of word 0),
  `*(uint *)(game_pref + 4)`;
* a local copy of the word's value made earlier in the same routine
  (`uVar1 = *(uint *)game_pref;` ... `uVar1 & 0x30`), forgotten when the variable is reassigned;
* a local copy of the pointer (`puVar2 = game_pref;` ... `*(uint *)(puVar2 + 4) & 0x800`);
* single bytes of the two words (`game_pref[4] & 0x40` is word 1, bit 0x40; `game_pref[3] & 4`
  is word 0, bit 0x04000000).

An assignment `W = W | C` sets the bits of C, `W = W ^ C` toggles them, and `W = W & C` with 16
or more bits in C clears the bits missing from C. Any other `& C` (fewer than 16 bits) is a test.
Writes of a computed value (`W = W | variable`, `W = variable`) are listed separately, because
they can set any bit (example: `GT_InitMeteo` ORs in the level's flag word).

Limits: one line at a time, so a test split over two lines with the word on the first is missed;
tests through function arguments or other structures are not followed. Ghidra also hides the
register arguments of `__fastcall` routines: `GetMyCurrentTime` receives word 0's bits 0x10 and
0x20 in ECX and EDX, which the C does not show. The machine code can be searched for what this
misses (docs/engine/game-flags.md says what was checked that way).

Usage (project root)
--------------------
  .venv\\Scripts\\python.exe -I tools\\engine\\pref_bits.py [DECOMPILED_C] [--word 0|1] [--bit 0x10] [--all-names]

DECOMPILED_C defaults to work/ghidra/nc_pc/export/decompiled.c (made by tools/ghidra/analyze.sh).
--all-names prints every routine instead of the first few.
"""
import argparse
import re
from collections import defaultdict

NUM = r"(0x[0-9a-fA-F]+|\d+)"
WORD_PATTERNS = {
    0: [r"\*\(uint \*\)game_pref(?![\w\[])", r"\*\(int \*\)game_pref(?![\w\[])", r"\*game_pref(?![\w\[])"],
    1: [r"\*\(uint \*\)\(game_pref \+ 4\)", r"\*\(int \*\)\(game_pref \+ 4\)"],
}


def bits_of(value):
    return [1 << i for i in range(32) if value >> i & 1]


def scan(path):
    uses = defaultdict(lambda: defaultdict(set))       # (word, bit) -> kind -> routines
    computed = defaultdict(set)                         # word -> routines writing a computed value
    func, value_alias, ptr_alias = "?", {}, set()
    for line in open(path, encoding="latin-1"):
        m = re.match(r"// ==== (\S+) @", line)
        if m:
            func, value_alias, ptr_alias = m.group(1), {}, set()
            continue
        # forget value copies that are reassigned from something else
        for a in re.finditer(r"\b(\w+) = ([^;]*);", line):
            if a.group(1) in value_alias and "game_pref" not in a.group(2):
                del value_alias[a.group(1)]
        for p in re.finditer(r"\b(\w+) = (?:\(uint \*\))?game_pref;", line):
            ptr_alias.add(p.group(1))
        for word, pats in WORD_PATTERNS.items():
            words = list(pats)
            for p in ptr_alias:
                P = re.escape(p)
                words += ([r"\*\(uint \*\)%s(?![\w\[])" % P, r"\*%s(?![\w\[])" % P] if word == 0
                          else [r"\*\(uint \*\)\(%s \+ 4\)" % P, r"%s\[1\]" % P])
            for a in re.finditer(r"\b(\w+) = (?:%s)\s*[;,)]" % "|".join(words), line):
                value_alias[a.group(1)] = word
            tests = words + [r"\b%s\b" % re.escape(v) for v, w in value_alias.items() if w == word]
            for w in words:
                for kind, op in (("set", r"\|"), ("toggle", r"\^"), ("clear", "&")):
                    for c in re.finditer(r"%s = %s %s %s" % (w, w, op, NUM), line):
                        v = int(c.group(1), 0)
                        if kind == "clear":
                            if bin(v).count("1") < 16:
                                continue
                            v = ~v & 0xFFFFFFFF
                        for b in bits_of(v):
                            uses[(word, b)][kind].add(func)
                if re.search(r"%s = (?!%s [|^&] %s)[^;]*[A-Za-z_]" % (w, w, NUM), line):
                    computed[word].add(func)
            for t in tests:
                for c in re.finditer(r"(?<!= )%s\)? & %s" % (t, NUM), line):
                    v = int(c.group(1), 0)
                    if bin(v).count("1") < 16:
                        for b in bits_of(v):
                            uses[(word, b)]["test"].add(func)
        # single bytes of the two words: game_pref[0] ... game_pref[7]
        for c in re.finditer(r"game_pref\[([0-7])\] = game_pref\[\1\] ([|&^]) %s" % NUM, line):
            n, op, v = int(c.group(1)), c.group(2), int(c.group(3), 0) & 0xFF
            kind = {"|": "set", "^": "toggle", "&": "clear"}[op]
            if op == "&":
                v = ~v & 0xFF
            for b in bits_of(v):
                uses[(n // 4, b << 8 * (n % 4))][kind].add(func)
        for c in re.finditer(r"(?<!= )game_pref\[([0-7])\] & %s" % NUM, line):
            n, v = int(c.group(1)), int(c.group(2), 0) & 0xFF
            for b in bits_of(v):
                uses[(n // 4, b << 8 * (n % 4))]["test"].add(func)
    return uses, computed


def main():
    ap = argparse.ArgumentParser(description="Who sets, clears, toggles and tests each game_pref flag bit (PC).")
    ap.add_argument("decompiled", nargs="?", default="work/ghidra/nc_pc/export/decompiled.c")
    ap.add_argument("--word", type=int, choices=(0, 1))
    ap.add_argument("--bit", type=lambda s: int(s, 0))
    ap.add_argument("--all-names", action="store_true")
    a = ap.parse_args()
    uses, computed = scan(a.decompiled)
    limit = None if a.all_names else 5

    def names(s):
        s = sorted(s)
        if limit is None or len(s) <= limit:
            return ", ".join(s) or "-"
        return ", ".join(s[:limit]) + f" (+{len(s) - limit})"

    for word in (0, 1):
        if a.word is not None and word != a.word:
            continue
        print(f"game_pref+{4 * word}  (computed values written by: {names(computed[word])})")
        for b in [1 << i for i in range(32)]:
            if a.bit is not None and b != a.bit:
                continue
            u = uses.get((word, b), {})
            if not u and a.bit is None:
                print(f"  {b:#010x}  (no use found)")
                continue
            print(f"  {b:#010x}  set: {names(u.get('set', ()))} | clear: {names(u.get('clear', ()))}"
                  f" | toggle: {names(u.get('toggle', ()))} | tested in {len(u.get('test', ()))}: {names(u.get('test', ()))}")


if __name__ == "__main__":
    main()
