"""Unfinished work is kept in the browser; careful erasing beside people; honest AI status; the soft-photo hint."""
import json, os
import pytest
from PIL import Image
from test_ui import url, box, PHONE, DESK   # noqa: F401
from test_ai_edit import cover, diff
from test_rub import app, paper, paint
from test_ui import tab  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__)); P0, P1, FACE = (os.path.join(HERE, "img", n) for n in ("p0.jpg", "p1.jpg", "face.jpg"))
KEYS = """async () => { const db = await new Promise((r, j) => { const q = indexedDB.open('dn-cover-draft', 1); q.onsuccess = () => r(q.result); q.onerror = () => j(q.error); });
  if (!db.objectStoreNames.length) return []; const k = await new Promise(r => { const q = db.transaction('x').objectStore('x').getAllKeys(); q.onsuccess = () => r(q.result); }); db.close(); return k; }"""


def put(g, path):
    g.set_input_files("#file", path); g.wait_for_timeout(500)
    if g.is_visible("#addSheet"): g.click("#addSheet .add-opt[data-v=normal]"); g.wait_for_timeout(500)


def title(g, v): g.evaluate("v => { t2.value = v; t2.dispatchEvent(new Event('input', { bubbles: true })); }", v)


def again(g):
    kinds = []; g.on("dialog", lambda d: (kinds.append(d.type), d.accept())); g.reload(); g.wait_for_timeout(1300); return kinds


@pytest.mark.parametrize("size,touch", [(DESK, False), (PHONE, True)])
def test_work_comes_back_the_same(browser, url, size, touch):
    g = app(browser, url, size, touch); g.click("[data-mode=website]"); put(g, P0); put(g, P1); title(g, "ข่าวที่ทำค้างไว้"); g.evaluate("zoom.value = 60; zoom.dispatchEvent(new Event('input', { bubbles: true }))"); g.wait_for_timeout(600)
    web = cover(g); tab(g, "facebook"); title(g, "อีกพาดหัว"); g.wait_for_timeout(1900); fb = cover(g)
    assert again(g) == ["beforeunload"] and g.is_visible("#draftSheet") and "2 รูป" in g.inner_text("#drWhat") and g.locator(".layer").count() == 0
    g.click("#drYes"); g.wait_for_selector("#draftSheet", state="hidden"); g.wait_for_timeout(900)
    assert g.locator(".layer").count() == 2 and g.input_value("#t2") == "อีกพาดหัว" and diff(cover(g), fb) < 0.3
    g.click("[data-mode=website]"); g.wait_for_timeout(500); assert g.input_value("#t2") == "ข่าวที่ทำค้างไว้" and diff(cover(g), web) < 0.3
    g.wait_for_timeout(1300); assert len([k for k in g.evaluate(KEYS) if k.startswith("doc/")]) == 1 and not g.errs      # one copy only, the old one is gone
    put(g, FACE); assert g.locator(".layer").count() == 3; g.evaluate("undoBtn.click()"); g.wait_for_timeout(400); assert g.locator(".layer").count() == 2 and not g.errs; g.context.close()


def test_say_no_and_it_is_deleted(browser, url):
    g = app(browser, url, DESK, False); put(g, P0); g.wait_for_timeout(1500); again(g); g.click("#drNo"); g.wait_for_timeout(500)
    assert g.is_hidden("#draftSheet") and g.evaluate(KEYS) == [] and g.locator(".layer").count() == 0; g.reload(); g.wait_for_timeout(1000); assert g.is_hidden("#draftSheet"); g.context.close()


def test_start_over_and_empty_leave_nothing(browser, url):
    g = app(browser, url, DESK, False); assert again(g) == [] and g.is_hidden("#draftSheet")
    put(g, P0); g.wait_for_timeout(1500); assert g.evaluate(KEYS); g.click("#resetApp"); g.click("#cfmYes"); g.wait_for_timeout(1800)
    assert g.is_hidden("#draftSheet") and g.evaluate(KEYS) == [] and g.locator(".layer").count() == 0; g.context.close()


def test_downloaded_work_closes_quietly(browser, url):
    g = app(browser, url, DESK, False); g.click("[data-mode=webplain]"); put(g, P0); g.wait_for_timeout(500)
    with g.expect_download(timeout=20000): g.keyboard.press("Control+s")
    g.wait_for_timeout(900); assert again(g) == []                                                       # saved: no warning
    n = g.context.new_page(); n.goto(url); n.wait_for_timeout(1000); assert n.is_hidden("#draftSheet"); g.context.close()


def test_other_open_tab_is_left_alone(browser, url):
    g = app(browser, url, DESK, False); put(g, P0); g.wait_for_timeout(1500); n = g.context.new_page(); n.goto(url); n.wait_for_timeout(1200)
    assert n.is_hidden("#draftSheet"); g.close(); n.reload(); n.wait_for_timeout(1300); assert n.is_visible("#draftSheet"); n.context.close()      # offered once its tab is closed


def test_storage_off_still_works(browser, url):
    c = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block"); g = c.new_page(); errs = []; g.on("pageerror", lambda e: errs.append(str(e)))
    g.add_init_script("Object.defineProperty(window, 'indexedDB', { get() { throw new Error('off'); } })"); g.goto(url); g.wait_for_timeout(700); put(g, P0); g.wait_for_timeout(1500)
    assert g.locator(".layer").count() == 1 and not errs and "เก็บงานที่ค้างไว้ไม่ได้" in g.evaluate("document.body.innerText"); c.close()


