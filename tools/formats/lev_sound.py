#!/usr/bin/env python3
"""
lev_sound.py - the per-level sound banks (MAPn.002 / .006 / .010) and the PC WAV folder.

What a sound bank is (CONFIRMED: read from NC.EXE GT_Trans_BF_Sram / GT_WriteData /
GT_SetSoundFlags and checked on the files of every version):

  0x00  u32        number of sounds N
  (0x04 u32        PS1 USA only: a checksum, the 32-bit sum of all little-endian words from the
                   first VAG header to the end of the file; everything after it moves 4 bytes)
  0x04  u16 x 92   role table ("InterneSND" in the PC code): the level's fixed sounds (footsteps,
                   splashes, hits, menu clicks, thunder ...) as sound numbers, 1 = the bank's first
                   sound, 0 = none. Which code reads which slot: ROLES below.
  0xBC  N sounds   each a 48-byte PS1 "VAG" header:
                     +0x00 "VAGp"
                     +0x0C u32 size of the sample data (little-endian here; standard VAG files
                           store it big-endian)
                     +0x10 u32 sample rate, big-endian (11025 or 8000)
                     +0x20 name, 16 bytes (lower case, e.g. "paspave1")
                   PS1: each header is followed by `size` bytes of PS-ADPCM sample data.
                   PC:  the sample data was removed (headers back to back, file padded to 4096 or
                        6144 bytes); the PC plays ./WAV/<NAME>.WAV instead (GT_WriteData builds
                        "G:/MUSIC/GOTHIK/WAV/\\VAG\\<name>", a developer path; LoadSoundFile keeps only
                        the file name, adds ".WAV" and loads ./WAV/<name>.WAV; a missing file just
                        stays silent).
  The PC engine imitates the PS1 sound chip's programming interface (SpuSetVoiceAttr,
  SpuSetKey, 24 voices ...) on top of DirectSound.

Flags GT_SetSoundFlags derives from the header (PC): a name starting with '_' = looping sound,
a second '_' adds another flag; rate 11025 and rate 8000 each set a flag (the 8000 Hz flag makes
GT_KeyOn use a fixed pitch value 0x2E7).

Where the game takes sound numbers from (CONFIRMED in the PC code: every call of GT_KeyOn,
GT_IntPlaySound, GT_IntPlaySound_Pitch and GT_AnmPlaySoundPerso(Rnd) was checked):
  * the role table above (directly, or passed on, e.g. add_break_obj -> add_obj_expl ->
    add_explos_anim), and
  * animation events in the level data: ANM record byte 10 = number of events, +0x1C = link
    to the events, 8 bytes each: s16 type, s16 time, s16 value, s16 extra.
      characters (GT_GenObjectMessages): type 1 = play sound `value`; type 9 = play it by
        chance (31 in 64, GT_AnmPlaySoundPersoRnd); type 62 = footstep `value`
        (GT_PlayStepSector, which swaps in the role table's wet-floor steps on wet sectors);
      objects (GT_GenObjectMessagesObj): types 1 and 2 = play sound `value`.
    The animations are listed in the level's .003 directory (0xF00-0x1200); object
    animations (OBJ -> word 0 -> word 5) are in it too (checked on PC MAP0).
  A sound that neither the role table nor any event names can never be played in that set.

PS-ADPCM (PS1 sample data): 16-byte blocks. Byte 0 = shift (low 4 bits) | filter << 4,
byte 1 = flags (1 = end of sample, 2 = repeat from the loop start, 4 = loop start here),
14 bytes = 28 four-bit samples (low nibble first). Each sample = (nibble << 12) >> shift
+ (previous * f0 + the one before * f1) / 64 with filters (0, 0) (60, 0) (115, -52) (98, -55)
(122, -60).

Usage:
  python -I tools/formats/lev_sound.py list VERSION [LEVEL]   show the banks of a version
  python -I tools/formats/lev_sound.py export                 decode all PS1 samples, copy the PC
                                                              WAVs, decode the N64 bank (n64_sound.py),
                                                              write work/viewers/sounds/
                                                              (game data: local only, never published)
  python -I tools/formats/lev_sound.py report [--tsv OUT]     cross-checks: unused PC WAVs, missing
                                                              PC files, sounds never played,
                                                              differences between versions
VERSION: win_iso, ps1_eur, ps1_ger, ps1_jpn, ps1_usa (folders: lev_tex.SOURCES).
"""
import argparse
import array
import glob
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import wave
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lev_tex  # noqa: E402  (SOURCES: where each version's files are)

