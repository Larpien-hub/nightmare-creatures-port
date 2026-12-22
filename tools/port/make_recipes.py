#!/usr/bin/env python3
"""
make_recipes.py - turn the port's built extras into recipes the player installer can follow.

Why: some of the port's extras are level files built by our Python tools from the game's own files
(tools/port/manche_tube.py: the recreated Manche Tube level MAP22 and the creature-hero prototype
MAP23; tools/port/partner.py: the partner hero in every level) and PS1 Europe's attract demos
(tools/port/test_install.py demos). They cannot be shipped ready-made, since they are mostly the
game's own data, and players have no Python. So the installer rebuilds them from the player's own
files by RECIPE, the way ROM-hack patches work:

  a recipe for one output file = a list of
    COPY source, offset, length   bytes taken from one of the player's ORIGINAL files
    ADD  bytes                    bytes that are new (ours: changed links, numbers, new geometry)

A packed level file (.004 / .008 / .012, RS compression: docs/formats/rs-compression.md) is
described UNPACKED, from unpacked sources; the installer then packs it with its C copy of
tools/level/rs_pack.py, which gives the same bytes. Every source is checked by its SHA-256 before
use and every output after it is made, so a player either gets exactly the files built here or
the installer says that extra was skipped.

How the matching works: every 8-byte window of the sources is indexed (numpy, sorted keys); the
output is walked from the start: at each place the longest copy among up to 8 places with the same
8 bytes, or the continuation of the last copy (so a changed 4-byte link costs one ADD and the copy
goes on), is taken when it is 8 bytes or more; otherwise the byte is new.

The audit (printed, and in the summary file): new bytes per output and the longest run of new
bytes. Runs are expected where our tools made new content (Manche Tube's sector data, from the plan
in manche_tube.py) and short elsewhere (links, counts). A long unexplained run means a source is
missing from the candidates: the tool then says so.

Output: port/installer/extras.bin (git-ignored build product, made before `build.py installer`):
  "NCXR" u32 version, then LZMS-compressed (Windows' Compression API, cabinet.dll) body:
  sources: count, each {kind u8 (0 game folder, 1 PS1 Europe disc), unpacked u8, name, sha256}
  outputs: count, each {group u8 (0 levels, 1 demos), pack u8, name, size, sha256 of the file as
            written, op count, ops}; op: 0 COPY src off len / 1 ADD len bytes (varints)

Usage:
  python -I tools/port/make_recipes.py --built work/extras_build/game [--demos port/game/DEMO]
"""
import argparse
import ctypes
import hashlib
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "formats"))
sys.path.insert(0, os.path.join(ROOT, "tools", "port"))
from rs_unpack import rs_unpack  # noqa: E402

CD_DATA = os.path.join(ROOT, "work", "win_iso", "disc", "fs", "DATA")
EU_FS = os.path.join(ROOT, "work", "ps1_eur", "disc", "fs")
OUT = os.path.join(ROOT, "port", "installer", "extras.bin")
W = 8
PACKED = (".004", ".008", ".012")
SKIP_TOP = {"winmm.dll", "ncport.ini", "ddraw.dll", "d3dimm.dll", "dgvoodoo.conf", "ncport.log",
            "install.log", "ncport_files.txt", "records.ini"}


def sha(b):
    return hashlib.sha256(b).digest()


def level_files():
    """Every original level file: (rel name, map number)."""
    out = []
    for d in sorted(os.listdir(CD_DATA)):
        if d.upper().startswith("MAP") and os.path.isdir(os.path.join(CD_DATA, d)):
            for f in sorted(os.listdir(os.path.join(CD_DATA, d))):
                m = f.upper().split(".")[0]
                if m.startswith("MAP") and m[3:].isdigit():
                    out.append((f"{d}/{f}", int(m[3:])))
    return out


class Sources:
    def __init__(self):
        self.list = []          # (kind, unpacked, name, raw sha, data)
        self.by = {}

    def get(self, kind, name, unpacked):
        key = (kind, name.upper(), unpacked)
        if key not in self.by:
            base = CD_DATA if kind == 0 else EU_FS
            raw = open(os.path.join(base, *name.split("/")), "rb").read()
            data = rs_unpack(raw)[0] if unpacked else raw
            self.by[key] = len(self.list)
            self.list.append((kind, unpacked, name, sha(raw), data))
        return self.by[key]


