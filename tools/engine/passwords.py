"""Nightmare Creatures passwords: the format, an encoder / decoder, and a check that runs the game
programs' own password code against this description.

Why
---
The PS1 Europe, Germany and USA programs and the N64 program offer "Password And Continue" at the
end of a level and "Enter Password" in the main menu (Japan and the PC keep only the screens; their
code is gone). The format was read from the machine code (docs/formats/saves.md, "Passwords") and
is checked here by *running* each program's own encoder and checker in tools/engine/mips_run.py on
many game states, so the description is CONFIRMED by the original code, not only by reading it.

The format (the same in all four programs)
------------------------------------------
Eight symbols, each worth 0..7 (3 bits). Let N = the level to play next (the finished level + 1,
1..20; 20 = the game is finished), H = hero (0 Ignatius, 1 Nadia), X = lives (0..31; the encoder
first lowers a higher count to 31, in the game too), U = weapon upgrade (0..3), D = Hard (0/1):
  s0 = H*4 + N div 8          s4 = (U mod 2) + D*4      (its value 2 is never set)
  s1 = N mod 8                s5 = (N - 1 + X) mod 7
  s2 = X div 4                s6 = (N + 1 + U) mod 7
  s3 = (X mod 4)*2 + U div 2  s7 = (X + U) mod 7
The checker rebuilds N, H, X, U, D from s0..s4, then accepts the password only if s5..s7 match,
N <= 20, and (Europe, Germany, N64) it is not the one refused password 6 4 2 3 5 0 3 5. The
remainders are C remainders: with N = 0 and X = 0 the first one is -1, which no symbol matches.

Symbols (what the player presses; values 0..7 in this order)
  PS1: Triangle, Circle, Cross, Square, Up, Down, Left, Right   (Select deletes, Start enters)
  N64: C-up, C-right, C-down, C-left, Up, Down, Left, Right     (B deletes, A enters)

Subcommands (project root: .venv\\Scripts\\python.exe -I tools\\engine\\passwords.py ...)
  encode N HERO LIVES UPGRADE HARD    the password for that state (N = next level 1..20)
  decode S S S S S S S S              what a password holds; symbols as 0..7 or names:
                                      tri cir x sq / cu cr cd cl / up down left right
  check [VER ...] [--all]             run the programs' own code (n64 eur ger usa) and compare
                                      every result with this model. Default: 403 game states and
                                      ~1,800 passwords per program (about 10 s each). --all: every
                                      game state (20 levels x 2 heroes x 33 lives (32 tests the
                                      cap) x 4 upgrades x 2 = 10,560) and ~18,000 passwords
                                      (a few minutes per program).
"""
import argparse
import collections
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PS1_NAMES = ["Triangle", "Circle", "Cross", "Square", "Up", "Down", "Left", "Right"]
N64_NAMES = ["C-up", "C-right", "C-down", "C-left", "Up", "Down", "Left", "Right"]
ALIASES = {"tri": 0, "triangle": 0, "cir": 1, "circle": 1, "x": 2, "cross": 2, "sq": 3,
           "square": 3, "cu": 0, "c-up": 0, "cr": 1, "c-right": 1, "cd": 2, "c-down": 2,
           "cl": 3, "c-left": 3, "up": 4, "down": 5, "left": 6, "right": 7}
REFUSED = [6, 4, 2, 3, 5, 0, 3, 5]          # refused by Europe, Germany and the N64, not the USA


def cmod(a, b):
    """C's remainder: the sign follows a (-1 % 7 == -1), as the programs compute it."""
    q = abs(a) // b
    return a - b * q if a >= 0 else a + b * q


def encode(n, hero, lives, upg, hard):
    """Symbol values for: next level n (1..20), hero 0/1, lives, upgrade 0..3, hard 0/1."""
    x = min(lives, 31)
    return [(hero & 1) * 4 + ((n >> 3) & 3), n & 7, (x >> 2) & 7, (x & 3) * 2 + ((upg >> 1) & 1),
            (upg & 1) + (hard & 1) * 4, cmod(n - 1 + x, 7), cmod(n + 1 + upg, 7), cmod(x + upg, 7)]


