"""Starts the local SearXNG (Docker inside WSL) when it is installed on this PC, and keeps WSL alive while Loupe runs.

WSL stops its containers when no WSL process is alive, so a 'sleep infinity' process stays up until Loupe closes.
"""
import os
import subprocess
import threading
import time
import urllib.request

URL = "http://127.0.0.1:8888"
STACK_DIR = os.path.expanduser("~/.claude/mcp-servers/searxng-mcp")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def up(timeout=2):
    try:
        with urllib.request.urlopen(URL + "/healthz", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        try:
            with urllib.request.urlopen(URL + "/", timeout=timeout) as r:
                return r.status == 200
        except Exception:
            return False


def installed():
    return os.path.isfile(os.path.join(STACK_DIR, "docker-compose.yml")) or os.path.isfile(os.path.join(STACK_DIR, "stack.cmd"))


class Searx:
    def __init__(self, on_status=None):
        self.status = "unknown"
        self.keepalive = None
        self.on_status = on_status or (lambda s: None)

    def _set(self, s):
        self.status = s
        self.on_status(s)

    def start(self):
        threading.Thread(target=self._start, daemon=True).start()

    def _start(self):
        if up():
            self._set("up")
            self._keep()
            return
        if not installed():
            self._set("absent")
            return
        self._set("starting")
        self._keep()
        wsl_dir = "/mnt/" + STACK_DIR[0].lower() + STACK_DIR[2:].replace("\\", "/")
        try:
            subprocess.run(["wsl.exe", "-d", "Ubuntu", "-e", "bash", "-lc",
                            f"systemctl start docker >/dev/null 2>&1; cd '{wsl_dir}' && docker compose up -d"],
                           capture_output=True, timeout=120, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        except Exception:
            pass
        for _ in range(60):
            if up():
                self._set("up")
                return
            time.sleep(1)
        self._set("down")

    def _keep(self):
        if self.keepalive is None and installed():
            try:
                self.keepalive = subprocess.Popen(["wsl.exe", "-d", "Ubuntu", "-e", "sleep", "infinity"],
                                                  creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                self.keepalive = None

    def close(self):
        if self.keepalive is not None:
            try:
                self.keepalive.kill()
            except Exception:
                pass
            self.keepalive = None
