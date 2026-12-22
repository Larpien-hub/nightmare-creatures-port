#!/usr/bin/env python3
"""
n64_sound.py - the N64 sound bank: 260 named samples (the sound effects and the music's instruments).

The N64 has one sound bank for the whole game (the PC and PS1 have one per level and player
character). Where its parts are (CONFIRMED: read from the program's sound set-up, RAM 0x8007B9A4
and 0x8007BA3C, and checked on every sound):

  ROM 0x09F2E0 (RAM 0x8009E6E0)   NAME TABLE in the program's data: 260 entries of 24 bytes
        +0x00 name, 16 bytes: the PC/PS1 sound names in upper case ("PASFEUI1", "SANSVIS2",
              "_TORCH" ...) and the music's instruments ("-STRING1", "BDRUM", "HARP" ...)
        +0x10 u16 always 0
        +0x12 u16 number of samples
        +0x14 u16 0 = plays once, 1 = loops (2 = loops, "__RAIN" only)
        +0x16 u16 sample rate: 8000, 11025, 22050 or 44100 (RAM 0x8007B964 returns it)
  ROM 0xF18E60   "N64 PtrTablesV2", copied to RAM whole (0xAEC0 bytes, up to the music):
        +0x14 "N64ST1.wbk"          the wave bank's file name
        +0x20 u32 number of sounds (260)
        +0x24 u32 offset of one byte per sound (all 0; start-up turns it into a float, probably a
                  fine-tuning: HYPOTHESIS)
        +0x28 u32 offset of one u32 per sound (all 0)
        +0x2C u32 offset of the POINTER TABLE: one u32 per sound, the offset of its wave record
        (offsets count from "N64 PtrTablesV2"; start-up adds the RAM address)
        wave record = libultra ALWaveTable: u32 offset of the data (from "N64 WaveTables"),
              u32 length in bytes, u8 type (0 = ADPCM), u8 flags, u32 offset of the loop (0 = none),
              u32 offset of the codebook, u32 0
        codebook = ALADPCMBook: u32 order (2), u32 number of predictors (4), then per predictor
              order x 8 s16 coefficients (scaled by 2048)
        loop = ALADPCMloop: u32 start, u32 end (samples), u32 count (0xFFFFFFFF = for ever),
              16 s16 decoder state at the loop start
  ROM 0xCE5EE0   "N64 WaveTables": the sample data, each sample 16-byte aligned

Start-up then builds one libultra ALSound (16 bytes) per sound: envelope, key map, wave record,
pan 0x40 (centre), volume 0x7F. So the N64 plays its sounds with Nintendo's standard sound player.

VADPCM (Nintendo's "ADPCM" sample type): 9-byte frames of 16 samples. Byte 0 = scale exponent
<< 4 | predictor number; 8 bytes = 16 signed 4-bit residuals, high nibble first, each times
2^exponent. Every 8 samples are predicted from the last `order` output samples and the earlier
residuals of the same 8 (the codebook "expanded" as in Nintendo's own decoder), divided by 2048
rounding down, plus the residual, kept within 16 bits. Every sample starts with one all-zero
frame (16 samples of silence the encoder added; the loop points count them): decode() drops it.
Check: the decoded sound effects equal the PC WAVs of the same name (similarity 1.00).

How the game uses the sounds (CONFIRMED in the code; see docs/formats/n64.md):
  * sound effects through the same imitation of the PS1 sound chip as the PC (24 voices, pitch
    0x1000 = 44,100 samples/s); RAM 0x8002A584 sets the rate flags from the name table (8000 Hz,
    11025 Hz, other) as the PC's GT_SetSoundFlags does;
  * each level's role table (the file after its texture-page names; tools/formats/n64_rom.py)
    holds sound number + 1;
  * the music (tools/formats/n64_music.py) uses the instruments "-STRING1" ... by number.

Usage:
  python -I tools/formats/n64_sound.py list                the 260 sounds: number, name, rate,
                                                           length, loop
  python -I tools/formats/n64_sound.py compare             each N64 sound against the PC WAV and
                                                           the PS1 sample of the same name (audio
                                                           similarity), and the names only one
                                                           side has
The viewer export (WAV files, game data: local only) is part of `lev_sound.py export`.
"""
import argparse
import array
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROM = os.path.join("originals", "media", "n64_usa", "Nightmare Creatures (USA).z64")
NAME_TABLE = 0x09F2E0
PTR_TABLES = 0xF18E60
WAVE_TABLES = 0xCE5EE0
LEAD_IN = 16            # every sample starts with one silent frame the encoder added; loop points count it


