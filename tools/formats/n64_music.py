#!/usr/bin/env python3
"""
n64_music.py - the N64 music: nine tracker modules ("U_XM"), turned back into FastTracker 2 XM files.

The N64 cartridge has no CD audio, so its music is nine tracker songs that play the instruments of
the global sound bank (tools/formats/n64_sound.py). Their names are those of the PS1/PC CD tracks
(GOTHIK1-5, BOSS1-4): the same compositions as tracker files. Kalisto's converter kept FastTracker
2's XM structure, removed the sample data and the instrument envelopes, and stored the rest in a
compact big-endian form. (CONFIRMED: read from the loader at RAM 0x8006B850 and the player's note
code at RAM 0x8006BE60 / 0x8006BDE4, and checked on all nine modules: every table ends where the
next begins.)

Where the modules are: ROM 0xF23D20-0xF5E9F0, right after the sound bank's PtrTables. The loader
picks one by track number from nine cartridge addresses (RAM 0x8006B87C on); a number of 9 or
more plays track 0:
  0 GOTHIK1B  1 GOTHIK2B  2 GOTHIK3B  3 GOTHIK4B  4 BONUS  5 BOSS1  6 BOSS2  7 BOSS3  8 BOSS4
(the game's own names: "Creatures 1" ... "Creatures 5", "Creatures Boss 1" ... "4").

Module (offsets from its start, big-endian):
  +0x00  20 bytes  "U_XM" + file name ("U_XMGOTHIK1B.XM"); the loader checks the "U_XM"
  +0x14  u8   song length (number of orders)      +0x15  u8  restart position
  +0x16  u8   0 (the player keeps the row there)   +0x17  u8  speed (ticks per row)
  +0x18  u8   rows per pattern (64)                +0x19  u8  number of instruments
  +0x1A  u8   number of channels (8 or 10)         +0x1B  u8  number of patterns
  +0x1C  u32  number of TRACKS                     +0x20  u16 BPM
  +0x28  u32  offset of the order list (one byte per order: a pattern number)
  +0x2C  u32  offset of the pattern table: per pattern one byte per channel = the track it plays
              (patterns share identical channel columns: tracks are stored once)
  +0x30  u32  offset of the tracks: each = rows x 6-byte cells, stored uncompressed (left in the
              cartridge; the player copies one pattern's worth at a time)
  +0x38  u32  offset of the instruments: 30 bytes each

Cell (6 bytes):
  0 note: 0 = none, 1-95 = the XM note - 1, 96 = key off (the player clears the channel's
    instrument and volume)
  1 instrument (1-based, 0 = none)
  2-3 the XM VOLUME COLUMN written as an effect (type, parameter): 0C = set volume, 0A = volume
    slide, 0E Ax / Bx = fine volume slide up / down, 08 = set panning (multiples of 16)
  4-5 the XM EFFECT column (type, parameter): seen 1, 2, 3 (portamento), 7 (tremolo), A (volume
    slide), B (position jump), C (set volume)

Instrument (30 bytes) = the XM sample header without sample data:
  +0x00 u8  type (0x10 = 16-bit, + 1 = forward loop)   +0x01 u8 volume (0-64)
  +0x02 u16 length in bytes  +0x04 u16 loop start  +0x06 u16 loop end (bytes; only the low 16 bits)
  +0x08 u16 the sound-bank number + 1 (0 = empty slot)
  +0x0A u16 finetune + 128 (0x80 = 0)   +0x0C u8 panning (0x80 = centre)   +0x0D s8 relative note
  +0x0E 16 bytes name ("-STRING1.WAV")
  The bank's loop points are those + 16 samples (the encoder's silent first frame); they are the
  ones the cartridge plays and the ones this tool writes (they also hold the bits the 16-bit
  fields lost, e.g. "-FLUTE": 43,372 samples).

Pitch (CONFIRMED in the player): period = 7680 - (note + relative note) x 64 - finetune / 2
(FastTracker 2's linear frequency table), turned with a table of 768 values 16726 x 2^(i/768)
(RAM 0x8009A8A4) into a pitch for the imitated PS1 sound chip = frequency x 4096 / 44100 with
frequency = 8363 x 2^((note - 48) / 12), note as stored. So a stored note n sounds like XM note
n + 1 (C-4 = 49 = 8363 Hz) and the samples' rates in the bank take no part.

What the conversion cannot restore: the XM instruments' envelopes, fade-outs and vibrato (the
converter dropped them; the cartridge plays without them too).

Usage:
  python -I tools/formats/n64_music.py list       the nine modules: speed, BPM, channels, patterns,
                                                  length, instruments
  python -I tools/formats/n64_music.py export     write work/n64_usa/music/<NAME>.xm, render each with
                                                  ffmpeg's libopenmpt to work/viewers/music/n64/<NAME>.ogg,
                                                  copy the PS1 Europe CD tracks of the same names to
                                                  work/viewers/music/cd/, run the check below, write
                                                  work/viewers/music/index.json (viewer:
                                                  tools/viewers/music.html; all game data: local only)
  python -I tools/formats/n64_music.py compare    only the check: each rendering against the CD track of
                                                  the same name (pitch-class profile, absolute pitch,
                                                  tuning in cents); needs the CD audio extracted by
                                                  tools/disc/cdimage.py to work/ps1_eur/disc/audio/
"""
import argparse
import array
import json
import os
import struct
import subprocess
import sys
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n64_sound  # noqa: E402

