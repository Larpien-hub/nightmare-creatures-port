"""test_install.py: lay out the unchanged PC game in port/game/ the way its installer did, and
show what the program will find when it starts.

Why
---
Phase 3 begins by running the original program, unchanged, on today's Windows. The 1997 CD
installs through InstallShield 5.1 (the CD's INSTALL/ folder). Its file archive DATA1.CAB is
empty: the setup copies the CD's DATA/ folder (the program NC.EXE, the setup program NCSETUP.EXE
and its card list NCSETUP.INI, the levels MAP0 to MAP10, the pictures PIC and the sounds WAV) into
the chosen folder, then writes a registry key. We do not run that installer, because it writes to
the system. This tool copies the same files from our extracted copy of your CD instead.

What NC.EXE needs at start (read in its code; docs/engine/pc-system.md, "What the program needs
to start"):
  * to be started from its own folder: it takes the install folder from the working folder;
  * that folder must not be on a CD drive;
  * a CD drive, one of the first five, holding DATA\\MAP0\\Map0.001 (the CD check) and the videos
    in CRH\\. The volume name is not checked;
  * a display mode of 640 x 480 in 16-bit colour;
  * the registry key HKLM\\SOFTWARE\\Activision\\Nightmare Creatures, which it creates when it is
    missing. Without the value HAL\\EnableHAL it lists only its software renderer.

Commands
  layout    copy the CD's DATA folder into port/game/, checking every file against our hash list
            of the extracted CD (docs/hashes/work_win_iso_disc.tsv). NC.EXE must be the
            1997-12-04 build of version 1.0. Files already in place are left alone, and so are
            the files the game writes there (the saves nightmare.0 to nightmare.5).
  films     copy the CD's films (its CRH folder: ACT, INT, END and GO.CRH, 51 MB) into
            port/game/CRH, each checked against the same hash list. The unchanged program plays
            them from the CD; with the proxy's no_cd patch (below) it plays them from here.
  music     copy the game's music, the CD-audio tracks 2 to 25, into port/game/MUSIC as
            track02.wav to track25.wav (24 files, about 500 MB), each checked against our hash
            list. They come from our extracted copy of the USA PlayStation disc: its tracks 2 to
            25 are the same recording as the PC CD's, bit for bit, while the image of the PC CD
            is a jittery rip whose track points are misplaced (docs/INVENTORY.md, 4.6 and 6.4).
            The PlayStation's track 26 (3 minutes of silence) is not on the PC CD and is left
            out. With the proxy's music player ([music] in ncport.ini) the game plays them as
            its CD music; without it they do nothing.
  demos     copy the six attract-demo recordings of the European PlayStation disc into
            port/game/DEMO as MAP02.DEM, MAP04.DEM, MAP07.DEM, MAP10.DEM, MAP11.DEM and
            MAP12.DEM (1 to 2 KB each: per frame the pad buttons and the clock step, ended by
            "ALAN"). The PC's level files are Europe's with exactly these blocks cut out
            (docs/formats/level-data.md, "Attract-demo recording"). Each source file is checked
            against our hash list of the extracted disc (docs/hashes/work_ps1_eur_disc.tsv), and
            each block against its own SHA-256 below. With the proxy's attract_demos patch the
            title menu plays them as on PS1 Europe; without it they do nothing.
            It also writes MAPnn.RCH next to each: the attack reaches that differ. An enemy
            chooses among the attacks whose reach (word +0x0E of the animation record) is
            longer than its distance to the hero (do_perso_phase_attak), and the PC's level
            files carry slightly different reaches from Europe's, so a recorded demo drifts
            out of step on the PC. Each entry: the animation's name (8 bytes), its offset in
            the unpacked PC file (u32), the PC value and Europe's (u16 each). Animations are
            matched by name, and the record's size (+0x0C) must agree. The patch puts
            Europe's values in place only for the demo (docs/PROXY.md, attract_demos).
  iso       write the CD's data track as a plain image file, work/win_iso/nc_pc_data.iso, which
            Windows 10 and 11 can mount as a CD drive. Only the unchanged program needs it (the
            CD check and the videos). An .iso holds no audio tracks, so the game has no music.
  wrapper   dgvoodoo2: put dgVoodoo2's DirectDraw and Direct3D DLLs (DDraw.dll, D3DImm.dll) and a
            dgVoodoo.conf with our settings (DGVOODOO_SETTINGS below) into port/game/. Windows
            looks for these DLLs in the program's own folder first, so the game then draws
            through dgVoodoo2. Nothing is installed. --fullscreen keeps dgVoodoo2's full screen.
            none: take them out again, so the game uses Windows' own DirectDraw.
  proxy     on: put the port's proxy DLL, port/build/WINMM.dll (built by port/build.py), into
            port/game/, with its settings ncport.ini from port/src/winmm/ unless port/game/ already
            has one (yours is kept). Windows then loads it instead of its own winmm.dll; it passes
            every call on, logs into port/game/ncport.log and applies the patches switched on in
            ncport.ini (docs/PROXY.md). NC.EXE itself is not changed.
            off: take our WINMM.dll out again (a WINMM.dll that is not ours is left alone);
            ncport.ini and the last ncport.log stay, and do nothing without the DLL.
  status    what the program will find, read only: the files, the wrapper and the proxy in
            port/game/, the drives in the order the program numbers them, the CD check, and the
            registry key in every place Windows may keep it.
  registry  the game's key where the game reads it. --place port (the default): the port's
            per-user key HKCU\\Software\\Activision\\Nightmare Creatures, which NC.EXE uses with the
            proxy's settings_per_user patch (docs/PROXY.md). --place virtualstore: the per-user copy
            where Windows looks first for the unchanged 32-bit program without administrator rights
            (HKCU\\Software\\Classes\\VirtualStore\\MACHINE\\SOFTWARE\\WOW6432Node\\Activision\\
            Nightmare Creatures):
              create   the key and its four folders (HAL, VideoMode, Sound, Control), no values.
                       The unchanged program cannot create the key itself (docs/PC_RUNS.md);
              hal on   HAL\\EnableHAL = 1, as the setup program writes it: the hardware renderers
                       are listed (off: the value is removed);
              remove   the whole key (and "Activision", if nothing else is left in it).
            Allowed by the user on 2026-12-06 for the test runs. It writes nowhere else.

Apart from the registry command, nothing here writes to originals/, to the registry or to the
system. Mounting the image and running the game are separate steps, taken only with the user's
OK.

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\port\\test_install.py layout
    .venv\\Scripts\\python.exe -I tools\\port\\test_install.py iso
    .venv\\Scripts\\python.exe -I tools\\port\\test_install.py wrapper dgvoodoo2
    .venv\\Scripts\\python.exe -I tools\\port\\test_install.py proxy on
    .venv\\Scripts\\python.exe -I tools\\port\\test_install.py status
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "disc"))
from cdimage import Disc, decode, pvd_info, volume_descriptors  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "tools", "formats"))
from rs_unpack import rs_unpack  # noqa: E402

GAME = os.path.join(ROOT, "port", "game")
CD_TREE = os.path.join(ROOT, "work", "win_iso", "disc", "fs")
CD_HASHES = os.path.join(ROOT, "docs", "hashes", "work_win_iso_disc.tsv")
# The music: the USA PlayStation disc's CD-audio tracks 2-25, the same recording as the PC CD's.
MUSIC_SOURCE = os.path.join(ROOT, "work", "ps1_usa", "disc", "audio")
MUSIC_HASHES = os.path.join(ROOT, "docs", "hashes", "work_ps1_usa_disc.tsv")
MUSIC_TRACKS = [f"track{n:02d}.wav" for n in range(2, 26)]
# The attract-demo recordings: PS1 Europe's level files (extracted disc), where each block starts
# (entry 0, "00 00 01 00") and how long it is up to and with "ALAN" and its zero word.
DEMO_SOURCE = os.path.join(ROOT, "work", "ps1_eur", "disc", "fs")
DEMO_HASHES = os.path.join(ROOT, "docs", "hashes", "work_ps1_eur_disc.tsv")
DEMOS = [  # (level, file below fs/, offset, length, SHA-256 of the block)
    (2, "MAP1/MAP2.004", 0x08b8d4, 1048, "964a9fbcf1e1783a0c5c9fccd3bdcb30a693c6c2e6623684d013927159eeef9e"),
    (4, "MAP2/MAP4.008", 0x084308, 1824, "b0d4857a6b90721d0a58e894fcfaebae5d0e1f349a47d2c04471d45fa82c73bb"),
    (7, "MAP3/MAP7.004", 0x089714, 1664, "ce0c0912fabaf114152af63b5e942ab737893479e0f266c452c7d7bfdbf67ebf"),
    (10, "MAP5/MAP10.004", 0x085fd8, 2048, "1d5d3594adf99bd924cc8a67f7a18995291da8764123a517bebd78c4ea69c84a"),
    (11, "MAP5/MAP11.008", 0x080530, 1748, "24f00dd3c693e5bbf95a69ed876582c459aade016d04475d377863ff7c9768c9"),
    (12, "MAP6/MAP12.008", 0x082f64, 1480, "355ac2940c3c3853ccd6b17a30a56697e3d5c795a16d37d605098c632ca3c41f"),
]
CUE = os.path.join(ROOT, "originals", "media", "win_iso", "Nightmare Creatures ISO",
                   "nightmare_creatures.cue")
ISO = os.path.join(ROOT, "work", "win_iso", "nc_pc_data.iso")
DGVOODOO = os.path.join(ROOT, "tools", "third_party", "dgvoodoo2")

# NC.EXE as pressed on the CD: build 1.0, linked 1997-12-04 17:45:07 UTC (docs/INVENTORY.md).
NC_EXE_SHA256 = "15101c877e3fae8376e434847fb07b773fac0f34a8357288946305c1d5bcfd14"

# dgVoodoo2's DirectX 1-7 DLLs (32-bit). DirectX 8 and 9 are not used by the game.
WRAPPER_DLLS = ("DDraw.dll", "D3DImm.dll")

# The port's proxy DLL (port/build.py) and its settings.
PROXY_BUILT = os.path.join(ROOT, "port", "build", "WINMM.dll")
PROXY_INI = os.path.join(ROOT, "port", "src", "winmm", "ncport.ini")
PROXY_MARK = b"ncport WINMM.dll"   # the start of its first log line: in every build of ours

# Our dgVoodoo2 settings for the test runs. Everything else keeps dgVoodoo2's own default.
DGVOODOO_SETTINGS = {
    "General": {
        "FullScreenMode": "false",      # draw in a window: safe to watch, and capturable
        "CaptureMouse": "false",        # leave the mouse pointer free
        "CenterAppWindow": "true",      # put that window in the middle of the screen
    },
    "DirectX": {
        "VRAM": "256",                  # dgVoodoo2's default, kept on purpose: the program
                                        # rejects every mode with 2 GB or more (R04)
        "dgVoodooWatermark": "true",    # dgVoodoo2's logo in a corner shows it is in use
        # FullScreenMode above decides window or full screen. dgVoodoo2's default (true) lets the
        # game's own request for exclusive full screen win instead (found 2026-12-18: the display
        # was switched to 640 x 480), and then no other window can show over the game, which the
        # port's own renderer needs ([render] output=screen, docs/engine/renderer.md 8.3)
        "AppControlledScreenMode": "false",
        # Phase 6 picture quality (run "hq 1", docs/PROXY.md "Picture quality"): the game makes
        # no mipmaps and filters bilinearly; dgVoodoo2 adds mipmaps, 16x anisotropic filtering
        # and 4x multisampling (every Direct3D 11 card has 4x)
        "Filtering": "16",
        "Mipmapping": "autogen_bilinear",
        "Antialiasing": "4x",
    },
}

HKEY_LOCAL_MACHINE = 0x80000002
HKEY_CURRENT_USER = 0x80000001
# Where Windows may keep the game's key. A 32-bit program's HKLM\SOFTWARE is HKLM\SOFTWARE\
# WOW6432Node on 64-bit Windows; a 1997 program without administrator rights has its writes
# there sent to a per-user copy in HKCU (UAC registry virtualisation).
GAME_KEY = r"Activision\Nightmare Creatures"
REGISTRY_PLACES = (
    ("machine, 32-bit programs", HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node" + "\\" + GAME_KEY),
    ("machine, 64-bit programs", HKEY_LOCAL_MACHINE, r"SOFTWARE" + "\\" + GAME_KEY),
    ("per-user copy, 32-bit", HKEY_CURRENT_USER,
     r"Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node" + "\\" + GAME_KEY),
    ("per-user copy, 64-bit", HKEY_CURRENT_USER,
     r"Software\Classes\VirtualStore\MACHINE\SOFTWARE" + "\\" + GAME_KEY),
    ("the port's per-user key (settings_per_user)", HKEY_CURRENT_USER,
     r"Software" + "\\" + GAME_KEY),
)
REG_TYPES = {0: "NONE", 1: "SZ", 2: "EXPAND_SZ", 3: "BINARY", 4: "DWORD", 7: "MULTI_SZ",
             11: "QWORD"}
DRIVE_TYPES = {0: "unknown", 1: "no root", 2: "removable", 3: "fixed disk", 4: "network",
               5: "CD drive", 6: "RAM disk"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def cd_hashes(folder="fs/DATA/", manifest=CD_HASHES):
    """{path below folder: sha256} from our hash list of an extracted disc (the PC CD's unless
    another manifest is given)."""
    out = {}
    with open(manifest, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            cols = line.rstrip("\n").split("\t")
            if cols[5].startswith(folder):
                out[cols[5][len(folder):]] = cols[4]
    return out


def no_cd_on():
    """True if our proxy is in port/game and its no_cd patch is not switched off there."""
    import configparser
    dll = os.path.join(GAME, "WINMM.dll")
    if not (os.path.isfile(dll) and is_our_proxy(dll)):
        return False
    ini = configparser.ConfigParser(inline_comment_prefixes=(";",))
    ini.read(os.path.join(GAME, "ncport.ini"), encoding="utf-8")
    return ini.get("patches", "no_cd", fallback="1").strip() != "0"


# ----------------------------------------------------------------------------------- layout

def cmd_layout(_args):
    source = os.path.join(CD_TREE, "DATA")
    if not os.path.isdir(source):
        print(f"{source} is missing: extract the PC CD first with tools/disc/cdimage.py extract")
        return 1
    expected = cd_hashes()
    os.makedirs(GAME, exist_ok=True)
    copied = kept = size = 0
    problems = []
    for folder, _dirs, files in os.walk(source):
        for name in sorted(files):
            src = os.path.join(folder, name)
            rel = os.path.relpath(src, source).replace(os.sep, "/")
            want = expected.get(rel)
            if want is None:
                problems.append(f"{rel}: not in {os.path.basename(CD_HASHES)}")
                continue
            dst = os.path.join(GAME, *rel.split("/"))
            if os.path.isfile(dst) and sha256(dst) == want:
                kept += 1
                continue
            if sha256(src) != want:
                problems.append(f"{rel}: the extracted copy does not match the hash list")
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            if sha256(dst) != want:
                problems.append(f"{rel}: the copy in port/game does not match")
                continue
            copied += 1
            size += os.path.getsize(dst)
    missing = [rel for rel in expected if not os.path.isfile(os.path.join(GAME, *rel.split("/")))]
    exe = os.path.join(GAME, "NC.EXE")
    print(f"port/game: {copied} file(s) copied ({size / 1e6:.1f} MB), {kept} already in place, "
          f"{len(expected) - len(missing)} of {len(expected)} CD files present")
    if os.path.isfile(exe):
        ok = sha256(exe) == NC_EXE_SHA256
        print(f"NC.EXE: {'build 1.0 of 1997-12-04, unchanged' if ok else 'NOT the CD build 1.0'}")
        if not ok:
            problems.append("NC.EXE differs from the CD's")
    for p in problems + [f"{rel}: missing" for rel in missing]:
        print("  problem:", p)
    return 1 if problems or missing else 0


# ------------------------------------------------------------------------------------ films

def cmd_films(_args):
    if not os.path.isfile(os.path.join(GAME, "NC.EXE")):
        print("port/game has no NC.EXE: run 'layout' first")
        return 1
    source, dest = os.path.join(CD_TREE, "CRH"), os.path.join(GAME, "CRH")
    expected = cd_hashes("fs/CRH/")
    os.makedirs(dest, exist_ok=True)
    copied = kept = size = 0
    problems = []
    for name, want in sorted(expected.items()):
        src, dst = os.path.join(source, name), os.path.join(dest, name)
        if os.path.isfile(dst) and sha256(dst) == want:
            kept += 1
            continue
        if not os.path.isfile(src) or sha256(src) != want:
            problems.append(f"{name}: the extracted copy is missing or does not match the hash list")
            continue
        shutil.copyfile(src, dst)
        if sha256(dst) != want:
            problems.append(f"{name}: the copy in port/game/CRH does not match")
            continue
        copied += 1
        size += os.path.getsize(dst)
    print(f"port/game/CRH: {copied} film(s) copied ({size / 1e6:.1f} MB), {kept} already in "
          f"place, of {len(expected)} on the CD")
    for p in problems:
        print("  problem:", p)
    return 1 if problems else 0


# ------------------------------------------------------------------------------------ music

def cmd_music(_args):
    if not os.path.isfile(os.path.join(GAME, "NC.EXE")):
        print("port/game has no NC.EXE: run 'layout' first")
        return 1
    dest = os.path.join(GAME, "MUSIC")
    listed = cd_hashes("audio/", MUSIC_HASHES)
    os.makedirs(dest, exist_ok=True)
    copied = kept = size = 0
    problems = []
    for name in MUSIC_TRACKS:
        want = listed.get(name)
        src, dst = os.path.join(MUSIC_SOURCE, name), os.path.join(dest, name)
        if want is None:
            problems.append(f"{name}: not in the hash list {os.path.relpath(MUSIC_HASHES, ROOT)}")
            continue
        if os.path.isfile(dst) and sha256(dst) == want:
            kept += 1
            continue
        if not os.path.isfile(src) or sha256(src) != want:
            problems.append(f"{name}: the extracted copy is missing or does not match the hash "
                            "list (tools/disc/cdimage.py extract for ps1_usa)")
            continue
        shutil.copyfile(src, dst)
        if sha256(dst) != want:
            problems.append(f"{name}: the copy in port/game/MUSIC does not match")
            continue
        copied += 1
        size += os.path.getsize(dst)
    print(f"port/game/MUSIC: {copied} track(s) copied ({size / 1e6:.1f} MB), {kept} already in "
          f"place, of {len(MUSIC_TRACKS)} (tracks 2 to 25)")
    for p in problems:
        print("  problem:", p)
    return 1 if problems else 0


def anm_reaches(data):
    """Attack reaches of a level file: {name: (offset of the record, size, reach)}.
    An animation record starts with its name, "P" + two digits + five letters, digits or "_";
    byte 9 = its number of keyframes, +0x0C its size, +0x0E the reach (0 for non-attacks)."""
    found = {}
    for i in range(0, len(data) - 0x30, 4):
        nm = data[i:i + 8]
        if not (nm[:1] == b"P" and nm[1:3].isdigit()
                and all(48 <= c <= 57 or 65 <= c <= 90 or c == 95 for c in nm[3:8])):
            continue
        if not 2 <= data[i + 9] <= 60:
            continue
        size = int.from_bytes(data[i + 0x0C:i + 0x0E], "little")
        reach = int.from_bytes(data[i + 0x0E:i + 0x10], "little")
        if 0 < reach < 4096 and nm not in found:
            found[nm] = (i, size, reach)
    return found


def reach_table(pc_packed, eu_file, offset, length):
    """The entries of MAPnn.RCH: the attacks whose reach differs between PC and Europe."""
    pc = rs_unpack(pc_packed)[0]
    eu = eu_file[:offset] + eu_file[offset + length:]
    pcr, eur = anm_reaches(pc), anm_reaches(eu)
    out = b""
    for nm, (at, size, reach) in sorted(pcr.items(), key=lambda kv: kv[1][0]):
        if nm in eur and eur[nm][1] == size and eur[nm][2] != reach:
            out += nm + (at + 0x0E).to_bytes(4, "little") + reach.to_bytes(2, "little") \
                + eur[nm][2].to_bytes(2, "little")
    return out


def cmd_demos(_args):
    if not os.path.isfile(os.path.join(GAME, "NC.EXE")):
        print("port/game has no NC.EXE: run 'layout' first")
        return 1
    dest = os.path.join(GAME, "DEMO")
    listed = cd_hashes("fs/", DEMO_HASHES)
    pc_listed = {k[len("DATA/"):]: v for k, v in cd_hashes("fs/").items() if k.startswith("DATA/")}
    reaches = 0
    os.makedirs(dest, exist_ok=True)
    written = kept = 0
    problems = []
    for level, name, offset, length, want in DEMOS:
        dst = os.path.join(dest, f"MAP{level:02d}.DEM")
        src = os.path.join(DEMO_SOURCE, *name.split("/"))
        pc_src = os.path.join(CD_TREE, "DATA", *name.split("/"))
        if os.path.isfile(src) and os.path.isfile(pc_src) and name in listed \
                and sha256(src) == listed[name] and sha256(pc_src) == pc_listed.get(name):
            with open(src, "rb") as f:
                eu_file = f.read()
            with open(pc_src, "rb") as f:
                table = reach_table(f.read(), eu_file, offset, length)
            with open(os.path.join(dest, f"MAP{level:02d}.RCH"), "wb") as f:
                f.write(table)
            reaches += len(table) // 16
        else:
            problems.append(f"{name}: no reach table (the PC or PS1 Europe copy is missing or "
                            "does not match its hash list)")
        if os.path.isfile(dst) and sha256(dst) == want:
            kept += 1
            continue
        if name not in listed or not os.path.isfile(src) or sha256(src) != listed[name]:
            problems.append(f"{name}: the extracted copy is missing or does not match the hash list "
                            "(tools/disc/cdimage.py extract for ps1_eur)")
            continue
        with open(src, "rb") as f:
            f.seek(offset)
            block = f.read(length)
        if hashlib.sha256(block).hexdigest() != want:
            problems.append(f"{name}: the block at {offset:#x} is not the expected recording")
            continue
        with open(dst, "wb") as f:
            f.write(block)
        written += 1
    print(f"port/game/DEMO: {written} recording(s) written, {kept} already in place, of "
          f"{len(DEMOS)} (levels {', '.join(str(d[0]) for d in DEMOS)}; from PS1 Europe); "
          f"{reaches} attack reach(es) that differ from Europe's in MAPnn.RCH")
    for p in problems:
        print("  problem:", p)
    return 1 if problems else 0


# -------------------------------------------------------------------------------------- iso

def cmd_iso(args):
    out = os.path.abspath(args.out)
    if os.path.commonpath([out, os.path.join(ROOT, "originals")]) == os.path.join(ROOT, "originals"):
        print("refusing to write into originals/")
        return 1
    disc = Disc(args.cue)
    pvd = next((d for _lba, kind, d in volume_descriptors(disc) if kind == 1), None)
    if pvd is None:
        print("no ISO 9660 volume on the data track")
        return 1
    info = pvd_info(pvd)
    blocks, block_size = info["volume_space_size"], info["logical_block_size"]
    if block_size != 2048:
        print(f"unexpected block size {block_size}")
        return 1
    print(f"volume {info['volume_id']!r}: {blocks} blocks of 2048 bytes "
          f"({blocks * 2048 / 1e6:.1f} MB), data track starts at sector {disc.data.lba}")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    h, other = hashlib.sha256(), 0
    with open(out + ".part", "wb") as f:
        lba, end = disc.data.lba, disc.data.lba + blocks
        while lba < end:
            count = min(2048, end - lba)
            raw = disc.raw(lba, count)
            if len(raw) != count * 2352:
                print(f"the image ends early at sector {lba + len(raw) // 2352}")
                return 1
            for k in range(count):
                kind, payload = decode(raw[k * 2352:(k + 1) * 2352])
                if kind != "M1":
                    other += 1
                payload = payload[:2048]
                f.write(payload)
                h.update(payload)
            lba += count
    os.replace(out + ".part", out)
    print(f"wrote {out}: {os.path.getsize(out)} bytes, sha256 {h.hexdigest()}")
    if other:
        print(f"  note: {other} sector(s) were not Mode 1; their 2048 payload bytes were copied")
    return 0


# ---------------------------------------------------------------------------------- wrapper

def dgvoodoo_conf(fullscreen):
    """dgVoodoo2's shipped dgVoodoo.conf with DGVOODOO_SETTINGS applied."""
    with open(os.path.join(DGVOODOO, "dgVoodoo.conf"), encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    settings = {s: dict(v) for s, v in DGVOODOO_SETTINGS.items()}
    if fullscreen:
        settings["General"]["FullScreenMode"] = "true"
    section, done = None, set()
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            continue
        if stripped.startswith(";") or "=" not in stripped or section not in settings:
            continue
        key, _, _old = line.partition("=")
        name = key.strip()
        if name in settings[section]:
            lines[i] = f"{key}= {settings[section][name]}"
            done.add((section, name))
    wanted = {(s, k) for s, v in settings.items() for k in v}
    if wanted - done:
        raise SystemExit(f"dgVoodoo.conf has no setting {sorted(wanted - done)}")
    return "\n".join(lines) + "\n"


def cmd_wrapper(args):
    if not os.path.isfile(os.path.join(GAME, "NC.EXE")):
        print("port/game has no NC.EXE: run 'layout' first")
        return 1
    source = os.path.join(DGVOODOO, "MS", "x86")
    if args.kind == "dgvoodoo2":
        for name in WRAPPER_DLLS:
            shutil.copyfile(os.path.join(source, name), os.path.join(GAME, name))
        with open(os.path.join(GAME, "dgVoodoo.conf"), "w", encoding="utf-8", newline="\r\n") as f:
            f.write(dgvoodoo_conf(args.fullscreen))
        print(f"dgVoodoo2 in port/game: {', '.join(WRAPPER_DLLS)}, dgVoodoo.conf "
              f"({'full screen' if args.fullscreen else 'in a window'})")
        return 0
    removed = []
    for name in WRAPPER_DLLS:
        path = os.path.join(GAME, name)
        if os.path.isfile(path):
            if sha256(path) != sha256(os.path.join(source, name)):
                print(f"{name} in port/game is not dgVoodoo2's copy: left alone")
                continue
            os.remove(path)
            removed.append(name)
    conf = os.path.join(GAME, "dgVoodoo.conf")
    if os.path.isfile(conf):
        os.remove(conf)
        removed.append("dgVoodoo.conf")
    print(f"removed from port/game: {', '.join(removed) or 'nothing'}; the game uses Windows' "
          f"own DirectDraw")
    return 0


# ------------------------------------------------------------------------------------ proxy

def is_our_proxy(path):
    with open(path, "rb") as f:
        return PROXY_MARK in f.read()


def cmd_proxy(args):
    if not os.path.isfile(os.path.join(GAME, "NC.EXE")):
        print("port/game has no NC.EXE: run 'layout' first")
        return 1
    dll, ini = os.path.join(GAME, "WINMM.dll"), os.path.join(GAME, "ncport.ini")
    if args.state == "on":
        if not os.path.isfile(PROXY_BUILT):
            print("there is no port/build/WINMM.dll: build it with port/build.py winmm")
            return 1
        if os.path.isfile(dll) and not is_our_proxy(dll):
            print("port/game has a WINMM.dll that is not ours: left alone, nothing changed")
            return 1
        shutil.copyfile(PROXY_BUILT, dll)
        kept = os.path.isfile(ini)
        if not kept:
            shutil.copyfile(PROXY_INI, ini)
        built = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(PROXY_BUILT)))
        print(f"our WINMM.dll is in port/game (built {built}); ncport.ini "
              f"{'kept as it was' if kept else 'copied from port/src/winmm'}")
        return 0
    if not os.path.isfile(dll):
        print("port/game has no WINMM.dll: nothing to take out")
        return 0
    if not is_our_proxy(dll):
        print("the WINMM.dll in port/game is not ours: left alone")
        return 1
    os.remove(dll)
    print("removed our WINMM.dll from port/game: the game uses Windows' own winmm.dll "
          "(ncport.ini and ncport.log stay)")
    return 0


