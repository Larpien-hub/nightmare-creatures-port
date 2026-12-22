"""Compare the PS1 game programs with the PC program routine by routine, and the object scripts
(`set_obj_move`) of every version.

Why
---
The PC program (NC.EXE, x86) still carries the developers' routine names (our Ghidra project,
exported to work/ghidra/nc_pc/export/functions.tsv). The PS1 programs (PSX2.EXE on each disc,
MIPS R3000, little-endian) have no names. Both were compiled from the same C sources
(docs/engine/architecture.md), so a PS1 routine uses the same structure offsets, bit masks and
numbers as its PC twin. This tool finds the twin and shows what differs. A difference is either
a compiler habit (list below) or a real change between the versions (docs/engine/versions.md).

Subcommands (project root: .venv\\Scripts\\python.exe -I tools\\engine\\ps1_compare.py ...)
  match VER NAME [NAME ...]   the PS1 routine that matches each named PC routine
  bits VER NAME [NAME ...]    the flag-bit operations of both routines, side by side
  fields VER OFFSET [...]     every flag operation on the 32-bit word at a structure offset, over
                              the whole of both programs: bits only one machine uses (this found
                              the renumbered character flags)
  scripts [-v]                set_obj_move in the PC, the four PS1 programs and the N64
  case N [N ...] [--ps1 usa,eur]   the code of object script N in each version, to read by eye
VER = usa, eur, ger or jpn (the discs ps1_usa ...). NAME = a PC routine name or its 0x address.

How a match is found
--------------------
Every routine gets a fingerprint: the set of numbers its code uses (immediates, structure offsets,
bit masks), leaving out stack offsets, absolute addresses and the trivial values -2..2. MIPS
builds a 32-bit number from two instructions (lui + ori / addiu / an offset); they are joined
first. PS1 routines are the targets of 'jal' (call) instructions, each up to the next target.
The score is the share of numbers two fingerprints have in common (Jaccard index, 0..1). A clear
gap to the runner-up means a trustworthy match. Routines with only a few numbers cannot be
matched this way: follow the calls instead (`case` shows them).

Flag-bit operations
-------------------
(word, kind, mask): word = the structure offset of the 32-bit word the bits live in; kind = test,
set (or), clear (and with a mostly-ones mask; the cleared bits are shown) or flip (xor). x86 code
often tests one byte ('test byte ptr [esi+0x2d], 4' = bit 0x400 of word 0x2c) where MIPS loads
the whole word ('lw; andi 0x400'); both are brought to the word form. A value is followed from
its load to its test through right shifts (field extraction) and known constants, but no further.
In big routines the x86 side keeps values in registers for long and some of its tests are not
followed: there a "PS1 only" entry is not by itself a difference (check with `fields` or by eye).
MIPS tests the sign bit 0x80000000 with a branch (bltz), which is not counted.

Compiler habits that are not differences
----------------------------------------
* x86 byte and word forms: 251 = ~4 on a byte, 65535 = a 16-bit mask, 65020 = -516 in 16 bits;
  MIPS writes -1025 (~0x400), 1024, -516.
* 'cmp eax, 300; jg' (x86) and 'slti 301' (MIPS) are the same test (<= 300).
* x86 divides by a constant with a magic multiplier (0x66666667: / 5 or / 10).
* MIPS fills the branch-delay slot of the scripts' shared exit jump with the first instruction
  after the switch ('addiu $v0, $s3, -40'); left out of the script comparison.
* PS1 globals are reached through $gp or lui: their offsets are addresses and left out.
* Code shared between scripts sits in one script's block, the others jump into it.
* The N64 compiler copies cur_obj_move into every script that moves: N64 scripts are compared
  by structure (blocks, do-nothing scripts) and by eye (`case`).
"""
import argparse
import collections
import csv
import struct

import capstone
import pefile
from capstone import mips, x86