def decode(v, refuse=True):
    """None if the checker refuses the password, else the state it holds (level = N)."""
    n = (v[0] & 3) * 8 + v[1]
    x = v[2] * 4 + ((v[3] >> 1) & 3)
    u = (v[3] & 1) * 2 + (v[4] & 1)
    if v[5] != cmod(n + x - 1, 7) or v[6] != cmod(n + u + 1, 7) or v[7] != cmod(x + u, 7):
        return None
    if n >= 21 or (refuse and v[:7] == REFUSED[:7]):
        return None
    return dict(level=n, hero=v[0] >> 2, lives=x, upg=u, hard=(v[4] >> 2) & 1)


# ---- running the programs' own code ----------------------------------------------------------
# Addresses found by reading each program (docs/formats/saves.md). The password screens are two
# menus: 'out' shows the password, the next one (out + 1) is where it is typed; in both, entry 4
# holds the password text. PS1: every routine the encoder / checker calls is skipped except the
# 'run' ones (text helpers, the string compare). N64: the routine finder misplaces the checker's
# start, so the routines to skip are listed instead ('stub') and everything else runs.
PS1_GLYPHS = [0x7B, 0x7C, 0x7D, 0x7E, 0x7F, 0x80, 0x81, 0x82]
N64_GLYPHS = [0x90, 0x91, 0x92, 0x93, 0x80, 0x81, 0x82, 0x83]
PROGRAMS = {
    "n64": dict(glyphs=N64_GLYPHS, checker=0x8003E1A0, encoder=0x8003B20C, table=0x80096D90,
                out_menu=24, wrong=26, enter=0x4000, length=0x80096FC4, prev=0x80094A30,
                menu=0x80094A34, rep=0x80094A38, pref_ptr=0x80097860, level=0x800978B0,
                hero=0x800B767E, lives=0x800A4B52, upg=0x800A4B42, health=0x800A4B58,
                slot=0x800A4B40, refuses=True,
                stub={0x8002B058, 0x8003303C, 0x8003309C, 0x80035788, 0x8003ACBC, 0x8003B0FC,
                      0x8003B20C, 0x8003BEC8, 0x8003F1F8, 0x80091190}),
    "eur": dict(glyphs=PS1_GLYPHS, checker=0x800673A4, encoder=0x800649E0, table=0x8008A030,
                out_menu=22, wrong=24, enter=0x8,
                gp=dict(length=0x1D9, prev=0x188, menu=0x18C, rep=0x190, pref_ptr=0x24C),
                level=0x80090BC0, hero=0x800D997A, lives=0x800CDCE6, upg=0x800CDCD6,
                health=0x800CDCE8, slot=0x800CDCD4, refuses=True,
                run_chk={0x80067320, 0x80074714}, run_enc={0x80064820, 0x80074560}),
    "ger": dict(glyphs=PS1_GLYPHS, checker=0x80066E98, encoder=0x800649E8, table=0x80089B24,
                out_menu=22, wrong=24, enter=0x8,
                gp=dict(length=0x1D9, prev=0x188, menu=0x18C, rep=0x190, pref_ptr=0x24C),
                level=0x800906B4, hero=0x800D946E, lives=0x800CD7DA, upg=0x800CD7CA,
                health=0x800CD7DC, slot=0x800CD7C8, refuses=True,
                run_chk={0x80066E14, 0x80074208}, run_enc={0x80064828, 0x80074054}),
    "usa": dict(glyphs=PS1_GLYPHS, checker=0x80065F60, encoder=0x80063548, table=0x800883C0,
                out_menu=23, wrong=25, enter=0x8,
                gp=dict(length=0x1DD, prev=0x18C, menu=0x190, rep=0x194, pref_ptr=0x244),
                level=0x8008EE9C, hero=0x800D7C22, lives=0x800CC006, upg=0x800CBFF6,
                health=0x800CC008, slot=0x800CBFF4, refuses=False,
                run_chk={0x80065EDC}, run_enc={0x80063388, 0x8007297C}),
}
PREF = 0x80300000                      # free memory where the runs put the game_pref block
HARD = 0x8000000                       # game_pref+4 bit for Hard


