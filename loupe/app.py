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


def build(port, token):
    from .ai import Clip
    from .engine import Engine
    from .localindex import LocalIndex
    from .searx import Searx
    from .server import create_app

    store = Store()
    ctx = SimpleNamespace(store=store, port=port, token=token, pick_folder=None)
    emit = lambda kind, data: ctx.engine.emit(kind, data) if getattr(ctx, "engine", None) else None  # noqa: E731
    ctx.clip = Clip(on_status=lambda s, d: emit("clip", {"status": s, "detail": d}))
    ctx.index = LocalIndex(store, on_progress=lambda st: emit("index", st))
    ctx.searx = Searx(on_status=lambda s: emit("searxng", {"status": s}))
    ctx.engine = Engine(store, ctx.clip, ctx.index)

    def on_start():
        ctx.clip.start()
        s = store.settings()
        if s.get("pc_folders"):
            ctx.index.start(s["pc_folders"])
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
    server.should_exit = True
    th.join(15)
    ctx.index.stop()
    ctx.searx.close()
    _purge_trash()


def main():
    args = sys.argv[1:]
    if args and args[0] == "--serve":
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
    _log_to_file()
    try:
        import webview
        ctx, server, th, url = serve()
        smoke = os.environ.get("LOUPE_SMOKE") == "1"  # test: hidden window, checks the page loads, then closes
        window = webview.create_window("Loupe", url, width=1440, height=920, min_size=(360, 560),
                                       background_color="#141517", text_select=True, hidden=smoke)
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
            r = window.create_file_dialog(webview.FOLDER_DIALOG)
            return r[0] if r else ""
        ctx.pick_folder = pick_folder
        webview.start(private_mode=False, storage_path=str(DATA / "webview"))
        shutdown(ctx, server, th)
    except Exception:
        traceback.print_exc()
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "Loupe could not start. Details are in data\\loupe.log.", "Loupe", 0x10)
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