PC_EXE = "work/win_iso/disc/fs/DATA/NC.EXE"
PC_NAMES = "work/ghidra/nc_pc/export/functions.tsv"
PS1_EXE = "work/ps1_{}/disc/fs/PSX2.EXE"
N64_ROM = "originals/media/n64_usa/Nightmare Creatures (USA).z64"     # read only
N64_RAM, N64_FILE, N64_SIZE = 0x80000400, 0x1000, 0x100000        # code: ROM 0x1000.. = RAM 0x80000400..
VERSIONS = ("usa", "eur", "ger", "jpn")
# target heights the PC object scripts move to: they identify set_obj_move's switch in MIPS code
SCRIPT_HEIGHTS = {-200, -370, -496, -580, -610, -640, -650, -680, -730, -800, -850, -890, -1000}


def s32(v):
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v & 0x80000000 else v


# ---------------------------------------------------------------- programs

class PC:
    """NC.EXE: code bytes and the routine names of the Ghidra export."""

    def __init__(self):
        self.pe = pefile.PE(PC_EXE, fast_load=True)
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        text = [s for s in self.pe.sections if s.Name.startswith(b".text")][0]
        self.text = (self.base + text.VirtualAddress, self.base + text.VirtualAddress + text.Misc_VirtualSize)
        self.funcs = {}
        with open(PC_NAMES, encoding="utf-8", errors="replace") as f:
            for row in csv.reader(f, delimiter="\t"):
                try:
                    self.funcs[row[1]] = (int(row[0], 16), int(row[2]))
                except (ValueError, IndexError):
                    pass
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        self.md.detail = True

    def read(self, va, n):
        o = self.pe.get_offset_from_rva(va - self.base)
        return self.pe.__data__[o:o + n]

    def disasm(self, addr, size):
        return list(self.md.disasm(self.read(addr, size), addr))

    def routine(self, name):
        """(name, address, size) of a routine given by name or by its 0x address."""
        if name.lower().startswith("0x"):
            a = int(name, 16)
            for n, (b, size) in self.funcs.items():
                if b == a:
                    return n, a, size
            raise SystemExit(f"no PC routine starts at {name}")
        if name not in self.funcs:
            raise SystemExit(f"unknown PC routine {name!r} (names: {PC_NAMES})")
        return (name,) + self.funcs[name]


class Mips:
    """A MIPS program: a PS1 PSX2.EXE (little-endian; PS-X EXE header: load address at +0x18,
    size at +0x1C, code from file offset 0x800) or the N64 code segment (big-endian)."""

    def __init__(self, label, data, file_off, ram, size, big):
        self.label, self.data, self.file_off, self.ram, self.size, self.big = label, data, file_off, ram, size, big
        mode = (capstone.CS_MODE_MIPS64 | capstone.CS_MODE_BIG_ENDIAN) if big else \
            (capstone.CS_MODE_MIPS32 | capstone.CS_MODE_LITTLE_ENDIAN)
        self.md = capstone.Cs(capstone.CS_ARCH_MIPS, mode)
        self.md.detail = True
        self.md.skipdata = True                    # data words in the code come out with id 0
        self._routines = self._fps = None

    @classmethod
    def ps1(cls, ver):
        return cls.ps1_file(ver, PS1_EXE.format(ver))

    @classmethod
    def ps1_file(cls, ver, path):
        """Any PS-X EXE of a disc (PSX2.EXE, the boot program, PSX.EXE, ...)."""
        with open(path, "rb") as f:
            d = f.read()
        return cls(f"PS1 {ver}", d, 0x800, int.from_bytes(d[0x18:0x1C], "little"),
                   int.from_bytes(d[0x1C:0x20], "little"), False)

    @classmethod
    def n64(cls):
        with open(N64_ROM, "rb") as f:
            return cls("N64", f.read(), N64_FILE, N64_RAM, N64_SIZE, True)

    def read(self, addr, n):
        o = addr - self.ram + self.file_off
        return self.data[o:o + n]

    def disasm(self, start, end):
        return [i for i in self.md.disasm(self.read(start, end - start), start) if i.id]

    def routines(self):
        """(start, end) of every called routine: each 'jal' target up to the next one."""
        if self._routines is None:
            t = sorted({i.operands[0].imm for i in self.disasm(self.ram, self.ram + self.size)
                        if i.mnemonic == "jal"})
            t = [a for a in t if self.ram <= a < self.ram + self.size]
            self._routines = list(zip(t, t[1:] + [self.ram + self.size]))
        return self._routines

    def fingerprints(self):
        if self._fps is None:
            self._fps = [(s, e, mips_fingerprint(self, s, e)) for s, e in self.routines()]
        return self._fps


