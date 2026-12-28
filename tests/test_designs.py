"""v2.1: three Facebook designs, chosen in a popup with previews."""
import base64, io, json, os, re
import pytest
from PIL import Image
from test_draft import url, again  # noqa: F401
from test_fix import open_page, put, photos, HOOK

HERE = os.path.dirname(os.path.abspath(__file__)); P0, FACE = (os.path.join(HERE, "img", n) for n in ("p0.jpg", "face.jpg"))
PINK = lambda r, g, b: r > 190 and g < 70 and b > 90


def pic(g): g.wait_for_timeout(120); return Image.open(io.BytesIO(base64.b64decode(g.evaluate("cv.toDataURL('image/png')").split(",")[1]))).convert("RGB")
def tag(g): return g.inner_text("#fbTag")
def texts(g, *t):
    g.evaluate("t => ['t1', 't2', 't3'].forEach((k, i) => { const e = document.getElementById(k); e.value = t[i]; e.dispatchEvent(new Event('input', { bubbles: true })); })", list(t)); g.wait_for_timeout(200)
def pick(g, v):
    g.click("[data-mode=facebook]"); g.wait_for_selector("#fbSheet:not([hidden])"); g.click(f'.fb-opt[data-v="{v}"]'); g.wait_for_timeout(250); assert not g.is_visible("#fbSheet")
def flat(tmp_path, rgb):
    f = str(tmp_path / ("%d-%d-%d.png" % rgb)); Image.new("RGB", (1440, 1800), rgb).save(f); return f
def ink(im, box, f): return sum(f(*c) for c in im.crop(box).get_flattened_data()) if hasattr(im, "get_flattened_data") else sum(f(*c) for c in im.crop(box).getdata())
def hits(g): return {h["id"]: h for h in g.evaluate("__t.hits")}


@pytest.fixture
def page(browser, url, monkeypatch):
    made = []
    def make(**k):
        import test_fix; monkeypatch.setattr(test_fix, "HOOK", HOOK.replace("get hi()", "get hits() { return textHits; }, get T() { return T; }, get hi()"))
        g = open_page(browser, url, hook=True, **k); made.append(g); return g
    yield make
    for g in made: assert not g.errs, g.errs; g.context.close()


@pytest.mark.parametrize("w,h,touch", [(1366, 768, False), (390, 844, True), (844, 390, True), (320, 568, True)])
def test_the_tab_opens_a_popup_with_three_different_previews(page, w, h, touch):
    g = page(w=w, h=h, touch=touch); g.click("[data-mode=website]"); g.click("[data-mode=facebook]"); g.wait_for_timeout(700)
    assert g.is_visible("#fbSheet") and g.evaluate("document.querySelector('[data-mode=facebook]').ariaSelected") == "true"
    shots = g.evaluate("[...document.querySelectorAll('.fb-opt canvas')].map(c => c.toDataURL())"); assert len(set(shots)) == 3
    b = g.evaluate("[...document.querySelectorAll('.fb-opt')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })")
    assert all(x[0] >= 0 and x[1] >= 0 and x[2] <= w and x[3] <= h for x in b) and b[0][2] <= b[1][0] and b[1][2] <= b[2][0]
    assert g.evaluate("[...document.querySelectorAll('.fb-opt')].map(e => e.ariaPressed)") == ["true", "false", "false"]


def test_previews_show_the_users_own_photo_and_leave_the_cover_alone(page, tmp_path):
    g = page(); put(g, flat(tmp_path, (20, 160, 60))); texts(g, "ก", "ข", "ค"); before = pic(g).tobytes(); n = g.evaluate("__t.hist.length")
    g.click("[data-mode=facebook]"); g.wait_for_timeout(500)
    for i in range(3):
        r, gr, b = g.evaluate("i => [...document.querySelectorAll('.fb-opt canvas')[i].getContext('2d').getImageData(240, 200, 1, 1).data].slice(0, 3)", i); assert gr > 120 and r < 60 and b < 90
    g.keyboard.press("Escape"); g.wait_for_timeout(600); assert pic(g).tobytes() == before and g.evaluate("__t.hist.length") == n and tag(g) == "แบบที่ 1"


