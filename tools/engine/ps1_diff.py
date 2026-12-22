"""Compare two PS1 game programs (PSX2.EXE of two discs) routine by routine and list every code
change, with the PC name of each changed routine.

Why
---
The four PS1 discs carry four builds of the same program (USA, Europe, Germany, Japan). They come
from the same sources and the same compiler, so a routine nobody changed compiles to the same
instructions. Only the addresses it uses move (calls, global variables, tables), because anything
that grows or shrinks earlier in the program shifts everything after it. Masking the addresses
out leaves the real changes. Unlike tools/engine/ps1_compare.py (PC against PS1: different
compilers, so only similarity), this comparison is exact.

Usage (project root):
  .venv\\Scripts\\python.exe -I tools\\engine\\ps1_diff.py BASE OTHER [-v] [--routine ADDR] [--max N] [--c]
BASE, OTHER = usa / eur / ger / jpn. Lines starting '-' are BASE only, '+' OTHER only.
  -v              every changed line (default: the first --max lines of each routine, 14)
  --routine ADDR  only the routine at ADDR (BASE or OTHER address), every line
  --no-names      skip the PC names (faster)
  --c             show each change as decompiled C (Ghidra) instead of instructions; needs
                  work/ghidra/ps1_<ver>/export/decompiled.c for both programs, made by
                  bash tools/ghidra/analyze.sh work/ps1_<ver>/disc/fs/PSX2.EXE ps1_<ver>
                  (Europe, Germany, USA also need: -preScript SetProgramOptions.java
                  "Program Information:PsyQ Version=3611", so that their Sony library
                  routines get names like Japan's: docs/TOOLS.md)

How it works
------------
1. Routines: every 'jal' target, plus every 'addiu $sp, $sp, -N' that follows a 'jr $ra' (routines
   reached only through pointers), the entry point from the file header, and every stack-frame
   prologue that a 'j' jumps to or whose address the code loads as a constant (main, which the
   start-up code jumps to; callbacks); each runs up to the next one.
2. Each instruction becomes text with its moving parts replaced:
   call targets -> <call>; jump and branch targets -> <br>; a 'lui' of an address
   (0x8000xxxx..0x801Fxxxx, 0x1F80xxxx) and every offset added to it -> <addr> (followed through
   addu / move: pointer + index); $gp offsets (small globals) -> <gp>; stack offsets and frame
   sizes -> <sp> (they move when a routine's local variables change). Saved and temporary
   registers are renamed in order of first use ($s1, $s0 ... -> S1, S2 ...), because which one
   the compiler picks changes when the code around it changes.
3. Routines whose texts are equal are unchanged. The others are paired: first along the link
   order (the routine lists are aligned like two texts), then by similarity; what stays unpaired
   exists in one program only.
4. For equal texts the calls are checked too: a call to a routine whose twin is not the twin of
   the call in the other program is listed (same code, different callee).
5. Changed routines get the name of their PC twin (tools/engine/ps1_compare.py matching; the
   score after the name, low scores are guesses) and a line-by-line diff of the texts. A routine
   that the Ghidra export names (the Sony library: VSync, LoadImage, ...) is shown as
   'Sony library: NAME' instead, because the PC has no such code and its "twin" is a guess.
6. With --c the same pairs are diffed as Ghidra's C: a called routine's address or library name
   is replaced by its twin's BASE address in both texts (so a call to the same routine reads the
   same), other addresses (data, labels) and Ghidra's numbered variables (iVar3, local_10) are
   masked and the indentation is ignored for the comparison (code that only moved into a new
   'if' is not a change); the lines printed are Ghidra's own, with two lines of context.

Limits: two routines with identical text but different data (tables, strings) look unchanged;
data is not compared here. A changed constant that happens to be in the address range is masked.
Even with registers renamed, a routine can differ only in register choice (same work, different
registers): such diffs are compiler noise, and --c shows them as no difference at all.
capstone does not decode the PS1's geometry coprocessor (GTE: cop2 commands, mfc2 / mtc2 /
cfc2 / ctc2 moves) and used to skip those words silently; they are now decoded by hand (class
Word) and compared like any other instruction (the counts did not change, 2026-12-04).
Pairing by similarity can join two unrelated routines when both are tiny (12-byte library
stubs) or both were rewritten; check a surprising pair with --routine before trusting it.
"""
import argparse
import bisect
import collections
import difflib
import os
import re
import sys

