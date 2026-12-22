"""Run one routine of a game program (PS1 PSX2.EXE or the N64 cartridge code) on a copy of its
memory, to test what the code does without an emulator.

Why
---
Reading machine code is where mistakes creep in. For self-contained routines (no hardware, no
interrupts: a password checker, a checksum, a formula) it is safer to *run* the original code on
chosen inputs and look at what it writes. This module is a tiny MIPS interpreter for that: it
executes the plain integer instructions the C compiler produced and nothing else. The game data
it needs comes from the user's own copy of the game (the same files ps1_compare.py reads); nothing
is written anywhere.

What it can do (and not)
------------------------
* Memory: 4 MB from 0x80000000. The program image is copied in at its load address (PS1: from the
  PS-X EXE header; N64: cartridge 0x1000.. at 0x80000400, 1 MB, then the variables area the boot
  code clears, 0x800A4AF0..0x80136720, is cleared too). Everything else starts at zero, so the
  caller writes the globals the routine reads (level, lives, ...) before running it.
* Instructions: integer arithmetic and logic, shifts, loads and stores (also the unaligned
  lwl / lwr / swl / swr the compiler uses to copy strings), mult / div with hi / lo, jumps,
  branches with their delay slot, and the N64's "branch likely" forms (the delay slot runs only
  when the branch is taken). Anything else (floating point, coprocessor, syscalls) stops the run
  with an error naming the instruction: the routine is then not suitable.
* Calls: by default a called routine is run too. `stubs` maps a routine address to a Python
  function (it gets the Machine and may return a value for $v0) or to None (skip the call, $v0 =
  0). Stub everything that draws, plays sound or touches hardware.
* PS1 programs get $gp as their start-up code sets it (the lui / addiu pair at the entry point;
  the PS-X EXE header's $gp field is 0 in these programs). Addresses below 0x80000000 stop the
  run with an error: on these programs they mean a setup mistake (as $gp = 0 once was).

Use (from Python, project root on the path):
    from mips_run import Machine
    m = Machine("n64")                 # or "usa", "eur", "ger", "jpn"
    m.wr(0x800978B0, 2, 5)             # write a 16-bit global
    m.stubs = {0x8002B058: None}       # skip the sound call
    v0 = m.call(0x8003E1A0, 0x4000)    # run the routine with $a0 = 0x4000
    m.rd(0x80094A34, 4)                # read what it wrote

Another PS1 program of the same disc (the boot program SCES_005.82, PSX.EXE, ...) can be run by
passing it as `prog`: Machine("eur", prog=ps1_compare.Mips.ps1_file("eur", path)).

tools/engine/passwords.py uses it to check the password format against the programs' own code;
tools/engine/options.py runs the routines that set the option start values.
"""
import ps1_compare as pc
from capstone import mips as M

MASK = 0xFFFFFFFF
RET = 0x8FFFFFF0                       # fake return address: the run ends when pc reaches it
_NAMES = ["zero", "at", "v0", "v1", "a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3", "t4", "t5",
          "t6", "t7", "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7", "t8", "t9", "k0", "k1",
          "gp", "sp", "fp", "ra"]
_REG = {getattr(M, "MIPS_REG_" + n.upper()): k for k, n in enumerate(_NAMES)}
_REG[M.MIPS_REG_S8] = 30


def s32(v):
    v &= MASK
    return v - (1 << 32) if v & 0x80000000 else v


