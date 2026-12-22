"""duckstation_setup.py: set up the portable DuckStation for faithful PS1 reference captures.

The reference captures (Phase 3) must show what a real PlayStation shows, not an improved
picture. DuckStation's defaults include enhancements, so this tool writes the settings for a
plain, faithful run into the emulator's own folder (`tools/third_party/duckstation/`,
git-ignored) and nowhere else.

What it does:

* Portable mode: an empty `portable.txt` next to the program. DuckStation then keeps its
  settings, memory cards, screenshots and videos in its own folder instead of the user's
  Documents folder.
* BIOS: copies the user's PS1 BIOS images from `originals/media/ps1_bios/` into the emulator's
  own `bios` folder, where it looks for them. They are Sony firmware: they stay local (the
  folder is git-ignored) and are never shared.
* Faithful picture:
  - the software renderer at the console's own resolution;
  - the console's own dithering (DuckStation's default "TrueColor" smooths it away);
  - no texture filtering, no geometry correction (PGXP), no widescreen hack.
* Clean captures: no on-screen messages or status icons, which could appear in the video.
* Built-in recorder (picture and sound, MP4 through Windows' Media Foundation encoder):
  640 x 480 at 12 Mbit/s, AAC sound at 192 kbit/s, started and stopped with F9. Videos are
  written to the emulator's `videos` folder.
* Running:
  - start paused, so a recording can begin before the first frame (F9, then Space);
  - no "save state on exit", no exit confirmation;
  - no update check at start (no network);
  - no first-start wizard.

DuckStation must have been started once in portable mode, so that `settings.ini` exists with all
its default keys. The tool only changes the keys listed in SETTINGS and adds those that are
missing.

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\capture\\duckstation_setup.py [--dry-run]
"""
import argparse
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EMU = os.path.join(ROOT, "tools", "third_party", "duckstation")
BIOS_SRC = os.path.join(ROOT, "originals", "media", "ps1_bios", "ps1 bios")

SETTINGS = {
    "Main": {
        "SetupWizardIncomplete": "false",
        "ConfirmPowerOff": "false",
        "SaveStateOnExit": "false",
        "StartPaused": "true",
        "PauseOnFocusLoss": "false",
        "EnableDiscordPresence": "false",
    },
    "AutoUpdater": {"CheckAtStartup": "false"},
    "GPU": {
        "Renderer": "Software",
        "ResolutionScale": "1",
        "DitheringMode": "Unscaled",
        "TextureFilter": "Nearest",
        "SpriteTextureFilter": "Nearest",
        "PGXPEnable": "false",
        "WidescreenHack": "false",
    },
    "Display": {
        "ShowOSDMessages": "false",
        "ShowStatusIndicators": "false",
        "Scaling": "BilinearSharp",
    },
    "MediaCapture": {
        "Backend": "MediaFoundation",
        "VideoContainer": "mp4",
        "VideoAutoSize": "false",
        "VideoWidth": "640",
        "VideoHeight": "480",
        "VideoBitrate": "12000",
        "AudioBitrate": "192",
    },
    "Hotkeys": {"ToggleMediaCapture": "Keyboard/F9"},
}


def apply(lines, settings):
    """Return the new lines of an INI file with the given {section: {key: value}} applied, and a
    list of (section, key, old, new) changes. Missing keys are added at the end of their section;
    missing sections are added at the end of the file."""
    out, changes, section, seen = [], [], None, set()

    def flush(sec):
        for key, value in settings.get(sec, {}).items():
            if (sec, key) not in seen:
                out.append(f"{key} = {value}")
                changes.append((sec, key, None, value))
                seen.add((sec, key))

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if section is not None:
                while out and out[-1] == "":
                    out.pop()
                flush(section)
                out.append("")
            section = stripped[1:-1]
            out.append(line)
            continue
        if section in settings and "=" in line:
            key, old = (part.strip() for part in line.split("=", 1))
            if key in settings[section]:
                new = settings[section][key]
                seen.add((section, key))
                if old != new:
                    changes.append((section, key, old, new))
                out.append(f"{key} = {new}")
                continue
        out.append(line)
    if section is not None:
        flush(section)
    present = {s for s, _ in seen}
    for sec in settings:
        if sec not in present and not any(k for (s, k) in seen if s == sec):
            out.extend(["", f"[{sec}]"])
            flush(sec)
    return out, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="show the changes, write nothing")
    args = parser.parse_args()

    ini = os.path.join(EMU, "settings.ini")
    if not os.path.isfile(ini):
        sys.exit(f"{ini} not found: start DuckStation once in portable mode first "
                 "(an empty portable.txt next to the program), then run this tool again.")
    with open(ini, encoding="utf-8") as f:
        lines = f.read().splitlines()
    new, changes = apply(lines, SETTINGS)
    for sec, key, old, value in changes:
        print(f"[{sec}] {key}: {old if old is not None else '(missing)'} -> {value}")
    if not changes:
        print("settings.ini already has the reference settings")

    bios_dst = os.path.join(EMU, "bios")
    copies = []
    if os.path.isdir(BIOS_SRC):
        for name in sorted(os.listdir(BIOS_SRC)):
            src, dst = os.path.join(BIOS_SRC, name), os.path.join(bios_dst, name)
            if os.path.isfile(src) and not os.path.isfile(dst):
                copies.append((src, dst))
    for src, dst in copies:
        print(f"BIOS: copy {os.path.basename(src)} to the emulator's bios folder")
    marker = os.path.join(EMU, "portable.txt")
    if not os.path.isfile(marker):
        print("portable.txt: create")

    if args.dry_run:
        print("(dry run: nothing written)")
        return 0
    if changes:
        with open(ini, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(new) + "\n")
    os.makedirs(bios_dst, exist_ok=True)
    for src, dst in copies:
        shutil.copyfile(src, dst)
    if not os.path.isfile(marker):
        open(marker, "w").close()
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
