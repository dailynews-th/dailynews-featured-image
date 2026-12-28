"""Eraser brush (letters / small things) and the sign that photos can be dropped on the cover."""
import base64, os
import pytest
from PIL import Image, ImageDraw
from test_ui import url, box, PHONE, TABLET, DESK   # noqa: F401
from test_ai_edit import cover, diff
from test_ui import tab  # noqa: F401

FACE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "img", "face.jpg")                                   # NASA portrait of Eileen Collins, public domain


def app(browser, url, size, touch):                          # like test_ui.app, but with an empty cover
    c = browser.new_context(viewport={"width": size[0], "height": size[1]}, screen={"width": size[0], "height": size[1]}, has_touch=touch, is_mobile=touch, service_workers="block")
    g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.goto(url); g.wait_for_timeout(700); return g


def paper(path, letters=True):
    """a plain striped cloth with red letters across the middle"""
    im = Image.new("RGB", (1280, 720), (60, 80, 120)); d = ImageDraw.Draw(im)
    for x in range(0, 1280, 16): d.line([x, 0, x, 720], fill=(80, 104, 150), width=5)
    if letters:
        for i in range(5): d.rectangle([500 + i * 60, 340, 512 + i * 60, 390], fill=(230, 20, 20)); d.rectangle([500 + i * 60, 340, 535 + i * 60, 350], fill=(230, 20, 20))
    im.save(path, quality=95); return str(path)


def red(im): return sum(r > 170 and g < 80 and b < 80 for r, g, b in im.crop((440, 300, 860, 430)).getdata())


def start(g, path): g.set_input_files("#file", path); g.wait_for_timeout(600); g.click("[data-mode=webplain]"); g.wait_for_timeout(300); g.click("#aiRub"); g.wait_for_timeout(300)


def paint(g, u0, u1, v, size=None):
    if size: g.evaluate("v => { rubS.value = v; }", size)
    g.locator("#aiCv").scroll_into_view_if_needed(); x, y, r, b = box(g, "#aiCv"); w, h = r - x, b - y
    g.mouse.move(x + w * u0, y + h * v); g.mouse.down(); g.mouse.move(x + w * u1, y + h * v, steps=8); g.mouse.up(); g.wait_for_timeout(100)


@pytest.mark.parametrize("size,touch", [(DESK, False), (PHONE, True), (TABLET, True)])
def test_letters_go_and_the_rest_stays(browser, url, tmp_path, size, touch):
    g = app(browser, url, size, touch); start(g, paper(tmp_path / "a.jpg")); a = cover(g); assert red(a) > 2000 and g.is_disabled("#aiGo")
    hits = []; g.on("request", lambda r: hits.append(r.url) if "webhook" in r.url else None)
    h = box(g, "#aiCv"); paint(g, 0.37, 0.64, 365 / 720, max(12, int((h[3] - h[1]) * 0.13))); g.click("#aiGo"); g.wait_for_selector("#aiOk:not([hidden])", timeout=60000)
    assert diff(cover(g), a) < 0.5; g.click("#aiYes"); g.wait_for_timeout(700); z = cover(g)
    assert red(z) == 0 and diff(z.crop((440, 300, 860, 430)), Image.open(paper(tmp_path / "b.jpg", False)).crop((440, 300, 860, 430))) < 9        # the stripes run on underneath
    assert diff(z.crop((0, 0, 1280, 250)), a.crop((0, 0, 1280, 250))) < 0.5 and not hits
    g.evaluate("undoBtn.click()"); g.wait_for_timeout(500); assert diff(cover(g), a) < 0.5 and not g.errs; g.context.close()


def test_faces_cannot_be_erased(browser, url):
    g = app(browser, url, DESK, False); start(g, FACE); paint(g, 0.36, 0.5, 0.24, 20); g.click("#aiGo"); g.wait_for_selector("#aiSt:has-text('กรอบเส้นประ')", timeout=60000)
    assert "โดนหน้าคน" in g.inner_text("#aiSt") and g.is_hidden("#aiOk")
    g.click("#rubX"); paint(g, 0.3, 0.45, 0.72, 14); g.click("#aiGo"); g.wait_for_selector("#aiOk:not([hidden])", timeout=60000)      # the suit is fine
    assert not g.errs; g.context.close()


def test_no_face_check_no_erasing(browser, url, tmp_path):
    g = app(browser, url, DESK, False); g.route("**/model/face.wasm", lambda r: r.abort()); start(g, paper(tmp_path / "a.jpg")); paint(g, 0.4, 0.6, 0.5); g.click("#aiGo"); g.wait_for_timeout(1500)
    assert "ลบไม่สำเร็จ" in g.inner_text("#aiSt") and g.is_hidden("#aiOk"); g.context.close()


