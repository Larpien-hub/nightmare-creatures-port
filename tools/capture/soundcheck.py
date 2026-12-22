"""soundcheck.py: what a sound recording holds: how loud it is over time, and where given music
files play in it.

The sound recordings of the game runs (tools/port/run_game.py --sound, recorded by
tools/capture/loopback.c) hold whatever the PC played. This tool answers two questions about one:

  1. When is there sound? It prints the loudness of each block of a few seconds, in dB below
     full scale, with a bar.
  2. Does a given music file play in it, where, and at the right speed? (--match FILE, as often as
     wanted.) It cuts the file into pieces of 4 s, from 1 s in and then every 10 s (1 s, 11 s,
     21 s, ...), and looks for each piece everywhere in the recording: at every moment it
     measures how alike the two waveforms are, as a correlation from 0 (nothing alike) to 1 (the
     same, at any volume). A piece counts as found where that is 0.5 or more. Each place found
     says when the file's start would have played; pieces that agree on that moment, to within
     50 ms, make one play of the file, from there at its normal speed. A play is printed with
     the part of the file it covers. Other sounds over the music (the game's sound effects) lower
     the correlation without moving the place. --detail prints every piece found.
     Music repeats itself: a piece of one bar also fits, more weakly, where the same bars come
     again. So the groups with the most pieces are taken first, and a group whose pieces all lie
     inside a play already found is counted as such a repeat, not as another play.

Both are compared in mono at 11,025 samples a second, converted by ffmpeg (the music files have
44,100 a second, Windows' mixer usually 48,000), which places a piece to within 0.1 ms.

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\capture\\soundcheck.py REC.wav [--block 5]
        [--match port\\game\\MUSIC\\track02.wav ...]
"""
import argparse
import os
import subprocess
import sys

import numpy as np

RATE = 11025
PIECE, EVERY, FOUND = 4.0, 10.0, 0.5   # seconds, seconds, correlation


