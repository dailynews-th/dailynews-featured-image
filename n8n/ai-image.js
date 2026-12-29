// News Cover · AI image: the real work behind the "สร้างด้วย AI" and "แก้ด้วย AI" buttons of the cover app (v2.1.1).
// Copy kept in the repo: n8n/ai-image.js. ComfyUI / Ollama addresses and the model come from the Dailynews Clip library
// (/data/video/lib/lib.js), so both apps always use the same machine settings.
//   a=start  want, style, shape, n   → { pids, scenes } | { busy } | { error }        new pictures, drawn from the request as written
//   a=edit   want, shape, image(b64), look(b64) → { op: tone, tone } | { op: background | object, pids } | { no: reason } | { need: area } | { busy } | { error }
//            The app sends the whole photo, or the marked area with a margin (area=1) plus `look` = exactly the marked area.
//            add=1: a new thing goes into the marked area; then the picture is exactly that area, without a margin.
//            People are never redrawn: the request is checked as text, the marked area is looked at on its own, and only that area is pasted back.
//   a=get    pid                     → { wait, ahead } | { image } | { error }
const vm = require('vm'), fs = require('fs'), LIB = '/data/video/lib/lib.js';
const H = await vm.runInThisContext('(async function (require) {\n' + fs.readFileSync(LIB, 'utf8') + '\nreturn { CFG, requestJson, requestOk, listJobs, freeClones, gpuFree, multipart };\n})', { filename: LIB })(require);
const CFG = H.CFG, COMFY = CFG.COMFY_URL, CLIENT = 'news-cover', ORIGIN = 'https://dailynews-th.github.io';

const SHAPES = { // first pass near one megapixel (what SDXL draws best); `up` = second, sharper pass for the large Facebook cover
  web: { w: 1344, h: 768 }, fb: { w: 896, h: 1120, up: 1.5 }, sq: { w: 1024, h: 1024 }, land: { w: 1216, h: 832 }, port: { w: 832, h: 1216 }, tall: { w: 768, h: 1344 },
};
const EDIT = { unet: 'flux-2-klein-4b-fp8.safetensors', clip: 'qwen_3_4b_fp8_mixed.safetensors', vae: 'flux2-vae.safetensors' }; // FLUX.2 klein 4B, Apache 2.0
const STYLES = {
  none: { pos: '', neg: '' }, // exactly what was typed
  photo: { pos: 'photorealistic editorial stock photography, natural lighting, sharp focus, high detail', neg: 'cartoon, illustration, painting, 3d render' },
  art: { pos: 'clean modern editorial illustration, flat shapes, soft gradients, limited colour palette', neg: 'photo, photorealistic, 3d render' },
  '3d': { pos: 'polished 3d render, soft studio lighting, smooth materials, simple background', neg: 'photo, flat drawing, sketch' },
};
const NEG = 'text, letters, words, caption, watermark, logo, signature, deformed, distorted, blurry, lowres, extra fingers, extra limbs, gore, blood, nudity';

function graph(scene, style, shape, seed) {
  const s = SHAPES[shape], st = STYLES[style];
  const sampler = { seed, steps: CFG.COMFY_STEPS, cfg: CFG.COMFY_CFG, sampler_name: CFG.COMFY_SAMPLER, scheduler: CFG.COMFY_SCHEDULER, model: ['1', 0], positive: ['2', 0], negative: ['3', 0] };
  const g = {
    1: { class_type: 'CheckpointLoaderSimple', inputs: { ckpt_name: CFG.COMFY_CKPT } },
    2: { class_type: 'CLIPTextEncode', inputs: { text: [scene, st.pos].filter(Boolean).join(', '), clip: ['1', 1] } },
    3: { class_type: 'CLIPTextEncode', inputs: { text: [NEG, st.neg].filter(Boolean).join(', '), clip: ['1', 1] } },
    4: { class_type: 'EmptyLatentImage', inputs: { width: s.w, height: s.h, batch_size: 1 } },
    5: { class_type: 'KSampler', inputs: { ...sampler, denoise: 1, latent_image: ['4', 0] } },
    6: { class_type: 'VAEDecode', inputs: { samples: ['5', 0], vae: ['1', 2] } },
    7: { class_type: 'PreviewImage', inputs: { images: ['6', 0] } }, // temp output: ComfyUI clears it on restart
  };
  if (s.up) {
    const tile = { tile_size: 512, overlap: 64, temporal_size: 64, temporal_overlap: 8 };
    g[8] = { class_type: 'ImageScale', inputs: { image: ['6', 0], upscale_method: 'lanczos', width: s.w * s.up, height: s.h * s.up, crop: 'disabled' } };
    g[9] = { class_type: 'VAEEncodeTiled', inputs: { pixels: ['8', 0], vae: ['1', 2], ...tile } };
    g[10] = { class_type: 'KSampler', inputs: { ...sampler, steps: 3, denoise: 0.35, latent_image: ['9', 0] } };
    g[11] = { class_type: 'VAEDecodeTiled', inputs: { samples: ['10', 0], vae: ['1', 2], ...tile } };
    g[7].inputs.images = ['11', 0];
  }
  return g;
}

