#!/usr/bin/env python3
"""
options.py - the game's options in the five console programs (PS1 USA, Europe, Germany, Japan and
the N64): run each program's own routine that sets the option start values, and list every routine
that tests, sets, clears or toggles a bit of the settings block.

Why
---
Every version keeps its settings in one small block the PC program calls `game_pref`: two flag
words (+0 and +4; Difficulty is word 1 bit 0x8000000, set = Hard), the music and effects volumes
(+8, +0xA), brightness (+0xC, the "Light Management" slider, 0..128), the picture position (+0x18,
+0x19), the analog stick calibration (+0x1A..+0x21) and the option bits at +0x22 (View Combos
0x200, vibration / Rumble Pak 0x400, the N64's Adrenaline 0x800). Two questions settle what an
option does in a version: what it is at power-on, and which code reads it. The PC program has the
developers' routine names (Ghidra); the console programs have none, so this tool works on their
machine code. Findings: docs/engine/options.md.

defaults
--------
Runs the routine that writes the start values (with tools/engine/mips_run.py, a small MIPS
interpreter) and prints the block it leaves. The block is filled with junk (0xAA) first, so a
field the routine does not write shows up as "aa". Where the routine is:
  * PS1: in the disc's boot program (the file SYSTEM.CNF names: SCES_005.82, SLUS_005.82, ...). The
    block lies at the top of RAM (0x801FFF80), above the stack, so it survives while the boot
    program loads the game programs (PSX.EXE, PSX2.EXE, ...). PSX2.EXE holds a copy of the
    routine that nothing calls; `defaults --unused` runs that copy instead, for comparison.
  * N64: in the start-up code (called once from the routine the boot code jumps to); the block lies
    in the variables area the boot code clears (0x800B96E0).
The routine is found by its store of the calibration byte 0x4D at +0x1A and walked back to the end
of the routine before it; the tool also prints who calls it.

tests WORD BIT [VER ...]
------------------------
Every routine that reads the settings field at offset WORD (0 or 4 = the two 32-bit flag words,
0x22 = the 16-bit option bits) and tests, sets, clears or toggles BIT. The tool follows registers
inside each routine: the pointer to the block (N64: the word at 0x80097860, recognised by its
offset 0x7860 / -0x87A0 alone; PS1: a word at $gp + 0x24C in Europe / Germany, 0x244 USA, 0x25C
Japan), the value loaded from it (also as a single byte or half; the N64 is big-endian), and constants built with lui / ori / addiu, so a
combined mask such as 0x08021000 (Hard OR two cheats) counts. An `and` with a mask that has fewer
bits than half the field is a test; with more it is a clear of the bits missing from the mask.
Each line shows the mask, so "skip when Hard or a cheat is on" is visible as such.
Limits: one pass per routine in address order (branches are not followed); values passed to other
routines or kept on the stack are lost; "routines" are the targets of jal instructions, so code
reached in another way is counted under the routine before it.

Usage (project root)
--------------------
  .venv\\Scripts\\python.exe -I tools\\engine\\options.py defaults
  .venv\\Scripts\\python.exe -I tools\\engine\\options.py defaults --unused
  .venv\\Scripts\\python.exe -I tools\\engine\\options.py tests 4 0x8000000 n64 eur
  .venv\\Scripts\\python.exe -I tools\\engine\\options.py tests 0x22 0x200 jpn n64
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps1_compare as pc                                   # noqa: E402 (after the path line)
from mips_run import Machine                               # noqa: E402

VERSIONS = ["usa", "eur", "ger", "jpn", "n64"]
GP_PREF = {"eur": 0x24C, "ger": 0x24C, "usa": 0x244, "jpn": 0x25C}   # $gp slot holding the pointer
N64_PREF_PTR = 0x80097860
FIELD_SIZE = {0: 4, 4: 4, 0x22: 2}
NOT_WRITES = {"sw", "sh", "sb", "swl", "swr", "sd", "beq", "bne", "beql", "bnel", "bgez", "bltz",
              "blez", "bgtz", "bgezl", "bltzl", "blezl", "bgtzl", "beqz", "bnez", "jr", "jalr", "j",
              "jal", "mult", "multu", "div", "divu", "nop"}


# ------------------------------------------------------------------------------------ defaults

def boot_program(ver):
    """The PS1 program the disc starts (SYSTEM.CNF: BOOT = cdrom:\\NAME;1)."""
    fs = f"work/ps1_{ver}/disc/fs"
    with open(os.path.join(fs, "SYSTEM.CNF"), "rb") as f:
        cnf = f.read().decode("ascii", "replace")
    name = re.search(r"BOOT\s*=\s*cdrom:\\?([^;\s]+)", cnf).group(1)
    return pc.Mips.ps1_file(ver, os.path.join(fs, name)), name


def defaults_routine(prog):
    """Start of the routine that stores 0x4D at +0x1A (the first calibration byte)."""
    ins = prog.disasm(prog.ram, prog.ram + prog.size)
    for n, i in enumerate(ins):
        ops = i.op_str.replace(" ", "").split(",")
        if i.mnemonic in ("ori", "addiu") and len(ops) == 3 and ops[1] == "$zero" and \
                i.operands[2].imm == 0x4D:
            if any(j.mnemonic == "sb" and j.op_str.replace(" ", "").startswith(ops[0] + ",0x1a(")
                   for j in ins[n + 1:n + 4]):
                k = n
                while not (ins[k - 2].mnemonic == "jr" and ins[k - 2].op_str == "$ra"):
                    k -= 1
                # padding or a stray text label may sit between two routines: prefer a call
                # target that lies between the end of the previous routine and the store
                targets = {j.operands[0].imm for j in ins if j.mnemonic == "jal"}
                inside = [a for a in targets if ins[k].address <= a <= i.address]
                return max(inside) if inside else ins[k].address
    raise SystemExit(f"{prog.label}: no start-value routine found")


def callers(prog, target):
    return [i.address for i in prog.disasm(prog.ram, prog.ram + prog.size)
            if i.mnemonic in ("jal", "j") and i.operands[0].imm == target]


def run_defaults(ver, unused=False):
    """Run one program's start-value routine on a junk-filled block; unused = PS1: the uncalled
    copy inside PSX2.EXE instead of the boot program's routine."""
    if ver == "n64":
        prog, name = pc.Mips.n64(), "cartridge"
    elif unused:
        prog, name = pc.Mips.ps1(ver), "PSX2.EXE (the copy nothing calls)"
    else:
        prog, name = boot_program(ver)
    start = defaults_routine(prog)
    m = Machine(ver, prog=prog)
    if ver == "n64":
        pref = m.rd(N64_PREF_PTR, 4)
    else:
        body = m.prog.disasm(start, start + 0x40)
        load = next(i for i in body if i.mnemonic == "lw" and "($gp)" in i.op_str)
        off = load.op_str.split(",")[1].strip().split("(")[0]
        pref = m.rd(m.r[28] + (int(off, 0) if off else 0), 4)
    for i in m.prog.disasm(start, start + 0x400):          # nothing else is needed: skip calls
        if i.mnemonic == "jal":
            m.stubs[i.operands[0].imm] = None
    o = pref - 0x80000000
    m.ram[o:o + 0x28] = b"\xAA" * 0x28
    m.call(start)
    return dict(ver=ver, file=name, start=start, callers=callers(prog, start), pref=pref,
                block=bytes(m.bytes_at(pref, 0x28)), big=m.big)