SOURCES = lev_tex.SOURCES
PC_WAV = os.path.join(SOURCES["win_iso"], "WAV")
OUT = os.path.join("work", "viewers", "sounds")
BANK_EXT = {1: "002", 2: "006", 3: "010"}
LEVEL_EXT = {1: ("003", "004"), 2: ("007", "008"), 3: ("011", "012")}
EVENT_VERSIONS = ("win_iso", "ps1_eur", "ps1_ger", "ps1_usa", "ps1_jpn")   # (all: lev_data reads every layout)
ROLE_COUNT = 92

# Role-table slots (byte offset) and the PC functions that read them (CONFIRMED by a scan of
# every instruction that addresses InterneSND, 0x008F1800-0x008F18B8). An "array" slot is read
# with an index; its extent up to the next named slot is an assumption (HYPOTHESIS).
ROLES = {
    0x00: "add_break_obj -> add_obj_expl (break / explosion)",
    0x04: "GT_PersoToucheObj, GT_PersoTouchePersoPower (array: hits)",
    0x0C: "set_anm_obj_bounce",
    0x0E: "set_anm_obj_bounce, set_anm_obj_fiol",
    0x10: "set_anm_obj_onde (ripple)",
    0x12: "set_anm_obj_roll",
    0x14: "GT_IsPeopleFiole, set_anm_obj_bounce",
    0x18: "GT_HeroCutBody",
    0x1A: "GT_PlayBodyCuted, GT_PlayBodyCutedBounce",
    0x1C: "GT_SetObjDeadWater, set_perso_water, add_obj_expl (splash)",
    0x1E: "GT_BodyCutedInWater, set_anm_fiol_water(_k) (small splash)",
    0x20: "GT_IsPersoToucheObjFire, GT_PersoToucheObj",
    0x22: "GT_PersoTouchePerso",
    0x24: "set_people_disp_aff",
    0x26: "set_people_disp_aff, play_efx_rat",
    0x2A: "GT_PersoActFrappeur",
    0x2C: "GT_SetPeopleFreezed",
    0x2E: "GT_PlayPeopleExplo",
    0x30: "GT_SetPeopleBurned",
    0x32: "GT_PlayPeopleExplo",
    0x34: "build_menu_action (menu)",
    0x36: "set_menu_disp, build_menu_prim, build_menu_action (menu)",
    0x38: "set_board_live_count",
    0x3A: "DOFEU (fire)",
    0x3C: "do_Yeti, build_menu_action, build_menu_disp, set_perso_dead_item",
    0x3E: "GT_UseHeroBoardItem, make_cheat_on, GT_RecalPersoUpgrade, GT_PersoFiolCollect, set_perso_dead_item",
    0x40: "GT_ligthtening (thunder)",
    0x42: "efx_add_knife, play_efx_knife",
    0x44: "play_efx_boule",
    0x46: "set_board_cut, set_anm_obj_bounce",
    0x48: "set_main_menu (array)",
    0x4C: "set_obj_move (array)",
    0x50: "add_break_walls (array of pairs: sound, on/off)",
    0x64: "add_break_obj (array)",
    0x78: "add_break_obj (array)",
    0x8A: "add_break_obj, set_obj_move, GT_GravitTombeObjBounce (array)",
    0xAC: "GT_AnimPersoWait, GT_MoveAnimPerso, GT_PlayStepSector (default footstep 1)",
    0xAE: "GT_AnimPersoWait, GT_MoveAnimPerso (default footstep 2)",
    0xB4: "GT_PlayStepSector (wet-floor footstep 1)",
    0xB6: "GT_PlayStepSector (wet-floor footstep 2)",
}
ARRAYS = {0x04, 0x48, 0x4C, 0x50, 0x64, 0x78, 0x8A}
PAIR_FLAGS = {0x52, 0x56, 0x5A, 0x5E, 0x62}      # the on/off halves of the 0x50 pairs


