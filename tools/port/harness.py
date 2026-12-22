"""harness.py: compare two runs of the PC port frame by frame (Phase 8's comparison harness).

Why
---
Phase 8 replaces parts of the original engine (memory tables, renderer, timing, sound). The rule
(docs/PHASE8_PLAN.md) is that a replacement must not change the game. The attract demos give a
repeatable test: the game replays recorded pad input frame by frame on a fixed clock (patch
`attract_demos`), so two runs of the same build play the same frames. Run the demos once with the
original part and once with ours, then compare the logs with this tool.

What is compared
----------------
With `[patches] attract_demos_trace=1` the port logs, for every demo frame:
* "demo trace: calls C step S rand R hero X Y Z act A sect N" (the clock, the demo's read
  position, Myrand's position, the hero, the map sectors drawn);
* "demo chars: slot:x,y,z,health,type,phase ..." (every character in the table; the hero is
  slot h, wherever the table keeps it; older logs wrote him as slot 40).
Each demo starts after "attract_demos: map M (level index I) plays PS1 Europe's recording".
Frames are matched by `calls` (the game clock), demo by demo.

Output: per demo, the number of frames in each run, the frames compared, the first frame that
differs (with what differs: the clock line's fields or which character slot and field) and how many
frames differ. Exit code 0 when everything compared is identical, 1 otherwise.

Usage (project root):
    .venv\\Scripts\\python.exe -I tools\\port\\harness.py LOG_A LOG_B [--context 2]
LOG_A / LOG_B: a port log (port/game/ncport.log) or the copy run_game.py keeps
(reference/captures/win_iso/<NAME>.ncport.log).
"""
import argparse
import re
import sys

DEMO = re.compile(r"attract_demos: map (\d+) \(level index \d+\) plays")
TRACE = re.compile(r"demo trace: (calls (-?\d+) .*)$")
CHARS = re.compile(r"demo chars:(.*)$")
FIELDS = ("x", "y", "z", "health", "type", "phase")


def read(path):
    """[(map, {calls: (trace text, {slot: (x, y, z, health, type, phase)})})] in demo order."""
    demos = []
    last = None
    with open(path, encoding="latin-1") as f:
        for line in f:
            m = DEMO.search(line)
            if m:
                demos.append((int(m.group(1)), {}))
                last = None
                continue
            if not demos:
                continue
            m = TRACE.search(line)
            if m:
                last = int(m.group(2))
                demos[-1][1][last] = (m.group(1).strip(), {})
                continue
            m = CHARS.search(line)
            if m and last is not None and last in demos[-1][1]:
                chars = {}
                items = m.group(1).split()
                old = not any(item.startswith("h:") for item in items)
                for item in items:
                    slot, vals = item.split(":")
                    if old and slot == "40":     # logs before 2026-12-18: the hero was always slot 40
                        slot = "h"
                    chars[slot] = tuple(int(v) for v in vals.split(","))
                demos[-1][1][last] = (demos[-1][1][last][0], chars)
    return demos


def differences(a, b):
    """List of short texts naming what differs between two frames."""
    out = []
    if a[0] != b[0]:
        out.append(f"clock line: A '{a[0]}' / B '{b[0]}'")
    for slot in sorted(set(a[1]) | set(b[1]), key=lambda s: (s == "h", int(s) if s != "h" else 0)):
        ca, cb = a[1].get(slot), b[1].get(slot)
        if ca == cb:
            continue
        if ca is None or cb is None:
            out.append(f"slot {slot}: only in {'B' if ca is None else 'A'}")
            continue
        diff = [f"{n} {x}/{y}" for n, x, y in zip(FIELDS, ca, cb) if x != y]
        out.append(f"slot {slot}: " + ", ".join(diff))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log_a")
    ap.add_argument("log_b")
    ap.add_argument("--context", type=int, default=2, help="frames shown before the first difference")
    args = ap.parse_args()
    da, db = read(args.log_a), read(args.log_b)
    print(f"A: {len(da)} demos, B: {len(db)} demos")
    same = True
    for i, ((ma, fa), (mb, fb)) in enumerate(zip(da, db)):
        if ma != mb:
            print(f"demo {i + 1}: different maps (A {ma}, B {mb}); stopped")
            same = False
            break
        common = sorted(set(fa) & set(fb))
        bad = [c for c in common if fa[c] != fb[c]]
        print(f"demo {i + 1} (map {ma}): A {len(fa)} frames, B {len(fb)}, compared {len(common)}, "
              f"differ {len(bad)}")
        if bad:
            same = False
            first = bad[0]
            k = common.index(first)
            for c in common[max(0, k - args.context):k]:
                print(f"    same  calls {c}: {fa[c][0]}")
            print(f"    FIRST calls {first}:")
            for d in differences(fa[first], fb[first])[:12]:
                print(f"      {d}")
    if len(da) != len(db):
        print(f"the runs played a different number of demos: {len(da)} / {len(db)}")
        same = False
    print("IDENTICAL" if same else "DIFFERENT")
    sys.exit(0 if same else 1)


if __name__ == "__main__":
    main()