# ---------------------------------------------------------------- fingerprints

X86_SHIFTS = {"shl", "shr", "sar", "sal", "rol", "ror"}
MIPS_SHIFTS = {"sll", "srl", "sra", "dsll", "dsrl", "dsra", "dsll32", "dsrl32", "dsra32"}
MIPS_LOGIC = {"and", "or", "xor", "nor", "slt", "sltu", "beq", "bne"}
MIPS_NOBASE = (mips.MIPS_REG_SP, mips.MIPS_REG_GP)


def keep_pc(v):
    return abs(v) > 2 and not 0x400000 <= v < 0xA00000                  # PC addresses


def keep_mips(v):
    u = v & 0xFFFFFFFF
    return abs(v) > 2 and not 0x80000000 <= u < 0x80800000 and not 0x1F800000 <= u < 0x1F810000


def pc_fingerprint(pc, addr, size):
    out = set()
    for i in pc.disasm(addr, size):
        m = i.mnemonic
        if m.startswith(("call", "j")) or m in X86_SHIFTS:
            continue
        for op in i.operands:
            if op.type == x86.X86_OP_IMM:
                v = s32(op.imm)
                if op.size == 1 and m in ("test", "and", "or", "xor") and v < 0:
                    v &= 0xFF
                if keep_pc(v):
                    out.add(v)
            elif op.type == x86.X86_OP_MEM and op.mem.base not in (x86.X86_REG_ESP, x86.X86_REG_EBP):
                v = s32(op.mem.disp)
                if keep_pc(v):
                    out.add(v)
    return out


def mips_fingerprint(prog, start, end, skip=()):
    """Numbers used in [start, end); 'skip' = instruction addresses to leave out. 'hi' tracks
    registers holding a lui value (or an address / constant built from one)."""
    out, hi = set(), {}
    for i in prog.disasm(start, end):
        if i.address in skip:
            continue
        ops, m = i.operands, i.mnemonic
        if m == "lui":
            hi[ops[0].reg] = (ops[1].imm << 16) & 0xFFFFFFFF
            continue
        if m in ("addu", "move") and ops and ops[0].type == mips.MIPS_OP_REG:
            src = [o.reg for o in ops[1:] if o.type == mips.MIPS_OP_REG and o.reg in hi]
            if src:                                     # pointer + index: still that address
                hi[ops[0].reg] = hi[src[0]]
                continue
        if m in ("addiu", "ori") and len(ops) == 3 and ops[1].type == mips.MIPS_OP_REG:
            imm = ops[2].imm if m == "addiu" else ops[2].imm & 0xFFFF
            if ops[1].reg in hi:
                full = (hi[ops[1].reg] + imm if m == "addiu" else hi[ops[1].reg] | imm) & 0xFFFFFFFF
                if keep_mips(s32(full)):
                    out.add(s32(full))
                hi[ops[0].reg] = full
                continue
            if ops[1].reg not in MIPS_NOBASE and keep_mips(s32(imm)):
                out.add(s32(imm))
            hi.pop(ops[0].reg, None)
            continue
        if m in MIPS_LOGIC:
            for o in (ops if m[0] == "b" else ops[1:]):
                if o.type == mips.MIPS_OP_REG and o.reg in hi and keep_mips(s32(hi[o.reg])):
                    out.add(s32(hi[o.reg]))
        if m[0] not in "jb":
            for op in ops:
                if op.type == mips.MIPS_OP_IMM and m not in MIPS_SHIFTS:
                    v = op.imm & 0xFFFF if m in ("andi", "xori") else s32(op.imm)
                    if keep_mips(v):
                        out.add(v)
                elif op.type == mips.MIPS_OP_MEM and op.mem.base not in MIPS_NOBASE:
                    v = s32(hi[op.mem.base] + op.mem.disp) if op.mem.base in hi else op.mem.disp
                    if keep_mips(v):
                        out.add(v)
        if ops and ops[0].type == mips.MIPS_OP_REG and m[0] not in "sbj":
            hi.pop(ops[0].reg, None)
    return out


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 0.0


