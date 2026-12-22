"""Every screen in every language, at 1440 and 375 px: what is not translated, what is cut off, sideways scrolling. Needs the test server with some finished searches.

venv/Scripts/python tests/lang_check.py [languages, for example de,ja] [base]
"""
import json
import os
import re
import sys
import urllib.request

from playwright.sync_api import sync_playwright

LANGS = (sys.argv[1] if len(sys.argv) > 1 else "es,fr,de,nl,pt,zh,ja,ru").split(",")
BASE = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8766/?t=testtoken"
SHOTS = os.path.join(os.environ["TEMP"], "loupe_ui", "shots")
OK = re.compile(r"^(Loupe|https?:|[A-Z]:\\|r/|[\d.,x+ /·:()-]+$|(JPEG|PNG|WebP|GIF|AVIF|Zip|CSV)$|.*\.(org|com|jpg|png|webp)$)")
NAMES = {"Pinterest", "Tumblr", "DeviantArt", "Pixiv", "Imgur", "Flickr", "Bing Images", "Yandex Images", "Brave Images", "Wallhaven", "Pexels", "Pixabay", "Wikimedia Commons", "Openverse", "Bluesky",
         "ArtStation", "Mastodon", "StockSnap", "Art Institute of Chicago", "Anime", "English", "Shift", "SearXNG (this PC)", "Safebooru (anime)", "Daum (Korean web)", "Danbooru (anime)", "Yande.re (anime, high resolution)", "Konachan (anime wallpapers)"}


def api(p, body):
    r = urllib.request.Request(BASE.split("/?")[0] + p, data=json.dumps(body).encode(), headers={"X-Loupe-Token": "testtoken", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=60))


CUT = """() => [...document.querySelectorAll('button, .label, h1, h2, h3, h4, .note, .run-sub, .muted, label, .chip, select')].filter(e => e.offsetParent && !e.classList.contains('sr')
  && !e.closest('.run-q') && (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflow !== 'visible' || e.getBoundingClientRect().right > innerWidth + 1 || (e.closest('.rail') && e.getBoundingClientRect().right > e.closest('.rail').getBoundingClientRect().right - 8)))
  .map(e => (e.id || e.className) + ': ' + e.textContent.trim().slice(0, 50)).slice(0, 6)"""
bad = 0
missing = set()
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    for lang in LANGS:
        api("/api/settings", {"lang": lang})
        for w in (1440, 375):
            pg = b.new_context(viewport={"width": w, "height": 850}, bypass_csp=True).new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.add_init_script("window.LOUPE_MISSING = new Set()")
            pg.goto(BASE)
            pg.wait_for_selector("#status li", state="attached")

            def look(where):
                global bad
                pg.wait_for_timeout(250)
                cut = pg.evaluate(CUT)
                side = pg.evaluate("document.documentElement.scrollWidth > innerWidth || $('main').scrollWidth > $('main').clientWidth + 1")
                if cut or side:
                    bad += 1
                    print("FAIL", lang, w, where, "sideways" if side else "", cut)

            def rail(sel):
                if w < 860:
                    pg.click("#menuBtn")
                    pg.wait_for_timeout(300)
                pg.locator(sel).first.click()
            pg.evaluate("S.cur = null; show('home')")
            look("home")
            pg.screenshot(path=os.path.join(SHOTS, f"lang_{lang}_{w}.png"))
            pg.click("#sourcesBtn")
            look("sources")
            pg.keyboard.press("Escape")
            pg.click("#filtersBtn")
            look("filters")
            pg.keyboard.press("Escape")
            pg.click("#exBtn")
            look("examples")
            rail(".run-item")
            pg.wait_for_timeout(600)
            pg.click("#detailsBtn")
            look("run")
            pg.screenshot(path=os.path.join(SHOTS, f"lang_{lang}_{w}_run.png"))
            if pg.locator("[id^=exp][aria-controls]").count():
                pg.locator("[id^=exp][aria-controls]").click()
                look("export")
                pg.keyboard.press("Escape")
            if pg.locator("#grid .tile").count():
                pg.locator("#grid .tile").first.click()
                look("viewer")
                pg.keyboard.press("Escape")
                pg.locator("#grid .tile").first.click(modifiers=["Control"])
                look("selection")
                pg.keyboard.press("Escape")
            rail("#libBtn")
            look("library")
            rail("#settingsBtn")
            look("settings")
            pg.evaluate("""() => { S.st.clip = {status: 'loading', done: 3e8, total: 858699193}; show('home'); S.dl = {t: Date.now() - 60000, b: 0}; renderStatus(); toast('Removed 3 images. They will not be found again.');
                tr("Saved 3 of 50: the sources ran out of new images. Most were left out as 'Too small' (12). Loosen that filter or add sources to get more."); }""")
            look("first start")
            missing |= {m for m in pg.evaluate("[...window.LOUPE_MISSING]") if not OK.match(m) and m not in NAMES}
            if errs:
                bad += 1
                print("FAIL", lang, w, errs[:2])
            pg.context.close()
    b.close()
api("/api/settings", {"lang": "en"})
print(f"{bad} faults; {len(missing)} texts without a translation:", sorted(missing))