def role_reader(off):
    """(slot it belongs to, reader text) for a byte offset, or (None, None) if no PC code reads it."""
    if off in PAIR_FLAGS:
        return None, None
    if off in ROLES:
        return off, ROLES[off]
    starts = sorted(ROLES)
    for a, b in zip(starts, starts[1:] + [ROLE_COUNT * 2]):
        if a < off < b and a in ARRAYS:
            return a, ROLES[a]
    return None, None


class Sound:
    def __init__(self, num, name, rate, size, header_at, data):
        self.num, self.name, self.rate, self.size = num, name, rate, size
        self.header_at, self.data = header_at, data          # data: PS-ADPCM bytes or None (PC)


class Bank:
    """One sound bank file."""

    def __init__(self, path):
        d = open(path, "rb").read()
        self.path, self.file_size = path, len(d)
        self.count = struct.unpack_from("<I", d, 0)[0]
        if d[0xBC:0xC0] == b"VAGp":
            base, self.extra = 4, None
        elif d[0xC0:0xC4] == b"VAGp":
            base, self.extra = 8, struct.unpack_from("<I", d, 4)[0]
        else:
            raise ValueError(f"{path}: no VAG header at 0xBC or 0xC0")
        self.roles = list(struct.unpack_from(f"<{ROLE_COUNT}H", d, base))
        first = base + ROLE_COUNT * 2
        self.checksum_ok = None
        if self.extra is not None:          # USA: the 32-bit word sum of everything after the roles
            body = d[first:len(d) & ~3]
            self.checksum_ok = (sum(struct.unpack_from(f"<{len(body) // 4}I", body)) & 0xFFFFFFFF) == self.extra
        size0 = struct.unpack_from("<I", d, first + 12)[0]
        if self.count > 1:
            self.stripped = d[first + 48:first + 52] == b"VAGp"
        else:
            self.stripped = len(d) < first + 48 + size0
        self.sounds, pos = [], first
        for i in range(self.count):
            if d[pos:pos + 4] != b"VAGp":
                raise ValueError(f"{path}: sound {i + 1}: no VAG header at 0x{pos:X}")
            size = struct.unpack_from("<I", d, pos + 12)[0]
            rate = struct.unpack_from(">I", d, pos + 16)[0]
            name = d[pos + 32:pos + 48].split(b"\0")[0].decode("latin-1")
            data = None if self.stripped else d[pos + 48:pos + 48 + size]
            self.sounds.append(Sound(i + 1, name, rate, size, pos, data))
            pos += 48 + (0 if self.stripped else size)
        self.end = pos


def bank_files(version):
    """(level, set, path) for every sound bank of a version, in level order."""
    out = []
    for p in glob.glob(f"{SOURCES[version]}/MAP*/MAP*.0*"):
        m = re.fullmatch(r"(MAP\d+)\.(\d{3})", os.path.basename(p))
        if m and m.group(2) in BANK_EXT.values():
            set_no = {v: k for k, v in BANK_EXT.items()}[m.group(2)]
            out.append((m.group(1), set_no, p))
    return sorted(out, key=lambda t: (int(t[0][3:]), t[1]))


# ---------------------------------------------------------------- PS-ADPCM decoding

FILTERS = ((0, 0), (60, 0), (115, -52), (98, -55), (122, -60))


def decode_adpcm(data):
    """PS-ADPCM bytes -> (16-bit samples, loop start sample or None, loops?)."""
    out = array.array("h")
    s1 = s2 = 0
    loop_start, loops = None, False
    for b in range(0, len(data) - 15, 16):
        shift, filt, flags = data[b] & 0x0F, data[b] >> 4, data[b + 1]
        if shift > 12:
            shift = 9                      # what the sound chip does with invalid shifts
        f0, f1 = FILTERS[filt] if filt < 5 else (0, 0)
        if flags & 4:
            loop_start = len(out)
        for byte in data[b + 2:b + 16]:
            for nib in (byte & 0x0F, byte >> 4):
                v = ((nib << 12) - (0x10000 if nib & 8 else 0)) >> shift
                v += (s1 * f0 + s2 * f1) >> 6
                v = -32768 if v < -32768 else 32767 if v > 32767 else v
                out.append(v)
                s2, s1 = s1, v
        if flags & 1:
            loops = bool(flags & 2)
            break
    return out, loop_start, loops


