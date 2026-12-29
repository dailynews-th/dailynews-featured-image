"""Edit with AI: the server's answers are played by the test; putting the result together is the real page."""
import base64, io, json, os
import urllib.parse as up
import pytest
from PIL import Image, ImageDraw
from test_ui import url, app, box, PHONE, TABLET, DESK   # noqa: F401
from test_ai import jpg, PID
from test_ui import tab  # noqa: F401


def b64(im):
    f = io.BytesIO(); im.save(f, "JPEG", quality=94); return base64.b64encode(f.getvalue()).decode()


def server(g, answer, draw=None):
    """answer: dict, or list of dicts (one per edit call). draw: picture sent → picture returned."""
    log = []; q = list(answer) if isinstance(answer, list) else None

    def handle(r):
        o = dict(up.parse_qsl(r.request.post_data or ""))
        if o["a"] == "edit":
            log.append({**o, "im": Image.open(io.BytesIO(base64.b64decode(o["image"]))).convert("RGB")})
            out = q.pop(0) if q else answer
        else: out = {"image": b64(draw(log[-1]["im"].copy()))}
        r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(out))
    g.route("**/webhook/news-cover/ai", handle); return log


def cover(g):
    """the cover on screen, full size"""
    return Image.open(io.BytesIO(base64.b64decode(g.evaluate("document.getElementById('cv').toDataURL('image/png').split(',')[1]")))).convert("RGB")


def diff(a, b, r=None):
    if r: a, b = a.crop(r), b.crop(r)
    pa, pb = a.resize((160, 90)).tobytes(), b.resize((160, 90)).tobytes()
    return sum(abs(x - y) for x, y in zip(pa, pb)) / len(pa)


def fix(g, text, area=None):
    g.click("#aiEdit"); g.wait_for_timeout(200)
    if area:
        l, t, r, b = box(g, "#aiCv"); w, h = r - l, b - t
        g.mouse.move(l + area[0] * w, t + area[1] * h); g.mouse.down(); g.mouse.move(l + area[2] * w, t + area[3] * h, steps=4); g.mouse.up()
    g.fill("#aiWant", text); g.click("#aiGo")


def web(browser, url, size=DESK, touch=False):
    g = app(browser, url, size, touch); g.click("[data-mode=webplain]"); g.wait_for_timeout(400)
    if touch: g.click(".ui-rail [data-cat=photo]"); g.wait_for_timeout(600)
    return g


@pytest.mark.parametrize("size,touch", [(DESK, False), (PHONE, True), (TABLET, True)])
def test_tone_on_one_photo_and_undo(browser, url, size, touch):
    g = web(browser, url, size, touch); a = cover(g)
    server(g, {"op": "tone", "tone": {"saturation": -100, "contrast": 20}}); fix(g, "ขาวดำ")
    g.wait_for_selector("#aiOk:not([hidden])", timeout=8000)
    c = box(g, ".ai-card"); assert c[0] >= 0 and c[2] <= size[0]
    assert diff(cover(g), a) < 0.5                                     # nothing changes before "use"
    g.click("#aiYes"); g.wait_for_timeout(900); b = cover(g)
    px = b.resize((40, 22)).getdata(); assert max(max(p) - min(p) for p in px) <= 3      # really black and white
    assert g.locator(".layer").count() == 1
    g.evaluate("scrollTo(0, 0)"); g.wait_for_timeout(200); g.click("#undoBtn"); g.wait_for_timeout(700)
    assert diff(cover(g), a) < 0.5 and not g.errs; g.context.close()


def test_marked_area_only(browser, url):
    g = web(browser, url); a = cover(g)

    def draw(im): ImageDraw.Draw(im).rectangle([0, 0, *im.size], fill=(255, 0, 0)); return im
    log = server(g, {"op": "object", "pids": [PID % 0], "scenes": ["x"]}, draw)
    fix(g, "ลบวงกลม", (0.1, 0.1, 0.3, 0.4)); g.wait_for_selector("#aiOk:not([hidden])", timeout=12000)
    assert log[0]["area"] == "1" and all(n % 16 == 0 for n in log[0]["im"].size) and log[0]["im"].size[0] * log[0]["im"].size[1] <= 1.3e6
    # the person check gets exactly the box, without the margin that is sent for redrawing
    look = Image.open(io.BytesIO(base64.b64decode(log[0]["look"])))
    assert look.convert("RGB").size != log[0]["im"].size and abs(look.width / look.height - (0.2 * 16) / (0.3 * 9)) < 0.3, look.size
    g.click("#aiYes"); g.wait_for_timeout(900); b = cover(g)
    # redrawn inside the box, original pixels everywhere else (exactly, not just nearly)
    red = [p for p in b.getdata() if p[0] > 235 and p[1] < 25 and p[2] < 25]; share = len(red) / (b.width * b.height)
    assert 0.03 < share < 0.09, share
    assert a.crop((700, 300, 1280, 720)).tobytes() == b.crop((700, 300, 1280, 720)).tobytes()
    assert b"compositeWithTrainedAlgorithmicMedia" in jpg(g) and not g.errs; g.context.close()