# ----------------------------------------------------------------------------------- status

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if os.name == "nt" else None
advapi32 = ctypes.WinDLL("advapi32") if os.name == "nt" else None


def drives():
    """[(root, Windows drive type, volume name)] in the order Windows lists them, which is the
    order NC.EXE numbers them in (LSYS_InitDirectorySystem)."""
    kernel32.SetErrorMode(0x0001)          # no "insert a disc" message boxes for empty drives
    buf = ctypes.create_string_buffer(512)
    n = kernel32.GetLogicalDriveStringsA(len(buf), buf)
    roots = [r.decode() for r in buf.raw[:n].split(b"\0") if r]
    out = []
    for root in roots:
        kind = kernel32.GetDriveTypeA(root.encode())
        label = ctypes.create_string_buffer(256)
        ok = kernel32.GetVolumeInformationA(root.encode(), label, 256, None, None, None, None, 0)
        out.append((root, kind, label.value.decode(errors="replace") if ok else None))
    return out


def reg_dump(hive, path, depth=0):
    """Print one registry key, its values (raw bytes, read the way the game reads them) and its
    sub-keys. Returns False if the key does not exist."""
    KEY_READ, KEY_WOW64_64KEY = 0x20019, 0x0100
    key = wt.HKEY()
    if advapi32.RegOpenKeyExA(wt.HKEY(hive), path.encode(), 0, KEY_READ | KEY_WOW64_64KEY,
                              ctypes.byref(key)):
        return False
    pad = "    " * (depth + 1)
    try:
        i = 0
        while True:
            name, name_len = ctypes.create_string_buffer(256), wt.DWORD(256)
            data, data_len = ctypes.create_string_buffer(4096), wt.DWORD(4096)
            kind = wt.DWORD()
            if advapi32.RegEnumValueA(key, i, name, ctypes.byref(name_len), None,
                                      ctypes.byref(kind), data, ctypes.byref(data_len)):
                break
            raw = data.raw[:data_len.value]
            shown = raw.hex(" ") if len(raw) <= 48 else raw[:48].hex(" ") + f" ... ({len(raw)} bytes)"
            if kind.value in (1, 2) and raw.rstrip(b"\0").isascii():
                shown = repr(raw.rstrip(b"\0").decode())
            elif kind.value == 4 and len(raw) == 4:
                shown = f"{int.from_bytes(raw, 'little')}"
            label = name.value.decode(errors="replace") or "(default)"
            print(f"{pad}{label} = {shown}  [{REG_TYPES.get(kind.value, kind.value)}]")
            i += 1
        i = 0
        while True:
            sub = ctypes.create_string_buffer(256)
            if advapi32.RegEnumKeyA(key, i, sub, 256):
                break
            print(f"{pad}{sub.value.decode(errors='replace')}\\")
            reg_dump(hive, path + "\\" + sub.value.decode(errors="replace"), depth + 1)
            i += 1
    finally:
        advapi32.RegCloseKey(key)
    return True


