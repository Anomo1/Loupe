"""Headless browser walk through every flow, as a first-time user, at full width and at 375 px.

Start a server first (scratch data!):
  LOUPE_DATA=%TEMP%/loupe_ui/data LOUPE_TOKEN=testtoken venv/Scripts/python -m loupe.app --serve 8766
Then: venv/Scripts/python tests/ui_check.py [base_url] [shots_dir]
Prints only failures and a total. Never opens a visible window, never moves the mouse.
Skips on purpose: Open folder / Show in folder (would open Explorer on the screen), Copy image (would replace the clipboard).
"""
import os
import sys
import time

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8766/?t=testtoken"
SHOTS = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.environ.get("TEMP", "."), "loupe_ui", "shots")
os.makedirs(SHOTS, exist_ok=True)
fails, checks = [], 0
made_zips = []


def check(ok, what):
    global checks
    checks += 1
    if not ok:
        fails.append(what)
        print("FAIL:", what, flush=True)


def no_overflow(page, where):
    sw, cw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    check(sw <= cw, f"{where}: page wider than window ({sw} > {cw})")
    cut = page.evaluate("""[...document.querySelectorAll('button, .label, .chip, .seg-b')]
      .filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'hidden')
      .map(e => e.textContent.trim().slice(0, 30))""")
    check(not cut, f"{where}: text cut off in {cut[:5]}")


def small_targets(page, where, minimum):
    bad = page.evaluate(f"""[...document.querySelectorAll('button, input, select, a[href]')]
      .filter(e => e.offsetParent && getComputedStyle(e).visibility !== 'hidden')
      .map(e => [e.getAttribute('aria-label') || e.textContent.trim().slice(0, 24) || e.id || e.type, e.getBoundingClientRect()])
      .filter(([n, r]) => r.width > 0 && (r.height < {minimum} || r.width < {minimum}) && !n.includes('checkbox'))
      .map(([n, r]) => n + ' ' + Math.round(r.width) + 'x' + Math.round(r.height))""")
    return bad