def write_wav(path, samples, rate):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())


def read_pc_wav(path):
    """(samples, rate, metadata dict) of a PC WAV (all are 16-bit mono PCM)."""
    b = open(path, "rb").read()
    pos, meta, samples, rate = 12, {}, None, None
    while pos + 8 <= len(b):
        cid, sz = b[pos:pos + 4], struct.unpack_from("<I", b, pos + 4)[0]
        body = b[pos + 8:pos + 8 + sz]
        if cid == b"fmt ":
            rate = struct.unpack_from("<I", body, 4)[0]
        elif cid == b"data":
            samples = array.array("h", body[:len(body) & ~1])
        elif cid == b"LIST" and body[:4] == b"INFO":
            p = 4
            while p + 8 <= len(body):
                sid, ssz = body[p:p + 4].decode("latin-1"), struct.unpack_from("<I", body, p + 4)[0]
                meta[sid] = body[p + 8:p + 8 + ssz].split(b"\0")[0].decode("latin-1").strip()
                p += 8 + ssz + (ssz & 1)
        elif cid == b"cue ":
            meta["cue points"] = struct.unpack_from("<I", body, 0)[0]
        pos += 8 + sz + (sz & 1)
    return samples, rate, meta


def pc_wavs():
    """upper-case base name -> file name, for every WAV in the PC WAV folder."""
    return {os.path.splitext(f)[0].upper(): f for f in os.listdir(PC_WAV) if f.upper().endswith(".WAV")}


# ---------------------------------------------------------------- references (who plays what)

def level_events(version, level, set_no):
    """Animation events of a level set -> {sound number: Counter of 'event T'} (None if unreadable)."""
    if version not in EVENT_VERSIONS:
        return None
    import lev_data
    files = [glob.glob(f"{SOURCES[version]}/MAP*/{level}.{e}") for e in LEVEL_EXT[set_no]]
    if not all(files):
        return None
    lv = lev_data.load_set(version, level, set_no)
    d, gd = lv.d, lv.gd
    anims = set()
    for o in range(0xF00, 0x1200, 4):
        a = lv.link(struct.unpack_from("<I", gd, o)[0])
        if a is not None:
            anims.add(a)
    obj_anims = set()
    for o in range(0x814, 0xDC0, 4):
        ob = lv.link(struct.unpack_from("<I", gd, o)[0])
        s = lv.link(struct.unpack_from("<I", d, ob)[0]) if ob is not None else None
        a = lv.link(struct.unpack_from("<I", d, s + 0x14)[0]) if s is not None else None
        if a is not None:
            obj_anims.add(a)
            anims.add(a)
    refs = defaultdict(Counter)
    for a in anims:
        n, ev = d[a + 10], lv.link(struct.unpack_from("<I", d, a + 0x1C)[0])
        if not n or ev is None:
            continue
        sound_types = (1, 2) if a in obj_anims else (1, 9, 62)
        for i in range(n):
            t, _time, value, _extra = struct.unpack_from("<hhhh", d, ev + 8 * i)
            if t in sound_types and value > 0:
                refs[value][f"{'object' if a in obj_anims else 'character'} event {t}"] += 1
    return refs


def bank_references(bank, events):
    """{sound number: [reasons]} for one bank and its level set's events."""
    refs = defaultdict(list)
    for i, num in enumerate(bank.roles):
        slot, reader = role_reader(2 * i)
        if num and slot is not None:
            refs[num].append(f"role 0x{2 * i:02X}")
    for num, c in (events or {}).items():
        for what, k in sorted(c.items()):
            refs[num].append(f"{what} x{k}")
    return refs


# ---------------------------------------------------------------- commands

