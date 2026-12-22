"""SQLite store: runs, saved images, PC index, settings."""
import json
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path

APP = Path(__file__).resolve().parent
HOME = APP.parent
INSTALLED = bool(getattr(sys, "frozen", False))


def known_folder(guid, fallback):
    """Where Windows really keeps this folder: OneDrive and many people move Pictures and Downloads somewhere else."""
    try:
        import ctypes
        import uuid
        p = ctypes.c_wchar_p()
        g = (ctypes.c_byte * 16)(*[b - 256 if b > 127 else b for b in uuid.UUID(guid).bytes_le])
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0 and p.value:
            r = Path(p.value)
            ctypes.windll.ole32.CoTaskMemFree(p)
            return r
    except Exception:
        pass
    return Path.home() / fallback


PICTURES = known_folder("33e28130-4e1e-4676-835a-98395c3bc3bb", "Pictures")
DOWNLOADS = known_folder("374de290-123f-4565-9164-39c4925e467b", "Downloads")
_LOCAL = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Loupe"
DATA = Path(os.environ.get("LOUPE_DATA") or (_LOCAL if INSTALLED else HOME / "data"))
# The model is big: test folders share the one of the program.
MODEL_DIR = Path(os.environ.get("LOUPE_MODEL") or (DATA if INSTALLED else HOME / "data") / "model")

SCHEMA = """
create table if not exists runs(
  id integer primary key, query text, opts text, folder text, state text, target int,
  created real, finished real, ledger text, sources text);
create table if not exists images(
  id integer primary key, run_id int, path text, sha text, phash int, w int, h int, bytes int,
  source text, url text, ukey text, page text, title text, license text, author text, score real,
  emb blob, created real, removed int default 0);
create index if not exists images_run on images(run_id);
create index if not exists images_sha on images(sha);
create index if not exists images_ukey on images(ukey);
create table if not exists localfiles(path text primary key, size int, mtime real, sha text, phash int);
create table if not exists refs(id integer primary key, path text, url text, emb blob, created real);
create table if not exists settings(k text primary key, v text);
create table if not exists english(q text primary key, en text);
create table if not exists pcwords(path text primary key, mtime real, w int, h int, emb blob);
"""

DEFAULTS = {
    "out_dir": str(PICTURES / "Loupe"),
    "name_template": "{query} {n}",
    "workers": 32,
    "pc_folders": [str(PICTURES)],
    "near_dup": "normal",       # loose / normal / strict
    "safe": True,
    "sources": None,             # None = each source's default
    "blocked": ["shutterstock.com", "alamy.com", "dreamstime.com", "123rf.com", "istockphoto.com", "gettyimages.com",
                "depositphotos.com", "stock.adobe.com", "vectorstock.com"],
    "write_info": True,
    "start_searxng": True,
    "save_format": "original",   # original / jpg / png / webp
    "translate": True,           # let MyMemory turn the words into English for the matching model
    "pc_words": False,           # describe-search over the pictures in pc_folders too
    "signin": "",                # for pages you add: "" none, "firefox", or the path of a cookies.txt
    "updates": True,             # ask GitHub once a day whether there is a newer Loupe
    "lang": "",                  # "" = the language of Windows
}


