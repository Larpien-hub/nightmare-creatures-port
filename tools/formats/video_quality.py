#!/usr/bin/env python3
"""
video_quality.py - measure how good each version's videos look and sound, on the same frames.

Why
---
Phase 2 asks which version's cutscenes are best. The PC and the PS1 carry the same footage in two
different codecs (docs/formats/videos.md):
  * PC "CRH" (Kalisto's own): three 5-bit picture planes, stored exactly after that rounding (runs
    and copies); per 20 x 20 block one colour channel is stored and the other two are predicted
    from it with stored corrections; shown in 15/16-bit colour after a table that lowers the
    saturation to 0.8; sound 22,050 Hz stereo in a 2:1 delta code.
  * PS1 "STR" (Sony's MDEC): a JPEG-like transform code on 16 x 16 macroblocks, colour at half
    resolution, decoded and shown in 24-bit colour (every player calls DecDCTin with mode 3:
    docs/formats/videos.md); sound XA ADPCM, 18,900 Hz stereo.
There is no original master to measure against. So each version is measured on its own, on
frames that show the same picture in both versions, and the two versions are compared.

How frames are matched
----------------------
Each frame of version A is paired with the most similar frame anywhere in version B: the
correlation of their 40 x 30 brightness fingerprints (written by tools/formats/video.py) after
removing each fingerprint's mean and contrast. Correlation, not a plain difference, because the
versions are graded differently (Japan's intro is much brighter than the USA's: a difference test
finds almost no matches). Pairs need a correlation above 0.95 and some contrast in both frames
(flat or black frames match anything). Japan's intro carries burned-in subtitles, so that pair is
matched and measured on the top 160 rows only, and only its cinematic part (from frame 136; its
frames 3021-4147 are USA frames 135-1260). Japan's illustrated prologue has no counterpart; it is
measured on its own (`SOLO`).

What is measured (per frame; the tables show the median over the matched frames)
--------------------------------------------------------------------------------
  levels   distinct values per colour channel, mean of R, G, B (the PC can have at most 32)
  black    1st percentile of the brightness (0..255)   mid   median brightness   mean   mean
  white    99th percentile of the brightness
  colour   mean colour strength: distance from grey in YCbCr (0..~180)
  blocks8  mean brightness jump across the 8-pixel grid of the MDEC's transform blocks, divided by
           the mean jump elsewhere (1.00 = no block edges; above ~1.1 the grid starts to show).
           Every 40th line is left out: there the PC's 20 x 20 blocks meet the 8-pixel grid
  blocks20 the same for the PC's 20 x 20 colour blocks, on the colour channels (Cb, Cr). Compared
           with even pixel positions only, and leaving out every 16th line: the PS1 stores colour
           for 2 x 2 pixels (no colour change at odd positions) in 16 x 16 macroblocks
  detail   mean brightness gradient |dx| + |dy| (sharpness and noise together)
  fine     RMS of the brightness minus its 3 x 3 average (the finest detail, or grain)
  apart    PSNR in dB between the two versions' brightness on the same frame (higher = more alike;
           99 = identical). A different grade alone lowers it.
  shift    mean brightness of A minus B on the same frame
Plus the brightness at the 10/25/50/75/90/99th percentiles (the "grade") and a "tone" figure: the
gamma g that best turns A's percentiles 25..90 into B's (B = 255 (A / 255)^g; 1 = same grade,
above 1 = B darker in the mid-tones), given only when both have the same black level. For the PS1 the tool
also lists the quantiser of each frame (from the sector headers: 1 = the finest MDEC setting).
Sound: level (RMS dBFS), peak, clipped samples, noise floor (5th percentile of 50 ms windows),
bandwidth (frequency below which 99 % of the energy lies), share of energy above 9 kHz (the PS1's
18,900 Hz rate stops at 9,450 Hz); for the PC also how often its delta code takes the coarse step
(a step of 512, where a sample can be off by up to 256) and whether any sample wraps around.

Usage (project root):
  .venv\\Scripts\\python.exe -I tools\\formats\\video_quality.py stats
  .venv\\Scripts\\python.exe -I tools\\formats\\video_quality.py pictures [--samples N]
  .venv\\Scripts\\python.exe -I tools\\formats\\video_quality.py sound
  .venv\\Scripts\\python.exe -I tools\\formats\\video_quality.py stills [--per-video N]
`pictures` and `sound` print tables and write JSON to work/viewers/videos/quality/; `stills` writes
PNG frames there for the viewer tools/viewers/video_quality.html (served by tools/viewers/serve.py:
http://127.0.0.1:8765/video_quality.html). Needs ffmpeg and the fingerprints from
`video.py export`. Everything written is game data and stays in work/ (never published).

PC display colours (`pc_display`): CINE_ModifyRGB converts each 6-bit colour to the HSI model,
multiplies the saturation by 0.8 (constant 0.8 at 0x4B41D8, factor 1/63 at 0x4B41E0) and converts
back (CONFIRMED as code). At a fixed hue and intensity that moves each channel 20 % of the way to
the mean of the three. The game's rounding (x87 arithmetic, truncation) is not reproduced exactly:
the model here truncates once (HYPOTHESIS: the real table may differ by one step on some colours).

Limits: the PS1 frames come from ffmpeg's MDEC decoder (its inverse transform is not bit-exact
with the console's chip; differences are far below one level) and are converted to RGB here with
the MDEC's coefficients and nearest-pixel colour (as the chip does). The TV picture, the PC's
stretch to 640 x 480 and the monitor are not part of these numbers.
"""
import argparse
import json
import os
import struct
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import video  # noqa: E402  (CRH decoder, fingerprints, file list)