def cmd_list(version, level=None):
    for lvl, set_no, path in bank_files(version):
        if level and lvl != level:
            continue
        b = Bank(path)
        extra = f", extra 0x{b.extra:08X}" if b.extra is not None else ""
        print(f"{lvl} set {set_no}: {b.count} sounds{extra}{' (headers only)' if b.stripped else ''}")
        events = level_events(version, lvl, set_no)
        refs = bank_references(b, events)
        for s in b.sounds:
            why = ", ".join(refs.get(s.num, [])) or ("NEVER PLAYED" if events is not None else "(events not read)")
            print(f"   {s.num:3d} {s.name:16s} {s.rate:5d} Hz {s.size:7d} B   {why}")
        unread = [f"0x{2 * i:02X}={v}" for i, v in enumerate(b.roles) if v and role_reader(2 * i)[0] is None
                  and 2 * i not in PAIR_FLAGS]
        if unread:
            print(f"   role slots no PC code reads, holding sounds: {', '.join(unread)}")


def collect():
    """Everything the report and the export need, from all versions."""
    banks = {}            # (version, level, set) -> Bank
    events = {}           # (version, level, set) -> events or None
    for v in SOURCES:
        for lvl, set_no, path in bank_files(v):
            banks[(v, lvl, set_no)] = Bank(path)
            events[(v, lvl, set_no)] = level_events(v, lvl, set_no)
    return banks, events


def similarity(a, b, max_lag=512):
    """How alike two recordings are: the best correlation of the two sample arrays over shifts
    of up to max_lag samples, divided by both total energies (1.0 = the same waveform, about 0 =
    unrelated; extra or missing material lowers it), and the length ratio len(b) / len(a)."""
    import numpy as np
    x, y = np.asarray(a, float), np.asarray(b, float)
    ratio = len(y) / len(x) if len(x) else 0.0
    if len(x) < 64 or len(y) < 64 or not x.any() or not y.any():
        return 0.0, ratio
    size = 1 << (len(x) + len(y)).bit_length()
    c = np.fft.irfft(np.fft.rfft(x, size) * np.conj(np.fft.rfft(y, size)), size)
    best = max(c[:max_lag + 1].max(), c[-max_lag:].max())
    return float(best / np.sqrt((x * x).sum() * (y * y).sum())), ratio


def resample(samples, rate_from, rate_to):
    import numpy as np
    x = np.asarray(samples, float)
    n = int(round(len(x) * rate_to / rate_from))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)


