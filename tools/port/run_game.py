"""run_game.py: start the PC game from port/game/, record its window, report what it does, and
stop it after a set time.

One hands-off test run (docs/PC_RUNS.md):
  1. Starts port/game/NC.EXE in its own folder (the program takes its install folder from the
     working folder), with any switches given after "--" (-PC, -D3D, -AGP).
  2. Watches the program's windows four times a second and prints every change: a new window, its
     class, title and size. A message box is read out, title and text. The program reports its
     start-up errors in one, such as "Please insert CD-ROM and try again.". The run ends there.
  3. Records the game's window with ffmpeg's gfxcapture (Windows' own window capture: that window
     only, even when it is covered) into reference/captures/win_iso/<NAME>.mp4, git-ignored like
     every capture. Name runs like the other captures (docs/CAPTURES.md): win_iso_<kind>_<nn>, for
     example win_iso_handsoff_04.
     With --sound it also records what the PC plays, with port/build/loopback.exe
     (tools/capture/loopback.c; `port/build.py tools` builds it): from before the game starts to
     after it has ended, into <NAME>.wav, and puts the part that goes with the picture into the
     .mp4. The recorder hears every program, so other sounds during the run end up in it too.
     Picture and sound are lined up from the moments their recorders started: HYPOTHESIS that this
     is right to within a few tenths of a second (ffmpeg's start-up time is not measured).
  4. After --seconds, asks the program to quit as its close button would (WM_CLOSE: the program
     then sets its own "quit" flag). It ends the process only if it is still there 15 s later.
  5. Prints how it ended, the files it added or changed in port/game/ (saves), and its registry
     key (as `test_install.py status` shows it).
  6. If the port's proxy DLL is in port/game/ (`test_install.py proxy on`), prints its log,
     port/game/ncport.log, and keeps a copy as reference/captures/win_iso/<NAME>.ncport.log,
     because the next start replaces the log.

--via-explorer starts the game as a double-click would: the tool writes a shortcut in port/game/
("Nightmare Creatures (test).lnk", starting NC.EXE in its own folder) and hands it to Explorer,
then finds the new NC.EXE process and goes on as above. Needed because programs started from our
working session get no UAC registry virtualisation, while the unchanged game cannot start without
it (docs/PC_RUNS.md). Allowed by the user on 2026-12-06 for the test runs.

It never brings the game's window to the front, except with --focus-away. Once the window has had
the focus, the program pauses itself whenever another program takes it (WM_ACTIVATEAPP;
docs/engine/pc-system.md).

--focus-away AT [BACK] tests bug B40 (a lost focus ending the game): at AT seconds it minimises the
game's window (ShowWindow), so the game loses the focus as in the run where B40 was seen (if
Windows leaves the minimised game in front, a 1x1 window of this tool takes the focus); at BACK
it restores the window and asks Windows to put it in front (SetForegroundWindow, which Windows may
refuse to a program in the background; the output says which).

A WAIT step in --then presses nothing: it only lets --then-every seconds go by (to watch the game
between two presses). KEY:SECONDS in --then holds that key so long (UP:18 walks the hero forward
for 18 s); the next step comes --then-every seconds after the key is let go. KEY+KEY holds keys
together (ALT+S, the screenshot key).

--watch ADDR[:SIZE] (SIZE 1, 2 or 4 bytes, signed; default 2) reads that address of the game's
memory once a second (ReadProcessMemory, read only, like --steps) and prints the value each time it
changes, for example the HUD's adrenaline meter (0x93351E, docs/engine/game-flags.md). ADDR may
be *PTR+OFF as for --poke: "*8EA540+27C:4" follows the hero pointer to the hero's x position.

--poke ADDR[:SIZE]=VALUE (hex address, SIZE 1, 2 or 4, default 2; decimal or 0x value) writes one
value into the game's memory at the next POKE step of --then (WriteProcessMemory, into this test's
own game process only), for example the weapon level (0x933502) to test what happens at level 3
without playing that far. Each POKE step writes the next --poke, in order.
ADDR may also be *PTR+OFF (the address stored at PTR, plus OFF; both hex), for data the game
reaches through a pointer, and |=VALUE ORs the value into what is there (to set one flag bit);
VALUE may be @PTR+OFF, the value at PTR plus OFF, read at the write (an address the game chose):
--poke "*4C00D0+4:4|=0x8000000" switches the game to Hard.

A TYPE step in --then types the --type text and Enter into the game: the game reads typed keys
(cheat codes) from WM_CHAR messages to its own window, so the characters are posted there
(PostMessage), to the game's window only.

--steps prints, every 2 s, how many clock steps a second the game counts, read from its memory
(NC.EXE 1.0's callscount at 0x4D0C74, read only); 60 is the consoles' rate and the port's. A
negative value is the count starting again at a level load.

Key presses (--press KEY): without them a run never leaves the title screens. The game reads its
keys with Windows' GetKeyboardState, the key state of its own window thread (docs/NOTES.md). Key
messages posted to its window, the method tools/capture/winkeys.py uses for emulators, do not
change that state, and a simulated keyboard (SendInput) would type into whatever window is in
front. So this tool joins its own thread to the game's window thread with AttachThreadInput:
Windows then lets the two threads share one key state (documented under GetKeyboardState). The
tool marks the key as held in that state (SetKeyboardState), waits 0.12 s, and marks it released.
No key message is sent and no other window or program is touched. It presses from the moment the
game's window appears, every --press-every seconds, until the proxy's ncport.log contains the
--press-until text (--press-until-count times); then, if asked, it presses the --then keys once
each (--then-every apart) and keeps pressing --then-hold until the end, so that a menu stays up
and the close request at the end finds the game in a menu, where it quits normally (a film
ignores it, docs/PC_RUNS.md finding 7). Return works as on the keyboard: it skips the
logos and films, chooses in the menus and, in a level, uses the selected item; and any key
restarts the title menu's countdown (docs/engine/game-flags.md), which on the PC lasts only
1.7 s. The music commands mark where the game is: the title menu plays track 6, so the second
"play cdaudio" is the first level's music (run "music 1", docs/PC_RUNS.md).

The program itself writes its registry key. Whether it may run at all is the user's decision
(docs/PC_RUNS.md, section 3).

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\port\\run_game.py NAME [--seconds 90] [--via-explorer]
        [--sound] [--press KEY [--press-every 0.5] [--hold 0.12] [--press-until TEXT
        [--then KEY ... [--then-every 0.6] [--then-hold KEY]]]] [-- SWITCH ...]
for example, into the first level, with its music recorded:
    .venv\\Scripts\\python.exe -I tools\\port\\run_game.py win_iso_music_02 --via-explorer
        --sound --press Return --press-until "play cdaudio" --press-until-count 2 --seconds 150
into Load Game (until the frame cap is fixed, the menu loses about half of the presses without
dgVoodoo2's FPSLimit = 60 in port/game/dgVoodoo.conf: B46):
    .venv\\Scripts\\python.exe -I tools\\port\\run_game.py win_iso_saves_09 --press Return
        --press-every 0.7 --press-until "play from track 06" --then UP UP UP UP UP UP UP DOWN
        RETURN --then-every 0.6 --then-hold LEFT --seconds 35
then, for one picture of the whole run:
    .venv\\Scripts\\python.exe -I tools\\capture\\contact_sheet.py reference\\captures\\win_iso\\NAME.mp4
"""
import argparse
import ctypes
import faulthandler
import ctypes.wintypes as wt
import os
import struct
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "port"))
import test_install  # noqa: E402

