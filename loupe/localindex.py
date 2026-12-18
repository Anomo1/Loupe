"""Index of images already on the PC (chosen folders): SHA-256 and perceptual hash, incremental."""
import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import imaging

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".jfif", ".avif"}
SKIP_DIRS = {"node_modules", ".git", "$recycle.bin", "appdata", "venv", "__pycache__"}


def _sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class LocalIndex:
    def __init__(self, store, on_progress=None):
        self.store = store
        self.on_progress = on_progress or (lambda d: None)
        self.state = {"status": "idle", "done": 0, "total": 0, "files": 0}
        self.shas = set()
        self.hashes = np.zeros(0, np.int64)
        self._lock = threading.Lock()
        self._thread = None
        self._stop = False
        self.load()

    def load(self):
        rows = self.store.q("select sha, phash from localfiles where sha is not null")
        with self._lock:
            self.shas = {r["sha"] for r in rows}
            self.hashes = np.array([r["phash"] for r in rows if r["phash"] is not None], np.int64)
        self.state["files"] = len(rows)

    def snapshot(self):
        with self._lock:
            return self.shas, self.hashes

    def start(self, folders):
        if self._thread and self._thread.is_alive():
            return
        self._stop = False
        self._thread = threading.Thread(target=self._run, args=(list(folders),), daemon=True)
        self._thread.start()

    def stop(self):
        self._stop = True

    def _walk(self, root):
        stack = [root]
        while stack and not self._stop:
            d = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                if e.name.lower() not in SKIP_DIRS and not e.name.startswith("."):
                                    stack.append(e.path)
                            elif os.path.splitext(e.name)[1].lower() in IMG_EXT:
                                st = e.stat()
                                if st.st_size > 1024:
                                    yield os.path.normcase(e.path), st.st_size, st.st_mtime
                        except OSError:
                            continue
            except OSError:
                continue

    def _one(self, item):
        path, size, mtime = item
        try:
            sha = _sha_file(path)
            ph = imaging.phash(imaging.quick_open_for_index(path))
        except Exception:
            sha, ph = None, None
        return path, size, mtime, sha, ph

    def _run(self, folders):
        t0 = time.time()
        self.state.update(status="scanning", done=0, total=0)
        self.on_progress(dict(self.state))
        known = {r["path"]: (r["size"], r["mtime"]) for r in self.store.q("select path, size, mtime from localfiles")}
        found, todo = set(), []
        for f in folders:
            if os.path.isdir(f):
                for path, size, mtime in self._walk(f):
                    found.add(path)
                    if known.get(path) != (size, mtime):
                        todo.append((path, size, mtime))
        gone = [p for p in known if p not in found] if not self._stop else []
        if gone:
            self.store.xmany("delete from localfiles where path=?", [(p,) for p in gone])
        self.state.update(status="indexing", total=len(todo))
        self.on_progress(dict(self.state))
        last, i = 0, 0
        with ThreadPoolExecutor(6) as ex:
            # Small chunks so stop() takes effect within one chunk instead of after every queued file.
            for k in range(0, len(todo), 120):
                if self._stop:
                    break
                rows = list(ex.map(self._one, todo[k:k + 120]))
                self._flush(rows)
                i += len(rows)
                if time.time() - last > 0.5:
                    last = time.time()
                    self.state["done"] = i
                    self.on_progress(dict(self.state))
        self.load()
        self.state.update(status="ready", done=len(todo), seconds=round(time.time() - t0, 1))
        self.on_progress(dict(self.state))

    def _flush(self, rows):
        if rows:
            self.store.xmany("insert into localfiles(path, size, mtime, sha, phash) values(?,?,?,?,?) "
                             "on conflict(path) do update set size=excluded.size, mtime=excluded.mtime, sha=excluded.sha, phash=excluded.phash", rows)

    def add_saved(self, path, size, mtime, sha, ph):
        """Files Loupe itself saves go straight into the index."""
        self._flush([(os.path.normcase(path), size, mtime, sha, ph)])
        with self._lock:
            self.shas.add(sha)
            self.hashes = np.append(self.hashes, np.int64(ph))
