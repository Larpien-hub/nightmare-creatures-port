"""timeline.py: list the scenes of a capture, with their times, and show one frame of each.

A hands-off capture is a chain of scenes with black between them: logos, the intro film, the
title menu, a level briefing, a demo, the menu again, and so on. This tool finds the black gaps
with ffmpeg's `blackdetect` filter, over all files of the capture in order, and prints every
stretch of picture between them with its start, end and length, counted from the start of the
recording. It also prints each file's frame rate, which shows when the console changed its
display mode (DuckStation starts a new file then).

With --sheet it also writes `<name>_scenes.png`: one frame from the middle of each scene,
numbered like the table, so the scenes can be named by eye. With --markdown the table comes out
ready to paste into docs/CAPTURES.md, with an empty "What" column to fill in. With --tsv it prints
the skeleton of a scene-label file for `docs/captures/<name>.tsv` instead: one line per scene
(number, start, end) with empty "loop" and "label" columns to fill in by eye. The side-by-side
viewer (`scene_index.py`, `tools/viewers/captures.html`) reads those files.

A gap counts as black when at least 98 % of the pixels (ffmpeg's default) are darker than the
threshold (--threshold, a share of full brightness; 0.06 by default) for at least --min-black
seconds. Fades count as black from the
moment they cross the threshold, so a scene's length includes most of its fades. Scenes shorter
than --min-scene seconds are merged into the gaps around them (a single grey frame in a fade).

Times are counted with each file's container length, as `contact_sheet.py` counts them, so the
two tools agree.

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\capture\\timeline.py CAPTURE [--sheet] [--markdown]
        [--min-black SECONDS] [--threshold SHARE] [--min-scene SECONDS]
CAPTURE is a capture file, or the first part of one (`<name>_p01.mp4`): then every part is used.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contact_sheet import duration, frame, parts_of  # noqa: E402

BLACK = re.compile(r"black_start:\s*([0-9.]+)(?:\s+black_end:\s*([0-9.]+))?")


def frame_rate(path):
    """The video stream's frame rate and frame count, from ffprobe."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=r_frame_rate,nb_frames", "-of", "default=nw=1", path],
                         capture_output=True, text=True).stdout
    values = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    num, _, den = values.get("r_frame_rate", "0/1").partition("/")
    rate = float(num) / float(den or 1) if float(den or 1) else 0.0
    try:
        count = int(values.get("nb_frames", "0"))
    except ValueError:
        count = 0
    return rate, count


