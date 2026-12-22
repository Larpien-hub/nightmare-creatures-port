"""trace_compare.py: line up the PC port's demo trace with PS1 Europe's and show where they part.

Inputs
------
* PS1: a trace from tools/capture/ps1_trace.py (reference/captures/ps1_eur/<name>.txt): "# demo N"
  headers, then one line per demo frame: "calls C step S rand R hero X Y Z act A".
* PC: the port's log with `[patches] attract_demos_trace=1` (port/game/ncport.log, or the copy
  run_game.py keeps in reference/captures/win_iso/<NAME>.ncport.log): lines
  "demo trace: calls C step S rand R hero X Y Z act A"; each demo starts after the line
  "attract_demos: map M (level index I) plays PS1 Europe's recording".

How
---
Both games advance a demo by the recorded clock steps, so `calls` (the game clock after the step)
names the same moment on both machines. For each demo the tool walks the frames in order of
`calls`, and prints the first frame where the random counter, the hero's position or his action
differs, with a few frames before and after, then a count of differing frames. The random counter
is Myrand's position in its 64-entry table: one more there means one more random number drawn.
A small position difference (a unit or two) can be rounding; the tool reports it anyway, marked.

With --draws (traces made with `ps1_trace.py --draws` and the port's trace, which logs draws
whenever it traces): the PS1 lines "draws N: ra ..." and the PC lines "demo draws: N ra ..." list
the return address of every random number drawn in the frame before. The tool then shows, at the
first frame whose draws differ, both lists with the routine each address lies in: PC names from
the Ghidra export of NC.EXE (work/ghidra/nc_pc/export/functions.tsv), PS1 Europe addresses from
work/ghidra/ps1_eur/export/functions.tsv (unnamed there; `ps1_compare.py match eur NAME` pairs
them with the PC's).

Usage (project root):
    .venv\\Scripts\\python.exe -I tools\\capture\\trace_compare.py PS1_TRACE PC_LOG [--demo N] [--context K] [--draws]
"""
import argparse
import bisect
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

LINE = re.compile(r"calls (-?\d+) step (-?\d+) rand (\d+) hero (-?\d+) (-?\d+) (-?\d+) act (\d+)(?: sect (-?\d+))?")


def read_ps1(path, draws=None):
    demos = []
    for line in open(path, encoding="utf-8"):
        if line.startswith("# demo"):
            demos.append([])
        elif line.startswith("draws ") and draws is not None and demos and demos[-1]:
            draws[(len(demos), demos[-1][-1][0])] = [int(v, 16) for v in line.split(":", 1)[1].split()]
        else:
            m = LINE.search(line)
            if m and demos:
                demos[-1].append(tuple(int(v) if v else -1 for v in m.groups()))
    return demos


def read_pc(path, draws=None):
    demos, maps = [], []
    for line in open(path, encoding="utf-8", errors="replace"):
        if "demo draws:" in line and draws is not None and demos and demos[-1]:
            draws[(len(demos), demos[-1][-1][0])] = [int(v, 16) for v in line.split("demo draws:", 1)[1].split()[1:]]
            continue
        m = re.search(r"map (\d+) \(level index \d+\) plays", line)
        if m:
            demos.append([])
            maps.append(int(m.group(1)))
            continue
        if "demo trace:" in line and demos:
            m = LINE.search(line)
            if m:
                demos[-1].append(tuple(int(v) if v else -1 for v in m.groups()))
    return demos, maps


def fmt(r):
    return (f"calls {r[0]:6d} step {r[1]:4d} rand {r[2]:2d} hero {r[3]:6d} {r[4]:6d} {r[5]:6d} act {r[6]:3d}"
            f" sect {r[7]:3d}")


def compare(n, ps1, pc, context):
    a = {r[0]: r for r in ps1}
    b = {r[0]: r for r in pc}
    common = sorted(set(a) & set(b))
    print(f"== demo {n}: PS1 {len(ps1)} frames, PC {len(pc)} frames, {len(common)} at the same clock")
    first, differ = None, 0
    for i, c in enumerate(common):
        if a[c][2:] != b[c][2:]:
            differ += 1
            if first is None:
                first = i
    if first is None:
        print("   identical at every common frame")
        return
    for c in common[max(0, first - context):first + context + 1]:
        mark = "  " if a[c][2:] == b[c][2:] else "!!"
        print(f" {mark} PS1 {fmt(a[c])}")
        if a[c][2:] != b[c][2:]:
            print(f"    PC  {fmt(b[c])}")
    print(f"   first difference at frame {first} of {len(common)}; {differ} frames differ")


class Names:
    """The routine an address lies in, from a Ghidra functions.tsv export."""

    def __init__(self, tsv):
        self.starts, self.names = [], []
        if os.path.isfile(tsv):
            rows = []
            for line in open(tsv, encoding="utf-8"):
                p = line.rstrip("\n").split("\t")
                try:
                    rows.append((int(p[0], 16), p[1]))
                except (ValueError, IndexError):
                    pass
            rows.sort()
            self.starts = [r[0] for r in rows]
            self.names = [r[1] for r in rows]

    def __call__(self, addr):
        i = bisect.bisect_right(self.starts, addr) - 1
        return self.names[i] if i >= 0 else "?"


def compare_draws(n, ps1, pc, d1, d2, context):
    pcn = Names(os.path.join(ROOT, "work", "ghidra", "nc_pc", "export", "functions.tsv"))
    psn = Names(os.path.join(ROOT, "work", "ghidra", "ps1_eur", "export", "functions.tsv"))
    a = {r[0]: r for r in ps1}
    b = {r[0]: r for r in pc}
    common = sorted(set(a) & set(b))
    for i, c in enumerate(common):
        x, y = d1.get((n, c), []), d2.get((n, c), [])
        if len(x) != len(y):
            print(f"== demo {n}: first frame whose number of draws differs: {i} (calls {c}): "
                  f"PS1 {len(x)}, PC {len(y)}")
            for cc in common[max(0, i - context):i]:
                print(f"   frame calls {cc}: PS1 {len(d1.get((n, cc), []))}, PC {len(d2.get((n, cc), []))}")
            print("   PS1 callers:", ", ".join(f"{psn(v - 8)}+{v - 8:x}" for v in x))
            print("   PC  callers:", ", ".join(f"{pcn(v)}@{v:x}" for v in y))
            return
    print(f"== demo {n}: the same number of draws at every common frame")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ps1")
    ap.add_argument("pc")
    ap.add_argument("--demo", type=int, default=0, help="only this demo (1-6)")
    ap.add_argument("--context", type=int, default=4)
    ap.add_argument("--draws", action="store_true", help="compare the random draws (see above)")
    args = ap.parse_args()
    d1, d2 = ({}, {}) if args.draws else (None, None)
    ps1 = read_ps1(args.ps1, d1)
    pc, maps = read_pc(args.pc, d2)
    for n in range(1, min(len(ps1), len(pc)) + 1):
        if args.demo and n != args.demo:
            continue
        print(f"(map {maps[n - 1]})")
        if args.draws:
            compare_draws(n, ps1[n - 1], pc[n - 1], d1, d2, args.context)
        else:
            compare(n, ps1[n - 1], pc[n - 1], args.context)


if __name__ == "__main__":
    main()