# NCPORT_GAME: run another install of the port instead (for example one made by the player installer)
GAME = os.environ.get("NCPORT_GAME") or test_install.GAME
OUT = os.path.join(ROOT, "reference", "captures", "win_iso")  # the version ID, as for the PS1
LOOPBACK = os.path.join(ROOT, "port", "build", "loopback.exe")
WM_CLOSE = 0x0010
KEYS = {"RETURN": 0x0D, "ESCAPE": 0x1B, "SPACE": 0x20, "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27,
        "DOWN": 0x28, "V": 0x56, "X": 0x58, "F5": 0x74, "RALT": 0xA5, "SEMICOLON": 0xBA, "NUMPAD1": 0x61, "TAB": 0x09, "SUBTRACT": 0x6D, "LCONTROL": 0xA2,
        "ALT": 0x12, "S": 0x53, "C": 0x43}  # Windows virtual-key codes

user32 = ctypes.WinDLL("user32", use_last_error=True)
EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wt.LPARAM]
user32.EnumChildWindows.argtypes = [wt.HWND, EnumWindowsProc, wt.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.InternalGetWindowText.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.IsHungAppWindow.argtypes = [wt.HWND]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetForegroundWindow.restype = wt.HWND
user32.IsIconic.argtypes = [wt.HWND]
user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
user32.GetKeyboardState.argtypes = [ctypes.POINTER(ctypes.c_ubyte)]
user32.SetKeyboardState.argtypes = [ctypes.POINTER(ctypes.c_ubyte)]
user32.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]


