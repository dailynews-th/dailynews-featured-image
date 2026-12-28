"""v2.0.2 round of 28 Dec 2026: memory, keys behind windows, phones held sideways, long texts, offline messages, English, contrast."""
import os, re
import pytest
from test_draft import app, url, DESK  # noqa: F401  (same helpers and local server)

HERE = os.path.dirname(os.path.abspath(__file__)); P0, P1, FACE = (os.path.join(HERE, "img", n) for n in ("p0.jpg", "p1.jpg", "face.jpg"))
HOOK = "\n  window.__t = { get reg() { return reg; }, get hist() { return hist; }, get hi() { return hi; }, get state() { return state; }, I18N };\n  const selLayer"


def open_page(browser, url, hook=False, touch=False, w=1366, h=768, budget=None):
    c = browser.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch, device_scale_factor=2 if touch else 1, service_workers="block")
    g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e)))
    if hook:
        def inject(r):
            s = r.fetch().text(); s = s.replace("\n  const selLayer", HOOK, 1)
            if budget: s = re.sub(r"KEEP_PX = TOUCH \? \w+ : \w+", f"KEEP_PX = {budget}", s)
            r.fulfill(status=200, content_type="text/html; charset=utf-8", body=s)
        g.route(re.compile(r"/(index\.html)?$"), inject)
    g.goto(url); g.wait_for_timeout(700)
    return g


def put(g, f):
    g.set_input_files("#file", f); g.wait_for_timeout(900)
    if g.is_visible("#addSheet"): g.click("#addSheet [data-v=normal]"); g.wait_for_timeout(600)


def photos(g): return g.locator(".layer").count()


def test_old_photos_are_let_go_but_recent_undo_still_works(browser, url):
    g = open_page(browser, url, hook=True, budget=3 * 1600 * 1000)
    size = None
    for i in range(8):
        put(g, [P0, P1][i % 2]); size = size or g.evaluate("__t.state.layers[0].src.width * __t.state.layers[0].src.height")
        g.evaluate("document.activeElement.blur()"); g.keyboard.press("Delete"); g.wait_for_timeout(600)
    kept = g.evaluate("(() => { let n = 0; __t.reg.forEach(L => { n += L.src.width * L.src.height; }); return n; })()")
    assert g.evaluate("__t.reg.size") < 8 and kept <= 3 * 1600 * 1000 + size
    assert g.evaluate("__t.hi") >= 3
    g.wait_for_timeout(3600)                                   # the released ones are emptied, the ones undo needs are not
    g.keyboard.press("Control+z"); g.wait_for_timeout(400)
    assert photos(g) == 1 and g.evaluate("__t.state.layers[0].src.width") > 100
    for _ in range(12): g.keyboard.press("Control+z"); g.wait_for_timeout(60)
    for _ in range(12): g.keyboard.press("Control+y"); g.wait_for_timeout(60)
    assert photos(g) == 0 and not g.errs


def test_a_photo_is_not_lost_when_another_platform_still_needs_it(browser, url):
    g = open_page(browser, url, hook=True)
    put(g, P0); g.click("[data-mode=website]"); g.wait_for_timeout(600)
    g.evaluate("document.activeElement.blur()"); g.keyboard.press("Delete"); g.wait_for_timeout(600); assert photos(g) == 0
    g.click("[data-mode=facebook]"); g.wait_for_timeout(600); g.click("[data-mode=website]"); g.wait_for_timeout(600)
    g.keyboard.press("Control+z"); g.wait_for_timeout(500); assert photos(g) == 1
    g.click("[data-mode=facebook]"); g.wait_for_timeout(600); assert photos(g) == 1 and not g.errs


