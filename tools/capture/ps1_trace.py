"""ps1_trace.py: log PS1 Europe's attract demos frame by frame, to compare with the PC port's replay.

Why
---
An attract demo stores only the hero's buttons; everything else (the enemies' choices, the
random numbers, the hits) must come out the same as on the console, or the recorded moves stop
fitting and the hero dies. The port replays PS1 Europe's six recordings, and with
`[patches] attract_demos_trace=1` it logs every demo frame (port/game/ncport.log). This tool
writes the same log for PS1 Europe itself, so the two can be lined up and the **first frame where
they differ** found: which value changes first says which part of the game to look at.

How
---
DuckStation (tools/third_party/duckstation, our portable copy) has a GDB server: a debugger
connection over TCP that can stop the emulated CPU at an address and read its memory. The tool
1. turns on `[Debug] EnableGDBServer` and unlimited speed in DuckStation's settings.ini for this
   run (the file is put back exactly as it was afterwards, even after an error);
2. starts the PS1 Europe disc from originals/media (only read), hands off, like ps1_capture.py;
3. sets one breakpoint on `GetMyCurrentTime` (0x80062958, the game's clock, called once per
   frame by the main loop) and, at each stop where the game replays a demo (second argument set:
   `calls += deltacalls`), reads:
   * `calls` after the step (`$gp`+0x174 + `$gp`+0x2B4): the recording's clock, the key that lines
     a PS1 frame up with a PC frame;
   * the recording's step (`$gp`+0x184);
   * `Myrand`'s position in its 64-entry table (`$gp`+0x130, a byte): how many random numbers
     were drawn so far, mod 64;
   * the hero's Perso record (pointer at 0x800D06A4): x, y, z (+0x27C, +0x280, +0x284, >> 8) and
     the action byte +0x388;
   * the number of map sectors drawn (`NewNbSectorAff`, `$gp`+0x12C): the weather (`GT_meteo`)
     spawns its drops only in drawn sectors, and every drop draws random numbers.
   `$gp` is 0x80090ACC (Europe's start-up code). The addresses were found from Europe's copies of
   `Myrand`, `GetMyCurrentTime`, `GT_GetPlayDemo` and `GetDiffDirectionPerso` (docs/engine/timing.md).
   With --draws, a second breakpoint on `Myrand` (0x8002B72C) notes the return address (register
   ra) of every random number drawn during a demo; before each frame's line the tool writes
   "draws N: ra ra ..." for the frame before (the port logs the same as "demo draws:"). An ra
   is the caller's call instruction + 8 (MIPS); trace_compare.py --draws names the routines.
4. writes one line per demo frame to reference/captures/ps1_eur/<name>.txt (git-ignored) and stops
   after the given number of demos or seconds.

The demos do not depend on the emulator's speed: the game advances by the recorded clock steps.

Usage (project root):
    .venv\\Scripts\\python.exe -I tools\\capture\\ps1_trace.py [--demos N] [--seconds S] [--name NAME]
Compare with the port: tools\\capture\\trace_compare.py (or by eye; the PC lines are
"demo trace: calls C step S rand R hero X Y Z act A").
"""
import argparse
import datetime
import os
import shutil
import socket
import struct
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ps1_capture import EMU, EXE, ROOT, disc_of  # noqa: E402

GP = 0x80090ACC
CLOCK = 0x80062958
MYRAND = 0x8002B72C
RANDCPT = GP + 0x130
CALLS = GP + 0x174
DELTACALLS = GP + 0x2B4
SELFDEMO_OFF = GP + 0x184
GAME_PREF = GP + 0x24C
HERO = 0x800D06A4
NB_SECTOR_AFF = GP + 0x12C   # map sectors drawn (the weather spawns drops in them)
SETTINGS = {"Debug": {"EnableGDBServer": "true", "GDBServerPort": "2345"},
            "Main": {"EmulationSpeed": "0", "StartPaused": "false"}}


def patch_ini(text, settings):
    out, section = [], None
    for line in text.split("\n"):
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s[1:-1]
        elif section in settings and "=" in s:
            key = s.split("=", 1)[0].strip()
            if key in settings[section]:
                line = f"{key} = {settings[section][key]}"
        out.append(line)
    return "\n".join(out)


