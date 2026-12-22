## Render API

หน้า `render.html` (ไม่มี UI) ให้โปรแกรมอื่น (เช่น headless Chromium บน n8n) สั่งวาดปกเว็บไซต์ด้วย **โค้ดวาดและ `TPL` ชุดเดียวกับหน้าแอป** — `render.html` เปิด `index.html?render=1` ในเฟรมที่ซ่อนไว้ แล้วเรียกฟังก์ชันวาด / บีบ JPG ตัวเดียวกับปุ่มดาวน์โหลด ผลจึงตรงกับที่คนกดในหน้าเว็บทุกพิกเซล และเมื่อแก้ `TPL` ทั้งสองหน้าได้ค่าใหม่พร้อมกัน ไม่มีคำขอออกนอกเครื่อง

```js
window.NewsCoverRender = {
  version,        // = VERSION ของแอป (มีค่าหลัง await NewsCoverRender.ready)
  templateHash,   // sha256 ของ JSON.stringify(TPL.website) + JSON.stringify(TPL.webplain)
  ready,          // Promise — รอให้แอปในเฟรมพร้อม
  render(opts) -> Promise<Result>   // เรียกซ้อนกันได้ ทำงานทีละงานตามลำดับ
}
```

**opts**

| ชื่อ | ชนิด | ค่าเริ่มต้น | ความหมาย |
|---|---|---|---|
| `template` | `"website"` \| `"webplain"` | `"website"` | ปกมีหัวข่าว / ภาพล้วน (ไม่มีหัวข่าว เส้น โลโก้ overlay) |
| `image` | data URL หรือ URL same-origin | บังคับ | รูปต้นฉบับ (≥ 1280 × 720) |
| `headline` | string | `""` | หัวข่าว 1 บรรทัด (ไม่ใช้เมื่อ `webplain`) |
| `logo` | `"white"` \| `"pink"` | `"white"` | สีโลโก้ (ไม่ใช้เมื่อ `webplain`) |
| `focus` | `{x:0..1, y:0..1}` | `{x:.5, y:.5}` | จุดในรูปต้นฉบับที่อยากให้อยู่กลางปก (ถูก clamp ไม่ให้มีขอบว่าง) |
| `zoom` | number ≥ 1 | `1` | 1 = ขยายรูปพอดีเต็มกรอบ (cover) แล้วซูมเพิ่ม |

**Result**

```js
{ ok: true, jpegBase64, bytes, quality, width: 1280, height: 720,
  headlineScale,   // < 1 = Template หดหัวข่าวให้พอดี
  version, templateHash }
// ผิดพลาด → { ok: false, error: "image_load_failed" | "image_too_small" | "bad_option", detail }
```

- `render()` รอรูปประกอบ (Gradient โลโก้ เส้น) และฟอนต์ของ Template ให้ครบก่อนวาดเสมอ ถ้าโหลดไม่ได้หลังลองใหม่ 1 ครั้ง ตอบ `image_load_failed` โดย `detail` ขึ้นต้นด้วย `template:` (ปัญหาอยู่ที่ไฟล์ของแอป ไม่ใช่รูปข่าว — เรียกซ้ำได้)
- เปิดหน้าเดียวแล้วเรียกหลายปกได้ รูปของงานก่อนถูกล้างทุกครั้ง
- `bytes ≤ 150000` เสมอ (หาคุณภาพแบบเดียวกับหน้าแอป สูงสุด 92%) · ฝัง Alt Text = หัวข่าว และ 72 ppi เหมือนดาวน์โหลดจากแอป

**เรียกจาก Playwright**

```js
await page.goto("https://<host>/dailynews-featured-image/render.html");
await page.evaluate(() => NewsCoverRender.ready);
const r = await page.evaluate(o => NewsCoverRender.render(o),
  { template: "website", image: "data:image/jpeg;base64,...", headline: "พาดหัวข่าว", focus: { x: .5, y: .4 } });
if (r.ok) fs.writeFileSync("cover.jpg", Buffer.from(r.jpegBase64, "base64"));
```

**เทสต์**: `pip install pytest playwright && playwright install chromium && pytest -q tests/` (`tests/test_render_api.py`; `test_app_unchanged` ใช้ `index.pre.html` = index.html ก่อนแก้ ถ้าไม่มีไฟล์จะข้าม)