@pytest.mark.parametrize("opener,sheet", [("#aiOpen", "#aiSheet"), ("#galBtn", "#galSheet")])
def test_keys_do_not_reach_the_cover_behind_a_window(browser, url, opener, sheet):
    g = open_page(browser, url, hook=True); put(g, P0)
    g.click(opener); g.wait_for_timeout(400); assert g.is_visible(sheet)
    before = g.evaluate("JSON.stringify(__t.state.layers.map(L => [L.id, L.dx, L.dy, L.opacity, L.zoom]))")
    g.evaluate("document.activeElement.blur()")
    for k in ("Delete", "Backspace", "ArrowRight", "5", "Control+j", "Control+z", "KeyG"): g.keyboard.press(k); g.wait_for_timeout(80)
    assert g.evaluate("JSON.stringify(__t.state.layers.map(L => [L.id, L.dx, L.dy, L.opacity, L.zoom]))") == before
    for _ in range(40):                                         # Tab stays inside
        g.keyboard.press("Tab"); assert g.evaluate("s => !!document.activeElement.closest(s)", sheet)
    g.keyboard.press("Escape"); g.wait_for_timeout(200)
    assert not g.is_visible(sheet) and g.evaluate("'#' + document.activeElement.id") == opener
    g.evaluate("document.activeElement.blur()"); g.keyboard.press("Delete"); g.wait_for_timeout(500); assert photos(g) == 0


def test_typing_inside_a_window_still_works(browser, url):
    g = open_page(browser, url); g.click("#aiOpen"); g.wait_for_timeout(300); g.click("#aiWant")
    g.keyboard.type("abc"); g.keyboard.press("Backspace"); g.keyboard.type("5")
    assert g.input_value("#aiWant") == "ab5"
    g.keyboard.press("Control+z"); assert g.input_value("#aiWant") != "ab5"


@pytest.mark.parametrize("w,h", [(844, 390), (932, 430), (667, 375), (740, 360), (568, 320)])
@pytest.mark.parametrize("mode", ["facebook", "website", "webplain", "cr"])
def test_phone_held_sideways_shows_the_whole_cover(browser, url, w, h, mode):
    g = open_page(browser, url, touch=True, w=w, h=h); g.click(f"[data-mode={mode}]"); g.wait_for_timeout(300); put(g, FACE)
    m = "(() => { const r = cv.getBoundingClientRect(), b = uiRail.getBoundingClientRect(), p = document.querySelector('.panel').getBoundingClientRect(); return { t: r.top, b: r.bottom, r: r.right, h: r.height, rail: b.top, panel: p.left, over: document.documentElement.scrollWidth - innerWidth }; })()"
    a = g.evaluate(m); assert a["over"] <= 0 and a["t"] >= 0 and a["b"] <= a["rail"] + 1 and a["r"] <= a["panel"] and a["h"] >= 90, a
    g.evaluate("scrollTo(0, 500)"); g.wait_for_timeout(200); a = g.evaluate(m); assert a["t"] >= 0 and a["b"] <= a["rail"] + 1, a
    assert not g.errs


@pytest.mark.parametrize("w,h", [(844, 390), (667, 375)])
def test_sideways_popups_stay_on_screen(browser, url, w, h):
    g = open_page(browser, url, touch=True, w=w, h=h); put(g, FACE)
    for b, p in (("#histBtn", "#histPop"), ("#prefsBtn", "#prefs")):
        g.click(b); g.wait_for_timeout(250); r = g.evaluate("p => { const r = document.querySelector(p).getBoundingClientRect(); return [r.left, r.right, r.width]; }", p)
        assert r[2] > 200 and r[0] >= 0 and r[1] <= w + 1, (p, r); g.keyboard.press("Escape"); g.wait_for_timeout(150)


def test_320_px_bar_does_not_overlap(browser, url):
    g = open_page(browser, url, touch=True, w=320, h=568); put(g, FACE)
    assert g.evaluate("""(() => { const R = e => e.getBoundingClientRect(), bar = R(posBar), els = ['zoom', 'zoomOut', 'fitH', 'fitW', 'fitCover', 'rot', 'rotOut', 'rotReset', 'cbMore'].map(i => document.getElementById(i));
      return els.every(e => R(e).right <= bar.right + 1) && R(rot).right <= R(rotOut).left + 1 && R(zoom).right <= R(zoomOut).left + 1; })()""")


