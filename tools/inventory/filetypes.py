#!/usr/bin/env python3
"""
filetypes.py - identify every file in a folder by its *content* (magic bytes),
not by its extension, and flag files that are themselves archives.

For Windows programs (PE files) it also reports the build timestamp, the DLLs
they import and their version information - useful to learn which DirectX
components or 3D-card libraries (e.g. 3dfx Glide) a game uses.

Usage
  python -I tools/inventory/filetypes.py FOLDER [--tsv OUT.tsv] [--pe]
"""
import argparse
import datetime
import os
import struct
import sys

ARCHIVE_TYPES = {"ZIP", "RAR", "7-Zip", "MS-CAB", "InstallShield-CAB", "InstallShield-Z",
                 "MS-SZDD", "MS-KWAJ", "GZIP", "LHA", "ARJ"}


def printable_ratio(b):
    if not b:
        return 0
    ok = sum(1 for c in b if 32 <= c < 127 or c in (9, 10, 13))
    return ok / len(b)


def identify(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        h = f.read(4096)
    if size == 0:
        return "empty", ""
    if h[:4] == b"RIFF" and len(h) >= 12:
        kind = h[8:12]
        if kind == b"WAVE":
            fmt = h.find(b"fmt ")
            if fmt >= 0:
                tag, ch, rate = struct.unpack_from("<HHI", h, fmt + 8)
                bits = struct.unpack_from("<H", h, fmt + 22)[0]
                names = {1: "PCM", 2: "MS-ADPCM", 0x11: "IMA-ADPCM", 0x55: "MP3"}
                return "WAV", f"{names.get(tag, hex(tag))} {rate} Hz {bits}-bit {'stereo' if ch == 2 else 'mono' if ch == 1 else f'{ch}ch'}"
            return "WAV", ""
        return f"RIFF-{kind.decode('latin-1')}", ""
    sigs = [
        (b"\xff\xd8\xff", "JPEG"), (b"BM", "BMP"), (b"GIF8", "GIF"), (b"\x89PNG", "PNG"),
        (b"PS-X EXE", "PS1-EXE"), (b"PK\x03\x04", "ZIP"), (b"Rar!", "RAR"), (b"7z\xbc\xaf", "7-Zip"),
        (b"MSCF", "MS-CAB"), (b"ISc(", "InstallShield-CAB"), (b"\x13\x5d\x65\x8c", "InstallShield-Z"),
        (b"SZDD", "MS-SZDD"), (b"KWAJ", "MS-KWAJ"), (b"\x1f\x8b", "GZIP"), (b"?_\x03\x00", "WinHelp-HLP"),
        (b"\xd0\xcf\x11\xe0", "OLE2 (MS Office)"), (b"{\\rtf", "RTF"), (b"MThd", "MIDI"),
        (b"Creative Voice", "VOC"), (b"SMK2", "Smacker"), (b"SMK4", "Smacker"), (b"BIK", "Bink"),
        (b"\x00\x00\x01\xba", "MPEG-PS"), (b"\x00\x00\x01\xb3", "MPEG-video"), (b"\x60\xea", "ARJ"),
        (b"REGEDIT", "REG (registry script)"), (b"\x00\x00\x01\x00", "ICO"), (b"\x80\x37\x12\x40", "N64-ROM"),
    ]
    for sig, name in sigs:
        if h.startswith(sig):
            if name == "BMP" and len(h) >= 30:
                w, hh, _, bpp = struct.unpack_from("<iiHH", h, 18)
                return name, f"{w}x{abs(hh)} {bpp}-bit"
            return name, ""
    if len(h) > 7 and h[2:5] == b"-lh" and h[6:7] == b"-":
        return "LHA", ""
    if h[:4] == b"\x10\x00\x00\x00" and len(h) >= 8 and (h[4] & 0xF7) in (0, 1, 2, 3):
        bpp = {0: "4-bit CLUT", 1: "8-bit CLUT", 2: "16-bit", 3: "24-bit"}[h[4] & 3]
        return "PS1-TIM", bpp
    if h[:2] == b"MZ":
        if len(h) >= 0x40:
            pe = struct.unpack_from("<I", h, 0x3C)[0]
            with open(path, "rb") as f:
                f.seek(pe)
                sig = f.read(4)
            if sig == b"PE\x00\x00":
                return "PE (Win32)", ""
            if sig[:2] == b"NE":
                return "NE (Win16)", ""
        return "MZ (DOS)", ""
    if printable_ratio(h[:1024]) > 0.95:
        return "text", h[:60].split(b"\n")[0].decode("latin-1").strip()[:50]
    return "unknown", h[:8].hex(" ")


def pe_details(path):
    try:
        import pefile
    except ImportError:
        return {}
    try:
        pe = pefile.PE(path, fast_load=True)
        pe.parse_data_directories(directories=[
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
    except Exception as e:                       # noqa: BLE001 - report, never crash on odd files
        return {"error": str(e)}
    ts = pe.FILE_HEADER.TimeDateStamp
    d = {
        "machine": {0x14c: "x86", 0x8664: "x64"}.get(pe.FILE_HEADER.Machine, hex(pe.FILE_HEADER.Machine)),
        "built": datetime.datetime.fromtimestamp(ts, datetime.UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "dll": bool(pe.FILE_HEADER.Characteristics & 0x2000),
        "subsystem": {2: "GUI", 3: "console"}.get(pe.OPTIONAL_HEADER.Subsystem, pe.OPTIONAL_HEADER.Subsystem),
        "image_base": f"0x{pe.OPTIONAL_HEADER.ImageBase:08X}",
        "sections": [s.Name.rstrip(b"\x00").decode("latin-1") for s in pe.sections],
        "imports": sorted({e.dll.decode("latin-1").upper() for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])}),
    }
    for fi in getattr(pe, "FileInfo", []) or []:
        for entry in fi:
            for st in getattr(entry, "StringTable", []) or []:
                for k, v in st.entries.items():
                    if v.strip():
                        d.setdefault("version_info", {})[k.decode("latin-1")] = v.decode("latin-1")
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--tsv")
    ap.add_argument("--pe", action="store_true", help="print PE details for every Windows program")
    a = ap.parse_args()
    root = os.path.abspath(a.folder)
    rows = []
    for dirpath, dirs, files in os.walk(root):
        dirs.sort()
        for n in sorted(files):
            p = os.path.join(dirpath, n)
            t, extra = identify(p)
            rows.append((os.path.relpath(p, root).replace(os.sep, "/"), os.path.getsize(p), t, extra))
    summary = {}
    for _, size, t, _ in rows:
        c, s = summary.get(t, (0, 0))
        summary[t] = (c + 1, s + size)
    print(f"{len(rows)} files in {root}")
    for t, (c, s) in sorted(summary.items(), key=lambda x: -x[1][1]):
        print(f"  {t:<24} {c:5d} files {s:>13,} bytes")
    arch = [r for r in rows if r[2] in ARCHIVE_TYPES]
    if arch:
        print("nested archives:")
        for r in arch:
            print(f"  {r[0]}  ({r[2]}, {r[1]:,} bytes)")
    if a.pe:
        import json
        for r in rows:
            if r[2] == "PE (Win32)":
                print(f"--- {r[0]}")
                print(json.dumps(pe_details(os.path.join(root, r[0])), indent=1))
    if a.tsv:
        os.makedirs(os.path.dirname(os.path.abspath(a.tsv)), exist_ok=True)
        with open(a.tsv, "w", encoding="utf-8", newline="\n") as f:
            f.write("path\tsize\ttype\tdetail\n")
            for r in rows:
                f.write("\t".join(str(x) for x in r) + "\n")


if __name__ == "__main__":
    main()
