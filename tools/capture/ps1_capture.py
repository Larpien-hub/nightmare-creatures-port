"""ps1_capture.py: record a PS1 version of the game running with no input, as a reference capture.

Phase 3 checks the PC port against reference captures of the original versions. The first and
most repeatable capture is "hands-off": boot the disc, touch nothing, and record what the game
shows and plays by itself (publisher logos, intro film, title screen, and what the game does when
left alone on the title screen). The same run gives the same pictures every time, so a later
recording can be compared with it.

What it does, in order:
1. Starts the portable DuckStation (`tools/third_party/duckstation/`, set up by
   `duckstation_setup.py`: faithful picture, start paused, recorder on F9) with the version's disc
   image straight from `originals/media/`, which is only read. Or, with `--attach PID`, uses a
   DuckStation that is already running and paused.
2. Presses F9 in DuckStation's window (DuckStation's own recorder: the emulated picture and sound,
   frame for frame, into an MP4 file), checks that the video file appeared, then presses Space to
   unpause. The keys go to that one window only (`winkeys.py`).
3. Waits the given number of seconds.
4. Presses F9 again to stop the recorder, waits until the file is complete, and closes DuckStation.
5. Moves the video to `reference/captures/<version>/<name>.mp4` (git-ignored, never shared) and
   prints its length, picture size, frame rate and sound format (from ffprobe). DuckStation
   starts a new file whenever the console changes its display mode (between a film and the
   menus, for example); a recording in several files is saved as `<name>_p01.mp4`,
   `<name>_p02.mp4` and so on, in order.

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\capture\\ps1_capture.py VERSION SECONDS [--name NAME]
        [--attach PID]
VERSION: ps1_usa, ps1_eur, ps1_ger or ps1_jpn. The default NAME is
<version>_handsoff_<date>_<time>.
"""
import argparse
import datetime
import glob
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import winkeys  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EMU = os.path.join(ROOT, "tools", "third_party", "duckstation")
EXE = os.path.join(EMU, "duckstation-qt-x64-ReleaseLTCG.exe")
VIDEOS = os.path.join(EMU, "videos")
VERSIONS = ("ps1_usa", "ps1_eur", "ps1_ger", "ps1_jpn")


def disc_of(version):
    """The cue sheet of a version's disc image in originals/media."""
    cues = glob.glob(os.path.join(ROOT, "originals", "media", version, "**", "*.cue"), recursive=True)
    if len(cues) != 1:
        sys.exit(f"expected one .cue file for {version}, found {len(cues)}")
    return cues[0]


def videos():
    return set(glob.glob(os.path.join(VIDEOS, "*.mp4")))


def parts_of(first):
    """All files of one recording, in order. DuckStation starts a new file (`<stem>_part002.mp4`,
    ...) when the console changes its display mode, for example between a film and the menus."""
    stem = os.path.splitext(first)[0]
    rest = sorted(glob.glob(glob.escape(stem) + "_part*.mp4"))
    return [first] + rest


def wait_new_file(before, timeout):
    end = time.time() + timeout
    while time.time() < end:
        new = videos() - before
        if new:
            return new.pop()
        time.sleep(0.25)
    return None


def wait_stable(path, timeout=30.0):
    """Wait until the file stops growing (the recorder has finished writing it)."""
    last, still, end = -1, 0, time.time() + timeout
    while time.time() < end:
        size = os.path.getsize(path) if os.path.exists(path) else -1
        still = still + 1 if size == last and size > 0 else 0
        if still >= 4:
            return True
        last = size
        time.sleep(0.5)
    return False


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration:stream=codec_type,codec_name,width,height,"
                          "avg_frame_rate,sample_rate,channels", "-of", "json", path],
                         capture_output=True, text=True, check=False)
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version", choices=VERSIONS)
    parser.add_argument("seconds", type=float, help="how long to record")
    parser.add_argument("--name", help="file name without .mp4")
    parser.add_argument("--attach", type=int, metavar="PID",
                        help="use this running, paused DuckStation instead of starting one")
    args = parser.parse_args()

    os.makedirs(VIDEOS, exist_ok=True)
    if args.attach:
        pid, proc = args.attach, None
    else:
        cue = disc_of(args.version)
        proc = subprocess.Popen([EXE, "-batch", "-nogui", "-fastboot", "--", cue], cwd=EMU)
        pid = proc.pid
        print(f"started DuckStation (process {pid}) with {os.path.relpath(cue, ROOT)}")
    hwnd = winkeys.main_window(pid)
    time.sleep(1.0)

    before = videos()
    winkeys.press(hwnd, "F9")
    video = wait_new_file(before, 8.0)
    if not video:
        sys.exit("F9 did not start DuckStation's recorder (no new file in its videos folder); "
                 "DuckStation is left open and paused")
    print(f"recorder started: {os.path.basename(video)}")
    winkeys.press(hwnd, "Space")
    started = time.time()
    print(f"unpaused; recording {args.seconds:.0f} s")
    while time.time() - started < args.seconds:
        time.sleep(min(30.0, args.seconds - (time.time() - started)))
        parts = parts_of(video)
        size = sum(os.path.getsize(p) for p in parts)
        print(f"  {time.time() - started:5.0f} s, {len(parts)} file(s), {size / 1e6:7.1f} MB")

    winkeys.press(hwnd, "F9")
    complete = wait_stable(parts_of(video)[-1])
    print("recorder stopped" + ("" if complete else " (file still changing after 30 s)"))
    winkeys.close(hwnd)
    if proc is not None:
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            print("DuckStation did not close within 30 s; it is left running")
    else:
        time.sleep(3.0)

    name = args.name or f"{args.version}_handsoff_{datetime.datetime.now():%Y%m%d_%H%M%S}"
    dest_dir = os.path.join(ROOT, "reference", "captures", args.version)
    os.makedirs(dest_dir, exist_ok=True)
    parts = parts_of(video)
    for number, part in enumerate(parts, 1):
        suffix = "" if len(parts) == 1 else f"_p{number:02d}"
        dest = os.path.join(dest_dir, f"{name}{suffix}.mp4")
        shutil.move(part, dest)
        describe(dest)
    return 0


def describe(path):
    """Print a saved file's size, length, picture and sound format."""
    info = probe(path)
    line = (f"saved {os.path.relpath(path, ROOT)} ({os.path.getsize(path) / 1e6:.1f} MB, "
            f"{float(info.get('format', {}).get('duration', 0)):.1f} s)")
    for s in info.get("streams", []):
        if s.get("codec_type") == "video":
            line += (f"; video {s.get('codec_name')} {s.get('width')} x {s.get('height')} at "
                     f"{s.get('avg_frame_rate')} frames a second")
        elif s.get("codec_type") == "audio":
            line += f"; sound {s.get('codec_name')} {s.get('sample_rate')} Hz x {s.get('channels')}"
    print(line)


if __name__ == "__main__":
    sys.exit(main())
