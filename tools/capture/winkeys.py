"""winkeys.py: press keys in one chosen window, without touching any other window.

The capture tools must press an emulator's own hotkeys (in DuckStation, F9 starts and stops its
recorder and Space pauses and unpauses). A simulated keyboard would type into whatever window
happens to be in front, which could be any program. This module instead sends the key messages
straight to one window, found through the process that owns it. Windows delivers them to that
window only.

How it works: a real key press makes Windows send two messages to the window that has the
keyboard focus, WM_KEYDOWN and WM_KEYUP, each carrying the key's virtual-key code and its scan
code. We post the same two messages to the window we chose. Qt programs such as DuckStation turn
them into ordinary key events, so their hotkeys react as if the key had been pressed.

The user agreed to this method on 2026-12-06 for windows of programs we start ourselves
(emulators, the game). It is not meant for any other window.

Usage (from the project root):
    .venv\\Scripts\\python.exe -I tools\\capture\\winkeys.py --pid PID KEY [KEY ...]
    .venv\\Scripts\\python.exe -I tools\\capture\\winkeys.py --pid PID --list

KEY is F1 to F12, Space, Return, Escape, Tab, Up, Down, Left, Right, or one letter or digit.
--list shows the visible windows of the process.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import sys
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
WM_KEYDOWN, WM_KEYUP, WM_CLOSE = 0x0100, 0x0101, 0x0010
VK = {"SPACE": 0x20, "RETURN": 0x0D, "ENTER": 0x0D, "ESCAPE": 0x1B, "ESC": 0x1B, "TAB": 0x09,
      "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28}
VK.update({f"F{i}": 0x6F + i for i in range(1, 13)})
EXTENDED = {0x25, 0x26, 0x27, 0x28}

EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wt.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetWindow.restype = wt.HWND
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
user32.MapVirtualKeyW.restype = wt.UINT


def vk_of(name):
    """Virtual-key code of a key name (see the module docstring)."""
    key = name.upper()
    if key in VK:
        return VK[key]
    if len(key) == 1 and key.isalnum():
        return ord(key)
    raise ValueError(f"unknown key name: {name}")


def windows_of(pid):
    """Visible top-level windows of a process, as (handle, title), owned windows excluded."""
    found = []

    def callback(hwnd, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            length = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            found.append((hwnd, buf.value))
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return found


def main_window(pid, timeout=30.0):
    """The process's first visible top-level window with a title; waits for it up to timeout s."""
    end = time.time() + timeout
    while time.time() < end:
        titled = [w for w in windows_of(pid) if w[1]]
        if titled:
            return titled[0][0]
        time.sleep(0.25)
    raise TimeoutError(f"no visible window of process {pid} after {timeout:.0f} s")


def press(hwnd, name, hold=0.08):
    """Post one key press (down, short hold, up) to the window."""
    vk = vk_of(name)
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = (1 << 24) if vk in EXTENDED else 0
    down = 1 | (scan << 16) | flags
    up = down | (1 << 30) | (1 << 31)
    if not user32.PostMessageW(hwnd, WM_KEYDOWN, vk, down):
        raise OSError(ctypes.get_last_error(), "PostMessageW WM_KEYDOWN failed")
    time.sleep(hold)
    if not user32.PostMessageW(hwnd, WM_KEYUP, vk, up):
        raise OSError(ctypes.get_last_error(), "PostMessageW WM_KEYUP failed")


def close(hwnd):
    """Ask the window to close, as its close button would."""
    user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pid", type=int, required=True, help="process that owns the window")
    parser.add_argument("--list", action="store_true", help="list the process's windows")
    parser.add_argument("keys", nargs="*", help="keys to press, in order")
    args = parser.parse_args()
    if args.list:
        for hwnd, title in windows_of(args.pid):
            print(f"0x{hwnd:08X}  {title!r}")
        return 0
    hwnd = main_window(args.pid)
    for key in args.keys:
        press(hwnd, key)
        print(f"pressed {key} in window 0x{hwnd:08X}")
        time.sleep(0.2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