from capstone import mips

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps1_compare as pc_tools  # noqa: E402

ADDR_HI = (range(0x8000, 0x8020), range(0x1F80, 0x1F81))
DISP = re.compile(r"-?(?:0x[0-9a-f]+|\d+)(?=\()")


def is_addr_hi(v):
    return any(v in r for r in ADDR_HI)


CPU_REGS = ("zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 "
            "s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra").split()
COP2_MOVES = {0: "mfc2", 2: "cfc2", 4: "mtc2", 6: "ctc2"}


class Word:
    """An instruction word that capstone does not decode, shaped like a capstone instruction
    (no operands): the moves to and from the GTE (the PS1's geometry coprocessor, cop2), its
    commands (RTPS, NCLIP, ... kept as their 25-bit value), or data inside the code."""
    def __init__(self, address, word):
        self.address, self.operands, self.id = address, (), 0
        op, rs, rt, rd = word >> 26, (word >> 21) & 31, (word >> 16) & 31, (word >> 11) & 31
        if op == 0x12 and word & (1 << 25):
            self.mnemonic, self.op_str = "cop2", f"0x{word & 0x1FFFFFF:07x}"
        elif op == 0x12 and rs in COP2_MOVES:
            self.mnemonic, self.op_str = COP2_MOVES[rs], f"${CPU_REGS[rt]}, ${rd}"
        else:
            self.mnemonic, self.op_str = ".word", f"0x{word:08x}"


def disasm(prog, start, end):
    """prog.disasm (capstone), but what capstone cannot decode is kept as Word items instead of
    being dropped: without them the GTE instructions were invisible to the comparison."""
    data = prog.read(start, end - start)
    out = []
    for i in prog.md.disasm(data, start):
        if i.id:
            out.append(i)
            continue
        for k in range(0, i.size - 3, 4):
            off = i.address - start + k
            out.append(Word(i.address + k, int.from_bytes(data[off:off + 4], "little")))
    return out


def routines(prog):
    """Sorted routine starts: jal targets, stack-frame prologues right after a return, the
    program's entry point, and prologues that a 'j' jumps to or whose address the code loads as
    a constant (the start-up code jumps to main; callbacks are passed as addresses)."""
    ins = disasm(prog, prog.ram, prog.ram + prog.size)
    starts = {i.operands[0].imm for i in ins if i.mnemonic == "jal"}
    prologues, consts, hi = set(), set(), {}
    for k, i in enumerate(ins):
        if i.mnemonic == "addiu" and i.op_str.startswith("$sp, $sp, -"):
            prologues.add(i.address)
            if k >= 2 and ins[k - 2].mnemonic == "jr" and ins[k - 2].op_str == "$ra" and \
                    ins[k - 2].address == i.address - 8:
                starts.add(i.address)
        ops = i.operands
        if i.mnemonic == "j":                           # tail jumps (the start-up code jumps to main)
            consts.add(ops[0].imm)
        elif i.mnemonic == "lui":
            hi[ops[0].reg] = ops[1].imm << 16
        elif i.mnemonic in ("addiu", "ori") and len(ops) == 3 and ops[1].type == mips.MIPS_OP_REG \
                and ops[1].reg in hi:
            consts.add((hi[ops[1].reg] + ops[2].imm) & 0xFFFFFFFF)
    starts |= consts & prologues
    if prog.file_off == 0x800:                         # PS-X EXE header: initial pc at +0x10
        starts.add(int.from_bytes(prog.data[0x10:0x14], "little"))
    return sorted(a for a in starts if prog.ram <= a < prog.ram + prog.size), ins


def last_end(prog, start):
    """End of the last routine: its first 'jr $ra' plus the delay slot."""
    for i in disasm(prog, start, min(start + 0x4000, prog.ram + prog.size)):
        if i.mnemonic == "jr" and i.op_str == "$ra":
            return i.address + 8
    return start + 4