def foreground():
    """(process id, title) of the window that has the focus now."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, ""
    owner = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
    return owner.value, text_of(hwnd)


class StackSampler:
    """--sample-stack: where the game's window thread is while its window does not answer.

    Pauses that thread for a moment (SuspendThread), reads its registers (Wow64GetThreadContext:
    the game is a 32-bit program), reads 1 KB of its stack (ReadProcessMemory), lets it go on
    (ResumeThread), and names the instruction pointer and every stack word that points into
    NC.EXE's code by the routine it lies in (work/ghidra/nc_pc/export/functions.tsv). Stack words
    that look like code addresses are usually return addresses, so the list reads as the chain
    of calls, innermost first (some may be stale values: a hint, not proof). Nothing is written."""

    def __init__(self, hwnd):
        import bisect
        self.bisect = bisect
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k32 = k32
        k32.OpenThread.restype = wt.HANDLE
        k32.OpenProcess.restype = wt.HANDLE
        pid = wt.DWORD()
        tid = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        self.thread = k32.OpenThread(0x0002 | 0x0008 | 0x0010, False, tid)  # suspend, get context, query
        self.proc = k32.OpenProcess(0x0010 | 0x0400, False, pid.value)       # read, query
        self.starts, self.names = [], []
        tsv = os.path.join(ROOT, "work", "ghidra", "nc_pc", "export", "functions.tsv")
        if os.path.isfile(tsv):
            rows = []
            for line in open(tsv, encoding="utf-8"):
                f = line.split("\t")
                try:
                    rows.append((int(f[0], 16), f[1]))
                except (ValueError, IndexError):
                    pass
            rows.sort()
            self.starts, self.names = [r[0] for r in rows], [r[1] for r in rows]

    def name(self, addr):
        if not (0x401000 <= addr < 0x4B0000) or not self.starts:
            return None
        i = self.bisect.bisect_right(self.starts, addr) - 1
        return f"{self.names[i]}+{addr - self.starts[i]:x}" if i >= 0 else None

    def sample(self):
        if not self.thread or not self.proc:
            return "cannot open the game's thread"
        ctx = ctypes.create_string_buffer(0x2CC)
        struct.pack_into("<I", ctx, 0, 0x00010001)          # WOW64_CONTEXT_CONTROL
        if self.k32.Wow64SuspendThread(self.thread) == 0xFFFFFFFF:
            return "cannot pause the game's thread"
        try:
            if not self.k32.Wow64GetThreadContext(self.thread, ctx):
                return "cannot read the registers"
            eip, esp = struct.unpack_from("<I", ctx, 0xB8)[0], struct.unpack_from("<I", ctx, 0xC4)[0]
            stack = ctypes.create_string_buffer(1024)
            got = ctypes.c_size_t()
            self.k32.ReadProcessMemory(self.proc, ctypes.c_void_p(esp), stack, 1024, ctypes.byref(got))
        finally:
            self.k32.ResumeThread(self.thread)
        chain = [self.name(eip) or f"{eip:#x} (outside NC.EXE)"]
        outside = []
        for i in range(0, got.value - 3, 4):
            v = struct.unpack_from("<I", stack.raw, i)[0]
            n = self.name(v)
            if n and n != chain[-1]:
                chain.append(n)
            elif not n and 0x60000000 <= v < 0x80000000 and len(outside) < 8:
                outside.append(f"{v:#x}")             # DLL code (ours, Windows'): raw addresses
        text = " <- ".join(chain[:12])
        if outside:
            text += "; stack words in DLLs: " + " ".join(outside)
        return text


def text_of(hwnd):
    """The window's title, read without sending it a message (GetWindowText would wait for a
    window that has stopped answering, and the tool would hang with it)."""
    buf = ctypes.create_unicode_buffer(512)
    user32.InternalGetWindowText(hwnd, buf, 512)
    return buf.value


def class_of(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def windows(pid):
    """The process's top-level windows: [(handle, class, title, visible, client w, h, x, y)]."""
    found = []

    def callback(hwnd, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            client, frame = wt.RECT(), wt.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(client))
            user32.GetWindowRect(hwnd, ctypes.byref(frame))
            found.append((hwnd, class_of(hwnd), text_of(hwnd), bool(user32.IsWindowVisible(hwnd)),
                          client.right, client.bottom, frame.left, frame.top))
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return found


def dialog_text(hwnd):
    """The texts inside a message box (its Static controls)."""
    texts = []

    def callback(child, _):
        if class_of(child) == "Static" and text_of(child).strip():
            texts.append(text_of(child).strip())
        return True

    user32.EnumChildWindows(hwnd, EnumWindowsProc(callback), 0)
    return texts


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE
kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
kernel32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
kernel32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR,
                                                ctypes.POINTER(wt.DWORD)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


kernel32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]


def processes():
    """{pid: (exe name, parent pid)} of every running process."""
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    entry, out = PROCESSENTRY32W(), {}
    entry.dwSize = ctypes.sizeof(entry)
    ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
    while ok:
        out[entry.th32ProcessID] = (entry.szExeFile, entry.th32ParentProcessID)
        ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    kernel32.CloseHandle(snap)
    return out


def image_of(pid):
    handle = kernel32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    buf, size = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
    ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    return buf.value if ok else None


def game_processes(exe):
    """[(pid, parent pid)] of the running copies of this NC.EXE."""
    want = os.path.normcase(os.path.abspath(exe))
    return [(pid, parent) for pid, (name, parent) in processes().items()
            if name.lower() == os.path.basename(exe).lower()
            and os.path.normcase(image_of(pid) or "") == want]


class Process:
    """A process Explorer started for us, with the parts of subprocess.Popen this tool uses."""

    def __init__(self, pid):
        self.pid, self.returncode = pid, None
        # SYNCHRONIZE | PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION
        self.handle = kernel32.OpenProcess(0x00100000 | 0x0001 | 0x1000, False, pid)
        if not self.handle:
            raise OSError(ctypes.get_last_error(), f"cannot open process {pid}")

    def poll(self):
        if self.returncode is None and kernel32.WaitForSingleObject(self.handle, 0) == 0:
            code = wt.DWORD()
            kernel32.GetExitCodeProcess(self.handle, ctypes.byref(code))
            self.returncode = code.value
        return self.returncode

    def wait(self, timeout=None):
        ms = 0xFFFFFFFF if timeout is None else int(timeout * 1000)
        if kernel32.WaitForSingleObject(self.handle, ms) != 0:
            raise subprocess.TimeoutExpired("NC.EXE", timeout)
        return self.poll()

    def terminate(self):
        kernel32.TerminateProcess(self.handle, 1)


kernel32.GetCurrentThreadId.restype = wt.DWORD