class Sound:
    def __init__(self, num, name, samples, loop_flag, rate, data, order, book, loop):
        self.num, self.name, self.samples, self.loop_flag, self.rate = num, name, samples, loop_flag, rate
        self.data, self.order, self.book, self.loop = data, order, book, loop   # loop: (start, end, count) or None

    def decode(self):
        """The 16-bit samples: without the encoder's silent first frame, cut to the length the
        name table gives."""
        return decode_vadpcm(self.data, self.order, self.book)[LEAD_IN:LEAD_IN + self.samples]

    def loop_points(self):
        """(start, end) of the loop in the decoded samples, or None."""
        return (self.loop[0] - LEAD_IN, self.loop[1] - LEAD_IN) if self.loop else None


class Bank:
    def __init__(self, path=ROM):
        rom = open(path, "rb").read()
        if rom[PTR_TABLES:PTR_TABLES + 15] != b"N64 PtrTablesV2" or rom[WAVE_TABLES:WAVE_TABLES + 14] != b"N64 WaveTables":
            raise ValueError("not the N64 (USA) cartridge this tool knows")
        count, _, _, ptr_off = struct.unpack_from(">4I", rom, PTR_TABLES + 0x20)
        ptrs = struct.unpack_from(f">{count}I", rom, PTR_TABLES + ptr_off)
        self.sounds = []
        for i, p in enumerate(ptrs):
            e = rom[NAME_TABLE + 24 * i:NAME_TABLE + 24 * i + 24]
            name = e[:16].split(b"\0")[0].decode("latin-1")
            _, samples, loop_flag, rate = struct.unpack_from(">4H", e, 16)
            base, length, kind, loop_off, book_off, _ = struct.unpack_from(">6I", rom, PTR_TABLES + p)
            if kind >> 24 != 0:
                raise ValueError(f"sound {i} {name}: wave type {kind >> 24}, only ADPCM (0) is known")
            order, npred = struct.unpack_from(">2I", rom, PTR_TABLES + book_off)
            book = struct.unpack_from(f">{order * 8 * npred}h", rom, PTR_TABLES + book_off + 8)
            loop = struct.unpack_from(">3I", rom, PTR_TABLES + loop_off) if loop_off else None
            data = rom[WAVE_TABLES + base:WAVE_TABLES + base + length]
            self.sounds.append(Sound(i, name, samples, loop_flag, rate, data, order, book, loop))
        self.by_name = {s.name: s for s in self.sounds}


def expand_book(order, book):
    """Nintendo's codebook expansion: per predictor, 8 rows (one per output sample) of order + 8
    coefficients, so each sample is computed from the history and the residuals directly."""
    npred = len(book) // (order * 8)
    out = []
    for p in range(npred):
        raw = book[p * order * 8:(p + 1) * order * 8]
        t = [[0] * (order + 8) for _ in range(8)]
        for j in range(order):
            for k in range(8):
                t[k][j] = raw[j * 8 + k]
        for k in range(1, 8):
            t[k][order] = t[k - 1][order - 1]
        t[0][order] = 2048
        for k in range(1, 8):
            for j in range(k, 8):
                t[j][k + order] = t[j - k][order]
        out.append(t)
    return out


def decode_vadpcm(data, order, book):
    """VADPCM bytes -> array of 16-bit samples (all frames)."""
    table = expand_book(order, book)
    out = array.array("h")
    hist = [0] * order                     # the last `order` output samples
    for f in range(0, len(data) - 8, 9):
        head = data[f]
        scale, coef = 1 << (head >> 4), table[head & 0x0F]
        ix = []
        for byte in data[f + 1:f + 9]:
            for nib in (byte >> 4, byte & 0x0F):
                ix.append((nib - 16 if nib > 7 else nib) * scale)
        for half in (0, 8):
            res = ix[half:half + 8]
            vec = hist + res
            outs = []
            for i in range(8):
                row = coef[i]
                acc = 0
                for j in range(order + i):
                    acc += row[j] * vec[j]
                v = (acc >> 11) + res[i]
                outs.append(-32768 if v < -32768 else 32767 if v > 32767 else v)
            out.extend(outs)
            hist = outs[8 - order:]
    return out


# ---------------------------------------------------------------- the levels' role tables

