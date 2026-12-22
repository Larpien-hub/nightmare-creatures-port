#!/usr/bin/env python3
"""
audiomatch.py - compare the CD-audio of two disc images, track by track.

Question it answers: "Is the music on disc B the same recording as on disc A,
is it ripped cleanly, and are disc B's track boundaries in the right place?"

How it works
  1. Every track of disc A is located inside disc B by searching for an exact
     0.1-second piece of it (bit-identical audio = the same digital master).
  2. Once per second we search again for the next 0.1-second piece near the
     expected position and record the *lag* (in stereo frames, 1/44100 s).
       - one constant lag for the whole track  -> clean copy
       - lag wanders (e.g. -3..+4)              -> the ripping drive dropped /
         repeated samples ("jitter"): a non-accurate rip
       - piece not found at any lag             -> read error / different audio there
     "probes exact" below 100% with a constant lag usually means disc B has an
     edited (shortened / extended) version of the track.
  3. The space between songs on disc B is measured (length, loudest sample).
  4. Where the song really starts on disc B is compared with disc B's CUE.
  5. Tracks that are NOT found bit-exactly are compared by their loudness curve
     (one RMS value per 50 ms) with every track of disc B.  A high correlation
     (>= 0.8) suggests the same composition in a different master or mix; it is
     a hint (HYPOTHESIS), to be confirmed by listening.

Disc B's whole audio area is rebuilt straight from its BIN file(s) with the same
CUE parser as cdimage.py: stored pregaps (INDEX 00) are kept exactly as they
are, and a pregap the CUE marks as not stored (PREGAP) is filled with silence,
as Redump does.  So a stream offset converts linearly to a disc address.

Usage:
  python -I tools/disc/audiomatch.py A/disc_info.json B/disc_info.json
(both written by cdimage.py extract; WAVs are read from each audio/ folder)
"""
import json
import os
import sys
import wave

import numpy as np

SECTOR = 2352
FRAME = 4                       # bytes per stereo 16-bit frame
PIECE = 4410 * FRAME            # 0.1 s
SEARCH = 8000 * FRAME           # look +-8000 frames around the expected spot
HOP = 2205                      # 50 ms envelope resolution


def wav_bytes(path):
    with wave.open(path) as w:
        return w.readframes(w.getnframes())


def envelope(pcm):
    a = np.frombuffer(pcm[: len(pcm) // 4 * 4], dtype="<i2").astype(np.float32).reshape(-1, 2).mean(axis=1)
    n = len(a) // HOP
    return np.sqrt((a[: n * HOP].reshape(n, HOP) ** 2).mean(axis=1)) if n else np.zeros(1, np.float32)


def best_correlation(ea, eb):
    """Best normalised cross-correlation of two loudness curves at any time shift."""
    if len(ea) < 20 or len(eb) < 20:
        return 0.0, 0.0
    a = (ea - ea.mean()) / (ea.std() + 1e-9)
    b = (eb - eb.mean()) / (eb.std() + 1e-9)
    n = len(a) + len(b) - 1
    size = 1 << (n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(a, size) * np.conj(np.fft.rfft(b, size)), size)
    k = int(np.argmax(c))
    lag = k if k < size // 2 else k - size
    overlap = min(len(a), len(b))
    return float(c[k] / overlap), lag * HOP / 44100.0


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # our own tools/disc folder
    import cdimage

    a = json.load(open(sys.argv[1], encoding="utf-8"))
    b = json.load(open(sys.argv[2], encoding="utf-8"))
    adir, bdir = (os.path.dirname(os.path.abspath(p)) for p in sys.argv[1:3])
    btr = [t for t in b["tracks"] if "wav" in t]
    benv = {t["track"]: envelope(wav_bytes(os.path.join(bdir, t["wav"]))) for t in btr}

    # disc B's audio area, exactly as on the disc (pregaps included)
    audio = [t for t in cdimage.parse_cue(b["cue"]) if t.is_audio]
    area_lba = audio[0].lba - audio[0].pregap - audio[0].pregap_not_in_file
    parts = []
    for t in audio:
        parts.append(bytes(t.pregap_not_in_file * SECTOR))
        with open(t.binfile, "rb") as fh:
            fh.seek(t.file_start * SECTOR)
            parts.append(fh.read((t.file_end - t.file_start) * SECTOR))
    stream = b"".join(parts)

    def to_lba(pos):
        return area_lba + pos / SECTOR

    print("A trk |  seconds | probes exact | lag range (frames) | real start vs B cue (sectors) | gap before (sectors, peak)")
    cursor, prev_end_lba, prev_end_pos = 0, None, None
    for t in a["tracks"]:
        if "wav" not in t or t["audio"].get("silent"):
            continue
        pcm = wav_bytes(os.path.join(adir, t["wav"]))
        base = None
        for k in range(0, len(pcm) - PIECE, 44100 * FRAME):       # anchor on the first exact piece
            p = stream.find(pcm[k:k + PIECE], cursor)
            if p >= 0:
                base = p - k
                break
        if base is None:
            ea = envelope(pcm)
            best = max(((best_correlation(ea, benv[x["track"]]), x["track"]) for x in btr), key=lambda r: r[0][0])
            (corr, lag_s), bt = best
            verdict = "same piece, other master/mix? (HYPOTHESIS)" if corr >= 0.8 else "different music"
            print(f"T{t['track']:02d}   | {t['audio']['seconds']:8.2f} | not bit-identical; loudness curve best matches "
                  f"B T{bt:02d} (r={corr:.2f}, shift {lag_s:+.1f} s): {verdict}")
            continue
        lags, probes = [], 0
        for k in range(0, len(pcm) - PIECE, 44100 * FRAME):
            probes += 1
            exp = base + k
            p = stream.find(pcm[k:k + PIECE], max(exp - SEARCH, 0), exp + SEARCH + PIECE)
            if p >= 0:
                lags.append((p - exp) // FRAME)
        start_lba = to_lba(max(base, 0))
        same = next((x for x in btr if x["track"] == t["track"]), None)
        cue = f"{start_lba - same['lba']:+9.2f}" if same else "   (none)"
        gap = ""
        if prev_end_lba is not None:
            if base >= prev_end_pos:
                lo, hi = prev_end_pos - prev_end_pos % 2, base - base % 2
                g = np.frombuffer(stream[lo:hi], dtype="<i2")
                gap = f"{start_lba - prev_end_lba:7.1f}, peak {int(np.abs(g.astype(np.int32)).max()) if len(g) else 0}"
            else:
                gap = "  (previous song is shorter/edited on disc B)"
        lag_txt = f"{min(lags):+d}..{max(lags):+d}" if lags else "-"
        drift = "" if len(set(lags)) <= 1 else "  JITTER"
        print(f"T{t['track']:02d}   | {t['audio']['seconds']:8.2f} | {len(lags):4d}/{probes:<4d}   | {lag_txt:>10}{drift:<8}| {cue:>29} | {gap}")
        cursor = prev_end_pos = base + len(pcm)
        prev_end_lba = start_lba + len(pcm) / SECTOR


if __name__ == "__main__":
    main()
