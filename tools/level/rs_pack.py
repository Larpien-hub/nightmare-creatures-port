#!/usr/bin/env python3
"""
rs_pack.py - pack data in Kalisto's "RS" LZ format (the PC level files MAPn.004/.008/.012).

The counterpart of tools/formats/rs_unpack.py (the format: docs/formats/rs-compression.md).
We need it to write NEW level data (Phase 5 task 4, the recreated Manche Tube level) that the
unchanged NC.EXE can load.

Why it must really compress, not just store: load_ffcd_fileHD allocates the unpacked size plus
0x800 bytes, reads the packed file into the END of that buffer and DecodeRS unpacks it to the
START of the same buffer (CONFIRMED in the code: docs/formats/level-data.md). A packed file larger
than the unpacked size + 0x800 would start before the buffer, and even a smaller one is only safe
if the writing never catches up with the reading. pack() therefore checks that "in-place margin"
item by item and raises an error if it is ever violated.

The packer: greedy, block by block. A block is one 32-bit control word (big-endian; top 30 bits =
one flag per item, low 2 bits = mode) and up to 30 items: a literal byte (flag 0) or a copy
(flag 1: a big-endian u16 code, length (code >> (14 - mode)) + 3, distance (code & (0x3FFF >> mode))
+ 1). The mode trades length for reach (mode 0: 3-6 bytes from up to 16 KB back ... mode 3: 3-34
bytes from up to 2 KB back). For every block all four modes are tried and the one that covers the
most input per output byte is kept.

Usage:
  python -I tools/level/rs_pack.py RAW OUT            pack a file
  python -I tools/level/rs_pack.py --selftest PACKED  unpack an original level file, pack it again,
                                                      unpack ours and compare (and report the size)
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "formats"))
from rs_unpack import rs_unpack  # noqa: E402

MAX_LEN = [6, 10, 18, 34]
MAX_DIST = [16384, 8192, 4096, 2048]
CHAIN = 24          # candidates looked at per position


def _matches(d):
    """For every position, the best copy length for each mode (capped by the mode's reach and
    length), with its distance: best[p] = [(len, dist)] * 4, or None when no 3-byte match."""
    n = len(d)
    heads = {}
    best = [None] * n
    for p in range(n - 2):
        key = d[p:p + 3]
        chain = heads.get(key)
        if chain:
            res = [(0, 0)] * 4
            limit = min(34, n - p)
            for c in reversed(chain[-CHAIN:]):
                dist = p - c
                if dist > 16384:
                    break
                ln = 3
                while ln < limit and d[c + ln] == d[p + ln]:
                    ln += 1
                for m in range(4):
                    if dist <= MAX_DIST[m]:
                        l2 = min(ln, MAX_LEN[m])
                        if l2 > res[m][0]:
                            res[m] = (l2, dist)
                if ln == limit:
                    break
            best[p] = res
            chain.append(p)
            if len(chain) > 4 * CHAIN:
                del chain[:2 * CHAIN]
        else:
            heads[key] = [p]
    return best


def _encode_block(d, best, p, mode):
    """Encode up to 30 items from position p with a mode: (bytes, new position)."""
    flags = 0
    body = bytearray()
    n = len(d)
    items = 0
    while items < 30 and p < n:
        m = best[p]
        if m and m[mode][0] >= 3:
            ln, dist = m[mode]
            code = ((ln - 3) << (14 - mode)) | (dist - 1)
            body += bytes((code >> 8, code & 255))
            flags |= 1 << (31 - items)
            p += ln
        else:
            body.append(d[p])
            p += 1
        items += 1
    ctrl = flags | mode
    return ctrl.to_bytes(4, "big") + bytes(body), p


def pack(data):
    """Pack bytes; returns the packed file (24-bit size, a zero byte, the blocks).
    Raises ValueError if the result could not be unpacked in place by the game."""
    data = bytes(data)
    if len(data) >= 1 << 24:
        raise ValueError("too large for the 24-bit size field")
    best = _matches(data)
    out = bytearray(len(data).to_bytes(3, "little") + b"\0")
    p = 0
    marks = []                          # (input end after this block, output end after this block)
    while p < len(data):
        choice = None
        for mode in range(4):
            blk, q = _encode_block(data, best, p, mode)
            score = (q - p) / len(blk)
            if choice is None or score > choice[0]:
                choice = (score, blk, q)
        out += choice[1]
        p = choice[2]
        marks.append((len(out), p))
    # in-place check: the packed file sits at buffer[U + 0x800 - P:], the output grows from 0.
    # Before block k is read completely, the writing may reach the output end of block k;
    # it must stay below the start of the unread input, i.e. the end of block k - 1 in the buffer.
    U, P = len(data), len(out)
    start = U + 0x800 - P
    prev_in = 4
    for in_end, out_end in marks:
        if out_end > start + prev_in:
            raise ValueError(f"not safe to unpack in place (output {out_end} passes input {start + prev_in})")
        prev_in = in_end
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        raw = rs_unpack(open(a.src, "rb").read())[0]
        packed = pack(raw)
        back = rs_unpack(packed)[0]
        print(f"unpacked {len(raw)} bytes; original packed file {os.path.getsize(a.src)}, ours {len(packed)}; "
              f"round trip {'OK' if back == raw else 'FAILED'}")
        return 0 if back == raw else 1
    raw = open(a.src, "rb").read()
    open(a.out, "wb").write(pack(raw))
    return 0


if __name__ == "__main__":
    sys.exit(main())
