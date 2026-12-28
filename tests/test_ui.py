"""Ease-of-use checks on real screen sizes: pinned picture, sample-text question, notice position, touch sizes."""
import functools, http.server, os, socketserver, threading
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, "tests", "img", "p0.jpg")
PHONE, SMALL, TABLET, DESK = (390, 844), (390, 664), (820, 1180), (1440, 900)
CATS = ["photo", "fx", "bg", "text", "logo", "out"]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


def tab(g, m):
    """press a template tab; Facebook also opens its design popup: close it, the design stays"""
    g.click(f"[data-mode={m}]")
    if m == "facebook": g.wait_for_selector("#fbSheet:not([hidden])"); g.keyboard.press("Escape")


@pytest.fixture(scope="module")
def url():
    s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}/index.html"
    s.shutdown()


def app(browser, url, size, touch=True):
    c = browser.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=touch, is_mobile=touch, service_workers="block", accept_downloads=True)
    g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e)))
    g.goto(url); g.wait_for_timeout(700); g.set_input_files("#file", IMG); g.wait_for_timeout(500)
    return g


def box(g, sel):
    return g.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }", sel)


@pytest.mark.parametrize("size", [PHONE, SMALL, TABLET])
def test_whole_picture_stays_visible(browser, url, size):
    g = app(browser, url, size)
    for cat in CATS:
        g.click(f".ui-rail [data-cat={cat}]"); g.wait_for_timeout(700)
        for extra in (0, 5000):                       # right after the tap, and scrolled to the end of the menu
            g.evaluate("y => scrollBy(0, y)", extra); g.wait_for_timeout(150)
            t, b = box(g, "#cv")[1::2]
            assert t >= 0 and b <= size[1] - 60, (cat, extra, t, b)
        if cat == "photo" and size != SMALL:
            assert 0 <= box(g, "#zoom")[1] < 60       # zoom bar stays too
    assert g.evaluate("document.documentElement.scrollWidth <= innerWidth") and not g.errs
    g.context.close()


def test_enlarge_button_and_memory(browser, url):
    g = app(browser, url, PHONE); w = lambda: (lambda r: r[2] - r[0])(box(g, "#cv"))
    small = w(); g.click("#pinBtn"); g.wait_for_timeout(600)
    assert w() > small + 60
    b, wrap = box(g, "#pinBtn"), box(g, ".stage-wrap")
    assert wrap[1] < b[1] and b[3] <= wrap[3] + 1     # still inside the picture area
    g.reload(); g.wait_for_timeout(700); assert w() > small + 60
    g.click("#pinBtn"); g.wait_for_timeout(300); assert abs(w() - small) < 2
    g.context.close()


def test_full_tool_bar_is_not_pinned_on_phones(browser, url):
    g = app(browser, url, PHONE); g.click("#cbMore"); g.wait_for_timeout(300)
    assert not g.evaluate("document.documentElement.classList.contains('pin-bar')")
    g.context.close()


@pytest.mark.parametrize("size,touch", [(PHONE, True), (DESK, False)])
def test_sample_text_asks_first(browser, url, size, touch):
    g = app(browser, url, size, touch); got = []; g.on("download", lambda d: got.append(1))
    g.click(".ui-rail [data-cat=out]"); g.wait_for_timeout(500)
    g.click("#dl"); g.wait_for_timeout(500)
    assert g.is_visible("#cfmSheet") and not got
    g.click("#cfmNo"); g.wait_for_timeout(600)
    assert not got and g.evaluate("document.activeElement.id") == "t2"
    g.click(".ui-rail [data-cat=out]"); g.wait_for_timeout(500)
    g.click("#dl"); g.click("#cfmYes"); g.wait_for_timeout(1500); assert len(got) == 1      # can still go on
    for i in ("t1", "t2", "t3"):
        g.evaluate("([i]) => { const e = document.getElementById(i); e.value = 'ข่าวจริง'; e.dispatchEvent(new Event('input', { bubbles: true })); }", [i])
    g.click("#dl"); g.wait_for_timeout(1500)
    assert not g.is_visible("#cfmSheet") and len(got) == 2                                  # real text: no question
    t, d = box(g, ".toast"), box(g, "#dl")
    assert t[3] < d[1] or t[2] < d[0], "notice covers the download button"
    # other questions keep their own words and red button
    g.evaluate("scrollTo(0, 0)"); g.click("#resetApp")
    assert g.inner_text("#cfmNo") == "ยกเลิก" and "danger" in g.get_attribute("#cfmYes", "class")
    assert not g.errs; g.context.close()


def test_touch_controls_and_wording(browser, url):
    g = app(browser, url, PHONE)
    for s in ("#fitH", "#fitW", "#fitCover", "#rotReset", "#cbMore", "#undoBtn"):
        r = box(g, s); assert r[3] - r[1] >= 39.5, s
    assert "ล้อเมาส์" not in g.inner_text("#hint")
    assert g.locator(".upload .kb").first.is_hidden() and g.locator("#dl .kb").is_hidden()
    g.context.close()
    g = app(browser, url, DESK, False)
    r = box(g, "#fitH"); assert 27 <= r[3] - r[1] <= 29 and "ล้อเมาส์" in g.inner_text("#hint") and g.locator("#dl .kb").is_visible()
    g.context.close()


@pytest.mark.parametrize("width", [320, 390, 495, 820, 1440])
def test_title_row_buttons(browser, url, width):
    g = app(browser, url, (width, 844), width < 900)
    i, s = box(g, "#specBtn"), box(g, "#prefsBtn")
    r = box(g, "#resetApp"); assert 0 < i[0] - r[2] < 12 and box(g, ".brand h1")[2] < r[0]      # start over, info, settings
    assert 0 < s[0] - i[2] < 12 and abs((i[1] + i[3]) - (s[1] + s[3])) < 4      # right next to it, same row
    assert box(g, ".brand h1")[2] < i[0]
    g.click("#specBtn"); g.wait_for_timeout(300); t = box(g, "#specTip")
    assert t[0] >= 0 and t[2] <= width and "px" in g.inner_text("#specList")
    assert not g.errs; g.context.close()


@pytest.mark.parametrize("width", [320, 390, 495, 1440])
def test_template_menu_full_size_and_scrolls(browser, url, width):
    g = app(browser, url, (width, 844), width < 900)
    full = g.evaluate("[...document.querySelectorAll('#modeTabs button')].map(b => [b.innerText.trim(), parseFloat(getComputedStyle(b).fontSize)])")
    assert [t.split("\n")[0] for t, _ in full] == ["Website", "ภาพข่าว", "Facebook", "Crop & Resize"] and all(s >= 14.5 for _, s in full)
    more = g.evaluate("document.getElementById('modeTabs').scrollWidth > document.getElementById('modeTabs').clientWidth + 2")
    assert more == (width < 600)
    g.evaluate("setTimeout(() => document.querySelector('[data-mode=website]').click())"); g.wait_for_timeout(800)
    assert g.is_visible("#tabsR") == more and g.is_hidden("#tabsL")
    if more:
        for _ in range(4):
            if g.is_visible("#tabsR"): g.click("#tabsR"); g.wait_for_timeout(600)
        assert g.is_hidden("#tabsR") and g.is_visible("#tabsL")              # the end: only "back" is left
    g.click("[data-mode=cr]"); g.wait_for_timeout(700)
    s, q = box(g, "[data-mode=cr]"), box(g, "#modeTabs"); assert s[0] >= q[0] - 1 and s[2] <= q[2] + 1
    assert g.evaluate("document.documentElement.scrollWidth <= innerWidth") and not g.errs; g.context.close()
