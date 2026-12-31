#!/usr/bin/env node
// Headless screen regression check for the viewer, driven over CDP (Node 22 built-ins only, no packages).
// Runs the deterministic `--demo` world on a free port with a temp HOME/MAILBOX_DIR and a separate headless
// Chrome with a temp profile. ⚠Never touches the live viewer (config `port`, 8799 by default) or the user's Chrome profile.
//
//   node scripts/screen_check.mjs             compare against scripts/screen_baseline/*.json (exit 0/1)
//   node scripts/screen_check.mjs --update    rewrite the baseline
//   node scripts/screen_check.mjs --selftest  inject a 500, a JS exception and a text change; exit 0 only if all are caught
//   node scripts/screen_check.mjs --strict    tolerance 0: any changed text line fails (wording/translation migrations)
//
// FAIL on: JS exception, console error, HTTP >= 400, horizontal overflow, a SOFT_ERRS tag not in the baseline,
// a hidden/clipped/covered focus stop in the first TAB_STOPS Tab presses of each tab,
// or a masked-text snapshot diff beyond tolerance. Digits and time units are masked so demo clock drift is ignored.
// Also FAIL (compare runs) if one cold load of `/` at 1100 en takes > FIRST_SCREEN_MS to the first-render marker.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import net from 'node:net';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const BASE_DIR = path.join(ROOT, 'scripts', 'screen_baseline');
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
// ⚠Only a path is checked: a bare command name is looked up on PATH by the shell that starts it.
if (CHROME.includes('/') && !fs.existsSync(CHROME)) { console.error(`Chrome not found at ${CHROME}; set CHROME=<path>`); process.exit(2); }
const PY = '/usr/bin/python3';   // same interpreter launchd uses (3.9)
const WIDTHS = [900, 1100, 1440, 1920];   // design base is 1920; narrower widths must wrap or collapse
const LANGS = ['ko', 'en'];
const HEIGHT = 900;
// «Changes» layer tree (49d/63b): rows in document order must never overlap; project rows below the column, file count, file-box height,
// and the empty space left inside the open group (it must end at its content).
const OVCP_MEASURE = `(() => { const l = document.querySelector('.ovcp .ovcpl'), lb = l.getBoundingClientRect().bottom, R = e => e.getBoundingClientRect();
  const els = [...l.querySelectorAll('.ovcpj,.ovcps,.ovcpeh,.ovcpfl')], js = [...l.querySelectorAll('.ovcpj')], g = l.querySelector('.ovcpjg.fx'), fl = l.querySelector('.ovcpfl');
  return { n: l.querySelectorAll('.ovcpj:not(.wt)').length, below: js.filter(j => R(j).bottom > lb + 0.5).length, files: l.querySelectorAll('.ovcpfl .ovcpi').length,
    overlap: els.filter((e, i) => i && R(e).top < R(els[i - 1]).bottom - 0.5).length, flh: fl ? Math.round(R(fl).height) : -1,
    gap: g && g.lastElementChild ? Math.round(R(g).bottom - R(g.lastElementChild).bottom) : 0 }; })()`;
// A real-sized index the demo lacks: 15 projects (p10..p14 = worktrees of one main -> 11 top-level rows), 20 sessions in p0,
// 24 restored files under the selected session (never auto-picked: no diff fetched for the fake root).
const ovcpFake = (sid, root) => `(() => { const ps = [];
  for (let i = 0; i < 15; i++) ps.push(Object.assign({ root: '/fake/p' + i, proj: 'project-' + i, t: 2e9 - i, n: 24, sessions: Array.from({ length: i ? 2 : 20 }, (_, j) => ({ sid: 'fakesess-' + i + '-' + j, t: 2e9 - i - j, n: 24, top: 'f.txt' })) },
    i >= 10 ? { main: '/fake/m', mproj: 'repo' } : {}));
  OVCP.ix = { ok: true, partial: false, projects: ps }; OVCP.ixAt = Date.now() + 1e9;
  ovcpSel('${sid}', '', '${root}', true);
  OVCP.d = { ok: true, partial: false, repos: [{ root: '${root}', proj: 'p', base: '', kind: 'head', files: Array.from({ length: 24 }, (_, k) => ({ rel: 'dir/file-' + k + '.txt', st: 'M', add: 0, del: 0, same: true, t: 1 })) }] };
  OVCP.at = Date.now(); ovPaint(); const r = ${OVCP_MEASURE}; OVCP.ix = null; OVCP.ixAt = 0; return r; })()`;
const OVCP_FAKE = ovcpFake('fakesess-0-0', '/fake/p0'), OVCP_FAKE_WT = ovcpFake('fakesess-12-0', '/fake/p12');
const DEADLINE_MS = 85000;
const CONCURRENCY = 3;
// Parts of a view that come from their own requests: [page expression, true once the page itself has drawn them; what is missing otherwise].
// ⚠Only read here, never paint for the page or move the pointer: a reply the page does not draw is a defect to report.
// ⚠Read the page's own state or drawn node, never a request count: a tab reuses replies that another tab already fetched.
const NODE = sel => `!!document.querySelector(${JSON.stringify(sel)})`;
const IDLE = o => `Object.values(${o}).every(c => c && c.at && !c.busy)`;
const RAIL_IN = q => `(${q}).filter((r, i, a) => r && r.ck && a.findIndex(x => x && x.ck === r.ck) === i).slice(0, TLG_MAX_REPOS).every(r => (tlgC[r.ck] || {}).d)`;
const OV_PS = 'ovRepos(ovLive(SESS))';
const DRAWN = {
  ov: [['!!ovVdData()', 'verdict lines (/api/session/verdict)'],
    [`${OV_PS}.length > 0 && ${OV_PS}.every(p => FD.cache[p])`, 'findings (/api/findings)'],
    [`${OV_PS}.every(p => ARCH.cache[p])`, 'map and security badges (/api/arch)'],
    [`tlgRailRepos(ovgSess()).length > 0 && ${RAIL_IN('tlgRailRepos(ovgSess())')}`, '«Changes» box (/api/git/diff)'],
    ['!!OVCP.ix', '«N files» counts (/api/session/changes)'],
    [`${IDLE('VISIT_DEFS')} && ${IDLE('PLEV')}`, 'run verdicts or gate lines (/api/pipelines, /api/harness/evidence)'],
    // Some of these replies repaint only with the next state poll (2.5 s)
    [`document.getElementById('feed')._sh === ovHtml()`, 'a repaint with the replies above']],
  pipe: [[NODE('.plw .plst'), '«Get started» (/api/diag)'], [NODE('.plw [data-plevred]'), 'red-check counts (/api/pipelines/eval)'],
    [NODE('.plw .plev'), 'gate lines (/api/harness/evidence)'], [`!!HC && (!${NODE('.plw [data-hcw]')} || ${NODE('.plw .hcr')})`, 'hook notices (/api/hooks/connect)'], [NODE('.plw .plrec'), 'usual steps (/api/pipelines/recs)']],
  struct: [[`!!strOn[0] && !!ARCH.cache[strOn[0]] && document.getElementById('feed')._arj === ARCH.cache[strOn[0]]`, 'module map (/api/arch)']],
  // ⚠tlgTarget and tlgRailRepos answer from the rows already drawn: without tlCurRows they are true before /api/agents/timeline
  time: [['tlCurRows.length > 0', 'rows (/api/agents/timeline)'],
    [`tlCurRows.length > 0 && !!tlgTarget() && ${RAIL_IN('[tlgTarget()].concat(tlgTarget().mine, tlgRailRepos())')}`, '«Changes» rail (/api/git/diff)'],
    [`(() => { const b = document.getElementById('tlgrb'), t = document.createElement('div'); if (b) t.innerHTML = tlgRailBody(); return !b || b.textContent === t.textContent; })()`, 'a repaint of the «Changes» rail'],
    [NODE('#feed .tlpls.pl-wait'), 'stages not started yet (/api/pipelines)'], [`${IDLE('PLEV')} && !Object.keys(TLPL_EVW).length && !TLPL_RP && ${NODE('#feed .plev')}`, 'gate lines (/api/harness/evidence)']],
  tools: [[NODE('.tvw .hnvdl'), 'tool list or «Check results» (/api/tools, /api/harness)'], [NODE('.tvw .hnnx'), '«Next step» (/api/verdict-guide)']],
  br: [[NODE('#feed .brr'), 'branch list (/api/branches)'], [NODE('#feed .brr .brlk'), 'session tags of commits (/api/git/links)']],
  token: [['!!(BURN && !BURN_BUSY)', '5h limit (/api/quota/burn)'], [NODE('#feed .brep'), 'token report (/api/wkuse)'], [NODE('#feed .brep .rgw'), 'period totals (/api/wkuse?range)']],
  hist: [[NODE('#feed .hsr'), 'session list (/api/history)']],
  retro: [[NODE('#feed .rtg'), 'cards (/api/retro)']],
};
// ⚠Answered, not ok: a refused burn body is a legitimate state; a projection in it must also be on the status bar.
const POP_BURN = [`!!BURN && !BURN_BUSY && (!(BURN.ok && BURN.proj && BURN.proj.pct != null) || ${NODE('#sbar .sbd2')})`, 'quota in the status bar (/api/quota/burn)'];
const POP_LOG = url => [`!!(agentData && agentData.ok) && ${NODE('#wkmb .aghd')}`, `work log (${url})`];
const POP_STAGES = [NODE('#wkmb .wplw .tlpls.pl-wait'), 'stages not started yet (/api/pipelines)'];
const DRAWN_POP = {
  diff: [POP_BURN, [NODE('#dbody .dfi'), 'changed files (/api/git/diff)']],
  work: [POP_BURN, POP_LOG('/api/agent/work'), POP_STAGES, [`[...document.querySelectorAll('#wkmb .wtl')].some(e => e.textContent === wkLab(agentData.type))`, 'agent name on the tab (/api/agent/work)']],
  // The context line is fetched lazily (35d-ctxsrc.js); left collapsed
  sess: [POP_BURN, POP_LOG('/api/session/work'), POP_STAGES, [NODE('details.ctxs'), 'context line (/api/session/context)']],
};
const DRAWN_MS = 6000;
const FIRST_SCREEN_MS = 2000;   // budget: cold navigation to `/` until the first-render marker (1100 en)
const args = new Set(process.argv.slice(2));
const UPDATE = args.has('--update');
const SELFTEST = args.has('--selftest');
const VERBOSE = args.has('--verbose');   // also print diffs that stayed within tolerance
const STRICT = args.has('--strict');
// Headless Chrome reports navigator.webdriver ⇒ hide the automation banner (98c) so it never enters the baseline.
const noBar = u => u + (u.includes('?') ? '&' : '?') + 'autobar=0&nosave=1';   // nosave: automation never writes prefs (app-head.js UIS)