def show_defaults(r):
    b, order = r["block"], ("big" if r["big"] else "little")
    u = lambda off, n: int.from_bytes(b[off:off + n], order)
    w1 = u(4, 4)
    opt = u(0x22, 2) if r["ver"] in ("jpn", "n64") else b[0x22]   # USA / Europe / Germany: a byte
    names = [(0x200, "View Combos"), (0x400, "vibration / Rumble Pak"), (0x800, "Adrenaline")]
    on = [n for bit, n in names if opt & bit] or ["none"]
    print(f"== {r['ver']}: {r['file']}, routine {r['start']:#010x} (called from "
          f"{', '.join(hex(c) for c in r['callers']) or 'nowhere'}), settings block {r['pref']:#x}")
    print(f"   Difficulty {'Hard' if w1 & 0x8000000 else 'Easy'} (word 0 = {u(0, 4):#x}, word 1 = {w1:#x})")
    print(f"   option bits +0x22 = {opt:#x}: on = {', '.join(on)}")
    print(f"   music {u(8, 2)}, effects {u(10, 2)}, brightness {u(12, 2)} (sliders 0..128); "
          f"picture x {b[0x18]}, y {b[0x19]}; calibration {b[0x1A:0x22].hex(' ')}")
    print(f"   block: {b.hex(' ')}")


# --------------------------------------------------------------------------------------- tests