def cmd_report(tsv=None):
    banks, events = collect()
    wavs = pc_wavs()
    rows = []
    print("== Banks per version")
    for v in SOURCES:
        bs = [b for (vv, _, _), b in banks.items() if vv == v]
        names = {s.name.upper() for b in bs for s in b.sounds}
        sums = [b.checksum_ok for b in bs if b.checksum_ok is not None]
        extra = f", checksum field right in {sum(sums)} of {len(sums)} banks" if sums else ""
        print(f"  {v}: {len(bs)} banks, {sum(b.count for b in bs)} entries, {len(names)} distinct names{extra}")
    names_by_version = {v: {s.name.upper() for (vv, _, _), b in banks.items() if vv == v for s in b.sounds}
                        for v in SOURCES}
    all_names = set().union(*names_by_version.values())
    for v, ns in names_by_version.items():
        if ns != names_by_version["ps1_eur"]:
            print(f"  {v} differs from ps1_eur: only in {v}: {sorted(ns - names_by_version['ps1_eur'])}, "
                  f"missing: {sorted(names_by_version['ps1_eur'] - ns)}")

    print("\n== PC WAV files that no bank names (the PC can never load them)")
    unused_wavs = sorted(set(wavs) - all_names)
    for n in unused_wavs:
        samples, rate, meta = read_pc_wav(os.path.join(PC_WAV, wavs[n]))
        print(f"  {wavs[n]:14s} {len(samples) / rate:6.2f} s  {meta.get('ICRD', ''):10s} {meta.get('ICMT', '')[:60]}")
        rows.append(("pc_wav_never_named", "win_iso", "", "", "", wavs[n], f"{len(samples) / rate:.2f} s"))
    print(f"  {len(unused_wavs)} of {len(wavs)} WAV files")

    print("\n== Names in the PC banks without a WAV file (silent on PC)")
    missing = defaultdict(list)
    for (v, lvl, set_no), b in banks.items():
        if v == "win_iso":
            for s in b.sounds:
                if s.name.upper() not in wavs:
                    missing[s.name].append(f"{lvl}/{set_no}")
    for n, where in sorted(missing.items()):
        print(f"  {n:16s} in {', '.join(where)}")
        rows.append(("pc_name_without_wav", "win_iso", "", "", "", n, " ".join(where)))
    print(f"  {len(missing)} names")

    print("\n== Role slots that hold a sound but that no PC code reads")
    unread = Counter()
    for (v, lvl, set_no), b in banks.items():
        if v == "win_iso":
            for i, num in enumerate(b.roles):
                if num and role_reader(2 * i)[0] is None and 2 * i not in PAIR_FLAGS:
                    unread[(2 * i, b.sounds[num - 1].name if num <= b.count else f"#{num}?")] += 1
    for (off, name), k in sorted(unread.items()):
        print(f"  slot 0x{off:02X}: {name} ({k} banks)")

    print("\n== Sounds in a bank that nothing plays (role table + animation events)")
    never = defaultdict(list)     # (version, name) -> [level/set]
    played = defaultdict(set)     # (version, name) -> {level/set}
    for (v, lvl, set_no), b in banks.items():
        ev = events[(v, lvl, set_no)]
        if ev is None:
            continue
        refs = bank_references(b, ev)
        for s in b.sounds:
            if s.num in refs:
                played[(v, s.name)].add(f"{lvl}/{set_no}")
            else:
                never[(v, s.name)].append(f"{lvl}/{set_no}")
    for v in EVENT_VERSIONS:
        dead = sorted(n for (vv, n) in never if vv == v and not played.get((v, n)))
        part = sorted(n for (vv, n) in never if vv == v and played.get((v, n)))
        print(f"  {v}: never played anywhere: {len(dead)}; played in some sets only: {len(part)}")
        if v == "win_iso":
            for n in dead:
                print(f"     never played: {n:16s} loaded in {', '.join(never[(v, n)])}")
                rows.append(("never_played", v, "", "", "", n, " ".join(never[(v, n)])))
            for n in part:
                rows.append(("played_in_some_sets_only", v, "", "", "",
                             n, "dead in " + " ".join(never[(v, n)]) + "; played in " + " ".join(sorted(played[(v, n)]))))

    print("\n== Bank differences between versions (names in order; reference ps1_eur)")
    keys = sorted({(lvl, s) for (_, lvl, s) in banks}, key=lambda t: (int(t[0][3:]), t[1]))
    for lvl, set_no in keys:
        ref = banks.get(("ps1_eur", lvl, set_no))
        for v in SOURCES:
            b = banks.get((v, lvl, set_no))
            if v == "ps1_eur" or b is None or ref is None:
                continue
            a_names, b_names = [s.name for s in ref.sounds], [s.name for s in b.sounds]
            if a_names == b_names and ref.roles == b.roles:
                continue
            added = [n for n in b_names if n not in a_names]
            removed = [n for n in a_names if n not in b_names]
            note = f"  {lvl}/{set_no} {v}: {len(b_names)} vs {len(a_names)} sounds"
            if added:
                note += f", only in {v}: {added}"
            if removed:
                note += f", only in ps1_eur: {removed}"
            if not added and not removed:
                note += ", same names" + (", other order" if a_names != b_names else "") + \
                        (", other role table" if ref.roles != b.roles else "")
            print(note)
            rows.append(("bank_differs", v, lvl, set_no, "", " ".join(added), " ".join(removed)))

    print("\n== Sample data per name across versions")
    datas = defaultdict(dict)          # name -> version -> set of data hashes
    rates = defaultdict(dict)
    for (v, lvl, set_no), b in banks.items():
        for s in b.sounds:
            if s.data is not None:
                datas[s.name.upper()].setdefault(v, set()).add(hashlib.blake2b(s.data, digest_size=8).hexdigest())
            rates[s.name.upper()].setdefault(v, set()).add(s.rate)
    for v in ("ps1_ger", "ps1_jpn", "ps1_usa"):
        same = diff = 0
        diffs = []
        for n, per in datas.items():
            if v in per and "ps1_eur" in per:
                if per[v] == per["ps1_eur"]:
                    same += 1
                else:
                    diff += 1
                    diffs.append(n)
        print(f"  {v} vs ps1_eur: {same} names identical, {diff} differ{': ' + ', '.join(sorted(diffs)[:40]) if diffs else ''}")
        for n in diffs:
            rows.append(("sample_differs_from_eur", v, "", "", "", n, ""))
    multi = sorted(n for n, per in datas.items() if any(len(h) > 1 for h in per.values()))
    print(f"  names whose data differs between banks of the same version: {multi}")

    print("\n== PC WAV versus PS1 Europe sample (same name)")
    stats = Counter()
    examples = []
    seen = set()
    for (v, lvl, set_no), b in sorted(banks.items()):
        if v != "ps1_eur":
            continue
        for s in b.sounds:
            n = s.name.upper()
            if n in seen or n not in wavs:
                continue
            seen.add(n)
            ps1, _, _ = decode_adpcm(s.data)
            pc, pc_rate, _ = read_pc_wav(os.path.join(PC_WAV, wavs[n]))
            ps1_at_pc_rate = ps1 if s.rate == pc_rate else resample(ps1, s.rate, pc_rate)
            corr, ratio = similarity(ps1_at_pc_rate, pc)
            kind = ("same" if corr > 0.95 else "similar" if corr > 0.6 else "different")
            stats[(s.rate, kind)] += 1
            examples.append((corr, n, s.rate, ratio))
            rows.append(("pc_vs_ps1", "win_iso", "", "", s.rate, n, f"corr {corr:.3f} len_ratio {ratio:.2f}"))
    for k, c in sorted(stats.items()):
        print(f"  PS1 rate {k[0]}: {k[1]:9s} {c}")
    examples.sort()
    print("  least alike:", ", ".join(f"{n} ({c:.2f}, {r} Hz, length x{q:.2f})" for c, n, r, q in examples[:15]))

    if tsv:
        with open(tsv, "w", encoding="utf-8", newline="\n") as f:
            f.write("check\tversion\tlevel\tset\trate\tname\tdetail\n")
            for r in rows:
                f.write("\t".join(str(x) for x in r) + "\n")
        print(f"\nwrote {tsv} ({len(rows)} rows)")


