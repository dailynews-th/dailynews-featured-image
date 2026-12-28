// News Cover · how many AI pictures an hour. The web address is public, so this keeps strangers from using up the graphics card.
// The same code sits in two nodes: "Within the limit?" (before the work) and "Count" (after it: only work that really started is counted).
// Copy kept in the repo: n8n/ai-limit.js. The numbers to change are in MAX. If the file cannot be read or written, nobody is stopped.
const MAX = { one: 100, all: 160, day: 800 };      // pictures: one address per hour · everyone per hour · everyone per 24 hours
const fs = require('fs'), FILE = '/data/video/news-cover-use.json', HOUR = 36e5, now = Date.now();
const req = $('POST /news-cover/ai').first().json, b = req.body || {}, h = req.headers || {}, it = $input.first().json;
const ip = String(h['cf-connecting-ip'] || h['x-real-ip'] || String(h['x-forwarded-for'] || '').split(',').pop() || '').trim();
let who = 2166136261; for (const c of 'news-cover' + ip) who = Math.imul(who ^ c.charCodeAt(0), 16777619) >>> 0;      // a number, so no address is written down
let use = []; try { use = JSON.parse(fs.readFileSync(FILE, 'utf8')).filter((x) => now - x[0] < 24 * HOUR); } catch (e) {}
const work = b.a === 'start' || b.a === 'edit', n = b.a === 'start' ? Math.max(1, Math.min(4, parseInt(b.n, 10) || 1)) : 1;
if (it === req || it.body) {                                                              // before the work
  const sum = (l) => l.reduce((a, x) => a + x[2], 0), last = use.filter((x) => now - x[0] < HOUR), mine = last.filter((x) => x[1] === who);
  const used = { one: sum(mine), all: sum(last), day: sum(use) };
  const over = used.one + n > MAX.one ? mine : used.all + n > MAX.all ? last : used.day + n > MAX.day ? use : null;
  if (work && over) return [{ json: { error: 'limit', min: Math.max(1, Math.ceil(((over === use ? 24 : 1) * HOUR - (now - over[0][0])) / 6e4)) } }];
  return [{ json: { ...req, used } }];
}
if (work && (it.pids || it.op || it.no || it.need)) {                                     // after it: "busy" and errors are free
  use.push([now, who, it.pids ? it.pids.length : 1]);
  try { fs.writeFileSync(FILE + '.tmp', JSON.stringify(use)); fs.renameSync(FILE + '.tmp', FILE); } catch (e) {}
}
return [{ json: it }];
