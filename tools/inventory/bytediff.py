#!/usr/bin/env python3
"""
bytediff.py - how different are two versions of the same files, really?

comparetrees.py says only "identical" or "different".  This tool measures the
difference: for every file present in both folders it counts differing bytes
and differing regions ("runs"), so a 4-byte header change can be told apart
from a completely different file.

Raw CD sectors (files stored as RAW2352 by cdimage.py, e.g. PS1 STR videos)
contain their own disc address in every sector header, so the same video at a
different place on another disc never matches byte for byte.  With --listing
the tool reads cdimage.py's listing.tsv and compares only the sector payload
(subheader + data, bytes 16..2347) of such files.

Usage
  python -I tools/inventory/bytediff.py A_FOLDER B_FOLDER [--listing A_listing.tsv]
         [--per-file] [--glob '*.001']
"""
import argparse
import collections
import fnmatch
import os

import numpy as np


def raw_payload(b):
    a = np.frombuffer(b[: len(b) // 2352 * 2352], dtype=np.uint8).reshape(-1, 2352)
    return a[:, 16:2348].tobytes()


def compare(a, b):
    x = np.frombuffer(a, dtype=np.uint8)
    y = np.frombuffer(b, dtype=np.uint8)
    n = min(len(x), len(y))
    d = np.nonzero(x[:n] != y[:n])[0]
    runs = int(np.count_nonzero(np.diff(d) > 16)) + 1 if len(d) else 0     # gaps > 16 bytes start a new run
    return len(d), runs, (int(d[0]) if len(d) else None), n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--listing", help="cdimage listing.tsv: compare RAW2352 files by payload only")
    ap.add_argument("--per-file", action="store_true")
    ap.add_argument("--glob", default="*")
    args = ap.parse_args()

    raw = set()
    if args.listing:
        for line in open(args.listing, encoding="utf-8"):
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) == 7 and parts[5].startswith("RAW2352"):
                raw.add(parts[6].upper())

    def files(root):
        out = {}
        for dp, _, fs in os.walk(root):
            for f in fs:
                rel = os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/")
                if fnmatch.fnmatch(rel.upper(), args.glob.upper()):
                    out[rel.upper()] = os.path.join(dp, f)
        return out

    fa, fb = files(args.a), files(args.b)
    groups = collections.OrderedDict()
    print(f"{'file':<28} {'size A':>10} {'size B':>10} {'diff bytes':>11} {'%':>7} {'runs':>6} {'first diff':>11}")
    for rel in sorted(set(fa) & set(fb)):
        A, B = open(fa[rel], "rb").read(), open(fb[rel], "rb").read()
        note = ""
        if rel in raw:
            A, B, note = raw_payload(A), raw_payload(B), " (payload only)"
        nd, runs, first, n = compare(A, B)
        if len(A) != len(B):
            nd += abs(len(A) - len(B))
        pct = 100.0 * nd / max(len(A), len(B), 1)
        ext = os.path.splitext(rel)[1] or "(none)"
        g = groups.setdefault(ext, [0, 0, 0, 0])      # files, identical, same size, total diff %
        g[0] += 1
        g[1] += nd == 0
        g[2] += len(A) == len(B)
        g[3] += pct
        if args.per_file:
            print(f"{rel:<28} {len(A):>10} {len(B):>10} {nd:>11} {pct:>6.2f}% {runs:>6} {first if first is not None else '-':>11}{note}")
    print("\nby extension: files / identical / same size / average % of bytes that differ")
    for ext, (n, same, ss, tot) in groups.items():
        print(f"  {ext:<8} {n:4d} / {same:4d} / {ss:4d} / {tot / n:6.2f}%")
    only_a, only_b = sorted(set(fa) - set(fb)), sorted(set(fb) - set(fa))
    if only_a:
        print("only in A:", ", ".join(only_a))
    if only_b:
        print("only in B:", ", ".join(only_b))


if __name__ == "__main__":
    main()