const T0 = Date.now();
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'screen-check-'));
const SHOTS = path.join(TMP, 'shots');
// A SIGKILLed run skips cleanup(); drop its chrome/home dirs (>10 min old) on the next run. Shots stay.
for (const n of fs.readdirSync(os.tmpdir())) {
  if (!n.startsWith('screen-check-')) continue;
  for (const d of ['chrome', 'home']) {
    const f = path.join(os.tmpdir(), n, d);
    try { if (Date.now() - fs.statSync(f).mtimeMs > 600000) fs.rmSync(f, { recursive: true, force: true }); } catch {}
  }
}
fs.mkdirSync(SHOTS);
const procs = [];
let cleaned = false;
function cleanup() {
  if (cleaned) return;
  cleaned = true;
  for (const p of procs) {
    try { process.kill(-p.pid, 'SIGKILL'); } catch { try { p.kill('SIGKILL'); } catch {} }
  }
  for (const d of ['chrome', 'home']) {
    try { fs.rmSync(path.join(TMP, d), { recursive: true, force: true }); } catch {}
  }
}
process.on('exit', cleanup);
for (const s of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(s, () => { cleanup(); process.exit(130); });
process.on('uncaughtException', e => { console.error('screen_check: ' + (e && e.stack || e)); cleanup(); process.exit(1); });
process.on('unhandledRejection', e => { console.error('screen_check: ' + (e && e.stack || e)); cleanup(); process.exit(1); });

const sleep = ms => new Promise(r => setTimeout(r, ms));
function freePort() {
  return new Promise((res, rej) => {
    const s = net.createServer();
    s.on('error', rej);
    s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => res(p)); });
  });
}
async function until(fn, ms, what) {
  const end = Date.now() + ms;
  for (;;) {
    try { const v = await fn(); if (v) return v; } catch {}
    if (Date.now() > end) throw new Error('timeout waiting for ' + what);
    await sleep(100);
  }
}

// ---- processes -------------------------------------------------------------
let bootMs = 0;
async function startDemo() {
  const port = await freePort();
  const home = path.join(TMP, 'home');
  fs.mkdirSync(path.join(home, 'data'), { recursive: true });
  // ⚠ SIGKILL/OOM of this node process skips every handler above ⇒ the child also exits on stdin EOF (pipe closes when node dies).
  const watchdog = 'import os,sys,threading,runpy\n'
    + 'threading.Thread(target=lambda: (sys.stdin.buffer.read(), os._exit(0)), daemon=True).start()\n'
    + 'sys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name="__main__")\n';
  const p = spawn(PY, ['-c', watchdog, path.join(ROOT, 'chat_server.py'), '--demo', '--no-open', '--port', String(port)], {
    cwd: ROOT, detached: true, stdio: ['pipe', 'ignore', 'pipe'],
    env: { ...process.env, HOME: home, MAILBOX_DIR: path.join(home, 'data') },
  });
  procs.push(p);
  let err = '';
  p.stderr.on('data', d => { err += d; });
  const base = 'http://127.0.0.1:' + port;
  const t = Date.now();
  await until(async () => (await fetch(base + '/api/state')).ok, 15000, 'demo server (' + err.trim().slice(-300) + ')');
  bootMs = Date.now() - t;   // spawn -> first /api/state 200; reported only (machine-dependent)
  return base;
}
async function startChrome() {
  const udd = path.join(TMP, 'chrome');
  fs.mkdirSync(udd);
  // ⚠ same SIGKILL gap as the demo ⇒ sh holds the stdin pipe; on EOF (node died) it SIGKILLs its own group (chrome + helpers).
  const p = spawn('/bin/sh', ['-c', '"$0" "$@" & cat >/dev/null; kill -9 0', CHROME, '--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + udd,
    '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-sync',
    '--disable-background-networking', '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows', '--hide-scrollbars', '--mute-audio', 'about:blank'],
    { detached: true, stdio: ['pipe', 'ignore', 'ignore'] });
  procs.push(p);
  const f = path.join(udd, 'DevToolsActivePort');
  const txt = await until(() => fs.existsSync(f) && fs.readFileSync(f, 'utf8').includes('\n') && fs.readFileSync(f, 'utf8'), 15000, 'chrome');
  const [port, wsPath] = txt.trim().split('\n');
  return 'ws://127.0.0.1:' + port + wsPath;
}

// ---- CDP over one browser websocket, flat sessions ---------------------------
class CDP {
  constructor(url) { this.url = url; this.id = 0; this.wait = new Map(); this.listeners = new Map(); }
  open() {
    return new Promise((res, rej) => {
      this.ws = new WebSocket(this.url);
      this.ws.onopen = () => res();
      this.ws.onerror = e => rej(new Error('cdp ws error'));
      this.ws.onmessage = ev => {
        const m = JSON.parse(ev.data);
        if (m.id && this.wait.has(m.id)) {
          const { res, rej, method } = this.wait.get(m.id); this.wait.delete(m.id);
          m.error ? rej(new Error(method + ': ' + m.error.message)) : res(m.result);
        } else if (m.method) {
          const l = this.listeners.get(m.sessionId || '');
          if (l) l(m.method, m.params);
        }
      };
    });
  }
  send(method, params = {}, sessionId) {
    const id = ++this.id;
    const msg = { id, method, params };
    if (sessionId) msg.sessionId = sessionId;
    return new Promise((res, rej) => { this.wait.set(id, { res, rej, method }); this.ws.send(JSON.stringify(msg)); });
  }
  close() { try { this.ws.close(); } catch {} }
}

// ---- text normalisation / diff ---------------------------------------------
const KO_UNIT = /#\s*(초|분|시간|일|주|개월|달|년)/g;
const EN_UNIT = /#\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|s|m|h|d|w|mo|y)\b/gi;
const WEEKDAY = /\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\b|[월화수목금토일]요일|\((월|화|수|목|금|토|일)\)/g;
const MONTH = /\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b/g;
function norm(text) {
  return String(text || '').split('\n').map(l => l
    .replace(/\d+/g, '#').replace(/#(?:[#.,:/\-]#)+/g, '#')
    // ⚠ bare ko weekday after a date: labels follow the real clock, demo values are seeded by day index; must run before KO_UNIT (Sunday char = day unit)
    .replace(/#\s+[월화수목금토일](?=\s)/g, '# <wd>')
    .replace(KO_UNIT,'#t').replace(EN_UNIT, '#t').replace(/#t(\s*#t)+/g, '#t')
    .replace(WEEKDAY, '<wd>').replace(MONTH, '<mon>').replace(/\b[AP]M\b|오전|오후/g, '<ap>')
    .replace(/\s+/g, ' ').trim()).filter(Boolean);
}
// LCS line diff -> list of {op:'-'|'+', line}
function diffLines(a, b) {
  const n = a.length, m = b.length;
  if (n * m > 4e6) return a.join('\n') === b.join('\n') ? [] : [{ op: '!', line: 'region too large to diff (' + n + 'x' + m + ')' }];
  const dp = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
    dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const out = []; let i = 0, j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) { i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]) out.push({ op: '-', line: a[i++] });
    else out.push({ op: '+', line: b[j++] });
  }
  while (i < n) out.push({ op: '-', line: a[i++] });
  while (j < m) out.push({ op: '+', line: b[j++] });
  return out;
}
// Tolerance: a region may change up to max(2, 3%) lines (drift in demo ages crossing a unit boundary, etc.)
const tol = n => STRICT ? 0 : Math.max(2, Math.ceil(n * 0.03));
// Attention regions hold one line per item: a dropped item is one line, so the default tolerance would let it pass.
const EXACT = new Set(['attn', 'rattn']);
const tolOf = (r, n) => EXACT.has(r) ? 0 : tol(n);
// ⚠Timeline axis labels follow the wall clock (which hours/dates fall in the window, en «# <ap>» vs ko «#»);
// the demo server builds data from its own now, so freezing only the page clock would misplace bars ⇒ drop bare tick lines on both sides.
const AXIS_LINE = /^#(?: <ap>)?$/;
const cmpLines = (r, xs) => r === 'tab:time' ? xs.filter(l => !AXIS_LINE.test(l)) : xs;

// ---- page probing ----------------------------------------------------------
const JS_SNAP = `(() => {
  const t = s => { const e = document.querySelector(s); return e ? e.innerText : ''; };
  // One line per child: a closed drawer renders nothing (innerText is ''), and rail pills sit on one visual line.
  const rows = s => { const e = document.querySelector(s); return !e ? '' : [...e.children].map(c => c.textContent.trim()).filter(Boolean).join('\\n'); };
  const vis = [...document.querySelectorAll('#tbar > .tbs')].filter(x => !x.hidden).map(x => x.innerText).join('\\n');
  const se = (typeof SOFT_ERRS === 'object' && SOFT_ERRS) ? Object.keys(SOFT_ERRS).sort() : [];
  const sw = document.scrollingElement ? document.scrollingElement.scrollWidth : 0;
  return JSON.stringify({ kn: !!document.querySelector('#kn,.kni'), sbar: t('#sbar'), tabs: t('#mvw'), feed: t('#feed'), attn: rows('#attn'), rattn: rows('#rattnl'), tbar: vis, body: document.body ? document.body.innerText : '',
    soft: se, sw, iw: innerWidth });
})()`;