MODULES = (0xF23D20, 0xF2C480, 0xF366C0, 0xF3EE00, 0xF48380, 0xF496A0, 0xF4E960, 0xF543A0, 0xF57CA0)
MODULES_END = 0xF5E9F0
GAME_NAMES = ("Creatures 1", "Creatures 2", "Creatures 3", "Creatures 4", "Creatures 5",
              "Creatures Boss 1", "Creatures Boss 2", "Creatures Boss 3", "Creatures Boss 4")
CD_TRACK = {"GOTHIK1B": 2, "GOTHIK2B": 3, "GOTHIK3B": 4, "GOTHIK4B": 5, "BONUS": 6,
            "BOSS1": 7, "BOSS2": 8, "BOSS3": 9, "BOSS4": 10}       # PS1 Europe: GOTHIK1-5, BOSS1-4
XM_OUT = os.path.join("work", "n64_usa", "music")
VIEW_OUT = os.path.join("work", "viewers", "music", "n64")
CD_AUDIO = os.path.join("work", "ps1_eur", "disc", "audio")


class Module:
    def __init__(self, rom, start, end):
        h = rom[start:start + 0x40]
        if h[:4] != b"U_XM":
            raise ValueError(f"no U_XM module at 0x{start:X}")
        self.file_name = h[4:20].split(b"\0")[0].decode("latin-1")          # "GOTHIK1B.XM"
        self.name = self.file_name.rsplit(".", 1)[0]
        (self.length, self.restart, _, self.speed, self.rows, self.n_instruments,
         self.channels, self.n_patterns) = h[0x14:0x1C]
        self.n_tracks, self.bpm = struct.unpack_from(">IH", h, 0x1C)
        orders, patterns, tracks, _, instruments = struct.unpack_from(">5I", h, 0x28)
        self.start, self.size = start, end - start
        self.orders = list(rom[start + orders:start + orders + self.length])
        p = rom[start + patterns:start + patterns + self.n_patterns * self.channels]
        self.patterns = [list(p[i * self.channels:(i + 1) * self.channels]) for i in range(self.n_patterns)]
        size = self.rows * 6
        self.tracks = [rom[start + tracks + t * size:start + tracks + (t + 1) * size] for t in range(self.n_tracks)]
        self.end_of_data = tracks + self.n_tracks * size
        self.instruments = []
        for k in range(self.n_instruments):
            r = rom[start + instruments + 30 * k:start + instruments + 30 * k + 30]
            kind, volume, length, loop_start, loop_end, sound, finetune = struct.unpack_from(">BBHHHHH", r, 0)
            self.instruments.append({"type": kind, "volume": volume, "length": length, "loop_start": loop_start,
                                     "loop_end": loop_end, "sound": sound - 1 if sound else None,
                                     "finetune": finetune - 128, "panning": r[12], "relative_note": struct.unpack("b", r[13:14])[0],
                                     "name": r[14:30].split(b"\0")[0].decode("latin-1")})

    def seconds(self):
        """Playing time of one pass through the orders at the header's speed and BPM, with
        FastTracker 2's tick of 2.5 / BPM seconds (the songs change neither speed nor tempo and
        break no pattern; BOSS4's last row jumps back to order 1)."""
        return self.length * self.rows * self.speed * 2.5 / self.bpm