def cmd_export():
    """Decode every distinct PS1 sample, copy the PC WAVs, write the viewer index."""
    banks, events = collect()
    wavs = pc_wavs()
    os.makedirs(os.path.join(OUT, "ps1"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "pc"), exist_ok=True)
    sounds = {}                                       # NAME -> entry
    decoded = {}                                      # data hash -> (file, seconds, loops)

    def entry(name):
        return sounds.setdefault(name, {"name": name, "pc": None, "ps1": {}, "banks": []})

    for (v, lvl, set_no), b in sorted(banks.items(), key=lambda kv: (kv[0][0], int(kv[0][1][3:]), kv[0][2])):
        refs = bank_references(b, events[(v, lvl, set_no)])
        for s in b.sounds:
            e = entry(s.name.upper())
            why = refs.get(s.num, [])
            e["banks"].append({"version": v, "level": lvl, "set": set_no, "num": s.num, "rate": s.rate,
                               "refs": why, "played": (bool(why) if events[(v, lvl, set_no)] is not None else None)})
            if s.data is None:
                continue
            h = hashlib.blake2b(s.data, digest_size=8).hexdigest()
            if h not in decoded:
                samples, loop_start, loops = decode_adpcm(s.data)
                fn = f"ps1/{h}.wav"
                write_wav(os.path.join(OUT, fn), samples, s.rate)
                decoded[h] = (fn, round(len(samples) / s.rate, 3), loops, loop_start)
            fn, sec, loops, loop_start = decoded[h]
            e["ps1"].setdefault(v, [])
            if not any(x["file"] == fn for x in e["ps1"][v]):
                e["ps1"][v].append({"file": fn, "rate": s.rate, "seconds": sec, "loops": loops})
    eur = {}                                          # NAME -> (samples, rate) of the PS1 Europe sample
    for (v, lvl, set_no), b in banks.items():
        if v == "ps1_eur":
            for s in b.sounds:
                if s.name.upper() not in eur:
                    eur[s.name.upper()] = (decode_adpcm(s.data)[0], s.rate)
    for n, f in wavs.items():
        e = entry(n)
        dst = os.path.join(OUT, "pc", f)
        if not os.path.exists(dst):
            shutil.copyfile(os.path.join(PC_WAV, f), dst)
        samples, rate, meta = read_pc_wav(os.path.join(PC_WAV, f))
        e["pc"] = {"file": f"pc/{f}", "seconds": round(len(samples) / rate, 3), "rate": rate,
                   "created": meta.get("ICRD"), "software": meta.get("ISFT"), "comment": meta.get("ICMT")}
        if n in eur:
            x, r = eur[n]
            e["pc_vs_ps1"] = round(similarity(x if r == rate else resample(x, r, rate), samples)[0], 3)
    n64 = add_n64(entry, eur, wavs)
    bank_list = []
    for (v, lvl, set_no), b in sorted(banks.items(), key=lambda kv: (kv[0][0], int(kv[0][1][3:]), kv[0][2])):
        bank_list.append({"version": v, "level": lvl, "set": set_no, "count": b.count,
                          "names": [s.name.upper() for s in b.sounds],
                          "roles": [[f"0x{2 * i:02X}", num, role_reader(2 * i)[1]] for i, num in enumerate(b.roles) if num],
                          "events_read": events[(v, lvl, set_no)] is not None})
    index = {"sounds": sorted(sounds.values(), key=lambda e: e["name"]), "banks": bank_list}
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, separators=(",", ":"))
    print(f"wrote {OUT}: {len(decoded)} decoded PS1 samples, {len(wavs)} PC WAVs, {n64} N64 sounds, {len(sounds)} names")