def test_switching_keeps_photo_and_texts_and_can_be_undone(page):
    g = page(); put(g, FACE); texts(g, "บน", "กลาง", "ล่าง"); g.wait_for_timeout(500); one = pic(g).tobytes()
    pick(g, 2); two = pic(g).tobytes(); assert tag(g) == "แบบที่ 2" and photos(g) == 1 and [g.input_value("#" + k) for k in ("t1", "t2", "t3")] == ["บน", "กลาง", "ล่าง"]
    pick(g, 3); assert tag(g) == "แบบที่ 3" and len({one, two, pic(g).tobytes()}) == 3
    g.keyboard.press("Control+z"); g.wait_for_timeout(300); assert tag(g) == "แบบที่ 2" and pic(g).tobytes() == two
    g.keyboard.press("Control+z"); g.wait_for_timeout(300); assert tag(g) == "แบบที่ 1" and pic(g).tobytes() == one
    g.keyboard.press("Control+y"); g.wait_for_timeout(300); assert tag(g) == "แบบที่ 2" and pic(g).tobytes() == two


def test_design_2_headline_is_pink_and_both_lines_shrink_together(page, tmp_path):
    g = page(); put(g, flat(tmp_path, (40, 44, 60))); pick(g, 2); texts(g, "บรรทัดบน", "เปิดฉากถล่มคิวบา", "ทำลายเป้าหมายทางทหาร")
    im = pic(g); assert ink(im, (100, 1360, 1340, 1540), PINK) > 20000 and ink(im, (100, 1180, 1340, 1300), PINK) == 0
    h = hits(g); assert abs(h["t2"]["size"] - 120) < .5 and abs(h["t3"]["size"] - 120) < .5
    texts(g, "", "พาดหัวบรรทัดแรกที่ยาวมากจนต้องย่อลงให้พอดีกรอบแน่นอน", "สั้น"); h = hits(g); assert h["t2"]["size"] < 80 and abs(h["t2"]["size"] - h["t3"]["size"]) < .01
    assert h["t2"]["x"] >= 95 and h["t2"]["x"] + h["t2"]["w"] <= 1345 and not g.evaluate("fit_t2.hidden || fit_t3.hidden")


@pytest.mark.parametrize("v", [2, 3])
def test_an_empty_bottom_line_leaves_no_hole(page, v):
    g = page(); pick(g, v); texts(g, "บน", "พาดหัว", "ล่าง"); a = hits(g)["t3"]; texts(g, "บน", "พาดหัว", ""); b = hits(g)
    assert "t3" not in b and abs((b["t2"]["y"] + b["t2"]["h"]) - (a["y"] + a["h"])) < 1


def test_design_2_date_suits_the_photo(page, tmp_path):
    g = page(); pick(g, 2); box = (100, 95, 395, 140); dark = lambda *c: max(c) < 60; white = lambda *c: min(c) > 225
    put(g, flat(tmp_path, (235, 235, 230))); assert ink(pic(g), box, dark) > 400
    g.evaluate("document.activeElement.blur()"); g.keyboard.press("Delete"); g.wait_for_timeout(300); put(g, flat(tmp_path, (30, 40, 60))); assert ink(pic(g), box, white) > 400
    g.click("#uiRail [data-cat=text]"); g.click("#dateColPills [data-v=black]"); g.wait_for_timeout(600); assert ink(pic(g), box, white) == 0
    g.keyboard.press("Control+z"); g.wait_for_timeout(300); assert ink(pic(g), box, white) > 400 and g.get_attribute("#dateColPills [data-v=auto]", "aria-pressed") == "true"
    pick(g, 1); assert not g.is_visible("#dateColRow")


def test_design_3_is_left_aligned_on_black_without_the_top_line(page, tmp_path):
    g = page(); put(g, flat(tmp_path, (240, 240, 240))); pick(g, 3); g.click("#uiRail [data-cat=text]"); texts(g, "ไม่ควรเห็น", "นกเอี้ยงเช็กเกลียว!", "บินโฉบจิกหัวคนเดินผ่าน")
    h = hits(g); assert "t1" not in h and not g.is_visible("#t1") and abs(h["t2"]["x"] - 102.9) < 1 and abs(h["t3"]["x"] - 101.4) < 1
    im = pic(g); assert im.getpixel((1400, 1500)) == (0, 0, 0) and min(im.getpixel((1400, 800))) > 235 and ink(im, (925, 1665, 1335, 1725), lambda *c: min(c) > 200) > 1500
    texts(g, "", "พาดหัวหลักที่ยาวเกินเส้นมากๆ จนต้องย่อขนาดลง", "บรรทัดล่างที่ยาวเกินเส้นมากๆ จนต้องย่อขนาดลงให้พอดีกับเส้นขาวด้านล่าง"); im = pic(g)
    assert ink(im, (1334, 1330, 1440, 1620), lambda *c: max(c) > 60) == 0                   # nothing past the end of the white line
    rows = [any(min(im.getpixel((x, y))) > 128 for x in range(100, 1330, 2)) for y in range(1440, 1632)]; assert sum(1 for a, b in zip(rows, rows[1:]) if a and not b) >= 2      # the two lines never touch