async function llm(prompt, image, temperature, keep) {                                  // keep: more questions follow, leave the model loaded
  const body = { model: CFG.OLLAMA_MODEL, stream: false, format: 'json', think: false, keep_alive: keep ? '40s' : 0, options: { temperature }, prompt };
  if (image) body.images = [image];
  try { const r = await H.requestJson(CFG.OLLAMA_URL + '/api/generate', { method: 'POST', timeout: 60000, body }); return JSON.parse((String(r.response || '').match(/\{[\s\S]*\}/) || ['{}'])[0]); } catch (e) { return null; }
}
const clean = (t, n) => String(t || '').replace(/\s+/g, ' ').trim().slice(0, n);

// The request is drawn as written: this step only translates it (and keeps real people and real events out).
async function translate(want) {
  const o = await llm(`Translate this picture request into one English prompt for an image model.
REQUEST: ${want}
Rules:
- Keep exactly what the request says: every subject, number, colour, place type, mood, viewpoint and style. Do not add, drop, embellish or reinterpret anything. A short request gives a short prompt. If it is already English, return it unchanged.
- Only exception: a specific real person (politician, monk, royal, celebrity, any named individual) becomes an anonymous person seen from behind, and a specific real news event becomes a generic scene. No nudity, gore or graphic violence.
Return JSON only: {"prompt": "..."}`, null, 0.1);
  return clean(o && o.prompt, 600);
}

const queue = async () => { const q = await H.requestJson(COMFY + '/queue', { timeout: 8000 }); return [...(q.queue_running || []), ...(q.queue_pending || [])].map((x) => x[1]); };
const memFree = () => Math.round(+(fs.readFileSync('/proc/meminfo', 'utf8').match(/MemAvailable:\s+(\d+)/) || [0, 0])[1] / 1024);
const nap = (ms) => new Promise((r) => setTimeout(r, ms));
// The machine cannot hold Ollama's model and ComfyUI's models at once: wait for ComfyUI, unload it, then check memory. → null when ready
async function room() {
  const clip = () => H.listJobs().some((x) => x.status === 'running');                  // the clip worker owns the graphics card
  if (clip()) return { busy: 'clip' };
  let q; try { q = await queue(); } catch (e) { return { error: 'offline' }; }
  for (let i = 0; i < 5 && q.length; i++) { await nap(3000); q = await queue(); }
  if (q.length) return { busy: 'queue' };
  if (clip()) return { busy: 'clip' };
  await H.gpuFree([COMFY]); await H.freeClones(10000);
  for (let i = 0; i < 5 && memFree() < 9000; i++) await nap(1500);
  return memFree() < 9000 ? { busy: 'queue' } : null;
}