OUT = os.path.join(video.OUT, "quality")
W, H = 320, 240
# Pairs measured; A is matched onto B. rows: measure only the top rows; a_from: first frame of A.
PAIRS = [
    {"video": "logo", "a": "win_iso", "b": "ps1_usa"},
    {"video": "intro", "a": "win_iso", "b": "ps1_usa"},
    {"video": "ending", "a": "win_iso", "b": "ps1_usa"},
    {"video": "gameover", "a": "win_iso", "b": "ps1_usa"},
    {"video": "intro", "a": "ps1_jpn", "b": "ps1_usa", "rows": 160, "a_from": 136,
     "note": "Japan's cinematic part, top 160 rows (above the burned-in subtitles)"},
    {"video": "ending", "a": "ps1_jpn", "b": "ps1_usa"},
]
# Footage of one version only: measured on its own (frames from..to-1, top rows).
SOLO = [{"video": "intro", "a": "ps1_jpn", "from": 136, "to": 3021, "rows": 160,
         "note": "Japan's illustrated prologue and its fades, top 160 rows (above the captions)"}]
NAMES = {"win_iso": "PC", "ps1_usa": "PS1 USA", "ps1_eur": "PS1 Europe", "ps1_ger": "PS1 Germany",
         "ps1_jpn": "PS1 Japan"}
COLS = ["levels", "black", "mid", "mean", "white", "colour", "blocks8", "blocks20", "detail", "fine"]
PCT = [10, 25, 50, 75, 90, 99]


def clean(obj):
    """The same data with NaN replaced by None, so that the JSON is valid for browsers."""
    if isinstance(obj, float):
        return None if obj != obj else obj
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    return obj


def path_of(version, key):
    for v, k, p in video.video_files():
        if v == version and k == key:
            return p
    return None


# ---------------------------------------------------------------- per-frame data statistics

