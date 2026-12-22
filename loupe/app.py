"""Loupe desktop app: local server plus a pywebview window.

python -m loupe.app                 the app window
python -m loupe.app --serve [port]  server only, prints the address (for browser tests; use LOUPE_DATA for a test folder)
"""
import os
import secrets
import shutil
import socket
import sys
import threading
import time
import traceback
from types import SimpleNamespace

from .store import DATA, Store


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _log_to_file():
    DATA.mkdir(parents=True, exist_ok=True)
    f = open(DATA / "loupe.log", "a", encoding="utf-8", buffering=1)
    f.write(f"\n--- start {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    if sys.stdout is None or not sys.stdout.isatty():
        sys.stdout = f
    if sys.stderr is None or not sys.stderr.isatty():
        sys.stderr = f


def _clean_staging():
    st = DATA / "staging"
    if st.is_dir():
        shutil.rmtree(st, ignore_errors=True)


def _purge_trash():
    """Removed images go to the Windows Recycle Bin when Loupe closes (undo works until then)."""
    t = DATA / "trash"
    if not t.is_dir():
        return
    try:
        from send2trash import send2trash
    except ImportError:
        return
    for p in t.iterdir():
        try:
            send2trash(str(p))
        except Exception:
            pass


def windows_language():
    try:
        import ctypes
        import locale
        return (locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage()) or "en").split("_")[0]
    except Exception:
        return "en"


class OnlyOne:
    """One Loupe per data folder. A second start shows the window that is already open: two would fight over the same list."""

    def __init__(self):
        import ctypes
        import hashlib
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.CreateEventW.restype = self.k.CreateMutexW.restype = ctypes.c_void_p
        for fn in (self.k.WaitForSingleObject, self.k.SetEvent):
            fn.argtypes = [ctypes.c_void_p, ctypes.c_uint32][:2 if fn is self.k.WaitForSingleObject else 1]
        name = hashlib.sha256(os.path.normcase(str(DATA.resolve())).encode()).hexdigest()[:16]
        self.show = self.k.CreateEventW(None, False, False, f"Local\\LoupeShow{name}")
        self.lock = self.k.CreateMutexW(None, False, f"Local\\Loupe{name}")
        self.first = ctypes.get_last_error() != 183

    def call(self):
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        self.k.SetEvent(self.show)

    def wait(self, fn):
        def loop():
            while True:
                if self.k.WaitForSingleObject(self.show, 0xFFFFFFFF) != 0:
                    return
                fn()
        threading.Thread(target=loop, daemon=True).start()


def work_area():
    """The free part of the main screen in the units the window uses, so Loupe also fits a small laptop."""
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(r), 0)
    try:
        k = ctypes.windll.user32.GetDpiForSystem() / 96
    except AttributeError:
        k = 1
    return int((r.right - r.left) / k), int((r.bottom - r.top) / k)


def has_webview():
    """Is the Microsoft Edge WebView2 part there? Windows 11 has it, some Windows 10 PCs do not."""
    import winreg
    key = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for root, path in ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\" + key), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + key), (winreg.HKEY_CURRENT_USER, "Software\\" + key)):
        try:
            with winreg.OpenKey(root, path) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    return False


def build(port, token):
    from .ai import Clip
    from .engine import Engine
    from .localindex import LocalIndex, PcWords
    from .searx import Searx
    from .server import create_app

    store = Store()
    ctx = SimpleNamespace(store=store, port=port, token=token, pick_folder=None)
    emit = lambda kind, data: ctx.engine.emit(kind, data) if getattr(ctx, "engine", None) else None  # noqa: E731
    ctx.clip = Clip(on_status=lambda s, d: emit("clip", ctx.clip.view()) if hasattr(ctx, "clip") else None)
    ctx.index = LocalIndex(store, on_progress=lambda st: emit("index", st))
    ctx.searx = Searx(on_status=lambda s: emit("searxng", {"status": s}))
    ctx.engine = Engine(store, ctx.clip, ctx.index)
    ctx.engine.own_language = windows_language()
    ctx.updates = os.environ.get("LOUPE_NO_UPDATES") != "1"
    ctx.pcwords = PcWords(store, ctx.clip, ctx.index, busy=lambda: any(r.active and r.state != "paused" for r in list(ctx.engine.runs.values())),
                          on_progress=lambda st: emit("pcwords", st))

    def on_start():
        ctx.clip.start()
        s = store.settings()
        if s.get("pc_folders"):
            ctx.index.start(s["pc_folders"])
        if s.get("pc_words"):
            ctx.pcwords.start()
        if s.get("start_searxng", True):
            ctx.searx.start()
        else:
            ctx.searx.status = "off"
    ctx.on_start = on_start
    return ctx, create_app(ctx)