def level_roles():
    """(level, player character) -> 94 values of that level set's role file: every set (the
    hero Ignatius = 0, the second hero Nadia = 1, a "Play Monster" creature = its type) has its
    own, a 188-byte file in its file range. The N64's two extra sound numbers come first (where
    the PS1 .002 keeps its sound count), then the 92 role slots (byte offsets 0x00-0xB6 as in
    lev_sound.ROLES); every value = sound number + 1, 0 = none. (CONFIRMED: equal to PS1 Europe's
    role tables by name except the slots in docs/formats/n64-sound.md; the file is loaded at RAM
    0x800B3E98, the slots read at 0x800B3E9C + offset.)"""
    import n64_rom
    r = n64_rom.N64Rom()
    out = {}
    for lvl, e in sorted(r.levels().items()):
        for ch, first, last in e["sets"]:
            for n in range(first, last + 1):
                d = r.file(n)
                if len(d) == 188:
                    out[(lvl, ch)] = struct.unpack_from(">94H", d, 0)
                    break
    return out


def set_label(level, character):
    return f"MAP{level}" if character == 0 else f"MAP{level} ({'Nadia' if character == 1 else f'monster {character}'})"


def role_users():
    """sound number -> {slot label: [level set labels]}; slot labels "N64 +0" / "N64 +2" for the two
    extra words and "0x00" ... "0xB6" for the role slots."""
    users = {}
    for (lvl, ch), vals in level_roles().items():
        for i, v in enumerate(vals):
            if v:
                label = f"N64 +{2 * i}" if i < 2 else f"0x{2 * (i - 2):02X}"
                users.setdefault(v - 1, {}).setdefault(label, []).append(set_label(lvl, ch))
    return users


# ---------------------------------------------------------------- comparison with PC and PS1

def ps1_samples():
    """NAME -> (samples, rate) of the PS1 Europe samples (first bank that has the name)."""
    import lev_sound
    out = {}
    for lvl, set_no, path in lev_sound.bank_files("ps1_eur"):
        for s in lev_sound.Bank(path).sounds:
            if s.name.upper() not in out and s.data:
                out[s.name.upper()] = (lev_sound.decode_adpcm(s.data)[0], s.rate)
    return out


def match(bank=None):
    """[(sound, pc result, ps1 result)]: each result (similarity, length ratio, rate) or None.
    The other recording is resampled to the N64 sample's rate before comparing."""
    import lev_sound
    bank = bank or Bank()
    wavs = lev_sound.pc_wavs()
    ps1 = ps1_samples()
    rows = []
    for s in bank.sounds:
        x = s.decode()
        pc = ps = None
        key = s.name.upper()
        if key in wavs:
            y, r, _ = lev_sound.read_pc_wav(os.path.join(lev_sound.PC_WAV, wavs[key]))
            y = y if r == s.rate else lev_sound.resample(y, r, s.rate)
            pc = lev_sound.similarity(y, x) + (r,)
        if key in ps1:
            y, r = ps1[key]
            y = y if r == s.rate else lev_sound.resample(y, r, s.rate)
            ps = lev_sound.similarity(y, x) + (r,)
        rows.append((s, pc, ps))
    return rows, set(wavs) - set(bank.by_name), set(ps1) - set(bank.by_name)


def cmd_list():
    for s in Bank().sounds:
        loop = f"loop {s.loop[0]}-{s.loop[1]}" if s.loop else ""
        print(f"{s.num:3d}  {s.name:16s} {s.rate:5d} Hz  {s.samples / s.rate:6.2f} s  "
              f"flag {s.loop_flag}  {len(s.data):6d} bytes  {loop}")


def cmd_compare():
    rows, pc_only, ps1_only = match()
    fmt = lambda r: "-" if r is None else f"{r[0]:.2f} (x{r[1]:.2f}, {r[2]} Hz)"
    for s, pc, ps in rows:
        print(f"{s.num:3d}  {s.name:16s} {s.rate:5d} Hz  PC {fmt(pc):24s} PS1 {fmt(ps)}")
    print(f"\nnames only on the N64: {sorted(s.name for s, pc, ps in rows if pc is None and ps is None)}")
    print(f"PC WAVs the N64 lacks ({len(pc_only)}): {sorted(pc_only)}")
    print(f"PS1 Europe names the N64 lacks ({len(ps1_only)}): {sorted(ps1_only)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("list", "compare"))
    a = ap.parse_args()
    cmd_list() if a.command == "list" else cmd_compare()


if __name__ == "__main__":
    main()