class Program:
    """One program's encoder and checker, run in the MIPS runner (tools/engine/mips_run.py)."""

    def __init__(self, ver):
        from mips_run import Machine
        self.c = c = dict(PROGRAMS[ver])
        self.m = m = Machine(ver)
        if "gp" in c:                                  # PS1: these globals sit next to $gp
            for k, off in c["gp"].items():
                c[k] = m.r[28] + off
        m.wr(c["pref_ptr"], 4, PREF)
        self.out_text = self._entry4(c["out_menu"])
        self.in_text = self._entry4(c["out_menu"] + 1)
        if "stub" in c:
            self.stub_enc = c["stub"] - {c["encoder"]}
            self.stub_chk = set(c["stub"])
        else:
            self.stub_enc = self._calls(c["encoder"]) - c["run_enc"]
            self.stub_chk = self._calls(c["checker"]) - c["run_chk"]
        self.regs = list(m.r)

    def _entry4(self, menu):
        """Text address of entry 4 of a menu (menu records are 12 bytes, entries 28)."""
        return self.m.rd(self.m.rd(self.c["table"] + 12 * menu, 4) + 4 * 28, 4)

    def _calls(self, start):
        p = self.m.prog
        end = next(e for s, e in p.routines() if s == start)
        return {i.operands[0].imm for i in p.disasm(start, end) if i.mnemonic == "jal"}

    def encode(self, level, hero, lives, upg, hard):
        """Lay out the 'password' menu for this state; return (symbol values, lives afterwards).
        level = the level just finished (0..19)."""
        m, c = self.m, self.c
        m.r = list(self.regs)
        m.stubs = dict.fromkeys(self.stub_enc)
        m.wr(c["level"], 2, level)
        m.wr(c["hero"], 2, hero)
        m.wr(c["lives"], 2, lives)
        m.wr(c["upg"], 2, upg)
        m.wr(PREF + 4, 4, HARD if hard else 0)
        m.call(c["encoder"], c["table"] + 12 * c["out_menu"])
        out = m.bytes_at(self.out_text, 8)
        return [c["glyphs"].index(b) if b in c["glyphs"] else None for b in out], m.rd(c["lives"], 2)

    def decode(self, values):
        """Type a password and press Enter; None = refused, else what the checker set."""
        m, c = self.m, self.c
        m.r = list(self.regs)
        m.stubs = dict.fromkeys(self.stub_chk)
        for k, v in enumerate(values):
            m.wb(self.in_text + k, c["glyphs"][v])
        m.wb(self.in_text + 8, 0)
        m.wb(c["length"], 7)                             # index of the last symbol typed
        m.wr(c["prev"], 4, 0)                            # no button held before
        m.wr(c["rep"], 4, 0)
        m.wr(c["menu"], 4, c["out_menu"] + 1)
        for k in ("level", "hero", "lives", "upg"):
            m.wr(c[k], 2, 0xFFFF)
        m.wr(PREF + 4, 4, 0)
        m.call(c["checker"], c["enter"])
        menu = m.rd(c["menu"], 4)
        if menu == c["wrong"]:
            return None
        flags = m.rd(PREF + 4, 4)
        return dict(level=m.rd(c["level"], 2), hero=m.rd(c["hero"], 2), lives=m.rd(c["lives"], 2),
                    upg=m.rd(c["upg"], 2), hard=int(bool(flags & HARD)), menu=menu,
                    health=m.rd(c["health"], 2), slot=m.rd(c["slot"], 2), flags=flags)