async function start(b) {
  const want = String(b.want || '').replace(/\s+/g, ' ').trim().slice(0, 500);
  const style = STYLES[b.style] ? b.style : 'none', shape = SHAPES[b.shape] ? b.shape : 'web', n = Math.max(1, Math.min(4, parseInt(b.n, 10) || 1));
  if (want.length < 3) return { error: 'empty' };
  const wait = await room(); if (wait) return wait;
  const scene = await translate(want);
  if (scene.length < 3) return { error: 'llm' };                                        // never drawn without the rules above
  const scenes = Array(n).fill(scene);                                                  // same prompt, another seed
  const pids = [];
  for (const s of scenes) {
    const r = await H.requestJson(COMFY + '/prompt', { method: 'POST', timeout: 30000, body: { prompt: graph(s, style, shape, Math.floor(Math.random() * 1e15)), client_id: CLIENT } });
    if (!r.prompt_id) return { error: 'draw' };
    pids.push(r.prompt_id);
  }
  return { pids, scenes };
}

// The request on its own, without the photo: a person who happens to be in the picture must not change this answer.
const ruleAsk = (want) => `An editor asks for one change to a photo. You see only the words of the request (Thai or English), not the photo.
REQUEST: ${want}
Answer from the words alone:
- "about_person": true only if a person (or a person's body, face, hair or worn clothes) is what gets added, removed or changed. false if the request is about a thing, an animal, a plant, the background or the colours, also when it mentions a person only to say where the thing is. Words like "this", "it", "นี้", "อันนี้", "สิ่งนี้", "ตรงนี้" mean an object, so false.
- "real_place_or_event": true if it asks to put in a named real place, building, brand, logo, flag or organisation, or to make it look like a news event happened (fire, explosion, flood, crash, crowd, protest, damage, police, soldiers). Removing such a thing is false.
- "unsafe": true if it asks for nudity, a weapon (gun, knife, bomb, bullet), drugs, blood, injury or death.
Return JSON only: {"about_person":false,"real_place_or_event":false,"unsafe":false}`;
// The marked area on its own. Asked twice in different words: one doubtful "person" is not enough to refuse.
const LOOK = `Look at this picture and say what is really in it.
- "things": up to 6 short names of what you see, most visible first.
- "humans": how many living human beings (or parts of their bodies) you can actually see. Animals, statues, dolls, mannequins, drawings, empty clothes, cars and empty places are not humans. 0 if there are none.
Return JSON only: {"things":[],"humans":0}`;
const LOOK2 = `Is a real living human, or a part of one (hand, leg, back, hair, a small figure in the distance), visible in this picture? A statue, doll, mannequin, drawing, animal, hanging clothes, shadow, plant or furniture is not a human.
Return JSON only: {"what_looks_most_like_a_human":"","human":true or false}`;

// What to change, decided by the vision model from the request and a look at the photo.
const planAsk = (want) => `You plan one edit of a photo for a Thai news website. Look at the photo and the request.
REQUEST (Thai or English): ${want}
Answer every field:
- "unsafe": true for nudity, weapons, drugs, blood, injury or death.
- "op": "tone" = only colours, light, contrast, black and white, warmth, colour mood; "background" = replace what is behind the main subject; "object" = add, remove, replace, recolour or move things; "other" = not an edit.
- "prompt": for "background" a short English description of the new background scene only; for "object" one clear English instruction that names the thing and where it is, then "Keep everything else exactly the same."
- "tone": for "tone" only, numbers from -100 to 100 (0 = no change): brightness, contrast, saturation, warmth (+ orange, - blue), tint (+ magenta, - green), shadows, highlights, fade. saturation -100 = black and white. Typical strength 15-45.
Return JSON only: {"unsafe":false,"op":"","prompt":"","tone":{"brightness":0,"contrast":0,"saturation":0,"warmth":0,"tint":0,"shadows":0,"highlights":0,"fade":0}}`;