def best_ps1(pc, prog, name, n=2):
    """The n best PS1 routines for a PC routine: (name, addr, size, fingerprint, [(score, s, e, fp)])."""
    nm, addr, size = pc.routine(name)
    a = pc_fingerprint(pc, addr, size)
    scored = sorted(((jaccard(a, b), s, e, b) for s, e, b in prog.fingerprints() if b),
                    key=lambda x: (-x[0], x[1]))
    return nm, addr, size, a, scored[:n]


# ---------------------------------------------------------------- flag-bit operations

def bit_kind(op, mask, bits):
    full = (1 << bits) - 1
    mask &= full
    if op == "or":
        return "set", mask
    if op == "xor":
        return "flip", mask
    if op == "and" and bin(mask).count("1") > bits // 2:
        return "clear", ~mask & full
    return "test", mask


def put(out, disp, shift, kind, mask):
    m = (mask << (shift + 8 * (disp & 3))) & 0xFFFFFFFF
    if m:
        out.add((disp & ~3, kind, m))


X86_FAMILY = {}
for _f in "abcd":
    for _r, _extra in ((f"e{_f}x", 0), (f"{_f}x", 0), (f"{_f}l", 0), (f"{_f}h", 8)):
        X86_FAMILY[_r] = (_f, _extra)
for _r in ("esi", "edi", "ebp", "esp"):
    X86_FAMILY[_r] = X86_FAMILY[_r[1:]] = (_r, 0)
BITS = {1: 8, 2: 16, 4: 32}


def pc_bits(pc, addr, size):
    out, src, const = set(), {}, {}

    def fam(i, op):
        return X86_FAMILY.get(i.reg_name(op.reg), (None, 0)) if op.type == x86.X86_OP_REG else (None, 0)

    def field(op):
        return (op.type == x86.X86_OP_MEM and (op.mem.base or op.mem.index) and abs(op.mem.disp) < 0x10000
                and op.mem.base not in (x86.X86_REG_ESP, x86.X86_REG_EBP))

    for i in pc.disasm(addr, size):
        m, ops = i.mnemonic, i.operands
        if m in ("mov", "movzx", "movsx") and len(ops) == 2 and ops[0].type == x86.X86_OP_REG:
            f = fam(i, ops[0])[0]
            src.pop(f, None)
            const.pop(f, None)
            if field(ops[1]):
                src[f] = (ops[1].mem.disp, 0)
            elif ops[1].type == x86.X86_OP_IMM:
                const[f] = ops[1].imm & 0xFFFFFFFF
            continue
        if m in ("shr", "sar") and len(ops) == 2 and ops[1].type == x86.X86_OP_IMM:
            f = fam(i, ops[0])[0]
            if f in src:
                src[f] = (src[f][0], src[f][1] + ops[1].imm)
            continue
        if m in ("test", "and", "or", "xor") and len(ops) == 2:
            mask = ops[1].imm if ops[1].type == x86.X86_OP_IMM else const.get(fam(i, ops[1])[0])
            if mask is not None:
                op = "and" if m == "test" else m
                if field(ops[0]):
                    put(out, ops[0].mem.disp, 0, *bit_kind(op, mask, BITS[ops[0].size]))
                else:
                    f, extra = fam(i, ops[0])
                    if f in src:
                        put(out, src[f][0], src[f][1] + extra, *bit_kind(op, mask, BITS[ops[0].size]))
                        if m != "test":
                            src.pop(f, None)
            continue
        if ops and ops[0].type == x86.X86_OP_REG and m not in ("cmp", "push"):
            f = fam(i, ops[0])[0]
            src.pop(f, None)
            const.pop(f, None)
    return out