def test_strokes_zoom_and_unpaint(browser, url, tmp_path):
    g = app(browser, url, DESK, False); start(g, paper(tmp_path / "a.jpg")); dot = "() => { const d = aiCv.getContext('2d').getImageData(0, 0, aiCv.width, aiCv.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] > 140 && d[i + 1] < 70 && d[i + 2] > 90) n++; return n; }"
    paint(g, 0.1, 0.3, 0.2); one = g.evaluate(dot); paint(g, 0.1, 0.3, 0.8); assert one > 500 and g.evaluate(dot) > one * 1.6
    g.click("#rubBack"); g.wait_for_timeout(100); assert abs(g.evaluate(dot) - one) < one * 0.2
    g.click("#rubIn"); g.click("#rubIn"); assert g.inner_text("#rubZ") == "225%"
    x, y, r, b = box(g, "#aiCv"); g.mouse.move((x + r) / 2, (y + b) / 2); g.mouse.wheel(0, 800); g.wait_for_timeout(200); assert g.inner_text("#rubZ") == "100%"
    g.click("#rubT [data-v=undo]"); paint(g, 0.05, 0.35, 0.2, 80); assert g.evaluate(dot) < one * 0.1
    g.click("#rubX"); assert g.is_disabled("#aiGo") and not g.errs; g.context.close()


def test_two_fingers_zoom_not_paint(browser, url, tmp_path):
    g = app(browser, url, PHONE, True); start(g, paper(tmp_path / "a.jpg")); x, y, r, b = box(g, "#aiCv"); s = g.context.new_cdp_session(g); cx, cy = (x + r) / 2, (y + b) / 2
    pts = lambda d: [{"x": cx - d, "y": cy, "id": 0}, {"x": cx + d, "y": cy, "id": 1}]
    s.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pts(30)[:1]}); s.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pts(30)})
    for d in (45, 60, 75, 90): s.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pts(d)}); g.wait_for_timeout(20)
    s.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); g.wait_for_timeout(200)
    assert int(g.inner_text("#rubZ")[:-1]) > 220 and g.is_disabled("#aiGo"); g.context.close()


def test_drop_sign_and_drop_anywhere(browser, url):
    g = app(browser, url, DESK, False); png = base64.b64encode(open(FACE.replace("face", "small"), "rb").read()).decode()
    for m in ("website", "facebook"):
        tab(g, m); g.wait_for_timeout(200); e, d, a = box(g, "#empty"), box(g, "#dz"), box(g, "#aiEmpty"); assert g.is_visible("#dz") and d[1] >= e[1] and a[3] <= e[3] + 1
    ev = """([t, s, sel]) => { const d = new DataTransfer(), b = Uint8Array.from(atob(s), c => c.charCodeAt(0)); d.items.add(new File([b], 'a.jpg', { type: 'image/jpeg' })); return document.querySelector(sel).dispatchEvent(new DragEvent(t, { dataTransfer: d, bubbles: true, cancelable: true })); }"""
    g.evaluate(ev, ["dragover", png, "#cv"]); assert g.is_visible("#dropMsg"); g.wait_for_timeout(600); assert g.is_hidden("#dropMsg")
    assert g.evaluate(ev, ["drop", png, "header, body"]) is False; g.wait_for_timeout(700)                        # missed the cover: still added, and the page does not leave
    assert g.locator(".layer").count() == 1 and g.is_hidden("#empty"); g.evaluate(ev, ["drop", png, "#cv"]); g.wait_for_timeout(500); assert g.is_visible("#addSheet"); g.context.close()
    p = app(browser, url, PHONE, True); assert p.is_hidden("#dz") and p.is_visible("#upBtn"); p.context.close()


@pytest.mark.parametrize("size,touch", [((360, 740), True), (PHONE, True), ((480, 800), False), (TABLET, True), ((1100, 800), False), (DESK, False)])
def test_empty_cover_is_tidy(browser, url, size, touch):
    g = app(browser, url, size, touch)
    for m in ("website", "webplain", "facebook", "cr"):
        tab(g, m); g.wait_for_timeout(250); e, u, a = box(g, "#empty"), box(g, "#upBtn"), box(g, "#aiEmpty")
        top = box(g, "#dz")[1] if g.is_visible("#dz") else u[1]
        assert abs((u[3] - u[1]) - (a[3] - a[1])) < 1 and top >= e[1] + 4 and max(u[3], a[3]) <= e[3] - 4 and u[0] >= e[0] + 8 and max(u[2], a[2]) <= e[2] - 8, (m, e, u, a)      # a matching pair inside the frame
        assert abs((top - e[1]) - (e[3] - max(u[3], a[3]))) < 4, (m, top - e[1], e[3] - max(u[3], a[3]))      # centred
    assert not g.errs; g.context.close()