def check(vers, everything):
    """Run each program's own encoder and checker and compare every result with the model."""
    states = [(lv, h, x, u, d) for lv in range(20) for h in (0, 1) for x in range(33)
              for u in range(4) for d in (0, 1)]
    total_bad = 0
    for ver in vers:
        rnd = random.Random(1997)
        todo = states if everything else \
            rnd.sample(states, 400) + [(19, 1, 9, 3, 1), (0, 0, 40, 0, 0), (19, 0, 3, 0, 0)]
        p = Program(ver)
        refuses = PROGRAMS[ver]["refuses"]
        bad = 0
        encoded = []
        for lv, h, x, u, d in todo:
            got, lives_after = p.encode(lv, h, x, u, d)
            want = encode(lv + 1, h, x, u, d)
            if got != want or lives_after != min(x, 31):
                bad += 1
                print(f"  {ver} encode {lv, h, x, u, d}: program {got} lives {lives_after}, "
                      f"model {want}")
            if None not in got:
                encoded.append(got)
        randoms = [[rnd.randrange(8) for _ in range(8)] for _ in range(10000 if everything else 1000)]
        near = []                                # one symbol changed: the hardest cases
        for v in rnd.sample(encoded, min(len(encoded), 500 if everything else 50)):
            for k in range(8):
                w = list(v)
                w[k] = (w[k] + 1 + rnd.randrange(7)) % 8
                near.append(w)
        tests = encoded + randoms + near + [list(REFUSED)]
        accepted = 0
        seen = collections.Counter()             # what an accepted password does, per kind
        for v in tests:
            got = p.decode(v)
            want = decode(v, refuses)
            same = (got is None) == (want is None)
            if same and got is not None:
                accepted += 1
                finished = want["level"] == 20
                lvl = got["level"] + (1 if finished and got["level"] == 19 else 0)
                same = (lvl, got["hero"], got["lives"], got["upg"], got["hard"]) == \
                       (want["level"], want["hero"], want["lives"], want["upg"], want["hard"])
                seen[("finished" if finished else "normal", got["level"] if finished else "N",
                      got["menu"], hex(got["flags"] & ~HARD), got["slot"],
                      ("Nadia" if got["hero"] else "Ignatius", got["health"]))] += 1
            if not same:
                bad += 1
                print(f"  {ver} decode {v}: program {got}, model {want}")
        total_bad += bad
        print(f"{ver}: {len(todo)} game states encoded, {len(tests)} passwords typed "
              f"({accepted} accepted): " + ("all match the model" if not bad else f"{bad} DIFFERENCES"))
        for k, n in sorted(seen.items(), key=str):
            kind, lvl, menu, flags, slot, (hero, health) = k
            print(f"    {kind:8} level after {lvl!s:2}  menu {menu:2}  flags {flags:9}  slot {slot}  "
                  f"{hero} health {health:#x}: {n}")
    return total_bad


def parse_symbols(words):
    v = []
    for w in words:
        w = w.lower()
        if w.isdigit():
            v.append(int(w))
        elif w in ALIASES:
            v.append(ALIASES[w])
        else:
            raise SystemExit(f"unknown symbol {w!r}")
    if not all(0 <= x < 8 for x in v):
        raise SystemExit("symbols are 0..7 or button names")
    return v


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("encode", help="password for a game state")
    for k in ("next_level", "hero", "lives", "upgrade", "hard"):
        e.add_argument(k, type=int)
    d = sub.add_parser("decode", help="what a password holds")
    d.add_argument("symbols", nargs=8)
    c = sub.add_parser("check", help="compare with the programs' own code")
    c.add_argument("vers", nargs="*", default=["n64", "eur", "ger", "usa"])
    c.add_argument("--all", action="store_true")
    a = ap.parse_args()
    if a.cmd == "encode":
        if not (1 <= a.next_level <= 20 and a.hero in (0, 1) and a.lives >= 0
                and 0 <= a.upgrade <= 3 and a.hard in (0, 1)):
            raise SystemExit("next level 1..20, hero 0/1, lives >= 0, upgrade 0..3, hard 0/1")
        v = encode(a.next_level, a.hero, a.lives, a.upgrade, a.hard)
        print("values:", " ".join(map(str, v)))
        print("PS1:   ", ", ".join(PS1_NAMES[x] for x in v))
        print("N64:   ", ", ".join(N64_NAMES[x] for x in v))
        if a.lives > 31:
            print("note: the game stores 31 lives, the most a password can hold")
        if decode(v) is None:
            print("note: Europe, Germany and the N64 refuse this password (the USA accepts it)")
    elif a.cmd == "decode":
        v = parse_symbols(a.symbols)
        r = decode(v, refuse=False)
        if r is None:
            print("refused by every program (a check symbol does not match, or level > 20)")
        else:
            where = "game finished" if r["level"] == 20 else f"level {r['level'] + 1} of 20"
            print(f"next level {r['level']} ({where}), hero {'Nadia' if r['hero'] else 'Ignatius'}, "
                  f"lives {r['lives']}, weapon upgrade {r['upg']}, {'Hard' if r['hard'] else 'Easy'}")
            if v[:7] == REFUSED[:7]:
                print("but Europe, Germany and the N64 refuse this one password (the USA accepts it)")
    else:
        sys.exit(1 if check(a.vers, a.all) else 0)


if __name__ == "__main__":
    main()