def cmd_status(_args):
    if os.name != "nt":
        print("status reads Windows drives and the Windows registry: run it on Windows")
        return 1
    print("port/game")
    exe = os.path.join(GAME, "NC.EXE")
    if not os.path.isfile(exe):
        print("    no NC.EXE: run 'layout'")
    else:
        expected = cd_hashes()
        present = sum(os.path.isfile(os.path.join(GAME, *r.split("/"))) for r in expected)
        same = sha256(exe) == NC_EXE_SHA256
        print(f"    NC.EXE {'build 1.0, unchanged' if same else 'CHANGED or another build'}; "
              f"{present} of {len(expected)} CD files present")
        saves = sorted(n for n in os.listdir(GAME) if n.lower().startswith("nightmare."))
        print(f"    saves: {', '.join(saves) or 'none'}")
        films = cd_hashes("fs/CRH/")
        here = [n for n in films if os.path.isfile(os.path.join(GAME, "CRH", n))]
        print(f"    films in CRH: {len(here)} of {len(films)}"
              f"{' (' + ', '.join(sorted(here)) + ')' if here else ''}")
        tracks = [n for n in MUSIC_TRACKS if os.path.isfile(os.path.join(GAME, "MUSIC", n))]
        print(f"    music in MUSIC: {len(tracks)} of {len(MUSIC_TRACKS)} tracks (2 to 25)")
        wrapper = [n for n in WRAPPER_DLLS if os.path.isfile(os.path.join(GAME, n))]
        print(f"    graphics: {'dgVoodoo2 (' + ', '.join(wrapper) + ')' if wrapper else 'Windows own DirectDraw'}")
        conf = os.path.join(GAME, "dgVoodoo.conf")
        if wrapper and os.path.isfile(conf):
            with open(conf, encoding="utf-8", errors="replace") as f:
                full = any(l.split("=")[0].strip() == "FullScreenMode" and "true" in l
                           for l in f if "=" in l and not l.lstrip().startswith(";"))
            print(f"    dgVoodoo2 draws {'full screen' if full else 'in a window'}")
        dll = os.path.join(GAME, "WINMM.dll")
        if not os.path.isfile(dll):
            print("    WINMM: Windows' own winmm.dll (no proxy)")
        elif not is_our_proxy(dll):
            print("    WINMM: a WINMM.dll that is NOT ours")
        else:
            current = os.path.isfile(PROXY_BUILT) and sha256(dll) == sha256(PROXY_BUILT)
            ini = os.path.isfile(os.path.join(GAME, "ncport.ini"))
            print(f"    WINMM: our proxy ({'the current build' if current else 'an OLDER build'}),"
                  f" {'with' if ini else 'without'} ncport.ini")
    print("drives, as NC.EXE numbers them")
    cd_number, found = 0, None
    for root, kind, label in drives():
        name = ""
        if kind == 5:
            cd_number += 1
            name = f"CDROM{cd_number}:"
        print(f"    {root:4s} {DRIVE_TYPES.get(kind, kind):11s} {name:8s} "
              f"{'(no disc)' if label is None else repr(label)}")
        if kind == 5 and cd_number <= 5 and found is None and label is not None:
            if os.path.isfile(os.path.join(root, "DATA", "MAP0", "Map0.001")):
                found = (cd_number, root)
    if no_cd_on():
        print("    CD check: skipped by the proxy's no_cd patch (the films come from port/game/CRH)")
    elif found:
        crh = os.path.isdir(os.path.join(found[1], "CRH"))
        print(f"    CD check: passes on CDROM{found[0]}: ({found[1]}); videos "
              f"{'found' if crh else 'MISSING'}")
    else:
        print("    CD check: FAILS, no CD drive holds DATA\\MAP0\\Map0.001 "
              "(the game stops with 'Please insert CD-ROM and try again')")
    print("registry key HKLM\\SOFTWARE\\" + GAME_KEY)
    for label, hive, path in REGISTRY_PLACES:
        hive_name = "HKLM" if hive == HKEY_LOCAL_MACHINE else "HKCU"
        print(f"    {label}: {hive_name}\\{path}")
        if not reg_dump(hive, path, 1):
            print("        (none)")
    return 0