def modules(rom=None):
    rom = rom or open(n64_sound.ROM, "rb").read()
    ends = MODULES[1:] + (MODULES_END,)
    return [Module(rom, s, e) for s, e in zip(MODULES, ends)]


# ---------------------------------------------------------------- back to FastTracker 2 XM

def volume_column(kind, param):
    """The cell's first effect slot back as an XM volume-column byte."""
    if kind == 0 and param == 0:
        return 0
    if kind == 0x0C:
        return 0x10 + min(param, 64)
    if kind == 0x0A:
        return 0x70 + (param >> 4) if param >> 4 else 0x60 + (param & 0x0F)
    if kind == 0x0E and param >> 4 in (0xA, 0xB):
        return (0x90 if param >> 4 == 0xA else 0x80) + (param & 0x0F)
    if kind == 0x08:
        return 0xC0 + (param >> 4)
    raise ValueError(f"volume command {kind:X}{param:02X} has no XM volume-column form")


def xm_cell(cell):
    note, ins, vk, vp, fx, fp = cell
    xm_note = 97 if note == 96 else note + 1 if note else 0
    vol = volume_column(vk, vp)
    flags, data = 0x80, bytearray()
    for bit, value, present in ((1, xm_note, xm_note), (2, ins, ins), (4, vol, vol), (8, fx, fx or fp), (16, fp, fp)):
        if present:
            flags |= bit
            data.append(value)
    return bytes([flags]) + bytes(data)


def xm_bytes(mod, bank):
    """The module as a FastTracker 2 XM file (version 1.04, linear frequency table)."""
    out = bytearray(b"Extended Module: ")
    out += mod.name.encode("latin-1")[:20].ljust(20, b"\0") + b"\x1a" + b"n64_music.py".ljust(20, b"\0")
    out += struct.pack("<HI8H", 0x0104, 276, mod.length, mod.restart, mod.channels, mod.n_patterns,
                       mod.n_instruments, 1, mod.speed, mod.bpm)
    out += bytes(mod.orders).ljust(256, b"\0")
    for tracks in mod.patterns:
        packed = bytearray()
        for row in range(mod.rows):
            for t in tracks:
                packed += xm_cell(mod.tracks[t][row * 6:row * 6 + 6])
        out += struct.pack("<IBHH", 9, 0, mod.rows, len(packed)) + packed
    for ins in mod.instruments:
        name = ins["name"].encode("latin-1")[:22].ljust(22, b"\0")
        if ins["sound"] is None:
            out += struct.pack("<I22sBH", 29, name, 0, 0)
            continue
        s = bank.sounds[ins["sound"]]
        samples = s.decode()
        loop = s.loop_points() if ins["type"] & 3 else None
        if ins["type"] & 3 and loop is None:            # (not the case in these songs)
            loop = (ins["loop_start"] // 2, ins["loop_end"] // 2)
        if loop:
            loop = (max(0, loop[0]), min(len(samples), loop[1]))
        # size, name, type, 1 sample, sample-header size, note->sample map (96), volume and panning
        # envelopes (2 x 48), their 10 settings, vibrato (4), fade-out (u16), reserved (22)
        head = struct.pack("<I22sBHI", 263, name, 0, 1, 40) + bytes(96) + bytes(96) + bytes(10) + bytes(4)
        head += struct.pack("<H", 0) + bytes(22)
        assert len(head) == 263
        sample = struct.pack("<III", 2 * len(samples), 2 * loop[0] if loop else 0, 2 * (loop[1] - loop[0]) if loop else 0)
        sample += struct.pack("<BbBBbB22s", ins["volume"], ins["finetune"], 0x10 | (1 if loop else 0),
                              ins["panning"], ins["relative_note"], 0, s.name.encode("latin-1")[:22].ljust(22, b"\0"))
        delta, prev = array.array("h"), 0
        for v in samples:
            delta.append(((v - prev + 32768) & 0xFFFF) - 32768)
            prev = v
        if sys.byteorder == "big":
            delta.byteswap()
        out += head + sample + delta.tobytes()
    return bytes(out)


def render(xm_path, out_path, extra=()):
    """Play the XM with ffmpeg's libopenmpt (one pass, no repeat) into out_path."""
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "libopenmpt", "-i", xm_path, *extra, out_path]
    subprocess.run(cmd, check=True)