class Index:
    """8-byte windows of a set of sources, sorted, for fast look-up."""

    def __init__(self, datas):
        keys, pos, src = [], [], []
        self.datas = [np.frombuffer(d, np.uint8) for d in datas]
        for i, a in enumerate(self.datas):
            if len(a) < W:
                continue
            n = len(a) - W + 1
            k = np.zeros(n, np.uint64)
            for j in range(W):
                k |= a[j:j + n].astype(np.uint64) << np.uint64(8 * j)
            keys.append(k)
            pos.append(np.arange(n, dtype=np.int64))
            src.append(np.full(n, i, np.int32))
        k = np.concatenate(keys)
        order = np.argsort(k, kind="stable")
        self.keys, self.pos, self.src = k[order], np.concatenate(pos)[order], np.concatenate(src)[order]

    def lookup(self, out):
        a = np.frombuffer(out, np.uint8)
        n = len(a) - W + 1
        if n <= 0:
            return np.full(len(a), -1, np.int64), None
        k = np.zeros(n, np.uint64)
        for j in range(W):
            k |= a[j:j + n].astype(np.uint64) << np.uint64(8 * j)
        idx = np.searchsorted(self.keys, k)
        idx[idx >= len(self.keys)] = len(self.keys) - 1
        hit = self.keys[idx] == k
        res = np.where(hit, idx, -1)
        return np.concatenate([res, np.full(W - 1, -1, np.int64)]), k


def match_len(sa, q, oa, p):
    """How many bytes of the output from p equal the source from q."""
    limit = min(len(sa) - q, len(oa) - p)
    n, step = 0, 64
    while n < limit:
        m = min(step, limit - n)
        neq = np.nonzero(sa[q + n:q + n + m] != oa[p + n:p + n + m])[0]
        if len(neq):
            return n + int(neq[0])
        n += m
        step = min(step * 4, 1 << 20)
    return n


def make_ops(out, idx_obj, src_ids):
    oa = np.frombuffer(out, np.uint8)
    cand, okeys = idx_obj.lookup(out)
    ops, lit = [], bytearray()
    p, last = 0, None
    new_bytes, longest, run = 0, 0, 0
    n = len(out)
    while p < n:
        best = None
        if last is not None:
            s, q = last
            sa = idx_obj.datas[s]
            if q < len(sa):
                L = match_len(sa, q, oa, p)
                if L >= W:
                    best = (L, s, q)
        i = cand[p]
        if i >= 0:
            key = idx_obj.keys[i]
            for k in range(8):
                j = i + k
                if j >= len(idx_obj.keys) or idx_obj.keys[j] != key:
                    break
                s, q = int(idx_obj.src[j]), int(idx_obj.pos[j])
                L = match_len(idx_obj.datas[s], q, oa, p)
                if best is None or L > best[0]:
                    best = (L, s, q)
        if best and best[0] >= W:
            if lit:
                ops.append((1, bytes(lit)))
                lit = bytearray()
            L, s, q = best
            ops.append((0, src_ids[s], q, L))
            p += L
            last = (s, q + L)
            run = 0
        else:
            lit.append(out[p])
            new_bytes += 1
            run += 1
            longest = max(longest, run)
            p += 1
            if last is not None:
                last = (last[0], last[1] + 1)
    if lit:
        ops.append((1, bytes(lit)))
    return ops, new_bytes, longest


def varint(v):
    b = bytearray()
    while True:
        x = v & 0x7F
        v >>= 7
        b.append(x | (0x80 if v else 0))
        if not v:
            return bytes(b)


def name_bytes(s):
    e = s.encode("ascii")
    return varint(len(e)) + e


