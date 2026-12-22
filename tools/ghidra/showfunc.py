#!/usr/bin/env python3
"""
showfunc.py - print decompiled functions from a Ghidra export (decompiled.c) by name.

Usage:
  python -I tools/ghidra/showfunc.py EXPORT_DIR NAME [NAME ...]
  python -I tools/ghidra/showfunc.py work/ghidra/nc_pc/export crunch_all_file load_level
A NAME may also be a hex address (0x00421660) or a regular expression with --regex.
"""
import argparse
import os
import re


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("export")
    ap.add_argument("names", nargs="+")
    ap.add_argument("--regex", action="store_true")
    a = ap.parse_args()
    text = open(os.path.join(a.export, "decompiled.c"), encoding="utf-8", errors="replace").read()
    blocks = re.split(r"(?m)^// ==== ", text)[1:]
    index = {}
    for b in blocks:
        head = b.split("\n", 1)[0]                      # "<name> @ <address>"
        name, _, addr = head.partition(" @ ")
        index.setdefault(name, []).append((addr, b))
    for want in a.names:
        hits = []
        for name, items in index.items():
            for addr, b in items:
                if (a.regex and re.search(want, name)) or name == want or addr.lstrip("0") == want.lower().replace("0x", "").lstrip("0"):
                    hits.append(b)
        if not hits:
            print(f"// {want}: not found")
        for b in hits:
            print("// ==== " + b.rstrip() + "\n")


if __name__ == "__main__":
    main()
