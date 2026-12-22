"""scare_watch.py: watch a scare event (an object and the character it wakes) during a test run.

The port's scare events (patch `scares`, Phase 5 task 2) make an object of the level set off
when the hero steps into a sector; its state 1 wakes a sleeping character and cuts to a camera
shot. This tool reads, every 50 ms, while tools/port/run_game.py drives the game:
  * the hero's sector (hero pointer at 0x8EA540, Perso +0x360) and position (+0x27C x, +0x284 z,
    both x 256);
  * the object's flags word 11 (level object table 0x8EAD54; OBJ +0x2C, bit 0x400 = state 1);
  * the character's flags (character table 0x8EA670 + 4 x slot; Perso +0x2D0, bit 0x20 =
    asleep) and position;
and prints each change. With --teleport X Z [ANGLE] it moves the hero once, two seconds after
the hero first stands in sector --at-sector (the level's start sector: the title menu's
background scene has a hero too), to that point and facing (angle 0 = towards +z, 4096 = a
full turn), so a short walk reaches the trigger without playing the level up to it (a test aid).

Run it in the background next to run_game.py:
  python -I tools/port/scare_watch.py SECONDS --object 87 --character 2 [--teleport 19000 13650 0 --at-sector 513]
"""
import argparse
import ctypes
import struct
import subprocess
import sys
import time

HERO_PTR, OBJECTS, CHARACTERS = 0x8EA540, 0x8EAD54, 0x8EA670


def find_pid(deadline):
    while time.time() < deadline:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq NC.EXE", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True).stdout
        for line in out.splitlines():
            if line.startswith('"NC.EXE"'):
                return int(line.split('","')[1])
        time.sleep(0.5)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seconds", type=float)
    ap.add_argument("--object", type=int, required=True, help="level object slot")
    ap.add_argument("--character", type=int, required=True, help="character slot")
    ap.add_argument("--teleport", type=int, nargs="+", metavar="N", help="X Z [ANGLE] for the hero, once")
    ap.add_argument("--at-sector", type=int, default=0, help="teleport only after the hero stood here")
    a = ap.parse_args()
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    end = time.time() + a.seconds
    pid = find_pid(end)
    if pid is None:
        sys.exit("NC.EXE did not start")
    h = k32.OpenProcess(0x10 | (0x28 if a.teleport else 0), False, pid)
    n = ctypes.c_size_t()

    def read(addr, size):
        b = ctypes.create_string_buffer(size)
        if not k32.ReadProcessMemory(h, ctypes.c_void_p(addr), b, size, ctypes.byref(n)):
            return None
        return b.raw

    def u32(addr):
        b = read(addr, 4)
        return None if b is None else struct.unpack("<I", b)[0]

    def write(addr, fmt, *v):
        b = struct.pack(fmt, *v)
        return k32.WriteProcessMemory(h, ctypes.c_void_p(addr), b, len(b), ctypes.byref(n))

    t0, last, first_sector, moved = time.time(), None, None, False
    while time.time() < end:
        hero = u32(HERO_PTR)
        if hero is None:
            break                                   # the game has quit
        obj, chr_ = u32(OBJECTS + 4 * a.object), u32(CHARACTERS + 4 * a.character)
        state = []
        if hero:
            p = read(hero + 0x27C, 0xE8)
            if p:
                sector = struct.unpack_from("<H", p, 0x360 - 0x27C)[0]
                state += [("hero sector", sector),
                          ("hero at", (struct.unpack_from("<i", p, 0)[0] >> 8) // 64 * 64,
                           (struct.unpack_from("<i", p, 8)[0] >> 8) // 64 * 64)]
                if sector and first_sector is None and (not a.at_sector or sector == a.at_sector):
                    first_sector = time.time()
        of = u32(obj + 0x2C) if obj else None
        if of is not None:
            state.append(("object flags", f"{of:08x}"))
        f = u32(chr_ + 0x2D0) if chr_ else None
        cp = read(chr_ + 0x27C, 12) if chr_ else None
        if f is not None and cp:                    # unreadable while a level is (re)loading
            state += [("character flags", f"{f:08x}", "asleep" if f & 0x20 else "awake"),
                      ("character at", (struct.unpack_from("<i", cp, 0)[0] >> 8) // 64 * 64,
                       (struct.unpack_from("<i", cp, 8)[0] >> 8) // 64 * 64)]
        if state != last:
            old = dict((s[0], s[1:]) for s in last or [])
            print(f"{time.time() - t0:7.2f} " + "; ".join(
                f"{s[0]} {' '.join(map(str, s[1:]))}" for s in state if old.get(s[0]) != s[1:]), flush=True)
            last = state
        if a.teleport and not moved and first_sector and time.time() - first_sector > 2 and hero:
            moved = True
            x, z = a.teleport[0], a.teleport[1]
            ok = write(hero + 0x27C, "<i", x * 256) and write(hero + 0x284, "<i", z * 256)
            if len(a.teleport) > 2:
                ok = ok and write(hero + 0x2D8, "<h", a.teleport[2])
            print(f"{time.time() - t0:7.2f} hero moved to {x}, {z} (ok={bool(ok)})", flush=True)
        time.sleep(0.05)


if __name__ == "__main__":
    main()
