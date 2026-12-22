"""Installs dist/LoupeSetup.exe the way a stranger would (new folder, no Python on the path), starts it, uses it and removes it again.

venv/Scripts/python tests/cold_install.py <new empty folder> [--download]
--download: also the first start with the real 820 MB download, with the plug pulled halfway.
Nothing of a real installation is touched: other folder, other registry key, other data.
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
T = os.path.abspath(sys.argv[1])
assert not os.path.exists(T) or not os.listdir(T), "give a folder that is new or empty"
os.makedirs(T, exist_ok=True)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETUP, REG = os.path.join(ROOT, "dist", "LoupeSetup.exe"), r"Software\LoupeTestReg"
KEEP = ("SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "COMSPEC", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "HOMEDRIVE", "HOMEPATH", "USERNAME", "WINDIR")
clean = {k: v for k, v in os.environ.items() if k.upper() in KEEP}
clean["PATH"] = r"C:\Windows\System32;C:\Windows"
inst = os.path.join(T, "inst")
env = {**clean, "LOUPE_DIR": inst, "LOUPE_REG": REG}
exe, bad, n = os.path.join(inst, "app", "Loupe.exe"), [], 0
KEY = rf"HKCU\{REG}\Microsoft\Windows\CurrentVersion\Uninstall\Loupe"


def check(ok, what):
    global n
    n += 1
    print("ok  " if ok else "FAIL", what, flush=True)
    if not ok:
        bad.append(what)


def run(a, e):
    t = time.time()
    r = subprocess.run(a, capture_output=True, text=True, timeout=900, env=e)
    return r, time.time() - t


def api(x, b=None):
    q = urllib.request.Request(f"http://127.0.0.1:{PORT}{x}", data=json.dumps(b).encode() if b is not None else None, headers={"X-Loupe-Token": "tt", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(q, timeout=60))


def serve(e):
    p = subprocess.Popen([exe, "--serve", str(PORT)], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t = time.time()
    while time.time() - t < 60 and p.poll() is None:
        try:
            return p, api("/api/state"), time.time() - t
        except OSError:
            time.sleep(.2)
    raise SystemExit("the server did not start")


def wait(rid, seconds, tick=lambda d: None):
    t = time.time()
    while time.time() - t < seconds:
        d = api(f"/api/runs/{rid}")
        if d["state"] in ("done", "exhausted", "failed"):
            break
        tick(d)
        time.sleep(1)
    return d


r, s = run([SETUP, "--quiet"], env)
check(r.returncode == 0 and os.path.isfile(exe), f"installs in {s:.1f} s {r.stderr[-200:]}")
r, s = run([SETUP, "--quiet"], env)
check(r.returncode == 0 and sorted(os.listdir(inst)) == ["Loupe.lnk", "app", "uninstall.exe"], f"installs over itself ({os.listdir(inst)})")
r, _ = run([os.path.join(inst, "app", "gallery-dl.exe"), "--version"], clean)
check(r.stdout.strip()[:2] == "1.", f"gallery-dl.exe works alone ({r.stdout.strip()} {r.stderr[-200:]})")
r = subprocess.run(["reg", "query", KEY], capture_output=True, text=True)
check("QuietUninstallString" in r.stdout, "is in the list of apps")
one = {**clean, "LOUPE_DATA": os.path.join(T, "data1"), "LOUPE_MODEL": os.path.join(ROOT, "data", "model"), "LOUPE_NO_UPDATES": "1"}
r, s = run([exe], {**one, "LOUPE_SMOKE": "1"})
log = open(os.path.join(T, "data1", "loupe.log"), encoding="utf-8").read()
check("SMOKE page: Find 50" in log and "Traceback" not in log, f"the window shows the page ({log[-400:].strip()})")
e = {**one, "LOUPE_TOKEN": "tt"}
half = "--download" in sys.argv
if half:
    e = {**clean, "LOUPE_DATA": os.path.join(T, "data2"), "LOUPE_TOKEN": "tt"}
p, st, s = serve(e)
check(s < 20, f"answers after {s:.1f} s, version {st['version']}")
api("/api/settings", {"out_dir": os.path.join(T, "pics"), "pc_folders": []})
t0 = time.time()
rid = api("/api/runs", {"query": "rainy tokyo street at night", "target": 20})["id"]
if half:
    while time.time() - t0 < 300 and api("/api/state")["clip"]["done"] < 150 << 20:
        time.sleep(1)
    got = api("/api/state")["clip"]["done"] >> 20
    p.kill()
    p.wait()
    p, st, _ = serve(e)
    time.sleep(4)
    again = api("/api/state")["clip"]["done"] >> 20
    check(got >= 150 and again >= got - 60, f"goes on after a pulled plug: {got} MB before, {again} MB after")
    api(f"/api/runs/{rid}/continue", {})
told = [0]


def tell(d):
    if time.time() - told[0] > 45:
        told[0] = time.time()
        c = api("/api/state")["clip"]
        print("    ", int(time.time() - t0), "s", c["status"], c["done"] >> 20, "MB,", d["state"], d["saved"], flush=True)


d = wait(rid, 480, tell)
check(d["state"] == "done" and d["saved"] == 20, f"20 images {time.time() - t0:.0f} s after the first click: {d['state']} {d['saved']} {d['message']} on {api('/api/state')['clip']['detail']}")
d = wait(api("/api/runs", {"query": "https://www.pinterest.com/pinterest/official-news/", "all": True})["id"], 120)
check(d["state"] == "done" and d["saved"] > 3, f"a whole board through gallery-dl.exe: {d['state']} {d['saved']} {d['message']}")
r, _ = run([SETUP, "--quiet"], env)
check(r.returncode == 1 and os.path.isfile(exe) and "new" not in os.listdir(inst), f"refuses to replace a Loupe that is open and leaves it whole ({r.returncode} {os.listdir(inst)})")
p.kill()
p.wait()
time.sleep(1)
r, _ = run([os.path.join(inst, "uninstall.exe"), "--quiet"], env)
time.sleep(6)
check(r.returncode == 0 and not os.path.exists(inst), f"removes itself completely ({os.path.exists(inst) and os.listdir(inst)})")
check(subprocess.run(["reg", "query", KEY], capture_output=True).returncode != 0, "gone from the list of apps")
check(len(os.listdir(os.path.join(T, "pics"))) > 0, "the saved images are still there")
subprocess.run(["reg", "delete", rf"HKCU\{REG}", "/f"], capture_output=True)
print(f"{n - len(bad)} of {n} passed")
