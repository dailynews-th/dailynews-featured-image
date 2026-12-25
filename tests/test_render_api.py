"""Render API tests (SPEC-cover-render-api). Run: pytest -q tests/  (serves the repo folder on a local port)."""
import base64, functools, hashlib, http.server, io, os, socketserver, threading
import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMGS = ["tests/img/p0.jpg", "tests/img/p1.jpg", "tests/img/p2.jpg"]
HEADS = ["น้ำท่วมใหญ่", "ทำความรู้จักผู้สร้างประวัติศาสตร์วงการกีฬาไทยระดับโลกคนล่าสุดของปีนี้", "ปู่ย่าตายายผู้ใหญ่บ้านฯ"]
PIX = "(()=>{const c=(document.getElementById('cv'));return Array.from(c.getContext('2d').getImageData(0,0,c.width,c.height).data)})()"


@pytest.fixture(scope="session")
def base():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    h.log_message = lambda *a: None
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def open_render(browser, base):
    pg = browser.new_page()
    pg.goto(base + "/render.html")
    pg.evaluate("NewsCoverRender.ready")
    return pg


def render(pg, **o):
    return pg.evaluate("o => NewsCoverRender.render(o)", o)


def frame_pixels(pg):
    return pg.frame_locator("#nc").locator("#cv").evaluate("c=>Array.from(c.getContext('2d').getImageData(0,0,c.width,c.height).data)")


def app_pixels(browser, base, img, head, page="index.html"):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    pg = ctx.new_page()
    pg.goto(f"{base}/{page}"); pg.evaluate("localStorage.clear()"); pg.reload(); pg.wait_for_timeout(800)
    pg.click("[data-mode=website]"); pg.set_input_files("#file", [os.path.join(ROOT, img)]); pg.wait_for_timeout(500)
    pg.evaluate("v => { const t = document.getElementById('t2'); t.value = v; t.dispatchEvent(new Event('input', {bubbles:true})); }", head)
    pg.wait_for_timeout(500)
    return pg, ctx


@pytest.fixture(scope="session")
def rpage(browser, base):
    return open_render(browser, base)


@pytest.mark.parametrize("img", IMGS)
@pytest.mark.parametrize("head", HEADS)
def test_render_matches_app_website(browser, base, rpage, img, head):
    r = render(rpage, image=img, headline=head)
    assert r["ok"], r
    got = frame_pixels(rpage)
    pg, ctx = app_pixels(browser, base, img, head)
    with pg.expect_download():
        pg.click("#dl")                        # pressing Download draws the final canvas
    want = pg.evaluate(PIX)
    ctx.close()
    assert len(got) == len(want) == 1280 * 720 * 4
    assert max(abs(a - b) for a, b in zip(got, want)) <= 1


def test_render_size_cap(rpage):
    for img in IMGS:
        for head in HEADS:
            for tpl in ("website", "webplain"):
                r = render(rpage, image=img, headline=head, template=tpl)
                assert r["ok"] and r["bytes"] <= 150000, r.get("bytes")
                assert len(base64.b64decode(r["jpegBase64"])) == r["bytes"]
                im = Image.open(io.BytesIO(base64.b64decode(r["jpegBase64"])))
                assert im.size == (1280, 720) and r["width"] == 1280 and r["height"] == 720


def test_render_webplain_has_no_text(rpage):
    """webplain = the photo alone: every pixel equals a cover-drawn photo with nothing on top."""
    r = render(rpage, image=IMGS[0], headline="ข่าวไม่ควรขึ้น", template="webplain", logo="pink")
    assert r["ok"]
    got = frame_pixels(rpage)
    ref = rpage.frame_locator("#nc").locator("#cv").evaluate("""async c => {
      const im = new Image(); im.src = '/tests/img/p0.jpg'; await im.decode();
      const k = Math.max(1280 / im.naturalWidth, 720 / im.naturalHeight), w = im.naturalWidth * k, h = im.naturalHeight * k;
      const o = document.createElement('canvas'); o.width = 1280; o.height = 720; const g = o.getContext('2d');
      g.imageSmoothingQuality = 'high'; g.drawImage(im, (1280 - w) / 2, (720 - h) / 2, w, h);
      return Array.from(g.getImageData(0, 0, 1280, 720).data); }""")
    diff = max(abs(a - b) for a, b in zip(got, ref))
    assert diff <= 3, diff                      # only resampling noise; text / line / logo / overlay would differ by far more


def test_long_headline_stays_above_line(rpage):
    head = "ข่าวยาวมาก " * 12
    r = render(rpage, image=IMGS[1], headline=head)
    assert r["ok"] and r["headlineScale"] < 1
    # ink of the headline (white text) must stay above the pink line: no near-white pixel at or below the line's top
    info = rpage.frame_locator("#nc").locator("#cv").evaluate("""c => {
      const g = c.getContext('2d'), d = g.getImageData(0, 0, 1280, 720).data; let pink = 720, low = 0;
      for (let y = 600; y < 720; y++) for (let x = 0; x < 1280; x++) { const i = (y * 1280 + x) * 4;
        if (d[i] > 200 && d[i+1] < 60 && d[i+2] > 100 && y < pink) pink = y; }
      for (let y = 0; y < 720; y++) for (let x = 0; x < 1280; x++) { const i = (y * 1280 + x) * 4;
        if (d[i] > 250 && d[i+1] > 250 && d[i+2] > 250 && x < 1100 && y > low) low = y; }
      return { pink, low }; }""")
    assert info["pink"] < 720 and info["low"] < info["pink"], info