def load(path):
    """The file as mono samples (full scale = 1.0) at RATE a second, read through ffmpeg."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path, "-ac", "1",
                          "-ar", str(RATE), "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(out.stdout, dtype="<f4").astype(np.float64)


def clock(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:06.3f}"


def print_levels(x, block):
    n = int(block * RATE)
    print(f"loudness per {block:g} s (dB below full scale; one # per 2 dB above -60):")
    for i in range(0, len(x), n):
        seg = x[i:i + n]
        rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
        db = 20 * np.log10(rms) if rms > 1e-6 else -120.0
        print(f"  {i / RATE:7.1f} s  {db:6.1f}  {'#' * max(0, int((db + 60) / 2))}")


class Finder:
    """Finds pieces of sound in one recording (the recording's transform is made once)."""

    def __init__(self, rec, piece_len):
        self.n, self.m = len(rec), piece_len
        self.size = 1 << (self.n + self.m - 1).bit_length()
        self.spectrum = np.fft.rfft(rec, self.size)
        energy = np.concatenate(([0.0], np.cumsum(rec ** 2)))
        self.norms = np.sqrt(np.maximum(energy[self.m:] - energy[:-self.m], 0.0))
        # Digital silence (below about -80 dB): nothing to compare with there. Without this, the
        # transform's rounding noise divided by an energy of almost 0 looks like a huge match.
        self.quiet = self.norms < np.sqrt(self.m) * 1e-4

    def find_all(self, piece, most=50):
        """[(sample, correlation)] of every place where piece fits (correlation FOUND or more),
        best first; places closer than a piece's length count once."""
        conv = np.fft.irfft(self.spectrum * np.fft.rfft(piece[::-1], self.size), self.size)
        score = conv[self.m - 1:self.n] / (self.norms * np.linalg.norm(piece) + 1e-12)
        score[self.quiet] = 0.0
        out = []
        for _ in range(most):
            k = int(np.argmax(score))
            if score[k] < FOUND:
                break
            out.append((k, float(score[k])))
            score[max(0, k - self.m):k + self.m] = -1.0
        return out


def match(finder, path, detail):
    """Looks for the music file's pieces; prints each play of the file that they show."""
    music = load(path)
    m = int(PIECE * RATE)
    print(f"\n{path} ({clock(len(music) / RATE)}): pieces of {PIECE:g} s from 1 s in, "
          f"one every {EVERY:g} s")
    hits, missing = [], []   # hits: (the file's start in the recording, piece, place, score)
    at = 1.0   # the first piece from 1 s in: a play may last only a few seconds
    while (at + PIECE) * RATE <= len(music):
        piece = music[int(at * RATE):int(at * RATE) + m]
        found = [] if np.sqrt(np.mean(piece ** 2)) < 1e-3 else finder.find_all(piece)
        for k, score in found:
            hits.append((k / RATE - at, at, k / RATE, score))
            if detail:
                print(f"  piece at {clock(at)}: found at {k / RATE:9.3f} s (correlation "
                      f"{score:.2f}) -> the file's start at {k / RATE - at:9.3f} s")
        if not found:
            missing.append(at)
        at += EVERY
    groups = []   # pieces that agree on the file's start to within 50 ms: one play, or a repeat
    for hit in sorted(hits):
        if groups and hit[0] - groups[-1][-1][0] < 0.05:
            groups[-1].append(hit)
        else:
            groups.append([hit])
    # The groups with the most pieces first. A play covers the recording from the file's start
    # to the place of its last piece found, plus the time to the next piece and that piece
    # (the music may have stopped inside it), but not past the file's end.
    groups.sort(key=lambda g: (len(g), max(h[3] for h in g)), reverse=True)
    plays, spans, repeats = [], [], []
    length = len(music) / RATE
    for group in groups:
        if spans and all(any(a <= h[2] < b for a, b in spans) for h in group):
            repeats.extend(group)
            continue
        start = float(np.median([h[0] for h in group]))
        plays.append(group)
        spans.append((start, min(start + length, max(h[2] for h in group) + EVERY + PIECE)))
    for play in sorted(plays, key=lambda g: g[0][0]):
        starts = [h[0] for h in play]
        pieces = sorted(h[1] for h in play)
        scores = [h[3] for h in play]
        where = ("where it belongs" if len(play) == 1 else
                 f"each where it belongs (spread {(max(starts) - min(starts)) * 1000:.1f} ms)")
        print(f"  => plays from {float(np.median(starts)):9.3f} s of the recording: "
              f"{len(play)} piece{'s' if len(play) > 1 else ''} of the file, covering "
              f"{clock(pieces[0])} to {clock(pieces[-1] + PIECE)}, {where}, correlation "
              f"{min(scores):.2f} to {max(scores):.2f}")
    if not plays:
        print("  => not in the recording")
    if repeats:
        scores = [h[3] for h in repeats]
        print(f"  also {len(repeats)} places inside these plays where a piece fits another part "
              f"of the file (correlation {min(scores):.2f} to {max(scores):.2f}): the music "
              f"repeats itself there; they are not plays")
        if detail:
            for h in sorted(repeats, key=lambda h: h[2]):
                print(f"    piece at {clock(h[1])} fits at {h[2]:9.3f} s (correlation "
                      f"{h[3]:.2f})")
    in_plays = {h[1] for play in plays for h in play}
    missing = sorted(set(missing) | ({h[1] for h in repeats} - in_plays))
    if missing:
        print(f"  pieces in no play: {len(missing)}, the first at {clock(missing[0])}: the "
              f"recording does not reach them, or other sounds cover them")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("recording")
    ap.add_argument("--block", type=float, default=5.0, help="seconds per loudness line")
    ap.add_argument("--match", action="append", default=[], metavar="FILE",
                    help="a music file to look for (as often as wanted)")
    ap.add_argument("--detail", action="store_true", help="print every piece found")
    args = ap.parse_args()
    for path in [args.recording] + args.match:
        if not os.path.isfile(path):
            print(f"no file {path}")
            return 1
    rec = load(args.recording)
    print(f"{args.recording}: {len(rec) / RATE:.1f} s")
    print_levels(rec, args.block)
    if args.match:
        finder = Finder(rec, int(PIECE * RATE))
        for path in args.match:
            match(finder, path, args.detail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
