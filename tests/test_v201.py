"""v2.0.1: sharpening low-resolution photos, the upload button, and dragging menus with a finger or a mouse."""
import pytest
from PIL import Image, ImageChops, ImageDraw
from test_ui import url, app, box, PHONE, TABLET, DESK   # noqa: F401
from test_ai_edit import cover, diff
from test_ui import tab  # noqa: F401

GL = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]      # software WebGL: slow, but the real network runs


def low(path, size=(150, 90), alpha=False):
    im = Image.new("RGB", (size[0] * 6, size[1] * 6), (40, 90, 160)); d = ImageDraw.Draw(im)
    for i in range(12): d.line([i * 90, 0, i * 60 + 200, im.height], fill=(240, 230, 200), width=14)
    d.ellipse([300, 150, 560, 410], fill=(200, 40, 60)); im = im.resize(size, Image.LANCZOS)
    if alpha:
        m = Image.new("L", size, 0); ImageDraw.Draw(m).ellipse([20, 5, 130, 85], fill=255); im.putalpha(m)
    im.save(path); return str(path)


def edge(im):
    """energy of the light–dark steps: the same picture with crisper lines scores higher"""
    a = im.convert("L"); d = ImageChops.difference(a, ImageChops.offset(a, 1, 0)).crop((20, 20, im.width - 20, im.height - 20)).histogram()
    return sum(v * v * n for v, n in enumerate(d)) / sum(d)


def add(g, path): g.set_input_files("#file", path); g.click("#addSheet .add-opt[data-v=normal]"); g.wait_for_timeout(600)


def test_sharpen_keeps_the_layout_and_undo(browser, url, tmp_path):
    b = browser.browser_type.launch(args=GL)
    try:
        g = app(b, url, DESK, False); add(g, low(tmp_path / "low.png")); g.click("[data-mode=webplain]"); g.wait_for_timeout(400)
        a = cover(g); hits = []; g.on("request", lambda r: hits.append(r.url) if "webhook" in r.url else None)
        g.click("#aiUp"); g.click("#upK [data-v='2']"); g.click("#aiGo"); g.wait_for_selector("#aiOk:not([hidden])", timeout=240000)
        assert "300 × 180" in g.inner_text("#upInfo") and diff(cover(g), a) < 0.5                       # nothing changes before "use"
        g.click("#aiYes"); g.wait_for_timeout(800); z = cover(g)
        assert diff(z, a) < 9 and edge(z) > edge(a) * 1.15, (diff(z, a), edge(a), edge(z))               # same picture, same place, crisper lines
        assert g.locator(".layer").count() == 2 and not hits                                          # never sent to a server
        g.click("#undoBtn"); g.wait_for_timeout(600); assert diff(cover(g), a) < 0.5 and not g.errs
    finally: b.close()


def test_sharpen_see_through_and_stop(browser, url, tmp_path):
    b = browser.browser_type.launch(args=GL)
    try:
        g = app(b, url, DESK, False); add(g, low(tmp_path / "cut.png", alpha=True)); g.click("[data-mode=webplain]"); g.wait_for_timeout(300); a = cover(g)
        g.click("#aiUp"); g.click("#upK [data-v='4']"); g.click("#aiGo"); g.wait_for_timeout(400); g.click("#aiSt button")
        assert "หยุดแล้ว" in g.inner_text("#aiSt") and g.is_hidden("#aiOk")
        g.click("#upK [data-v='2']"); g.click("#aiGo"); g.wait_for_selector("#aiOk:not([hidden])", timeout=240000); g.click("#aiYes"); g.wait_for_timeout(800)
        assert a.crop((0, 0, 60, 60)).tobytes() == cover(g).crop((0, 0, 60, 60)).tobytes() and not g.errs         # corners still show the photo below
    finally: b.close()


