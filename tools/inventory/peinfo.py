"""peinfo.py: show how a Windows program (a PE file) is laid out, as a guide for patching it.

A Windows program is a header followed by "sections": blocks of code, data and resources that
Windows copies into memory at fixed places. To patch such a program we need to know where there
is free room for new code, whether Windows may move the program in memory, and which system DLLs
it calls (those calls are where a wrapper, a proxy DLL or a hook steps in). This tool prints that.

What it shows:

* Header: the processor (x86), the image base (the memory address Windows loads the program
  at), the entry point, the kind of program (GUI or console) and the oldest Windows it says it
  needs, the link time, the linker version and the checksum (Windows only checks the checksum
  of drivers, so a patched game does not have to fix it).
* Flags: whether the program accepts address randomisation (ASLR, "dynamic base"), data
  execution prevention (DEP, "NX compatible") and more than 2 GB of memory ("large address
  aware"). Programs from the 1990s have none of these. Together with a missing relocation
  table this means the program always sits at its image base, so a patch can use fixed
  addresses.
* Sections: for each one its memory address, its size in memory and on disk, and its access
  rights (R read, W write, X execute). "Slack" is the zero padding at the end of a section on
  disk, after the bytes the program uses: free room for a small piece of new code (a "code
  cave") without making the file bigger. If a section is bigger in memory than on disk, Windows
  fills the rest with zeros (data that starts empty). If the program kept its COFF line numbers,
  their count per section is shown too (they tie code addresses to source-file lines).
* Header room: the free bytes between the section table and the first section. One more
  section entry needs 40 bytes; with that room a new section for injected code can be added
  without moving anything else in the file.
* Overlay: bytes after the last section (for example a COFF symbol table). Windows does not
  load them. A new section appended at the end of the file goes after them.
* Data directories: which of the standard tables the program has (imports, resources,
  relocations, debug data ...), and for the debug table each entry's kind, size and place in
  the file (debug data usually sits in the overlay).
* Imports: each DLL and how many functions the program takes from it; with --names the
  function names too.
* With --caves N: runs of at least N identical filler bytes (0xCC, 0x90 or 0x00) inside the
  executable sections, which a compiler often leaves between functions. These are only
  candidates: a run of zeros can also be a data table, so check each one in a disassembler
  before using it.

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\inventory\\peinfo.py PATH [--names] [--caves N]

It only reads the file. Nothing is run and nothing is written.
"""
import argparse
import datetime
import sys

import pefile

MACHINES = {0x14C: "x86 (i386)", 0x8664: "x64", 0x1C0: "ARM"}
SUBSYSTEMS = {1: "native", 2: "Windows GUI", 3: "Windows console"}
FILE_FLAGS = [(0x0001, "relocations stripped"), (0x0002, "executable"),
              (0x0004, "line numbers stripped"), (0x0008, "local symbols stripped"),
              (0x0020, "large address aware"), (0x0100, "32-bit"),
              (0x0200, "debug info stripped"), (0x2000, "DLL")]
DLL_FLAGS = [(0x0040, "ASLR (dynamic base)"), (0x0100, "DEP (NX compatible)"),
             (0x0400, "no SEH"), (0x8000, "terminal-server aware")]
FILLERS = (0xCC, 0x90, 0x00)
DEBUG_KINDS = {1: "COFF symbols and line numbers", 2: "CodeView", 3: "frame-pointer omission (FPO)",
               4: "misc (the program's name)", 5: "exception", 6: "fixup"}


def flags(value, table):
    """Names of the bits of value that table knows; 'none' if no bit is set."""
    names = [name for bit, name in table if value & bit]
    return ", ".join(names) if names else "none"


def rights(characteristics):
    """R, W and X letters from a section's characteristics."""
    return "".join(letter if characteristics & bit else "-"
                   for letter, bit in (("R", 0x40000000), ("W", 0x80000000), ("X", 0x20000000)))


def content(characteristics):
    """What a section holds, from its characteristics."""
    kinds = []
    if characteristics & 0x20:
        kinds.append("code")
    if characteristics & 0x40:
        kinds.append("data")
    if characteristics & 0x80:
        kinds.append("zero-filled data")
    return "+".join(kinds) or "?"


def section_name(section):
    name = section.Name.rstrip(b"\0").decode("latin-1")
    return name if name else "(no name)"


def slack(pe, section):
    """Zero bytes at the end of the section on disk, after the part the program uses."""
    used = section.Misc_VirtualSize
    raw = section.SizeOfRawData
    if not used or raw <= used:
        return 0
    tail = pe.__data__[section.PointerToRawData + used:section.PointerToRawData + raw]
    return len(tail) - len(tail.lstrip(b"\0")) if tail.strip(b"\0") else len(tail)


def header_room(pe):
    """Free (zero) bytes between the end of the section table and the first section's data."""
    table_end = (pe.DOS_HEADER.e_lfanew + 4 + 20 + pe.FILE_HEADER.SizeOfOptionalHeader
                 + 40 * pe.FILE_HEADER.NumberOfSections)
    first = min(s.PointerToRawData for s in pe.sections if s.SizeOfRawData)
    gap = pe.__data__[table_end:first]
    return table_end, first, len(gap) - len(gap.lstrip(b"\0"))


