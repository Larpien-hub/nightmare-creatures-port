#!/usr/bin/env python3
"""
cdimage.py - open BIN/CUE CD images (PlayStation 1 and PC) without losing data.

What a CD image is
------------------
A CD is one long spiral of 2352-byte *sectors* (75 sectors = 1 second of audio).
A BIN file is those sectors one after another; the CUE file says where each
*track* starts ("INDEX 01 mm:ss:ff", ff = 1/75 s).
  * AUDIO track: every sector = 588 stereo samples, 16-bit, 44.1 kHz.
  * DATA track : every sector = 12-byte sync + 4-byte header + payload + error codes
       Mode 1            : 2048 data bytes                   (ordinary PC CD-ROM)
       Mode 2 XA, Form 1 : 8-byte subheader + 2048 data bytes (PlayStation files)
       Mode 2 XA, Form 2 : 8-byte subheader + 2324 data bytes (PlayStation STR video,
                           XA streamed audio: more room, weaker error correction)
On top of the data track sits an ISO 9660 file system (sector 16 = volume descriptor).

Normal ISO tools copy only 2048 bytes per sector, which silently corrupts Form 2
files.  This tool writes any file that contains Form 2 sectors as complete raw
2352-byte sectors ("RAW2352" in listing.tsv) so nothing is lost.

It also:
  * verifies every data sector's EDC checksum and address header (a clean,
    unmodified dump has zero errors),
  * finds sectors of the data track that no file or directory points to
    ("orphans") and saves any that are not empty - hidden or leftover data,
  * writes every audio track as a WAV file and measures it.

Usage
  python -I tools/disc/cdimage.py info    DISC.cue [--hash-tracks] [--no-check]
  python -I tools/disc/cdimage.py extract DISC.cue OUTDIR
"""
import argparse
import json
import os
import re
import struct
import sys
import wave

import numpy as np

SECTOR = 2352
SYNC = bytes([0x00] + [0xFF] * 10 + [0x00])

# ----------------------------------------------------------------- CUE sheet


def msf(m, s, f):
    return (int(m) * 60 + int(s)) * 75 + int(f)


def fmt_msf(frames):
    return f"{frames // 4500:02d}:{(frames // 75) % 60:02d}:{frames % 75:02d}"


class Track:
    def __init__(self, number, mode, binfile):
        self.number = number
        self.mode = mode.upper()        # AUDIO, MODE1/2352, MODE2/2352
        self.binfile = binfile          # BIN file that holds this track
        self.index = {}                 # index number -> sector offset inside binfile
        self.pregap_not_in_file = 0     # CUE "PREGAP": silence on the disc but NOT stored in the BIN
        self.file_base = 0              # disc address (LBA) of the BIN's first sector, as seen by this track
        self.file_start = 0             # first sector of the track inside BIN (INDEX 00 if any)
        self.file_index1 = 0            # INDEX 01 inside BIN
        self.file_end = 0               # one past the last sector inside BIN
        self.lba = 0                    # disc address of INDEX 01

    @property
    def is_audio(self):
        return self.mode == "AUDIO"

    @property
    def length(self):                   # sectors from INDEX 01 to the end of the track
        return self.file_end - self.file_index1

    @property
    def pregap(self):                   # sectors between INDEX 00 and INDEX 01
        return self.file_index1 - self.file_start