USER_COPY = r"Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node"
PORT_KEY = r"Software"  # the port's per-user key: HKCU\Software\Activision\Nightmare Creatures
FOLDERS = ("HAL", "VideoMode", "Sound", "Control")


def cmd_registry(args):
    import winreg
    base = PORT_KEY if args.place == "port" else USER_COPY
    key_path = base + "\\" + GAME_KEY
    if args.action == "create":
        for sub in ("",) + FOLDERS:
            path = key_path + ("\\" + sub if sub else "")
            winreg.CloseKey(winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0,
                                               winreg.KEY_WRITE))
        print(f"created HKCU\\{key_path} with {', '.join(FOLDERS)} (no values)")
    elif args.action == "hal":
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path + "\\HAL", 0,
                                winreg.KEY_WRITE) as k:
            if args.state == "on":
                winreg.SetValueEx(k, "EnableHAL", 0, winreg.REG_DWORD, 1)
                print("HAL\\EnableHAL = 1 (the hardware renderers will be listed)")
            else:
                try:
                    winreg.DeleteValue(k, "EnableHAL")
                except FileNotFoundError:
                    pass
                print("HAL\\EnableHAL removed (software renderer only)")
    elif args.action == "remove":
        def delete_tree(root, path):
            try:
                with winreg.OpenKey(root, path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
                    while True:
                        try:
                            child = winreg.EnumKey(k, 0)
                        except OSError:
                            break
                        delete_tree(root, path + "\\" + child)
                winreg.DeleteKey(root, path)
                return True
            except FileNotFoundError:
                return False
        removed = delete_tree(winreg.HKEY_CURRENT_USER, key_path)
        company = base + "\\Activision"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, company) as k:
                empty = winreg.QueryInfoKey(k)[:2] == (0, 0)
            if empty:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, company)
        except FileNotFoundError:
            pass
        print(f"{'removed' if removed else 'there was no'} HKCU\\{key_path}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("layout", help="copy the CD's DATA folder into port/game")
    sub.add_parser("films", help="copy the CD's films (CRH) into port/game/CRH")
    sub.add_parser("music", help="copy the music (CD-audio tracks 2-25) into port/game/MUSIC")
    sub.add_parser("demos", help="copy PS1 Europe's six attract-demo recordings into port/game/DEMO")
    p = sub.add_parser("iso", help="write the CD's data track as a plain .iso")
    p.add_argument("--cue", default=CUE)
    p.add_argument("--out", default=ISO)
    p = sub.add_parser("wrapper", help="put dgVoodoo2 into port/game, or take it out")
    p.add_argument("kind", choices=("dgvoodoo2", "none"))
    p.add_argument("--fullscreen", action="store_true", help="let dgVoodoo2 use the full screen")
    p = sub.add_parser("proxy", help="put the port's WINMM.dll into port/game, or take it out")
    p.add_argument("state", choices=("on", "off"))
    sub.add_parser("status", help="what the program will find (read only)")
    p = sub.add_parser("registry", help="the game's key (the port's per-user key by default)")
    p.add_argument("--place", choices=("port", "virtualstore"), default="port",
                   help="port: HKCU\\Software\\Activision\\Nightmare Creatures (settings_per_user); "
                        "virtualstore: UAC's per-user copy, for the unchanged game")
    p.add_argument("action", choices=("create", "hal", "remove"))
    p.add_argument("state", nargs="?", choices=("on", "off"), default="on",
                   help="for 'hal': on (EnableHAL = 1) or off")
    args = ap.parse_args()
    return {"layout": cmd_layout, "films": cmd_films, "music": cmd_music, "demos": cmd_demos, "iso": cmd_iso,
            "wrapper": cmd_wrapper, "proxy": cmd_proxy, "status": cmd_status,
            "registry": cmd_registry}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
