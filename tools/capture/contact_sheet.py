"""contact_sheet.py: one picture that shows a whole capture at a glance.

A recording of several minutes is slow to check by watching it. This tool takes one frame every N
seconds from a capture (all its parts, in order), shrinks the frames, writes the time and the part
number under each one, and lays them out in a grid in one PNG file next to the capture. Scenes,
cuts, black gaps and repeats are then visible in one look, and two versions' sheets can be put
side by side.

The PNG shows the game's pictures, so it stays in the git-ignored `reference/captures/` like the
recording itself.

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\capture\\contact_sheet.py CAPTURE [--every SECONDS]
        [--columns N] [--width PIXELS]
CAPTURE is a capture file, or the first part of one (`<name>_p01.mp4`): then every part
(`_p02`, `_p03` ...) is used, one after the other, with times counted from the start of the first.
The sheet is written as `<name>_sheet.png`.
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont


def parts_of(path):
    """The files of one capture, in order: a single file, or every _pNN part."""
    match = re.match(r"(.*)_p\d\d\.mp4$", path)
    if not match:
        return [path], os.path.splitext(path)[0]
    stem = match.group(1)
    return sorted(glob.glob(glob.escape(stem) + "_p[0-9][0-9].mp4")), stem


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", path], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def frame(path, at, width, dest):
    """Write the frame at `at` seconds of `path`, scaled to `width`, to `dest` (PNG)."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", path, "-frames:v", "1",
                    "-vf", f"scale={width}:-2", dest], check=False)
    return os.path.exists(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("capture")
    parser.add_argument("--every", type=float, default=5.0, help="seconds between frames")
    parser.add_argument("--columns", type=int, default=8)
    parser.add_argument("--width", type=int, default=160, help="width of one frame in the sheet")
    args = parser.parse_args()

    parts, stem = parts_of(args.capture)
    if not parts:
        sys.exit(f"no capture files for {args.capture}")
    lengths = [duration(p) for p in parts]
    font = ImageFont.load_default()
    tiles, offset = [], 0.0
    with tempfile.TemporaryDirectory() as tmp:
        for number, (part, length) in enumerate(zip(parts, lengths), 1):
            t = (-offset) % args.every
            while t < length - 0.05:
                dest = os.path.join(tmp, f"{len(tiles):05d}.png")
                if frame(part, t, args.width, dest):
                    tenths = round((offset + t) * 10)      # round first: no "11:60.0"
                    label = f"{tenths // 600}:{tenths % 600 / 10:04.1f}  p{number}"
                    tiles.append((Image.open(dest).convert("RGB"), label))
                t += args.every
            offset += length
        if not tiles:
            sys.exit("no frames could be read")
        tile_w = args.width
        tile_h = max(img.height for img, _ in tiles)
        label_h = 14
        rows = (len(tiles) + args.columns - 1) // args.columns
        sheet = Image.new("RGB", (args.columns * (tile_w + 4) + 4, rows * (tile_h + label_h + 4) + 4),
                          (32, 32, 32))
        draw = ImageDraw.Draw(sheet)
        for i, (img, label) in enumerate(tiles):
            x = 4 + (i % args.columns) * (tile_w + 4)
            y = 4 + (i // args.columns) * (tile_h + label_h + 4)
            sheet.paste(img, (x, y))
            draw.text((x + 2, y + tile_h + 1), label, fill=(230, 230, 230), font=font)
        out = stem + "_sheet.png"
        sheet.save(out)
    print(f"{len(parts)} part(s), {sum(lengths):.1f} s in all; {len(tiles)} frames, one every "
          f"{args.every:g} s -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