def parse_cue(cue_path):
    base = os.path.dirname(os.path.abspath(cue_path))
    tracks, binfile = [], None
    with open(cue_path, "r", encoding="latin-1") as fh:
        for line in fh:
            line = line.strip()
            m = re.match(r'FILE\s+"([^"]+)"\s+\S+', line, re.I) or re.match(r'FILE\s+(\S+)\s+\S+', line, re.I)
            if m:
                binfile = os.path.join(base, os.path.basename(m.group(1)))
                continue
            m = re.match(r'TRACK\s+(\d+)\s+(\S+)', line, re.I)
            if m:
                tracks.append(Track(int(m.group(1)), m.group(2), binfile))
                continue
            m = re.match(r'INDEX\s+(\d+)\s+(\d+):(\d+):(\d+)', line, re.I)
            if m:
                tracks[-1].index[int(m.group(1))] = msf(*m.group(2, 3, 4))
                continue
            m = re.match(r'PREGAP\s+(\d+):(\d+):(\d+)', line, re.I)
            if m:                       # gap that exists on the disc but was not stored in the BIN
                tracks[-1].pregap_not_in_file = msf(*m.group(1, 2, 3))
                continue
            if re.match(r'POSTGAP\s', line, re.I):
                print(f"warning: '{line}' is not supported (gap not stored in the BIN)", file=sys.stderr)
    # lay the tracks out on the disc
    disc_pos, i = 0, 0
    while i < len(tracks):
        group = [t for t in tracks if t.binfile == tracks[i].binfile]
        size = os.path.getsize(group[0].binfile)
        if size % SECTOR:
            print(f"warning: {os.path.basename(group[0].binfile)} is not a whole number of sectors", file=sys.stderr)
        nsect = size // SECTOR
        missing = 0                     # PREGAP sectors so far that are on the disc but not in this BIN
        for j, t in enumerate(group):
            nxt = group[j + 1] if j + 1 < len(group) else None
            missing += t.pregap_not_in_file
            t.file_base = disc_pos + missing
            t.file_index1 = t.index[1]
            t.file_start = t.index.get(0, t.file_index1)
            t.file_end = nxt.index.get(0, nxt.index[1]) if nxt else nsect
            t.lba = t.file_base + t.file_index1
        disc_pos += nsect + missing
        i += len(group)
    return tracks


# ----------------------------------------------------------------- sectors


def decode(raw):
    """Return (kind, payload) for one raw 2352-byte sector."""
    if raw[:12] != SYNC:
        return "nosync", raw[16:2064]
    mode = raw[15]
    if mode == 1:
        return "M1", raw[16:2064]
    if mode == 2:
        if raw[18] & 0x20:                  # subheader 'submode' byte, bit 5 = Form 2
            return "M2F2", raw[24:2348]
        return "M2F1", raw[24:2072]
    return f"M{mode}", raw[16:2064]


class Disc:
    def __init__(self, cue):
        self.cue = os.path.abspath(cue)
        self.tracks = parse_cue(cue)
        self.data = next((t for t in self.tracks if not t.is_audio), None)
        self._fh = {}

    def raw(self, lba, count=1):
        """Raw sectors of the data track, by absolute disc address."""
        t = self.data
        k = lba - t.file_base
        if k < t.file_index1 or k + count > t.file_end:
            count = max(0, min(count, t.file_end - k))
        fh = self._fh.get(t.binfile) or self._fh.setdefault(t.binfile, open(t.binfile, "rb"))
        fh.seek(k * SECTOR)
        return fh.read(count * SECTOR)

    def user(self, lba):
        return decode(self.raw(lba))[1]


# ----------------------------------------------------------------- ISO 9660

def u16le(b, o): return struct.unpack_from("<H", b, o)[0]
def u32le(b, o): return struct.unpack_from("<I", b, o)[0]
def u16be(b, o): return struct.unpack_from(">H", b, o)[0]
def u32be(b, o): return struct.unpack_from(">I", b, o)[0]


def text(b):
    return b.decode("latin-1").rstrip(" \x00")


def vd_date(b):
    s = b[:16].decode("latin-1")
    if not s.strip("0 \x00"):
        return None
    return f"{s[0:4]}-{s[4:6]}-{s[6:8]} {s[8:10]}:{s[10:12]}:{s[12:14]}"


def rec_date(b):
    y, mo, d, h, mi, s = b[:6]
    return f"{1900 + y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}:{s:02d}"


def volume_descriptors(disc):
    out = []
    for lba in range(16, 16 + 64):
        d = disc.user(lba)
        if d[1:6] != b"CD001":
            break
        out.append((lba, d[0], d))
        if d[0] == 255:
            break
    return out


