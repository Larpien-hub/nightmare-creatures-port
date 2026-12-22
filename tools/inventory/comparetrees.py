#!/usr/bin/env python3
"""
comparetrees.py - compare several versions of the same game file by file, by content.

Input: hash manifests written by hashtree.py (one per version).  For every
relative path it shows which versions have identical content.  Versions are
given letters per file: A = same content as the first version that has the
file, B = a second variant, ... and '-' = file absent.

Example
  python -I tools/inventory/comparetrees.py \
      usa=docs/hashes/work_ps1_usa_disc.tsv:fs/ \
      eur=docs/hashes/work_ps1_eur_disc.tsv:fs/  ...

  NAME=MANIFEST[:PREFIX]   only paths under PREFIX are used (PREFIX is removed)
  --all                    also list files that are identical in every version
  --tsv OUT                write the full table to a TSV file
"""
import argparse
import collections
import string


def load(spec):
    name, rest = spec.split("=", 1)
    if ":" in rest[2:]:                     # allow 'C:\...' style drive letters
        cut = rest.rindex(":")
        path, prefix = rest[:cut], rest[cut + 1:]
    else:
        path, prefix = rest, ""
    files = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            size, _crc, _md5, _sha1, sha256, rel = line.rstrip("\r\n").split("\t", 5)
            if rel.startswith(prefix):
                files[rel[len(prefix):].upper()] = (int(size), sha256)
    return name, files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("versions", nargs="+")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--tsv")
    a = ap.parse_args()
    vers = [load(s) for s in a.versions]
    names = [n for n, _ in vers]
    paths = sorted(set().union(*[set(f) for _, f in vers]))

    rows = []
    for p in paths:
        seen, letters = {}, []
        for _, files in vers:
            if p not in files:
                letters.append("-")
                continue
            h = files[p][1]
            if h not in seen:
                seen[h] = string.ascii_uppercase[len(seen)]
            letters.append(seen[h])
        rows.append((p, letters, [files.get(p, (None,))[0] for _, files in vers]))

    # pairwise summary
    print("pairwise: identical / different / only in first / only in second")
    for i in range(len(vers)):
        for j in range(i + 1, len(vers)):
            fi, fj = vers[i][1], vers[j][1]
            same = sum(1 for p in fi if p in fj and fi[p][1] == fj[p][1])
            diff = sum(1 for p in fi if p in fj and fi[p][1] != fj[p][1])
            print(f"  {names[i]:>6} vs {names[j]:<6} {same:5d} / {diff:4d} / {len(set(fi) - set(fj)):4d} / {len(set(fj) - set(fi)):4d}")

    # per top-level folder
    print("\nper folder: files identical in every version / differing somewhere / not in every version")
    folders = collections.OrderedDict()
    for p, letters, _ in rows:
        top = p.split("/")[0] if "/" in p else "(root)"
        c = folders.setdefault(top, [0, 0, 0])
        if "-" in letters:
            c[2] += 1
        elif len(set(letters)) == 1:
            c[0] += 1
        else:
            c[1] += 1
    for top, (s, d, m) in folders.items():
        print(f"  {top:<10} {s:5d} / {d:5d} / {m:5d}")

    print("\n" + "  ".join(f"{n:>4}" for n in names) + "   path   (sizes)")
    for p, letters, sizes in rows:
        if a.all or len(set(letters)) > 1:
            print("  ".join(f"{x:>4}" for x in letters) + f"   {p}   ({', '.join('-' if s is None else str(s) for s in sizes)})")

    if a.tsv:
        with open(a.tsv, "w", encoding="utf-8", newline="\n") as f:
            f.write("path\t" + "\t".join(names) + "\t" + "\t".join(f"size_{n}" for n in names) + "\n")
            for p, letters, sizes in rows:
                f.write(p + "\t" + "\t".join(letters) + "\t" + "\t".join("" if s is None else str(s) for s in sizes) + "\n")


if __name__ == "__main__":
    main()
