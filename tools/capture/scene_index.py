"""scene_index.py: build the index of named scenes that the side-by-side capture viewer reads.

The viewer (`tools/viewers/captures.html`, served by `tools/viewers/serve.py`) plays the same
scene of several captures next to each other: the title menu of every PS1 version, say, or the
first attract demo. For that it needs to know, for every capture, where each named scene is:
which file of the capture (DuckStation splits a recording when the console changes its display
mode) and from what time to what time in that file.

The names come from the scene-label files `docs/captures/<capture>.tsv`, one per capture,
written by eye: `timeline.py CAPTURE --tsv` prints the skeleton (one line per scene between black
gaps) and `timeline.py CAPTURE --sheet` the picture to name them by. Columns, tab-separated:

    scene   the scene's number in timeline.py's table and picture
    start   seconds of capture time (all files of the capture in a row)
    end     likewise
    loop    which pass of the attract loop (1, 2, ...)
    label   the same name for the same scene in every version: "kalisto", "intro", "title",
            "menu 1", "briefing 1", "demo 1", ... (the viewer lists the known ones in game order)

Lines that start with # are comments; scenes without a label are left out.

This tool finds each capture's files in `reference/captures/<version>/`, measures them with
ffprobe, turns every labelled scene into (file, start and end in that file) and writes
`reference/captures/index.json`. That folder is git-ignored: the captures are recordings of the
game and are never published. The label files are our own notes and are in git.

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\capture\\scene_index.py
then start the viewer server (launch configuration "viewers") and open
http://127.0.0.1:8765/captures.html
"""
import csv
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contact_sheet import duration, parts_of  # noqa: E402
from timeline import clock, frame_rate  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LABELS = os.path.join(ROOT, "docs", "captures")
CAPTURES = os.path.join(ROOT, "reference", "captures")


def read_labels(path):
    """The labelled scenes of one label file, in the file's order."""
    with open(path, encoding="utf-8") as f:
        lines = [line for line in f if line.strip() and not line.startswith("#")]
    scenes = []
    for row in csv.DictReader(lines, delimiter="\t"):
        label = (row.get("label") or "").strip()
        if not label:
            continue
        scenes.append({"scene": int(row["scene"]), "start": float(row["start"]),
                       "end": float(row["end"]), "loop": int((row.get("loop") or "1").strip() or 1),
                       "label": label})
    return scenes


def find_capture(name):
    """The capture's file, or its first part, in reference/captures/<version>/."""
    for pattern in (f"{name}.mp4", f"{name}_p01.mp4"):
        hits = sorted(glob.glob(os.path.join(CAPTURES, "*", pattern)))
        if hits:
            return hits[0]
    return None


def main():
    captures, problems = [], 0
    for path in sorted(glob.glob(os.path.join(LABELS, "*.tsv"))):
        name = os.path.splitext(os.path.basename(path))[0]
        first = find_capture(name)
        if not first:
            print(f"{name}: no capture files in {CAPTURES}, left out")
            continue
        parts, _ = parts_of(first)
        version = os.path.basename(os.path.dirname(first))
        files, offset = [], 0.0
        for part in parts:
            length = duration(part)
            rate, _ = frame_rate(part)
            files.append({"url": f"/captures/{version}/{os.path.basename(part)}",
                          "from": round(offset, 3), "length": round(length, 3),
                          "fps": round(rate, 3)})
            offset += length
        scenes = []
        for scene in read_labels(path):
            # the file that holds the scene's start; a scene never runs into the next file in
            # practice (the files change during the black at power-on), but clamp to be safe
            index = max(i for i, f in enumerate(files) if f["from"] <= scene["start"] + 1e-6)
            f = files[index]
            start = scene["start"] - f["from"]
            end = min(scene["end"] - f["from"], f["length"])
            if end <= start or scene["end"] > offset + 0.05:
                print(f"{name}: scene {scene['scene']} ({scene['label']}) lies outside the capture")
                problems += 1
                continue
            scenes.append(dict(scene, file=index, **{"in": round(start, 3), "out": round(end, 3)}))
        labels = {(s["loop"], s["label"]) for s in scenes}
        if len(labels) != len(scenes):
            print(f"{name}: a label is used twice in the same loop")
            problems += 1
        captures.append({"name": name, "version": version, "length": round(offset, 3),
                         "files": files, "scenes": scenes})
        loops = sorted({s["loop"] for s in scenes})
        print(f"{name}: {len(files)} file(s), {clock(offset)}, {len(scenes)} named scenes, "
              f"loops {loops}")
    out = os.path.join(CAPTURES, "index.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"captures": captures}, f, indent=1)
    print(f"{len(captures)} capture(s) -> {out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