class Store:
    def __init__(self, path=None):
        DATA.mkdir(parents=True, exist_ok=True)
        self.path = str(path or DATA / "loupe.db")
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.db.row_factory = sqlite3.Row
        with self.lock:
            self.db.execute("pragma journal_mode=wal")
            self.db.executescript(SCHEMA)
            cols = {r[1] for r in self.db.execute("pragma table_info(images)")}
            if "look" not in cols:  # 0.2: how good the picture looks (LAION aesthetic score)
                self.db.execute("alter table images add column look real")
            self.db.commit()

    def q(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def x(self, sql, args=()):
        with self.lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur.lastrowid

    def xmany(self, sql, rows):
        with self.lock:
            self.db.executemany(sql, rows)
            self.db.commit()

    def note(self, k, default=None):
        """Small things the program remembers for itself (window place, last update check)."""
        r = self.q("select v from settings where k=?", ("_" + k,))
        try:
            return json.loads(r[0]["v"]) if r else default
        except ValueError:
            return default

    def set_note(self, k, v):
        self.x("insert into settings(k, v) values(?, ?) on conflict(k) do update set v=excluded.v", ("_" + k, json.dumps(v)))

    # settings
    def settings(self):
        s = dict(DEFAULTS)
        for r in self.q("select k, v from settings"):
            try:
                if r["k"] in DEFAULTS:
                    s[r["k"]] = json.loads(r["v"])
            except ValueError:
                pass
        return s

    def set_settings(self, patch):
        for k, v in patch.items():
            if k in DEFAULTS:
                self.x("insert into settings(k, v) values(?, ?) on conflict(k) do update set v=excluded.v", (k, json.dumps(v)))

    # runs
    def new_run(self, query, opts, folder, target):
        return self.x("insert into runs(query, opts, folder, state, target, created, ledger, sources) values(?,?,?,?,?,?,?,?)",
                      (query, json.dumps(opts), folder, "running", target, time.time(), "{}", "{}"))

    def run(self, rid):
        r = self.q("select * from runs where id=?", (rid,))
        return dict(r[0]) if r else None

    def runs(self):
        rows = self.q("""select r.*, (select count(*) from images i where i.run_id=r.id and i.removed=0) as saved,
                         (select id from images i where i.run_id=r.id and i.removed=0 order by score desc limit 1) as cover
                         from runs r order by r.id desc limit 500""")
        out = []
        for r in rows:
            d = dict(r)
            d["opts"] = json.loads(d["opts"] or "{}")
            d["ledger"] = json.loads(d["ledger"] or "{}")
            d["sources"] = json.loads(d["sources"] or "{}")
            out.append(d)
        return out

    def images(self, rid):
        return [dict(r) for r in self.q(
            "select id, run_id, path, w, h, bytes, source, url, page, title, license, author, score, look, created from images "
            "where run_id=? and removed=0 order by id", (rid,))]

    def image(self, iid):
        r = self.q("select * from images where id=?", (iid,))
        return dict(r[0]) if r else None

    def update_run(self, rid, **f):
        if not f:
            return
        cols = ", ".join(f"{k}=?" for k in f)
        vals = [json.dumps(v) if isinstance(v, (dict, list)) else v for v in f.values()]
        self.x(f"update runs set {cols} where id=?", (*vals, rid))

    def add_image(self, d):
        keys = ("run_id", "path", "sha", "phash", "w", "h", "bytes", "source", "url", "ukey", "page", "title",
                "license", "author", "score", "look", "emb", "created")
        return self.x(f"insert into images({', '.join(keys)}) values({', '.join('?' * len(keys))})",
                      tuple(d.get(k) for k in keys))

    def history(self, exclude_run=None):
        """Saved and removed images of other runs: what a new run must never bring again."""
        rows = self.q("select sha, phash, ukey, emb from images where run_id is not ?", (exclude_run,))
        return _pack(rows)

    def run_sets(self, rid):
        return _pack(self.q("select sha, phash, ukey, emb from images where run_id=?", (rid,)))

    def mark_interrupted(self):
        self.x("update runs set state='interrupted' where state in ('running', 'paused', 'starting', 'queued')")

    def folder_images(self, folder):
        return [dict(r) for r in self.q(
            "select i.path, i.source, i.url, i.page, i.title, i.license, i.author, i.w, i.h, i.bytes, i.sha, i.score, r.query "
            "from images i join runs r on r.id=i.run_id where r.folder=? and i.removed=0 order by i.id", (folder,))]


def _pack(rows):
    import numpy as np
    embs = [np.frombuffer(r["emb"], np.float32) for r in rows if r["emb"]]
    return {
        "shas": {r["sha"] for r in rows if r["sha"]},
        "hashes": np.array([r["phash"] for r in rows if r["phash"] is not None], np.int64),
        "ukeys": {r["ukey"] for r in rows if r["ukey"]},
        "embs": np.stack(embs) if embs else None,
    }