def scan(ver, woff, bit):
    """{routine: [(address, kind, mask)]} for every use of `bit` in the field at `woff`."""
    prog = pc.Mips.n64() if ver == "n64" else pc.Mips.ps1(ver)
    size = FIELD_SIZE[woff]
    out = {}
    for s, e in prog.routines():
        kind, hi = {}, {}            # reg -> ("PREF",) / ("V", width, shift) / ("C", value)
        for i in prog.disasm(s, e):
            ops = i.op_str.replace(" ", "").split(",")
            mn = i.mnemonic
            k = kind.get
            if mn == "lui":
                hi[ops[0]] = i.operands[1].imm << 16 & 0xFFFFFFFF
                kind[ops[0]] = ("C", hi[ops[0]])
                continue
            if mn in ("ori", "addiu") and len(ops) == 3 and (k(ops[1]) or ("",))[0] == "C":
                c, imm = k(ops[1])[1], i.operands[2].imm
                kind[ops[0]] = ("C", (c | imm) if mn == "ori" else (c + imm) & 0xFFFFFFFF)
                hi.pop(ops[0], None)
                continue
            if mn in ("ori", "addiu") and len(ops) == 3 and ops[1] == "$zero":
                kind[ops[0]] = ("C", i.operands[2].imm & 0xFFFFFFFF)
                hi.pop(ops[0], None)
                continue
            if mn == "move" and len(ops) == 2:
                for d in (kind, hi):
                    if ops[1] in d:
                        d[ops[0]] = d[ops[1]]
                    else:
                        d.pop(ops[0], None)
                continue
            if mn in ("lw", "lbu", "lhu", "lb", "lh") and "(" in ops[1]:
                off, base = ops[1].split("(")
                base, off = base.rstrip(")"), (int(off, 0) if off else 0)
                addr = (hi[base] + off) & 0xFFFFFFFF if base in hi else None
                n = {"lw": 4, "lh": 2, "lhu": 2, "lb": 1, "lbu": 1}[mn]
                # N64: the pointer's address is built as 0x80090000 + 0x7860 or 0x800A0000 - 0x87A0;
                # the offset alone is enough (the base may be set in a branch delay slot, which a
                # pass in address order cannot follow: the B25 store at 0x8003C368 is one such case)
                if (ver == "n64" and mn == "lw" and (addr == N64_PREF_PTR or off in (0x7860, -0x87A0))) or \
                        (ver != "n64" and mn == "lw" and base == "$gp" and off == GP_PREF[ver]):
                    kind[ops[0]] = ("PREF",)
                elif k(base) == ("PREF",) and woff <= off and off + n <= woff + size:
                    rel = off - woff
                    shift = (size - n - rel) * 8 if prog.big else rel * 8
                    kind[ops[0]] = ("V", n * 8, shift)
                else:
                    kind.pop(ops[0], None)
                hi.pop(ops[0], None)
                continue
            hit = None
            if mn in ("and", "or", "xor") and len(ops) == 3:
                a, b = k(ops[1]), k(ops[2])
                for x, y in ((a, b), (b, a)):
                    if x and x[0] == "V" and y and y[0] == "C":
                        hit = classify(mn, y[1] << x[2] & 0xFFFFFFFF, bit, x[1] + x[2], x[2])
            elif mn in ("andi", "ori", "xori") and len(ops) == 3:
                a = k(ops[1])
                if a and a[0] == "V":
                    hit = classify(mn[:-1], i.operands[2].imm << a[2] & 0xFFFFFFFF, bit, a[1] + a[2], a[2])
            elif mn in ("sll", "srl") and len(ops) == 3:
                a, n = k(ops[1]), i.operands[2].imm
                if a and a[0] == "V":
                    b = bit >> a[2]
                    if (mn == "sll" and (b << n) & 1 << (a[1] - 1 if a[1] < 32 else 31)) or \
                            (mn == "srl" and b >> n == 1):
                        hit = ("test", bit)
            if hit:
                out.setdefault(s, []).append((i.address,) + hit)
            if ops and ops[0].startswith("$") and mn not in NOT_WRITES:
                kind.pop(ops[0], None)
                hi.pop(ops[0], None)
    return out


def classify(op, mask, bit, top, low):
    """What `op` with `mask` (already shifted to the field's bit positions) does to `bit`."""
    if not (low <= bit.bit_length() - 1 < top):
        return None
    width = top - low
    bits = bin(mask >> low & ((1 << width) - 1)).count("1")
    if op == "and":
        if mask & bit and bits < width // 2:
            return ("test", mask)
        if not mask & bit and bits >= width // 2:
            return ("clear", mask)
        return None
    if mask & bit:
        return ("set", mask) if op == "or" else ("toggle", mask)
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("defaults", help="run each console program's start-value routine")
    d.add_argument("--unused", action="store_true",
                   help="PS1: run the uncalled copy inside PSX2.EXE instead (N64 skipped)")
    t = sub.add_parser("tests", help="routines that test / set / clear / toggle a settings bit")
    t.add_argument("word", type=lambda x: int(x, 0), choices=sorted(FIELD_SIZE))
    t.add_argument("bit", type=lambda x: int(x, 0))
    t.add_argument("versions", nargs="*", default=VERSIONS)
    a = ap.parse_args()
    if a.cmd == "defaults":
        for v in VERSIONS:
            if not (a.unused and v == "n64"):
                show_defaults(run_defaults(v, a.unused))
        return
    for v in a.versions:
        res = scan(v, a.word, a.bit)
        print(f"== {v}: game_pref+{a.word:#x}, bit {a.bit:#x}: {len(res)} routines")
        for s in sorted(res):
            print(f"   {s:08X}: " + "  ".join(f"{kd} {ad:08X} [{mk:#x}]" for ad, kd, mk in res[s]))


if __name__ == "__main__":
    main()
