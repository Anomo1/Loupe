"""New in 0.4, used like a person would, at 1440 and 375 px: addresses, first download, languages, copy, PC pictures. Needs the test server and the internet.

venv/Scripts/python tests/ui_check_v4.py [base] [screenshot folder]
"""
import json
import os
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8766/?t=testtoken"
ROOT, TMP = BASE.split("/?")[0], os.path.join(os.environ["TEMP"], "loupe_ui")
SHOTS = sys.argv[2] if len(sys.argv) > 2 else os.path.join(TMP, "shots")
PC = os.path.join(TMP, "pc")
os.makedirs(SHOTS, exist_ok=True)
bad, n = [], 0


def check(ok, what):
    global n
    n += 1
    if not ok:
        bad.append(what)
        print("FAIL:", what, flush=True)


def until(page, what, s=60):
    """Waits for it, and lets the check that follows say that it never came. A fixed wait fails on a busy PC."""
    t = time.time()
    while time.time() - t < s and not page.evaluate(what):
        time.sleep(.1)


def api(p, body=None):
    r = urllib.request.Request(ROOT + p, data=json.dumps(body).encode() if body is not None else None, headers={"X-Loupe-Token": "testtoken", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=60))


api("/api/settings", {"out_dir": os.path.join(TMP, "out"), "pc_folders": [PC] if os.path.isdir(PC) else [], "lang": "en", "pc_words": False, "signin": ""})
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    c = b.new_context(viewport={"width": 1440, "height": 900}, bypass_csp=True)
    pg = c.new_page()
    errs = []
    pg.on("console", lambda m: errs.append(m.text) if m.type in ("error", "warning") else None)
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE)
    pg.wait_for_selector("#status li")
    for _ in range(240):
        if api("/api/state")["clip"]["status"] == "ready":
            break
        time.sleep(0.5)
    check(api("/api/state")["clip"]["status"] == "ready", "matching model ready")
    # an address in the box
    pg.fill("#q", "red car")
    check(pg.inner_text("#findLabel") == "Find 50 images" and pg.is_hidden("#allBtn"), "words: a number of images")
    pg.fill("#q", "https://commons.wikimedia.org/wiki/Category:Featured_pictures_of_lighthouses")
    check(pg.inner_text("#findLabel") == "Get all images" and pg.is_visible("#allBtn"), "address: all images of the page")
    pg.click("[data-count='25']")
    check(pg.inner_text("#findLabel") == "Find 25 images", "address with a number")
    pg.click("#allBtn")
    check(pg.inner_text("#findLabel") == "Get all images", "back to all")
    pg.screenshot(path=os.path.join(SHOTS, "v4_address.png"))
    page = sys.argv[3] if len(sys.argv) > 3 else "https://www.nasa.gov/image-of-the-day/"
    pg.fill("#q", page)
    pg.click("#findBtn")
    pg.wait_for_selector("#runView:not([hidden])")
    for _ in range(180):
        st = api("/api/runs")[0]
        if st["state"] in ("done", "exhausted", "failed", "stopped"):
            break
        time.sleep(1)
    time.sleep(1)
    print("page:", st["state"], st["saved"], "|", pg.inner_text("#runMsg"), "|", pg.inner_text("#runNums"), "|", pg.inner_text("#runQ"))
    check((st["state"] == "done" and st["saved"] > 0 and st["target"] == st["saved"]) or api(f"/api/runs/{st['id']}")["ledger"].get("dup_history", 0) > 20, f"every image of a page ({st['state']} {st['saved']}/{st['target']})")
    pg.screenshot(path=os.path.join(SHOTS, "v4_page.png"))
    # words in another language
    pg.click("#newBtn")
    pg.fill("#q", "coche rojo clásico")
    pg.fill("#count", "12")
    pg.click("#findBtn")
    time.sleep(1)
    for _ in range(180):
        st = api("/api/runs")[0]
        if st["state"] in ("done", "exhausted", "failed", "stopped") and st["query"].startswith("coche"):
            break
        time.sleep(1)
    time.sleep(1)
    d = api(f"/api/runs/{st['id']}")
    print("spanish:", st["state"], st["saved"], "english:", d["english"], d["ledger"], "seconds", d["seconds"])
    check(st["state"] == "done" and st["saved"] == 12, f"Spanish words find 12 ({st['saved']})")
    pg.click("#detailsBtn")
    check("car" in pg.inner_text("#english").lower(), f"the English words are shown ({pg.inner_text('#english')})")
    pg.screenshot(path=os.path.join(SHOTS, "v4_spanish.png"))
    # moving with the keys
    pg.focus("#grid .tile")
    a = pg.evaluate("document.activeElement.dataset.id")
    pg.keyboard.press("ArrowDown")
    b2 = pg.evaluate("[document.activeElement.dataset.id, document.activeElement.closest('.grow-row')?.style.top]")
    check(b2[0] != a and b2[1] != "0px", f"arrow down goes to the next row ({b2})")
    pg.keyboard.press("ArrowUp")
    check(pg.evaluate("document.activeElement.dataset.id") == a, "arrow up comes back")
    pg.keyboard.press("End")
    check(pg.evaluate("+document.activeElement.dataset.id === S.images.at(-1).id"), "End goes to the last")
    # the CSV "Show" button used to be refused
    r = api(f"/api/runs/{st['id']}/links", {})
    pg.evaluate("window.__open = 0")
    check(r["path"].endswith(".csv"), "link list written")
    os.remove(r["path"])
    # pictures of the PC by words
    if os.path.isdir(PC):
        pg.click("#libBtn")
        pg.check("#libPc")
        for _ in range(240):
            if api("/api/state")["pcwords"]["status"] == "ready":
                break
            time.sleep(0.5)
        pg.fill("#libQ", "ein Hund")
        pg.wait_for_function("S.images.some(i => i.id < 0)", timeout=60000)
        got = pg.evaluate("S.images.filter(i => i.id < 0).map(i => i.path)")
        check(len(got) > 0, f"PC pictures are found by words ({len(got)})")
        pg.screenshot(path=os.path.join(SHOTS, "v4_pc.png"))
        k = pg.evaluate("S.images.findIndex(i => i.id < 0)")
        pg.evaluate(f"openViewer({k})")
        until(pg, "$('vImg').complete && $('vImg').naturalWidth > 0")
        check(pg.is_hidden("[data-va=remove]") and pg.evaluate("$('vImg').naturalWidth") > 0, "a PC picture opens and cannot be removed here")
        pg.click("[data-va=example]")
        until(pg, "S.refs.length > 0")
        check(pg.evaluate("S.refs.length") == 1, "a PC picture can be an example")
        pg.keyboard.press("Escape")
    # settings and languages
    pg.click("#settingsBtn")
    check(pg.is_visible("#s_lang") and pg.is_visible("#s_sign"), "new settings there")
    pg.select_option("#s_sign", "file")
    check(pg.is_visible("#s_signFile"), "file field appears")
    pg.fill("#s_signFile", "C:\\nothing\\cookies.txt")
    pg.click("#setForm button[type=submit]")
    until(pg, "/not found/.test($('setMsg').textContent)")
    check("not found" in pg.inner_text("#setMsg"), "a missing cookies file is said")
    pg.select_option("#s_sign", "")
    pg.screenshot(path=os.path.join(SHOTS, "v4_settings.png"), full_page=True)
    # small window
    m = b.new_context(viewport={"width": 375, "height": 780}, bypass_csp=True).new_page()
    m.goto(BASE)
    m.wait_for_selector("#status li", state="attached")
    m.fill("#q", "https://example.com/page")
    m.screenshot(path=os.path.join(SHOTS, "v4_375.png"))
    check(m.evaluate("document.documentElement.scrollWidth <= 375 && document.getElementById('main').scrollWidth <= document.getElementById('main').clientWidth"), "no sideways scrolling at 375")
    # the first download, as events from the server would show it
    m.click("#menuBtn")
    m.keyboard.press("Escape")
    m.fill("#q", "")
    m.evaluate("S.st.clip = {status: 'loading', detail: '', done: 3e8, total: 858699193}; renderStatus()")
    check(m.is_visible("#first") and "286 of 819 MB" in m.inner_text("#firstNums"), f"first download is explained ({m.inner_text('#firstNums')})")
    m.screenshot(path=os.path.join(SHOTS, "v4_first.png"))
    m.evaluate("S.st.clip = {status: 'failed', detail: 'URLError: no network', done: 0, total: 0}; renderStatus()")
    check(m.is_visible("#firstRetry"), "failed download can be tried again")
    errs = [e for e in errs if "400" not in e]  # the missing cookies file
    check(not errs, f"console: {errs[:3]}")
    b.close()
print(f"{n - len(bad)} of {n} passed")