def pvd_info(d):
    return {
        "system_id": text(d[8:40]),
        "volume_id": text(d[40:72]),
        "volume_space_size": u32le(d, 80),
        "logical_block_size": u16le(d, 128),
        "path_table_size": u32le(d, 132),
        "path_tables": [u32le(d, 140), u32le(d, 144), u32be(d, 148), u32be(d, 152)],
        "volume_set_id": text(d[190:318]),
        "publisher_id": text(d[318:446]),
        "data_preparer_id": text(d[446:574]),
        "application_id": text(d[574:702]),
        "copyright_file": text(d[702:739]),
        "abstract_file": text(d[739:776]),
        "bibliographic_file": text(d[776:813]),
        "created": vd_date(d[813:830]),
        "modified": vd_date(d[830:847]),
        "expires": vd_date(d[847:864]),
        "effective": vd_date(d[864:881]),
        "app_use_signature": text(d[1024:1032]),       # "CD-XA001" on XA discs
    }


BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


def safe(name):
    """Disc names are untrusted: make them safe Windows path components."""
    n = BAD_CHARS.sub("_", name).strip()
    if n in ("", ".", ".."):
        n = "_"
    if n.split(".")[0].upper() in RESERVED:
        n = "_" + n
    return n


def walk(disc, lba, size, path, joliet, out, dir_extents, seen):
    if lba in seen:                         # guard against directory loops
        return
    seen.add(lba)
    nsec = (size + 2047) // 2048
    dir_extents.append((lba, nsec, path or "/"))
    entries = []
    for i in range(nsec):
        d = disc.user(lba + i)
        o = 0
        while o < 2048 and d[o]:
            L = d[o]
            if o + L > 2048 or L < 34:
                break
            nlen = d[o + 32]
            raw_name = d[o + 33:o + 33 + nlen]
            if not (nlen == 1 and raw_name in (b"\x00", b"\x01")):
                name = raw_name.decode("utf-16-be", "replace") if joliet else raw_name.decode("latin-1")
                name = name.split(";")[0]
                if name.endswith(".") and not joliet:
                    name = name[:-1]
                su_off = o + 33 + nlen + (0 if nlen % 2 else 1)
                su = d[su_off:o + L]
                rec = {
                    "name": name,
                    "lba": u32le(d, o + 2),
                    "size": u32le(d, o + 10),
                    "date": rec_date(d[o + 18:o + 25]),
                    "flags": d[o + 25],
                    "is_dir": bool(d[o + 25] & 0x02),
                }
                if len(su) >= 14 and su[6:8] == b"XA":
                    rec["xa_attr"] = u16be(su, 4)
                    rec["xa_filenum"] = su[8]
                entries.append(rec)
            o += L
    for rec in entries:
        rec["path"] = f"{path}/{rec['name']}" if path else rec["name"]
        out.append(rec)
        if rec["is_dir"]:
            walk(disc, rec["lba"], rec["size"], rec["path"], joliet, out, dir_extents, seen)


def read_filesystem(disc):
    vds = volume_descriptors(disc)
    pvd = next((d for _, t, d in vds if t == 1), None)
    if pvd is None:
        return None
    info = {"descriptors": [(lba, t) for lba, t, _ in vds], "pvd": pvd_info(pvd)}
    files, dirs = [], []
    root = pvd[156:190]
    walk(disc, u32le(root, 2), u32le(root, 10), "", False, files, dirs, set())
    info["files"], info["dir_extents"] = files, dirs
    # Joliet (long Windows names) lives in a supplementary descriptor (type 2)
    for lba, t, d in vds:
        if t == 2 and d[88:91] in (b"%/@", b"%/C", b"%/E"):
            jfiles, jdirs = [], []
            jroot = d[156:190]
            walk(disc, u32le(jroot, 2), u32le(jroot, 10), "", True, jfiles, jdirs, set())
            info["joliet_files"], info["joliet_dir_extents"] = jfiles, jdirs
    return info


# ----------------------------------------------------------------- integrity