// Keyboard walk: is document.activeElement really visible? null = nothing focused; else {d: tag.class, r: reason or ''}.
// ⚠Browsers ignore sticky headers when scrolling a focused element into view, so "focused" never implies "visible".
const JS_FOCUS = `(() => {
  const el = document.activeElement;
  if (!el || el === document.body || el === document.documentElement) return null;
  const cls = typeof el.className === 'string' ? el.className : (el.className && el.className.baseVal) || '';
  const d = el.tagName.toLowerCase() + (cls ? '.' + cls.trim().split(/\\s+/).join('.') : '');
  const res = r => ({ d, r });
  const svg = el instanceof SVGElement && !(el instanceof SVGSVGElement);
  const b = el.getBoundingClientRect();
  // a straight SVG line has a zero-height (or zero-width) box but still paints its stroke
  if (!(svg ? b.width > 0 || b.height > 0 : b.width > 0 && b.height > 0)) return res('zero box');
  for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
    const cs = getComputedStyle(n);
    if (n.hidden || n.inert || cs.display === 'none' || cs.visibility === 'hidden') return res('hidden ancestor ' + n.tagName.toLowerCase() + (n.id ? '#' + n.id : ''));
  }
  let c = { l: Math.max(0, b.left), t: Math.max(0, b.top), r: Math.min(innerWidth, b.right), b: Math.min(innerHeight, b.bottom) };
  for (let n = el.parentElement; n && n !== document.documentElement; n = n.parentElement) {
    const cs = getComputedStyle(n);
    if (cs.overflowX === 'visible' && cs.overflowY === 'visible') continue;
    const q = n.getBoundingClientRect(), l = q.left + n.clientLeft, t = q.top + n.clientTop;
    c = { l: Math.max(c.l, l), t: Math.max(c.t, t), r: Math.min(c.r, l + n.clientWidth), b: Math.min(c.b, t + n.clientHeight) };
  }
  if (!(svg ? c.r >= c.l && c.b >= c.t : c.r > c.l && c.b > c.t)) return res('clipped out of view');
  const inC = p => p.x >= c.l - 1 && p.x <= c.r + 1 && p.y >= c.t - 1 && p.y <= c.b + 1;   // path points lie on the box edge
  let pts;
  const geo = !svg ? null : el instanceof SVGGeometryElement ? el : (el instanceof SVGGElement ? el.querySelector('path,rect,polygon,circle,ellipse,line,polyline') : null);
  if (geo && geo.getTotalLength && geo.getScreenCTM()) {
    const L = geo.getTotalLength(), m = geo.getScreenCTM();
    pts = [.1, .3, .5, .7, .9].map(f => { const p = geo.getPointAtLength(L * f); return { x: m.a * p.x + m.c * p.y + m.e, y: m.b * p.x + m.d * p.y + m.f }; });
  } else {
    const w = c.r - c.l, h = c.b - c.t, ix = w * .15, iy = h * .15;
    pts = [{ x: c.l + w / 2, y: c.t + h / 2 }, { x: c.l + ix, y: c.t + iy }, { x: c.r - ix, y: c.t + iy }, { x: c.l + ix, y: c.b - iy }, { x: c.r - ix, y: c.b - iy }];
  }
  pts = pts.filter(inC);
  if (!pts.length) return res('clipped out of view');
  let top = null;
  for (const p of pts) {
    const h = document.elementFromPoint(p.x, p.y);
    // ⚠SVG: a sibling drawn over the same line (hit path under its visible copy) is not an occluder; HTML on top is
    if (h && (h === el || el.contains(h) || (svg && el.ownerSVGElement && el.ownerSVGElement.contains(h)))) return res('');
    if (h && !top) top = h;
  }
  return res('covered by ' + (top ? top.tagName.toLowerCase() + (top.id ? '#' + top.id : '') + (typeof top.className === 'string' && top.className ? '.' + top.className.trim().split(/\\s+/)[0] : '') : 'nothing'));
})()`;
const TAB_STOPS = 30;

const pinPrefs = lang => `try{const P={mbLang:${JSON.stringify(lang)},mbTone:'black'};let u=Object.assign({},P);`
    + `Object.defineProperty(window,'__UIP',{configurable:true,get(){return u;},set(v){u=Object.assign({},v||{},P);}});const f=window.fetch;`
    + `window.fetch=function(a,o){if(o&&o.method==='POST'&&String(a).indexOf('/api/ui-prefs')>=0)return Promise.resolve(new Response('{"ok":true}',{headers:{'Content-Type':'application/json'}}));`
    + `if(/\\/api\\/ui-prefs(\\?|$)/.test(String(a))&&!(o&&o.method==='POST'))return Promise.resolve(new Response(JSON.stringify({rev:window.__UIPREV==null?null:window.__UIPREV,prefs:u}),{headers:{'Content-Type':'application/json'}}));return f.apply(this,arguments);};}catch(e){}`;
const FIRST_RENDER = `document.readyState==='complete' && document.querySelectorAll('#mvw .mvb').length>0 && !!document.querySelector('#sbar') && document.querySelector('#sbar').innerText.trim().length>0`;

// One cold navigation (fresh context, no cache) at 1100 en, timed until the first-render marker; runs before the pool so nothing competes.
async function firstScreen(cdp, base) {
  const { browserContextId } = await cdp.send('Target.createBrowserContext', { disposeOnDetach: true });
  const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank', browserContextId });
  const { sessionId: sid } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
  const S = (m, p) => cdp.send(m, p, sid);
  try {
    await S('Page.enable');
    await S('Emulation.setDeviceMetricsOverride', { width: 1100, height: HEIGHT, deviceScaleFactor: 1, mobile: false });
    await S('Page.addScriptToEvaluateOnNewDocument', { source: pinPrefs('en') });
    const t = Date.now();
    await S('Page.navigate', { url: base + noBar('/') });
    for (;;) {
      const r = await S('Runtime.evaluate', { expression: FIRST_RENDER, returnByValue: true }).catch(() => null);
      if (r && r.result && r.result.value === true) return Date.now() - t;
      if (Date.now() - t > 10000) throw new Error('timeout waiting for first screen (1100-en)');
      await sleep(20);
    }
  } finally {
    await cdp.send('Target.closeTarget', { targetId }).catch(() => {});
    await cdp.send('Target.disposeBrowserContext', { browserContextId }).catch(() => {});
  }
}