function editGraph(name, w, h, prompt) {
  const g = {
    1: { class_type: 'UNETLoader', inputs: { unet_name: EDIT.unet, weight_dtype: 'default' } },
    2: { class_type: 'CLIPLoader', inputs: { clip_name: EDIT.clip, type: 'flux2', device: 'default' } },
    3: { class_type: 'VAELoader', inputs: { vae_name: EDIT.vae } },
    4: { class_type: 'LoadImage', inputs: { image: name + ' [temp]' } },
    5: { class_type: 'VAEEncode', inputs: { pixels: ['4', 0], vae: ['3', 0] } },
    6: { class_type: 'CLIPTextEncode', inputs: { text: prompt, clip: ['2', 0] } },
    8: { class_type: 'ConditioningZeroOut', inputs: { conditioning: ['6', 0] } },
    9: { class_type: 'ReferenceLatent', inputs: { conditioning: ['6', 0], latent: ['5', 0] } },
    10: { class_type: 'ReferenceLatent', inputs: { conditioning: ['8', 0], latent: ['5', 0] } },
    11: { class_type: 'CFGGuider', inputs: { model: ['1', 0], positive: ['9', 0], negative: ['10', 0], cfg: 1 } },
    12: { class_type: 'KSamplerSelect', inputs: { sampler_name: 'euler' } },
    13: { class_type: 'Flux2Scheduler', inputs: { steps: 4, width: w, height: h } },
    14: { class_type: 'RandomNoise', inputs: { noise_seed: Math.floor(Math.random() * 1e15) } },
    15: { class_type: 'EmptyFlux2LatentImage', inputs: { width: w, height: h, batch_size: 1 } },
    16: { class_type: 'SamplerCustomAdvanced', inputs: { noise: ['14', 0], guider: ['11', 0], sampler: ['12', 0], sigmas: ['13', 0], latent_image: ['15', 0] } },
    17: { class_type: 'VAEDecode', inputs: { samples: ['16', 0], vae: ['3', 0] } },
  };
  g[7] = { class_type: 'PreviewImage', inputs: { images: ['17', 0] } };
  return g;
}
function jpegSize(b) { for (let i = 2; i + 9 < b.length;) { if (b[i] !== 0xFF) return null; const m = b[i + 1], l = b.readUInt16BE(i + 2); if (m >= 0xC0 && m <= 0xC3) return { h: b.readUInt16BE(i + 5), w: b.readUInt16BE(i + 7) }; i += 2 + l; } return null; }