def edc_table():
    t = np.zeros(256, dtype=np.uint32)
    for i in range(256):
        e = i
        for _ in range(8):
            e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
        t[i] = e
    return t


def edc(block, table):
    """CD EDC (a CRC-32 variant) for many sectors at once: block is (n, width) uint8."""
    crc = np.zeros(block.shape[0], dtype=np.uint32)
    for i in range(block.shape[1]):
        crc = table[(crc ^ block[:, i]) & 0xFF] ^ (crc >> 8)
    return crc


def bcd(x):
    x = x.astype(np.int64)
    return (x >> 4) * 10 + (x & 0x0F)


def check_data_track(disc):
    """Verify sync, address header and EDC of every sector of the data track."""
    t = disc.data
    mm = np.memmap(t.binfile, dtype=np.uint8, mode="r")
    s = mm[: (len(mm) // SECTOR) * SECTOR].reshape(-1, SECTOR)[t.file_index1:t.file_end]
    n = len(s)
    sync_ok = (s[:, :12] == np.frombuffer(SYNC, dtype=np.uint8)).all(axis=1)
    mode = s[:, 15]
    addr = (bcd(s[:, 12]) * 60 + bcd(s[:, 13])) * 75 + bcd(s[:, 14]) - 150
    addr_bad = sync_ok & (addr != np.arange(t.lba, t.lba + n))
    m2 = sync_ok & (mode == 2)
    form2 = m2 & ((s[:, 18] & 0x20) != 0)
    groups = {
        "M1": (sync_ok & (mode == 1), 0, 2064),
        "M2F1": (m2 & ~form2, 16, 2072),
        "M2F2": (form2, 16, 2348),
    }
    table = edc_table()
    res = {"sectors": n, "no_sync": int((~sync_ok).sum()), "address_errors": int(addr_bad.sum()),
           "kinds": {}, "edc_errors": 0, "first_edc_errors": []}
    other = sync_ok & ~(mode == 1) & ~m2
    if other.any():
        res["kinds"]["other_mode"] = int(other.sum())
    for name, (mask, a, b) in groups.items():
        idx = np.nonzero(mask)[0]
        if not len(idx):
            continue
        calc = np.zeros(len(idx), dtype=np.uint32)
        for c0 in range(0, len(idx), 8192):             # chunks keep memory small
            part = idx[c0:c0 + 8192]
            calc[c0:c0 + len(part)] = edc(np.asfortranarray(s[part, a:b]), table)
        stored = np.ascontiguousarray(s[idx, b:b + 4]).view("<u4")[:, 0]
        ok = (stored == calc) | ((stored == 0) if name == "M2F2" else False)   # Form 2 EDC is optional
        bad = idx[~ok]
        res["kinds"][name] = int(len(idx))
        res["edc_errors"] += int(len(bad))
        res["first_edc_errors"] += [int(x) + t.lba for x in bad[:10]]
    return res


# ----------------------------------------------------------------- audio

def audio_stats(pcm):
    a = np.frombuffer(pcm, dtype="<i2")
    if not len(a):
        return {}
    swapped = a.byteswap()

    def roughness(x):          # real music changes smoothly; byte-swapped audio looks like noise
        x = x.astype(np.int32)
        return float(np.mean(np.abs(np.diff(x[: 2_000_000]))) / (np.mean(np.abs(x[: 2_000_000])) + 1))

    loud = np.nonzero(np.abs(a.astype(np.int32)) > 64)[0]
    st = {
        "seconds": round(len(a) / 2 / 44100, 3),
        "peak": int(np.abs(a.astype(np.int32)).max()),
        "rms": round(float(np.sqrt(np.mean(a.astype(np.float64) ** 2))), 1),
        "silent": len(loud) == 0,
        "lead_silence_s": round(float(loud[0] / 2 / 44100), 3) if len(loud) else None,
        "tail_silence_s": round(float((len(a) - 1 - loud[-1]) / 2 / 44100), 3) if len(loud) else None,
    }
    if len(loud) and roughness(a) > 2 * roughness(swapped):
        st["byte_order_warning"] = "looks byte-swapped (big-endian audio)"
    return st


def track_pcm(t, start, end):
    with open(t.binfile, "rb") as fh:
        fh.seek(start * SECTOR)
        return fh.read((end - start) * SECTOR)


# ----------------------------------------------------------------- platform hints

def read_small_file(disc, rec):
    """Logical (2048-byte-per-sector) contents of a file, for small text files."""
    n = (rec["size"] + 2047) // 2048
    return b"".join(disc.user(rec["lba"] + i)[:2048] for i in range(n))[: rec["size"]]


def platform_hints(disc, fs):
    hints = {}
    sa = b"".join(disc.user(l)[:2048] for l in range(16))
    lic = sa[4 * 2048: 5 * 2048]
    txt = re.sub(rb"\s+", b" ", re.sub(rb"[^\x20-\x7e]", b" ", lic)).strip().decode()
    m = re.search(r"Licensed\s+by\s+Sony\s+Computer\s+Entertainment\s+(Amer\s*ica|Euro\s*pe|Inc\.)", txt)
    if m:                                   # the logo data after the text can look like ASCII; keep the phrase only
        hints["ps1_license_text"] = m.group(0)
        hints["ps1_license_region"] = {"A": "America (SCEA)", "E": "Europe (SCEE)", "I": "Japan (SCEI)"}[m.group(1)[0]]
    elif "Sony" in txt:
        hints["ps1_license_text"] = txt[:120]
    if fs:
        names = {f["path"].upper(): f for f in fs["files"]}
        cnf = names.get("SYSTEM.CNF")
        if cnf:
            hints["ps1_system_cnf"] = read_small_file(disc, cnf).decode("latin-1").replace("\r", "").strip()
            m = re.search(r"BOOT\s*=\s*cdrom:\\?([^;\s]+)", hints["ps1_system_cnf"], re.I)
            if m:
                boot = names.get(m.group(1).upper().lstrip("\\").replace("\\", "/"))
                if boot:
                    hdr = disc.user(boot["lba"])
                    if hdr[:8] == b"PS-X EXE":
                        hints["ps1_boot_exe"] = {
                            "file": boot["path"],
                            "entry_pc": f"0x{u32le(hdr, 0x10):08X}",
                            "load_addr": f"0x{u32le(hdr, 0x18):08X}",
                            "text_size": u32le(hdr, 0x1C),
                            "stack": f"0x{u32le(hdr, 0x30):08X}",
                            "region_marker": text(hdr[0x4C:0x800].split(b"\x00")[0]),
                        }
        auto = names.get("AUTORUN.INF")
        if auto:
            hints["autorun_inf"] = read_small_file(disc, auto).decode("latin-1").replace("\r", "").strip()
    return hints, sa


# ----------------------------------------------------------------- commands

def describe(disc, check=True):
    info = {"cue": disc.cue, "tracks": []}
    for t in disc.tracks:
        info["tracks"].append({
            "track": t.number, "mode": t.mode, "file": os.path.basename(t.binfile),
            "lba": t.lba, "msf": fmt_msf(t.lba + 150), "sectors": t.length,
            "duration": fmt_msf(t.length), "pregap_sectors_in_file": t.pregap,
            "pregap_sectors_not_in_file": t.pregap_not_in_file,
        })
    fs = read_filesystem(disc) if disc.data else None
    if fs:
        info["pvd"] = fs["pvd"]
        info["volume_descriptors"] = fs["descriptors"]
        info["file_count"] = sum(1 for f in fs["files"] if not f["is_dir"])
        info["dir_count"] = sum(1 for f in fs["files"] if f["is_dir"])
        info["joliet"] = "joliet_files" in fs
    hints, sa = platform_hints(disc, fs) if disc.data else ({}, b"")
    info["hints"] = hints
    if check and disc.data:
        info["integrity"] = check_data_track(disc)
    return info, fs, sa


def sector_map(disc, fs):
    """Mark which data-track sectors are referenced by the file system."""
    t = disc.data
    used = np.zeros(t.length, dtype=np.uint8)

    def mark(lba, n, tag):
        a, b = max(lba - t.lba, 0), min(lba - t.lba + n, t.length)
        if a < b:
            used[a:b] = np.maximum(used[a:b], tag)

    mark(0, 16, 1)                                        # system area
    for lba, _ in fs["descriptors"]:
        mark(lba, 1, 2)                                   # volume descriptors
    p = fs["pvd"]
    for pt in p["path_tables"]:
        if pt:
            mark(pt, (p["path_table_size"] + 2047) // 2048, 3)
    for lba, n, _ in fs["dir_extents"] + fs.get("joliet_dir_extents", []):
        mark(lba, n, 4)
    for f in fs["files"]:
        if not f["is_dir"] and not (f.get("xa_attr", 0) & 0x4000):
            mark(f["lba"], (f["size"] + 2047) // 2048, 5)
    runs, i = [], 0
    while i < t.length:
        if used[i]:
            i += 1
            continue
        j = i
        while j < t.length and not used[j]:
            j += 1
        runs.append((t.lba + i, j - i))
        i = j
    return used, runs


def track_hashes(t):
    """CRC32 / MD5 / SHA-1 of one track the way Redump splits discs: each track from its
    first sector (INDEX 00 if present) to the start of the next track.  A pregap that the
    CUE marks as PREGAP (not stored in the BIN) is added back as digital silence, so a
    merged single-BIN image can still be compared with Redump's per-track hashes."""
    import hashlib
    import zlib
    crc, md5, sha1 = 0, hashlib.md5(), hashlib.sha1()

    def feed(block):
        nonlocal crc
        crc = zlib.crc32(block, crc)
        md5.update(block)
        sha1.update(block)

    if t.pregap_not_in_file:
        feed(bytes(t.pregap_not_in_file * SECTOR))
    with open(t.binfile, "rb") as fh:
        fh.seek(t.file_start * SECTOR)
        left = (t.file_end - t.file_start) * SECTOR
        while left:
            block = fh.read(min(left, 1 << 20))
            if not block:
                break
            feed(block)
            left -= len(block)
    return {"bytes": (t.file_end - t.file_start + t.pregap_not_in_file) * SECTOR,
            "crc32": f"{crc & 0xFFFFFFFF:08x}", "md5": md5.hexdigest(), "sha1": sha1.hexdigest()}


def cmd_info(a):
    disc = Disc(a.cue)
    info, fs, _ = describe(disc, check=not a.no_check)
    if a.hash_tracks:
        for t, ti in zip(disc.tracks, info["tracks"]):
            ti["redump_style_hash"] = track_hashes(t)
    print(json.dumps(info, indent=2))


def cmd_extract(a):
    disc = Disc(a.cue)
    out = os.path.abspath(a.outdir)
    os.makedirs(out, exist_ok=True)
    info, fs, sa = describe(disc, check=True)

    if disc.data:
        with open(os.path.join(out, "system_area.bin"), "wb") as fh:
            fh.write(sa)

    listing = []
    if fs:
        fsdir = os.path.join(out, "fs")
        names = {}
        if "joliet_files" in fs:                  # prefer long names when the disc has them
            names = {(f["lba"], f["size"]): f["path"] for f in fs["joliet_files"]}
        for f in fs["files"]:
            path = names.get((f["lba"], f["size"]), f["path"]) if not f["is_dir"] else f["path"]
            dest = os.path.join(fsdir, *[safe(c) for c in path.split("/")])
            if f["is_dir"]:
                os.makedirs(dest, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            xa = f.get("xa_attr", 0)
            nsec = (f["size"] + 2047) // 2048
            row = {"lba": f["lba"], "sectors": nsec, "size": f["size"], "date": f["date"],
                   "xa_attr": f"0x{xa:04X}" if "xa_attr" in f else "", "path": path}
            if xa & 0x4000:                        # directory entry that points at a CD audio track
                row["stored_as"] = "CDDA-REFERENCE (not extracted, see audio/)"
                listing.append(row)
                continue
            raws = disc.raw(f["lba"], nsec)
            kinds = [decode(raws[i * SECTOR:(i + 1) * SECTOR])[0] for i in range(len(raws) // SECTOR)]
            if "M2F2" in kinds or xa & 0x3000:
                with open(dest, "wb") as fh:
                    fh.write(raws)
                row["stored_as"] = f"RAW2352 ({kinds.count('M2F2')} Form2 / {kinds.count('M2F1')} Form1 sectors)"
            else:
                data = b"".join(decode(raws[i * SECTOR:(i + 1) * SECTOR])[1][:2048] for i in range(len(kinds)))
                with open(dest, "wb") as fh:
                    fh.write(data[: f["size"]])
                row["stored_as"] = "DATA"
            if len(raws) < nsec * SECTOR:
                row["warning"] = "file runs past the end of the image"
            listing.append(row)
        with open(os.path.join(out, "listing.tsv"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("lba\tsectors\tsize\tdate\txa_attr\tstored_as\tpath\n")
            for r in sorted(listing, key=lambda r: r["lba"]):
                fh.write(f"{r['lba']}\t{r['sectors']}\t{r['size']}\t{r['date']}\t{r['xa_attr']}\t{r['stored_as']}\t{r['path']}\n")

        # orphan sectors: inside the data track but referenced by nothing
        used, runs = sector_map(disc, fs)
        orphan_info = []
        odir = os.path.join(out, "orphans")
        for lba, n in runs:
            raws = disc.raw(lba, n)
            kinds = {}
            nonzero = 0
            for i in range(n):
                k, payload = decode(raws[i * SECTOR:(i + 1) * SECTOR])
                kinds[k] = kinds.get(k, 0) + 1
                if any(payload):
                    nonzero += 1
            entry = {"lba": lba, "sectors": n, "kinds": kinds, "nonzero_sectors": nonzero}
            if nonzero:
                os.makedirs(odir, exist_ok=True)
                name = f"lba{lba:06d}_n{n}.raw2352"
                with open(os.path.join(odir, name), "wb") as fh:
                    fh.write(raws)
                entry["saved_as"] = f"orphans/{name}"
            orphan_info.append(entry)
        info["orphan_runs"] = orphan_info
        info["volume_space_vs_track"] = {"iso_volume_sectors": fs["pvd"]["volume_space_size"],
                                         "data_track_sectors": disc.data.length}

    # audio tracks -> WAV (from INDEX 01 to the end of the track; pregap measured separately)
    adir = os.path.join(out, "audio")
    for t, ti in zip(disc.tracks, info["tracks"]):
        if not t.is_audio:
            continue
        os.makedirs(adir, exist_ok=True)
        pcm = track_pcm(t, t.file_index1, t.file_end)
        name = f"track{t.number:02d}.wav"
        with wave.open(os.path.join(adir, name), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes(pcm)
        ti["wav"] = f"audio/{name}"
        ti["audio"] = audio_stats(pcm)
        if t.pregap:
            ti["pregap_silent"] = audio_stats(track_pcm(t, t.file_start, t.file_index1)).get("silent")

    with open(os.path.join(out, "disc_info.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(info, fh, indent=2)
    print(json.dumps({k: v for k, v in info.items() if k not in ("tracks", "orphan_runs")}, indent=2))
    print(f"tracks: {len(info['tracks'])}, files: {len(listing)}, orphan runs: {len(info.get('orphan_runs', []))}")
    print(f"-> {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info")
    p.add_argument("cue")
    p.add_argument("--no-check", action="store_true", help="skip the EDC/address check")
    p.add_argument("--hash-tracks", action="store_true", help="hash every track the way Redump splits discs")
    p.set_defaults(func=cmd_info)
    p = sub.add_parser("extract")
    p.add_argument("cue")
    p.add_argument("outdir")
    p.set_defaults(func=cmd_extract)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