def test_small_image_rejected(rpage):
    r = render(rpage, image="tests/img/small.jpg", headline="x")
    assert r == {"ok": False, "error": "image_too_small", "detail": "800x450"}


def test_bad_options(rpage):
    assert render(rpage, image=IMGS[0], template="facebook")["error"] == "bad_option"
    assert render(rpage, image=IMGS[0], zoom=0.5)["error"] == "bad_option"
    assert render(rpage, image="tests/img/none.jpg")["error"] == "image_load_failed"


def test_version_and_hash(rpage):
    v = rpage.evaluate("[NewsCoverRender.version, NewsCoverRender.templateHash]")
    r = render(rpage, image=IMGS[0])
    assert v == [r["version"], r["templateHash"]] and len(v[1]) == 64


def test_app_unchanged(browser, base):
    """index.html (with the Render API added) against index.pre.html (the version before): same cover on screen, same file."""
    if not os.path.exists(os.path.join(ROOT, "index.pre.html")):
        pytest.skip("index.pre.html (pre-change copy) not present")
    out = []
    for page in ("index.pre.html", "index.html"):
        pg, ctx = app_pixels(browser, base, IMGS[0], HEADS[1], page)
        pg.evaluate("document.getElementById('verTxt').textContent = 'v'")   # the version number itself is meant to change
        shot = hashlib.md5(pg.locator("#cv").screenshot()).hexdigest()   # the cover itself; the menus have a new button since v1.18.0
        with pg.expect_download() as d:
            pg.click("#dl")
        data = open(d.value.path(), "rb").read()
        out.append((shot, hashlib.md5(data).hexdigest(), len(data)))
        ctx.close()
    assert out[0] == out[1], out


# ---- v1.17.3 ----
ASSETS = "**/{web_overlay,web_line,logo_white}.png"


def fresh(browser, base, handler, pattern=ASSETS):
    ctx = browser.new_context(service_workers="block")
    pg = ctx.new_page()
    pg.route(pattern, handler)
    pg.goto(base + "/render.html", wait_until="commit")
    pg.wait_for_function("window.NewsCoverRender")
    return pg, ctx


def test_waits_for_template_assets(browser, base, rpage):
    """first render on a slow connection = the same cover as on a warm page (logo, line and gradient included)."""
    want = render(rpage, image=IMGS[0], headline=HEADS[0])["jpegBase64"]
    held = []
    pg, ctx = fresh(browser, base, lambda r: held.append(r))
    pg.evaluate("o => { window.p = NewsCoverRender.render(o); p.then(() => window.done = 1); }", {"image": IMGS[0], "headline": HEADS[0]})
    pg.wait_for_timeout(2500)
    assert pg.evaluate("window.done") is None, "answered before the template images arrived"
    assert len(held) == 3
    for r in held:
        r.continue_()
    got = pg.evaluate("window.p")
    ctx.close()
    assert got["ok"] and got["jpegBase64"] == want


def test_missing_template_asset_is_an_error_then_recovers(browser, base, rpage):
    want = render(rpage, image=IMGS[0], headline=HEADS[0])["jpegBase64"]
    down = {"v": True}
    pg, ctx = fresh(browser, base, lambda r: r.abort() if down["v"] else r.continue_())
    r = render(pg, image=IMGS[0], headline=HEADS[0])
    assert r["ok"] is False and r["error"] == "image_load_failed" and r["detail"].startswith("template:"), r
    down["v"] = False
    r = render(pg, image=IMGS[0], headline=HEADS[0])
    ctx.close()
    assert r["ok"] and r["jpegBase64"] == want


def test_missing_font_is_an_error(browser, base):
    pg, ctx = fresh(browser, base, lambda r: r.abort(), "**/Kanit-SemiBold.ttf")
    r = render(pg, image=IMGS[0], headline=HEADS[0])
    ctx.close()
    assert r["ok"] is False and r["error"] == "image_load_failed" and r["detail"].startswith("template:"), r


def test_many_renders_keep_one_photo(browser, base):
    pg = open_render(browser, base)
    first = render(pg, image=IMGS[0], headline=HEADS[0])
    for i in range(12):
        assert render(pg, image=IMGS[i % 3], headline=HEADS[i % 3], template=["website", "webplain"][i % 2])["ok"]
    pg.wait_for_timeout(600)                    # the app's history timer
    held = pg.evaluate("document.getElementById('nc').contentWindow.__ncRenderAPI.held()")
    assert held["photos"] == 1 and held["history"] <= 1, held      # history: only the fixed "start" entry
    assert render(pg, image=IMGS[0], headline=HEADS[0])["jpegBase64"] == first["jpegBase64"]
    pg.close()
