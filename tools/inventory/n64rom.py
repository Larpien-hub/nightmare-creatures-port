#!/usr/bin/env python3
"""
n64rom.py - identify a Nintendo 64 ROM and check that it is intact.

An N64 cartridge ROM starts with a 64-byte header:
  0x00  byte-order marker (80 37 12 40 = big-endian .z64, the native order)
  0x08  entry point (where the CPU starts running the game)
  0x10  CRC1, CRC2  - checksums over the first 1 MB of game data
  0x20  internal name (20 ASCII characters)
  0x3B  game code: 'N' + 2-letter game ID + region letter
  0x3F  version (0 = first release, 1 = Rev A ...)
The boot code at 0x40-0xFFF is checked by a lockout chip (CIC) in the
cartridge; each CIC model uses a different checksum seed.  We recompute
CRC1/CRC2 with every known CIC variant: a match proves the first megabyte of
the ROM is unmodified and tells us which CIC the cartridge used.

Usage:  python -I tools/inventory/n64rom.py ROM.z64
"""
import json
import struct
import sys
import zlib

M = 0xFFFFFFFF
REGIONS = {"E": "North America (NTSC)", "P": "Europe (PAL)", "J": "Japan (NTSC)", "D": "Germany (PAL)",
           "F": "France (PAL)", "I": "Italy (PAL)", "S": "Spain (PAL)", "U": "Australia (PAL)",
           "X": "Europe (PAL)", "Y": "Europe (PAL)", "A": "Asia/all regions"}
SEEDS = {"6101": 0xF8CA4DDC, "6102": 0xF8CA4DDC, "6103": 0xA3886759, "6105": 0xDF26F436, "6106": 0x1FEA617A}


def to_z64(rom):
    m = rom[:4]
    if m == b"\x80\x37\x12\x40":
        return rom, "z64 (big-endian, native)"
    if m == b"\x37\x80\x40\x12":          # .v64: 16-bit byte-swapped
        b = bytearray(rom)
        b[0::2], b[1::2] = rom[1::2], rom[0::2]
        return bytes(b), "v64 (byte-swapped)"
    if m == b"\x40\x12\x37\x80":          # .n64: 32-bit little-endian
        b = bytearray(len(rom))
        for i in range(0, len(rom), 4):
            b[i:i + 4] = rom[i:i + 4][::-1]
        return bytes(b), "n64 (little-endian)"
    raise SystemExit("not an N64 ROM (unknown byte-order marker)")


def rol(v, n):
    n &= 31
    return ((v << n) | (v >> (32 - n))) & M if n else v


def crc(rom, cic):
    t1 = t2 = t3 = t4 = t5 = t6 = SEEDS[cic]
    words = struct.unpack_from(">262144I", rom, 0x1000)
    for i, d in enumerate(words):
        if (t6 + d) & M < t6:
            t4 = (t4 + 1) & M
        t6 = (t6 + d) & M
        t3 ^= d
        r = rol(d, d & 0x1F)
        t5 = (t5 + r) & M
        t2 = (t2 ^ r) if t2 > d else (t2 ^ t6 ^ d)
        if cic == "6105":
            t1 = (t1 + (struct.unpack_from(">I", rom, 0x750 + ((0x1000 + i * 4) & 0xFF))[0] ^ d)) & M
        else:
            t1 = (t1 + (t5 ^ d)) & M
    if cic == "6103":
        return ((t6 ^ t4) + t3) & M, ((t5 ^ t2) + t1) & M
    if cic == "6106":
        return ((t6 * t4) + t3) & M, ((t5 * t2) + t1) & M
    return t6 ^ t4 ^ t3, t5 ^ t2 ^ t1


def main():
    rom, order = to_z64(open(sys.argv[1], "rb").read())
    h = rom[:0x40]
    crc1, crc2 = struct.unpack_from(">II", h, 0x10)
    code = h[0x3B:0x3F].decode("latin-1")
    info = {
        "byte_order": order,
        "size_bytes": len(rom),
        "size_mbit": len(rom) * 8 // (1 << 20),
        "clock_rate": f"0x{struct.unpack_from('>I', h, 4)[0]:08X}",
        "entry_point": f"0x{struct.unpack_from('>I', h, 8)[0]:08X}",
        "release_field": f"0x{struct.unpack_from('>I', h, 12)[0]:08X}",
        "header_crc1": f"0x{crc1:08X}",
        "header_crc2": f"0x{crc2:08X}",
        "internal_name": h[0x20:0x34].decode("latin-1").rstrip(" \x00"),
        "media": {"N": "cartridge", "D": "64DD disk", "C": "cartridge+64DD", "E": "64DD expansion", "Z": "Aleck64"}.get(code[0], code[0]),
        "game_code": code,
        "region": REGIONS.get(code[3], f"unknown ({code[3]})"),
        "version": h[0x3F],
        "bootcode_crc32": f"0x{zlib.crc32(rom[0x40:0x1000]) & M:08X}",
    }
    matches = [cic for cic in SEEDS if crc(rom, cic) == (crc1, crc2)]
    info["cic_checksum_match"] = matches or "NONE - header checksum does not match (modified or bad dump?)"
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