class Machine:
    def __init__(self, ver, prog=None):
        self.prog = prog or (pc.Mips.n64() if ver == "n64" else pc.Mips.ps1(ver))
        p = self.prog
        self.big = p.big
        self.ram = bytearray(0x400000)
        img = p.data[p.file_off:p.file_off + p.size]
        o = p.ram - 0x80000000
        self.ram[o:o + len(img)] = img
        self.r = [0] * 32
        self.hi = self.lo = 0
        self.stubs = {}
        self._cache = {}
        self.steps = 0
        if self.big:
            # N64: the copy is 1 MB of cartridge, longer than the program, so the variables area
            # (BSS) holds leftover cartridge bytes. The boot code clears it ($t0..$t1) before the
            # game starts; do the same.
            regs = self._boot_regs(int.from_bytes(p.data[8:12], "big"), 8)
            lo, hi = regs["$t0"] - 0x80000000, regs["$t1"] - 0x80000000
            self.ram[lo:hi] = bytes(hi - lo)
            self.bss = (regs["$t0"], regs["$t1"])
        else:
            # PS1: $gp as the start-up code sets it (the PS-X EXE header field is 0 here).
            self.r[28] = self._boot_regs(int.from_bytes(p.data[0x10:0x14], "little"))["$gp"]

    def _boot_regs(self, entry, n=64):
        """Registers the start-up code sets with a lui + addiu pair in its first n instructions."""
        hi, val = {}, {}
        for i in self.prog.disasm(entry, entry + 4 * n):
            ops = i.op_str.replace(" ", "").split(",")
            if i.mnemonic == "lui":
                hi[ops[0]] = i.operands[1].imm << 16
            elif i.mnemonic == "addiu" and len(ops) == 3 and ops[0] == ops[1] and ops[0] in hi:
                val[ops[0]] = (hi.pop(ops[0]) + i.operands[2].imm) & MASK
        return val

    # memory ---------------------------------------------------------------------------------
    def _off(self, a):
        a &= MASK
        if 0xA0000000 <= a < 0xA0400000:          # uncached mirror
            a -= 0x20000000
        if not 0x80000000 <= a < 0x80400000:
            raise RuntimeError(f"address outside RAM: {a:08X}")
        return a - 0x80000000

    def rd(self, a, n, signed=False):
        o = self._off(a)
        return int.from_bytes(self.ram[o:o + n], "big" if self.big else "little", signed=signed)

    def wr(self, a, n, v):
        o = self._off(a)
        self.ram[o:o + n] = (v & ((1 << (8 * n)) - 1)).to_bytes(n, "big" if self.big else "little")

    def rb(self, a):
        return self.ram[self._off(a)]

    def wb(self, a, v):
        self.ram[self._off(a)] = v & 0xFF

    def bytes_at(self, a, n):
        o = self._off(a)
        return bytes(self.ram[o:o + n])

    # running --------------------------------------------------------------------------------
    def _ins(self, a):
        i = self._cache.get(a)
        if i is None:
            o = self._off(a)
            i = next(self.prog.md.disasm(bytes(self.ram[o:o + 4]), a), None)
            if i is None or not i.id:
                raise RuntimeError(f"cannot decode the instruction at {a:08X}")
            self._cache[a] = i
        return i

    def _get(self, op):
        return self.r[_REG[op.reg]]

    def _set(self, op, v):
        k = _REG[op.reg]
        if k:
            self.r[k] = v & MASK

    def call(self, addr, *args, limit=500000):
        """Run the routine at addr with $a0.. = args; return $v0 (signed) when it returns."""
        for k, v in enumerate(args):
            self.r[4 + k] = v & MASK
        self.r[29] = 0x803F0000
        self.r[31] = RET
        pc_, npc = addr, addr + 4
        self.steps = 0
        while pc_ != RET:
            self.steps += 1
            if self.steps > limit:
                raise RuntimeError(f"no return after {limit} steps (at {pc_:08X})")
            res = self._step(self._ins(pc_), npc)
            if res is None:
                pc_, npc = npc, npc + 4
                continue
            kind, tgt = res
            if kind == "skip":                           # branch likely, not taken
                pc_, npc = npc + 4, npc + 8
                continue
            if self._step(self._ins(npc), npc + 4) is not None:
                raise RuntimeError(f"jump in a delay slot at {npc:08X}")
            if kind == "call":
                stub = self.stubs.get(tgt, "run")
                if stub != "run":
                    v = stub(self) if stub else 0
                    if v is not None:
                        self.r[2] = v & MASK
                    pc_, npc = npc + 4, npc + 8
                    continue
                self.r[31] = (npc + 4) & MASK
            pc_, npc = tgt, tgt + 4
        return s32(self.r[2])

    def _step(self, i, npc):
        m, ops = i.mnemonic, i.operands
        g, s = self._get, self._set
        if m == "nop":
            return None
        if m in ("addiu", "addi", "daddiu"):
            s(ops[0], g(ops[1]) + ops[2].imm)
        elif m == "ori":
            s(ops[0], g(ops[1]) | (ops[2].imm & 0xFFFF))
        elif m == "andi":
            s(ops[0], g(ops[1]) & (ops[2].imm & 0xFFFF))
        elif m == "xori":
            s(ops[0], g(ops[1]) ^ (ops[2].imm & 0xFFFF))
        elif m == "lui":
            s(ops[0], (ops[1].imm & 0xFFFF) << 16)
        elif m == "move":
            s(ops[0], g(ops[1]))
        elif m in ("addu", "add", "daddu"):
            s(ops[0], g(ops[1]) + g(ops[2]))
        elif m in ("subu", "sub", "dsubu"):
            s(ops[0], g(ops[1]) - g(ops[2]))
        elif m == "negu":
            s(ops[0], -g(ops[1]))
        elif m == "and":
            s(ops[0], g(ops[1]) & g(ops[2]))
        elif m == "or":
            s(ops[0], g(ops[1]) | g(ops[2]))
        elif m == "xor":
            s(ops[0], g(ops[1]) ^ g(ops[2]))
        elif m == "nor":
            s(ops[0], ~(g(ops[1]) | g(ops[2])))
        elif m == "not":
            s(ops[0], ~g(ops[1]))
        elif m == "slt":
            s(ops[0], int(s32(g(ops[1])) < s32(g(ops[2]))))
        elif m == "sltu":
            s(ops[0], int(g(ops[1]) < g(ops[2])))
        elif m == "slti":
            s(ops[0], int(s32(g(ops[1])) < ops[2].imm))
        elif m == "sltiu":
            s(ops[0], int(g(ops[1]) < (ops[2].imm & MASK)))
        elif m == "sll":
            s(ops[0], g(ops[1]) << ops[2].imm)
        elif m == "srl":
            s(ops[0], g(ops[1]) >> ops[2].imm)
        elif m == "sra":
            s(ops[0], s32(g(ops[1])) >> ops[2].imm)
        elif m == "sllv":
            s(ops[0], g(ops[1]) << (g(ops[2]) & 31))
        elif m == "srlv":
            s(ops[0], g(ops[1]) >> (g(ops[2]) & 31))
        elif m == "srav":
            s(ops[0], s32(g(ops[1])) >> (g(ops[2]) & 31))
        elif m in ("mult", "multu"):
            a, b = g(ops[0]), g(ops[1])
            p = s32(a) * s32(b) if m == "mult" else a * b
            self.lo, self.hi = p & MASK, (p >> 32) & MASK
        elif m in ("div", "divu"):
            a, b = g(ops[-2]), g(ops[-1])
            if b:
                if m == "div":
                    qa, qb = s32(a), s32(b)
                    q = abs(qa) // abs(qb) * (1 if (qa >= 0) == (qb >= 0) else -1)
                    self.lo, self.hi = q & MASK, (qa - q * qb) & MASK
                else:
                    self.lo, self.hi = a // b, a % b
        elif m == "mfhi":
            s(ops[0], self.hi)
        elif m == "mflo":
            s(ops[0], self.lo)
        elif m in ("lw", "lh", "lhu", "lb", "lbu", "sw", "sh", "sb", "lwl", "lwr", "swl", "swr"):
            a = (self.r[_REG[ops[1].mem.base]] + ops[1].mem.disp) & MASK
            if m == "lw":
                s(ops[0], self.rd(a, 4))
            elif m == "lh":
                s(ops[0], self.rd(a, 2, True))
            elif m == "lhu":
                s(ops[0], self.rd(a, 2))
            elif m == "lb":
                s(ops[0], self.rd(a, 1, True))
            elif m == "lbu":
                s(ops[0], self.rd(a, 1))
            elif m == "sw":
                self.wr(a, 4, g(ops[0]))
            elif m == "sh":
                self.wr(a, 2, g(ops[0]))
            elif m == "sb":
                self.wr(a, 1, g(ops[0]))
            else:
                self._unaligned(m, ops[0], a)
        elif m in ("j", "b"):
            return ("jump", ops[0].imm & MASK)
        elif m == "jal":
            return ("call", ops[0].imm & MASK)
        elif m == "jr":
            return ("jump", g(ops[0]))
        elif m == "jalr":
            self.r[31] = (npc + 4) & MASK
            return ("jump", g(ops[-1]))
        else:
            base = m[:-1] if m.endswith("l") and m[:-1] in _BRANCH else m
            if base not in _BRANCH:
                raise RuntimeError(f"unsupported instruction {m} {i.op_str} at {i.address:08X}")
            if _BRANCH[base](self, ops):
                return ("jump", ops[-1].imm & MASK)
            if base != m:
                return ("skip", 0)
        return None

    def _unaligned(self, m, op, a):
        k = _REG[op.reg]
        al, byte = a & ~3, a & 3
        word = self.rd(al, 4)
        val = self.r[k]
        # Big-endian: lwl/swl handle the bytes from 'byte' to the word's end; little-endian: the
        # same with the byte position counted from the other side.
        left = byte if self.big else 3 - byte
        if m in ("lwl", "swl"):
            sh = 8 * left
            if m == "lwl":
                new = ((word << sh) & MASK) | (val & ((1 << sh) - 1))
            else:
                mask = MASK >> sh
                self.wr(al, 4, (word & ~mask & MASK) | (val >> sh))
                return
        else:
            sh = 8 * (3 - left)
            if m == "lwr":
                new = (word >> sh) | (val & ~(MASK >> sh) & MASK)
            else:
                mask = (MASK << sh) & MASK
                self.wr(al, 4, (word & ~mask & MASK) | ((val << sh) & MASK))
                return
        if k:
            self.r[k] = new & MASK


_BRANCH = {
    "beq": lambda m, o: m._get(o[0]) == m._get(o[1]),
    "bne": lambda m, o: m._get(o[0]) != m._get(o[1]),
    "beqz": lambda m, o: m._get(o[0]) == 0,
    "bnez": lambda m, o: m._get(o[0]) != 0,
    "bltz": lambda m, o: s32(m._get(o[0])) < 0,
    "bgez": lambda m, o: s32(m._get(o[0])) >= 0,
    "blez": lambda m, o: s32(m._get(o[0])) <= 0,
    "bgtz": lambda m, o: s32(m._get(o[0])) > 0,
}
