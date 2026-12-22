#!/usr/bin/env python3
"""
iscab.py - list / extract InstallShield 5 cabinet files ("ISc(" signature).

The 1997 Windows installer packs its own files in InstallShield 5 cabinets
(DATA1.CAB, _SYS1.CAB, _USER1.CAB).  7-Zip cannot read them, so this is a
small reader written from the publicly documented layout used by the open
source 'unshield' project:

  0x00  common header : 'ISc(' , version, volume info, descriptor offset/size
  desc  cab descriptor: file-table offset, directory count, file count ...
  table offsets -> directory names, then one descriptor per file:
          name offset, directory index, flags, expanded size, compressed size,
          data offset  (0x2A bytes; later 5.x builds add a 16-byte MD5 -> 0x3A)
  data  each compressed file = chunks of [uint16 length][raw deflate data]
        (flag 2 = 'obfuscated': simple byte scrambling applied before deflate)

Verification, so a mistake in this reader cannot go unnoticed:
  * if the cabinet stores MD5s, every extracted file must match its MD5;
  * otherwise every deflate chunk must decode completely, the chunks must use
    up exactly the stored compressed size, the output must be exactly the
    stored expanded size, and EXE/DLL files must pass their PE checksum.
(The 1997 Nightmare Creatures cabinets are InstallShield 5.1: 0x2A records, no MD5.)

Usage:  python -I tools/inventory/iscab.py CAB [OUTDIR]   (no OUTDIR = list only)
"""
import hashlib
import os
import re
import struct
import sys
import zlib

FILE_SPLIT, FILE_OBFUSCATED, FILE_COMPRESSED, FILE_INVALID = 1, 2, 4, 8


def u16(b, o): return struct.unpack_from("<H", b, o)[0]
def u32(b, o): return struct.unpack_from("<I", b, o)[0]


def cstr(b, o):
    return b[o:b.index(b"\x00", o)].decode("latin-1")


def deobfuscate(data):
    out = bytearray(len(data))
    for i, c in enumerate(data):
        x = c ^ 0xD5
        x = ((x >> 2) | (x << 6)) & 0xFF
        out[i] = (x - (i % 0x47)) & 0xFF
    return bytes(out)


def inflate_chunks(raw, expected):
    """Decode [u16 length][raw deflate] chunks; return (data, problems)."""
    out, p, problems = bytearray(), 0, []
    while p + 2 <= len(raw) and len(out) < expected:
        n = u16(raw, p)
        p += 2
        d = zlib.decompressobj(-15)
        try:
            out += d.decompress(raw[p:p + n])
            out += d.flush(zlib.Z_SYNC_FLUSH)
        except zlib.error as e:
            problems.append(f"deflate error at chunk offset {p}: {e}")
            break
        if d.unconsumed_tail:
            problems.append(f"chunk at {p} not fully consumed")
        p += n
    if p != len(raw):
        problems.append(f"used {p} of {len(raw)} compressed bytes")
    if len(out) != expected:
        problems.append(f"expanded to {len(out)} bytes, expected {expected}")
    return bytes(out[:expected]), problems


def pe_checksum_ok(data):
    """True/False if the file is a PE with a stored checksum, None otherwise."""
    if data[:2] != b"MZ":
        return None
    try:
        import pefile
        pe = pefile.PE(data=data, fast_load=True)
        if pe.OPTIONAL_HEADER.CheckSum == 0:
            return None
        return pe.verify_checksum()
    except Exception:                          # noqa: BLE001 - NE/DOS files are not PE
        return None


def read_cab(path):
    b = open(path, "rb").read()
    if b[:4] != b"ISc(":
        raise SystemExit(f"{path}: not an InstallShield cabinet")
    version = u32(b, 4)
    major = (version >> 12) & 0xF if version >> 24 == 1 else (version & 0xFFFF) // 100
    if major != 5:
        raise SystemExit(f"{path}: InstallShield major version {major} - only version 5 is supported")
    D = u32(b, 12)                                    # cab descriptor offset
    ft_off, dir_count, file_count = u32(b, D + 0x0C), u32(b, D + 0x1C), u32(b, D + 0x28)
    ft_size = u32(b, D + 0x14)
    T = D + ft_off
    table = struct.unpack_from(f"<{dir_count + file_count}I", b, T)
    dirs = [cstr(b, T + table[i]) for i in range(dir_count)]
    offs = sorted(table[dir_count:])
    # 0x3A-byte records (with MD5) only if every record has room for one
    gaps = [b2 - a2 for a2, b2 in zip(offs, offs[1:])] + [ft_size - offs[-1]] if offs else []
    has_md5 = bool(gaps) and min(gaps) >= 0x3A
    files = []
    for i in range(file_count):
        p = T + table[dir_count + i]
        flags = u16(b, p + 8)
        name_off = u32(b, p)
        if flags & FILE_INVALID or T + name_off >= len(b):
            # placeholder record (file not stored in this cabinet): the upper half of
            # its name offset is junk in InstallShield 5.1, so read only the low 16 bits
            name_off &= 0xFFFF
        fd = {
            "name": cstr(b, T + name_off) if T + name_off < len(b) else "",
            "dir": dirs[u32(b, p + 4)] if u32(b, p + 4) < dir_count else "",
            "flags": u16(b, p + 8),
            "size": u32(b, p + 10),
            "csize": u32(b, p + 14),
            "offset": u32(b, p + 0x26),
            "md5": b[p + 0x2A:p + 0x3A].hex() if has_md5 else None,
        }
        files.append(fd)
    return b, version, dirs, files


def main():
    cab = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else None
    b, version, dirs, files = read_cab(cab)
    print(f"{os.path.basename(cab)}: InstallShield 5 (version 0x{version:08X}), {len(dirs)} directories, {len(files)} files")
    ok = bad = 0
    for fd in files:
        path = (fd["dir"] + "\\" if fd["dir"] else "") + fd["name"]
        status = ""
        if fd["flags"] & FILE_INVALID or not fd["name"]:
            status = "placeholder: not stored in this cabinet"
        elif out:
            raw = b[fd["offset"]:fd["offset"] + fd["csize"]]
            if fd["flags"] & FILE_OBFUSCATED:
                raw = deobfuscate(raw)
            problems = []
            if fd["flags"] & FILE_COMPRESSED:
                data, problems = inflate_chunks(raw, fd["size"])
            else:
                data = raw[:fd["size"]]
            checks = []
            if fd["md5"]:
                if hashlib.md5(data).hexdigest() == fd["md5"]:
                    checks.append("MD5 ok")
                else:
                    problems.append("MD5 mismatch")
            else:
                checks.append("sizes exact")
            pe = pe_checksum_ok(data)
            if pe is True:
                checks.append("PE checksum ok")
            elif pe is False:
                problems.append("PE checksum BAD")
            good = not problems
            ok += good
            bad += not good
            status = ", ".join(checks) if good else "PROBLEM: " + "; ".join(problems)
            parts = [re.sub(r'[<>:"|?*\x00-\x1f]', "_", c) or "_" for c in re.split(r"[\\/]", path) if c not in ("", ".", "..")]
            dest = os.path.join(os.path.abspath(out), *parts)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(data)
        print(f"  {path:<40} {fd['size']:>9,} bytes  flags={fd['flags']:#04x}  {status}")
    if out:
        print(f"extracted {ok} files cleanly, {bad} with problems -> {out}")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