class StepWatch:
    """--steps: how fast the game's clock runs. Reads NC.EXE 1.0's count of clock steps handed out
    (callscount, 0x4D0C74; docs/engine/timing.md) from the game's memory (ReadProcessMemory, read
    only) and gives steps a second over each interval. The consoles' rate, and the port's, is 60."""

    ADDRESS = 0x4D0C74

    def __init__(self, pid):
        kernel32.OpenProcess.restype = wt.HANDLE
        self.proc = kernel32.OpenProcess(0x0010 | 0x0400, False, pid)   # read, query
        self.last = None

    def read(self):
        value, got = ctypes.c_long(), ctypes.c_size_t()
        if not self.proc or not kernel32.ReadProcessMemory(self.proc, ctypes.c_void_p(self.ADDRESS),
                                                            ctypes.byref(value), 4, ctypes.byref(got)):
            return None
        return value.value

    def rate(self, now):
        """Steps a second since the last call, or None the first time."""
        value = self.read()
        if value is None:
            return None
        last, self.last = self.last, (now, value)
        if not last or now <= last[0]:
            return None
        return (value - last[1]) / (now - last[0])


class MemWatch:
    """--watch ADDR[:SIZE]: one value of the game's memory, read once a second (read only).
    ADDR may be *PTR+OFF, as for --poke (the pointer is read again at every look)."""

    def __init__(self, pid, spec):
        addr, _, size = spec.partition(":")
        self.ptr = None
        if addr.startswith("*"):
            ptr, _, off = addr[1:].partition("+")
            self.ptr, self.address = int(ptr, 16), int(off or "0", 16)
        else:
            self.address = int(addr, 16)
        self.size = int(size or 2)
        if self.size not in (1, 2, 4):
            raise SystemExit(f"--watch {spec}: SIZE must be 1, 2 or 4")
        self.name = f"[*{self.ptr:#x}+{self.address:#x}]" if self.ptr is not None else f"[{self.address:#x}]"
        kernel32.OpenProcess.restype = wt.HANDLE
        self.proc = kernel32.OpenProcess(0x0010 | 0x0400, False, pid)   # read, query
        self.last = None

    def poll(self):
        """The value if it changed since the last call (the first read counts), else None."""
        buf, got = (ctypes.c_byte * self.size)(), ctypes.c_size_t()
        address = self.address
        if self.ptr is not None:
            base = (ctypes.c_uint32)()
            if not self.proc or not kernel32.ReadProcessMemory(self.proc, ctypes.c_void_p(self.ptr),
                                                                ctypes.byref(base), 4, ctypes.byref(got)):
                return None
            if not base.value:
                return None
            address += base.value
        if not self.proc or not kernel32.ReadProcessMemory(self.proc, ctypes.c_void_p(address),
                                                            buf, self.size, ctypes.byref(got)):
            return None
        value = int.from_bytes(bytes(buf), "little", signed=True)
        if value == self.last:
            return None
        self.last = value
        return value


class MemPoke:
    """--poke ADDR[:SIZE]=VALUE: one write into the game's memory, at a POKE step of --then.
    ADDR may be *PTR+OFF (the 4-byte value at PTR, plus OFF: both hex), and |= instead of = ORs
    VALUE into what is there. VALUE may be @PTR+OFF: the 4-byte value at PTR, plus OFF (hex), read
    at the moment of the write (the address of something the game loaded, for example)."""

    def __init__(self, pid, spec):
        orr = "|=" in spec
        where, _, value = spec.partition("|=" if orr else "=")
        addr, _, size = where.partition(":")
        self.where, self.orr = addr, orr
        self.size = int(size or 2)
        self.value_ptr = None
        if value.startswith("@"):
            ptr, _, off = value[1:].partition("+")
            self.value_ptr, self.value = int(ptr, 16), int(off or "0", 16)
        else:
            self.value = int(value, 0) if value else None
        if self.size not in (1, 2, 4) or value == "":
            raise SystemExit(f"--poke {spec}: use ADDR[:SIZE]=VALUE or |=VALUE, SIZE 1, 2 or 4")
        kernel32.OpenProcess.restype = wt.HANDLE
        self.proc = kernel32.OpenProcess(0x0008 | 0x0020 | 0x0010, False, pid)   # op, write, read

    def _read(self, address, size):
        buf = ctypes.create_string_buffer(size)
        done = ctypes.c_size_t()
        ok = bool(self.proc) and kernel32.ReadProcessMemory(
            self.proc, ctypes.c_void_p(address), buf, size, ctypes.byref(done))
        return int.from_bytes(buf.raw, "little") if ok else None

    def write(self):
        if self.where.startswith("*"):
            ptr, _, off = self.where[1:].partition("+")
            base = self._read(int(ptr, 16), 4)
            if not base:
                return f"{self.where}: the pointer could not be read or is 0 FAILED"
            address = base + int(off or "0", 16)
        else:
            address = int(self.where, 16)
        value = self.value
        if self.value_ptr is not None:
            base = self._read(self.value_ptr, 4)
            if not base:
                return f"@{self.value_ptr:#x}: could not be read or is 0 FAILED"
            value += base
        if self.orr:
            old = self._read(address, self.size)
            if old is None:
                return f"[{address:#x}] could not be read FAILED"
            value |= old
        data = (value & ((1 << (8 * self.size)) - 1)).to_bytes(self.size, "little")
        done = ctypes.c_size_t()
        ok = bool(self.proc) and kernel32.WriteProcessMemory(
            self.proc, ctypes.c_void_p(address), data, self.size, ctypes.byref(done))
        return f"[{address:#x}] = {value:#x}" + ("" if ok else " FAILED")