class Gdb:
    """The few GDB remote-protocol packets we need (with the protocol's '+' acknowledgements)."""

    def __init__(self, port):
        for _ in range(120):
            try:
                self.s = socket.create_connection(("127.0.0.1", port), timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        else:
            sys.exit("could not connect to DuckStation's GDB server")
        self.s.settimeout(None)
        self.buf = b""

    def _read(self, n=4096):
        data = self.s.recv(n)
        if not data:
            raise ConnectionError("GDB server closed the connection")
        self.buf += data

    def send(self, cmd):
        body = cmd.encode()
        pkt = b"$" + body + b"#" + f"{sum(body) & 0xff:02x}".encode()
        self.s.sendall(pkt)
        return self.reply()

    def reply(self):
        while True:
            i = self.buf.find(b"$")
            if i >= 0:
                j = self.buf.find(b"#", i)
                if j >= 0 and len(self.buf) >= j + 3:
                    body = self.buf[i + 1:j]
                    self.buf = self.buf[j + 3:]
                    self.s.sendall(b"+")
                    return body.decode(errors="replace")
            self._read()

    def mem(self, addr, n):
        r = self.send(f"m{addr & 0xffffffff:x},{n:x}")
        if r.startswith("E") or len(r) != 2 * n:
            raise ValueError(f"memory read at {addr:08x} failed: {r!r}")
        return bytes.fromhex(r)

    def u32(self, addr):
        return struct.unpack("<I", self.mem(addr, 4))[0]

    def regs(self):
        raw = bytes.fromhex(self.send("g")[:38 * 8])   # r0..r31, sr, lo, hi, bad, cause, pc
        return struct.unpack_from("<38I", raw)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--demos", type=int, default=6)
    ap.add_argument("--seconds", type=float, default=1800)
    ap.add_argument("--draws", action="store_true", help="also log the caller of every random number")
    ap.add_argument("--name", default="ps1_eur_demotrace_" + datetime.datetime.now().strftime("%Y%m%d_%H%M"))
    args = ap.parse_args()

    ini = os.path.join(EMU, "settings.ini")
    with open(ini, encoding="utf-8", newline="") as f:
        original = f.read()
    outdir = os.path.join(ROOT, "reference", "captures", "ps1_eur")
    os.makedirs(outdir, exist_ok=True)
    out_path = os.path.join(outdir, args.name + ".txt")
    proc = None
    try:
        with open(ini, "w", encoding="utf-8", newline="") as f:
            f.write(patch_ini(original, SETTINGS))
        proc = subprocess.Popen([EXE, "-batch", "-nogui", "-fastboot", "--", disc_of("ps1_eur")], cwd=EMU)
        g = Gdb(2345)
        print("connected; stop reason:", g.send("?"))
        for at in (CLOCK, MYRAND) if args.draws else (CLOCK,):
            r = g.send(f"Z0,{at:x},4")
            if r != "OK":
                sys.exit(f"breakpoint at {at:08x} refused: {r!r}")
        draws = []
        started, demos, in_demo, lines = time.time(), 0, False, 0
        with open(out_path, "w", encoding="utf-8") as out:
            while time.time() - started < args.seconds:
                stop = g.send("c")
                if not stop.startswith(("T", "S")):
                    print("unexpected stop reply:", stop)
                    break
                regs = g.regs()
                if regs[37] == MYRAND:
                    if in_demo:
                        draws.append(regs[31])
                    continue
                a0, a1 = regs[4], regs[5]
                pref = g.u32(g.u32(GAME_PREF))
                demo = bool(pref & 0x30) and a0 == 0 and a1 != 0
                if demo and not in_demo:
                    demos += 1
                    out.write(f"# demo {demos}\n")
                    print(f"demo {demos} starts at {time.time() - started:.0f} s")
                if not demo and in_demo and not (pref & 0x30):
                    print(f"demo {demos} ends after {lines} frames")
                    lines = 0
                    if demos >= args.demos:
                        in_demo = False
                        break
                in_demo = demo if (pref & 0x30) else False
                if not demo:
                    draws = []
                    continue
                if args.draws and draws:
                    out.write(f"draws {len(draws)}: " + " ".join(f"{d:x}" for d in draws) + "\n")
                draws = []
                calls = (g.u32(CALLS) + g.u32(DELTACALLS)) & 0xffffffff
                step = g.u32(SELFDEMO_OFF)
                rnd = g.mem(RANDCPT, 1)[0]
                hp = g.u32(HERO)
                if hp:
                    h = g.mem(hp + 0x27C, 12)
                    x, y, z = (v >> 8 for v in struct.unpack("<3i", h))
                    act = g.mem(hp + 0x388, 1)[0]
                else:
                    x = y = z = act = -1
                sect = g.u32(NB_SECTOR_AFF)
                out.write(f"calls {calls} step {step} rand {rnd} hero {x} {y} {z} act {act} sect {sect}\n")
                lines += 1
        print("trace:", out_path)
    finally:
        if proc:
            proc.kill()
            proc.wait()
        with open(ini, "w", encoding="utf-8", newline="") as f:
            f.write(original)
        print("settings.ini restored")


if __name__ == "__main__":
    main()