def test_cut_out_comes_back(browser, url):
    """the cut-out network is not part of this folder, so a cut mask (left half kept) is written into the saved work by hand"""
    g = app(browser, url, DESK, False); g.click("[data-mode=webplain]"); put(g, P0); g.wait_for_timeout(1600); a = cover(g)
    g.evaluate("""async () => { const db = await new Promise(r => { const q = indexedDB.open('dn-cover-draft', 1); q.onsuccess = () => r(q.result); }), ask = f => new Promise(r => { const t = db.transaction('x', 'readwrite'), q = f(t.objectStore('x')); t.oncomplete = () => r(q.result); });
      const key = (await ask(s => s.getAllKeys())).find(k => k.startsWith('doc/')), doc = await ask(s => s.get(key)), c = document.createElement('canvas'); c.width = 640; c.height = 360; c.getContext('2d').fillRect(0, 0, 320, 360);
      const m = await new Promise(r => c.toBlob(r)), L = doc.layers[0]; L.cut = { on: true, v: 4 }; L.mask = L.id + '.4'; await ask(s => s.put(m, key.replace('doc', 'pix') + '/' + L.mask)); await ask(s => s.put(doc, key)); db.close(); }""")
    n = g.context.new_page(); n.on("pageerror", lambda e: g.errs.append(str(e))); g.on("dialog", lambda d: d.accept()); g.goto("about:blank"); n.goto(url); n.wait_for_timeout(1200); n.click("#drYes"); n.wait_for_timeout(2000); z = cover(n)
    w, h = z.size; half = (0, h // 4, w // 2 - 20, h // 2); assert diff(z.crop(half), a.crop(half)) < 0.5 and diff(z.crop((w // 2 + 20, h // 4, w, h // 2)), a.crop((w // 2 + 20, h // 4, w, h // 2))) > 8
    assert any(k.endswith(".4") for k in n.evaluate(KEYS)) and not g.errs; g.context.close()      # and it is saved again under the new tab


def test_beside_a_person_compare_first(browser, url, tmp_path):
    g = app(browser, url, DESK, False); put(g, FACE); g.click("#aiRub"); g.wait_for_timeout(300); paint(g, 0.3, 0.42, 0.72, 14); g.click("#aiGo"); g.wait_for_selector("#aiOk:not([hidden])", timeout=90000)
    assert "ตัวคน" in g.inner_text("#aiSt") and g.is_disabled("#aiYes")
    x, y, r, b = box(g, "#aiHold"); g.mouse.move((x + r) / 2, (y + b) / 2); g.mouse.down(); g.wait_for_timeout(450); g.mouse.up(); assert g.is_enabled("#aiYes"); g.click("#aiYes"); assert not g.errs; g.context.close()
    g = app(browser, url, DESK, False); put(g, paper(tmp_path / "a.jpg")); g.click("#aiRub"); g.wait_for_timeout(300); paint(g, 0.37, 0.64, 365 / 720, 40); g.click("#aiGo"); g.wait_for_selector("#aiOk:not([hidden])", timeout=90000); assert g.is_enabled("#aiYes"); g.context.close()


@pytest.mark.parametrize("answer,off", [({"object": False}, True), ({"object": True}, False), ({"object": None}, False)])
def test_ai_says_what_it_can_do(browser, url, answer, off):
    g = app(browser, url, DESK, False); g.route("**/news-cover/ai-status", lambda r: r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(answer)))
    put(g, P0); g.click("#aiEdit"); g.wait_for_timeout(500); assert g.is_visible("#aiCan") is off and g.locator("#aiChips [data-t=ลบ]").is_disabled() is off
    if off: g.click("#aiCanRub"); assert g.is_visible("#rubT") and g.is_hidden("#aiCan")
    g.click("#aiMode [data-v=make]"); assert g.is_hidden("#aiCan") and not g.errs; g.context.close()


def test_soft_photo_hint(browser, url, tmp_path):
    g = app(browser, url, DESK, False); Image.open(P0).resize((480, 270)).save(tmp_path / "s.jpg"); g.click("[data-mode=webplain]"); put(g, str(tmp_path / "s.jpg")); g.wait_for_timeout(400)
    assert g.is_visible("#softTip") and "2.7 เท่า" in g.inner_text("#softTx"); w = box(g, "#stage"); g.click("#softNo"); assert g.is_hidden("#softTip") and box(g, "#stage") == w
    g.click("#undoBtn"); put(g, P0); g.wait_for_timeout(500); assert g.is_hidden("#softTip") and not g.errs; g.context.close()


def test_close_button_in_english(browser, url):
    g = app(browser, url, DESK, False); g.evaluate("() => { const k = 'dn-cover-prefs', p = JSON.parse(localStorage.getItem(k) || '{}'); p.lang = 'en'; localStorage.setItem(k, JSON.stringify(p)); }"); g.reload(); g.wait_for_timeout(800); g.click("#aiOpen")
    assert g.inner_text("#aiSheet [data-close]") == "Close" and g.inner_text("#aiTitle") == "Photo tools"; g.context.close()


def test_changelog_starts_with_this_version(browser, url):
    import re
    s = open(os.path.join(os.path.dirname(HERE), "index.html"), encoding="utf-8").read(); months = "ม.ค. ก.พ. มี.ค. เม.ย. พ.ค. มิ.ย. ก.ค. ส.ค. ก.ย. ต.ค. พ.ย. ธ.ค.".split()
    log = re.findall(r'\{ v: "([\d.]+)", date: "(\d+) (\S+) (\d+)"', s); day = [(int(y), months.index(m), int(d)) for _, d, m, y in log]
    assert log[0][0] == re.search(r'const VERSION = "([\d.]+)"', s)[1] and day == sorted(day, reverse=True)      # newest first, dates never run backwards