def serve(port=None, token=None):
    import uvicorn
    port = port or _free_port()
    token = token or secrets.token_urlsafe(24)
    _clean_staging()
    ctx, app = build(port, token)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False,
                                           timeout_graceful_shutdown=5))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    return ctx, server, th, f"http://127.0.0.1:{port}/?t={token}"


def shutdown(ctx, server, th):
    ctx.clip.closing = True
    ctx.pcwords.stop()
    server.should_exit = True
    th.join(15)
    ctx.index.stop()
    ctx.searx.close()
    _purge_trash()


def in_browser():
    """Without WebView2 Loupe still works, in the normal browser."""
    import ctypes
    import webbrowser
    ctx, server, th, url = serve()
    webbrowser.open(url)
    ctypes.windll.user32.MessageBoxW(None, "Loupe is open in your browser. Keep this message open while you use it: closing it closes Loupe.\n\n"
                                     "For Loupe in its own window, install Microsoft Edge WebView2 (free, from microsoft.com).", "Loupe", 0x40)
    shutdown(ctx, server, th)


def main():
    args = sys.argv[1:]
    if args and args[0] == "--serve":
        if sys.stdout is None or sys.stderr is None:  # the installed program has no console
            _log_to_file()
        port = int(args[1]) if len(args) > 1 else None
        token = os.environ.get("LOUPE_TOKEN") or None
        ctx, server, th, url = serve(port, token)
        print(url, flush=True)
        try:
            while th.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        shutdown(ctx, server, th)
        return
    if "--version" in args:
        from . import __version__
        print(__version__)
        return
    one = OnlyOne()
    if not one.first:
        one.call()
        return
    _log_to_file()
    try:
        if not has_webview() or os.environ.get("LOUPE_BROWSER") == "1":
            in_browser()
            return
        import webview
        ctx, server, th, url = serve()
        smoke = os.environ.get("LOUPE_SMOKE") == "1"  # test: hidden window, checks the page loads, then closes
        aw, ah = work_area()
        old = ctx.store.note("window") or {}
        w, h = (max(360, min(aw, int(old.get(k) or d))) for k, d in (("w", min(1440, aw * .92)), ("h", min(920, ah * .94))))
        window = webview.create_window("Loupe", url, width=w, height=max(480, min(ah, h)), min_size=(360, 480), maximized=bool(old.get("max")),
                                       background_color="#141517", text_select=True, hidden=smoke)
        place = {"w": w, "h": h, "max": bool(old.get("max"))}

        def resized(*a):
            if len(a) >= 2 and not place["max"]:
                place.update(w=int(a[-2]), h=int(a[-1]))
        window.events.resized += resized
        window.events.maximized += lambda *_: place.update(max=True)
        window.events.restored += lambda *_: place.update(max=False)

        def to_front():
            import ctypes
            window.restore() if not place["max"] else None
            window.show()
            hwnd = window.native.Handle.ToInt64()
            if ctypes.windll.user32.IsIconic(ctypes.c_void_p(hwnd)):
                ctypes.windll.user32.ShowWindow(ctypes.c_void_p(hwnd), 9)
            ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
        one.wait(to_front)

        def blink(run):
            """A search that ends while you work in another program makes the taskbar button light up."""
            import ctypes
            hwnd = window.native.Handle.ToInt64()
            if ctypes.windll.user32.GetForegroundWindow() != hwnd and not smoke:
                class Info(ctypes.Structure):
                    _fields_ = [("size", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("flags", ctypes.c_uint), ("count", ctypes.c_uint), ("ms", ctypes.c_uint)]
                i = Info(0, hwnd, 2 | 12, 3, 0)
                i.size = ctypes.sizeof(i)
                ctypes.windll.user32.FlashWindowEx(ctypes.byref(i))
        ctx.engine.on_finished = blink
        if smoke:
            def probe():
                time.sleep(6)
                try:
                    r = window.evaluate_js("document.getElementById('findLabel') ? document.getElementById('findLabel').textContent : 'missing'")
                    print(f"SMOKE page: {r}", flush=True)
                except Exception as e:
                    print(f"SMOKE failed: {e}", flush=True)
                window.destroy()
            window.events.loaded += lambda: threading.Thread(target=probe, daemon=True).start()

        def pick_folder():
            r = window.create_file_dialog(webview.FileDialog.FOLDER)
            return r[0] if r else ""

        def pick_file():
            r = window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Text files (*.txt)", "All files (*.*)"))
            return r[0] if r else ""
        ctx.pick_folder, ctx.pick_file = pick_folder, pick_file
        webview.start(private_mode=False, storage_path=str(DATA / "webview"))
        if not smoke:
            ctx.store.set_note("window", place)
        shutdown(ctx, server, th)
    except Exception:
        traceback.print_exc()
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f"Loupe could not start. Details are in {DATA / 'loupe.log'}.", "Loupe", 0x10)
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