SAVED = re.compile(r"\$(s[0-8]|fp|t[0-9])\b")


def canonical_registers(lines):
    """Rename $s0-$s8 / $fp and $t0-$t9 in order of first use (S1, S2 ... / T1 ...): which saved or
    temporary register the compiler picks changes when the code around it changes."""
    names, out = {}, []
    for a, t in lines:
        def sub(m):
            r = m.group(1)
            if r not in names:
                kind = "T" if r[0] == "t" else "S"
                names[r] = f"{kind}{1 + sum(v[0] == kind for v in names.values())}"
            return names[r]
        out.append((a, SAVED.sub(sub, t)))
    return out


def normalise(ins, start, end):
    """[(address, text)], [call targets] for the instructions in [start, end)."""
    out, calls, hi = [], [], {}
    for i in ins:
        m, ops, txt = i.mnemonic, i.operands, f"{i.mnemonic} {i.op_str}".strip()
        if m == "jal":
            calls.append(ops[0].imm)
            out.append((i.address, "jal <call>"))
            continue
        if (m == "j" or m[0] == "b") and ops and ops[-1].type == mips.MIPS_OP_IMM:
            out.append((i.address, re.sub(r"0x[0-9a-f]+$", "<br>", txt)))   # targets move with the code
            continue
        if m == "lui":
            if is_addr_hi(ops[1].imm):
                hi[ops[0].reg] = True
                txt = re.sub(r"(?:0x[0-9a-f]+|\d+)$", "<addr>", txt)
            else:
                hi.pop(ops[0].reg, None)
            out.append((i.address, txt))
            continue
        mem = [o for o in ops if o.type == mips.MIPS_OP_MEM]
        if mem:
            b = mem[0].mem.base
            if b == mips.MIPS_REG_GP:
                txt = DISP.sub("<gp>", txt)
            elif b in hi:
                txt = DISP.sub("<addr>", txt)
            elif b == mips.MIPS_REG_SP:
                txt = DISP.sub("<sp>", txt)
        elif m == "addiu" and len(ops) == 3 and ops[1].type == mips.MIPS_OP_REG and ops[1].reg == mips.MIPS_REG_SP:
            txt = re.sub(r"-?(?:0x[0-9a-f]+|\d+)$", "<sp>", txt)      # frame size, address of a local
        elif m in ("addiu", "ori") and len(ops) == 3 and ops[1].type == mips.MIPS_OP_REG:
            if ops[1].reg in hi:
                txt = re.sub(r"-?(?:0x[0-9a-f]+|\d+)$", "<addr>", txt)
                hi[ops[0].reg] = True
                out.append((i.address, txt))
                continue
            if ops[1].reg == mips.MIPS_REG_GP:
                txt = re.sub(r"-?(?:0x[0-9a-f]+|\d+)$", "<gp>", txt)
        elif m in ("addu", "move") and ops and ops[0].type == mips.MIPS_OP_REG:
            if any(o.type == mips.MIPS_OP_REG and o.reg in hi for o in ops[1:]):
                hi[ops[0].reg] = True
                out.append((i.address, txt))
                continue
        if ops and ops[0].type == mips.MIPS_OP_REG and m[0] not in "sbj":
            hi.pop(ops[0].reg, None)
        out.append((i.address, txt))
    shown = [(i.address, f"{i.mnemonic} {i.op_str}".strip()) for i in ins]
    return canonical_registers(out), calls, shown


class Program:
    def __init__(self, ver):
        self.ver = ver
        self.prog = pc_tools.Mips.ps1(ver)
        starts, ins = routines(self.prog)
        addrs = [i.address for i in ins]
        ends = starts[1:] + [last_end(self.prog, starts[-1])]
        self.items = []                    # (start, end, compared texts, calls, lines, shown lines)
        for s, e in zip(starts, ends):
            chunk = ins[bisect.bisect_left(addrs, s):bisect.bisect_left(addrs, e)]
            lines, calls, shown = normalise(chunk, s, e)
            self.items.append((s, e, tuple(t for _, t in lines), calls, lines, shown))
        self.by_start = {it[0]: k for k, it in enumerate(self.items)}