class FocusThief:
    """--focus-away, when minimising alone leaves the game in front (Windows does not always move
    the focus then): a 1x1 window of this tool takes the focus, as a click on another program's
    window would. Its thread joins the game's input thread for a moment (AttachThreadInput), which
    lets Windows give it the foreground. Nothing outside this tool and the game is touched; close()
    removes the window."""

    def __init__(self, game_hwnd):
        user32.CreateWindowExW.restype = wt.HWND
        user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND,
                                           wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        self.hwnd = user32.CreateWindowExW(0x80 | 0x8, "STATIC", "run_game focus test",  # toolwindow, topmost
                                           0x80000000 | 0x10000000, 0, 0, 1, 1,         # popup, visible
                                           None, None, None, None)
        own = kernel32.GetCurrentThreadId()
        fg = user32.GetForegroundWindow()
        other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        joined = bool(other) and other != own and user32.AttachThreadInput(own, other, True)
        self.took = bool(self.hwnd) and bool(user32.SetForegroundWindow(self.hwnd))
        if joined:
            user32.AttachThreadInput(own, other, False)
        self.pump()

    def pump(self):
        msg = wt.MSG()
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def close(self):
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None
        self.pump()


class GameKeys:
    """Presses keys in the key state of the game's window thread, and nowhere else (the top of
    this file explains how)."""

    def __init__(self, hwnd):
        self.game = user32.GetWindowThreadProcessId(hwnd, None)
        self.own = kernel32.GetCurrentThreadId()
        msg = wt.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # gives this thread an input queue
        self.joined = bool(user32.AttachThreadInput(self.own, self.game, True))

    def _set(self, vk, held):
        state = (ctypes.c_ubyte * 256)()
        user32.GetKeyboardState(state)
        state[vk] = 0x80 if held else 0
        user32.SetKeyboardState(state)

    def press(self, vk, hold=0.12):
        """vk: one key code, or a list held together (a chord such as ALT+S: down in order,
        up in reverse order)."""
        vks = vk if isinstance(vk, list) else [vk]
        for v in vks:
            self._set(v, True)
        time.sleep(hold)
        for v in reversed(vks):
            self._set(v, False)

    def close(self):
        if self.joined:
            user32.AttachThreadInput(self.own, self.game, False)
            self.joined = False


def start_sound(wav):
    """loopback.exe recording the PC's sound into wav: (process, the time its capture began)."""
    rec = subprocess.Popen([LOOPBACK, wav], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    first = rec.stdout.readline().strip()   # "recording ...", once the capture runs
    if not first.startswith("recording"):
        rec.wait()
        raise SystemExit(f"the sound recorder did not start: {first}")
    return rec, time.time()


def stop_sound(rec):
    """Stops the recorder; returns its summary line."""
    try:
        rec.stdin.write("q\n")
        rec.stdin.close()
    except OSError:
        pass
    try:
        out, _ = rec.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        rec.kill()
        out, _ = rec.communicate()
    return out.strip()


def make_shortcut(lnk, target, folder, switches):
    """A Windows shortcut that starts target in folder (written by Windows' own shell object)."""
    env = dict(os.environ, NC_LNK=lnk, NC_TARGET=target, NC_DIR=folder,
               NC_ARGS=" ".join(switches))
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:NC_LNK); "
              "$s.TargetPath = $env:NC_TARGET; $s.WorkingDirectory = $env:NC_DIR; "
              "$s.Arguments = $env:NC_ARGS; $s.Save()")
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   env=env, check=True, stdin=subprocess.DEVNULL)


def launch_via_explorer(exe, lnk):
    """Hand the shortcut to Explorer and return the NC.EXE process it starts."""
    before = {pid for pid, _ in game_processes(exe)}
    subprocess.Popen(["explorer.exe", lnk])
    end = time.time() + 20
    while time.time() < end:
        new = [(pid, parent) for pid, parent in game_processes(exe) if pid not in before]
        if new:
            pid, parent = new[0]
            names = processes()
            print(f"Explorer started NC.EXE as process {pid}; its parent is "
                  f"{names.get(parent, ('(gone)',))[0]} ({parent})")
            return Process(pid)
        time.sleep(0.1)
    raise SystemExit("Explorer did not start NC.EXE within 20 s")


def snapshot(folder):
    out = {}
    for base, _dirs, files in os.walk(folder):
        for name in files:
            path = os.path.join(base, name)
            st = os.stat(path)
            out[os.path.relpath(path, folder)] = (st.st_size, st.st_mtime_ns)
    return out


def start_recorder(hwnd, mkv, log):
    """ffmpeg recording one window (its inside, without the frame) at up to 60 frames a second."""
    source = (f"gfxcapture=hwnd={hwnd}:max_framerate=60:capture_cursor=0,"
              "hwdownload,format=bgra,crop=trunc(iw/2)*2:trunc(ih/2)*2")
    cmd = ["ffmpeg", "-hide_banner", "-y", "-f", "lavfi", "-i", source,
           "-fps_mode", "cfr", "-r", "60", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
           "-pix_fmt", "yuv420p", mkv]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log, stderr=log)