async function runCombo(cdp, base, width, lang, pop, inject) {
  const tag = width + '-' + lang;
  const issues = [];   // hard failures
  const { browserContextId } = await cdp.send('Target.createBrowserContext', { disposeOnDetach: true });
  const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank', browserContextId });
  const { sessionId: sid } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
  const S = (m, p) => cdp.send(m, p, sid);
  cdp.listeners.set(sid, (method, p) => {
    if (method === 'Runtime.exceptionThrown') {
      const d = p.exceptionDetails || {};
      issues.push('exception: ' + ((d.exception && d.exception.description) || d.text || '?').split('\n')[0] + (d.url ? ' @' + d.url.replace(base, '') + ':' + d.lineNumber : ''));
    } else if (method === 'Runtime.consoleAPICalled' && (p.type === 'error' || p.type === 'assert')) {
      issues.push('console.error: ' + (p.args || []).map(a => a.value !== undefined ? String(a.value) : (a.description || a.type)).join(' ').slice(0, 200));
    } else if (method === 'Log.entryAdded' && p.entry.level === 'error') {
      if (!/status of \d{3}/.test(p.entry.text)) issues.push('log.error: ' + p.entry.text.slice(0, 200) + (p.entry.url ? ' ' + p.entry.url.replace(base, '') : ''));
    } else if (method === 'Network.responseReceived' && p.response.status >= 400) {
      issues.push('HTTP ' + p.response.status + ' ' + p.response.url.replace(base, ''));
    } else if (method === 'Network.loadingFailed' && !p.canceled) {
      issues.push('net fail: ' + p.errorText);
    } else if (method === 'Fetch.requestPaused') {
      S('Fetch.fulfillRequest', { requestId: p.requestId, responseCode: 500, body: Buffer.from('{"err":"selftest"}').toString('base64'),
        responseHeaders: [{ name: 'Content-Type', value: 'application/json' }] }).catch(() => {});
    }
  });
  await Promise.all([S('Page.enable'), S('Runtime.enable'), S('Log.enable'), S('Network.enable')]);
  if (inject) await S('Fetch.enable', { patterns: [{ urlPattern: '*/api/agents/timeline*', requestStage: 'Request' }] });
  await S('Emulation.setDeviceMetricsOverride', { width, height: HEIGHT, deviceScaleFactor: 1, mobile: false });
  // The rail owl blinks and waves (93 CSS, off under reduced motion): emulate it so no capture lands mid-blink against the baseline.
  await S('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  // ⚠The tone default follows the OS and headless Chrome reports light — pin the dark tone the baselines were taken in.
  // ⚠UI prefs are server-backed (UIS): pin them through window.__UIP and swallow pref POSTs, so concurrent pages on one server never share state.
  // ⚠The cross-tab pull (GET /api/ui-prefs, on a uiRev change) answers with the pinned map too, or a pref saved live mid-run would replace mbLang/mbTone.
  await S('Page.addScriptToEvaluateOnNewDocument', { source: pinPrefs(lang) });
  const ev = async expr => {
    const r = await S('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error('evaluate: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
    return r.result.value;
  };
  const snap = async () => JSON.parse(await ev(JS_SNAP));
  // Settle = the visible text stops changing for 2 consecutive 150ms samples (cap 2.5s).
  const settle = async (key = 'feed') => {
    let prev = null, same = 0; const end = Date.now() + 2500;
    while (Date.now() < end) {
      await sleep(150);
      const s = await snap();
      const cur = s[key] + '\u0000' + s.tbar;
      same = (cur === prev && cur.length) ? same + 1 : 0;
      prev = cur;
      if (same >= 2) return s;
    }
    return snap();
  };
  // «Text is still» is not «loaded»: wait until every part of the view is drawn, or name the parts that are missing.
  const drawn = async (what, parts) => {
    if (!parts) return;
    let left = parts;
    const look = async () => { const r = await ev(`[${parts.map(p => `(() => { try { return !!(${p[0]}); } catch { return false; } })()`).join(',')}]`); left = parts.filter((p, i) => !r[i]); return !left.length; };
    if (!(await until(look, DRAWN_MS, tag + ' ' + what).catch(() => false))) issues.push(what + ': not drawn after ' + DRAWN_MS / 1000 + ' s: ' + left.map(p => p[1]).join('; '));
  };
  const shot = async name => {
    const r = await S('Page.captureScreenshot', { format: 'jpeg', quality: 60 });
    fs.writeFileSync(path.join(SHOTS, tag + '-' + name + '.jpg'), Buffer.from(r.data, 'base64'));
  };
  const overflow = (s, where) => { if (s.sw > s.iw) issues.push('overflow ' + where + ': scrollWidth ' + s.sw + ' > innerWidth ' + s.iw); };
  // Tab TAB_STOPS times from the tab's own button; every focus stop must be visible and on top (JS_FOCUS).
  const key = type => S('Input.dispatchKeyEvent', { type, key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9, nativeVirtualKeyCode: 9 });
  const tabWalk = async k => {
    await ev(`(document.querySelector('#mvw .mvb[data-mv="${k}"]').focus(), 1)`);
    for (let i = 1; i <= TAB_STOPS; i++) {
      const kp = [key('rawKeyDown'), key('keyUp')];   // CDP runs commands in order: the evaluate sees both keys; focus scroll is synchronous
      const f = await ev(JS_FOCUS); await Promise.all(kp);
      if (VERBOSE && f) console.log('  ' + tag + ' ' + k + ' #' + i + ' ' + f.d + (f.r ? ' !' + f.r : ''));
      if (f && f.r) issues.push('focus hidden: tab ' + k + ' stop ' + i + ' ' + f.d.slice(0, 80) + ' (' + f.r + ')');
    }
  };

  const regions = {}; const soft = new Set();
  await S('Emulation.setFocusEmulationEnabled', { enabled: true });   // ⚠3 pages share one headless browser; without it only one owns focus
  await S('Page.navigate', { url: base + noBar('/?tour=0') });
  await until(async () => await ev(FIRST_RENDER), 10000, tag + ' first render');
  let s = await settle();
  regions.tabs = norm(s.tabs);
  // The header KPI strip was removed; its return is a regression.
  if (s.kn) issues.push('header KPI strip (#kn/.kni) is back');
  const keys = await ev(`[...document.querySelectorAll('#mvw .mvb')].map(b => b.dataset.mv)`);
  if (!keys.length) issues.push('no tabs found in #mvw');
  if (inject) await ev(`setTimeout(() => { throw new Error('selftest injected exception'); }, 0), 1`);
  // Overview «Changes» box (49e) R3: click rail file rows (the diff window stubbed out) until `want` rows opened the 49d layer.
  // Each row either opens the layer with exactly that file selected or (file in no session/project list) the diff window — never the layer on
  // another file. Returns [{f, sel, win}] per clicked row; with keep, the last layer that opened is left open.
  const ovgRows = async (want, keep) => {
    const out = [], n = await ev(`document.querySelectorAll('.ovw .ovgr .tlgri[data-tlgrf]').length`);
    for (let i = 0; i < Math.min(n, 8) && out.filter(r => r.sel).length < want; i++) {
      const f = await ev(`(() => { const b = document.querySelectorAll('.ovw .ovgr .tlgri[data-tlgrf]')[${i}]; if (!b) return null; window.__ovgWin = 0; window.__ovgLd = window.loadDiff;
        window.loadDiff = function(){ window.__ovgWin++; }; b.focus(); b.click(); return b.dataset.p || ''; })()`);
      if (f === null) break;
      const r = await until(async () => await ev(`(() => { const e = document.querySelector('.ovcp.on .ovcpi.on[data-ovcpp]'); return e ? { sel: e.dataset.ovcpp } : window.__ovgWin ? { win: true } : null; })()`), 6000, tag + ' box row ' + i).catch(() => ({}));
      await ev(`(window.loadDiff = window.__ovgLd, 1)`);
      out.push({ f, sel: r.sel || '', win: !!r.win });
      if (r.sel && (keep && out.filter(x => x.sel).length >= want)) break;
      if (r.sel) {
        await ev(`(document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })), 1`);
        await until(async () => await ev(`!document.querySelector('.ovw .ovcp').getClientRects().length`), 3000, tag + ' box layer esc').catch(() => false);
      }
    }
    return out;
  };
  // R5 (de-template): no left stripe >= 2px and no inset left shadow on the restyled cards and rows, in the dark and the light theme.
  // Runs after each tab paint (each tab fills different parts); ⚠one issue per selector+theme, not per row (the region diff already counts rows).
  const R5_SEL = '.ovw .ovc, #attn .atr, #alist .card, #feed .row, #todo .td, .hnrun, .plprog>i, .bdc, .brr.on, .brdf.on, .brwt.on, .plmband, .plov, .plvs, .plci, .plnag, .dcm.on, .rvnc, .fhr', r5Seen = new Set();
  const r5Scan = async k => {
    const bad = await ev(`(() => { const out = [], root = document.documentElement, was = root.getAttribute('data-theme');
      const scan = th => { for (const sel of ${JSON.stringify(R5_SEL)}.split(', ')) for (const e of document.querySelectorAll(sel)) {
        const cs = getComputedStyle(e), bl = cs.borderLeftStyle !== 'none' ? parseFloat(cs.borderLeftWidth) || 0 : 0;
        const sh = /inset/.test(cs.boxShadow) && cs.boxShadow.split(/,(?![^(]*\\))/).some(p => { const n = (p.replace(/rgba?\\([^)]*\\)|#[0-9a-f]+|inset/gi, '').match(/-?\\d+(?:\\.\\d+)?px/g) || []).map(parseFloat);
          return /inset/.test(p) && Math.abs(n[0] || 0) >= 2 && !(n[1] || 0); });
        if (bl >= 2 || sh) { out.push(th + ' ' + sel + (bl >= 2 ? ' border-left ' + bl + 'px' : ' inset left shadow')); break; } } };
      scan(was || 'dark'); root.setAttribute('data-theme', was === 'light' ? 'dark' : 'light'); scan(was === 'light' ? 'dark' : 'light');
      if (was == null) root.removeAttribute('data-theme'); else root.setAttribute('data-theme', was); return out; })()`);
    for (const b of bad) if (!r5Seen.has(b)) { r5Seen.add(b); issues.push('R5 stripe on tab ' + k + ': ' + b); }
  };
  for (const k of keys) {
    await ev(`(() => { const b = document.querySelector('#mvw .mvb[data-mv="${k}"]'); if (!b) throw new Error('tab ${k} gone'); b.click(); return 1; })()`);
    await drawn('tab ' + k, DRAWN[k]);
    s = await settle();
    if (inject && k === keys[keys.length - 1]) { await ev(`(document.getElementById('feed').insertAdjacentHTML('afterbegin','<div>SELFTEST CHANGED LINE A</div><div>SELFTEST CHANGED LINE B</div><div>SELFTEST CHANGED LINE C</div>'), 1)`); s = await snap(); }
    regions['tab:' + k] = norm(s.tbar + '\n' + s.feed);
    s.soft.forEach(x => soft.add(x));
    overflow(s, 'tab ' + k);
    await r5Scan(k);
    // Overview cards (49 ovSessCard, R3/R4/R8): one shared height in [170, 320]; path and header stay one line high.
    if (k === 'ov') {
      const ov = await ev(`(() => { const c = [...document.querySelectorAll('.ovw .ovc')], h = c.map(e => e.offsetHeight);
        const act = [...document.querySelectorAll('.ovw .ovc.ovc-act')].map(e => { const cs = getComputedStyle(e); return [cs.borderTopWidth, cs.borderRightWidth, cs.borderBottomWidth, cs.borderLeftWidth]; });
        return { h, act, path: Math.max(0, ...[...document.querySelectorAll('.ovw .ovpath')].map(e => e.offsetHeight)), s1: Math.max(0, ...[...document.querySelectorAll('.ovw .ovs1')].map(e => e.offsetHeight)) }; })()`);
      if (ov && ov.h.length && new Set(ov.h).size > 1) issues.push('overview cards differ in height: ' + [...new Set(ov.h)].join('/'));
      if (ov && ov.h.some(v => v < 170 || v > 320)) issues.push('overview card height outside 170-320: ' + ov.h[0]);
      if (ov && ov.path > 18) issues.push('overview path line wraps: ' + ov.path + 'px');
      if (ov && ov.s1 > 24) issues.push('overview header line wraps: ' + ov.s1 + 'px');
      // Verdict line (49h ovVdLine): one line, inside its card, 4.5:1 or more in both themes; again with the longest text, which must fit uncut from 1100 up.
      // Its test-change button (ovVdChgBtn, .ovvdc) stays in the card, 90px or wider, 4.5:1; the longest pass adds one to every line, so only the button may be cut.
      const vd = await ev(`(() => { const root = document.documentElement, was = root.getAttribute('data-theme'), q = () => [...document.querySelectorAll('.ovw .ovvd')];
        const lum = c => { const v = c.map(x => (x /= 255) <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4)); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; }, rgb = s => (s.match(/[\\d.]+/g) || []).slice(0, 3).map(Number);
        const pan = () => { const p = document.createElement('i'); p.style.color = 'var(--nx-panel)'; document.body.append(p); const c = getComputedStyle(p).color; p.remove(); return c; };
        const m = () => q().map(e => { const t = e.querySelector('.ovvdx'), a = lum(rgb(getComputedStyle(e).color)), b = lum(rgb(pan())), c = e.closest('.ovc').getBoundingClientRect(), r = e.getBoundingClientRect();
          const cr = v => Math.round((Math.max(v, b) + 0.05) / (Math.min(v, b) + 0.05) * 100) / 100, k = e.querySelector('.ovvdc'), kr = k && k.getBoundingClientRect();
          return { t: t.textContent, h: e.offsetHeight, out: r.right > c.right + 0.5, cut: t.scrollWidth > t.clientWidth, cr: cr(a), btn: k && { t: k.textContent, w: Math.round(kr.width), out: kr.right > c.right + 0.5 || kr.right > r.right + 0.5, cr: cr(lum(rgb(getComputedStyle(k).color))) } }; });
        const out = { demo: m() }; root.setAttribute('data-theme', was === 'light' ? 'dark' : 'light'); out.other = m(); if (was == null) root.removeAttribute('data-theme'); else root.setAttribute('data-theme', was);
        const xs = q().map(e => e.querySelector('.ovvdx')), t0 = xs.map(e => e.textContent), long = ['PASS', T('Gate result unknown'), TV({ msg: '{f} of {n} tests failed', vars: { f: 11, n: 9969 } }), TV({ msg: '{n} files edited after', vars: { n: 12 } })].join(' · ');
        const ks = q().map(e => { const w = e.querySelector('.ovvdc'), k = w || document.createElement('button'), t = k.textContent; k.className = 'ovvdc'; if (!w) e.append(k);
          k.textContent = [TV({ msg: '{a} → {b} tests', vars: { a: 9969, b: 1214 } }), TV({ msg: '{n} or more test files changed after the failure', vars: { n: 12 } })].join(' · '); return () => { if (w) k.textContent = t; else k.remove(); }; });
        xs.forEach(e => { e.textContent = long; }); out.longest = m(); xs.forEach((e, i) => { e.textContent = t0[i]; }); ks.forEach(f => f());
        out.want = [TV({ msg: '{a} → {b} tests', vars: { a: 231, b: 214 } }), T('1 test file changed after the failure')].join(' · '); return out; })()`);
      const want = vd.want; delete vd.want;
      if (!vd.demo.length) issues.push('overview verdict line (.ovvd) missing on the demo');
      if (!vd.demo.some(l => l.btn && l.btn.t === want)) issues.push('overview test-change button (.ovvdc) with both parts missing on the demo');
      for (const [n, ls] of Object.entries(vd)) for (const l of ls) if (l.btn && (l.btn.out || l.btn.w < 90 || l.btn.cr < 4.5)) issues.push('overview test-change button (' + n + ') at ' + width + ': ' + JSON.stringify(l.btn));
      for (const [n, ls] of Object.entries(vd)) for (const l of ls) if (l.h > 18 || l.out || l.cr < 4.5 || (l.cut && width >= 1100)) issues.push('overview verdict line (' + n + ') at ' + width + ': ' + JSON.stringify(l));
      // «Repos» line (49 ovRepoLine): one line, nothing past its box, every branch visible, no name cut while its branch has room; again with a 120-character branch, then put back.
      const RP = `[...document.querySelectorAll('.ovw .ovrps')].map(l => ({ h: l.offsetHeight, over: l.scrollWidth > l.clientWidth + 1, br: [...l.querySelectorAll('.ovrpb')].map(b => b.getBoundingClientRect().width),
        cut: [...l.querySelectorAll('.ovrpn')].filter(n => { const r = document.createRange(), b = n.nextElementSibling; r.selectNodeContents(n); return b && b.getBoundingClientRect().width > 40 && r.getBoundingClientRect().width > n.getBoundingClientRect().width + 0.02; }).length }))`;
      const rp = await ev(`(() => { const a = ${RP}, was = REPO_HEAD; let b; REPO_HEAD = Object.fromEntries(Object.keys(was).map(k => [k, 'feature/' + 'x'.repeat(112)]));
        try { ovPaint(); b = ${RP}; } finally { REPO_HEAD = was; ovPaint(); } return { a, b }; })()`);
      for (const [n, ls] of [['demo', rp.a], ['long branch', rp.b]]) {
        if (!ls.length || !ls.some(l => l.br.length)) issues.push('overview «Repos» line (' + n + '): no branch shown on the demo');
        for (const l of ls) if (l.h > 18 || l.over || l.cut || l.br.some(w => !(w > 0))) issues.push('overview «Repos» line (' + n + ') at ' + width + ': ' + JSON.stringify(l));
      }
      // R2: the working ring is the same width on all four sides (a ring, never a side stripe).
      for (const w of (ov && ov.act) || []) if (new Set(w).size > 1) { issues.push('overview working card border sides differ: ' + w.join('/')); break; }
      // «Changes» layer (49d): closed until clicked; the card grid is the one without it (sessions run up to the side column `.ovside`
      // and share its top at >=1280, full width under 1280). The KPI-row opener `.ovcpo` is gone: the tree under the tab panel opens it.
      const cp = await ev(`(() => { const r = e => e && e.getBoundingClientRect(), g = r(document.querySelector('.ovw .ovg')), s = r(document.querySelector('.ovw .ovses'));
        const side = r(document.querySelector('.ovw .ovg .ovside')), p = document.querySelector('.ovw .ovcp'), cw = [...document.querySelectorAll('.ovw .ovsl > .ovc')].map(e => Math.round(e.getBoundingClientRect().width));
        return { g: g && [g.left, g.right], s: s && [s.left, s.right, s.top], side: side && [side.left, side.top], opener: !!document.querySelector('.ovcpo'),
          host: !!p, shown: !!(p && p.getClientRects().length), cw }; })()`);
      if (!cp.host) issues.push('overview «Changes» layer (#ovcp) missing');
      if (cp.shown) issues.push('overview «Changes» layer is open without a click');
      if (cp.opener) issues.push('overview KPI-row «Changes» opener (.ovcpo) is back');
      if (!cp.side) issues.push('overview side column (.ovg .ovside) missing');
      if (cp.g && cp.s && cp.side && width >= 1280) {
        const gap = cp.side[0] - cp.s[1];
        if (gap < 0 || gap > 24) issues.push('overview sessions do not reach the side column at ' + width + ': ' + cp.s[1] + ' vs ' + cp.side[0]);
        if (Math.abs(cp.side[1] - cp.s[2]) > 1) issues.push('overview side column top ' + cp.side[1] + ' != sessions top ' + cp.s[2]);
      }
      if (cp.g && cp.s && width < 1280 && Math.abs(cp.g[1] - cp.s[1]) > 1) issues.push('overview sessions are not full width at ' + width);
      if (cp.cw.length && Math.max(...cp.cw) - Math.min(...cp.cw) > 1) issues.push('overview cards differ in width: ' + [...new Set(cp.cw)].join('/'));
      // Tab panel (49b, R1): one `.ovtabs`, exactly one body; the tab bar on one line with every badge inside its tab.
      const OVTABS = `(() => { const ps = document.querySelectorAll('.ovw .ovtabs'), p = ps[0]; if (!p) return { n: 0 };
        const tb = [...p.querySelectorAll('.ovtbl .ovtb[role=tab]')], R = e => e.getBoundingClientRect();
        const tops = new Set(tb.map(b => Math.round(R(b).top))), l = p.querySelector('.ovtbl');
        const clip = tb.filter(b => { const g = b.querySelector('.ovbg'); if (!g) return false; const a = R(g), c = R(b); return a.right > c.right + 0.5 || a.left < c.left - 0.5 || b.scrollWidth > b.clientWidth + 1; }).length;
        return { n: ps.length, tabs: tb.length, keys: tb.map(b => b.dataset.ovtab).join(','), bodies: p.querySelectorAll('.ovtp').length, lines: tops.size, clip,
          over: !!l && l.scrollWidth > l.clientWidth + 1 }; })()`;
      const tb = await ev(OVTABS);
      if (tb.n !== 1) issues.push('overview tab panel (.ovtabs): ' + tb.n + ' found (want 1)');
      else {
        if (tb.bodies !== 1) issues.push('overview tab panel shows ' + tb.bodies + ' bodies (.ovtp, want 1)');
        if (width >= 1280 && tb.tabs !== 3) issues.push('overview tab panel has ' + tb.tabs + ' tabs at ' + width + ' (want 3: ' + tb.keys + ')');
        if (tb.lines > 1 || tb.over) issues.push('overview tab bar wraps or overflows at ' + width);
        if (tb.clip) issues.push('overview tab bar: ' + tb.clip + ' badge(s) clipped');
      }
      // Pipelines feature off: the Pipelines tab drops out and one body still shows (FEATS is reassigned by the next poll anyway).
      if (width >= 1280 && tb.n === 1) {
        const off = await ev(`(() => { if (typeof FEATS !== 'object' || !FEATS || typeof ovPaint !== 'function') return null; const had = 'pipeline' in FEATS, was = FEATS.pipeline;
          FEATS.pipeline = false; ovPaint(); let r; try { r = ${OVTABS}; } finally { if (had) FEATS.pipeline = was; else delete FEATS.pipeline; ovPaint(); } return r; })()`).catch(e => ({ err: String(e) }));
        if (off && (off.err || off.n !== 1 || off.tabs !== 2 || off.bodies !== 1 || /pipe/.test(off.keys))) issues.push('overview tab panel with pipelines off: ' + JSON.stringify(off));
      }
      // Dividers (81i key ovg, 49g) and the «Ended sessions» toggle. ⚠Each step puts its pref back: a leftover one leaks into the later checks.
      const SZ = `(() => { const q = s => document.querySelector('.ovw ' + s), R = e => e.getBoundingClientRect(), vis = e => !!e && e.getClientRects().length > 0 && R(e).width > 0 && R(e).height > 0;
        const a = q('.ovg>.strspg'), b = q('.ovside>.ovspg'), s = q('.ovses'), d = q('.ovside'), p = q('.ovtabs'), c = q('.ovgr'), o = q('.ovg');
        return { a: vis(a), b: vis(b), ses: R(s).width, side: R(d).width, panel: R(p).height, box: R(c).height, w: R(o).width, over: R(p).bottom > R(c).top + 0.5 && R(p).right > R(c).left + 0.5,
          ax: a && R(a).left + R(a).width / 2, ay: R(d).top + 60, ah: a ? R(a).height : 0, bx: b && R(b).left + 30, by: b && R(b).top + R(b).height / 2 }; })()`;
      const clean = `(lsDel('chouette.ovg'), lsDel('chouette.ovh'), ovPaint(), ovFit(), 1)`;
      const z0 = await ev(SZ), n5 = issues.length;
      if (width >= 1280) {
        const press = (sel, k) => ev(`(() => { const g = document.querySelector('.ovw ${sel}'); g.focus({ preventScroll: true }); g.dispatchEvent(new KeyboardEvent('keydown', { key: '${k}', bubbles: true, cancelable: true })); g.blur(); return ${SZ}; })()`);
        const mouse = (type, x, y, buttons) => S('Input.dispatchMouseEvent', { type, x, y, button: type === 'mouseMoved' ? 'none' : 'left', buttons, clickCount: type === 'mouseMoved' ? 0 : 1 });
        const drag = async (x, y, dx, dy) => { await mouse('mouseMoved', x, y, 0); await mouse('mousePressed', x, y, 1); await mouse('mouseMoved', x + dx, y + dy, 1); await mouse('mouseReleased', x + dx, y + dy, 0); return ev(SZ); };
        const near = (a, b) => Math.abs(a - b) <= 1.5;
        if (!z0.a || !z0.b || z0.ah < 100) issues.push('overview dividers not visible at ' + width + ': ' + JSON.stringify([z0.a, z0.b, z0.ah]));
        else {
          const w1 = await press('.ovg>.strspg', 'ArrowLeft'), w2 = await press('.ovg>.strspg', 'Home');
          if (!near(w1.side, z0.side + 24) || !near(w1.ses, z0.ses - 24)) issues.push('overview width divider: ArrowLeft ' + z0.side + ' -> ' + w1.side);
          if (!near(w2.side, z0.side)) issues.push('overview width divider: Home left ' + w2.side + ' (default ' + z0.side + ')');
          const h1 = await press('.ovside>.ovspg', 'ArrowDown'), h2 = await press('.ovside>.ovspg', 'Home');
          if (!near(h1.panel, z0.panel + 24) || !near(h1.box, z0.box - 24)) issues.push('overview height divider: ArrowDown ' + z0.panel + ' -> ' + h1.panel);
          if (!near(h2.panel, z0.panel)) issues.push('overview height divider: Home left ' + h2.panel + ' (default ' + z0.panel + ')');
          const d1 = await drag(z0.ax, z0.ay, -60, 0); await ev(clean);
          const z1 = await ev(SZ), d2 = await drag(z1.bx, z1.by, 0, 40); await ev(clean);
          if (!near(z1.ay, z0.ay)) issues.push('overview width divider: a drag scrolled the page ' + z0.ay + ' -> ' + z1.ay);
          if (!near(d1.side, z0.side + 60)) issues.push('overview width divider: a 60px drag moved the side column ' + z0.side + ' -> ' + d1.side);
          if (!near(d2.panel, z0.panel + 40)) issues.push('overview height divider: a 40px drag moved the panel ' + z0.panel + ' -> ' + d2.panel);
        }
      } else if (z0.a || z0.b) issues.push('overview dividers show in the stacked layout at ' + width);
      // Both sizes saved: a width from a wider window is capped at 60% beside the cards and ignored (like the height) in the stacked layouts.
      const sv = await ev(`(lsSet('chouette.ovg', '4000'), lsSet('chouette.ovh', '0.9'), ovPaint(), ovFit(), ${SZ})`);
      if (width >= 1280 ? sv.side > sv.w * 0.6 + 1 || sv.box < 239 || sv.over : Math.abs(sv.side - z0.side) > 1 || Math.abs(sv.panel - z0.panel) > 1) issues.push('overview saved sizes at ' + width + ': ' + JSON.stringify(sv) + ' (before ' + JSON.stringify(z0) + ')');
      if (width >= 1280) {
        const mn = await ev(`(lsSet('chouette.ovg', String(STR_SPLIT_RPX.ovg)), ovPaint(), ovFit(), ${OVTABS})`);
        if (mn.lines > 1 || mn.over || mn.clip) issues.push('overview tab bar wraps, overflows or clips at the minimum side column width (' + width + ')');
      }
      await ev(clean);
      const en = await ev(`(() => { const b = () => document.querySelector('.ovkr > [data-ovend]'), st = () => [document.querySelectorAll('.ovw .ovc-end').length, b() && b().getAttribute('aria-pressed'), b() && b().querySelector('b').textContent];
        if (!b()) return null; const r0 = st(); b().click(); const r1 = st(); b().click(); const r2 = st(); lsDel('chouette.ovEnd');
        const k = document.querySelector('.ovkr > .ovk').getBoundingClientRect(), q = b().getBoundingClientRect(); return { r0, r1, r2, row: q.left >= k.right && q.top < k.bottom && q.right <= innerWidth }; })()`);
      if (!en) issues.push('overview «Ended sessions» toggle missing (the demo has an ended session)');
      else {
        if (!(en.r0[0] > 0) || en.r0[1] !== 'true' || en.r1[0] !== 0 || en.r1[1] !== 'false' || en.r1[2] !== en.r0[2] || JSON.stringify(en.r2) !== JSON.stringify(en.r0)) issues.push('overview «Ended sessions» toggle: ' + JSON.stringify(en));
        if (!en.row) issues.push('overview «Ended sessions» toggle is not at the right end of the summary strip at ' + width);
      }
      if (issues.length === n5) console.log('  ok   ' + tag + ' overview dividers (' + (width >= 1280 ? 'keys + drag' : 'hidden') + ') and «Ended sessions» toggle');
      // «Changes» box (49e, R1): the 77b Timeline rail panel — header «Changes N · baseline · Collapse all» on one line, group rows with
      // platform logo, project chip (.tlp), branch (.tlgrbr) and «N files»; no two rows overlap; nothing in the side column scrolls sideways.
      const n1 = issues.length, trOk = await until(async () => await ev(`!!document.querySelector('.ovw section.ovgr .tlgrg')`), 6000, tag + ' changes box').catch(() => false);
      if (!trOk) issues.push('overview «Changes» box (.ovgr) shows no group row on the demo');
      const tm = await ev(`(() => { const t = document.querySelector('.ovw section.ovgr'), p = document.querySelector('.ovw .ovtabs'); if (!t) return null; const R = e => e.getBoundingClientRect();
        const hit = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
        const hd = t.querySelector('.tlgrh'), kids = hd ? [...hd.children].filter(e => e.getClientRects().length) : [];
        const one = !!hd && kids.every(e => R(e).top < R(kids[0]).bottom && R(kids[0]).top < R(e).bottom);
        // Baseline picker (77b tlgRailPickHtml + 49e ovgPickOpen): a themed button, never a native <select>; its .thpop list holds the 4 choices in order,
        //   inside the viewport. The header may wrap, but no two controls overlap and the button is never cut.
        const sel = hd && hd.querySelector('button.tlgbsel[data-tlgbase]'), nat = !!(hd && hd.querySelector('select'));
        let ops = '', pin = false;
        // ⚠At 1100/900 the box sits below the cards: a person scrolls the button into view before clicking, so the check does too.
        if (sel) { sel.scrollIntoView({ block: 'center' }); ovgPickOpen(sel); const pp = document.getElementById('tlgbpop'), pr = pp && R(pp);
          ops = [...document.querySelectorAll('#tlgbpop .tlgbo')].map(o => o.getAttribute('data-tlgbv')).join(',');
          pin = !!pr && pr.left >= 0 && pr.top >= 0 && pr.right <= innerWidth && pr.bottom <= innerHeight && sel.getAttribute('aria-expanded') === 'true'; ovgPickClose(false); }
        let kov = 0; for (let i = 0; i < kids.length; i++) for (let j = i + 1; j < kids.length; j++) if (hit(R(kids[i]), R(kids[j]))) kov++;
        const pk = { sel: !!sel, nat, ops, pin, kov, scut: !!sel && (R(sel).right > R(hd).right + 0.5 || R(sel).left < R(hd).left - 0.5 || sel.scrollWidth > sel.clientWidth + 24) };
        const cut = !!hd && (hd.scrollWidth > hd.clientWidth + 1 || kids.some(e => R(e).right > R(hd).right + 0.5));
        const gs = [...t.querySelectorAll('.tlgrg')], full = gs.filter(g => { const h = g.querySelector('.tlgrgh'); return h && h.querySelector('.ailg,svg,img') && h.querySelector('.tlp') && h.querySelector('.tlgrgn'); }).length;
        const br = gs.filter(g => g.querySelector('.tlgrgh .tlgrbr')).length;
        const rows = [...t.querySelectorAll('.tlgrgh,.tlgri,.tlgrdir,[data-tlgrm]')].filter(e => e.getClientRects().length);
        let overlap = 0; for (let i = 0; i < rows.length; i++) for (let j = i + 1; j < rows.length; j++) if (!rows[i].contains(rows[j]) && !rows[j].contains(rows[i]) && hit(R(rows[i]), R(rows[j]))) overlap++;
        const side = document.querySelector('.ovw .ovside') || t.parentElement;
        const sx = [...side.querySelectorAll('*')].filter(e => /auto|scroll/.test(getComputedStyle(e).overflowX) && e.scrollWidth > e.clientWidth + 1).map(e => e.className).slice(0, 3);
        return { pk, hd: !!hd, ttl: !!(hd && hd.querySelector('b#ovth')), fa: !!(hd && hd.querySelector('button.tlgrfa[data-tlgrfa]')), one, cut, h: Math.round(R(t.querySelector('.tlgrp') || t).height),
          gs: gs.length, full, br, files: t.querySelectorAll('button.tlgri[data-tlgrf]').length, old: !!t.querySelector('[data-ovtf],.ovtri'), overlap, pt: !!p && hit(R(p), R(t)), sx }; })()`);
      if (!tm) issues.push('overview «Changes» box (section.ovgr) missing');
      else {
        if (!tm.hd || !tm.ttl) issues.push('overview «Changes» box has no rail header .tlgrh with b#ovth');
        else {
          if (tm.gs && !tm.fa) issues.push('overview «Changes» box: groups but no «Collapse all» button (.tlgrfa)');
          if (tm.pk.nat) issues.push('overview «Changes» box header uses a native <select> (browser-drawn list) at ' + width);
          if (!tm.pk.sel) issues.push('overview «Changes» box header has no baseline picker (button.tlgbsel[data-tlgbase]) at ' + width);
          else if (tm.pk.ops !== 'start,remote,head,upstream') issues.push('overview «Changes» box baseline list choices: ' + tm.pk.ops);
          else if (!tm.pk.pin) issues.push('overview «Changes» box baseline list opens outside the viewport or without aria-expanded at ' + width);
          if (tm.pk.kov) issues.push('overview «Changes» box header: ' + tm.pk.kov + ' overlapping control pair(s) at ' + width);
          if (tm.pk.scut) issues.push('overview «Changes» box baseline picker is clipped at ' + width);
          if (tm.cut) issues.push('overview «Changes» box header overflows or cuts «Collapse all» at ' + width);
        }
        if (tm.h < 120) issues.push('overview «Changes» box panel is ' + tm.h + 'px high at ' + width + ' (22b absolute panel not in flow?)');
        if (trOk && tm.full < tm.gs) issues.push('overview «Changes» box: ' + (tm.gs - tm.full) + ' group header(s) without logo / project chip / file count');
        if (trOk && !tm.br) issues.push('overview «Changes» box: no group header shows a branch chip (.tlgrbr)');
        if (tm.old) issues.push('overview «Changes» box still renders old tree rows');
        if (tm.overlap) issues.push('overview «Changes» box: ' + tm.overlap + ' overlapping row pair(s) at ' + width);
        if (tm.pt) issues.push('overview tab panel and «Changes» box overlap at ' + width);
        if (tm.sx.length) issues.push('overview side column scrolls sideways at ' + width + ': ' + tm.sx.join(' | '));
        if (trOk && !tm.files) issues.push('overview «Changes» box lists groups but no file row');
      }
      if (issues.length === n1) console.log('  ok   ' + tag + ' overview «Changes» box R1/R4: rail header ' + (tm.one ? 'on one line' : 'wrapped') + ', baseline picker ' + tm.pk.ops + ' unclipped, ' + tm.gs + ' group(s) with logo/project/branch/count, ' + tm.files + ' file row(s)');
      const n4 = issues.length;
      // R4: a group header folds that group (.tlgrgz) and back; «Collapse all» folds every group, a second click restores them.
      const fz = await ev(`(() => { const q = () => document.querySelector('.ovw .ovgr .tlgrg'); const g = q(); if (!g) return null; const k = g.dataset.k;
        const z = () => { const e = [...document.querySelectorAll('.ovw .ovgr .tlgrg')].find(e => e.dataset.k === k); return e ? e.classList.contains('tlgrgz') : null; };
        const nz = () => document.querySelectorAll('.ovw .ovgr .tlgrg:not(.tlgrgz)').length, all = () => document.querySelectorAll('.ovw .ovgr .tlgrg').length;
        const z0 = z(); g.querySelector('.tlgrgh').click(); const z1 = z(); [...document.querySelectorAll('.ovw .ovgr .tlgrg')].find(e => e.dataset.k === k).querySelector('.tlgrgh').click(); const z2 = z();
        const n0 = nz(); document.querySelector('.ovw .ovgr .tlgrfa').click(); const n1 = nz(); document.querySelector('.ovw .ovgr .tlgrfa').click(); const n2 = nz();
        return { z0, z1, z2, n0, n1, n2, all: all(), open: !!document.querySelector('.ovw .ovcp.on') }; })()`);
      if (fz) {
        if (fz.z0 !== false || fz.z1 !== true || fz.z2 !== false) issues.push('overview «Changes» box: group header does not fold/unfold (' + JSON.stringify(fz) + ')');
        if (fz.n1 !== 0 || fz.n2 !== fz.n0) issues.push('overview «Changes» box: «Collapse all» does not fold all and restore (' + JSON.stringify(fz) + ')');
        if (fz.open) issues.push('overview «Changes» box: a fold click opened the layer');
      }
      if (fz && issues.length === n4) console.log('  ok   ' + tag + ' overview «Changes» box R4: header fold/unfold, «Collapse all» folds ' + fz.all + ' and restores');
      // R3: each clicked file row opens the 49d layer with that file selected, or the diff window when no list has it; never another file.
      // Then Esc on a row-opened layer returns focus to that row.
      const n3 = issues.length, tried = await ovgRows(2, false);
      for (const r of tried) {
        if (r.sel && r.sel !== r.f) issues.push('overview «Changes» box: layer selected ' + r.sel + ', clicked ' + r.f);
        if (!r.sel && !r.win) issues.push('overview «Changes» box: a click on ' + r.f + ' opened neither the layer nor the diff window');
      }
      if (tried.length && !tried.some(r => r.sel)) issues.push('overview «Changes» box: no file row opened the «Changes» layer (' + tried.length + ' tried)');
      const pick = tried.find(r => r.sel);
      if (pick) {
        const ck = await ev(`(() => { const b = [...document.querySelectorAll('.ovw .ovgr .tlgri[data-tlgrf]')].find(e => e.dataset.p === ${JSON.stringify(pick.f)}); return b ? b.dataset.ck : ''; })()`);
        await ev(`(() => { const b = [...document.querySelectorAll('.ovw .ovgr .tlgri[data-tlgrf]')].find(e => e.dataset.p === ${JSON.stringify(pick.f)}); if (b) { b.focus(); b.click(); } return 1; })()`);
        const sel = await until(async () => await ev(`(() => { const e = document.querySelector('.ovcp.on .ovcpi.on[data-ovcpp]'); return e ? e.dataset.ovcpp : ''; })()`), 6000, tag + ' box file click').catch(() => '');
        if (sel !== pick.f) issues.push('overview «Changes» box: second click on ' + pick.f + ' selected ' + (sel || 'nothing'));
        await ev(`(document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })), 1`);
        const back = await until(async () => await ev(`!document.querySelector('.ovw .ovcp').getClientRects().length`), 3000, tag + ' box layer esc').catch(() => false);
        if (!back) issues.push('overview «Changes» layer (from the box) does not close on Esc');
        else if (!(await ev(`(() => { const a = document.activeElement; return !!(a && a.matches('.ovgr .tlgri[data-tlgrf]') && a.dataset.ck === ${JSON.stringify(ck)} && a.dataset.p === ${JSON.stringify(pick.f)}); })()`))) issues.push('overview «Changes» layer: Esc did not return focus to the clicked box row');
      }
      if (issues.length === n3) console.log('  ok   ' + tag + ' overview «Changes» box R3: ' + tried.map(r => r.f + (r.sel ? ' -> layer' : ' -> diff window')).join(', '));
    }
    await shot('tab-' + k);
    await tabWalk(k);
    // R2 at 1920: a «Changes» box file row opens the layer over the cards (≈75% wide, under the header) with the file list left of the diff; Esc closes it.
    // The clicked row's file must be the layer's selected file.
    // Entry: the first box row that opens the layer (a row whose file no list has opens the diff window, stubbed out by ovgRows).
    const OVT_OPEN = async () => { const r = (await ovgRows(1, true)).find(x => x.sel); return r ? r.f : ''; };
    const ovtSel = async (f, what) => {
      const sel = await until(async () => await ev(`(() => { const e = document.querySelector('.ovcp.on .ovcpi.on[data-ovcpp]'); return e ? e.dataset.ovcpp : ''; })()`), 6000, tag + ' ' + what).catch(() => '');
      if (f && sel && sel !== f && !f.endsWith('/' + sel)) issues.push('overview «Changes» layer selected ' + sel + ' after a click on box row ' + f);
    };
    if (k === 'ov' && width >= 1600) {
      const f0 = await OVT_OPEN();
      if (!f0) issues.push('overview «Changes» box has no file row to open the layer');
      await ovtSel(f0, 'changes layer pick');
      const shown = await until(async () => await ev(`!!(document.querySelector('.ovcp.on .ovcpi') && document.querySelector('#ovcpb table.sbs'))`), 6000, tag + ' changes layer').catch(() => false);
      if (!shown) issues.push('overview «Changes» layer shows no file list + diff after a click');
      const ly = await ev(`(() => { const p = document.querySelector('.ovw .ovcp').getBoundingClientRect(), l = document.querySelector('.ovcp .ovcpl').getBoundingClientRect(),
        b = document.querySelector('#ovcpb').getBoundingClientRect(), h = document.querySelector('body > header').getBoundingClientRect();
        return { r: p.width / innerWidth, right: innerWidth - p.right, top: p.top - h.bottom, bottom: innerHeight - p.bottom, side: l.right <= b.left + 1 && l.width > 0 && b.width > l.width }; })()`);
      if (Math.abs(ly.r - 0.75) > 0.02) issues.push('overview «Changes» layer width ' + Math.round(ly.r * 100) + '% of the viewport (expected ≈75%)');
      if (Math.abs(ly.right) > 1 || Math.abs(ly.top) > 1 || Math.abs(ly.bottom) > 1) issues.push('overview «Changes» layer is not docked right under the header');
      if (!ly.side) issues.push('overview «Changes» layer: file list is not left of the diff');
      // Tree: project rows with their sessions, the selected session's files under it; a project row lists its files tagged with sessions.
      const tr = await ev(`(() => { const l = document.querySelector('.ovcp .ovcpl'); return { p: l.querySelectorAll('.ovcpj').length, s: l.querySelectorAll('.ovcps').length,
        on: !!l.querySelector('.ovcps.on + .ovcpfl .ovcpi'), sel: !!document.querySelector('.ovcp select') }; })()`);
      if (!tr.p || !tr.s) issues.push('overview «Changes» layer: no project/session rows (' + tr.p + '/' + tr.s + ')');
      if (!tr.on) issues.push('overview «Changes» layer: the selected session has no files under it');
      if (tr.sel) issues.push('overview «Changes» layer still has a <select> picker');
      // Fold: one row per top-level node (worktrees grouped under their main); only the selection's one lists sessions/files.
      const fd = await ev(`(() => { const l = document.querySelector('.ovcp .ovcpl'), gs = [...l.querySelectorAll('.ovcpjg')].filter(g => g.querySelector('.ovcpj'));
        const ix = typeof ovcpNodes === 'function' ? ovcpNodes().length : -1;
        return { rows: l.querySelectorAll('.ovcpj:not(.wt)').length, ix, open: gs.filter(g => g.querySelector('.ovcpj').getAttribute('aria-expanded') === 'true').length,
          leak: gs.filter(g => g.querySelector('.ovcpj').getAttribute('aria-expanded') !== 'true' && g.querySelector('.ovcps,.ovcpfl')).length }; })()`);
      if (fd.rows !== fd.ix) issues.push('overview «Changes» layer: ' + fd.rows + ' project rows for ' + fd.ix + ' top-level nodes');
      // Demo worktrees: acme-web and billing-api each group one worktree -> 3 top-level rows.
      const gr = await ev(`JSON.stringify([ovcpNodes().length, ovcpNodes().filter(n => n.grp).map(n => n.proj + ':' + n.wts.length).sort()])`);
      if (gr !== JSON.stringify([3, ['acme-web:1', 'billing-api:1']])) issues.push('overview «Changes» layer: demo worktree groups ' + gr);
      if (fd.open !== 1 || fd.leak) issues.push('overview «Changes» layer: ' + fd.open + ' projects expanded, ' + fd.leak + ' collapsed ones list sessions/files');
      const dm = await ev(OVCP_MEASURE);
      if (dm.overlap || dm.below || dm.gap > 1) issues.push('overview «Changes» layer (demo): ' + JSON.stringify(dm));   // a short list leaves no empty box
      await shot('tab-ov-changes');
      await ev(`(document.querySelector('.ovcp .ovcpj').click(), 1)`);
      const pj = await until(async () => await ev(`!!(document.querySelector('.ovcp .ovcpj.on + .ovcpfl .ovcpi .ovcptg') && document.querySelector('#ovcpb table.sbs'))`), 6000, tag + ' changes project').catch(() => false);
      if (!pj) issues.push('overview «Changes» layer: a project row shows no tagged file list + diff');
      await shot('tab-ov-changes-project');
      // Demo acme-web carries a gitignored edit and a rename's old path: dimmed rows, never the picked one.
      await ev(`(() => { const b = document.querySelector('.ovcp .ovcpj:not(.wt)[data-ovcpj$="/acme-web"]'); if (b && !b.classList.contains('on')) b.click(); return 1; })()`);   // ⚠a second click folds it
      const qt = await until(async () => await ev(`(() => { const q = p => document.querySelector('.ovcp .ovcpi[data-ovcpp="' + p + '"]');
        const a = q('dist/checkout.js'), b = q('src/checkout/form.ts'); return a && b ? { sm: a.classList.contains('sm') && b.classList.contains('sm'), on: a.classList.contains('on') || b.classList.contains('on') } : null; })()`), 6000, tag + ' changes quiet rows').catch(() => null);
      if (!qt) issues.push('overview «Changes» layer: demo ignored/renamed rows missing');
      else if (!qt.sm || qt.on) issues.push('overview «Changes» layer: ignored/renamed rows not dimmed or auto-picked');
      const wt = await ev(`(() => { const b = document.querySelector('.ovcp .ovcpj:not(.wt)[data-ovcpj$="/acme-web"]'), g = b && b.closest('.ovcpjg'); return g ? g.querySelectorAll('.ovcpj.wt').length : -1; })()`);
      if (wt !== 1) issues.push('overview «Changes» layer: acme-web group shows ' + wt + ' worktree sub-rows (want 1)');
      await shot('tab-ov-changes-worktree');
      // 15 projects at 1920x1080: every project row on screen, the file box fills the rest, nothing overlaps.
      await S('Emulation.setDeviceMetricsOverride', { width, height: 1080, deviceScaleFactor: 1, mobile: false });
      const big = await ev(OVCP_FAKE).catch(e => ({ err: String(e) }));
      const bwt = await ev(OVCP_FAKE_WT).catch(e => ({ err: String(e) }));   // the selection inside the worktree group: group + 5 sub-rows open
      await S('Emulation.setDeviceMetricsOverride', { width, height: HEIGHT, deviceScaleFactor: 1, mobile: false });
  // The rail owl blinks and waves (93 CSS, off under reduced motion): emulate it so no capture lands mid-blink against the baseline.
  await S('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
      if (big.err || big.n !== 11 || big.below || big.overlap || big.files !== 24 || big.flh < 300) issues.push('overview «Changes» layer at 1080 with 15 projects: ' + JSON.stringify(big));
      if (bwt.err || bwt.n !== 11 || bwt.below || bwt.overlap || bwt.files !== 24) issues.push('overview «Changes» layer at 1080, worktree selected: ' + JSON.stringify(bwt));
      await ev(`(document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })), 1`);
      const closed = await until(async () => await ev(`!document.querySelector('.ovw .ovcp').getClientRects().length`), 3000, tag + ' changes layer esc').catch(() => false);
      if (!closed) issues.push('overview «Changes» layer does not close on Esc');
    }
    if (k === 'ov' && width < 1600) {   // under 1000 the column is stacked and capped: it scrolls by design, but rows never overlap
      const f1 = await OVT_OPEN();
      if (f1) await ovtSel(f1, 'changes layer pick');
      const up = await until(async () => await ev(`!!document.querySelector('.ovcp.on .ovcpj')`), 6000, tag + ' changes layer').catch(() => false);
      for (const fk of [OVCP_FAKE, OVCP_FAKE_WT]) {
        const sm = up ? await ev(fk).catch(e => ({ err: String(e) })) : { err: 'layer did not open' };
        if (sm.err || sm.n !== 11 || sm.overlap || sm.files !== 24 || (width >= 1000 && sm.below)) issues.push('overview «Changes» layer at ' + width + ' with 15 projects: ' + JSON.stringify(sm));
      }
      await ev(`(document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })), 1`);
    }
  }
  // Attention lists live outside #feed (session drawer #attn, rail #rattnl); without their own regions a dropped item went unseen.
  // Read after the tab walk: right after first render the attention poll has not painted them yet.
  s = await snap(); regions.attn = norm(s.attn); regions.rattn = norm(s.rattn);
  // Popups: same document on /diff and /work with query params (see web/js/00-core.js ISPOP/ISWP).
  for (const [name, url] of [['diff', pop.diff], ['work', pop.work], ['sess', pop.sess]]) {
    await S('Page.navigate', { url: base + noBar(url) });
    await until(async () => await ev(`document.readyState==='complete'`), 10000, tag + ' ' + name + ' popup');
    await drawn('popup ' + name, DRAWN_POP[name]);
    s = await settle('body');
    regions['pop:' + name] = norm(s.body);
    s.soft.forEach(x => soft.add(x));
    overflow(s, 'popup ' + name);
    await shot('pop-' + name);
  }
  await cdp.send('Target.closeTarget', { targetId }).catch(() => {});
  await cdp.send('Target.disposeBrowserContext', { browserContextId }).catch(() => {});
  cdp.listeners.delete(sid);
  return { tag, issues: [...new Set(issues)], data: { regions, soft: [...soft].sort() } };
}

function compare(res) {
  const f = path.join(BASE_DIR, res.tag + '.json');
  const fails = [...res.issues];
  const notes = [];
  if (!fs.existsSync(f)) { fails.push('no baseline ' + path.relative(ROOT, f) + ' (run with --update)'); return { fails, notes }; }
  const b = JSON.parse(fs.readFileSync(f, 'utf8'));
  const newSoft = res.data.soft.filter(x => !(b.soft || []).includes(x));
  if (newSoft.length) fails.push('new SOFT_ERRS: ' + newSoft.join(', '));
  const names = new Set([...Object.keys(b.regions), ...Object.keys(res.data.regions)]);
  for (const r of names) {
    const a0 = b.regions[r], c0 = res.data.regions[r];
    if (!a0) { fails.push('region added: ' + r); continue; }
    if (!c0) { fails.push('region missing: ' + r); continue; }
    const a = cmpLines(r, a0), c = cmpLines(r, c0);
    const d = diffLines(a, c);
    const changed = Math.max(d.filter(x => x.op === '-').length, d.filter(x => x.op === '+').length, d.some(x => x.op === '!') ? Infinity : 0);
    if (!changed) continue;
    const msg = r + ': ' + changed + ' line(s) differ (tolerance ' + tolOf(r, a.length) + ')\n' +
      d.slice(0, 20).map(x => '      ' + x.op + ' ' + x.line.slice(0, 160)).join('\n') + (d.length > 20 ? '\n      ... ' + (d.length - 20) + ' more' : '');
    (changed > tolOf(r, a.length) ? fails : notes).push(msg);
  }
  return { fails, notes };
}

async function pool(items, n, fn) {
  const out = new Array(items.length); let i = 0;
  await Promise.all(Array.from({ length: Math.min(n, items.length) }, async () => {
    while (i < items.length) { const k = i++; out[k] = await fn(items[k]); }
  }));
  return out;
}

async function main() {
  const [base, wsUrl] = await Promise.all([startDemo(), startChrome()]);
  const st = await (await fetch(base + '/api/state')).json();
  const ses = (st.sessions || []).find(x => x.cwd && (x.sub || []).length) || (st.sessions || [])[0];
  if (!ses) throw new Error('demo /api/state has no sessions');
  const tid = ((ses.sub || [])[0] || {}).tid || 'demo';
  const pop = { diff: '/diff?cwd=' + encodeURIComponent(ses.cwd), work: '/work?cwd=' + encodeURIComponent(ses.cwd) + '&tid=' + encodeURIComponent(tid),
    sess: '/work?cwd=' + encodeURIComponent(ses.cwd) + '&tid=' + encodeURIComponent('sess:' + ses.cwd + '|' + ses.sid) };
  const cdp = new CDP(wsUrl); await cdp.open();
  const firstMs = await firstScreen(cdp, base);
  const slow = firstMs > FIRST_SCREEN_MS;
  console.log((slow ? 'FAIL ' : 'PASS ') + 'first screen ' + firstMs + ' ms (budget ' + FIRST_SCREEN_MS + ' ms, 1100-en cold)');
  console.log('server boot ' + bootMs + ' ms (reported, not budgeted)');
  const combos = SELFTEST ? [[1100, 'ko']] : WIDTHS.flatMap(w => LANGS.map(l => [w, l]));
  const timer = setTimeout(() => { console.error('FAIL screen_check: exceeded ' + DEADLINE_MS / 1000 + 's'); cleanup(); process.exit(1); }, DEADLINE_MS);
  const results = await pool(combos, CONCURRENCY, ([w, l]) => runCombo(cdp, base, w, l, pop, SELFTEST));
  clearTimeout(timer);
  cdp.close();
  const secs = ((Date.now() - T0) / 1000).toFixed(1);

  if (UPDATE && !SELFTEST) {
    fs.mkdirSync(BASE_DIR, { recursive: true });
    let bad = 0;
    for (const r of results) {
      fs.writeFileSync(path.join(BASE_DIR, r.tag + '.json'), JSON.stringify(r.data, null, 1) + '\n');
      const n = Object.values(r.data.regions).reduce((a, x) => a + x.length, 0);
      if (r.issues.length) bad++;
      console.log((r.issues.length ? 'WARN ' : 'SAVED ') + r.tag + ': ' + Object.keys(r.data.regions).length + ' regions, ' + n + ' lines'
        + (r.issues.length ? '\n    ' + r.issues.join('\n    ') : ''));
    }
    console.log('baseline written to ' + path.relative(ROOT, BASE_DIR) + ' in ' + secs + 's · screenshots ' + SHOTS);
    return bad ? 1 : 0;
  }
  let failed = 0;
  const ev = [];
  for (const r of results) {
    const { fails, notes } = compare(r);
    if (fails.length) failed++;
    const [w, lang] = r.tag.split('-');
    ev.push({ w: +w, lang, ok: !fails.length, diff: fails.length });
    console.log((fails.length ? 'FAIL ' : 'PASS ') + r.tag + (fails.length ? ': ' + fails.length + ' problem(s)' : '')
      + (notes.length ? ' (' + notes.length + ' region(s) within tolerance)' : ''));
    for (const x of fails) console.log('    ' + x);
    if (VERBOSE) for (const x of notes) console.log('    (ok) ' + x);
  }
  console.log('screenshots: ' + SHOTS + ' · ' + secs + 's');
  // Per-combo counts for check.sh's evidence record (compare runs only; metadata, no diff text).
  if (!SELFTEST && process.env.CHOUETTE_EV_SCREEN) {
    try { fs.writeFileSync(process.env.CHOUETTE_EV_SCREEN, JSON.stringify(ev) + '\n'); } catch {}
  }
  if (SELFTEST) {
    const all = results.flatMap(r => compare(r).fails).join('\n');
    const want = { 'HTTP 500': /HTTP 500 \/api\/agents\/timeline/, 'exception': /exception: .*selftest injected/, 'text diff': /SELFTEST CHANGED LINE/ };
    const miss = Object.keys(want).filter(k => !want[k].test(all));
    console.log(miss.length ? 'SELFTEST FAILED: not detected -> ' + miss.join(', ') : 'SELFTEST OK: injected ' + Object.keys(want).join(', ') + ' all detected as FAIL');
    return miss.length ? 1 : 0;
  }
  return (failed || slow) ? 1 : 0;
}

main().then(code => { cleanup(); process.exit(code); }, e => { console.error('FAIL screen_check: ' + (e && e.stack || e)); cleanup(); process.exit(1); });