def caves(pe, section, minimum):
    """Runs of at least minimum identical filler bytes in a section, as (address, length, byte)."""
    data = pe.__data__[section.PointerToRawData:
                       section.PointerToRawData + min(section.SizeOfRawData,
                                                      section.Misc_VirtualSize or section.SizeOfRawData)]
    base = pe.OPTIONAL_HEADER.ImageBase + section.VirtualAddress
    found, start = [], 0
    while start < len(data):
        byte = data[start]
        end = start + 1
        while end < len(data) and data[end] == byte:
            end += 1
        if byte in FILLERS and end - start >= minimum:
            found.append((base + start, end - start, byte))
        start = end
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", help="the .exe or .dll to read")
    parser.add_argument("--names", action="store_true", help="list the imported function names")
    parser.add_argument("--caves", type=int, metavar="N", default=0,
                        help="list filler runs of at least N bytes in the code sections")
    args = parser.parse_args()

    pe = pefile.PE(args.path, fast_load=True)
    pe.parse_data_directories()
    fh, oh = pe.FILE_HEADER, pe.OPTIONAL_HEADER

    print(f"File: {args.path} ({len(pe.__data__):,} bytes)")
    print(f"Processor: {MACHINES.get(fh.Machine, hex(fh.Machine))}")
    linked = datetime.datetime.fromtimestamp(fh.TimeDateStamp, datetime.timezone.utc)
    print(f"Linked: {linked:%Y-%m-%d %H:%M:%S} UTC, linker {oh.MajorLinkerVersion}.{oh.MinorLinkerVersion}")
    print(f"Kind: {SUBSYSTEMS.get(oh.Subsystem, oh.Subsystem)}, needs Windows "
          f"{oh.MajorSubsystemVersion}.{oh.MinorSubsystemVersion} or later "
          f"(OS field {oh.MajorOperatingSystemVersion}.{oh.MinorOperatingSystemVersion})")
    print(f"Image base 0x{oh.ImageBase:08X}, entry point 0x{oh.ImageBase + oh.AddressOfEntryPoint:08X}, "
          f"size in memory 0x{oh.SizeOfImage:X}")
    print(f"Alignment: sections 0x{oh.SectionAlignment:X} in memory, 0x{oh.FileAlignment:X} on disk")
    print(f"Stack 0x{oh.SizeOfStackReserve:X} reserved / 0x{oh.SizeOfStackCommit:X} committed, "
          f"heap 0x{oh.SizeOfHeapReserve:X} reserved")
    computed = pe.generate_checksum()
    print(f"Checksum field 0x{oh.CheckSum:08X} (computed 0x{computed:08X}"
          f"{', matches' if computed == oh.CheckSum else ''})")
    print(f"File flags: {flags(fh.Characteristics, FILE_FLAGS)}")
    print(f"DLL flags: {flags(oh.DllCharacteristics, DLL_FLAGS)}")
    if fh.PointerToSymbolTable:
        print(f"COFF symbol table at file offset 0x{fh.PointerToSymbolTable:X}, "
              f"{fh.NumberOfSymbols:,} entries")

    print("\nSections:")
    print(f"  {'name':<10} {'address':>10} {'in memory':>10} {'on disk':>10} {'slack':>7}  rights  holds")
    for s in pe.sections:
        print(f"  {section_name(s):<10} 0x{oh.ImageBase + s.VirtualAddress:08X} "
              f"{s.Misc_VirtualSize:>10,} {s.SizeOfRawData:>10,} {slack(pe, s):>7,}  "
              f"{rights(s.Characteristics):<6}  {content(s.Characteristics)}")
    lines = [(section_name(s), s.NumberOfLinenumbers) for s in pe.sections if s.NumberOfLinenumbers]
    if lines:
        print("COFF line numbers (code address -> line in the developers' source file): "
              + ", ".join(f"{name} {count:,} records" for name, count in lines))
    table_end, first, room = header_room(pe)
    print(f"\nHeader room: {room} free bytes between the section table (ends 0x{table_end:X}) and "
          f"the first section (0x{first:X}): space for {room // 40} more section entries")
    overlay = pe.get_overlay_data_start_offset()
    if overlay is not None:
        print(f"Overlay: {len(pe.__data__) - overlay:,} bytes after the last section "
              f"(from file offset 0x{overlay:X})")

    print("\nData directories present:")
    for entry in oh.DATA_DIRECTORY:
        if entry.VirtualAddress or entry.Size:
            name = entry.name.replace("IMAGE_DIRECTORY_ENTRY_", "").lower()
            print(f"  {name:<14} at 0x{oh.ImageBase + entry.VirtualAddress:08X}, {entry.Size:,} bytes")
    if not hasattr(pe, "DIRECTORY_ENTRY_BASERELOC"):
        print("  (no relocation table: Windows cannot move the program; it always loads at its image base)")
    for entry in getattr(pe, "DIRECTORY_ENTRY_DEBUG", []):
        kind = DEBUG_KINDS.get(entry.struct.Type, f"type {entry.struct.Type}")
        print(f"  debug entry: {kind}, {entry.struct.SizeOfData:,} bytes at file offset "
              f"0x{entry.struct.PointerToRawData:X}")

    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        print("\nImports:")
        for dll in pe.DIRECTORY_ENTRY_IMPORT:
            names = [i.name.decode() if i.name else f"#{i.ordinal}" for i in dll.imports]
            print(f"  {dll.dll.decode():<14} {len(names):>3} functions")
            if args.names:
                for chunk in range(0, len(names), 6):
                    print("      " + ", ".join(names[chunk:chunk + 6]))

    if args.caves:
        print(f"\nFiller runs of at least {args.caves} bytes in executable sections (candidates only):")
        for s in pe.sections:
            if not s.Characteristics & 0x20000000:
                continue
            runs = caves(pe, s, args.caves)
            total = sum(length for _, length, _ in runs)
            print(f"  {section_name(s)}: {len(runs)} runs, {total:,} bytes in all")
            for address, length, byte in sorted(runs, key=lambda r: -r[1])[:12]:
                print(f"    0x{address:08X}  {length:>6,} bytes of 0x{byte:02X}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