def lzms(data):
    """Compress with Windows' Compression API (LZMS), which the installer undoes with Decompress."""
    cab = ctypes.WinDLL("cabinet")
    h = ctypes.c_void_p()
    if not cab.CreateCompressor(5, None, ctypes.byref(h)):          # COMPRESS_ALGORITHM_LZMS
        raise OSError("CreateCompressor failed")
    size = ctypes.c_size_t()
    cab.Compress(h, data, ctypes.c_size_t(len(data)), None, ctypes.c_size_t(0), ctypes.byref(size))
    buf = ctypes.create_string_buffer(size.value)
    if not cab.Compress(h, data, ctypes.c_size_t(len(data)), buf, size, ctypes.byref(size)):
        raise OSError("Compress failed")
    cab.CloseCompressor(h)
    return buf.raw[:size.value]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--built", required=True, help="a game folder with the extras built")
    ap.add_argument("--demos", help="a DEMO folder made by test_install.py demos (needs PS1 Europe)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()

    srcs = Sources()
    originals = {n.upper(): m for n, m in level_files()}
    jobs = []                                   # (group, rel name, built bytes, map number)
    for d in sorted(os.listdir(a.built)):
        full = os.path.join(a.built, d)
        if not (os.path.isdir(full) and d.upper().startswith("MAP")):
            continue
        for f in sorted(os.listdir(full)):
            if f.lower().endswith(".orig"):
                continue
            rel = f"{d}/{f}"
            data = open(os.path.join(full, f), "rb").read()
            orig = os.path.join(CD_DATA, d, f)
            if os.path.isfile(orig) and open(orig, "rb").read() == data:
                continue
            jobs.append((0, rel, data, int(f.upper().split(".")[0][3:])))
    if a.demos:
        for f in sorted(os.listdir(a.demos)):
            jobs.append((1, "DEMO/" + f, open(os.path.join(a.demos, f), "rb").read(), int(f[3:5])))

    by_map = {}
    for n, m in level_files():
        by_map.setdefault(m, []).append(n)

    outputs = []
    total_new = 0
    indexes = {}                                # one index per candidate set (a level's outputs share it)
    for group, rel, data, m in jobs:
        pack = group == 0 and rel.upper().endswith(PACKED)
        out = rs_unpack(data)[0] if pack else data
        if group == 0:
            # candidates: this map's files (MAP22/23 are built on MAP1), MAP0, MAP1, MAP4, MAP21
            base = {m if m < 22 else 1, 0, 1, 4, 21}
            names = [n for mm in sorted(base) for n in by_map.get(mm, [])]
            cands = [srcs.get(0, n, n.upper().endswith(PACKED)) for n in names]
        else:
            import test_install as T                      # the demo list: which Europe file and block
            lev = int(rel[8:10])
            eu = [d for d in T.DEMOS if d[0] == lev][0][1]
            pc = eu                                        # the same file name on the PC CD
            cands = [srcs.get(1, eu, False), srcs.get(0, pc, True)]
        key = tuple(cands)
        if key not in indexes:
            indexes.clear()
            indexes[key] = Index([srcs.list[c][4] for c in cands])
        idx = indexes[key]
        ops, new, longest = make_ops(out, idx, cands)
        total_new += new
        print(f"{rel:18} {len(out):9,} bytes{' (unpacked)' if pack else ''}: {len(ops):6,} ops, "
              f"{new:8,} new bytes, longest new run {longest:,}", flush=True)
        outputs.append((group, pack, rel, out, sha(data), ops))

    body = bytearray(varint(len(srcs.list)))
    for kind, unpacked, name, h, _ in srcs.list:
        body += bytes((kind, int(unpacked))) + name_bytes(name) + h
    body += varint(len(outputs))
    for group, pack, rel, out, h, ops in outputs:
        body += bytes((group, int(pack))) + name_bytes(rel) + varint(len(out)) + h + varint(len(ops))
        for op in ops:
            if op[0] == 0:
                body += b"\0" + varint(op[1]) + varint(op[2]) + varint(op[3])
            else:
                body += b"\1" + varint(len(op[1])) + op[1]
    packed = lzms(bytes(body))
    with open(a.out, "wb") as f:
        f.write(b"NCXR" + struct.pack("<II", 1, len(body)) + packed)
    print(f"{len(outputs)} outputs from {len(srcs.list)} sources; {total_new:,} new bytes in all; "
          f"recipes {len(body):,} bytes, {len(packed):,} compressed -> {a.out}")


if __name__ == "__main__":
    main()