def stop_recorder(rec):
    if rec.poll() is None:
        try:
            rec.stdin.write(b"q")
            rec.stdin.flush()
        except OSError:
            pass
        try:
            rec.wait(30)
        except subprocess.TimeoutExpired:
            rec.kill()
            rec.wait()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("name", help="name of the run, used for the capture file")
    ap.add_argument("--seconds", type=float, default=90.0, help="how long to let it run")
    ap.add_argument("--via-explorer", action="store_true",
                    help="start it through Explorer, as a double-click would")
    ap.add_argument("--sound", action="store_true",
                    help="record what the PC plays too (port/build/loopback.exe)")
    ap.add_argument("--press", metavar="KEY", type=str.upper, choices=sorted(KEYS),
                    help="press KEY again and again in the game's own key state")
    ap.add_argument("--press-every", type=float, default=0.5, metavar="SECONDS")
    ap.add_argument("--hold", type=float, default=0.12, metavar="SECONDS",
                    help="how long each key stays held (default 0.12)")
    ap.add_argument("--press-until", metavar="TEXT",
                    help="stop pressing once the proxy's ncport.log contains TEXT")
    ap.add_argument("--press-until-count", type=int, default=1, metavar="N",
                    help="... contains TEXT N times (default 1)")
    def then_step(text):
        name, _, secs = text.upper().partition(":")
        if not all(k in KEYS for k in name.split("+")) and not (name in ("TYPE", "WAIT", "POKE") and not secs):
            raise argparse.ArgumentTypeError(f"{text}: not one of {', '.join(sorted(KEYS))}, TYPE, WAIT, POKE")
        if secs:
            try:
                float(secs)
            except ValueError:
                raise argparse.ArgumentTypeError(f"{text}: KEY:SECONDS needs a number of seconds")
        return name + (":" + secs if secs else "")

    ap.add_argument("--then", metavar="KEY", type=then_step,
                    nargs="+", default=[],
                    help="after --press-until is met: press these keys once each, in order, "
                         "--then-every seconds apart; TYPE types the --type text at that point")
    ap.add_argument("--then-every", type=float, default=0.6, metavar="SECONDS")
    ap.add_argument("--then-hold", metavar="KEY", type=str.upper, choices=sorted(KEYS),
                    help="after the --then keys: press KEY every --press-every seconds until the "
                         "end (keeps a menu up: the title menu falls back to the films after 1.7 s "
                         "without a key)")
    ap.add_argument("--focus-away", type=float, nargs="+", metavar="SECONDS",
                    help="minimise the game's window at the first time (it loses the focus, as in "
                         "bug B40) and restore it at the second, if given")
    ap.add_argument("--type", metavar="TEXT",
                    help="the text a TYPE step of --then types, followed by Enter (a cheat code: the "
                         "game reads typed keys from WM_CHAR messages to its own window)")
    ap.add_argument("--watch", action="append", metavar="ADDR[:SIZE]",
                    help="print a value of the game's memory (hex address, 1/2/4 bytes) when it changes")
    ap.add_argument("--poke", action="append", metavar="ADDR[:SIZE]=VALUE",
                    help="write a value into the game's memory at the next POKE step of --then")
    ap.add_argument("--steps", action="store_true",
                    help="every 2 s, print how many clock steps a second the game counts (60 is right)")
    ap.add_argument("--sample-stack", action="store_true",
                    help="while the game's window does not answer, print where its thread is")
    ap.add_argument("switches", nargs="*", help="switches for NC.EXE, after --")
    args = ap.parse_args()
    # if this tool itself gets stuck (a call that waits on a frozen game), say where
    faulthandler.dump_traceback_later(args.seconds + 30, exit=False)

    exe = os.path.join(GAME, "NC.EXE")
    if not os.path.isfile(exe):
        print("port/game has no NC.EXE: run tools/port/test_install.py layout first")
        return 1
    if args.sound and not os.path.isfile(LOOPBACK):
        print("no port/build/loopback.exe: run port/build.py tools first")
        return 1
    dll, plog = os.path.join(GAME, "WINMM.dll"), os.path.join(GAME, "ncport.log")
    if args.press_until and not (os.path.isfile(dll) and test_install.is_our_proxy(dll)):
        print("--press-until reads the proxy's log, but the proxy is not in port/game "
              "(test_install.py proxy on)")
        return 1
    os.makedirs(OUT, exist_ok=True)
    mkv = os.path.join(OUT, args.name + ".mkv")
    mp4 = os.path.join(OUT, args.name + ".mp4")
    wav = os.path.join(OUT, args.name + ".wav")
    log_path = os.path.join(OUT, args.name + ".ffmpeg.log")

    lnk = os.path.join(GAME, "Nightmare Creatures (test).lnk")
    if args.via_explorer:
        make_shortcut(lnk, exe, GAME, args.switches)
    sound = None
    if args.sound:   # before the game, so that the recording holds all of its sound
        sound, sound_t0 = start_sound(wav)
        print(f"recording the PC's sound -> {wav}")
    before = snapshot(GAME)
    print(f"starting {exe} {' '.join(args.switches)} in {GAME}"
          f"{' through Explorer' if args.via_explorer else ''}")
    if args.via_explorer:
        proc = launch_via_explorer(exe, lnk)
    else:
        proc = subprocess.Popen([exe] + args.switches, cwd=GAME)
    t0 = time.time()
    seen, rec, recorded, box, game_window, log = {}, None, None, None, None, None
    focus, keys, presses, last_press = None, None, 0, 0.0
    then = None   # the --then keys still to press, once --press-until is met
    away = list(args.focus_away or [])
    was_hung, sampler, last_sample = False, None, 0.0
    thief = None   # --focus-away: this tool's own window, when it had to take the focus
    steps, last_steps = (StepWatch(proc.pid) if args.steps else None), 0.0
    watches = [MemWatch(proc.pid, w) for w in (args.watch or [])]
    last_watch = 0.0
    pokes = [MemPoke(proc.pid, p) for p in (args.poke or [])]
    try:
        while proc.poll() is None and time.time() - t0 < args.seconds:
            if keys is not None and then is not None:
                # after --press-until: the --then keys once each, then --then-hold until the end
                wait = args.then_every if then else args.press_every
                if time.time() - last_press >= wait:
                    if then:
                        key = then.pop(0)
                    elif args.then_hold:
                        key = args.then_hold
                    else:
                        key = None
                    if key == "WAIT":
                        last_press = time.time()
                    elif key == "POKE":
                        last_press = time.time()
                        what = pokes.pop(0).write() if pokes else "no --poke left"
                        print(f"{time.time() - t0:7.2f} s  poke {what}")
                    elif key == "TYPE":
                        # one character a frame or so: the menu reads one typed key per frame
                        for ch in (args.type or "") + "\r":
                            user32.PostMessageW(game_window, 0x0102, ord(ch), 0)   # WM_CHAR
                            time.sleep(0.25)
                        last_press = time.time()
                        print(f"{time.time() - t0:7.2f} s  typed {args.type!r} and Enter into the game's window")
                    elif key:
                        name, _, secs = key.partition(":")
                        keys.press([KEYS[k] for k in name.split("+")], float(secs) if secs else args.hold)
                        presses += 1
                        last_press = time.time()
                        if key != args.then_hold or then:
                            print(f"{time.time() - t0:7.2f} s  pressed {key}")
                    else:
                        keys.close()
                        keys = None
                        print(f"{time.time() - t0:7.2f} s  no more presses ({presses} in all)")
            elif keys is not None and time.time() - last_press >= args.press_every:
                found = False
                if args.press_until and os.path.isfile(plog):
                    with open(plog, encoding="ascii", errors="replace") as f:
                        found = f.read().count(args.press_until) >= args.press_until_count
                if found and (args.then or args.then_hold):
                    then = list(args.then)
                    last_press = time.time()
                    print(f"{time.time() - t0:7.2f} s  ncport.log has {args.press_until!r}: "
                          f"now {' '.join(args.then) or '-'}"
                          f"{f', then {args.then_hold} until the end' if args.then_hold else ''}")
                elif found:
                    keys.close()
                    keys = None
                    print(f"{time.time() - t0:7.2f} s  ncport.log has {args.press_until!r}"
                          f"{f' {args.press_until_count} times' if args.press_until_count > 1 else ''}"
                          f": no more presses ({presses} in all)")
                else:
                    keys.press(KEYS[args.press], args.hold)
                    presses += 1
                    last_press = time.time()
            now = time.time() - t0
            if away and game_window and now >= away[0]:
                if len(away) == len(args.focus_away):
                    user32.ShowWindow(game_window, 6)          # SW_MINIMIZE
                    print(f"{now:7.2f} s  minimised the game's window (--focus-away)")
                    time.sleep(0.5)
                    if user32.GetForegroundWindow() == game_window:
                        thief = FocusThief(game_window)
                        print(f"{time.time() - t0:7.2f} s  the game was still in front: a window of this "
                              f"tool took the focus: {'yes' if thief.took else 'refused by Windows'}")
                else:
                    if thief:
                        thief.close()
                        thief = None
                    user32.ShowWindow(game_window, 9)          # SW_RESTORE
                    front = user32.SetForegroundWindow(game_window)
                    print(f"{now:7.2f} s  restored the game's window; brought to the front: "
                          f"{'yes' if front else 'refused by Windows'}")
                away.pop(0)
            if game_window:
                hung = bool(user32.IsHungAppWindow(game_window))
                if hung != was_hung:
                    was_hung = hung
                    print(f"{now:7.2f} s  the game's window {'is NOT RESPONDING' if hung else 'answers again'}")
                if hung and args.sample_stack and now - last_sample >= 2:
                    last_sample = now
                    sampler = sampler or StackSampler(game_window)
                    print(f"{now:7.2f} s  the game's thread: {sampler.sample()}")
            if thief:
                thief.pump()
            now = time.time() - t0
            if watches and now - last_watch >= 1:
                last_watch = now
                for w in watches:
                    changed = w.poll()
                    if changed is not None:
                        print(f"{now:7.2f} s  {w.name}: {changed}")
            if steps and now - last_steps >= 2:
                last_steps = now
                rate = steps.rate(now)
                if rate is not None:
                    print(f"{now:7.2f} s  clock: {rate:5.1f} steps a second")
            pid, title = foreground()
            if (pid, title) != focus:
                focus = (pid, title)
                owner = "the game" if pid == proc.pid else processes().get(pid, ("?",))[0]
                print(f"{now:7.2f} s  focus: {owner} ({pid}), window {title!r}")
            for hwnd, cls, title, visible, w, h, x, y in windows(proc.pid):
                desc = (f"class {cls!r}, title {title!r}, inside {w}x{h} at ({x},{y}), "
                        f"{'shown' if visible else 'hidden'}"
                        f"{', minimised' if visible and user32.IsIconic(hwnd) else ''}")
                if seen.get(hwnd) != desc:
                    print(f"{now:7.2f} s  window {hwnd:#x}: {desc}")
                    seen[hwnd] = desc
                if cls == "#32770" and visible and box is None:
                    box = hwnd
                    print(f"{now:7.2f} s  message box {title!r}: {' / '.join(dialog_text(hwnd))}")
                if (rec is None and visible and cls != "#32770" and w >= 320 and h >= 200):
                    game_window = hwnd
                    log = open(log_path, "w", encoding="utf-8")
                    rec = start_recorder(hwnd, mkv, log)
                    recorded = now
                    print(f"{now:7.2f} s  recording window {hwnd:#x} -> {mp4}")
                    if args.press:
                        keys = GameKeys(hwnd)
                        until = (f" until ncport.log has {args.press_until!r}"
                                 f"{f' {args.press_until_count} times' if args.press_until_count > 1 else ''}"
                                 if args.press_until else "")
                        print(f"{now:7.2f} s  pressing {args.press} every {args.press_every} s "
                              f"in the game's key state{until}"
                              f"{'' if keys.joined else ': FAILED to join its thread, no presses'}")
                        if not keys.joined:
                            keys = None
            if box is not None:
                time.sleep(3)
                user32.PostMessageW(box, WM_CLOSE, 0, 0)
                print(f"{time.time() - t0:7.2f} s  closed the message box")
                break
            time.sleep(0.25)
        if proc.poll() is None:
            how = "quit by itself after the message box"
            if box is None:
                target = game_window or next((w[0] for w in windows(proc.pid) if w[3]), None)
                if target and args.sample_stack:
                    sampler = sampler or StackSampler(target)   # opened before the window goes
                if target:
                    user32.PostMessageW(target, WM_CLOSE, 0, 0)
                    print(f"{time.time() - t0:7.2f} s  asked the program to quit (WM_CLOSE)")
                how = "quit when asked"
            try:
                if args.sample_stack and sampler is not None:
                    try:
                        proc.wait(5)
                    except subprocess.TimeoutExpired:
                        for _ in range(3):         # still there after 5 s: where is it?
                            print(f"{time.time() - t0:7.2f} s  quitting, the game's thread: "
                                  f"{sampler.sample()}")
                            time.sleep(1)
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait()
                how = "did not quit within 15 s: ended by force"
        else:
            how = "ended by itself"
    finally:
        if keys is not None:
            keys.close()
            print(f"{time.time() - t0:7.2f} s  stopped pressing ({presses} presses in all)")
        if rec is not None:
            stop_recorder(rec)
            log.close()
        if sound is not None:
            summary = stop_sound(sound)
    print(f"{time.time() - t0:7.2f} s  program {how}; exit code {proc.returncode} "
          f"(0x{proc.returncode & 0xFFFFFFFF:08X})")
    if sound is not None:
        lead = sound_t0 - t0
        print(f"sound: {wav} (from {abs(lead):.2f} s {'after' if lead >= 0 else 'before'} "
              f"the start): {summary}")

    if rec is not None and os.path.isfile(mkv):
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", mkv]
        if sound is not None and os.path.isfile(wav):
            # the sound from the moment the picture's recorder started
            skip = max(0.0, t0 + recorded - sound_t0)
            cmd += ["-ss", f"{skip:.3f}", "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest"]
        else:
            cmd += ["-c", "copy"]
        done = subprocess.run(cmd + [mp4])
        if done.returncode == 0:
            os.remove(mkv)
            print(f"capture: {mp4} (from {recorded:.2f} s after the start"
                  f"{', with the sound' if sound is not None else ''})")
        else:
            print(f"capture: could not turn {mkv} into .mp4; see {log_path}")
    elif rec is None:
        print("capture: none (no game window of at least 320 x 200 appeared)")

    after = snapshot(GAME)
    added = sorted(set(after) - set(before))
    changed = sorted(k for k in set(after) & set(before) if after[k] != before[k])
    print(f"port/game: added {', '.join(added) or 'nothing'}; changed {', '.join(changed) or 'nothing'}")
    print("registry key HKLM\\SOFTWARE\\" + test_install.GAME_KEY)
    for label, hive, path in test_install.REGISTRY_PLACES:
        print(f"    {label}:")
        if not test_install.reg_dump(hive, path, 1):
            print("        (none)")

    if os.path.isfile(dll) and test_install.is_our_proxy(dll):
        if os.path.isfile(plog) and plog in [os.path.join(GAME, k) for k in added + changed]:
            keep = os.path.join(OUT, args.name + ".ncport.log")
            shutil.copyfile(plog, keep)
            print(f"proxy log (kept as {keep}):")
            with open(plog, encoding="ascii", errors="replace") as f:
                for line in f:
                    print("    " + line.rstrip("\r\n"))
        else:
            print("proxy log: NOT WRITTEN in this run (was the proxy loaded?)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
