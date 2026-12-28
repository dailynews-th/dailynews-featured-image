"""AI pictures: the server (n8n → ComfyUI) is played by the test, everything else is the real page."""
import base64, json, os
import urllib.parse as up
import pytest
from test_ui import url, app, box, PHONE, SMALL, TABLET, DESK   # noqa: F401
from test_ui import tab  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
PIC = base64.b64encode(open(os.path.join(HERE, "img", "ai_web.jpg"), "rb").read()).decode()
PID = "db2733ae-0000-4000-8000-00000000000%d"


def server(g, busy=0, wait=1, start_error=None, pic_error=None):
    log = {"start": [], "get": 0, "busy": busy, "waits": {}}

    def handle(r):
        q = dict(up.parse_qsl(r.request.post_data or ""))
        if q["a"] == "start":
            log["start"].append(q)
            if start_error: out = {"error": start_error}
            elif log["busy"]: log["busy"] -= 1; out = {"busy": "clip"}
            else: out = {"pids": [PID % i for i in range(int(q["n"]))], "scenes": ["Rice field"] * int(q["n"])}
        else:
            log["get"] += 1; w = log["waits"]; w[q["pid"]] = w.get(q["pid"], 0) + 1
            out = {"wait": True, "ahead": 0} if w[q["pid"]] <= wait else {"error": pic_error} if pic_error else {"image": PIC}
        r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(out))
    g.route("**/webhook/news-cover/ai", handle)
    return log


def blank(browser, url, size, touch, mode="website"):
    c = browser.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=touch, is_mobile=touch, service_workers="block", accept_downloads=True)
    g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e)))
    g.goto(url); g.wait_for_timeout(600); tab(g, mode); g.wait_for_timeout(300)
    return g


def jpg(g):
    with g.expect_download() as d:
        g.click("#dl")
        if g.is_visible("#cfmYes"): g.click("#cfmYes")
    return open(d.value.path(), "rb").read()


@pytest.mark.parametrize("size,touch,mode,shape", [(DESK, False, "website", "web"), (PHONE, True, "facebook", "fb"), (TABLET, True, "webplain", "web")])
def test_make_and_use(browser, url, size, touch, mode, shape):
    g = blank(browser, url, size, touch, mode); log = server(g)
    g.click("#aiEmpty"); g.fill("#aiWant", "ชาวนาเกี่ยวข้าว"); g.click("#aiGo")
    g.wait_for_selector(".ai-pic:not(.wait)", timeout=15000)
    g.wait_for_function("!document.querySelector('.ai-pic.wait')", timeout=15000)
    assert log["start"][0]["shape"] == shape and log["start"][0]["want"] == "ชาวนาเกี่ยวข้าว" and log["start"][0]["n"] == "2"
    assert g.locator(".ai-pic").count() == 2
    b = box(g, ".ai-card"); assert b[0] >= 0 and b[2] <= size[0]
    g.locator(".ai-pic").first.click(); g.wait_for_timeout(500)
    assert not g.is_visible("#aiSheet") and g.locator(".layer").count() == 1 and "AI ชาวนา" in g.inner_text(".layer")
    if touch: g.click(".ui-rail [data-cat=out]"); g.wait_for_timeout(500)
    g.evaluate("document.querySelectorAll('.toast').forEach(t => t.remove())")
    data = jpg(g)
    assert b"digitalsourcetype/trainedAlgorithmicMedia" in data
    if mode != "facebook": assert len(data) <= 150000
    assert not g.errs; g.context.close()


def test_mixed_cover_and_plain_cover_labels(browser, url):
    g = app(browser, url, DESK, False)
    assert b"digitalsourcetype" not in jpg(g)                     # own photo only: no AI label
    server(g); g.click("#aiOpen"); g.click("#aiN [data-v='1']"); g.fill("#aiWant", "ทะเล"); g.click("#aiGo")
    g.wait_for_selector(".ai-pic:not(.wait)", timeout=15000); g.locator(".ai-pic").first.click()
    g.click("#addSheet .add-opt[data-v=frame]"); g.wait_for_timeout(500)
    assert g.locator(".layer").count() == 2
    assert b"compositeWithTrainedAlgorithmicMedia" in jpg(g)
    assert not g.errs; g.context.close()


def test_waits_for_clip_worker_and_keeps_going_when_closed(browser, url):
    g = blank(browser, url, DESK, False); log = server(g, busy=1)
    g.click("#aiOpen"); g.fill("#aiWant", "ตลาดเช้า"); g.click("#aiGo"); g.wait_for_timeout(500)
    assert "คลิปข่าว" in g.inner_text("#aiSt")
    g.click("#aiSheet [data-close]")
    g.wait_for_selector(".toast", timeout=30000)
    assert len(log["start"]) == 2 and "ภาพเสร็จแล้ว" in g.inner_text(".toast")
    g.context.close()


def test_errors_and_stop(browser, url):
    g = blank(browser, url, DESK, False)
    g.click("#aiOpen"); g.click("#aiGo"); assert "อธิบาย" in g.inner_text("#aiSt")
    g.fill("#aiWant", "ภูเขา")
    g.route("**/webhook/news-cover/ai", lambda r: r.abort()); g.click("#aiGo"); g.wait_for_timeout(500)
    assert "ต่อกับเครื่องสร้างภาพไม่ได้" in g.inner_text("#aiSt") and g.is_enabled("#aiGo")
    g.unroute("**/webhook/news-cover/ai"); server(g, start_error="llm"); g.click("#aiGo"); g.wait_for_timeout(500)
    assert "คิดฉาก" in g.inner_text("#aiSt")
    g.unroute("**/webhook/news-cover/ai"); server(g, pic_error="draw"); g.click("#aiGo"); g.wait_for_timeout(9500)
    assert "วาดภาพไม่สำเร็จ" in g.inner_text("#aiSt")
    g.unroute("**/webhook/news-cover/ai"); server(g, wait=99); g.click("#aiGo"); g.wait_for_timeout(500)
    g.click("#aiSt .btn"); assert g.is_enabled("#aiGo") and "หยุดแล้ว" in g.inner_text("#aiSt")
    assert not g.errs; g.context.close()


def test_headline_button(browser, url):
    g = blank(browser, url, DESK, False)
    g.click("#aiOpen"); g.click("#aiHead"); assert g.input_value("#aiWant") == ""      # sample text is not a headline
    g.evaluate("document.getElementById('t2').value = 'น้ำท่วมเชียงราย'"); g.click("#aiHead")
    assert g.input_value("#aiWant") == "น้ำท่วมเชียงราย"; g.context.close()