MIPS_LOADS = {"lw": 4, "lh": 2, "lhu": 2, "lb": 1, "lbu": 1}


def mips_bits(prog, start, end):
    out, src, const = set(), {}, {}
    zero = mips.MIPS_REG_ZERO
    for i in prog.disasm(start, end):
        m, ops = i.mnemonic, i.operands
        regs = [o.reg for o in ops if o.type == mips.MIPS_OP_REG]
        if m in MIPS_LOADS:
            src.pop(ops[0].reg, None)
            const.pop(ops[0].reg, None)
            if ops[1].mem.base not in MIPS_NOBASE and ops[1].mem.base not in const:
                src[ops[0].reg] = (ops[1].mem.disp, 0, MIPS_LOADS[m])
            continue
        if m == "lui":
            src.pop(ops[0].reg, None)
            const[ops[0].reg] = (ops[1].imm << 16) & 0xFFFFFFFF
            continue
        if m in ("addiu", "ori") and len(ops) == 3 and ops[1].type == mips.MIPS_OP_REG and \
                (ops[1].reg == zero or ops[1].reg in const):
            c = const.get(ops[1].reg, 0)
            const[ops[0].reg] = ((c + ops[2].imm) if m == "addiu" else (c | (ops[2].imm & 0xFFFF))) & 0xFFFFFFFF
            src.pop(ops[0].reg, None)
            continue
        if m == "nor" and len(regs) == 3 and regs[1] in const and regs[2] == zero:
            const[regs[0]] = ~const[regs[1]] & 0xFFFFFFFF
            continue
        if m in ("srl", "sra") and len(ops) == 3 and ops[1].reg in src:
            d, sh, size = src[ops[1].reg]
            src[ops[0].reg] = (d, sh + ops[2].imm, size)
            continue
        if m in ("andi", "ori", "xori") and len(ops) == 3 and ops[1].reg in src:
            d, sh, size = src[ops[1].reg]
            put(out, d, sh, *bit_kind(m[:-1], ops[2].imm & 0xFFFF, 8 * size if m == "andi" and not sh else 32))
            src.pop(ops[0].reg, None)
            const.pop(ops[0].reg, None)
            continue
        if m in ("and", "or", "xor") and len(regs) == 3:
            for x, y in ((regs[1], regs[2]), (regs[2], regs[1])):
                if x in src and y in const:
                    d, sh, _ = src[x]
                    put(out, d, sh, *bit_kind(m, const[y], 32))
                    break
            src.pop(regs[0], None)
            const.pop(regs[0], None)
            continue
        if ops and ops[0].type == mips.MIPS_OP_REG and m[0] not in "sbj":
            src.pop(ops[0].reg, None)
            const.pop(ops[0].reg, None)
    return out


def show_bits(s):
    return ", ".join(f"{k} +0x{w:X}:{m:#x}" for w, k, m in sorted(s)) or "-"


# ---------------------------------------------------------------- the object scripts

