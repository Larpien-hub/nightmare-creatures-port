#!/usr/bin/env python3
"""anm_watch.py: follow the game's thrown objects (vials, the ATR) while a run is going.

NC.EXE 1.0 keeps thrown and landed items in a table of 64 records of 68 bytes at 0x925D60
(`get_new_anm_obj`, 0x443C20, hands them out from the top record, 0x926E1C, downwards). In a
record (16-bit words): word 0 = flags (0 = free; 0x100 = lying on the ground, e.g. the ATR's
mine), word 1 = the item slot (1 = ATR, docs/engine/items.md), words 8-10 = x, y, z (x and y
stored negated, as in the game's models), the dword at byte 12 = the model in use.

This tool waits for NC.EXE to start, then polls the table every 50 ms and prints each record of
the chosen item slot whenever it changes (`gone` when it is freed). It only reads the game's
memory, unless --move-hero-x is given: then, the first time a record of that slot lands (flag
0x100), it writes the hero's x position (hero pointer at 0x8EA540, +0x27C, x 256) once, so the
camera, which follows the hero, looks past him at the landing spot (a test aid; L12).

Run it in the background next to tools/port/run_game.py:
  python -I tools/port/anm_watch.py SECONDS [--slot 1] [--move-hero-x X]
"""
import argparse
import ctypes
import struct
import subprocess
import sys
import time

TABLE, RECORDS, SIZE = 0x925D60, 64, 68
HERO_PTR, HERO_X = 0x8EA540, 0x27C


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
    ap.add_argument("--slot", type=int, default=1, help="item slot to follow (1 = ATR)")
    ap.add_argument("--move-hero-x", type=int, help="on the first landing, set the hero's x")
    a = ap.parse_args()
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    end = time.time() + a.seconds
    pid = find_pid(end)
    if pid is None:
        sys.exit("NC.EXE did not start")
    access = 0x10 | (0x28 if a.move_hero_x is not None else 0)   # VM_READ (+ VM_WRITE, VM_OPERATION)
    h = k32.OpenProcess(access, False, pid)
    buf = ctypes.create_string_buffer(RECORDS * SIZE)
    n = ctypes.c_size_t()
    t0, last, moved = time.time(), {}, False
    while time.time() < end:
        if not k32.ReadProcessMemory(h, ctypes.c_void_p(TABLE), buf, len(buf), ctypes.byref(n)):
            break                                   # the game has quit
        for i in range(RECORDS):
            w = struct.unpack_from("<34h", buf.raw, i * SIZE)
            model = struct.unpack_from("<I", buf.raw, i * SIZE + 12)[0]
            cur = (w[0] & 0xFFFF, -w[8], -w[9], w[10], model) if w[1] == a.slot and w[0] else None
            if cur != last.get(i):
                if cur:
                    print(f"{time.time() - t0:7.2f} record {i}: flags {cur[0]:04x} at x {cur[1]} "
                          f"height {cur[2]} z {cur[3]}, model {cur[4]:08x}", flush=True)
                elif last.get(i):
                    print(f"{time.time() - t0:7.2f} record {i}: gone", flush=True)
                last[i] = cur
            if cur and cur[0] & 0x100 and a.move_hero_x is not None and not moved:
                moved = True
                hp = ctypes.c_uint32()
                k32.ReadProcessMemory(h, ctypes.c_void_p(HERO_PTR), ctypes.byref(hp), 4, ctypes.byref(n))
                v = ctypes.c_int32(a.move_hero_x * 256)
                ok = k32.WriteProcessMemory(h, ctypes.c_void_p(hp.value + HERO_X), ctypes.byref(v), 4,
                                            ctypes.byref(n))
                print(f"{time.time() - t0:7.2f} landed: hero x set to {a.move_hero_x} (ok={ok})", flush=True)
        time.sleep(0.05)


if __name__ == "__main__":
    main()