def str_frame_info(path):
    """[(quantiser, bytes)] per frame of a raw-sector STR file (first video sector's header)."""
    d = open(path, "rb").read()
    info = {}
    for i in range(len(d) // 2352):
        s = d[i * 2352:(i + 1) * 2352]
        if s[18] & 0x04:                                     # sub-mode: audio sector
            continue
        magic, _typ, chunk, _n, fno, size = struct.unpack_from("<HHHHII", s, 24)
        if magic != 0x0160:
            continue
        q = struct.unpack_from("<H", s, 24 + 0x18)[0]
        if chunk == 0 or fno not in info:
            info[fno] = (q, size)
    return [info[k] for k in sorted(info)]


def crh_picture_sizes(path):
    """Bytes of each CRH picture: the three plane streams, the colour blocks and their 4 sizes."""
    c = video.CRH(path)
    out = []
    for f in range(c.frames):
        _audio, streams, ocp = c.chunks(f)
        out.append(sum(len(s) for s in streams) + len(ocp) + 16)
    return out


def q_hist(q):
    return ", ".join(f"q{k}: {int((q == k).sum())}" for k in sorted(set(q.tolist())))


def cmd_stats():
    print("bytes per frame are the picture only (PC: plane streams + colour blocks; PS1: the MDEC data)")
    for key in ("logo", "intro", "ending", "gameover"):
        for v in ("win_iso", "ps1_usa", "ps1_eur", "ps1_jpn"):
            p = path_of(v, key)
            if not p:
                continue
            if v == "win_iso":
                sizes = crh_picture_sizes(p)
                print(f"{key:9} {NAMES[v]:11} {len(sizes):5} frames  bytes/frame mean {np.mean(sizes):7.0f}"
                      f"  max {max(sizes):6}   colour 5 bits per channel, full resolution")
            else:
                fi = str_frame_info(p)
                q = np.array([x[0] for x in fi])
                print(f"{key:9} {NAMES[v]:11} {len(fi):5} frames  bytes/frame mean {np.mean([x[1] for x in fi]):7.0f}"
                      f"  max {max(x[1] for x in fi):6}   quantiser {q_hist(q)}")


# ---------------------------------------------------------------- decoding

def str_frames(path, wanted):
    """{frame: 8-bit RGB} for the wanted frames of a PS1 STR file. ffmpeg gives the MDEC's
    Y, Cb, Cr planes; the conversion to RGB is done here like the MDEC chip: nearest-pixel colour
    (one Cb, Cr pair per 2 x 2 pixels) and the chip's coefficients."""
    wanted = set(wanted)
    size = W * H * 3 // 2
    proc = subprocess.Popen(["ffmpeg", "-hide_banner", "-v", "error", "-i", path, "-map", "0:v",
                             "-f", "rawvideo", "-pix_fmt", "yuvj420p", "-"], stdout=subprocess.PIPE)
    out, n = {}, 0
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        if n in wanted:
            a = np.frombuffer(buf, np.uint8)
            y = a[:W * H].reshape(H, W).astype(np.float32)
            cb = a[W * H:W * H * 5 // 4].reshape(H // 2, W // 2).astype(np.float32) - 128
            cr = a[W * H * 5 // 4:].reshape(H // 2, W // 2).astype(np.float32) - 128
            cb = cb.repeat(2, 0).repeat(2, 1)
            cr = cr.repeat(2, 0).repeat(2, 1)
            rgb = np.stack([y + 1.402 * cr, y - 0.3437 * cb - 0.7143 * cr, y + 1.772 * cb], -1)
            out[n] = np.clip(np.rint(rgb), 0, 255).astype(np.uint8)
        n += 1
    proc.wait()
    return out


def frames_of(version, key, wanted):
    p = path_of(version, key)
    if version == "win_iso":
        wanted = set(wanted)
        return {f: rgb.copy() for f, rgb, _a in video.crh_frames(p) if f in wanted}
    return str_frames(p, wanted)


def pc_display(rgb):
    """The PC's displayed colours (model of CINE_ModifyRGB with the game's settings, see above)."""
    c6 = (rgb.astype(np.int32) >> 3) * 2
    mean = c6.sum(-1, keepdims=True) / 3.0
    out = np.clip(np.floor(mean + 0.8 * (c6 - mean) + 1e-9), 0, 63).astype(np.int32) >> 1
    return ((out << 3) | (out >> 2)).astype(np.uint8)


# ---------------------------------------------------------------- matching

def _unit(fp):
    """Fingerprints with mean and contrast removed (for correlation), and the contrast (0..255 std)."""
    x = fp.reshape(len(fp), -1).astype(np.float64)
    x = x - x.mean(1, keepdims=True)
    n = np.linalg.norm(x, axis=1)
    return x / np.maximum(n, 1e-9)[:, None], n / np.sqrt(x.shape[1])


def matched_frames(pair, samples, min_corr=0.95, min_contrast=2.0):
    """(evenly spread [(frame of A, frame of B, correlation)], number of matched frames of A)."""
    fa, fb = video.load_fp(pair["a"], pair["video"]), video.load_fp(pair["b"], pair["video"])
    if fa is None or fb is None:
        return [], 0
    r = pair.get("rows", H) * fa.shape[1] // H                 # fingerprint rows to use
    A, ca = _unit(fa[:, :r])
    B, cb = _unit(fb[:, :r])
    best, corr = np.zeros(len(A), int), np.zeros(len(A))
    for s in range(0, len(A), 512):
        c = A[s:s + 512] @ B.T
        best[s:s + 512], corr[s:s + 512] = c.argmax(1), c.max(1)
    ok = [i for i in range(pair.get("a_from", 0), len(A))
          if corr[i] > min_corr and ca[i] > min_contrast and cb[best[i]] > min_contrast]
    if not ok:
        return [], 0
    pick = np.unique(np.linspace(0, len(ok) - 1, min(samples, len(ok))).round().astype(int))
    return [(ok[k], int(best[ok[k]]), float(corr[ok[k]])) for k in pick], len(ok)


# ---------------------------------------------------------------- picture measurements

def ycc(rgb):
    f = rgb.astype(np.float32)
    y = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]
    cb = -0.1687 * f[..., 0] - 0.3313 * f[..., 1] + 0.5 * f[..., 2]
    cr = 0.5 * f[..., 0] - 0.4187 * f[..., 1] - 0.0813 * f[..., 2]
    return y, cb, cr


def grid_ratio(plane, step, even_only=False, skip=None):
    """Mean |jump| across lines every `step` pixels / mean |jump| at the other lines (both
    directions). even_only: compare with even positions only; skip: leave out every skip-th line."""
    ratios = []
    for p in (plane, plane.T):
        d = np.abs(np.diff(p, axis=1))                    # d[:, x-1] = |p[x] - p[x-1]|
        x = np.arange(1, p.shape[1])
        keep = np.ones(len(x), bool) if skip is None else (x % skip != 0)
        ref = keep & (x % step != 0) & ((x % 2 == 0) if even_only else True)
        on = d[:, keep & (x % step == 0)].mean()
        off = d[:, ref].mean()
        if off > 0.05:
            ratios.append(on / off)
    return float(np.mean(ratios)) if ratios else float("nan")


def quiet_mean(values):
    v = [x for x in values if not np.isnan(x)]
    return float(np.mean(v)) if v else float("nan")


def measure(rgb):
    y, cb, cr = ycc(rgb)
    h, w = y.shape
    pad = np.pad(y, 1, mode="edge")
    box = sum(pad[i:i + h, j:j + w] for i in range(3) for j in range(3)) / 9.0
    pct = np.percentile(y, PCT)
    return {
        "levels": float(np.mean([len(np.unique(rgb[..., c])) for c in range(3)])),
        "black": float(np.percentile(y, 1)), "mid": float(pct[2]), "mean": float(y.mean()),
        "white": float(np.percentile(y, 99)),
        "colour": float(np.sqrt(cb * cb + cr * cr).mean()),
        "blocks8": grid_ratio(y, 8, skip=40),
        "blocks20": quiet_mean([grid_ratio(cb, 20, True, 16), grid_ratio(cr, 20, True, 16)]),
        "detail": float((np.abs(np.diff(y, axis=0)).mean() + np.abs(np.diff(y, axis=1)).mean())),
        "fine": float(np.sqrt(((y - box) ** 2).mean())),
        "pct": [float(v) for v in pct],
    }


def compare(a, b):
    ya, yb = ycc(a)[0], ycc(b)[0]
    mse = float(((ya - yb) ** 2).mean())
    return {"apart": 99.0 if mse == 0 else float(10 * np.log10(255 * 255 / mse)), "shift": float((ya - yb).mean())}


def summarise(rows):
    """Median over frames of every column, and of every brightness percentile."""
    out = {}
    for name, lst in rows.items():
        med = {c: float(np.nanmedian([m[c] for m in lst])) for c in COLS}
        med["pct"] = [float(v) for v in np.median(np.array([m["pct"] for m in lst]), 0)]
        out[name] = med
    return out


def tone(ma, mb):
    """Median gamma g with B = 255 (A / 255)^g over percentiles 25..90 of matched frames (NaN when
    the black levels differ by 5 or more: a lifted black is not a gamma)."""
    if abs(np.median([m["black"] for m in ma]) - np.median([m["black"] for m in mb])) >= 5:
        return float("nan")
    gs = []
    for a, b in zip(ma, mb):
        for va, vb in zip(a["pct"][1:5], b["pct"][1:5]):
            if 4 < va < 250 and 4 < vb < 250 and abs(va - 255) > 1:
                gs.append(np.log(vb / 255.0) / np.log(va / 255.0))
    return float(np.median(gs)) if gs else float("nan")


def print_table(summary):
    print("  " + "version".ljust(12) + "".join(c.rjust(9) for c in COLS))
    for name, med in summary.items():
        print("  " + name.ljust(12) + "".join(f"{med[c]:9.2f}" for c in COLS))
    print("  brightness at " + "/".join(str(p) for p in PCT) + " %:  " +
          ";  ".join(f"{name} " + " ".join(f"{v:.0f}" for v in med["pct"]) for name, med in summary.items()))


def cmd_pictures(samples):
    os.makedirs(OUT, exist_ok=True)
    report = []
    print("medians over the matched frames; 'PC shown' = the PC's colours after its display table")
    for pair in PAIRS:
        key, va, vb = pair["video"], pair["a"], pair["b"]
        rows_px = pair.get("rows", H)
        pairs, n_ok = matched_frames(pair, samples)
        if not pairs:
            continue
        fa = frames_of(va, key, [p[0] for p in pairs])
        fb = frames_of(vb, key, [p[1] for p in pairs])
        rows = {NAMES[va]: [], NAMES[vb]: []}
        if va == "win_iso":
            rows["PC shown"] = []
        pair_rows = []
        for ia, ib, cr in pairs:
            a, b = fa[ia][:rows_px], fb[ib][:rows_px]
            rows[NAMES[va]].append(measure(a))
            rows[NAMES[vb]].append(measure(b))
            c = compare(a, b)
            if va == "win_iso":
                rows["PC shown"].append(measure(pc_display(a)))
                c["apart_shown"] = compare(pc_display(a), b)["apart"]
            pair_rows.append({"a": ia, "b": ib, "corr": round(cr, 4), **c})
        print(f"\n{key}: {NAMES[va]} against {NAMES[vb]}: {n_ok} frames of {NAMES[va]} matched, "
              f"{len(pairs)} measured" + (f"  ({pair['note']})" if "note" in pair else ""))
        summary = summarise(rows)
        print_table(summary)
        ap = np.median([p["apart"] for p in pair_rows])
        sh = np.median([p["shift"] for p in pair_rows])
        same = sum(p["apart"] >= 99 for p in pair_rows)
        extra = (f", PC shown {np.median([p['apart_shown'] for p in pair_rows]):.1f} dB"
                 if va == "win_iso" else "")
        print(f"  apart (PSNR of the brightness) median {ap:.1f} dB{extra}; identical frames {same} of "
              f"{len(pair_rows)}; brightness shift {NAMES[va]} - {NAMES[vb]} {sh:+.2f}")
        g = tone(rows[NAMES[va]], rows[NAMES[vb]])
        print(f"  tone: {NAMES[vb]} = {NAMES[va]} ^ {g:.2f}" if g == g else
              f"  tone: black levels differ ({NAMES[va]} {summary[NAMES[va]]['black']:.0f}, "
              f"{NAMES[vb]} {summary[NAMES[vb]]['black']:.0f}); no single gamma")
        entry = {**pair, "matched": n_ok, "pairs": pair_rows, "summary": summary, "tone_gamma": g if g == g else None}
        if va != "win_iso":                                   # two STR files: compare their quantisers
            qa = np.array([x[0] for x in str_frame_info(path_of(va, key))])
            qb = np.array([x[0] for x in str_frame_info(path_of(vb, key))])
            ja, jb = qa[[p[0] for p in pairs]], qb[[p[1] for p in pairs]]
            print(f"  quantiser on these frames: {NAMES[va]} mean {ja.mean():.2f} ({q_hist(ja)}); "
                  f"{NAMES[vb]} mean {jb.mean():.2f} ({q_hist(jb)})")
            entry["quantiser"] = {NAMES[va]: ja.tolist(), NAMES[vb]: jb.tolist()}
        report.append(entry)
    for solo in SOLO:
        key, va, rows_px = solo["video"], solo["a"], solo.get("rows", H)
        fp = video.load_fp(va, key)
        live = [i for i in range(solo["from"], solo["to"]) if fp[i].mean() > 12]
        pick = [live[int(k)] for k in np.unique(np.linspace(0, len(live) - 1, min(samples, len(live))).round())]
        frames = frames_of(va, key, pick)
        summary = summarise({NAMES[va]: [measure(frames[i][:rows_px]) for i in pick]})
        q = np.array([x[0] for x in str_frame_info(path_of(va, key))])[solo["from"]:solo["to"]]
        print(f"\n{key}: {NAMES[va]} alone, frames {solo['from']}-{solo['to'] - 1} ({solo['note']}), "
              f"{len(pick)} measured")
        print_table(summary)
        print(f"  quantiser over all these frames: mean {q.mean():.2f} ({q_hist(q)})")
        report.append({**solo, "frames": pick, "summary": summary, "quantiser_all": q.tolist()})
    with open(os.path.join(OUT, "pictures.json"), "w") as f:
        json.dump(clean(report), f, indent=1)


# ---------------------------------------------------------------- sound

def pc_sound(path):
    """(int16 stereo samples, coarse-step share, wrapped samples) of a CRH file, vectorised
    version of video.decode_audio (same result)."""
    c = video.CRH(path)
    outs, coarse, total, wraps = [], 0, 0, 0
    for f in range(c.frames):
        chunk = c.chunks(f)[0]
        start = np.array(struct.unpack_from("<hh", chunk, 0), np.int64)
        a = np.frombuffer(chunk[4:4 + (len(chunk) - 4) // 2 * 2], np.int8).astype(np.int64).reshape(-1, 2)
        step = np.where(a & 1, (a >> 1) * 16, (a >> 1) * 512)
        coarse += int(((a & 1) == 0).sum() - (a == 0).sum())   # a zero byte is "no change", not a coarse step
        total += a.size
        run = start + np.vstack([np.zeros((1, 2), np.int64), np.cumsum(step, 0)])
        wraps += int(((run > 32767) | (run < -32768)).sum())
        outs.append(((run + 32768) % 65536 - 32768).astype(np.int16))
    return np.vstack(outs), coarse / max(total, 1), wraps


def ps1_sound(path):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-i", path, "-map", "0:a", "-f", "s16le",
                        "-acodec", "pcm_s16le", "-"], capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.int16).reshape(-1, 2)


def sound_measures(x, rate):
    m = x.astype(np.float64).mean(1) / 32768.0
    rms = np.sqrt((m ** 2).mean())
    win = int(rate * 0.05)
    w = np.sqrt((m[:len(m) // win * win].reshape(-1, win) ** 2).mean(1))
    live = w[w > 0]
    seg = 4096
    hann = np.hanning(seg)
    n = (len(m) - seg) // (seg // 2)
    psd = np.zeros(seg // 2 + 1)
    for i in range(max(n, 1)):
        s = m[i * seg // 2:i * seg // 2 + seg]
        if len(s) == seg:
            psd += np.abs(np.fft.rfft(s * hann)) ** 2
    freq = np.fft.rfftfreq(seg, 1.0 / rate)
    cum = np.cumsum(psd) / max(psd.sum(), 1e-30)
    return {
        "rate": rate, "seconds": round(len(x) / rate, 2),
        "level_dbfs": float(20 * np.log10(max(rms, 1e-12))),
        "peak": int(np.abs(x.astype(np.int32)).max()),
        "clipped": int((np.abs(x.astype(np.int32)) >= 32767).sum()),
        "noise_floor_dbfs": float(20 * np.log10(max(np.percentile(live, 5), 1e-12))) if len(live) else None,
        "silent_windows": int((w == 0).sum()),
        "bandwidth99_hz": float(freq[np.searchsorted(cum, 0.99)]),
        "above_9khz": float(psd[freq > 9000].sum() / max(psd.sum(), 1e-30)),
    }


def cmd_sound():
    os.makedirs(OUT, exist_ok=True)
    report = []
    for key in ("logo", "intro", "ending", "gameover"):
        for v in ("win_iso", "ps1_usa", "ps1_jpn"):
            p = path_of(v, key)
            if not p:
                continue
            if v == "win_iso":
                x, coarse, wraps = pc_sound(p)
                r = sound_measures(x, 22050)
                r.update({"coarse_steps": round(coarse, 4), "wrapped": wraps})
            else:
                r = sound_measures(ps1_sound(p), 18900)
            r.update({"video": key, "version": v})
            report.append(r)
            extra = (f"  coarse steps {r['coarse_steps'] * 100:.1f} %, wrapped samples {r['wrapped']}"
                     if v == "win_iso" else "")
            nf = r["noise_floor_dbfs"]
            print(f"{key:9} {NAMES[v]:9} {r['rate']} Hz {r['seconds']:6.1f} s  level {r['level_dbfs']:6.1f} dBFS"
                  f"  peak {r['peak']:5}  clipped {r['clipped']:4}  floor {nf if nf is None else round(nf, 1)} dBFS"
                  f"  99% below {r['bandwidth99_hz']:5.0f} Hz  above 9 kHz {r['above_9khz'] * 100:.2f} %{extra}")
    with open(os.path.join(OUT, "sound.json"), "w") as f:
        json.dump(clean(report), f, indent=1)


# ---------------------------------------------------------------- stills for the viewer

def save_png(rgb, path):
    from PIL import Image
    Image.fromarray(rgb).save(path)


def cmd_stills(per_video):
    os.makedirs(OUT, exist_ok=True)
    items = []
    for pair in PAIRS:
        key, va, vb, rows_px = pair["video"], pair["a"], pair["b"], pair.get("rows", H)
        pairs, _n = matched_frames(pair, 400)
        if not pairs:
            continue
        fa_fp = video.load_fp(va, key)
        # spread over the brightness range: darkest to brightest of the matched frames
        order = sorted(pairs, key=lambda p: fa_fp[p[0]].mean())
        pick = [order[int(round(k))] for k in np.linspace(0, len(order) - 1, per_video)]
        fa = frames_of(va, key, [p[0] for p in pick])
        fb = frames_of(vb, key, [p[1] for p in pick])
        for ia, ib, _c in pick:
            stem = f"{key}_{va}_{ia:04d}"
            files = {NAMES[va]: stem + "_a.png", NAMES[vb]: stem + "_b.png"}
            save_png(fa[ia], os.path.join(OUT, files[NAMES[va]]))
            save_png(fb[ib], os.path.join(OUT, files[NAMES[vb]]))
            measures = {NAMES[va]: measure(fa[ia][:rows_px]), NAMES[vb]: measure(fb[ib][:rows_px])}
            if va == "win_iso":
                files["PC shown"] = stem + "_shown.png"
                save_png(pc_display(fa[ia]), os.path.join(OUT, files["PC shown"]))
                measures["PC shown"] = measure(pc_display(fa[ia]))
            items.append({"video": key, "a": va, "b": vb, "frame_a": ia, "frame_b": ib, "rows": rows_px,
                          "note": pair.get("note", ""), "files": files, "measures": measures,
                          **compare(fa[ia][:rows_px], fb[ib][:rows_px])})
        print(f"{key}: {NAMES[va]} / {NAMES[vb]}: {len(pick)} stills")
    for solo in SOLO:
        key, va, rows_px = solo["video"], solo["a"], solo.get("rows", H)
        fp = video.load_fp(va, key)
        live = sorted((i for i in range(solo["from"], solo["to"]) if fp[i].mean() > 12), key=lambda i: fp[i].mean())
        pick = [live[int(round(k))] for k in np.linspace(0, len(live) - 1, per_video)]
        frames = frames_of(va, key, pick)
        for i in pick:
            name = f"{key}_{va}_{i:04d}_solo.png"
            save_png(frames[i], os.path.join(OUT, name))
            items.append({"video": key, "a": va, "b": None, "frame_a": i, "frame_b": None, "rows": rows_px,
                          "note": solo["note"], "files": {NAMES[va]: name},
                          "measures": {NAMES[va]: measure(frames[i][:rows_px])}})
        print(f"{key}: {NAMES[va]} alone: {len(pick)} stills")
    with open(os.path.join(OUT, "stills.json"), "w") as f:
        json.dump(clean({"items": items}), f, indent=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stats")
    p = sub.add_parser("pictures")
    p.add_argument("--samples", type=int, default=60)
    sub.add_parser("sound")
    p = sub.add_parser("stills")
    p.add_argument("--per-video", type=int, default=4)
    a = ap.parse_args()
    if a.cmd == "stats":
        cmd_stats()
    elif a.cmd == "pictures":
        cmd_pictures(a.samples)
    elif a.cmd == "sound":
        cmd_sound()
    else:
        cmd_stills(a.per_video)


if __name__ == "__main__":
    main()