def test_large_photo_needs_no_sharpening(browser, url, tmp_path):
    g = app(browser, url, DESK, False); Image.new("RGB", (3000, 2000), (90, 120, 90)).save(tmp_path / "big.jpg"); add(g, str(tmp_path / "big.jpg")); g.click("#aiUp")
    assert "ใหญ่พอแล้ว" in g.inner_text("#upInfo") and g.is_disabled("#aiGo")
    g.click("#aiMode [data-v=edit]"); assert g.is_visible("#aiScope") and g.is_hidden("#upK")
    g.click("#aiMode [data-v=make]"); assert g.is_hidden("#aiScope") and g.is_visible("#aiStyle")
    assert not g.errs; g.context.close()


@pytest.mark.parametrize("size,touch", [(PHONE, True), ((360, 640), True), (TABLET, True), (DESK, False)])
def test_upload_button_is_the_main_one(browser, url, size, touch):
    c = browser.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=touch, is_mobile=touch, service_workers="block"); g = c.new_page(); g.goto(url); g.wait_for_timeout(700)
    for m in ("website", "facebook"):
        tab(g, m); g.wait_for_timeout(300); u, a, e = box(g, "#upBtn"), box(g, "#aiEmpty"), box(g, "#empty")
        assert u[3] - u[1] >= 43 and u[2] - u[0] >= a[2] - a[0] - 1 and (u[3] <= a[1] or u[2] <= a[0]) and u[0] >= e[0] and max(u[2], a[2]) <= e[2] and a[3] <= e[3] + 1, (u, a, e)
    with g.expect_file_chooser() as f: g.click("#upBtn")
    assert f.value.is_multiple()
    with g.expect_file_chooser() as f: g.click(".up-main")
    css = "s => getComputedStyle(document.querySelector(s)).backgroundColor"; assert g.evaluate(css, ".up-main") == "rgb(236, 0, 140)" != g.evaluate(css, "#aiOpen")
    c.close()


def swipe(g, x0, x1, y, n=10):
    s = g.context.new_cdp_session(g); s.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x0, "y": y}]})
    for i in range(1, n + 1): s.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x0 + (x1 - x0) * i / n, "y": y}]}); g.wait_for_timeout(16)
    s.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); g.wait_for_timeout(500)


def test_menu_follows_the_finger(browser, url):
    c = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, service_workers="block"); g = c.new_page(); g.goto(url); g.wait_for_timeout(800)
    x = lambda: g.evaluate("modeTabs.scrollLeft"); on = lambda: g.get_attribute(".mode-tabs [aria-selected=true]", "data-mode"); first = on()
    g.evaluate("modeTabs.scrollLeft = 0"); g.wait_for_timeout(300); l, t, r, b = box(g, "#modeTabs"); y = (t + b) / 2
    swipe(g, r - 12, l + 90, y); assert x() > 90                       # started on the arrow button
    swipe(g, l + 12, r - 20, y); assert x() < 30                       # and back from the other arrow
    swipe(g, l + 150, l + 20, y); assert x() > 60                      # on the menu itself
    assert on() == first                                               # a drag never picks a template
    g.evaluate("modeTabs.scrollLeft = 0"); g.wait_for_timeout(300); g.touchscreen.tap(r - 12, y); g.wait_for_timeout(700); assert x() > 60       # a tap on the arrow still works
    c.close()


def test_menu_follows_the_mouse(browser, url):
    g = app(browser, url, (400, 800), False); g.evaluate("scrollTo(0, 0); modeTabs.scrollLeft = 0"); g.wait_for_timeout(300)
    on = lambda: g.get_attribute(".mode-tabs [aria-selected=true]", "data-mode"); first = on()
    l, t, r, b = box(g, "#modeTabs"); y = (t + b) / 2; g.mouse.move(l + 140, y); g.mouse.down(); g.mouse.move(l + 20, y, steps=8); g.mouse.up(); g.wait_for_timeout(500)
    assert g.evaluate("modeTabs.scrollLeft") > 60 and on() == first
    tab(g, "facebook"); assert on() == "facebook" and not g.errs; g.context.close()