# ---------------------------------------------------------------- pitch check against the CD

def read_wav_mono(path, rate=22050):
    import numpy as np
    with wave.open(path, "rb") as w:
        n, ch, r = w.getnframes(), w.getnchannels(), w.getframerate()
        x = np.frombuffer(w.readframes(n), dtype="<i2").astype(float)
    x = x.reshape(-1, ch).mean(axis=1)
    if r != rate:
        x = np.interp(np.arange(0, len(x), r / rate), np.arange(len(x)), x)
    return x


def pitch_profile(x, rate=22050):
    """(pitch-class profile: 12 values from C, tuning offset in cents from A = 440 Hz) from the
    strongest spectral peaks of 4096-sample frames between 65 Hz and 2 kHz."""
    import numpy as np
    n, hop = 4096, 2048
    win = np.hanning(n)
    freqs = np.fft.rfftfreq(n, 1 / rate)
    band = (freqs > 65) & (freqs < 2000)
    prof, cents = np.zeros(12), []
    for i in range(0, len(x) - n, hop):
        mag = np.abs(np.fft.rfft(x[i:i + n] * win))
        m = mag.copy()
        m[~band] = 0
        peaks = np.where((m[1:-1] > m[:-2]) & (m[1:-1] > m[2:]) & (m[1:-1] > m.max() * 0.2))[0] + 1
        for k in peaks:
            a, b, c = np.log(mag[k - 1:k + 2] + 1e-9)
            off = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) else 0.0          # parabolic peak position
            if not -0.5 <= off <= 0.5:
                continue
            f = (k + off) * rate / n
            semis = 12 * np.log2(f / 440.0)
            prof[int(round(semis)) % 12] += mag[k]
            cents.append(((semis - round(semis)) * 100, mag[k]))
    prof = np.roll(prof, -3)                       # index 0 = C (A was 0)
    if cents:
        c, w = np.array(cents).T
        ang = np.angle((w * np.exp(2j * np.pi * c / 100)).sum()) * 100 / (2 * np.pi)
    else:
        ang = 0.0
    return prof / (prof.sum() or 1), float(ang)


def semitone_histogram(x, rate=22050):
    """Spectral energy per absolute semitone (0 = C0) from every 4th 4096-sample frame, 40 Hz-4 kHz."""
    import numpy as np
    n, hop = 4096, 2048
    win, freqs = np.hanning(n), np.fft.rfftfreq(n, 1 / rate)
    ok = (freqs > 40) & (freqs < 4000)
    idx = np.clip(np.round(12 * np.log2(freqs[ok] / 16.352)).astype(int), 0, 119)
    h = np.zeros(120)
    for i in range(0, len(x) - n, hop * 4):
        np.add.at(h, idx, np.abs(np.fft.rfft(x[i:i + n] * win))[ok] ** 2)
    return h / (h.sum() or 1)


def check(xm_path, cd_path):
    """Compare a rendering of the XM with a CD recording of the same song: the transposition
    that best matches their pitch-class profiles (and the profiles' correlation there and
    unmoved), the best shift of their absolute-pitch histograms within two octaves (an octave
    error would show here), and each one's tuning in cents from A = 440 Hz."""
    import numpy as np
    tmp = xm_path[:-3] + "_check.wav"
    render(xm_path, tmp, ("-ac", "1", "-ar", "22050"))
    x = read_wav_mono(tmp)
    os.remove(tmp)
    y = read_wav_mono(cd_path)
    (a, ta), (b, tb) = pitch_profile(x), pitch_profile(y)
    corr = [float(np.corrcoef(np.roll(a, k), b)[0, 1]) for k in range(12)]
    best = int(np.argmax(corr))
    ha, hb = semitone_histogram(x), semitone_histogram(y)
    absolute = {k: float(np.corrcoef(np.roll(ha, k), hb)[0, 1]) for k in range(-24, 25)}
    abest = max(absolute, key=absolute.get)
    names = "C C# D D# E F F# G G# A A# B".split()
    return {"shift": best if best <= 6 else best - 12, "r": round(corr[best], 2), "r_unmoved": round(corr[0], 2),
            "absolute_shift": abest, "absolute_r": round(absolute[abest], 2),
            "tuning_n64": round(ta), "tuning_cd": round(tb),
            "n64_strongest": [names[i] for i in np.argsort(a)[::-1][:3]],
            "cd_strongest": [names[i] for i in np.argsort(b)[::-1][:3]],
            "render_seconds": round(len(x) / 22050, 1), "cd_seconds": round(len(y) / 22050, 1)}


