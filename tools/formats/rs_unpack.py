#!/usr/bin/env python3
"""
rs_unpack.py - unpack Kalisto's "RS" LZ compression (PC level files MAPn.004/.008/.012).

Re-implemented from DecodeRS() in NC.EXE (address 0x00420670, name from the developers'
debug symbols). Status: CONFIRMED - see docs/formats/rs-compression.md for the test.

Layout of a packed file:
  bytes 0-2   unpacked size, 24-bit little-endian
  byte  3     unused by DecodeRS
  then repeating blocks:
    4 bytes   control word, BIG-endian: top 30 bits = one flag per item (first item = top bit),
              lowest 2 bits = "mode" (0..3) for the copies in this block
    items     flag 0: one literal byte, copied to the output
              flag 1: a 2-byte BIG-endian code; copy (code >> (14 - mode)) + 3 bytes
                      from (code & (0x3FFF >> mode)) + 1 bytes back in the output
  Unpacking stops as soon as the output reaches the unpacked size.
The mode trades copy length against reach: mode 0 = up to 6 bytes from up to 16 KB back,
mode 3 = up to 34 bytes from up to 2 KB back.

Usage:
  python -I tools/formats/rs_unpack.py PACKED OUT
  python -I tools/formats/rs_unpack.py PACKED --compare RAW    (unpack and compare with a raw file)
"""
import argparse
import sys


def rs_unpack(src):
    size = src[0] | (src[1] << 8) | (src[2] << 16)
    out = bytearray(size)
    s, d = 4, 0
    while d < size:
        ctrl = int.from_bytes(src[s:s + 4], "big")
        mode = src[s + 3] & 3
        s += 4
        for _ in range(30):
            if ctrl & 0x80000000:
                code = (src[s] << 8) | src[s + 1]
                s += 2
                n = (code >> (14 - mode)) + 3
                back = (code & (0x3FFF >> mode)) + 1
                for _ in range(n):                    # byte by byte: copies may overlap themselves
                    out[d] = out[d - back]
                    d += 1
            else:
                out[d] = src[s]
                s += 1
                d += 1
            if d >= size:
                break
            ctrl = (ctrl << 1) & 0xFFFFFFFF
    return bytes(out[:size]), s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("packed")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--compare")
    a = ap.parse_args()
    src = open(a.packed, "rb").read()
    data, used = rs_unpack(src)
    print(f"unpacked {len(src):,} -> {len(data):,} bytes (read {used:,} of {len(src):,} packed bytes)")
    if a.out:
        open(a.out, "wb").write(data)
    if a.compare:
        ref = open(a.compare, "rb").read()
        same = sum(1 for x, y in zip(data, ref) if x == y)
        print(f"compared with {a.compare}: sizes {len(data):,} / {len(ref):,}; "
              f"identical bytes {same:,} ({100 * same / max(len(ref), 1):.2f}%)"
              + ("  -> IDENTICAL" if data == ref else ""))
        sys.exit(0 if data == ref else 1)


if __name__ == "__main__":
    main()
