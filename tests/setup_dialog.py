"""Clicks through the real windows of the setup on an invisible desktop: install with Escape pressed in the middle, then remove.

venv/Scripts/python tests/setup_dialog.py <new empty folder>
"""
import ctypes as C
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes as W

from PIL import Image

T = os.path.abspath(sys.argv[1])
assert not os.path.exists(T) or not os.listdir(T), "give a folder that is new or empty"
os.makedirs(T, exist_ok=True)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
u, g, k = C.WinDLL("user32", use_last_error=True), C.WinDLL("gdi32"), C.WinDLL("kernel32", use_last_error=True)
u.CreateDesktopW.restype = C.c_void_p
u.GetWindowDC.restype = g.CreateCompatibleDC.restype = g.CreateCompatibleBitmap.restype = g.SelectObject.restype = C.c_void_p
NAME, bad, finished = f"LoupeSetupTest{os.getpid()}", [], False
env = {**os.environ, "LOUPE_DIR": os.path.join(T, "inst"), "LOUPE_REG": r"Software\LoupeTestReg", "LOUPE_DATA": os.path.join(T, "data"), "LOUPE_MODEL": os.path.join(ROOT, "data", "model"),
       "LOUPE_SMOKE": "1", "LOUPE_NO_UPDATES": "1"}


def check(ok, what):
    print("ok  " if ok else "FAIL", what, flush=True)
    if not ok:
        bad.append(what)


class SI(C.Structure):
    _fields_ = [("cb", W.DWORD), ("r", W.LPWSTR), ("desk", W.LPWSTR), ("title", W.LPWSTR), ("n", W.DWORD * 8), ("show", W.WORD), ("cb2", W.WORD), ("r2", C.c_void_p), ("h", W.HANDLE * 3)]


class PI(C.Structure):
    _fields_ = [("p", W.HANDLE), ("t", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]


def start(exe):
    os.environ.update(env)
    si, pi = SI(), PI()
    si.cb, si.desk = C.sizeof(si), NAME
    assert k.CreateProcessW(exe, None, None, None, False, 0, None, None, C.byref(si), C.byref(pi)), C.get_last_error()
    return pi


def ended(pi, s):
    return k.WaitForSingleObject(pi.p, int(s * 1000)) == 0


def free(exe):
    try:
        with open(exe, "r+b"):
            return True
    except OSError:
        return False


def window(pi, s=30):
    out, t = [], time.time()

    @C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def each(h, _):
        pid, b = W.DWORD(), C.create_unicode_buffer(80)
        u.GetWindowThreadProcessId(h, C.byref(pid))
        u.GetClassNameW(h, b, 80)
        if pid.value == pi.pid and b.value == "#32770" and u.IsWindowVisible(h):
            out.append(h)
        return True
    while not out and time.time() - t < s:
        u.EnumDesktopWindows(C.c_void_p(desk), each, 0)
        time.sleep(.1)
    return out[0] if out else None


def photo(h, name):
    r = W.RECT()
    u.GetWindowRect(h, C.byref(r))
    w, hh = r.right - r.left, r.bottom - r.top
    dc = C.c_void_p(u.GetWindowDC(h))
    mem = C.c_void_p(g.CreateCompatibleDC(dc))
    bmp = C.c_void_p(g.CreateCompatibleBitmap(dc, w, hh))
    g.SelectObject(mem, bmp)
    u.PrintWindow(h, mem, 2)
    head = (C.c_uint32 * 10)(40, w, 2 ** 32 - hh, 1 | 32 << 16)
    buf = C.create_string_buffer(w * hh * 4)
    g.GetDIBits(mem, bmp, 0, hh, buf, head, 0)
    Image.frombuffer("RGB", (w, hh), buf.raw, "raw", "BGRX").save(os.path.join(T, name))


def work():
    global finished
    assert u.SetThreadDesktop(C.c_void_p(desk)), C.get_last_error()
    exe = os.path.join(T, "inst", "app", "Loupe.exe")
    p = start(os.path.join(ROOT, "dist", "LoupeSetup.exe"))
    h = window(p)
    check(h, "the setup opens its window")
    time.sleep(1)
    photo(h, "install.png")
    u.PostMessageW(h, 0x400 + 102, 100, 0)  # press Install
    n = 0
    while not ended(p, .05) and n < 2400:  # Escape and the cross, all the time
        n += 1
        if not os.path.exists(exe):
            u.PostMessageW(h, 0x10, 0, 0)
            u.PostMessageW(h, 0x100, 0x1B, 0)
    code = W.DWORD()
    k.GetExitCodeProcess(p.p, C.byref(code))
    check(n < 2400 and code.value == 0 and os.path.isfile(exe) and "new" not in os.listdir(env["LOUPE_DIR"]), f"Escape in the middle does not leave half a Loupe ({n}, {code.value}, {os.listdir(env['LOUPE_DIR'])})")
    log, t = os.path.join(T, "data", "loupe.log"), time.time()
    while time.time() - t < 900 and not (os.path.exists(log) and "SMOKE page" in open(log, encoding="utf-8").read()):
        time.sleep(.5)
    check(time.time() - t < 900, f"Loupe opens by itself afterwards ({time.time() - t:.0f} s)")
    t = time.time()  # a memory guard can pause Loupe for minutes while it closes, and an open Loupe cannot be removed
    while time.time() - t < 900 and not free(exe):
        time.sleep(1)
    check(free(exe), f"Loupe closes ({time.time() - t:.0f} s)")
    p = start(os.path.join(T, "inst", "uninstall.exe"))
    h = window(p)
    check(h, "the window to remove it")
    time.sleep(1)
    photo(h, "remove.png")
    u.PostMessageW(h, 0x10, 0, 0)
    check(ended(p, 10) and os.path.isfile(exe), "the cross removes nothing")
    p = start(os.path.join(T, "inst", "uninstall.exe"))
    h = window(p)
    time.sleep(1)
    u.PostMessageW(h, 0x400 + 102, 100, 0)
    if not ended(p, 180):
        bad.append("the removal hangs")
        k.TerminateProcess(p.p, 1)
    time.sleep(6)
    check(not os.path.exists(env["LOUPE_DIR"]), "removed")
    finished = True


desk = u.CreateDesktopW(NAME, None, None, 0, 0x10000000, None)
assert desk, C.get_last_error()
th = threading.Thread(target=work)
th.start()
th.join()
subprocess.run(["reg", "delete", r"HKCU\Software\LoupeTestReg", "/f"], capture_output=True)
if not finished:
    bad.append("the test itself stopped early")
print("failed:" if bad else "all passed", *bad)
sys.exit(bool(bad))