def add_n64(entry, eur, wavs):
    """The N64's one global bank (n64_sound.py): one WAV per sound in n64/, its likeness to the PC
    and PS1 Europe recordings of the same name, the role slots of the N64 levels that name it and
    the songs that use it as an instrument. Returns the number of sounds (0 without the cartridge)."""
    try:
        import n64_music
        import n64_sound
        bank = n64_sound.Bank()
    except (OSError, ValueError):
        return 0
    os.makedirs(os.path.join(OUT, "n64"), exist_ok=True)
    users = n64_sound.role_users()
    music = defaultdict(list)
    for mod in n64_music.modules():
        for ins in mod.instruments:
            if ins["sound"] is not None:
                music[ins["sound"]].append(mod.name)
    for s in bank.sounds:
        x = s.decode()
        fn = f"n64/{s.num:03d}.wav"
        write_wav(os.path.join(OUT, fn), x, s.rate)
        n = {"file": fn, "num": s.num, "rate": s.rate, "seconds": round(len(x) / s.rate, 3), "loops": bool(s.loop),
             "roles": users.get(s.num, {}), "music": music.get(s.num, [])}
        key = s.name.upper()
        if key in wavs:
            y, r, _ = read_pc_wav(os.path.join(PC_WAV, wavs[key]))
            n["vs_pc"] = round(similarity(y if r == s.rate else resample(y, r, s.rate), x)[0], 3)
        if key in eur:
            y, r = eur[key]
            n["vs_ps1"] = round(similarity(y if r == s.rate else resample(y, r, s.rate), x)[0], 3)
        entry(key)["n64"] = n
    return len(bank.sounds)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list")
    p.add_argument("version", choices=sorted(SOURCES))
    p.add_argument("level", nargs="?")
    sub.add_parser("export")
    p = sub.add_parser("report")
    p.add_argument("--tsv")
    a = ap.parse_args()
    if a.cmd == "list":
        cmd_list(a.version, a.level)
    elif a.cmd == "export":
        cmd_export()
    else:
        cmd_report(a.tsv)


if __name__ == "__main__":
    main()