def describe(name, c):
    return (f"{name:9s} vs CD track: best match when the N64 is moved {c['shift']:+d} semitones (r = {c['r']:.2f}; "
            f"unmoved r = {c['r_unmoved']:.2f}); absolute pitch best at {c['absolute_shift']:+d} (r = {c['absolute_r']:.2f}); "
            f"tuning N64 {c['tuning_n64']:+d} cents, CD {c['tuning_cd']:+d} cents; strongest pitch classes "
            f"N64 {', '.join(c['n64_strongest'])}, CD {', '.join(c['cd_strongest'])}; "
            f"{c['render_seconds']:.0f} s against {c['cd_seconds']:.0f} s")


def write_xm(mod, bank):
    os.makedirs(XM_OUT, exist_ok=True)
    path = os.path.join(XM_OUT, mod.name + ".xm")
    open(path, "wb").write(xm_bytes(mod, bank))
    return path


def cd_path(mod):
    return os.path.join(CD_AUDIO, f"track{CD_TRACK[mod.name]:02d}.wav")


def cmd_compare():
    bank = n64_sound.Bank()
    for mod in modules():
        print(describe(mod.name, check(write_xm(mod, bank), cd_path(mod))))


def cmd_list():
    for i, mod in enumerate(modules()):
        used = sorted({t for p in mod.orders for t in mod.patterns[p]})
        m, s = divmod(round(mod.seconds()), 60)
        print(f"track {i} {mod.name:9s} ({GAME_NAMES[i]}): speed {mod.speed}, BPM {mod.bpm}, {mod.channels} channels, "
              f"{mod.length} orders of {mod.n_patterns} patterns, {mod.n_tracks} tracks ({len(used)} played), "
              f"{sum(1 for x in mod.instruments if x['sound'] is not None)}/{mod.n_instruments} instruments, "
              f"one pass {m}:{s:02d}, {mod.size - mod.end_of_data} bytes after the tracks")
        print("    instruments:", ", ".join(x["name"] for x in mod.instruments if x["sound"] is not None))


def cmd_export():
    os.makedirs(VIEW_OUT, exist_ok=True)
    cd_out = os.path.join(os.path.dirname(VIEW_OUT), "cd")
    os.makedirs(cd_out, exist_ok=True)
    bank = n64_sound.Bank()
    index = []
    for i, mod in enumerate(modules()):
        xm = write_xm(mod, bank)
        render(xm, os.path.join(VIEW_OUT, mod.name + ".ogg"), ("-c:a", "libvorbis", "-q:a", "6"))
        cd = cd_path(mod)
        cd_ogg = os.path.join(cd_out, f"track{CD_TRACK[mod.name]:02d}.ogg")
        if not os.path.exists(cd_ogg):
            subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", cd, "-c:a", "libvorbis",
                            "-q:a", "6", cd_ogg], check=True)
        c = check(xm, cd)
        index.append({"track": i, "name": mod.name, "game_name": GAME_NAMES[i], "file": f"n64/{mod.name}.ogg",
                      "cd_file": f"cd/track{CD_TRACK[mod.name]:02d}.ogg", "cd_track": CD_TRACK[mod.name],
                      "speed": mod.speed, "bpm": mod.bpm, "channels": mod.channels, "orders": mod.length,
                      "patterns": mod.n_patterns, "tracks": mod.n_tracks, "seconds": round(mod.seconds(), 1),
                      "instruments": [x["name"] for x in mod.instruments if x["sound"] is not None], "check": c})
        print(describe(mod.name, c))
    with open(os.path.join(os.path.dirname(VIEW_OUT), "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1)
    print(f"wrote {XM_OUT} (XM files) and {os.path.dirname(VIEW_OUT)} (N64 renderings, CD copies, index.json)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("list", "export", "compare"))
    a = ap.parse_args()
    {"list": cmd_list, "export": cmd_export, "compare": cmd_compare}[a.command]()


if __name__ == "__main__":
    main()