def pair(a, b):
    """Pairs (index in a, index in b) of equal texts, then of changed routines; the leftovers."""
    ta = [it[2] for it in a.items]
    tb = [it[2] for it in b.items]
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    same, changed, only_a, only_b = [], [], [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            same += list(zip(range(i1, i2), range(j1, j2)))
        else:
            only_a += range(i1, i2)
            only_b += range(j1, j2)
    # equal texts that moved in the link order
    by_text = collections.defaultdict(list)
    for j in only_b:
        by_text[tb[j]].append(j)
    rest_a = []
    for i in only_a:
        if by_text.get(ta[i]):
            same.append((i, by_text[ta[i]].pop(0)))
        else:
            rest_a.append(i)
    rest_b = [j for js in by_text.values() for j in js]
    # changed routines: best text similarity, at least 0.5
    cand = []
    for i in rest_a:
        for j in rest_b:
            q = difflib.SequenceMatcher(None, ta[i], tb[j], autojunk=False)
            if q.real_quick_ratio() < 0.5 or q.quick_ratio() < 0.5:
                continue
            r = q.ratio()
            if r >= 0.5:
                cand.append((r, i, j))
    used_a, used_b = set(), set()
    for r, i, j in sorted(cand, reverse=True):
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        changed.append((i, j, r))
    only_a = [i for i in rest_a if i not in used_a]
    only_b = [j for j in rest_b if j not in used_b]
    return same, changed, only_a, only_b


def call_mismatches(a, b, same):
    """Equal-text pairs whose calls go to routines that are not twins of each other."""
    twin = {a.items[i][0]: b.items[j][0] for i, j in same}
    out = []
    for i, j in same:
        for ca, cb in zip(a.items[i][3], b.items[j][3]):
            if ca in twin and twin[ca] != cb:
                out.append((i, j, ca, cb))
    return out


def pc_names(prog, starts_ends):
    """{start: (PC name, score)} for the given PS1 routines (best PC twin by fingerprint)."""
    pc = pc_tools.PC()
    lo, hi = pc.text
    pcs = []
    for n, (addr, size) in pc.funcs.items():
        if lo <= addr < hi and size > 0:
            try:
                fp = pc_tools.pc_fingerprint(pc, addr, size)
            except Exception:                           # noqa: BLE001  (unreadable stubs)
                continue
            if fp:
                pcs.append((n, fp))
    out = {}
    for s, e in starts_ends:
        fp = pc_tools.mips_fingerprint(prog, s, e)
        best = max(((pc_tools.jaccard(fp, f), n) for n, f in pcs), default=(0.0, "?"))
        out[s] = (best[1], best[0])
    return out


def show_diff(a_item, b_item, limit):
    """Diff of the compared texts, printed as the real instructions."""
    ta, tb, a_lines, b_lines = a_item[2], b_item[2], a_item[5], b_item[5]
    shown = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        for k in range(i1, i2):
            if limit is None or shown < limit:
                print(f"   - {a_lines[k][0]:08X}  {a_lines[k][1]}")
            shown += 1
        for k in range(j1, j2):
            if limit is None or shown < limit:
                print(f"   + {b_lines[k][0]:08X}  {b_lines[k][1]}")
            shown += 1
    if limit is not None and shown > limit:
        print(f"     ... {shown - limit} more lines (-v or --routine)")
    return shown


GHIDRA_DIR = "work/ghidra/ps1_{}/export/"
GHIDRA_C = GHIDRA_DIR + "decompiled.c"


def ghidra_names(ver):
    """{address: name} of the routines that Ghidra named in work/ghidra/ps1_<ver>/export/
    functions.tsv: the Sony library routines that the ghidra_psx_ldr signatures recognise
    (VSync, LoadImage, ...; the GTE helpers at 0x2000xxxx are left out). Empty without an export."""
    path = GHIDRA_DIR.format(ver) + "functions.tsv"
    if not os.path.exists(path):
        return {}
    out = {}
    for line in open(path, encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        if len(f) >= 2 and re.fullmatch(r"8[0-9a-f]{7}", f[0]) and not f[1].startswith(("FUN_", "entry")):
            out[int(f[0], 16)] = f[1]
    return out


def name_pattern(names):
    """(regex, {name: address}) for the routine names of one export that occur once (some
    library names, memclr for one, belong to several routines and are left as they are)."""
    count = collections.Counter(names.values())
    uniq = {n: a for a, n in names.items() if count[n] == 1}
    if not uniq:
        return None, {}
    alt = "|".join(sorted(map(re.escape, uniq), key=len, reverse=True))
    return re.compile(r"(?<![\w.>])(" + alt + r")\b"), uniq


# FUN_8003..., DAT_800d..., 0x8009..., switchD_80029948_caseD_2 (address anywhere in a name)
C_ADDR = re.compile(r"(FUN_)?(?<![0-9a-fA-F])(80[01][0-9a-f]{5})(?![0-9a-fA-F])")
# iVar3, local_10, auStack_20; unaff_s1, in_t0, extraout_v0 (named after registers);
# puRam0000024c, DAT_00000244 ($gp globals: Ghidra shows the offset as an address)
C_VAR = re.compile(r"\b(?:(\w+?Var|local|\w+Stack)_?\d[0-9a-f]*|(unaff|in|extraout|in_stack)_\w+"
                   r"|(\w*?Ram|DAT_)0000[0-9a-f]{4})\b")
# the declarations at the top of a routine ('  int iVar3;'): only noise in a diff
C_DECL = re.compile(r"^  (?!goto |return )[\w ]+?\s\**\w+(?:\s?\[\d+\])?;$")


def load_c(ver):
    """{entry address: decompiled C text} from a Ghidra export (tools/ghidra/ExportForStudy.java)."""
    path = GHIDRA_C.format(ver)
    if not os.path.exists(path):
        sys.exit(f"{path} is missing: run  bash tools/ghidra/analyze.sh work/ps1_{ver}/disc/fs/PSX2.EXE ps1_{ver}")
    text = open(path, encoding="utf-8", errors="replace").read()
    out = {}
    for block in re.split(r"(?m)^// ==== ", text)[1:]:
        head, _, body = block.partition("\n")
        out[int(head.rpartition(" @ ")[2], 16)] = body
    return out


def c_compared(body, twin, names=(None, {})):
    """(compared lines, Ghidra's lines): routine names and addresses -> twin's BASE address,
    rest masked. names = name_pattern() of the export the body comes from."""
    def sub(m):
        addr = int(m.group(2), 16)
        if m.group(1):
            return f"FUN_{twin[addr]:08x}" if addr in twin else "FUN_?"
        return "?"

    def var(m):
        return (m.group(1) or m.group(2) or m.group(3)) + "#"
    pat, uniq = names
    lines = [l.rstrip() for l in body.splitlines() if l.strip() and not C_DECL.match(l)]
    if pat:
        named = [pat.sub(lambda m: f"FUN_{uniq[m.group(1)]:08x}", l) for l in lines]
    else:
        named = lines
    # compared without the indentation: code that only moved into a new 'if' is not a change
    return [C_VAR.sub(var, C_ADDR.sub(sub, l)).strip() for l in named], lines


def show_c_diff(body_a, body_b, twin_a, twin_b, names_a=(None, {}), names_b=(None, {})):
    """Unified diff of two decompiled routines; returns the number of changed lines."""
    ca, la = c_compared(body_a, twin_a, names_a)
    cb, lb = c_compared(body_b, twin_b, names_b)
    changed = 0
    for group in difflib.SequenceMatcher(None, ca, cb, autojunk=False).get_grouped_opcodes(2):
        print("   @@")
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                for k in range(i1, i2):
                    print(f"     {la[k]}")
                continue
            for k in range(i1, i2):
                print(f"   - {la[k]}")
            for k in range(j1, j2):
                print(f"   + {lb[k]}")
            changed += (i2 - i1) + (j2 - j1)
    return changed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", choices=pc_tools.VERSIONS)
    ap.add_argument("other", choices=pc_tools.VERSIONS)
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--routine", type=lambda s: int(s, 16))
    ap.add_argument("--max", type=int, default=14)
    ap.add_argument("--no-names", action="store_true")
    ap.add_argument("--c", action="store_true")
    args = ap.parse_args()
    a, b = Program(args.base), Program(args.other)
    same, changed, only_a, only_b = pair(a, b)
    lib_a, lib_b = ghidra_names(a.ver), ghidra_names(b.ver)
    if args.c:
        c_a, c_b = load_c(a.ver), load_c(b.ver)
        pat_a, pat_b = name_pattern(lib_a), name_pattern(lib_b)
        twin_a = {it[0]: it[0] for it in a.items}                      # BASE routines keep their address
        twin_b = {b.items[j][0]: a.items[i][0] for i, j in same} | \
                 {b.items[j][0]: a.items[i][0] for i, j, _ in changed}
    mism = call_mismatches(a, b, same)
    print(f"PS1 {a.ver}: {len(a.items)} routines, PS1 {b.ver}: {len(b.items)} routines")
    print(f"  unchanged (addresses aside): {len(same)}; calls a different routine: {len(mism)}")
    print(f"  changed: {len(changed)}; only in {a.ver}: {len(only_a)}; only in {b.ver}: {len(only_b)}")
    names_a = {} if args.no_names else pc_names(a.prog, [(a.items[i][0], a.items[i][1]) for i, *_ in changed]
                                                + [(a.items[i][0], a.items[i][1]) for i in only_a])
    names_b = {} if args.no_names else pc_names(b.prog, [(b.items[j][0], b.items[j][1]) for j in only_b])

    def label(names, s, lib=None):
        """'Sony library: NAME' for a routine Ghidra's signatures named, else its PC twin."""
        if lib:
            return f"Sony library: {lib}"
        if args.no_names:
            return "PC twin: not looked up (--no-names)"
        n, sc = names.get(s, ("?", 0.0))
        return f"PC twin: {n} {sc:.2f}" if sc >= 0.3 else f"PC twin: (? {n} {sc:.2f})"

    def lib_pair(sa, sb):
        na, nb = lib_a.get(sa), lib_b.get(sb)
        return na if na == nb or not nb else nb if not na else f"{na} / {nb}"

    for i, j, r in sorted(changed, key=lambda x: a.items[x[0]][0]):
        ia, ib = a.items[i], b.items[j]
        if args.routine is not None and args.routine not in (ia[0], ib[0]):
            continue
        print(f"\n== {a.ver} {ia[0]:08X} ({ia[1] - ia[0]} bytes) / {b.ver} {ib[0]:08X} ({ib[1] - ib[0]} bytes)"
              f"  similarity {r:.2f}  {label(names_a, ia[0], lib_pair(ia[0], ib[0]))}")
        if args.c and ia[0] in c_a and ib[0] in c_b:
            if not show_c_diff(c_a[ia[0]], c_b[ib[0]], twin_a, twin_b, pat_a, pat_b):
                print("   (same C: the instructions differ only in register choice or order)")
            continue
        if args.c:
            print("   (no Ghidra function at this address: instructions instead)")
        show_diff(ia, ib, None if (args.verbose or args.routine is not None) else args.max)
    for i, j, ca, cb in mism:
        if args.routine is None:
            print(f"\n== {a.ver} {a.items[i][0]:08X} / {b.ver} {b.items[j][0]:08X}: same code, but a call goes to "
                  f"{ca:08X} in {a.ver} and {cb:08X} in {b.ver} (not twins)")
    if args.routine is None:
        for k in only_a:
            s, e = a.items[k][:2]
            print(f"\n== only in {a.ver}: {s:08X} ({e - s} bytes)  {label(names_a, s, lib_a.get(s))}")
        for k in only_b:
            s, e = b.items[k][:2]
            print(f"\n== only in {b.ver}: {s:08X} ({e - s} bytes)  {label(names_b, s, lib_b.get(s))}")


if __name__ == "__main__":
    main()