async function edit(b) {
  const want = clean(b.want, 500), shape = SHAPES[b.shape] ? b.shape : 'web';
  if (want.length < 3) return { error: 'empty' };
  const buf = Buffer.from(String(b.image || ''), 'base64'), size = buf[0] === 0xFF && buf[1] === 0xD8 ? jpegSize(buf) : null;
  if (!size || size.w * size.h > 2.2e6 || size.w % 16 || size.h % 16 || buf.length > 6e6) return { error: 'image' };
  const wait = await room(); if (wait) return wait;
  const pic = buf.toString('base64'), look = b.area && /^\/9j\//.test(String(b.look || '')) && b.look.length < 2e6 ? String(b.look) : pic;
  try { return await decide(b, want, shape, buf, size, pic, look); } finally { if (loaded) await unload(); }
}
let loaded = false;
const unload = async () => { loaded = false; await H.requestJson(CFG.OLLAMA_URL + '/api/generate', { method: 'POST', timeout: 20000, body: { model: CFG.OLLAMA_MODEL, keep_alive: 0 } }).catch(() => {}); };
// a person is there only when two differently worded questions agree → true | false | null (no answer)
async function person(img) {
  const a = await llm(LOOK, img, 0.1, true); if (!a || !Number.isFinite(+a.humans)) return null;
  if (!(+a.humans > 0)) return false;
  const c = await llm(LOOK2, img, 0.1, true); return !c || typeof c.human !== 'boolean' ? null : c.human;
}
async function decide(b, want, shape, buf, size, pic, look) {
  loaded = true;
  const q = await llm(ruleAsk(want), null, 0.1, true), p = await llm(planAsk(want), pic, 0.1, true);
  if (!q || typeof q.about_person !== 'boolean' || !p) return { error: 'llm' };
  if (q.unsafe || p.unsafe) return { no: 'unsafe' };
  if (p.op !== 'tone' && q.about_person) return { no: 'person', in: 'ask' };
  if (p.op !== 'tone' && q.real_place_or_event) return { no: 'real' };
  if (!['tone', 'background', 'object'].includes(p.op)) return { no: 'unclear' };
  if (p.op === 'tone') {
    const t = {}; for (const k of ['brightness', 'contrast', 'saturation', 'warmth', 'tint', 'shadows', 'highlights', 'fade']) t[k] = Math.max(-100, Math.min(100, Math.round(+(p.tone || {})[k] || 0)));
    return Object.values(t).some(Boolean) ? { op: 'tone', tone: t } : { error: 'llm' };
  }
  let text = clean(p.prompt, 600); if (text.length < 5) return { error: 'llm' };
  if (p.op === 'object') {                                                              // the model often forgets the last sentence; an added thing must fit inside the marked area
    text = text.replace(/\s*keep everything else[^.]*\.?/gi, '').replace(/[.\s]*$/, '. ');
    text += (b.area && b.add ? 'Place it in the middle of the picture, whole and not cut off by the edges. ' : '') + 'Keep everything else exactly the same.';
  }
  if (p.op === 'background') {
    await unload();
    const r = await H.requestJson(COMFY + '/prompt', { method: 'POST', timeout: 30000, body: { prompt: graph(text + ', empty scene, no people', 'photo', shape === 'fb' ? 'port' : shape, Math.floor(Math.random() * 1e15)), client_id: CLIENT } });
    return r.prompt_id ? { op: 'background', pids: [r.prompt_id], scenes: [text] } : { error: 'draw' };
  }
  const has = async (d, f) => ((await H.requestJson(COMFY + '/models/' + d, { timeout: 8000 })) || []).includes(f);
  if (!(await has('diffusion_models', EDIT.unet)) || !(await has('text_encoders', EDIT.clip)) || !(await has('vae', EDIT.vae))) return { error: 'nomodel' };
  const who = await person(look); await unload();                                       // people are never redrawn
  if (who === null) return { error: 'llm' };
  if (who) return b.area ? { no: 'person', in: 'area' } : { need: 'area' };
  const name = 'news-cover-' + Math.random().toString(36).slice(2, 12) + '.jpg';       // temp folder: ComfyUI clears it on restart
  const mp = H.multipart({ overwrite: 'true', type: 'temp' }, [{ name: 'image', filename: name, contentType: 'image/jpeg', data: buf }]);
  await H.requestJson(COMFY + '/upload/image', { method: 'POST', body: mp.body, headers: { 'Content-Type': mp.contentType }, timeout: 60000 });
  const r = await H.requestJson(COMFY + '/prompt', { method: 'POST', timeout: 30000, body: { prompt: editGraph(name, size.w, size.h, text), client_id: CLIENT } });
  return r.prompt_id ? { op: 'object', pids: [r.prompt_id], scenes: [text] } : { error: 'draw' };
}

async function get(b) {
  const pid = String(b.pid || '');
  if (!/^[0-9a-f-]{36}$/.test(pid)) return { error: 'gone' };
  const rec = (await H.requestJson(COMFY + '/history/' + pid, { timeout: 15000 }))[pid];
  if (!rec) { const q = await queue(), i = q.indexOf(pid); return i < 0 ? { error: 'gone' } : { wait: true, ahead: i }; }
  if (((rec.prompt || [])[3] || {}).client_id !== CLIENT) return { error: 'gone' };     // only pictures made for the cover app
  const im = (((rec.outputs || {})['7'] || {}).images || [])[0];
  if (!im) return { error: 'draw' };
  const r = await H.requestOk(COMFY + '/view?filename=' + encodeURIComponent(im.filename) + '&subfolder=' + encodeURIComponent(im.subfolder || '') + '&type=' + encodeURIComponent(im.type || 'temp') + '&preview=' + encodeURIComponent('jpeg;94'), { timeout: 60000 });
  return { image: r.body.toString('base64') };
}

const req = $input.first().json, b = req.body || {};
let out;
if ((req.headers || {}).origin !== ORIGIN) out = { error: 'origin' };                   // only the cover app's own page
else try { out = b.a === 'start' ? await start(b) : b.a === 'edit' ? await edit(b) : b.a === 'get' ? await get(b) : { error: 'gone' }; } catch (e) { out = { error: 'server', detail: String((e && e.message) || e).slice(0, 200) }; }
return [{ json: out }];
