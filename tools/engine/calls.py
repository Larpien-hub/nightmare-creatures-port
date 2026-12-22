#!/usr/bin/env python3
"""
calls.py - every place in NC.EXE that calls a routine, with the instructions just before each call.

Why: Ghidra's decompiled text often drops the arguments of the game's register-passing
("__fastcall") routines: the first argument travels in ECX, the second in EDX, and the decompiler
shows `SetRotMatrix();` with nothing between the brackets. The machine code still says where the
argument comes from: a fixed address (`mov ecx, 0x5A1234`: the same place every call, so the same
thing every frame), a field of a structure (`lea ecx, [esi + 0x40]`: one per object) or the stack
(`lea ecx, [esp + 0x10]`: a temporary, rebuilt each call). Nothing is run; the program is only read.

Usage (from the project root):
  .venv\\Scripts\\python.exe -I tools\\engine\\calls.py ADDR [ADDR ...] [--before N] [--exe PATH]
  ADDR    the routine's address in hexadecimal (0x44C7F0)
  --before how many instructions to show before each call (default 6)
  --exe   the program to read (default port/game/NC.EXE, the user's own copy)

Each call is printed under the name of the routine that contains it (from Ghidra's function list,
work/ghidra/nc_pc/export/functions.tsv, when it exists).
"""
import argparse
import bisect
import os
import struct
import sys

import capstone
import pefile


def load_names(path):
    """address -> name, from Ghidra's exported function list."""
    names = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            next(f, None)
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) >= 2:
                    try:
                        names[int(p[0], 16)] = p[1]
                    except ValueError:
                        pass
    return names


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("addr", nargs="+", type=lambda s: int(s, 16))
    ap.add_argument("--before", type=int, default=6)
    ap.add_argument("--exe", default=os.path.join("port", "game", "NC.EXE"))
    a = ap.parse_args()

    pe = pefile.PE(a.exe, fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    text = next(s for s in pe.sections if s.Characteristics & 0x20000000)   # the code section
    code = text.get_data()
    start = base + text.VirtualAddress
    names = load_names(os.path.join("work", "ghidra", "nc_pc", "export", "functions.tsv"))
    starts = sorted(names)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)

    for target in a.addr:
        print(f"== calls to {target:#x} {names.get(target, '')}")
        n = 0
        for i in range(len(code) - 5):
            if code[i] != 0xE8:
                continue
            at = start + i
            if (at + 5 + struct.unpack_from("<i", code, i + 1)[0]) & 0xFFFFFFFF != target:
                continue
            k = bisect.bisect_right(starts, at) - 1
            fn = starts[k] if k >= 0 else start
            # decode from the routine's start (or 80 bytes back) so the instructions line up
            lo = max(fn, at - 80) if fn > at - 400 else at - 80
            ins = list(md.disasm(code[lo - start:at - start + 5], lo))
            if not ins or ins[-1].address != at:   # not on an instruction boundary: try from the routine
                ins = list(md.disasm(code[fn - start:at - start + 5], fn))
            if not ins or ins[-1].address != at:
                continue                           # an E8 byte inside another instruction
            n += 1
            print(f"  in {names.get(fn, hex(fn))} ({fn:#x}), call at {at:#x}")
            for x in ins[-1 - a.before:]:
                print(f"      {x.address:#x}  {x.mnemonic} {x.op_str}")
        print(f"   {n} calls")


if __name__ == "__main__":
    sys.exit(main())