def test_whole_photo_keeps_untouched_pixels(browser, url):
    g = web(browser, url); a = cover(g)

    def draw(im):                                                      # a redraw: slight colour shift everywhere + one new thing
        im = Image.eval(im, lambda v: min(255, v + 6)); ImageDraw.Draw(im).ellipse([40, 40, 220, 220], fill=(255, 255, 255)); return im
    server(g, {"op": "object", "pids": [PID % 0], "scenes": ["x"]}, draw)
    fix(g, "เพิ่มลูกบอลสีขาว"); g.click("#aiGo"); g.wait_for_selector("#aiOk:not([hidden])", timeout=12000); g.click("#aiYes"); g.wait_for_timeout(900); b = cover(g)
    assert diff(a, b) > 1
    assert a.crop((760, 380, 1280, 720)).tobytes() == b.crop((760, 380, 1280, 720)).tobytes(); g.context.close()


def test_new_background_keeps_the_subject(browser, url):
    c = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block", accept_downloads=True); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e)))
    # the cut-out model is not part of the test files: a fixed oval stands in for it
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "index.html"), encoding="utf8").read()
    k = "async function aiSubject(S0) {"; assert src.count(k) == 1
    src = src.replace(k, k + " { const m = mkCanvas(S0.c.width, S0.c.height), q = m.getContext('2d'); q.beginPath(); q.ellipse(m.width / 2, m.height / 2, m.width * .2, m.height * .3, 0, 0, 7); q.fill(); return m; }")
    g.route("**/index.html", lambda r: r.fulfill(body=src, content_type="text/html; charset=utf-8"))
    g.goto(url); g.wait_for_timeout(700); g.set_input_files("#file", os.path.join(os.path.dirname(os.path.abspath(__file__)), "img", "p0.jpg")); g.wait_for_timeout(500); g.click("[data-mode=webplain]"); g.wait_for_timeout(400)
    a = cover(g); server(g, {"op": "background", "pids": [PID % 0], "scenes": ["sky"]}, lambda im: Image.new("RGB", (1344, 768), (0, 0, 255)))
    fix(g, "เปลี่ยนพื้นหลังเป็นท้องฟ้า"); g.wait_for_selector("#aiOk:not([hidden])", timeout=12000); g.click("#aiYes"); g.wait_for_timeout(900); b = cover(g)
    assert a.crop((600, 330, 680, 390)).tobytes() == b.crop((600, 330, 680, 390)).tobytes()          # subject: same pixels
    p = b.getpixel((30, 690)); assert p[2] > 240 and p[0] < 15, p
    assert not g.errs; c.close()


def test_whole_picture_scope(browser, url):
    g = web(browser, url); g.set_input_files("#file", os.path.join(os.path.dirname(os.path.abspath(__file__)), "img", "p1.jpg")); g.click("#addSheet .add-opt[data-v=frame]"); g.wait_for_timeout(500)
    a = cover(g); assert g.locator(".layer").count() == 2
    server(g, [{"op": "tone", "tone": {"warmth": 40}}, {"op": "object", "pids": [PID % 0], "scenes": ["x"]}], lambda im: (ImageDraw.Draw(im).rectangle([0, 0, 200, 200], fill=(0, 255, 0)), im)[1])
    g.click("#aiEdit"); g.click("#aiScope [data-v=all]"); g.fill("#aiWant", "อุ่นขึ้น"); g.click("#aiGo"); g.wait_for_selector("#aiOk:not([hidden])", timeout=8000); g.click("#aiYes"); g.wait_for_timeout(900)
    assert g.locator(".layer").count() == 2 and diff(cover(g), a) > 2          # tone: every photo, still separate photos
    g.click("#aiEdit"); g.click("#aiScope [data-v=all]"); g.fill("#aiWant", "เพิ่มกล่องเขียว"); g.click("#aiGo"); g.click("#aiGo"); g.wait_for_selector("#aiOk:not([hidden])", timeout=12000); g.click("#aiYes"); g.wait_for_timeout(900)
    assert g.locator(".layer").count() == 3 and g.locator(".layer.off").count() == 2      # one finished photo, originals kept but hidden
    assert cover(g).getpixel((60, 60))[1] > 200
    tab(g, "facebook"); g.wait_for_timeout(600); assert g.locator(".layer.off").count() == 1      # not forced onto the other covers
    g.click("[data-mode=webplain]"); g.wait_for_timeout(500); g.click("#undoBtn"); g.wait_for_timeout(700); assert g.locator(".layer").count() == 2
    assert not g.errs; g.context.close()