def black_gaps(path, length, min_black, threshold):
    """(start, end) of every black gap in one file, in seconds from its start."""
    out = subprocess.run(["ffmpeg", "-v", "info", "-nostats", "-i", path, "-an", "-vf",
                          f"blackdetect=d={min_black}:pix_th={threshold}", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    gaps = []
    for match in BLACK.finditer(out):
        start = float(match.group(1))
        end = float(match.group(2)) if match.group(2) else length
        gaps.append((max(0.0, start), min(length, end)))
    return gaps


def merge(spans, slack=0.1):
    """Join spans that touch or nearly touch (a gap that runs from one file into the next)."""
    joined = []
    for start, end in sorted(spans):
        if joined and start - joined[-1][1] <= slack:
            joined[-1] = (joined[-1][0], max(joined[-1][1], end))
        else:
            joined.append((start, end))
    return joined


def clock(seconds):
    """m:ss.s, rounded to a tenth first so that 719.97 s reads 12:00.0, not 11:60.0."""
    tenths = round(seconds * 10)
    return f"{tenths // 600}:{tenths % 600 / 10:04.1f}"


def scenes_of(parts, lengths, min_black, threshold, min_scene):
    """The black gaps and the scenes of the whole capture, in capture time."""
    gaps, offset = [], 0.0
    for part, length in zip(parts, lengths):
        gaps += [(offset + a, offset + b) for a, b in black_gaps(part, length, min_black, threshold)]
        offset += length
    total = offset
    gaps = merge(gaps)
    while True:
        rows, cursor = [], 0.0
        for start, end in gaps:
            if start > cursor:
                rows.append(("picture", cursor, start))
            rows.append(("black", start, end))
            cursor = end
        if cursor < total:
            rows.append(("picture", cursor, total))
        short = [(a, b) for kind, a, b in rows if kind == "picture" and b - a < min_scene]
        if not short:
            return rows, total
        gaps = merge(gaps + short)


def where(parts, lengths, t):
    """(file index, time in that file) of a capture time."""
    offset = 0.0
    for i, length in enumerate(lengths):
        if t < offset + length or i == len(parts) - 1:
            return i, t - offset
        offset += length
    return len(parts) - 1, 0.0


def sheet(parts, lengths, rows, out, width=200, columns=6):
    pictures = [(n, a, b) for n, (kind, a, b) in enumerate(rows, 1) if kind == "picture"]
    font = ImageFont.load_default()
    tiles = []
    with tempfile.TemporaryDirectory() as tmp:
        for n, a, b in pictures:
            i, t = where(parts, lengths, (a + b) / 2)
            dest = os.path.join(tmp, f"{n:04d}.png")
            if frame(parts[i], t, width, dest):
                tiles.append((Image.open(dest).convert("RGB"), f"#{n} {clock(a)}  {b - a:.1f} s"))
    if not tiles:
        return False
    tile_h = max(img.height for img, _ in tiles)
    rows_n = (len(tiles) + columns - 1) // columns
    image = Image.new("RGB", (columns * (width + 4) + 4, rows_n * (tile_h + 18) + 4), (32, 32, 32))
    draw = ImageDraw.Draw(image)
    for k, (img, label) in enumerate(tiles):
        x = 4 + (k % columns) * (width + 4)
        y = 4 + (k // columns) * (tile_h + 18)
        image.paste(img, (x, y))
        draw.text((x + 2, y + tile_h + 2), label, fill=(230, 230, 230), font=font)
    image.save(out)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("capture")
    parser.add_argument("--min-black", type=float, default=0.05)
    parser.add_argument("--threshold", type=float, default=0.06)
    parser.add_argument("--min-scene", type=float, default=0.3)
    parser.add_argument("--sheet", action="store_true", help="write <name>_scenes.png")
    parser.add_argument("--markdown", action="store_true", help="print the table as Markdown")
    parser.add_argument("--tsv", action="store_true",
                        help="print a scene-label file skeleton (for docs/captures/) instead")
    args = parser.parse_args()

    parts, stem = parts_of(args.capture)
    if not parts:
        sys.exit(f"no capture files for {args.capture}")
    lengths = [duration(p) for p in parts]
    if args.tsv:
        rows, _ = scenes_of(parts, lengths, args.min_black, args.threshold, args.min_scene)
        print(f"# Scenes of {os.path.basename(stem)} between black gaps (tools/capture/timeline.py),")
        print("# in seconds of capture time. loop = which pass of the attract loop; label = the")
        print("# same name for the same scene in every version (see tools/viewers/captures.html).")
        print("scene\tstart\tend\tloop\tlabel")
        for n, (kind, a, b) in enumerate(rows, 1):
            if kind == "picture":
                print(f"{n}\t{a:.2f}\t{b:.2f}\t\t")
        return 0
    offset = 0.0
    for number, (part, length) in enumerate(zip(parts, lengths), 1):
        rate, count = frame_rate(part)
        print(f"file {number}: {os.path.basename(part)}, from {clock(offset)}, {length:.1f} s, "
              f"{count} frames at {rate:.2f} frames a second")
        offset += length
    rows, total = scenes_of(parts, lengths, args.min_black, args.threshold, args.min_scene)
    print()
    if args.markdown:
        print("| # | From | To | Length | What |")
        print("|---:|---|---|---:|---|")
        for n, (kind, a, b) in enumerate(rows, 1):
            what = "black" if kind == "black" else ""
            print(f"| {n} | {clock(a)} | {clock(b)} | {b - a:.1f} s | {what} |")
    else:
        print(" #   from      to        length   ")
        for n, (kind, a, b) in enumerate(rows, 1):
            print(f"{n:3d}  {clock(a):>8s}  {clock(b):>8s}  {b - a:7.1f} s  {kind}")
    pictures = sum(1 for kind, _, _ in rows if kind == "picture")
    print(f"\n{total:.1f} s in all; {pictures} scenes between black gaps")
    if args.sheet:
        out = stem + "_scenes.png"
        if sheet(parts, lengths, rows, out):
            print(f"one frame of each scene -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