def pc_scripts(pc):
    """set_obj_move's switch: {script 1..100: code address}, the table, the routine's end. The PC
    picks a slot with a byte table, then jumps through a table of slot addresses."""
    _, addr, size = pc.routine("set_obj_move")
    table = index = None
    for i in pc.disasm(addr, size):
        for op in i.operands:
            if op.type == x86.X86_OP_MEM and (op.mem.index or op.mem.base) and op.mem.disp > 0x400000:
                if i.mnemonic == "jmp" and op.mem.scale == 4:
                    table = op.mem.disp
                elif op.size == 1:
                    index = op.mem.disp
    idx = pc.read(index, 100)
    slots = struct.unpack("<%dI" % (max(idx) + 1), pc.read(table, 4 * (max(idx) + 1)))
    return {c: slots[idx[c - 1]] for c in range(1, 101)}, table, addr + size


def mips_scripts(prog):
    """The 100-way switch ('sltiu rX, rY, 100', the table address from lui + addiu or lui + lw,
    then 'jr') whose cases use most of the scripts' target heights: {script: address}, the switch
    address, the table, and the end of the last block (the 'jr $ra' after it)."""
    e = ">" if prog.big else "<"
    words = struct.unpack(f"{e}{prog.size // 4}I", prog.read(prog.ram, prog.size // 4 * 4))
    best = None
    for k, w in enumerate(words):
        if w >> 26 != 0x0B or w & 0xFFFF != 100:                # sltiu ..., 100
            continue
        at = prog.ram + 4 * k
        reg = hi = lo = None
        for i in prog.disasm(at, at + 48):
            if i.mnemonic == "lui":
                reg, hi = i.operands[0].reg, i.operands[1].imm
            elif hi is not None and lo is None and i.mnemonic == "addiu" and i.operands[1].reg == reg:
                lo = i.operands[2].imm
            elif hi is not None and lo is None and i.mnemonic == "lw" and i.operands[1].mem.base == reg:
                lo = i.operands[1].mem.disp
            if i.mnemonic == "jr":
                break
        if hi is None or lo is None:
            continue
        table = ((hi << 16) + lo) & 0xFFFFFFFF
        if not prog.ram <= table <= prog.ram + prog.size - 400:
            continue
        targets = struct.unpack(f"{e}100I", prog.read(table, 400))
        if not all(prog.ram <= t < prog.ram + prog.size for t in targets) or max(targets) - min(targets) > 0x8000:
            continue                                      # not a table of nearby code addresses
        last = max(targets)
        end = next((i.address + 8 for i in prog.disasm(last, last + 0x400)
                    if i.mnemonic == "jr" and i.op_str == "$ra"), last + 0x100)
        imms = {op.imm for i in prog.disasm(min(targets), end) for op in i.operands
                if op.type == mips.MIPS_OP_IMM}
        score = len(imms & SCRIPT_HEIGHTS)
        if best is None or score > best[0]:
            best = (score, dict(zip(range(1, 101), targets)), at, table, end)
    if best is None:
        raise SystemExit(f"{prog.label}: no object-script switch found")
    return best[1:]


def blocks(cases, end):
    """{script: (start, end)}: from the script's address to the next distinct one."""
    starts = sorted(set(cases.values())) + [end]
    return {c: (a, starts[starts.index(a) + 1]) for c, a in cases.items()}


def default_scripts(cases):
    """The scripts that share the most common address: no code of their own (the switch default)."""
    common = collections.Counter(cases.values()).most_common(1)[0][0]
    return {c for c, a in cases.items() if a == common}


def exit_slots(prog, start, end):
    """Delay-slot instructions of the jumps and branches to the scripts' shared exit (the most
    common 'j' target)."""
    ins = prog.disasm(start, end)
    jumps = collections.Counter(i.operands[0].imm for i in ins if i.mnemonic == "j")
    if not jumps:
        return set()
    target = jumps.most_common(1)[0][0]
    return {i.address + 4 for i in ins if i.mnemonic[0] in "bj" and i.operands
            and i.operands[-1].type == mips.MIPS_OP_IMM and i.operands[-1].imm == target}


def cmd_scripts(args):
    pc = PC()
    pc_cases, pc_table, pc_end = pc_scripts(pc)
    pc_blocks = blocks(pc_cases, pc_end)
    pc_default = default_scripts(pc_cases)
    rows = [("PC", pc.routine("set_obj_move")[1], pc_table, len(set(pc_cases.values())), pc_default)]
    ps_fp = {}
    for ver in VERSIONS:
        prog = Mips.ps1(ver)
        cases, at, table, end = mips_scripts(prog)
        skip = exit_slots(prog, min(cases.values()), end)
        ps_fp[ver] = {c: mips_fingerprint(prog, s, e, skip) for c, (s, e) in blocks(cases, end).items()}
        rows.append((prog.label, at, table, len(set(cases.values())), default_scripts(cases)))
    n64 = Mips.n64()
    cases, at, table, end = mips_scripts(n64)
    rows.append(("N64", at, table, len(set(cases.values())), default_scripts(cases)))

    print("set_obj_move, the object scripts 1-100")
    print("  version   switch    table     blocks  scripts without code")
    for label, at, table, nb, dflt in rows:
        print(f"  {label:9} {at:08X}  {table:08X}  {nb:6}  {len(dflt)}")
    same = all(r[4] == pc_default for r in rows)
    print(f"  scripts without code: {'the same in every version' if same else 'DIFFER between versions'}: "
          + ", ".join(map(str, sorted(pc_default))))
    for label, *_, dflt in rows:
        if dflt != pc_default:
            print(f"    {label}: only PC {sorted(pc_default - dflt)}, only {label} {sorted(dflt - pc_default)}")

    with_code = [c for c in range(1, 101) if c not in pc_default]
    pc_fp = {c: pc_fingerprint(pc, s, e - s) for c, (s, e) in pc_blocks.items()}
    agree =[c for c in range(1, 101) if all(ps_fp[v][c] == ps_fp["usa"][c] for v in VERSIONS)]
    print(f"\nThe four PS1 programs: the same numbers in {len(agree)} of 100 scripts")
    for c in range(1, 101):
        if c not in agree:
            groups = collections.defaultdict(list)
            for v in VERSIONS:
                groups[tuple(sorted(ps_fp[v][c]))].append(v)
            print(f"  script {c}: " + " | ".join(f"{', '.join(vs)} {list(fp)}" for fp, vs in groups.items()))
    for ver in VERSIONS:
        n = sum(pc_fp[c] == ps_fp[ver][c] for c in with_code)
        print(f"PC against PS1 {ver}: the same numbers in {n} of the {len(with_code)} scripts with code"
              + ("" if args.verbose else " (-v lists the others; most are compiler habits, see the docstring)"))
        if args.verbose:
            for c in with_code:
                a, b = pc_fp[c], ps_fp[ver][c]
                if a != b:
                    print(f"    script {c}: only PC {sorted(a - b)}, only PS1 {sorted(b - a)}")


def cmd_case(args):
    pc = PC()
    pc_cases, _, pc_end = pc_scripts(pc)
    pc_blocks = blocks(pc_cases, pc_end)
    progs = [Mips.ps1(v.strip()) for v in args.ps1.split(",") if v.strip()] + [Mips.n64()]
    found = []
    for prog in progs:
        cases, _, _, end = mips_scripts(prog)
        found.append((prog, blocks(cases, end)))
    for n in args.script:
        s, e = pc_blocks[n]
        print(f"===== script {n}: PC {s:08X}-{e:08X}")
        for i in pc.disasm(s, e - s):
            print(f"  {i.address:08X}  {i.mnemonic} {i.op_str}")
        for prog, bl in found:
            s, e = bl[n]
            print(f"----- script {n}: {prog.label} {s:08X}-{e:08X}")
            for i in prog.disasm(s, e):
                print(f"  {i.address:08X}  {i.mnemonic} {i.op_str}")


# ---------------------------------------------------------------- routines

def cmd_match(args):
    pc, prog = PC(), Mips.ps1(args.ver)
    for name in args.names:
        nm, addr, size, a, best = best_ps1(pc, prog, name, 3)
        print(f"== {nm} (PC {addr:08X}, {size} bytes, {len(a)} numbers)")
        for score, s, e, b in best:
            print(f"   {prog.label} {s:08X}-{e:08X} ({e - s} bytes)  score {score:.2f}")
            print(f"      only PC : {sorted(a - b, key=abs)}")
            print(f"      only PS1: {sorted(b - a, key=abs)}")


def cmd_bits(args):
    pc, prog = PC(), Mips.ps1(args.ver)
    for name in args.names:
        nm, addr, size, _, best = best_ps1(pc, prog, name, 2)
        (score, s, e, _), runner = best[0], (best[1][0] if len(best) > 1 else 0.0)
        a, b = pc_bits(pc, addr, size), mips_bits(prog, s, e)
        print(f"== {nm}: PC {addr:08X} | {prog.label} {s:08X}-{e:08X} (score {score:.2f}, next {runner:.2f})")
        print(f"   shared  : {show_bits(a & b)}")
        print(f"   PC only : {show_bits(a - b)}")
        print(f"   PS1 only: {show_bits(b - a)}")


def cmd_fields(args):
    pc, prog = PC(), Mips.ps1(args.ver)
    offsets = [int(x, 0) for x in args.offsets]

    def vocabulary(items, bits_of):
        voc = {f: collections.defaultdict(set) for f in offsets}
        for label, a, b in items:
            try:
                ops = bits_of(a, b)
            except (capstone.CsError, pefile.PEFormatError, ValueError):
                continue
            for w, k, m in ops:
                if w in voc:
                    voc[w][(k, m)].add(label)
        return voc

    lo, hi = pc.text
    va = vocabulary([(n, a, s) for n, (a, s) in pc.funcs.items() if lo <= a < hi and s > 0],
                    lambda a, s: pc_bits(pc, a, s))
    vb = vocabulary([(f"{s:08X}", s, e) for s, e in prog.routines()], lambda s, e: mips_bits(prog, s, e))
    for f in offsets:
        print(f"===== word +0x{f:X}  (count of routines; the names are PC routines, else PS1 addresses)")
        for k, m in sorted(set(va[f]) | set(vb[f]), key=lambda km: (km[1], km[0])):
            a, b = va[f].get((k, m), set()), vb[f].get((k, m), set())
            tag = "both" if a and b else ("PC only" if a else "PS1 only")
            print(f"  {k:5} {m:#010x}  PC {len(a):3}  PS1 {len(b):3}  {tag:8}  {', '.join(sorted(a or b)[:4])}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("match", help="the PS1 routine matching each PC routine")
    p.add_argument("ver", choices=VERSIONS)
    p.add_argument("names", nargs="+")
    p.set_defaults(run=cmd_match)
    p = sub.add_parser("bits", help="flag-bit operations of a PC routine and its PS1 twin")
    p.add_argument("ver", choices=VERSIONS)
    p.add_argument("names", nargs="+")
    p.set_defaults(run=cmd_bits)
    p = sub.add_parser("fields", help="every flag operation on the word at a structure offset")
    p.add_argument("ver", choices=VERSIONS)
    p.add_argument("offsets", nargs="+")
    p.set_defaults(run=cmd_fields)
    p = sub.add_parser("scripts", help="set_obj_move in every version")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(run=cmd_scripts)
    p = sub.add_parser("case", help="the code of object scripts in every version")
    p.add_argument("script", nargs="+", type=int)
    p.add_argument("--ps1", default="usa,eur", help="PS1 versions to show (default usa,eur)")
    p.set_defaults(run=cmd_case)
    args = ap.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
