#!/usr/bin/env python3
"""
coffsyms.py - list the COFF debug symbols left inside a Windows executable.

Some 1990s programs were shipped with the linker's symbol table still attached:
the developers' own names for functions and global variables. A PE file says
where that table is (FILE_HEADER.PointerToSymbolTable / NumberOfSymbols).

Each record is 18 bytes:
  name[8]          short name, or 4 zero bytes + offset into the string table
  value      u32   offset inside its section
  section    i16   1-based section number (0 = undefined, -1 = absolute, -2 = debug)
  type       u16   0x20 = function
  class      u8    2 = external, 3 = static, 6 = label, 103 = file name ...
  aux_count  u8    number of 18-byte auxiliary records that follow
The string table (u32 total size, then NUL-terminated names) follows the records.
A ".file" record (class 103) keeps the source-file name in its auxiliary records, and
the symbols after it (up to the next ".file") were defined in that source file, so
every symbol also gets a "file" column.

The COFF standard says "value" is an offset inside the section, but some linkers stored
the full relative address (section start already included). NC.EXE is such a file: the
first version of this tool added the section start twice and every name landed 0x1000
bytes too far (caught by checking names against the strings each function uses).
The tool now tests both readings and uses the one where the values fall inside their
sections; it prints which one it chose.

Usage:  python -I tools/inventory/coffsyms.py PROGRAM.EXE [OUT.tsv]
Output: address, section, class, type, name, file
"""
import struct
import sys

import pefile

CLASSES = {2: "external", 3: "static", 6: "label", 101: "function", 103: "file", 104: "section"}


def main():
    path = sys.argv[1]
    pe = pefile.PE(path, fast_load=True)
    raw = open(path, "rb").read()
    ptr, count = pe.FILE_HEADER.PointerToSymbolTable, pe.FILE_HEADER.NumberOfSymbols
    if not ptr or not count:
        print("no COFF symbol table")
        return
    strtab = ptr + 18 * count
    sections = pe.sections

    # Which reading of "value" does this file use? Count symbols whose value falls inside
    # their own section when read as a full relative address (RVA).
    inside = total = 0
    j = 0
    while j < count:
        _, v, sec, _, _, ax = struct.unpack_from("<8sIhHBB", raw, ptr + 18 * j)
        if 1 <= sec <= len(sections):
            s = sections[sec - 1]
            total += 1
            inside += s.VirtualAddress <= v < s.VirtualAddress + max(s.Misc_VirtualSize, s.SizeOfRawData)
        j += 1 + ax
    value_is_rva = total > 0 and inside / total > 0.9
    print(f"symbol values read as {'relative addresses (RVA)' if value_is_rva else 'section offsets'}: "
          f"{inside} of {total} values fall inside their section as RVAs", file=sys.stderr)

    rows, i, current_file = [], 0, ""
    while i < count:
        o = ptr + 18 * i
        name8, value, sec, typ, cls, aux = struct.unpack_from("<8sIhHBB", raw, o)
        if name8[:4] == b"\0\0\0\0":
            off = struct.unpack_from("<I", name8, 4)[0]
            end = raw.index(b"\0", strtab + off)
            name = raw[strtab + off:end].decode("latin-1")
        else:
            name = name8.split(b"\0")[0].decode("latin-1")
        if cls == 103 and aux:                                   # .file: the name is in the aux records
            name = raw[o + 18:o + 18 + 18 * aux].split(b"\0")[0].decode("latin-1")
            current_file = name
        if 1 <= sec <= len(sections):
            s = sections[sec - 1]
            addr = pe.OPTIONAL_HEADER.ImageBase + value + (0 if value_is_rva else s.VirtualAddress)
            secname = s.Name.rstrip(b"\0").decode("latin-1") or f"#{sec}"
        else:
            addr, secname = None, {0: "undef", -1: "abs", -2: "debug"}.get(sec, str(sec))
        rows.append((addr, secname, CLASSES.get(cls, str(cls)), "func" if (typ & 0xF0) == 0x20 else "", name,
                     current_file))
        i += 1 + aux
    rows.sort(key=lambda r: (r[0] is None, r[0] or 0))
    out = open(sys.argv[2], "w", encoding="utf-8", newline="\n") if len(sys.argv) > 2 else sys.stdout
    out.write("address\tsection\tclass\ttype\tname\tfile\n")
    for addr, sec, cls, typ, name, src in rows:
        out.write(f"{'' if addr is None else '0x%08X' % addr}\t{sec}\t{cls}\t{typ}\t{name}\t{src}\n")
    if out is not sys.stdout:
        out.close()
        print(f"{len(rows)} symbols -> {sys.argv[2]}")


if __name__ == "__main__":
    main()