def test_a_text_too_small_to_read_is_flagged(browser, url):
    g = open_page(browser, url); g.click("[data-mode=website]"); g.wait_for_timeout(300)
    g.evaluate("t => { t2.value = t; t2.dispatchEvent(new Event('input', { bubbles: true })); }", "ข่าวสั้น"); g.wait_for_timeout(300)
    assert g.evaluate("document.querySelector('.tline[data-id=t2] .too-long').hidden")
    g.evaluate("t => { t2.value = t; t2.dispatchEvent(new Event('input', { bubbles: true })); }", "พาดหัวข่าวยาวมาก " * 9); g.wait_for_timeout(300)
    p = g.evaluate("(() => { const p = document.querySelector('.tline[data-id=t2] .too-long'); return [p.hidden, p.textContent]; })()")
    assert p[0] is False and "ยาวเกินไป" in p[1]


def test_no_internet_says_what_to_do(browser, url):
    g = open_page(browser, url); put(g, FACE); g.context.set_offline(True)
    g.click("#bgBtn"); g.wait_for_timeout(900); assert "ยังไม่ได้ต่ออินเทอร์เน็ต" in g.inner_text("#toasts")
    g.evaluate("document.querySelectorAll('.toast').forEach(t => t.remove())"); g.click("#pickBtn"); g.wait_for_timeout(900)
    assert "ยังไม่ได้ต่ออินเทอร์เน็ต" in g.inner_text("#toasts")


def test_new_words_have_english(browser, url):
    g = open_page(browser, url, hook=True); g.evaluate("document.querySelector('button[data-lang=en]').click()")
    for t in ("สไตล์", "ล็อค", "ปลดล็อคตำแหน่ง", "กำลังโหลดโมเดล", "ลบพื้นหลังไม่สำเร็จ", "ยังไม่ได้ต่ออินเทอร์เน็ต ครั้งแรกต้องโหลดโมเดลก่อน ต่อเน็ตแล้วลองใหม่", "ตอนนี้มีคนใช้สร้างภาพ AI ครบจำนวนต่อชั่วโมงแล้ว ลองใหม่ภายหลัง",
              "ข้อความยาวเกินไป ตัวหนังสือเหลือแค่ 17% ดูบนมือถืออาจอ่านไม่ออก ลองตัดให้สั้นลง", "ลบข้อความทั้ง 3 บรรทัดแล้ว กดย้อนกลับเพื่อเอาคืนได้"):
        assert not re.search("[ก-๙]", g.evaluate("t => __t.I18N.tr(t)", t)), t


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_small_words_are_dark_enough(browser, url, theme):
    g = open_page(browser, url); g.evaluate("t => document.documentElement.dataset.theme = t", theme)
    r = g.evaluate("""() => { const v = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim(), L = h => { const c = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(x => x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]; },
      C = (a, b) => { const [x, y] = [L(v(a)), L(v(b))].sort((p, q) => q - p); return (x + .05) / (y + .05); }; return [C('--accent-tx', '--surface'), C('--accent-tx', '--accent-soft'), C('--muted', '--bg'), C('--muted', '--sunken')]; }""")
    assert min(r) >= 4.5, r


def test_every_model_file_is_in_the_repo():
    root = os.path.dirname(HERE); import json
    page = open(os.path.join(root, "index.html"), encoding="utf-8").read(); names = set(re.findall(r'"(model/[\w.-]+)"', page)) | {"model/" + n for n in json.load(open(os.path.join(root, "model", "sam.json")))["parts"]}
    assert len(names) >= 10 and all(os.path.getsize(os.path.join(root, n)) > 1000 for n in names), names