def test_refusals_and_missing_model(browser, url):
    g = web(browser, url)
    for ans, word in (({"no": "person", "in": "ask"}, "คำสั่งนี้เป็นการแก้ตัวคน"), ({"no": "person", "in": "area"}, "ในกรอบที่ลากมีคน"), ({"no": "real"}, "สถานที่จริง"), ({"need": "area"}, "ลากกรอบ"), ({"error": "nomodel"}, "ยังไม่ได้ติดตั้ง")):
        server(g, ans); fix(g, "ทดสอบ"); g.wait_for_timeout(500)
        assert word in g.inner_text("#aiSt") and g.is_hidden("#aiOk"), ans
        g.unroute("**/webhook/news-cover/ai"); g.click("#aiSheet [data-close]")
    assert not g.errs; g.context.close()


@pytest.mark.parametrize("size,touch", [(DESK, False), (PHONE, True)])
def test_adding_asks_for_a_frame_first(browser, url, size, touch):
    g = web(browser, url, size, touch); log = server(g, {"op": "object", "pids": [PID % 0], "scenes": ["x"]}, lambda im: im)
    fix(g, "เพิ่มแจกันดอกไม้สีเหลืองบนโต๊ะ"); g.wait_for_timeout(500); go = g.locator("#aiGo")
    assert not log and "ลากกรอบ" in g.inner_text("#aiSt") and go.inner_text() == "ไม่ลากกรอบ แก้ทั้งภาพ" and g.locator(".ai-prev.mark").count() == 1
    l, t, r, b = box(g, "#aiPrev"); assert t >= -1 and b <= size[1] + 1
    g.fill("#aiWant", "เพิ่มแจกัน"); assert go.inner_text() == "แก้ภาพ" and not g.locator("#aiSt").is_visible()          # another request: start over
    go.click(); assert not log
    l, t, r, b = box(g, "#aiCv"); w, h = r - l, b - t
    g.mouse.move(l + .1 * w, t + .6 * h); g.mouse.down(); g.mouse.move(l + .3 * w, t + .9 * h, steps=4); g.mouse.up()
    assert go.inner_text() == "แก้ภาพ" and g.locator(".ai-prev.mark").count() == 0
    go.click(); g.wait_for_selector("#aiOk:not([hidden])", timeout=12000); assert len(log) == 1 and log[0]["area"] == "1" and log[0]["add"] == "1"
    im = log[0]["im"]; assert abs(im.width / im.height - (.2 * w) / (.3 * h)) < .08          # exactly the frame, no margin
    assert not g.errs; g.context.close()


def test_only_adding_things_asks_for_a_frame(browser, url):
    g = web(browser, url); log = server(g, {"no": "unclear"})
    for i, t in enumerate(["เพิ่มแสงให้สว่างขึ้น", "เพิ่มความคมชัด", "ลบแก้วที่วางบนโต๊ะ", "ใส่พื้นหลังเป็นท้องฟ้า", "add more contrast", "ปรับโทนให้อุ่นขึ้น"]):
        if i: g.fill("#aiWant", t); g.click("#aiGo")
        else: fix(g, t)
        g.wait_for_function("!document.getElementById('aiGo').disabled"); g.wait_for_timeout(150); assert len(log) == i + 1, t
    for t in ("ช่วยเพิ่มต้นไม้", "วางแก้วกาแฟ", "Please add a vase", "ใส่ร่มสีแดง"):
        g.fill("#aiWant", t); g.click("#aiGo"); g.wait_for_timeout(150); assert len(log) == 6, t
    g.click("#aiGo"); g.wait_for_timeout(500); assert len(log) == 7          # pressed again: the whole photo
    g.context.close()