def test_each_design_has_its_own_colours(page):
    g = page(); g.evaluate("document.querySelector('input[name=logo][value=white]').click()"); assert g.is_checked("input[name=logo][value=white]", strict=True)
    pick(g, 2); assert g.is_checked("input[name=logo][value=pink]"); g.evaluate("document.querySelector('input[name=logo][value=white]').click()"); g.evaluate("document.querySelector('input[name=line][value=white]').click()")
    pick(g, 3); assert g.is_checked("input[name=logo][value=pink]"); g.click("#uiRail [data-cat=logo]"); assert not g.is_visible("#linePick")
    pick(g, 1); assert g.is_checked("input[name=line][value=pink]"); pick(g, 2); assert g.is_checked("input[name=line][value=white]") and g.is_checked("input[name=logo][value=white]")


def test_the_design_is_remembered_and_comes_back_with_unfinished_work(page):
    g = page(); put(g, P0); pick(g, 3); texts(g, "", "งานค้าง", "ล่าง"); g.wait_for_timeout(1900); was = pic(g).tobytes()
    assert again(g) == ["beforeunload"] and tag(g) == "แบบที่ 3" and "Facebook แบบที่ 3" in g.inner_text("#drWhat")
    g.click("#drYes"); g.wait_for_timeout(1500); assert tag(g) == "แบบที่ 3" and pic(g).tobytes() == was


def test_work_kept_by_the_version_before_opens_as_design_1(page):
    g = page(); put(g, P0); g.wait_for_timeout(1900)
    g.evaluate("""async () => { const db = await new Promise(r => { const q = indexedDB.open('dn-cover-draft', 1); q.onsuccess = () => r(q.result); }); const tx = db.transaction('x', 'readwrite'), st = tx.objectStore('x');
      const k = (await new Promise(r => { const q = st.getAllKeys(); q.onsuccess = () => r(q.result); })).find(k => k.startsWith('doc/')), d = await new Promise(r => { const q = st.get(k); q.onsuccess = () => r(q.result); });
      delete d.state.fbv; delete d.state.dateCol; for (const o of ['logo', 'line', 'logoShadow']) for (const n of ['facebook2', 'facebook3']) delete d.state[o][n]; st.put(d, k); await new Promise(r => { tx.oncomplete = r; }); db.close(); }""")
    g.evaluate("const p = JSON.parse(localStorage['dn-cover-prefs']); p.fbv = 2; localStorage['dn-cover-prefs'] = JSON.stringify(p)"); again(g); g.click("#drYes"); g.wait_for_timeout(1500)
    assert tag(g) == "แบบที่ 1" and photos(g) == 1; pick(g, 2); assert g.is_checked("input[name=logo][value=pink]")


def test_several_templates_download_in_the_design_on_screen(page):
    g = page(); pick(g, 2); g.evaluate("document.querySelector('#multiDl').open = true"); g.wait_for_timeout(200); assert "Facebook แบบที่ 2" in g.evaluate("mdList.textContent")


def test_new_words_have_english(page):
    g = page(); g.click("[data-mode=facebook]"); g.evaluate("document.querySelector('button[data-lang=en]').click()"); g.wait_for_timeout(400)
    for sel in ("#fbSheet", "#fbTag", "#dateColRow", "#log article"): assert not re.search("[ก-๙]", g.evaluate("s => document.querySelector(s).textContent", sel).replace("เลื่อนเพื่อดูภาพเพิ่มเติม", "")), sel
    for v in (2, 3):
        g.click(f'.fb-opt[data-v="{v}"]'); g.wait_for_timeout(300); assert not re.search("[ก-๙]", g.evaluate("[...document.querySelectorAll('.tline .row > span, #textNote')].filter(e => !e.closest('[hidden]')).map(e => e.textContent).join()")); g.click("[data-mode=facebook]"); g.wait_for_timeout(200)