def walk(p, width, height, tag):
    b = p.chromium.launch(headless=True, channel="msedge")
    ctx = b.new_context(viewport={"width": width, "height": height}, accept_downloads=False, bypass_csp=True)  # the app CSP forbids eval, which wait_for_function needs
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE)
    page.wait_for_selector("#findLabel")
    page.screenshot(path=f"{SHOTS}/{tag}_1_home.png")
    no_overflow(page, f"{tag} home")
    check(page.locator("#homeH").is_visible(), f"{tag}: first-run text visible")

    # empty submit -> adjacent error, no run
    page.fill("#q", "")
    page.click("#findBtn")
    check(page.locator("#qErr").is_visible(), f"{tag}: empty search shows an error")
    # bad count
    page.fill("#q", "misty pine forest")
    page.fill("#count", "0")
    page.click("#findBtn")
    check("whole number" in page.inner_text("#qErr"), f"{tag}: count 0 is refused with a reason")
    page.click("[data-count='25']")
    check(page.inner_text("#findLabel") == "Find 25 images", f"{tag}: count chip updates the button")

    # sources and filters popovers
    page.click("#sourcesBtn")
    check(page.locator("#sourcesPop").is_visible(), f"{tag}: sources popover opens")
    page.screenshot(path=f"{SHOTS}/{tag}_2_sources.png")
    no_overflow(page, f"{tag} sources")
    page.fill("input[aria-label='Website to search']", "artstation.com")
    page.keyboard.press("Enter")
    check("artstation.com" in page.inner_text("#sourcesPop"), f"{tag}: add a site")
    page.click("#sourcesPop .tag .icon-btn")
    check("artstation.com" not in page.inner_text("#sourcesPop .tags"), f"{tag}: remove a site")
    page.keyboard.press("Escape")
    check(not page.locator("#sourcesPop").is_visible(), f"{tag}: Esc closes popover")
    page.click("#filtersBtn")
    page.screenshot(path=f"{SHOTS}/{tag}_3_filters.png")
    no_overflow(page, f"{tag} filters")
    page.click("#filtersPop .chip:has-text('1000+')")
    check(page.input_value("#filtersPop input[type=number] >> nth=0") == "1000", f"{tag}: size preset")
    page.click("#filtersPop .chip:has-text('500+')")
    page.keyboard.press("Escape")

    # examples
    page.click("#exBtn")
    page.wait_for_selector("#pgrid .ptile img", timeout=40000)
    page.wait_for_timeout(2500)
    page.screenshot(path=f"{SHOTS}/{tag}_4_examples.png")
    no_overflow(page, f"{tag} examples")
    n_prev = page.locator("#pgrid .ptile").count()
    check(n_prev >= 10, f"{tag}: examples preview shows tiles ({n_prev})")
    page.locator("#pgrid .ptile .like").first.click()
    page.wait_for_selector("#chosen .ref", timeout=120000)
    check(page.locator("#chosen .ref.pos").count() == 1, f"{tag}: like adds a positive example")
    page.locator("#pgrid .ptile .nope").nth(3).click()
    page.wait_for_selector("#chosen .ref.neg", timeout=30000)
    check(page.locator("#chosen .ref").count() == 2, f"{tag}: not-this adds a negative example")
    page.locator("#chosen .ref.neg .icon-btn").click()
    check(page.locator("#chosen .ref").count() == 1, f"{tag}: remove an example")

    # start a run
    page.fill("#count", "16")
    page.click("#findBtn")
    page.wait_for_selector("#runView:not([hidden])")
    t0 = time.time()
    page.wait_for_function("+document.getElementById('grid').dataset.count >= 16 && !document.querySelector('[data-i=pause]')", timeout=240000)
    page.wait_for_timeout(800)
    page.screenshot(path=f"{SHOTS}/{tag}_5_run.png")
    no_overflow(page, f"{tag} run")
    n = int(page.get_attribute("#grid", "data-count"))
    check(n == 16, f"{tag}: run saved exactly 16 ({n}) in {time.time() - t0:.0f}s")
    check("16 of 16" in page.inner_text("#runNums"), f"{tag}: counts say 16 of 16 ({page.inner_text('#runNums')})")
    check(page.locator("#runs .run-item").count() >= 1, f"{tag}: run listed in rail")
    page.click("#detailsBtn")
    check(page.locator("#ledger tr").count() >= 2, f"{tag}: ledger has rows")
    check(page.locator("#srcs li").count() >= 5, f"{tag}: sources listed")
    page.screenshot(path=f"{SHOTS}/{tag}_6_details.png")
    page.click("#detailsBtn")

    # viewer
    page.locator("#grid .tile").first.click()
    check(page.locator("#viewer").is_visible(), f"{tag}: viewer opens")
    page.wait_for_function("document.getElementById('vImg').complete && document.getElementById('vImg').naturalWidth > 0", timeout=15000)
    page.wait_for_timeout(500)
    st = page.evaluate("(() => { const r = document.getElementById('vImg').getBoundingClientRect(), s = document.getElementById('vStage').getBoundingClientRect(); return [r.left >= s.left - 1, r.right <= s.right + 1, r.top >= s.top - 1, r.bottom <= s.bottom + 1]; })()")
    check(all(st), f"{tag}: viewer image fits its stage {st}")
    check(" KB)" in page.inner_text("#vInfo") or " MB)" in page.inner_text("#vInfo"), f"{tag}: viewer shows the file size")
    page.screenshot(path=f"{SHOTS}/{tag}_7_viewer.png")
    first = page.inner_text("#vPos")
    page.keyboard.press("ArrowRight")
    check(page.inner_text("#vPos") != first, f"{tag}: arrow goes to next")
    box = page.locator("#vStage").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)  # headless page mouse, not the real one
    page.mouse.wheel(0, -300)
    page.wait_for_timeout(100)
    check(page.inner_text("#vZoom").endswith("%"), f"{tag}: wheel zooms")
    before = int(page.get_attribute("#grid", "data-count"))
    page.keyboard.press("Delete")
    page.wait_for_timeout(600)
    check(int(page.get_attribute("#grid", "data-count")) == before - 1, f"{tag}: Delete removes the image")
    page.keyboard.press("Escape")
    check(not page.locator("#viewer").is_visible(), f"{tag}: Esc closes viewer")
    page.locator(".toast button:has-text('Undo')").dispatch_event("click")  # the note is gone after 9 seconds, also on a slow PC
    page.wait_for_function(f"+document.getElementById('grid').dataset.count == {before}", timeout=10000)
    check(True, "undo")

    # selection and zip
    page.locator("#grid .tile").nth(0).click(modifiers=["Control"])
    page.locator("#grid .tile").nth(3).click(modifiers=["Shift"])
    check("4 selected" in page.inner_text("#selCount"), f"{tag}: ctrl then shift selects a range ({page.inner_text('#selCount')})")
    page.click("#selZip")
    page.wait_for_selector(".toast:has-text('Zipped 4')", timeout=30000)
    check(True, "zip")
    page.click("#selClear")
    check(not page.locator("#selbar").is_visible(), f"{tag}: clear selection")

    # get more
    page.fill(".more-in", "4")
    page.click("button:has-text('Get more')")
    page.wait_for_function("+document.getElementById('grid').dataset.count >= 20 && !document.querySelector('[data-i=pause]')", timeout=240000)
    check(int(page.get_attribute("#grid", "data-count")) == 20, f"{tag}: get 4 more makes 20")

    # search again fills the composer
    page.click("button:has-text('Search again')")
    check(page.input_value("#q") == "misty pine forest", f"{tag}: search again refills the words")

    # settings (in the menu on narrow windows)
    if width < 860:
        page.click("#menuBtn")
        page.wait_for_timeout(300)
    page.click("#settingsBtn")
    page.wait_for_selector("#setForm fieldset")
    page.screenshot(path=f"{SHOTS}/{tag}_8_settings.png", full_page=True)
    no_overflow(page, f"{tag} settings")
    page.fill("#s_tpl", "no number")
    page.click("button:has-text('Save settings')")
    page.wait_for_timeout(400)
    check("{n}" in page.inner_text("#setMsg"), f"{tag}: bad template refused ({page.inner_text('#setMsg')})")
    page.fill("#s_tpl", "{query} {n}")
    page.click("button:has-text('Save settings')")
    page.wait_for_timeout(400)
    check(page.inner_text("#setMsg") == "Saved.", f"{tag}: settings saved")
    page.click("#setClose")

    if width < 860:
        page.click("#menuBtn")
        page.wait_for_timeout(300)
        check(page.locator("#rail").bounding_box()["x"] >= 0, f"{tag}: menu opens the rail")
        page.screenshot(path=f"{SHOTS}/{tag}_9_rail.png")
        page.keyboard.press("Escape")

    small = small_targets(page, tag, 44 if width < 700 else 24)
    check(not small, f"{tag}: targets smaller than {44 if width < 700 else 24}px: {small[:8]}")
    check(not errors, f"{tag}: console errors/warnings: {errors[:5]}")
    # forget run
    page.click("button:has-text('Forget')") if page.locator("button:has-text('Forget')").count() else None
    b.close()


with sync_playwright() as p:
    walk(p, 1440, 900, "wide")
    walk(p, 375, 812, "w375")
dl = os.path.join(os.path.expanduser("~"), "Downloads")
for f in os.listdir(dl):  # remove only the zips this test made
    if f.startswith("misty pine forest selection (Loupe)") and f.endswith(".zip"):
        os.remove(os.path.join(dl, f))
print(f"{checks - len(fails)} of {checks} checks passed")
