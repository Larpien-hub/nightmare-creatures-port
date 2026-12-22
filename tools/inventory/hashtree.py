#!/usr/bin/env python3
"""
hashtree.py - hash every file under a folder (CRC32, MD5, SHA-1, SHA-256).

Why four hashes?  Redump (disc images) and No-Intro (cartridge ROMs) publish
CRC32/MD5/SHA-1, and SHA-256 is our own strong fingerprint.  Every file is
read once and fed to all four hashers at the same time.

Usage
  python -I tools/inventory/hashtree.py ROOT OUT.tsv            # write manifest
  python -I tools/inventory/hashtree.py ROOT OUT.tsv --verify   # re-check ROOT

The manifest is a tab-separated text file:
  size  crc32  md5  sha1  sha256  relative/path   (paths always use '/')
A second file OUT.sha256 is written in `sha256sum` format so the check can
also be done with standard tools:  (cd ROOT && sha256sum -c OUT.sha256)
"""
import argparse
import hashlib
import os
import sys
import zlib

CHUNK = 1 << 20


def hash_file(path):
    crc = 0
    md5, sha1, sha256 = hashlib.md5(), hashlib.sha1(), hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        while True:
            block = f.read(CHUNK)
            if not block:
                break
            size += len(block)
            crc = zlib.crc32(block, crc)
            md5.update(block)
            sha1.update(block)
            sha256.update(block)
    return size, f"{crc & 0xFFFFFFFF:08x}", md5.hexdigest(), sha1.hexdigest(), sha256.hexdigest()


def walk(root, exclude):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if any(rel == e or rel.startswith(e.rstrip("/") + "/") for e in exclude):
                continue
            yield rel, full


def read_manifest(path):
    rows = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            size, crc, md5, sha1, sha256, rel = line.rstrip("\r\n").split("\t", 5)
            rows[rel] = (int(size), crc, md5, sha1, sha256)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root")
    ap.add_argument("manifest")
    ap.add_argument("--verify", action="store_true", help="compare ROOT against an existing manifest")
    ap.add_argument("--exclude", action="append", default=[], help="relative path to skip (repeatable)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    if a.verify:
        expected = read_manifest(a.manifest)
        seen, bad = set(), 0
        for rel, full in walk(root, a.exclude):
            seen.add(rel)
            got = hash_file(full)
            exp = expected.get(rel)
            if exp is None:
                print(f"EXTRA     {rel}")
                bad += 1
            elif tuple(got) != exp:
                print(f"CHANGED   {rel}")
                bad += 1
        for rel in sorted(set(expected) - seen):
            print(f"MISSING   {rel}")
            bad += 1
        print(f"verified {len(seen)} files, {bad} problem(s)")
        sys.exit(1 if bad else 0)

    os.makedirs(os.path.dirname(os.path.abspath(a.manifest)) or ".", exist_ok=True)
    total_files = total_bytes = 0
    base = os.path.splitext(a.manifest)[0]
    with open(a.manifest, "w", encoding="utf-8", newline="\n") as out, \
         open(base + ".sha256", "w", encoding="utf-8", newline="\n") as s256:
        out.write(f"# hashtree manifest of: {os.path.basename(root)}\n")
        out.write("# size\tcrc32\tmd5\tsha1\tsha256\tpath\n")
        for rel, full in walk(root, a.exclude):
            size, crc, md5, sha1, sha256 = hash_file(full)
            out.write(f"{size}\t{crc}\t{md5}\t{sha1}\t{sha256}\t{rel}\n")
            s256.write(f"{sha256} *{rel}\n")
            total_files += 1
            total_bytes += size
            if not a.quiet:
                print(f"{crc}  {size:>12}  {rel}")
    print(f"hashed {total_files} files, {total_bytes:,} bytes -> {a.manifest}")


if __name__ == "__main__":
    main()
