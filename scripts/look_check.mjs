#!/usr/bin/env node
// Headless check of «Screen style» (html[data-look], web/css/97*.css, setLook in web/js/90-settings.js) on every screen, in the four tones
// and the two colour sets of «BBS colors» (html[data-ink], web/css/97a-look-ink.css, web/js/00b-ink.js).
// Two `--demo` servers with one Chrome each, temp dirs (readme_cdp.mjs). ⚠Never touches the live viewer. Not in check.sh (extra Chrome runs).
//
//   node scripts/look_check.mjs                    exit 0/1
//   node scripts/look_check.mjs --only pipe,time   parts a-c of these screens, every finding and every note
//   node scripts/look_check.mjs --shots DIR        also save every screen with the style on
//   node scripts/look_check.mjs --selftest         break each check once in the page; exit 0 only if every break is caught
//   node scripts/look_check.mjs --keep             print the drawing selectors read from the sheet (tests/test_look_css.py)
//
// a) Overview at every width: (b) plus line shapes, labels on a border, one card height, status bar fitted, request form, focus rings, badge levels
// b) every screen: dot font 16px outside drawings, drawings as in Default, square corners, 1px lines, [button] or a reason (PLAIN), inverted selection,
//    contrast 4.5:1 with and without the pointer on it, nothing cut, outside the window or drawn over other text, a two-line «now» line;
//    with a colour set also: no ground outside the set (or a reason, GROUND), and drawn text read against the shape under it
// c) default style: all computed styles are equal with and without the data-look rules, and nothing stays after the style and a set were on
// d) the font is requested only with the style on, once, from this server
// e) a pick in Settings survives a reload, is set before the first paint, and never moves the tone (nor the reverse); a colour set too, and «follow» brings the tone back
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, sandbox, CDP, openApp, until, sleep } from './readme_cdp.mjs';

const TONES = [['black', 'ko'], ['grey', 'en'], ['blue', 'ko'], ['white', 'en']];   // overflow depends on the language, contrast on the tone: both languages get covered
const SHAPE = ['black', 'white'];   // the tones (one per language) the other screens are measured in at every width
const WIDTHS = [1920, 1536, 1440, 1100, 1000, 900];
// The colour sets: run name -> [set, stored tone, language]. ⚠The stored tone is the opposite one, so whatever a set leaves behind shows.
const SETS = { 'set-blue': ['blue', 'white', 'ko'], 'set-grey': ['grey', 'black', 'en'] };
const RUNS = [...TONES, ...Object.entries(SETS).map(([k, v]) => [k, v[2]])];
const HEIGHT = 900;
// A node each tab draws last. ⚠A tab missing here, or here but not on the page, is a failure: an unlisted screen would never be compared.
const TABS = {
  ov: '.ovw .ovgr .tlgri[data-tlgrf]', pipe: '.plw .plev', time: '#feed .tlpls.pl-wait', struct: '#feed .archbody svg', tools: '.tvw .hnnx',
  br: '#feed .brr .brlk', token: '#feed .brep .rgw', hist: '#feed .hsr', retro: '#feed .rtg', chat: '#feed .rcard',
};
const CSSDIR = path.join(ROOT, 'web', 'css');
const sheet = n => fs.readFileSync(path.join(CSSDIR, n), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
const FILES = fs.readdirSync(CSSDIR).filter(n => n.endsWith('.css'));
// The drawings that keep their font: one list, in the sheet (the rule that gives the page font back). Read here, never repeated.
const KEEP = (/:where\(html[^)]*\)\s*:where\(([^()]*)\)\s*\{/.exec(FILES.filter(n => n.startsWith('97')).map(sheet).join('\n')) || [])[1];
const RULES = FILES.map(sheet).join('\n').split(/[{}]/).filter(x => x.includes('data-look')).length;
// Every colour written in the sheets and scripts: a painted ground of exactly this value was not moved into the set. ⚠97a holds the sets themselves.
const LITS = [...new Set([...FILES.filter(n => n !== '97a-look-ink.css').map(sheet), ...fs.readdirSync(path.join(ROOT, 'web', 'js')).filter(n => n.endsWith('.js') && !n.startsWith('06-')).map(n => fs.readFileSync(path.join(ROOT, 'web', 'js', n), 'utf8'))]
  .join('\n').toLowerCase().match(/#[0-9a-f]{6}\b|#[0-9a-f]{3}\b|rgba?\([\d\s.,%]+\)/g))];
const argv = process.argv.slice(2);
if (!KEEP) { console.error('FAIL look_check: no drawing list (:where(html...) :where(...)) in web/css/97*.css'); process.exit(1); }
if (argv.includes('--keep')) { console.log(KEEP); process.exit(0); }
const SELFTEST = argv.includes('--selftest');
const SHOTS = argv.includes('--shots') ? path.resolve(argv[argv.indexOf('--shots') + 1] || 'look-shots') : '';
const T0 = Date.now();

// Worded buttons that have a box in Default and here neither [ ] nor inversion: [selector, why]. A button in none of these rows is a failure.
const PLAIN = [
  ['.wkrgb[aria-pressed=false],.atpb[aria-pressed=false],.mcpck[aria-pressed=false],.strseg button,#spbtn>button,.strp[aria-pressed=false],.mpli>.strp,#tabs>.tab,.dfc:not(.dfall),#fgit,#fidle', 'an option that is not picked: plain text beside the inverted pick'],
  ['.ppbtn', 'a picker: its name ends in an arrow'],
  ['.ovrp', 'a repo line inside a session card'],
  ['#bell,#gear,#sesb', 'an icon of the rail or the header with a count or a name'],
  ['#sbar,#tlgrt', 'a whole bar: the status bar, the folded rail'],
  ['.plnli,.tlr,.card,.toast,.rcard,.mcpcss,.mcpctile', 'a row or a card that opens something'],
];

// Grounds that are no role of a colour set, on purpose: [selector, why, 'mix'?]. mix = allowed only as a mix the browser made of variables (color-mix), never as a written colour.
const GROUND = [
  ['.bmowl *', 'the owl logo: a picture with its own colours'],
  ['#tour .tourblk', 'the dark veil behind the tour'],
  ['.plcv .plnd', 'a pipeline stage: the colour of its kind mixed into the ground', 'mix'],
  ['.mcpcst .mcpcb', 'a circle of «Session tools»: its state mixed into the ground', 'mix'],
];

// Runs in the page as window.__LK. ⚠Every comparison is made inside one task: a poll can never repaint between its two sides.
// A finding is [selector, what, value]. KEEP = the drawings, read from the sheet.
function pageKit(KEEP, PLAIN, GROUND, LITS) {
  const own = e => e.ownerDocument.defaultView;
  const name = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + [...e.classList].slice(0, 3).map(c => '.' + c).join('');
  const desc = (e, ps) => (e.parentElement && e.parentElement !== e.ownerDocument.body ? name(e.parentElement) + '>' : '') + name(e) + (ps || '');
  // One finding per selector and message with a count, so a broken rule is one line and not a thousand. The lowest contrast is the one shown.
  const pack = xs => { const m = new Map(); for (const [s, w, v] of xs) { const k = s + '\0' + w, o = m.get(k); if (!o) m.set(k, [s, w, v == null ? '' : v, 1]); else { o[3]++; if (typeof v === 'number' && v < o[2]) o[2] = v; } }
    return [...m.values()].map(o => (typeof o[2] === 'number' && (o[2] = o[2] + ':1'), o)); };
  // ⚠A running colour transition reports its start value, which would hide a difference
  // and an entrance (a toast fading in) would be read half-way: ended here; an endless one cannot end and stays
  const still = doc => { for (const a of doc.getAnimations()) try { a.finish(); } catch {} if (doc.getElementById('lkq')) return; const s = doc.createElement('style'); s.id = 'lkq'; s.textContent = '*,::before,::after{transition:none!important}'; doc.head.append(s); };
  const PS = ['', '::before', '::after'];
  const shown = c => c && c !== 'none' && c !== 'normal';
  const styles = function* (els) { for (const e of els) for (const p of PS) { const cs = own(e).getComputedStyle(e, p || null); if (!p || shown(cs.content)) yield [e, p, cs]; } };
  const css = (e, p) => own(e).getComputedStyle(e, p || null);
  const vis = e => e.getClientRects().length > 0;
  const word = s => /[\p{L}\p{N}]/u.test(s || '');
  const inKeep = e => !!e.closest(KEEP);
  const isSvg = e => e.namespaceURI === 'http://www.w3.org/2000/svg';   // ⚠not instanceof: a window's nodes belong to another realm
  const ctl = e => /^(input|select|textarea)$/.test(e.localName);
  const px = v => parseFloat(v) || 0;

  // ---- colour: every layer from the text up to the root, group opacity included
  const cache = new Map(), cx = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true });
  const rgba = s => {
    let c = cache.get(s); if (c) return c;
    const n = (s.match(/-?[\d.]+(?:e-?\d+)?/g) || []).map(Number);
    if (/^rgba?\(/.test(s)) c = [n[0], n[1], n[2], n.length > 3 ? n[3] : 1];
    else if (/^color\(srgb /.test(s)) c = [n[0] * 255, n[1] * 255, n[2] * 255, n.length > 3 ? n[3] : 1];
    else { cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = s; cx.fillRect(0, 0, 1, 1); const d = cx.getImageData(0, 0, 1, 1).data; c = [d[0], d[1], d[2], d[3] / 255]; }
    cache.set(s, c); return c;
  };
  const over = (a, b) => { const o = a[3] + b[3] * (1 - a[3]); return o ? [0, 1, 2].map(i => (a[i] * a[3] + b[i] * b[3] * (1 - a[3])) / o).concat(o) : [0, 0, 0, 0]; };
  const lum = c => { const v = c.slice(0, 3).map(x => (x /= 255) <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4)); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
  const ratio = (e, ps) => {
    let f = null, g = [0, 0, 0, 0], alpha = 1;
    const layer = cs => { const b = rgba(cs.backgroundColor), o = +cs.opacity; f = over(f, b); g = over(g, b); f[3] *= o; g[3] *= o; alpha *= o; };
    const own1 = css(e, ps);
    f = rgba(isSvg(e) ? own1.fill : own1.color).slice();
    if (!f[3] && e.closest('[aria-hidden=true]')) return null;   // a mark drawn by its box, its character is hidden
    if (ps) layer(own1);
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) layer(css(n));
    if (!alpha) return null;   // not visible at all
    const w = [255, 255, 255, 1], a = lum(over(f, w)), b = lum(over(g, w));
    return Math.round((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) * 100) / 100;
  };
  // Text of a drawing against the shapes painted under its middle, then the boxes around the drawing. null = not drawn, undefined = a gradient under it, which cannot be told.
  const SHAPE = 'rect,path,circle,ellipse,polygon', shapes = new Map();   // svg -> its filled shapes in paint order, emptied by each reader
  const faint = (e, top) => { let o = 1; for (let n = e; n && n !== top; n = n.parentElement) o *= +css(n).opacity; return o; };
  function onShape(e) {
    const sv = e.ownerSVGElement, r = e.getBoundingClientRect(); if (!sv || !r.width || !faint(e, null)) return null;
    if (!shapes.has(sv)) shapes.set(sv, [...sv.querySelectorAll(SHAPE)].filter(n => !n.closest('defs,clipPath,marker,mask') && vis(n) && css(n).fill !== 'none').map(n => [n, n.getBoundingClientRect(), n.getScreenCTM()]));
    const x = r.left + r.width / 2, y = r.top + r.height / 2; let g = [0, 0, 0, 0];
    for (const [n, b, m] of shapes.get(sv).slice().reverse()) {
      if (x < b.left || x > b.right || y < b.top || y > b.bottom || !(n.compareDocumentPosition(e) & 4) || !m || !n.isPointInFill(new DOMPoint(x, y).matrixTransform(m.inverse()))) continue;
      const s = css(n); if (/url/.test(s.fill)) return undefined;
      const f = rgba(s.fill).slice(); f[3] *= +s.fillOpacity * faint(n, sv); g = over(g, f); if (g[3] > 0.99) break;
    }
    for (let n = sv; n && n.nodeType === 1; n = n.parentElement) g = over(g, rgba(css(n).backgroundColor));
    g = over(g, [255, 255, 255, 1]); const f = rgba(css(e).fill).slice(); f[3] *= faint(e, sv);
    const a = lum(over(f, g)), b = lum(g); return Math.round((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) * 100) / 100;
  }
  const read = (e, p) => inkOn() && isSvg(e) && !p ? onShape(e) : ratio(e, p);

  // ---- a colour set: every painted ground is a role of the set, a step between its quiet ground and its accent (a data scale), or a hue of its own.
  // Reported: a colour of the sheets or scripts that was not moved, and any grey that is no role.
  const ROLES = ['--nx-bg', '--nx-hover', '--nx-rule', '--nx-field', '--nx-t1', '--nx-t2', '--nx-t3', '--nx-info-bg', '--nx-ok', '--nx-warn', '--nx-err', '--nx-info', '--stat-need', '--stat-ok', '--stat-fail', '--stat-idle', '--stat-work', '--stat-warn'];
  let old = null;
  const near = (a, b) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) < 6;
  const hex = c => '#' + c.slice(0, 3).map(x => Math.round(x).toString(16).padStart(2, '0')).join('');
  function grounds(els, doc) {
    if (!old) old = new Set(LITS.map(rgba).filter(c => c[3] >= 0.5).map(hex));
    const out = [], sets = new Map(), k = document.documentElement.dataset.ink;
    const at = h => { if (!sets.has(h)) { const t = tokens(doc, h); sets.set(h, ROLES.map(n => rgba(t.v('var(' + n + ')')))); t.end(); } return sets.get(h); };
    const roles = e => { const h = e.closest('header .hrow'); return at(h).concat(h ? [] : at(doc.documentElement)); };   // the title line of the grey set has its own; <body> points some roles at others
    const ramp = (c, t) => { const a = t[1], b = t[11], d = [0, 1, 2].map(i => b[i] - a[i]), q = d.reduce((s, x, i) => s + x * (c[i] - a[i]), 0) / d.reduce((s, x) => s + x * x, 0); return q >= 0 && q <= 1 && near(c, a.map((x, i) => x + d[i] * q)); };
    const test = (e, p, s, what) => {
      const c = rgba(s); if (c[3] < 0.5) return;
      const t = roles(e); if (t.some(r => near(r, c)) || GROUND.some(([sel, , mix]) => e.matches(sel) && (!mix || /^color\(/.test(s)))) return;
      const l = (Math.max(...c.slice(0, 3)) + Math.min(...c.slice(0, 3))) / 510, grey = (Math.max(...c.slice(0, 3)) - Math.min(...c.slice(0, 3))) / 255 <= 0.06;
      if ((grey || (old.has(hex(c)) && (k === 'blue' ? l < 0.3 : l > 0.8))) && !ramp(c, t)) out.push([desc(e, p), 'ground outside the set', what + ' ' + hex(c)]);
    };
    for (const [e, p, s] of styles(els)) {
      if (isSvg(e)) { if (!p && e.matches(SHAPE) && s.fill !== 'none' && +s.fillOpacity >= 0.5 && !(e.ownerSVGElement && icon(e.ownerSVGElement))) { const r = e.getBoundingClientRect(); if (r.width * r.height < 60 || faint(e, e.ownerSVGElement) < 0.5) continue; const id = /^url\("?#([^")]+)/.exec(s.fill);
        if (!id) test(e, p, s.fill, 'shape'); else for (const x of doc.querySelectorAll('#' + CSS.escape(id[1]) + ' stop')) if (+css(x).stopOpacity >= 0.5) test(e, p, css(x).stopColor, 'gradient'); } continue; }
      const r = p ? { width: px(s.width), height: px(s.height) } : e.getBoundingClientRect(); if (r.width * r.height < 60) continue;
      test(e, p, s.backgroundColor, 'ground');
      if (/gradient/.test(s.backgroundImage)) for (const c of s.backgroundImage.match(/(?:rgba?|color)\([^()]*\)/g) || []) test(e, p, c, 'gradient');
      if (e.localName === 'canvas' && !p && e.width && e.height) {   // the fills of a canvas: every colour that covers 2% of it
        const d = e.getContext('2d').getImageData(0, 0, e.width, e.height).data, m = new Map(); let n = 0;
        for (let i = 0; i < d.length; i += 4 * 37) if (d[i + 3] > 250) { n++; const q = d[i] << 16 | d[i + 1] << 8 | d[i + 2]; m.set(q, (m.get(q) || 0) + 1); }
        if (!n) out.push([desc(e), 'missing: an empty canvas', '']);
        for (const [q, x] of m) if (x > n * 0.02) test(e, p, 'rgb(' + [q >> 16, q >> 8 & 255, q & 255].join() + ')', 'canvas');
      }
    }
    return out;
  }
  const off = e => !!e.closest(':disabled,[aria-disabled=true]');   // a disabled control may be faint (WCAG 1.4.3)

  // The style on or off with no repaint, a colour set with it: off = Default in the stored tone, on = as it was, or with the set `ink`.
  // ⚠lookRules (90) reads the style and the set from the main page, so a window's switch is written on both.
  let held = 'none';
  const raw = (on, doc, ink) => {
    const m = document.documentElement.dataset, p = tonePref(); if (!on && m.ink !== 'none') held = m.ink;
    const k = !on ? 'none' : held = ink || held, d = { look: on ? 'bbs' : 'base', ink: k, theme: k === 'blue' || (k === 'none' && p !== 'white') ? 'dark' : 'light', tone: k === 'none' && (p === 'grey' || p === 'blue') ? p : 'black' };
    Object.assign(m, d); if (doc) Object.assign(doc.documentElement.dataset, d);
    lookRules(doc || document);
  };
  const inkOn = () => document.documentElement.dataset.ink !== 'none';
  const RAD = ['border-top-left-radius', 'border-top-right-radius', 'border-bottom-right-radius', 'border-bottom-left-radius'];
  const round = v => !v.includes('%') && /[1-9]/.test(v);   // 50% dots and avatars stay round by design
  // SVG boxes with an rx attribute. ⚠Icon drawings (viewBox up to 24) keep their shape: they are glyphs, not boxes on the screen.
  const icon = v => { const b = v.viewBox.baseVal; return !!b && b.width > 0 && b.width <= 24; };
  const rx = e => e.localName === 'rect' && e.ownerSVGElement && !icon(e.ownerSVGElement) ? css(e).rx : '';
  const tokens = (doc, at) => { const i = doc.createElement('i'); (at || doc.body).append(i); const v = n => { i.style.color = ''; i.style.color = n; return css(i).color; }; const o = { t1: v('var(--nx-t1)'), inv: v('var(--lk-inv,var(--nx-t1))'), bg: v('var(--nx-bg)'), need: v('var(--stat-need)'), t3: v('var(--nx-t3)'), info: v('var(--nx-info-bg)'), v }; o.end = () => i.remove(); return o; };

  // Elements that draw text (own text nodes, a filled control, a ::before/::after with letters) and the parts that do: Map(e -> [''|'::before'|...])
  const own1px = e => { for (let n = e; n && n.nodeType === 1 && n !== n.ownerDocument.body; n = n.parentElement) { const r = n.getBoundingClientRect(); if ((r.width <= 1 || r.height <= 1) && css(n).overflowX !== 'visible' && css(n).display !== 'inline') return true; } return false; };   // screen-reader text, a folded box
  function texts(els) {
    const m = new Map(), g = els.length ? els[0].ownerDocument.createRange() : null;
    for (const e of els) {
      if (/^(script|style|title|option|optgroup)$/.test(e.localName) || !vis(e)) continue;
      const ps = [];
      if (ctl(e)) { if (e.localName === 'select' || (/^(text|search|number|url|email|password|tel|)$/.test(e.getAttribute('type') || '') && e.value) || (e.localName === 'textarea' && e.value)) ps.push(''); if (e.placeholder && !e.value) ps.push('::placeholder'); }
      else for (const t of e.childNodes) if (t.nodeType === 3 && t.data.trim()) { g.selectNodeContents(t); if ([...g.getClientRects()].some(b => b.width > 0 && b.height > 0)) { ps.push(''); break; } }
      for (const p of PS.slice(1)) { const c = css(e, p); if (/["'][^"']*\S[^"']*["']/.test(c.content) && c.display !== 'none') ps.push(p); }
      if (ps.length && e.checkVisibility({ visibilityProperty: true }) && !own1px(e)) m.set(e, ps);
    }
    return m;
  }
  const under = rs => { const s = new Set(); for (const r of rs) { s.add(r); r.querySelectorAll('*').forEach(e => s.add(e)); } return [...s].filter(e => !e.matches('script,style')); };

  // ---- what a box cuts off
  const lines = e => {   // rectangles of the element's own text
    if (ctl(e)) { const r = e.getBoundingClientRect(); return [{ l: r.left, t: r.top, r: r.right, b: r.bottom }]; }
    const out = [], g = e.ownerDocument.createRange();
    for (const t of e.childNodes) if (t.nodeType === 3 && t.data.trim()) { g.selectNodeContents(t); for (const b of g.getClientRects()) if (b.width > 0 && b.height > 0) out.push({ l: b.left, t: b.top, r: b.right, b: b.bottom }); }
    return out;
  };
  // [0 | 1 cut | 2 not visible, by whom, how much, visible lines]. What a scroll can reach is not cut; the page's own overflow is a separate check.
  function cut(e) {
    let ls = lines(e), abs = false, hit = null;
    if (!ls.length) return [2, '', 0, ls];
    if (ctl(e)) return e.localName === 'select' || !e.value || e.localName === 'textarea' ? [0, '', 0, ls] : [e.scrollWidth > e.clientWidth + 1 ? 1 : 0, name(e), e.scrollWidth - e.clientWidth, ls];
    let r = ls.reduce((a, b) => ({ l: Math.min(a.l, b.l), t: Math.min(a.t, b.t), r: Math.max(a.r, b.r), b: Math.max(a.b, b.b) }));
    for (let n = e; n && n !== e.ownerDocument.body && n.nodeType === 1; n = n.parentElement) {
      const cs = css(n), X = cs.overflowX !== 'visible', Y = cs.overflowY !== 'visible';
      if (abs && cs.position === 'static') continue;   // an absolute box is not cut by a box that does not hold it
      if ((X || Y) && cs.display !== 'inline' && n.clientWidth) {
        const b = n.getBoundingClientRect(), l = b.left + n.clientLeft, t = b.top + n.clientTop, R = l + n.clientWidth, B = t + n.clientHeight, m = cs.overflowX === 'clip' ? px(cs.overflowClipMargin) : 0;
        const sx = /auto|scroll/.test(cs.overflowX), sy = /auto|scroll/.test(cs.overflowY);
        if ((X && !sx && (r.r <= l || r.l >= R)) || (Y && !sy && (r.b <= t || r.t >= B))) return [2, name(n), 0, []];
        if (X && !sx && cs.textOverflow === 'ellipsis' && n.scrollWidth > n.clientWidth + 1) hit = hit || [1, name(n), n.scrollWidth - n.clientWidth];
        const dx = !X ? 0 : sx ? Math.max(l - n.scrollLeft - r.l, r.r - (l - n.scrollLeft + n.scrollWidth)) : Math.max(l - r.l, r.r - R) - m;
        const dy = !Y ? 0 : sy ? Math.max(t - n.scrollTop - r.t, r.b - (t - n.scrollTop + n.scrollHeight)) : Math.max(t - r.t, r.b - B) - m;
        if (dx > 1 || dy > 1) hit = hit || [1, name(n), Math.round(Math.max(dx, dy))];
        const c = q => ({ l: X ? Math.max(q.l, l - m) : q.l, r: X ? Math.min(q.r, R + m) : q.r, t: Y ? Math.max(q.t, t - m) : q.t, b: Y ? Math.min(q.b, B + m) : q.b });
        r = c(r); ls = ls.map(c).filter(q => q.r > q.l && q.b > q.t);
        if (r.r <= r.l || r.b <= r.t) return hit ? hit.concat([[]]) : [0, '', 0, []];   // scrolled out: reachable
      }
      if (cs.position === 'fixed') break;
      if (cs.position === 'absolute') abs = true; else if (cs.position !== 'static') abs = false;
    }
    return (hit || [0, '', 0]).concat([ls]);   // the lines left visible
  }
  // Both texts painted at some point of the box they share: at that point no opaque box lies above either of them
  function painted(a, b, q) {
    const doc = a.ownerDocument, de = doc.documentElement, X = [0.1, 0.3, 0.5, 0.7, 0.9].map(k => q.l + (q.r - q.l) * k), Y = [0.2, 0.5, 0.8].map(k => q.t + (q.b - q.t) * k);
    if (a.closest('[inert]') || b.closest('[inert]')) return true;   // never hit, so nothing can be told: report
    const solid = (n, e) => {   // the opacity of a group that holds both does not let one show through the other
      const c = css(n); if (rgba(c.backgroundColor)[3] < 0.99 || c.backgroundClip === 'text') return false;
      for (let m = n; m && m.nodeType === 1 && !m.contains(e); m = m.parentElement) if (+css(m).opacity < 0.99) return false;
      return true;
    };
    const shown = (e, hit) => { const i = hit.indexOf(e); return i >= 0 && !hit.slice(0, i).some(n => solid(n, e)); };
    let asked = 0;
    for (const x of X) for (const y of Y) {
      if (x < 0 || y < 0 || x >= de.clientWidth || y >= doc.defaultView.innerHeight) continue;
      asked++; const hit = doc.elementsFromPoint(x, y); if (shown(a, hit) && shown(b, hit)) return true;
    }
    return !asked;   // outside the window: no hit test there, report
  }
  // Two texts drawn over each other (more than 3px both ways)
  function laps(list) {
    const xs = []; for (const [e, ls] of list) for (const q of ls) xs.push([q, e]);
    xs.sort((a, b) => a[0].t - b[0].t);
    const near = [], out = [];
    for (let i = 0; i < xs.length; i++) for (let j = i + 1; j < xs.length && xs[j][0].t < xs[i][0].b - 3; j++) {
      const a = xs[i][0], b = xs[j][0]; if (xs[i][1] === xs[j][1]) continue;
      if (Math.min(a.b, b.b) - Math.max(a.t, b.t) > 3 && Math.min(a.r, b.r) - Math.max(a.l, b.l) > 3)
        near.push([xs[i][1], xs[j][1], { l: Math.max(a.l, b.l), t: Math.max(a.t, b.t), r: Math.min(a.r, b.r), b: Math.min(a.b, b.b) }]);
    }
    if (!near.length) return out;
    const doc = near[0][0].ownerDocument, st = doc.createElement('style');   // ⚠a hit test skips pointer-events:none
    st.textContent = '*,*::before,*::after{pointer-events:auto!important}'; doc.head.append(st);
    for (const [a, b, q] of near) if (painted(a, b, q)) out.push([a, b]);
    st.remove(); return out;
  }
  // ---- the pointer. Every `:hover` of the page also reads an attribute of the same weight, so many elements can be under the pointer at once, in one task.
  const HV = 'data-lkh', HVS = ':is(:hover, [' + HV + '])';   // as Chrome writes it back
  function hovered(doc) {   // selectors of the elements a :hover rule with a colour, a ground or an opacity hangs on
    const out = new Set(), walk = xs => { for (const r of xs) {
      if (r.selectorText && r.selectorText.includes(':hover')) {
        if (!r.selectorText.includes(HV)) r.selectorText = r.selectorText.replace(/:hover(?![\w-])/g, HVS);
        if (/(?:^|[\s;])(?:color|background[\w-]*|opacity|fill|--[\w-]+)\s*:/.test(r.style.cssText)) heads(r.selectorText).forEach(s => out.add(s));
      }
      if (r.cssRules && r.cssRules.length) walk(r.cssRules);
    } };
    for (const s of doc.styleSheets) walk(s.cssRules);
    return [...out];
  }
  // `.a .b:hover>.c` -> `.a .b`. ⚠A :hover inside :is()/:not()/:has() has no such head: the elements of its own list item are taken instead.
  function heads(sel) {
    const out = []; let i = -1;
    while ((i = sel.indexOf(HVS, i + 1)) >= 0) {
      let d = 0, a = i; for (; a > 0; a--) { const c = sel[a - 1]; if (c === ')' || c === ']') d++; else if (c === '(' || c === '[') { if (!d) break; d--; } else if (c === ',' && !d) break; }
      const h = sel.slice(a, i).trim(); out.push(!h || /[\s>+~]$/.test(sel.slice(a, i)) ? h + ' *' : h);
    }
    return out;
  }
  const btnOf = e => e.closest('button,[role=button],[role=tab],summary');

  // (b) any screen with the style on: font, shapes, contrast, cuts, overflow. o = {con: contrast too, skip: part checked elsewhere, min: fewest elements}
  function screen(root, doc, o) {
    doc = doc || document; still(doc);
    const de = doc.documentElement, bad = [], note = [], B = (e, w, v) => bad.push([typeof e === 'string' ? e : desc(e), w, v]);
    if (de.dataset.look !== 'bbs') return { bad: [['html', 'the style did not reach this screen', 'data-look ' + de.dataset.look, 1]], note, n: 0 };
    if (de.dataset.ink !== (o.ink || 'none')) return { bad: [['html', 'the colour set did not reach this screen', 'data-ink ' + de.dataset.ink, 1]], note, n: 0 };
    const set = inkOn(); shapes.clear();
    const rs = [...doc.querySelectorAll(root)].filter(vis);
    if (!rs.length) return { bad: [[root, 'missing', '', 1]], note, n: 0 };
    const els = under(rs).filter(e => vis(e) && !(o.skip && e.closest(o.skip)));
    if (els.length < (o.min || 1)) return { bad: [[root, 'nearly empty', els.length + ' elements, expected ' + o.min + ' or more', 1]], note, n: 0 };
    const T = texts(els), page = doc.scrollingElement, tk = tokens(doc), free = els.filter(e => !inKeep(e));
    const bar = doc.querySelector('header .hrow'), tb = set && bar ? tokens(doc, bar) : tk; if (tb !== tk) tb.end();   // the title line of the grey set has its own colours
    const draw = els.filter(e => inKeep(e) && (T.has(e) || e.localName === 'canvas'));
    const btns = free.filter(e => e.matches('button,[role=button]'));
    const lone = e => { const b = btnOf(e); if (!b || !word(b.textContent)) return null; for (const x of T.keys()) if (x !== e && b.contains(x) && word(x.textContent)) return null; return b; };   // the button whose only label this is
    const labels = new Map(); for (const e of T.keys()) if (!inKeep(e)) labels.set(e, lone(e));
    const boxed = b => { const s = css(b), n = ['Top', 'Right', 'Bottom', 'Left'].filter(k => px(s['border' + k + 'Width']) && s['border' + k + 'Style'] !== 'none' && rgba(s['border' + k + 'Color'])[3] > 0.05).length; return n === 4 || rgba(s.backgroundColor)[3] > 0.02; };
    const spill = (b, ls) => { const r = b.getBoundingClientRect(); return Math.round(Math.max(0, ...ls.map(q => Math.max(r.top - q.t, q.b - r.bottom, r.left - q.l, q.r - r.right)))); };
    // How far a box sticks out of the window at the side. ⚠<body> is overflow:hidden, so no page scroll tells; a box in its own scroller can be reached.
    const beyond = (b, W) => { const r = b.getBoundingClientRect(), x = Math.round(Math.max(r.right - W, -r.left)); if (x <= 1) return 0; for (let n = b.parentElement; n && n !== doc.body; n = n.parentElement) if (css(n).overflowX !== 'visible') return 0; return x; };
    const FONT = ['fontFamily', 'fontSize', 'fontWeight', 'letterSpacing'];
    const look = () => {
      const m = { cut: new Map(), draw: draw.map(e => FONT.map(k => css(e)[k]).join(' ')), side: new Set(), boxed: new Set(btns.filter(boxed)), page: page.scrollWidth - page.clientWidth };
      for (const e of labels.keys()) m.cut.set(e, cut(e));
      for (const e of free) if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth && /auto|scroll/.test(css(e).overflowX)) m.side.add(e);
      m.laps = laps([...m.cut].filter(([e, c]) => c[0] !== 2 && !ctl(e)).map(([e, c]) => [e, c[3]]));
      const W = de.clientWidth; m.off = new Map();
      for (const [e, c] of m.cut) if (c[3].length) { const x = Math.round(Math.max(...c[3].map(q => Math.max(q.r - W, -q.l)))); if (x > 1) m.off.set(e, x); }
      for (const b of btns) if (!m.off.has(b)) { const x = beyond(b, W); if (x > 1) m.off.set(b, x); }
      m.spill = new Map(); for (const [e, b] of labels) if (b && !ctl(e) && m.cut.get(e)[0] !== 2) m.spill.set(e, spill(b, lines(e)));
      return m;
    };
    const on = look(), low = o.con ? [...T].flatMap(([e, ps]) => off(e) ? [] : ps.map(p => [e, p, read(e, p)]).filter(x => x[2] != null && x[2] < 4.5)) : [];
    if (set && o.con) for (const e of T.keys()) if (isSvg(e) && onShape(e) === undefined) note.push([desc(e), 'text on a gradient: contrast not read', '']);
    if (set && o.con) bad.push(...grounds(els, doc));   // ⚠before raw(): it moves a rule added after the set was put on
    raw(false, doc);
    const was = look(), wasLow = low.map(([e, p]) => !set && inKeep(e) ? ratio(e, p) : null);
    raw(true, doc);
    // R1: the dot font, and drawings as in the default style
    for (const [e, ps] of T) if (!inKeep(e)) for (const p of ps) { const s = css(e, p); if (!/^"?NeoDGM"?,/.test(s.fontFamily) || s.fontSize !== '16px' || s.fontWeight !== '400') B(desc(e, p), 'font', s.fontSize + ' ' + s.fontWeight + ' ' + s.fontFamily.slice(0, 24)); }
    draw.forEach((e, i) => { if (on.draw[i] !== was.draw[i]) B(e, 'drawing font changed', was.draw[i].slice(0, 60) + ' -> ' + on.draw[i].slice(0, 60)); });
    // R2: corners, lines, buttons, the selected item
    for (const [e, p, s] of styles(els)) if (RAD.some(k => round(s.getPropertyValue(k))) || (!p && round(rx(e)))) B(desc(e, p), 'px corner', RAD.map(k => s.getPropertyValue(k)).filter(round)[0] || rx(e));
    for (const [e, p, s] of styles(free)) {
      if (isSvg(e) || s.borderTopLeftRadius === '50%' || (px(s.width) + px(s.height) === 0)) continue;   // a round spinner, a triangle made of borders
      const k = ['Top', 'Right', 'Bottom', 'Left'].find(k => { const w = px(s['border' + k + 'Width']), st = s['border' + k + 'Style']; return w > 1 && st !== 'none' && rgba(s['border' + k + 'Color'])[3] > 0 && !(st === 'double' && w === 3); });
      if (k) B(desc(e, p), 'thick line', k.toLowerCase() + ' ' + s['border' + k + 'Width'] + ' ' + s['border' + k + 'Style']);
    }
    const open = b => /^["']\[/.test(css(b, '::before').content), shut = b => /^["']\]/.test(css(b, '::after').content), sel = new Set();
    for (const e of free) {
      const on1 = e.matches('[role=tab][aria-selected=true],[role=option][aria-selected=true],[role=treeitem][aria-selected=true],[aria-pressed=true],[aria-current]:not([aria-current=false])') || (e.classList.contains('on') && css(e).cursor === 'pointer' && !e.matches('.rattnb'));   // .rattnb.on = there is something to answer
      if (!on1) continue;
      sel.add(e);
      // .ovbg = the level colour of a tab badge, form() checks it
      if (!word(e.textContent) || off(e) || [e, ...e.querySelectorAll('*')].some(x => PS.slice(1).some(p => /\[\*\]/.test(css(x, p).content)))) continue;   // an icon; a [*] switch
      const c1 = bar && bar.contains(e) ? tb : tk, g = css(e).backgroundColor, x = [...T.keys()].find(x => e.contains(x) && !x.closest('.ovbg') && !inKeep(x) && T.get(x).includes('') && word(x.textContent) && css(x).color !== c1.bg);
      if (g !== c1.inv) B(e, 'selected, not inverted', 'ground ' + g); else if (x) B(x, 'selected, text not inverted', css(x).color);
    }
    for (const b of btns) {
      if (sel.has(b) || !word(b.textContent)) continue;
      if (b.matches('.wkrgb:not(.on,[aria-pressed]),.atpb:not(.on,[aria-pressed]),.wsb')) { if (!open(b) || !shut(b)) B(b, 'button without its [ ]', 'before ' + css(b, '::before').content + ', after ' + css(b, '::after').content); }
      else if (was.boxed.has(b) && ![b, ...b.querySelectorAll('*')].some(open) && !PLAIN.some(([s]) => b.matches(s))) B(b, 'button with neither [ ] nor inversion', b.textContent.trim().replace(/\s+/g, ' ').slice(0, 24));
    }
    // R4: contrast, cuts, overflow. ⚠In a drawing the ground can be a sibling shape: in a tone its text is only compared with the default style, in a colour set it is read on that shape.
    low.forEach(([e, p, c], i) => { if (!inKeep(e)) B(desc(e, p), 'contrast', c); else if (set) B(desc(e, p), 'contrast in a drawing', c); else if (wasLow[i] == null || c < wasLow[i] - 0.01) B(desc(e, p), 'contrast in a drawing, lower than Default', c); else note.push([desc(e, p), 'contrast in a drawing, as in Default', c]); });
    for (const [e, c] of on.cut) {
      const d = was.cut.get(e), b = labels.get(e), v = c[1] + (c[2] ? ' ' + c[2] + 'px' : '');
      if (c[0] === 2) { if (d[0] !== 2) B(e, (b ? 'button' : 'text') + ' not visible any more', v); }
      else if (c[0] === 1) { if (b || !d[0]) B(e, (b ? 'button' : 'name') + ' cut', v); else note.push([desc(e), 'name cut, in Default too', v]); }
      const s = on.spill.get(e); if (s > 1 && !(was.spill.get(e) > 1)) B(e, 'label larger than its button', s + 'px');
    }
    const old = new Map(); was.laps.forEach(([a, b]) => { old.set(a, (old.get(a) || new Set()).add(b)); old.set(b, (old.get(b) || new Set()).add(a)); });
    for (const [a, b] of on.laps) if (!(old.get(a) && old.get(a).has(b))) B(a, 'text over other text', desc(b));
    for (const [e, x] of on.off) if (!(was.off.get(e) >= x - 1)) B(e, 'outside the window', x + 'px'); else note.push([desc(e), 'outside the window, in Default too', x + 'px']);
    if (on.page > 1) B('html', 'page overflows sideways', on.page + 'px');
    for (const e of on.side) if (!was.side.has(e)) B(e, 'panel overflows sideways', e.scrollWidth + ' > ' + e.clientWidth);
    if (o.hov) for (const [s, w, c] of pointer(els, doc)) B(s, w, c);
    tk.end();
    return { bad: pack(bad), note: pack(note), n: T.size };
  }
  // Text of everything a :hover rule changes, with the pointer on it. ⚠Elements inside one another are hovered in turn (outer without inner), side by side ones together.
  function pointer(els, doc) {
    const all = new Set(els), hot = new Set(), out = [];
    for (const s of hovered(doc)) { let xs; try { xs = doc.querySelectorAll(s); } catch { out.push([s, 'missing: a :hover selector this check cannot read', '']); continue; } for (const e of xs) if (all.has(e) && !off(e) && css(e).pointerEvents !== 'none') hot.add(e); }
    const set = inkOn(), calmG = set ? new Set(grounds(els, doc).map(String)) : null;
    const layers = [], told = new Map(); for (const e of hot) { let d = 0; for (let n = e.parentElement; n; n = n.parentElement) if (hot.has(n)) d++; (layers[d] = layers[d] || []).push(e); }
    const mark = xs => { const m = new Set(); for (const e of xs) for (let n = e; n && !m.has(n); n = n.parentElement) m.add(n); m.forEach(n => n.setAttribute(HV, '')); return () => m.forEach(n => n.removeAttribute(HV)); };
    for (const xs of layers) {
      if (!xs) continue;
      const own1 = new Set(xs), low = [], undo = mark(xs);
      if (set) for (const g of grounds(under(xs), doc)) if (!calmG.has(String(g))) { calmG.add(String(g)); out.push([g[0] + ':hover', g[1], g[2]]); }
      for (const [e, ps] of texts(under(xs))) if (!off(e)) for (const p of ps) { const c = read(e, p); if (c != null && c < 4.5) low.push([e, p, c]); }
      undo(); if (!low.length) continue;
      const calm = low.map(([e, p]) => read(e, p)), keep = low.map(([e]) => !set && inKeep(e)); let was = [];
      if (keep.includes(true)) { raw(false, doc); const u = mark(xs); was = low.map(([e, p], i) => keep[i] ? ratio(e, p) : null); u(); raw(true, doc); }
      low.forEach(([e, p, c], i) => {
        if (calm[i] != null && calm[i] < 4.5 && c >= calm[i] - 0.01) return;   // faint without the pointer too: reported by `contrast`
        if (keep[i] && was[i] != null && c >= was[i] - 0.01) return;
        const k = told.get(e) || told.set(e, {}).get(e); if (k[p] <= c + 0.01) return; k[p] = c;   // said already for the row around it
        let h = e; while (!own1.has(h)) h = h.parentElement;
        out.push([h === e ? desc(e) + ':hover' + p : name(h) + ':hover ' + desc(e, p), 'contrast under the pointer', c]);
      });
    }
    return out;
  }

  // R3: a 200 character «now» line in a card or a list row takes two lines, its title holds all of it, and the cards keep one height
  function longNow(box, paint) {
    const bad = [], q = s => [...document.querySelectorAll(s)].filter(vis), rows = plNowLive(SESS), kind = s => (s.dataset.nla ? 'subagent' : 'session') + ' now line';
    const G = 'Rewriting the checkout form validation and its tests so that every field reports its own message '.repeat(3).slice(0, 200).trim() + '.', undo = [], keys = new Map();
    for (const s of q(box + ' .plnow[data-nlk]')) { const x = rows.find(r => nowlKey(r) === s.dataset.nlk); if (!keys.has(kind(s)) && x) keys.set(kind(s), [x, s.dataset.nlk, s.dataset.nla]); }
    for (const k of ['session now line', 'subagent now line']) if (!keys.has(k)) bad.push([box, 'missing: ' + k, '', 1]);
    for (const [x, , a] of keys.values()) { const v = { k: 'bash', n: 'Bash', g: G, t0: Date.now() / 1000 - 5 }; if (a) { const m = x.nowa, o = m[a]; m[a] = v; undo.push(() => { m[a] = o; }); } else { const o = x.nowl; x.nowl = v; undo.push(() => { x.nowl = o; }); } }
    paint(); nowlRefresh(document.getElementById('feed'));
    for (const [k, [, key, a]] of keys) {
      const s = q(box + ' .plnow[data-nlk]').find(s => s.dataset.nlk === key && s.dataset.nla === a), h = s ? Math.round(s.getBoundingClientRect().height) : 0;
      if (!s || !s.textContent.includes(G)) bad.push([box, k + ' not repainted', '', 1]);
      else { if (h !== 44) bad.push([desc(s), k + ' of 200 characters', h + 'px high, not 44', 1]); if (!s.title.includes(G)) bad.push([desc(s), k + ' without its whole text on hover', s.title.slice(0, 40), 1]); }
    }
    if (box === '.ovw .ovc') bad.push(...heights());
    undo.forEach(f => f()); paint(); nowlRefresh(document.getElementById('feed'));
    return { bad, n: keys.size };
  }
  const heights = () => { const h = new Set([...document.querySelectorAll('.ovw .ovc')].filter(vis).map(e => e.offsetHeight)); return h.size === 1 ? [] : [['.ovw .ovc', 'cards of different heights', [...h].join('/') || 'no card', 1]]; };

  // (a) ---------------------------------------------------------------------
  // What only Overview has: the labels on a border and the double line. Fonts, contrast and cuts are screen() above.
  function overview() {
    const bad = [], q = s => [...document.querySelectorAll(s)];
    if (document.documentElement.dataset.look !== 'bbs') return { bad: [['html', 'data-look is not bbs', '', 1]], n: 0 };
    still(document);
    const tk = tokens(document), t1 = tk.inv, bg = tk.bg, need = tk.need; tk.end();
    const want = (s, f) => { const xs = q(s).filter(vis); if (!xs.length) bad.push([s, 'missing']); else if (f) xs.forEach(f); return xs; };
    // Shapes
    const edge = (e, st, w, col) => { const cs = getComputedStyle(e); for (const k of ['Top', 'Right', 'Bottom', 'Left']) {
      const s = cs['border' + k + 'Style'], x = px(cs['border' + k + 'Width']);
      if (!st.includes(s) || x !== w || (col && cs['border' + k + 'Color'] !== col)) { bad.push([desc(e), 'border', k.toLowerCase() + ' ' + x + 'px ' + s + ' ' + cs['border' + k + 'Color']]); return; } } };
    const inv = e => { const cs = getComputedStyle(e); if (cs.backgroundColor !== t1 || cs.color !== bg) bad.push([desc(e), 'not inverted', cs.color + ' on ' + cs.backgroundColor]); };
    want('.ovw .ovc.ovc-need', e => edge(e, ['double'], 3, need));
    want('.ovw .ovc:not(.ovc-need)', e => edge(e, ['solid', 'dashed'], 1));
    want('.ovw .ovtabs', e => edge(e, ['solid'], 1)); want('.ovw .ovgr>.tlgrp', e => edge(e, ['solid'], 1));
    want('#rail .mvb.on', inv); want('.ovw .ovtb.on', inv);
    if (inkOn()) want('header .hrow', e => {   // in a colour set it is one filled line across the window, also when it wraps
      const r = e.getBoundingClientRect(), W = document.documentElement.clientWidth, tt = tokens(document, e), g = getComputedStyle(e).backgroundColor, grey = document.documentElement.dataset.ink === 'grey'; tt.end();
      if (grey && (r.left > document.querySelector('header').getBoundingClientRect().left || r.right < W)) bad.push([desc(e), 'title line not full width', Math.round(r.left) + '-' + Math.round(r.right) + ' of ' + W]);
      if (grey ? g !== tt.bg || g === bg : tt.bg !== bg) bad.push([desc(e), 'title line without its ground', g]);
      for (const x of e.querySelectorAll('*')) { const q = x.getBoundingClientRect(); if (q.width && word(x.textContent) && (q.top < r.top - 1 || q.bottom > r.bottom + 1)) { bad.push([desc(x), 'outside the title line', Math.round(q.top - r.top) + ' to ' + Math.round(q.bottom - r.top) + ' of ' + Math.round(r.height)]); break; } }
    });
    for (const s of ['.ovw', '#rail', '#sbar', 'header']) want(s, r => { if (!word(r.textContent)) bad.push([s, 'missing: visible text']); });
    // Overflow: the page, the bar and the grid
    for (const e of [document.scrollingElement, ...q('#sbar,.ovw,.ovw .ovc,.ovw .ovtabs,.ovw .ovgr>.tlgrp')]) if (e.scrollWidth > e.clientWidth + 1) bad.push([desc(e), 'overflow', e.scrollWidth + ' > ' + e.clientWidth]);
    // Labels on a border: cut by an ancestor (what a scroll can reach is not cut), or lower than their own line
    let labels = 0;
    for (const s of ['.ovw .ovs1>*', '.ovw .ovtb', '.ovw .tlgrh>*']) want(s, e => {
      let r = e.getBoundingClientRect(); if (!r.width || !r.height) return;
      labels++;
      if (e.scrollHeight > e.clientHeight + 1 && e.clientHeight && getComputedStyle(e).overflowY !== 'visible') bad.push([desc(e), 'clipped label', e.clientHeight + ' of ' + e.scrollHeight + 'px high']);
      for (let n = e.parentElement; n; n = n.parentElement) {
        const cs = getComputedStyle(n), page = n === document.body;   // <body>'s overflow belongs to the page scroll
        if (!page && cs.overflowX === 'visible' && cs.overflowY === 'visible') continue;
        const o = page ? document.scrollingElement : n, b = page ? { top: 0, left: 0 } : n.getBoundingClientRect();
        const t = b.top + (page ? 0 : n.clientTop) - o.scrollTop, l = b.left + (page ? 0 : n.clientLeft) - o.scrollLeft;
        const cut = Math.max(t - r.top, l - r.left, r.bottom - (t + o.scrollHeight), r.right - (l + o.scrollWidth));
        if (cut > 1) { bad.push([desc(e), 'clipped label', 'by ' + name(n) + ' ' + Math.round(cut) + 'px']); return; }
        if (page) return;
        r = b;   // reachable by this scroll: from here on its box is what an outer one can cut
      }
    });
    if (!labels) bad.push(['.ovw', 'missing: labels on a border']);
    bad.push(...heights());
    return { bad: pack(bad), n: labels };
  }

  // Request form open: its buttons, every badge and the focus rings (3:1)
  function form() {
    const bad = [], q = s => [...document.querySelectorAll(s)].filter(vis), at = document.activeElement;
    still(document);
    const tk = tokens(document), col = tk.v, fill = tk.info, plain = tk.t3;
    const min = (e, p) => { const c = ratio(e, p); if (c == null || c < 4.5) bad.push([desc(e, p), 'contrast', c]); };
    const go = q('.ovw .fdpv .wkrgb.archok:not([disabled])'), bg = q('.ovw .ovtb .ovbg');
    if (!go.length) bad.push(['.ovw .fdpv', 'missing: an enabled «Confirm — send»']);
    go.forEach(e => { const c = getComputedStyle(e).backgroundColor; if (c !== fill) bad.push([desc(e), 'primary button not filled', c]); });
    q('.ovw .fdr .wkrgb:not([disabled])').forEach(e => ['', '::before', '::after'].forEach(p => min(e, p)));
    let lv = 0;
    bg.forEach(e => { const cs = getComputedStyle(e), c = col(cs.getPropertyValue('--ovbc')); if (c !== plain) lv++;
      min(e); if (cs.color !== c) bad.push([desc(e), 'badge without its level colour', cs.color + ', not ' + c]); });
    if (!lv) bad.push(['.ovw .ovbg', 'missing: a tab badge with a level']);
    tk.end();
    // Ring against what it is drawn on: the box itself when it is inset, else the ground around it
    for (const s of ['.ovw .ovtb.on', '#rail .mvb.on', '.ovw .ovc-need .tmgo', '.ovw .fdpv .wkrgb:not([disabled])']) {
      const xs = q(s); if (!xs.length) bad.push([s, 'missing']);
      xs.forEach(e => {
        e.focus({ preventScroll: true }); const cs = getComputedStyle(e), o = px(cs.outlineOffset);
        if (!e.matches(':focus-visible')) { bad.push([desc(e), 'no keyboard focus']); return; }
        let g = [0, 0, 0, 0]; for (let n = o < 0 ? e : e.parentElement; n; n = n.parentElement) g = over(g, rgba(getComputedStyle(n).backgroundColor));
        const a = lum(rgba(cs.outlineColor)), b = lum(over(g, [255, 255, 255, 1])), c = Math.round((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) * 100) / 100;
        if (cs.outlineStyle === 'none' || px(cs.outlineWidth) < 2 || c < 3) bad.push([desc(e), 'focus ring', cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + c + ':1']);
      });
    }
    if (at && at.focus && at !== document.body) at.focus({ preventScroll: true }); else document.activeElement.blur();
    return { bad: pack(bad), n: go.length + bg.length };
  }

  // The status bar hides whole parts to fit its width: what it hides now must be what a fresh fit hides. ⚠Cut text is not an overflow, so it is read here.
  function bar() {
    const el = document.getElementById('sbar'), read = () => { const q = [...el.querySelectorAll('*')];
      return [q.filter(e => e.classList.contains('sbh')).length, q.filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible' && e.getClientRects().length).length]; };
    if (!el || el.children.length < 4) return [['#sbar', 'missing: status bar parts', '', 1]];
    const a = read(); el._sh = null; buildSbar();   // _sh = the last HTML (setHtml): cleared, so the bar is built and fitted again
    const b = read(), bad = [];
    if (String(a) !== String(b)) bad.push(['#sbar', 'status bar not fitted', a[0] + ' parts hidden, ' + a[1] + ' cut; a fresh fit has ' + b[0] + ' hidden, ' + b[1] + ' cut', 1]);
    if (b[1]) bad.push(['#sbar', 'status bar text cut after a fresh fit', b[1] + ' part(s)', 1]);
    return bad;
  }

  // A saver stage, «Quota details» open: in a colour set the page keeps the ground of the set, and the badge reads at both ends of its pulse. ⚠Needs motion on: every other reading is made with it off.
  function saver(on) {
    if (!on) { sdrwSet(false); SV = saver.sv; buildSaver(SVST); return []; }
    saver.sv = SV; SV = null; buildSaver({ on: true, stage: 2, cap: 1, pct: 78, th: 50 }); sdrwSet(true);
    const box = document.querySelector('.saver.on'), els = box ? [...box.querySelectorAll('b,span,i')].filter(e => word(e.textContent) || e.localName === 'i') : [];
    if (els.length < 3 || !vis(box) || !document.body.classList.contains('svon')) return [['.saver.on', 'missing: saver badge', '', 1]];
    const bad = (document.documentElement.dataset.ink === 'none' ? [] : [document.body, ...document.querySelectorAll('.lside')]).filter(e => css(e).backgroundImage !== 'none').map(e => [desc(e), 'saver wash over the ground of the set', css(e).backgroundImage]), an = box.getAnimations({ subtree: true });
    if (!an.length) bad.push(['.saver.on', 'missing: the pulse does not run', '']);
    for (const t of [0, 1000]) { an.forEach(a => { a.pause(); a.currentTime = t; }); for (const e of els) { const r = ratio(e, ''); if (r < 4.5) bad.push([desc(e), 'contrast in the saver pulse', r]); } }
    return pack(bad);
  }

  // (c) ---------------------------------------------------------------------
  // The style on, a colour set on and off inside it (`ink`), and the style off again: nothing they did may stay. ⚠`refit` = through setLook, which also measures again and closes an open picker.
  const COL = ['color', 'background-color', 'background-image', 'border-top-color', 'border-right-color', 'border-bottom-color', 'border-left-color', 'fill', 'stroke', 'font-family', 'font-size'];
  function restored(root, doc, refit, ink) {
    doc = doc || document; still(doc);
    const bad = [], all = () => [...styles(under([...doc.querySelectorAll(root)]))].map(([e, p, s]) => [desc(e, p), COL.concat(RAD).map(k => s.getPropertyValue(k)).concat(p ? '' : rx(e))]);
    if (refit) { setLook('base'); if (ink) buildPeople(); }   // a repaint that was waiting for data happens now, not between the two readings; a set repaints the hidden people list too, as a tone does
    const a = all(); held = 'none'; if (refit) setLook('bbs'); else raw(true, doc);
    const on = doc.documentElement.dataset.look;
    if (ink) {
      if (refit) setInk(ink); else raw(true, doc, ink);
      if (doc.documentElement.dataset.ink !== ink) bad.push(['html', 'the colour set did not reach this screen', 'data-ink ' + doc.documentElement.dataset.ink]);
      if (refit) setInk('none');
    }
    if (refit) setLook('base'); else raw(false, doc);
    held = 'none'; const b = all();
    if (on !== 'bbs') bad.push(['html', 'the style did not reach this screen', 'data-look ' + on]);
    if (!a.length) bad.push([root, 'missing']);
    if (a.length !== b.length) bad.push([root, 'elements differ after «Default»', a.length + ' -> ' + b.length]);
    else a.forEach(([d, v], i) => { const j = v.findIndex((x, k) => x !== b[i][1][k]); if (j >= 0) bad.push([d, 'not restored after «Default»', (COL.concat(RAD)[j] || 'rx') + ' ' + v[j].slice(0, 30) + ' -> ' + b[i][1][j].slice(0, 30)]); });
    return { bad: pack(bad), n: a.length };
  }
  // A rule is taken out by giving it a selector nothing matches: same effect as deleting it, and it goes back unchanged. `want` = the rules on disk.
  function baseEqual(doc, want) {
    doc = doc || document;
    if (doc.documentElement.dataset.look !== 'base') return { bad: [['html', 'data-look is not base', '', 1]], n: 0 };
    const rs = [], walk = xs => { for (const r of xs) { if (r.selectorText && r.selectorText.includes('data-look')) rs.push(r); if (r.cssRules) walk(r.cssRules); } };
    for (const s of doc.styleSheets) walk(s.cssRules);
    if (rs.length !== want) return { bad: [['html', 'data-look rules on the page', rs.length + ', in the sheets ' + want, 1]], n: 0 };
    still(doc);
    const els = [...doc.querySelectorAll('*')].filter(e => !e.matches('head,head *,script,style'));
    const names = [...getComputedStyle(document.body)];
    const read = () => { const m = new Map(); for (const [e, p, cs] of styles(els)) { let o = m.get(e); if (!o) m.set(e, o = {}); o[p] = names.map(k => cs.getPropertyValue(k)); } return m; };
    const a = read(), sel = rs.map(r => r.selectorText);
    rs.forEach(r => { r.selectorText = 'x-none'; });
    const out = rs.every(r => r.selectorText === 'x-none'), b = read();
    rs.forEach((r, i) => { r.selectorText = sel[i]; });
    const bad = out && rs.every((r, i) => r.selectorText === sel[i]) ? [] : [['html', 'a data-look rule could not be taken out or put back']];
    for (const e of els) for (const p of PS) {
      const x = a.get(e)[p], y = b.get(e)[p];
      if (!x && !y) continue;
      if (!x || !y) { bad.push([desc(e, p), 'default style differs', 'text added or removed']); continue; }
      const i = x.findIndex((v, j) => v !== y[j]);
      if (i >= 0) bad.push([desc(e, p), 'default style differs', names[i] + ': ' + y[i].slice(0, 40) + ' -> ' + x[i].slice(0, 40)]);
    }
    return { bad: pack(bad), n: els.length };
  }
  // A veil dims the page behind it: solid, or gone, is a finding. ⚠Its box is listed in GROUND, so grounds() never reads it.
  function veil(root, name) {
    const e = document.querySelector(root), t = tokens(document, e), a = rgba(t.v('var(' + name + ')'))[3]; t.end();
    return { bad: a > 0 && a < 1 ? [] : [[desc(e), a ? 'the veil hides the page' : 'no veil', name + ' alpha ' + a, 1]], n: 1 };
  }
  return { screen, longNow, overview, form, bar, saver, restored, baseEqual, veil };
}
const KIT = `window.__LK=(${pageKit})(${[KEEP, PLAIN, GROUND, LITS].map(x => JSON.stringify(x)).join()});`;

// ---- helpers ---------------------------------------------------------------
const J = JSON.stringify;
const vis = (sel, doc = 'document') => `!!([...${doc}.querySelectorAll(${J(sel)})].find(e => e.getClientRects().length))`;
const click = sel => `(() => { const e = document.querySelector(${J(sel)}); if (!e) throw new Error('nothing to click: ' + ${J(sel)}); e.click(); return 1; })()`;
// Findings of a run. at = [view, width, tone]; a finding = [selector, what, value, count]
const fresh = () => ({ bad: [], note: [], n: { a: 0, b: 0, c: 0, d: 0, e: 0 },
  add(k, at, r) { for (const x of r.bad) this.bad.push([k, at, x]); for (const x of r.note || []) this.note.push([k, at, x]); this.n[k] += r.n || 0; },
  fail(k, at, sel, what, val = '') { this.bad.push([k, at, [sel, what, val, 1]]); } });
// true, or a finding: «not there» must never read as «nothing wrong»
const seen = async (P, expr, sel, res, k, at, ms = 8000) => { try { await until(() => P.ev(expr), ms, sel); return true; } catch { res.fail(k, at, sel, 'missing', 'after ' + ms / 1000 + ' s'); return false; } };
// Text (digits masked: ages tick) and element count unchanged for 2 samples; a page that never rests is measured anyway, in one task
async function rest(P, doc = 'document') {
  let prev = null, same = 0;
  for (const end = Date.now() + 2500; Date.now() < end && same < 2; await sleep(50)) {
    const s = await P.ev(`${doc}.querySelectorAll('*').length + '|' + ${doc}.defaultView.innerWidth + '|' + ${doc}.body.innerText.replace(/\\d+/g, '#').length`);
    same = s === prev ? same + 1 : 0; prev = s;
  }
}
async function shot(S, name) {
  const r = await S('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(path.join(SHOTS, name.replace(/[^\w.-]+/g, '_') + '.png'), Buffer.from(r.data, 'base64'));
}
async function open(cdp, base, tone, lang, look, w) {
  const [ink, kept] = SETS[tone] || ['none', tone];
  const P = await openApp(cdp, base, { name: tone, lang, prefs: { mbTone: kept, mbLook: look, 'chouette.rail': '0', ...(ink === 'none' ? {} : { mbInk: ink }) }, w, h: HEIGHT, dsf: 1, boot: KIT });
  await motion(P, 'reduce');
  await P.S('Emulation.setFocusEmulationEnabled', { enabled: true });   // ⚠pages share one browser; an unfocused one is throttled
  const t = await P.ev(`[document.documentElement.dataset.tone, document.documentElement.dataset.theme, document.documentElement.dataset.look, document.documentElement.dataset.ink].join()`);
  const want = (ink === 'grey' || tone === 'white' ? 'black,light,' : (ink === 'blue' ? 'black' : tone) + ',dark,') + look + ',' + ink;
  if (t !== want) throw new Error('page opened as ' + t + ', not ' + want);
  return P;
}
const size = (S, w) => S('Emulation.setDeviceMetricsOverride', { width: w, height: HEIGHT, deviceScaleFactor: 1, mobile: false });
// Rule or script broken on purpose (--selftest); returns the undo
const spoil = (P, css) => P.ev(`(() => { const s = document.createElement('style'); s.id = 'lkbad'; s.textContent = ${J(css)}; document.head.append(s); return 1; })()`);
const unspoil = P => P.ev(`(document.getElementById('lkbad').remove(), 1)`);

// ---- screens ---------------------------------------------------------------
// One list for every part that walks the screens. v = printed name, open = script that shows it, sel = a node it draws last, root = what is checked,
// close = script that hides it, over = an overlay (opened again at each width: a resize closes some), win = a window of its own, min = fewest elements.
const WIN = `Object.values(strWins).find(w => !w.closed)`, WD = `${WIN}.document`;
const CK = `(ARCH_CW && ARCH_CW.w && !ARCH_CW.w.closed ? ARCH_CW.w : null)`;
const FILE = `(() => { const f = [...${WD}.querySelectorAll('.srtt .dfi')]; f[f.length - 1].click(); return 1; })()`;
const TREE = { v: 'struct[source]', tab: 'struct', win: WIN, open: `strPopOpenTree(strOn[0], '')`, sel: '.srtt .dfi', then: FILE, sel2: '.srtc table', root: 'body', min: 40 };
const SCREENS = ctx => ({
  ov: [{ v: 'ov', tab: 'ov' }],
  // ⚠The list folds by itself under 1000px, but only at the next paint: both states are asked for by name
  pipe: [{ v: 'pipe', tab: 'pipe', open: `lsSet('chouette.plnowc', '0'); plPaint()`, now: ['.plw .plnl', 'plPaint()'] },
    { v: 'pipe[list folded]', tab: 'pipe', open: `lsSet('chouette.plnowc', '1'); plPaint()`, sel: '.plw .plnlrd', close: `lsSet('chouette.plnowc', '0'); plPaint()`, root: PAGE, min: 200 },
    { v: 'pipe[evaluation]', tab: 'pipe', over: 1, open: `document.querySelector('[data-pleval]').click()`, sel: '#plevp td', root: '#plevp', close: 'plEvalClose()', min: 20 }],
  time: [{ v: 'time', tab: 'time' }],
  struct: [{ v: 'struct', tab: 'struct' },
    // ⚠The demo server refuses the size view: the reply is made here by the real scanner on three small files
    { v: 'struct[size]', tab: 'struct', open: `(strCache[strCk(strOn[0])] = ${J(ctx.size)}, document.querySelector('.strseg [data-md]').click(), strErr = '', strRebuild(true), paintStruct())`, sel: '#feed canvas', close: `document.querySelector('.strseg [data-ma]').click()`, root: PAGE, min: 40 },
    { v: 'struct[checks]', tab: 'struct', win: CK, open: `archChkWinOpen(strOn[0])`, sel: '#ckroot button', root: 'body', min: 40 },
    TREE,
    // ⚠The demo root does not exist, so the server gives no sha: the edit box is opened on a stand-in; nothing is saved
    { ...TREE, v: 'struct[edit]', edit: `(FEATS.srcedit = true, Object.values(strTreeFc).forEach(g => { g.edit = { ok: true }; g.sha = '0'.repeat(64); }), srcEdStart(${WIN}._sp.tree), 1)`, sel3: '.sedt' }],
  tools: [{ v: 'tools', tab: 'tools' }, { v: 'tools[session tools]', tab: 'tools', open: click('[data-tlv=conn]'), sel: '#feed .mcpcst', close: click('[data-tlv=tools]'), root: PAGE, min: 100 }],
  br: [{ v: 'br', tab: 'br' }, { v: 'br[detail]', tab: 'br', open: click('#feed .brr'), sel: '#feed .brpan .brdh', close: click('#feed .brdb'), root: PAGE, min: 100 },
    { v: 'br[board]', tab: 'br', open: click('[data-bmd=board]'), sel: '[data-bmd=board].on', close: click('[data-bmd=wu]'), root: PAGE, min: 100 }],
  token: [{ v: 'token', tab: 'token' }], hist: [{ v: 'hist', tab: 'hist' }], retro: [{ v: 'retro', tab: 'retro' }], chat: [{ v: 'chat', tab: 'chat' }, ...[['room', `rcOpen('room:release')`, '#feed .row .bub'], ['dm', `rcOpen('dm')`, '#feed .row .bub'],
      ['search', `document.getElementById('q').value = 'total'; document.getElementById('q').dispatchEvent(new Event('input'))`, '#rooms .rmback']]
      .map(([n, open, sel]) => ({ v: 'chat[' + n + ']', tab: 'chat', open, sel, close: click('#rooms .rmback'), root: PAGE, min: 100 }))],
  cfg: ctx.cats.map(c => ({ v: 'cfg[' + c + ']', tab: 'hist', over: 1, open: `(document.getElementById('cfgm').hidden && document.getElementById('gear').click(), document.querySelector('#cfgm .cfgnv[data-cat="${c}"]').click())`,
    sel: `#cfgm .cfgpn[data-cat="${c}"] *`, root: '#cfgm', close: 'cfgClose()', min: 20 })),
  drawer: [{ v: 'drawer', tab: 'hist', over: 1, open: 'sesdrOpen(true, false)', sel: '#sesdr .sxw', root: '#sesdr', close: 'sesdrOpen(false)', min: 60 }],
  pop: [['status bar', `document.getElementById('sbar').click()`, '#sblpop *', '#sblpop', 'sblClose(false)', 5], ['alerts', 'openAlarm(true)', '#alarm .card,#alarm .cgrp,#alarm button', '#alarm', 'openAlarm(false)', 20],
    ['toast', 'toast(visCards()[0])', '#toasts .toast', '#toasts', `document.getElementById('toasts').replaceChildren()`, 4], ['confirm', `void uiConfirm('Write this file?', { body: '- old line\\n+ new line', ok: 'Write' })`, 'dialog[open] [data-ucf]', 'dialog[open]', 'ucfDone(false)', 4],
    ['prompt', `void uiPrompt('Name', { body: 'One line', value: 'abc' })`, 'dialog[open] .ucfi', 'dialog[open]', 'ucfDone(null)', 4], ['palette', 'cpOpen()', '#cmdk .cmdki', '#cmdk', 'cpClose()', 20],
    ['shortcuts', 'kbHelpOpen()', '#kbhelp dt', '#kbhelp', 'kbHelpClose()', 20], ['project picker', `document.querySelector('[data-ppk=hist]').click()`, '#ppop *', '#ppop', 'ppClose(false)', 10],
    ['file history', 'void fhOpen(SESS.find(x => x.cwd).cwd + "/src/checkout/Form.tsx")', '#fhp .fhb *', '#fhp', 'fhClose()', 6], ['tour', 'tourOpen(0)', '#tour .tourbub *', '#tour', 'tourEnd()', 6]]
    .map(([n, open, sel, root, close, min]) => ({ v: 'pop[' + n + ']', tab: 'hist', over: 1, open, sel, root, close, min, veil: n === 'tour' ? '--tour-dim' : '' })).concat({ v: 'pop[changes]', tab: 'ov', layer: 1, sel: '#ovcpb table.sbs', root: '#ovcp', close: `ovcpClose()`, min: 40 }),
  work: [{ v: 'work', url: ctx.work, sel: '#wkmb .aghd', root: 'body', min: 40 }],
  diff: [{ v: 'diff', url: ctx.diff, sel: '#dbody .dfi', root: 'body', min: 40 }],
});
const PAGE = 'body', SKIP = '#rail,#railtip,#sbar';   // the rail and the status bar are checked with Overview
const KEYS = ['ov', 'pipe', 'time', 'struct', 'tools', 'br', 'token', 'hist', 'retro', 'chat', 'cfg', 'drawer', 'pop', 'work', 'diff'];

async function tabTo(P, k, res, part, at) {
  const has = await P.ev(`!!document.querySelector('#mvw .mvb[data-mv="${k}"]')`);
  if (!has || !TABS[k]) { res.fail(part, at, 'tab ' + k, has ? 'no expected node listed in TABS' : 'missing: not on the page'); return false; }
  await P.ev(click(`#mvw .mvb[data-mv="${k}"]`));
  if (!(await seen(P, vis(TABS[k]), TABS[k], res, part, at))) return false;
  await rest(P); P.tab = k; return true;
}
const js = (P, x, gesture) => gesture ? P.S('Runtime.evaluate', { expression: x, userGesture: true }).then(r => { if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); }) : P.ev(`(() => { ${x}; return 1; })()`);
// Shows each screen of `list` at each of its widths and calls fn(screen, at, doc). A screen that does not come up is a finding.
async function walk(cdp, base, P, list, widths, tone, res, part, fn) {
  for (const s of list) {
    const at = [s.v, widths[0], tone];
    try {
      if (s.url) await P.S('Page.navigate', { url: base + s.url + '&autobar=0&tour=0&nosave=1' }).then(() => { P.tab = ''; });
      else if (P.tab !== s.tab && !(await tabTo(P, s.tab, res, part, at))) continue;
      let S = P.S, doc = 'document', up = false;
      const show = async at => {
        if (s.layer) {   // «Changes» layer: a box row that no session recorded opens a window instead, so try the next one
          await P.ev(`(window.loadDiff = () => {}, 1)`);
          for (let i = 0; i < 8; i++) { await P.ev(`(() => { const b = document.querySelectorAll('.ovw .ovgr .tlgri[data-tlgrf]')[${i}]; if (b) b.click(); return 1; })()`); if (await until(() => P.ev(vis('.ovcp.on .ovcpi')), 700, '').catch(() => false)) break; }
        } else if (s.open) await js(P, s.open, !!s.win);
        if (s.win) {
          if (!(await seen(P, `!!${s.win} && ${vis(s.sel, s.win + '.document')}`, s.sel, res, part, at))) return false;
          doc = s.win + '.document';
          for (const [act, sel] of [[s.then, s.sel2], [s.edit, s.sel3]]) if (act) { await P.ev(act); if (!(await seen(P, vis(sel, doc), sel, res, part, at))) return false; }
          const me = (await P.S('Target.getTargetInfo')).targetInfo.targetId, t = (await cdp.send('Target.getTargets')).targetInfos.filter(x => x.openerId === me).pop();
          if (!t) { res.fail(part, at, s.v, 'missing: window'); return false; }
          const { sessionId } = await cdp.send('Target.attachToTarget', { targetId: t.targetId, flatten: true }); S = (m, p) => cdp.send(m, p, sessionId);
          await S('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
        } else if (!(await seen(P, vis(s.sel || TABS[s.tab]), s.sel || TABS[s.tab], res, part, at))) return false;
        return up = true;
      };
      const hide = async () => { up = false; if (s.win) { await P.ev(`(() => { const w = ${s.win}; if (w) { w.onbeforeunload = null; try { w._sp && w._sp.tree && (w._sp.tree.edit = null); } catch {} w.close(); } return 1; })()`); await until(() => P.ev(`!${s.win}`), 3000, 'window closed'); } else if (s.close) await js(P, s.close); };
      for (const w of widths) {
        const here = [s.v, w, tone];
        if (s.over || !up) { if (up) await hide(); if (!s.win) { await size(S, w); if (!s.url) await rest(P); } if (!(await show(here))) break; }
        await size(S, w);
        if (!(await seen(P, `${doc}.defaultView.innerWidth === ${w}`, 'width ' + w, res, part, here))) continue;
        await rest(P, doc);
        if (!(await P.ev(vis(s.sel3 || s.sel2 || s.sel || TABS[s.tab], doc)))) { res.fail(part, here, s.sel || TABS[s.tab], 'missing at this width'); continue; }
        await fn(s, here, doc, S);
      }
      if (up) await hide();
      if (!s.url) await size(P.S, widths[0]);
    } catch (e) { res.fail(part, at, s.v, 'missing: could not be checked', String(e.message || e).split('\n')[0].slice(0, 160)); P.tab = ''; }
  }
}

// ---- parts -----------------------------------------------------------------
const fontIn = doc => `[...${doc}.fonts].some(f => /NeoDGM/.test(f.family) && f.status === 'loaded') && ${doc}.fonts.check('16px NeoDGM')`, FONT_IN = fontIn('document');   // ⚠check() alone is true for a font nobody declared
const scr = (root, doc, o) => `__LK.screen(${J(root)}, ${doc}, ${J(o)})`;
const OVR = '.ovw,#rail,#sbar,header';
async function overviewReady(P, res, at) {
  let ok = await seen(P, FONT_IN, 'dot font', res, 'a', at);
  for (const s of [TABS.ov, '.ovw .ovc.ovc-need', '.ovw .ovvd', '#sbar *']) ok = await seen(P, vis(s), s, res, 'a', at) && ok;
  await rest(P);
  return ok;
}
const reqForm = async (P, res, at) => {
  if (!(await seen(P, vis('.ovw .ovtp [data-fdreq]'), '.ovw .ovtp [data-fdreq]', res, 'a', at))) return false;
  await P.ev(click('.ovw .ovtp [data-fdreq]'));
  if (!(await seen(P, vis('.ovw .fdpv .wkrgb.archok'), '.ovw .fdpv .wkrgb.archok', res, 'a', at))) return false;
  await rest(P); return true;
};
const inkFor = tone => (SETS[tone] || ['none'])[0];   // the set a page of this run must carry
const motion = (P, value) => P.S('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value }] });
const saverOn = async P => { await motion(P, 'no-preference'); return P.ev('__LK.saver(true)'); }, saverOff = async P => { await P.ev('__LK.saver(false)'); await motion(P, 'reduce'); };
// Overview with every tab of its side box, the request form and the open rail, at each width. ⚠Shapes and sizes are the same in every tone of a language: six widths in
// two tones; the others at 1440, a colour set at 900 too, where the title line wraps.
async function partA(cdp, base, tone, lang, res) {
  const widths = SHAPE.includes(tone) ? WIDTHS : SETS[tone] ? [1440, 900] : [1440], P = await open(cdp, base, tone, lang, 'bbs', widths[0]);
  for (const w of widths) {
    const at = ['ov', w, tone], on = n => ['ov[' + n + ']', w, tone];
    const look = async (at, root = OVR) => { res.add('a', at, await P.ev(`__LK.overview()`)); res.add('a', at, await P.ev(scr(root, 'document', { con: true, hov: at[1] === 1440, ink: inkFor(tone) }))); };
    await size(P.S, w);
    await seen(P, `innerWidth === ${w}`, 'width ' + w, res, 'a', at);
    await overviewReady(P, res, at);
    res.add('a', at, { bad: await P.ev(`__LK.bar()`) });
    if ((SETS[tone] || tone === 'white') && w === 1440) { res.add('a', on('saver stage'), { bad: await saverOn(P) }); if (SHOTS) await shot(P.S, `ov-${tone}-${w}-saver`); await saverOff(P); await rest(P); }
    const tabs = await P.ev(`[...document.querySelectorAll('.ovw .ovtb[data-ovtab]')].map(b => b.dataset.ovtab)`);
    if (tabs.length < 2) res.fail('a', at, '.ovw .ovtb', 'missing: side box tabs', tabs.length);
    for (const t of tabs) {
      await P.ev(click(`.ovw .ovtb[data-ovtab="${t}"]`));
      await seen(P, vis(`.ovw .ovtb.on[data-ovtab="${t}"]`), `.ovtb.on[data-ovtab=${t}]`, res, 'a', on(t));
      await rest(P);
      if (t === tabs[0]) { res.add('b', at, await P.ev(`__LK.longNow('.ovw .ovc', ovPaint)`)); await look(at); } else await look(on(t), '.ovw .ovside');
      if (SHOTS) await shot(P.S, `ov-${tone}-${w}-${t}`);
      if (t !== 'pipe' || !(await reqForm(P, res, on('request form')))) continue;
      await look(on('request form'), '.ovw .ovside');
      res.add('a', on('request form'), await P.ev(`__LK.form()`));
      if (SHOTS) await shot(P.S, `ov-${tone}-${w}-form`);
      await P.ev(click('.ovw .fdpv [data-fdx]'));
      await seen(P, `!document.querySelector('.ovw .fdpv')`, 'request form closed', res, 'a', on('request form'));
    }
    if (tabs.length) await P.ev(click(`.ovw .ovtb[data-ovtab="${tabs[0]}"]`));
    // Open rail: its labels and the Attention list have no box while collapsed
    await P.ev(click('#railtg'));
    if (await seen(P, `document.getElementById('rail').classList.contains('open') && ${vis('#rattnl *')}`, '#rail.open #rattnl', res, 'a', on('rail open'))) { await rest(P); await look(on('rail open'), '#rail'); }
    if (SHOTS) await shot(P.S, `ov-${tone}-${w}-rail`);
    await P.ev(click('#railtg'));
    await seen(P, `!document.getElementById('rail').classList.contains('open')`, 'closed rail', res, 'a', on('rail open'));
  }
  await P.close();
}
// Every other screen with the style on. Widths are measured in two tones (one per language): sizes do not depend on the tone. Contrast is read in all four and in the two colour sets, at 1440.
async function partB(cdp, base, tone, lang, list, res) {
  const P = await open(cdp, base, tone, lang, 'bbs', 1440);
  await seen(P, FONT_IN, 'dot font', res, 'b', [list[0].v, 1440, tone]);
  const widths = SHAPE.includes(tone) ? [1440, ...WIDTHS.filter(w => w !== 1440)] : [1440];
  await walk(cdp, base, P, list, widths, tone, res, 'b', async (s, at, doc, S) => {
    if (at[1] === 1440 && await seen(P, fontIn(doc), 'dot font', res, 'b', at)) await rest(P, doc);   // a window loads the font by itself: widths of the fallback font mean nothing
    res.add('b', at, await P.ev(scr(s.root || PAGE, doc, { con: at[1] === 1440, hov: at[1] === 1440, skip: SKIP, min: s.min || 200, ink: inkFor(tone) })));
    if (s.veil) res.add('b', at, await P.ev(`__LK.veil(${J(s.root)}, ${J(s.veil)})`));
    if (s.now) res.add('b', at, await P.ev(`__LK.longNow(${J(s.now[0])}, () => ${s.now[1]})`));
    if (SHOTS) await shot(S, `${at[0]}-${tone}-${at[1]}`);
  });
  await P.close();
}
// Every screen in the default style, at 1440: the look rules change nothing, and nothing stays after the style was on (in two tones a colour set too, the one of the opposite ground).
async function partC(cdp, base, tone, lang, list, res) {
  const P = await open(cdp, base, tone, lang, 'base', 1440);
  await walk(cdp, base, P, list, [1440], tone, res, 'c', async (s, at, doc) => {
    res.add('c', at, await P.ev(`__LK.baseEqual(${doc}, ${RULES})`));
    res.add('c', at, await P.ev(`__LK.restored(${J(s.root || PAGE)}, ${doc}, ${!s.over && !s.layer}, ${J({ black: 'grey', white: 'blue' }[tone] || '')})`));
  });
  await P.close();
}

// (d, e) ⚠The demo server drops pref writes and an automated page never sends them, so the server's pref store is played here over CDP (Fetch):
// GET ui-prefs(.js) answers from `store`, POST changes it. The page's own code (UIS, app-head, 90) runs unchanged; navigator.webdriver reads false.
async function rawPage(cdp, base, store, how = {}) {
  const { browserContextId } = await cdp.send('Target.createBrowserContext', { disposeOnDetach: true });
  const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank', browserContextId });
  const { sessionId } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
  const S = (m, p) => cdp.send(m, p, sessionId), fonts = [], posts = [], byId = new Map();
  let rev = 1;
  const b64 = s => Buffer.from(s).toString('base64');
  cdp.ws.addEventListener('message', m => {
    const e = JSON.parse(m.data); if (e.sessionId !== sessionId) return;
    const p = e.params;
    if (e.method === 'Network.requestWillBeSent' && (p.type === 'Font' || /\.woff2?(\?|$)/.test(p.request.url))) { const f = { url: p.request.url, status: 0 }; fonts.push(f); byId.set(p.requestId, f); }
    if (e.method === 'Network.responseReceived' && byId.has(p.requestId)) byId.get(p.requestId).status = p.response.status;
    if (e.method !== 'Fetch.requestPaused') return;
    const js = /ui-prefs\.js/.test(p.request.url);
    let body = js ? `window.__UIP=${JSON.stringify(store)};window.__UIPREV=${rev};` : JSON.stringify({ rev, prefs: store });
    if (p.request.method === 'POST') {
      const j = JSON.parse(p.request.postData || '{}'), prev = rev++; posts.push(j);
      if (!how.drop) { Object.assign(store, j.set || {}); (j.del || []).forEach(k => delete store[k]); }
      body = JSON.stringify({ ok: true, rev, prev });
    }
    S('Fetch.fulfillRequest', { requestId: p.requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: js ? 'text/javascript' : 'application/json' }], body: b64(body) }).catch(() => {});
  });
  const ev = async expr => {
    const r = await S('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error('prefs page: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
    return r.result.value;
  };
  await Promise.all([S('Page.enable'), S('Runtime.enable'), S('Network.enable'), S('Fetch.enable', { patterns: [{ urlPattern: '*/api/ui-prefs*' }] })]);
  await S('Emulation.setDeviceMetricsOverride', { width: 1440, height: HEIGHT, deviceScaleFactor: 1, mobile: false });
  await S('Emulation.setFocusEmulationEnabled', { enabled: true });
  // Style, colour set and theme from the moment <body> exists (what a frame could have painted), and the font and ground of the first frame
  await S('Page.addScriptToEvaluateOnNewDocument', { source: `Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false });
    ${KIT} window.__seen = []; { const d = document, note = () => { const h = d.documentElement, v = h && h.dataset.look ? [h.dataset.look, h.dataset.ink, h.dataset.theme].join() : '(none)'; if (d.body && __seen[__seen.length - 1] !== v) __seen.push(v); };
    new MutationObserver(note).observe(d, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-look', 'data-ink', 'data-theme'] });
    const tick = () => { note(); if (!d.body) return requestAnimationFrame(tick); const r = d.getElementById('rail'); window.__ground = getComputedStyle(d.body).backgroundColor; window.__first = r ? getComputedStyle(r).fontFamily : ''; }; requestAnimationFrame(tick); }` + (how.boot || '') });
  const P = { S, ev, fonts, posts, load: async () => {
    await ev('(window.__old = 1, 1)');
    await S('Page.navigate', { url: base + '/?autobar=0&tour=0' });
    await until(() => ev(`!window.__old && document.readyState === 'complete' && ${vis('#mvw .mvb')} && document.getElementById('sbar').innerText.trim().length > 0 && typeof __first === 'string'`), 10000, 'prefs page first render');
  } };
  P.close = async () => { await cdp.send('Target.closeTarget', { targetId }).catch(() => {}); await cdp.send('Target.disposeBrowserContext', { browserContextId }).catch(() => {}); };
  return P;
}
const AT = `(({ look, tone, theme, ink }) => [look, tone, theme].concat(ink === 'none' ? [] : ink).join())(document.documentElement.dataset)`;   // look,tone,theme and the colour set, if one is on
const PREF = ['prefs', 1440, 'blue'];
async function pick(P, k, v, res) {
  if (!(await P.ev(vis('#cfgm .cfgnv')))) await P.ev(click('#gear'));
  await seen(P, vis('#cfgm .cfgnv[data-cat=disp]'), 'Settings', res, 'e', PREF); await P.ev(click('#cfgm .cfgnv[data-cat=disp]'));
  const sel = `#cfgm .strp[data-${k}="${v}"]`;
  if (!(await seen(P, vis(sel), sel, res, 'e', PREF))) return;
  const [x, y] = await P.ev(`(() => { const b = document.querySelector(${JSON.stringify(sel)}); b.scrollIntoView({ block: 'center' }); const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
  for (const type of ['mousePressed', 'mouseReleased']) await P.S('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1 });
  await seen(P, `document.querySelector(${JSON.stringify(sel)}).classList.contains('on')`, sel + '.on', res, 'e', PREF, 2000);
}
// What both pref runs do and compare: the attributes, a stored pref, a reload that must not flash
function steps(P, store, res) {
  const E = what => res.fail('e', PREF, 'html', what);
  const is = async (want, when) => { const v = await P.ev(AT); res.n.e++; if (v !== want) E(when + ': ' + v + ' (expected ' + want + ')'); };
  const saved = (k, v, when) => until(() => store[k] === v, 3000, '').catch(() => E(when + ': ' + k + ' stored as ' + store[k] + ' (expected ' + v + ')'));
  const fitted = async when => { await rest(P); res.add('a', ['prefs: ' + when, 1440, 'blue'], { bad: await P.ev(`__LK.bar()`) }); };
  const reload = async (want, when) => {
    await P.load(); await is(want, when);
    if (want.startsWith('bbs')) await seen(P, FONT_IN, 'dot font: ' + when, res, 'd', PREF);
    await fitted(when);
    const [s, f, g, now] = await P.ev('[__seen, __first, __ground, getComputedStyle(document.body).backgroundColor]'), [look, , theme, ink = 'none'] = want.split(','), only = [look, ink, theme].join();
    if (s.length !== 1 || s[0] !== only) E(when + ': style, set and theme from <body> on were ' + JSON.stringify(s) + ' (expected only ' + only + ')');
    if (g !== now) E(when + ': the first frame has the ground ' + g + ', later ' + now);
    if (/NeoDGM/.test(f) !== (look === 'bbs')) E(when + ': the first frame has the ' + (look === 'bbs' ? 'default' : 'dot') + ' font on the rail');
  };
  return { is, saved, fitted, reload };
}
async function partDE(cdp, base, res, how = {}, quick = false) {
  const store = { _v: '1', mbLang: 'en', mbTone: 'blue', mbToneDk: 'blue' };
  const P = await rawPage(cdp, base, store, how);
  const E = what => res.fail('e', PREF, 'html', what), D = what => res.fail('d', PREF, 'NeoDGM', what), { is, saved, fitted, reload } = steps(P, store, res);
  await reload('base,blue,dark', 'first load');
  if (how.css) await spoil(P, how.css);
  for (const k of quick ? ['ov'] : Object.keys(TABS)) { await P.ev(click(`#mvw .mvb[data-mv="${k}"]`)); await seen(P, vis(TABS[k]), 'tab ' + k, res, 'd', PREF); await rest(P); }
  res.n.d++;
  if (P.fonts.length) D('default style: ' + P.fonts.length + ' font request(s): ' + P.fonts[0].url);
  P.fonts.length = 0;
  await pick(P, 'look', 'bbs', res);
  await is('bbs,blue,dark', 'after the pick');
  await seen(P, FONT_IN, 'dot font after the pick', res, 'd', PREF);
  res.n.d++;
  if (P.fonts.length !== 1 || P.fonts[0].status !== 200 || !P.fonts[0].url.startsWith(base + '/fonts/')) D('style on: font requests ' + JSON.stringify(P.fonts) + ' (expected one 200 from this server)');
  await fitted('after the pick');
  await saved('mbLook', 'bbs', 'after the pick');
  await reload('bbs,blue,dark', 'reload after the pick');
  if (!quick) {
    await pick(P, 'tone', 'grey', res); await is('bbs,grey,dark', 'tone switch with the style on'); await saved('mbTone', 'grey', 'tone switch');
    await pick(P, 'tone', 'white', res); await is('bbs,grey,light', 'white tone with the style on'); await saved('mbTone', 'white', 'tone switch');
    await reload('bbs,black,light', 'reload after the tone switch');
    await pick(P, 'look', 'base', res); await is('base,black,light', 'back to Default'); await fitted('back to Default'); await saved('mbLook', undefined, 'back to Default');
    await reload('base,black,light', 'reload after Default');
    if (store.mbTone !== 'white' || store.mbToneDk !== 'grey') E('a style pick changed the stored tone: ' + store.mbTone + '/' + store.mbToneDk);
  }
  await P.close();
}
// A colour set picked in Settings: it stays over a reload and a style switch, the tone row waits, and «follow» brings the stored tone back.
async function partInk(cdp, base, res, how = {}, quick = false) {
  const store = { _v: '1', mbLang: 'en', mbTone: 'white', mbToneDk: 'grey', mbLook: 'bbs' }, P = await rawPage(cdp, base, store, how);
  const E = what => res.fail('e', PREF, 'html', what), kept = when => { if (store.mbTone !== 'white' || store.mbToneDk !== 'grey') E(when + ': the stored tone is ' + store.mbTone + '/' + store.mbToneDk + ' (expected white/grey)'); };
  const { is, saved, reload } = steps(P, store, res);
  const ground = () => P.ev(`getComputedStyle(document.body).backgroundColor`), row = async (want, when) => {   // the tone row: its stored option marked, and usable or not
    res.n.e++; const v = await P.ev(`[...document.querySelectorAll('#cfgm .strp[data-tone]')].filter(b => b.classList.contains('on') || !b.disabled).map(b => b.dataset.tone + (b.classList.contains('on') ? '*' : '') + (b.disabled ? '-' : '')).join()`);
    if (v !== want) E(when + ': tone row ' + v + ' (expected ' + want + ')'); };
  await reload('bbs,black,light', 'white tone, no set'); const was = await ground();
  await pick(P, 'ink', 'blue', res); await is('bbs,black,dark,blue', 'blue picked'); await saved('mbInk', 'blue', 'blue picked'); await row('white*-', 'blue picked'); kept('blue picked');
  await reload('bbs,black,dark,blue', 'reload with blue'); const blue = await ground();
  if (quick) return P.close();
  await pick(P, 'ink', 'grey', res); await is('bbs,black,light,grey', 'grey picked'); await saved('mbInk', 'grey', 'grey picked'); const grey = await ground();
  if (new Set([was, blue, grey]).size !== 3) E('a set without its own ground: ' + [was, blue, grey].join(' | '));
  await pick(P, 'look', 'base', res); await is('base,grey,light', 'Default over a set'); kept('Default over a set');
  await pick(P, 'look', 'bbs', res); await is('bbs,black,light,grey', 'Dial-up BBS again'); await saved('mbInk', 'grey', 'Dial-up BBS again');
  await pick(P, 'ink', 'none', res); await is('bbs,grey,light', 'back to «follow»'); await saved('mbInk', undefined, 'back to «follow»'); await row('black,grey,blue,white*,system', 'back to «follow»'); kept('back to «follow»');
  if (await ground() !== was) E('back to «follow»: the ground is ' + await ground() + ', before the set it was ' + was);
  await reload('bbs,black,light', 'reload after «follow»');
  await pick(P, 'tone', 'grey', res); await is('bbs,grey,dark', 'a tone after the set');
  await P.close();
}

// Pages of one tone. More pages = less wall time; each has its own renderer process.
const GROUPS4 = [['pipe', 'time'], ['struct'], ['tools', 'br', 'token'], ['hist', 'retro', 'chat'], ['cfg'], ['drawer', 'work', 'diff'], ['pop']];
const GROUPS1 = [['ov', 'pipe', 'time', 'struct', 'tools', 'br', 'token'], ['hist', 'retro', 'chat', 'cfg', 'drawer', 'pop', 'work', 'diff']];

// ---- runs ------------------------------------------------------------------
const TITLE = { a: 'Overview', b: 'every screen with the style on', c: 'default style unchanged', d: 'font requests', e: 'pick, reload, first paint' };
const ONLY = argv.includes('--only') ? (argv[argv.indexOf('--only') + 1] || '').split(',').filter(Boolean) : null;
if (ONLY && (!ONLY.length || ONLY.some(k => !KEYS.includes(k)))) { console.error('look_check: --only takes one or more of ' + KEYS.join(',')); process.exit(2); }

// What the screens need from a server: /diff and /work addresses, the Settings categories, a size-view reply
async function context(cdp, base, sb) {
  const st = await (await fetch(base + '/api/state')).json(), ses = (st.sessions || []).find(x => x.cwd && (x.sub || []).length);
  if (!ses) throw new Error('demo /api/state has no session with a subagent');
  const cwd = encodeURIComponent(ses.cwd), dir = path.join(sb.TMP, 'size', 'app'), home = path.join(sb.TMP, 'home');
  fs.mkdirSync(dir, { recursive: true });
  for (const n of ['one', 'two', 'three']) fs.writeFileSync(path.join(dir, n + '.py'), Array.from({ length: 6 }, (_, i) => `def ${n}_step_${i}(x):\n    y = x + ${i}\n    return y\n\n`).join(''));
  const env = { ...process.env, HOME: home, MAILBOX_DIR: path.join(home, 'data'), PYTHONDONTWRITEBYTECODE: '1' }; delete env.CLAUDE_CONFIG_DIR;
  const r = spawnSync('/usr/bin/python3', ['-c', 'import json,sys\nfrom chouette import structure as s\nprint(json.dumps(s._structure_at(sys.argv[1], 0)))', path.dirname(dir)], { cwd: ROOT, env, encoding: 'utf8', timeout: 20000 });
  const size = JSON.parse(r.stdout.trim().split('\n').pop() || '{}'); if (!size.ok) throw new Error('no size-view reply: ' + r.stderr.slice(-300));
  const P = await open(cdp, base, 'black', 'ko', 'base', 1440); await P.ev(click('#gear')); await until(() => P.ev(vis('#cfgm .cfgnv')), 8000, 'Settings');
  const [cats, tabs] = await P.ev(`[[...document.querySelectorAll('#cfgm .cfgnv')].map(b => b.dataset.cat), [...document.querySelectorAll('#mvw .mvb')].map(b => b.dataset.mv)]`); await P.close();
  return { diff: '/diff?cwd=' + cwd, work: '/work?cwd=' + cwd + '&tid=' + encodeURIComponent(ses.sub[0].tid), size, cats, tabs };
}
async function boot(name) {
  const sb = sandbox(name), [base, ws] = await Promise.all([sb.startDemo(), sb.startChrome()]), cdp = new CDP(ws);
  await cdp.open(); return { sb, base, cdp };
}

// One line per screen, selector and message: `screen · widths · tones · selector · what · value`
function report(res, k, max) {
  const rows = new Map();
  for (const [p, [v, w, t], [sel, what, val, n]] of res) if (p === k) { const id = [v, sel, what].join('\0'), o = rows.get(id) || rows.set(id, { v, sel, what, val, n: 0, w: new Set(), t: new Set() }).get(id); o.w.add(w); o.t.add(t); o.n = Math.max(o.n, n || 1); if (/^[\d.]+:1$/.test(val) && parseFloat(val) < parseFloat(o.val)) o.val = val; }
  const ORD = [...WIDTHS, ...RUNS.map(t => t[0])], by = new Map(), all = (s, full) => s.size >= full ? 'all' : [...s].sort((a, b) => ORD.indexOf(a) - ORD.indexOf(b)).join(',');
  for (const o of rows.values()) by.set(o.v, (by.get(o.v) || []).concat([[o.v, all(o.w, WIDTHS.length), all(o.t, RUNS.length), o.sel, o.what, String(o.val).replace(/\s+/g, ' ') + (o.n > 1 ? ' (x' + o.n + ')' : '')].filter(x => x !== '').join(' · ')]));
  for (const xs of by.values()) { xs.slice(0, max).forEach(x => console.log('    ' + x)); if (xs.length > max) console.log('    ... ' + (xs.length - max) + ' more on this screen (--only lists all)'); }
  return rows.size;
}

// Each break must add a finding of its own check that was not there before it, so this also works while a screen is still red.
async function selftest(X) {
  const [{ cdp, base, sb }, two] = X, ctx = await context(cdp, base, sb), all = SCREENS(ctx), at = ['selftest', 1440, 'black'], L = 'html[data-look=bbs][data-ui][data-ui]';
  const rows = [], str = xs => xs.map(x => [x[0], x[1], x[2]].join(' · '));
  const row = (part, what, before, after, re) => { const hit = str(after).find(x => re.test(x) && !str(before).includes(x)); rows.push(!!hit); console.log((hit ? 'CAUGHT ' : 'MISSED ') + part + ' ' + what + ' -> ' + (hit || str(after)[0] || 'no finding').slice(0, 170)); };
  const css = async (P, part, get, list) => { const was = await get(); for (const [what, rule, re] of list) { await spoil(P, rule); row(part, what, was, await get(), re); await unspoil(P); } };
  const pre = fresh();
  const ovw = async () => {
    const P = await open(cdp, base, 'black', 'ko', 'bbs', 1440); await overviewReady(P, pre, at);
    const get = async () => (await P.ev(`__LK.overview()`)).bad.concat((await P.ev(scr(OVR, 'document', { con: true }))).bad);
    await css(P, 'a', get, [
      ['low contrast', `${L} .ovw .ovs1 *{color:var(--nx-rule)!important}`, /ovs1.* · contrast/],
      ['wrong size', `${L} body #sbar *{font-size:15px!important}`, /sbar.* · font · 15px/],
      ['clipped label', `${L} .ovw .ovc{overflow:hidden!important}`, /clipped label/],
      ['overflow', `${L} .ovw .ovsl{width:3000px!important}`, / · overflow/],
      ['missing card', `${L} .ovw .ovc-need{display:none!important}`, /ovc-need · missing/],
      ['cards of different heights', `${L} .ovw .ovsl{grid-auto-rows:auto!important;align-items:start!important}${L} .ovw .ovc-need{padding-bottom:60px!important}`, /different heights/]]);
    const now = async () => (await P.ev(`__LK.longNow('.ovw .ovc', ovPaint)`)).bad;
    await css(P, 'b', now, [['«now» line on one line', `${L} .ovw .nlg{display:block!important;white-space:nowrap!important}`, /session now line of 200 characters · 22px/]]);
    await P.ev(click('.ovw .ovtb[data-ovtab=pipe]')); await reqForm(P, pre, at);
    await css(P, 'a', async () => (await P.ev(`__LK.form()`)).bad, [
      ['primary button without its fill', `${L} .ovw .fdr .wkrgb.archok{background:none!important}`, /primary button not filled/],
      ['tab badge without its level', `${L} .ovw .ovbg{color:var(--nx-t1)!important}`, /badge without its level colour/],
      ['focus ring on an inverted tab', `${L} #feed .ovw .ovtb.on:focus-visible{outline-offset:-2px!important}`, /ovtb.* · focus ring/]]);
    await P.ev(`(document.querySelectorAll('#sbar .sbh').forEach(e => e.classList.remove('sbh')), 1)`); row('a', 'status bar not fitted', [], await P.ev(`__LK.bar()`), /status bar not fitted/);
    await P.close();
  };
  const tab = async () => {
    const P = await open(cdp, base, 'black', 'ko', 'bbs', 1440); await tabTo(P, 'pipe', pre, 'b', at); await seen(P, FONT_IN, 'dot font', pre, 'b', at);
    const get = async () => (await P.ev(scr(PAGE, 'document', { con: true, skip: SKIP, min: 200 }))).bad;
    await css(P, 'b', get, [
      ['15px on one tab', `${L} body #feed .plw *{font-size:15px!important}`, / · font · 15px/],
      ['dot font in the canvas', `${L} .plcv *{font-family:NeoDGM!important}`, /drawing font changed/],
      ['button without its bracket', `${L} body #feed .wkrgb::before{content:none!important}`, /button without its \[ \]/],
      ['selected item not inverted', `${L} body .wkrgb.on{background:none!important;color:var(--nx-t1)!important}`, /selected, not inverted/],
      ['faint selected text', `${L} body .wkrgb.on{color:var(--nx-t2)!important}`, /wkrgb.* · contrast/],
      ['3000px panel', `${L} body #feed .plw .plnl{overflow-x:auto!important}${L} body #feed .plw .plnl>*{min-width:3000px!important}`, /panel overflows sideways|page overflows/],
      ['12px-high button', `${L} body #feed .wkrgb{height:12px!important;min-height:0!important;line-height:12px!important;overflow:hidden!important}`, /wkrgb.* · (button cut|label larger)/],
      ['name squeezed to 40px', `${L} body #feed .plnl .plnli b{display:block!important;width:40px!important;white-space:nowrap!important;overflow:hidden!important}`, / · name cut/],
      ['thick line', `${L} body #feed .plw .plnl{border-left:3px solid var(--nx-t1)!important}`, /thick line/],
      ['text over other text', `${L} body #feed .plnl .plnow{margin-top:-20px!important}`, /text over other text/]]);
    await css(P, 'b', async () => (await P.ev(scr(PAGE, 'document', { hov: true, skip: SKIP, min: 200 }))).bad, [
      ['faint text under the pointer', `${L} body #feed .wkrgb:not(.on):hover{color:var(--nx-rule)!important}`, /wkrgb[^ ]*:hover · contrast under the pointer/],
      ['faint child text of a hovered row', `${L} body #feed .plnli:hover b *{color:var(--nx-rule)!important}`, /plnli[^ ]*:hover .*tlp.* · contrast under the pointer/],
      ['text pushed out of the window', `${L} body #tbar{position:relative;left:1300px!important}`, /outside the window/]]);
    const was = await get(); await P.ev('(window.__sq = lookSquare, __sq(document, false), window.lookSquare = () => {}, 1)');
    row('b', 'px corner', was, await get(), /px corner/); await P.ev('(window.lookSquare = __sq, lookSquare(document, true), 1)');
    await css(P, 'b', async () => (await P.ev(`__LK.longNow('.plw .plnl', plPaint)`)).bad, [['«now» line of the list on one line', `${L} body .plw .plnl .plnow{display:block!important;white-space:nowrap!important}`, /now line of 200 characters/]]);
    const gone = fresh(); await walk(cdp, base, P, [{ v: 'gone', tab: 'pipe', open: '1', sel: '#not-there', root: PAGE }], [1440], 'black', gone, 'b', async () => {});
    row('b', 'screen that does not come up', [], gone.bad.map(x => x[2]), /not-there · missing/);
    await walk(cdp, base, P, all.br.filter(s => s.v === 'br[detail]'), [1100], 'black', pre, 'b', async (s, at, doc) => {
      const pane = '.brpan.brdt', on = async () => (await P.ev(scr(PAGE, doc, { skip: SKIP, min: 100 }))).bad;
      await css(P, 'b', on, [
        ['docked pane without its ground', `${L} body #feed ${pane}{background:none!important}`, /text over other text/],
        ['docked pane half transparent', `${L} body #feed ${pane}{opacity:.5!important}`, /text over other text/],
        ['worded button without [ ] outside the shared classes', `${L} body #feed .brdb::before{content:none!important}`, /brdb.* · button with neither/]]);
    });
    await size(P.S, 1440);
    await tabTo(P, 'token', pre, 'b', at); await seen(P, vis('#feed .atpb.on'), '#feed .atpb.on', pre, 'b', at);
    await css(P, 'b', async () => (await P.ev(scr(PAGE, 'document', { skip: SKIP, min: 40 }))).bad, [
      ['selected range button not inverted', `${L} body .atpb.on{background:none!important;color:var(--nx-t1)!important}`, /atpb.* · selected, not inverted/]]);
    await P.close();
  };
  const map = async () => {
    const P = await open(two.cdp, two.base, 'black', 'ko', 'bbs', 1440), list = all.struct.filter(s => /^struct(\[size\])?$/.test(s.v));
    await walk(two.cdp, two.base, P, list, [1440], 'black', pre, 'b', async (s, at, doc) => {
      const get = async () => (await P.ev(scr(PAGE, doc, { skip: SKIP, min: 40 }))).bad, size = s.v !== 'struct';
      await css(P, 'b', get, [size ? ['dot font in the size drawing', `${L} body #feed canvas{font-family:NeoDGM!important}`, /canvas.* · drawing font changed/] : ['dot font in the map', `${L} #feed .archbody svg *{font-family:NeoDGM!important}`, /drawing font changed/]]);
      if (!size) await css(P, 'b', async () => (await P.ev(scr(PAGE, doc, { hov: true, skip: SKIP, min: 40 }))).bad, [['faint text in a hovered drawing', `${L} #feed .archbody svg:hover text{fill:var(--nx-rule)!important}`, /:hover .* · contrast under the pointer/]]);
    });
    // The inside of the chat, and every width: a break only one of them shows
    await spoil(P, `${L} body #feed .row .bub *{font-size:15px!important}`);
    await walk(two.cdp, two.base, P, all.chat.slice(1), [1440], 'black', pre, 'b', async (s, at, doc) =>
      row('b', 'wrong size inside ' + s.v, [], (await P.ev(scr(PAGE, doc, { skip: SKIP, min: 100 }))).bad, / · font · 15px/));
    if (all.chat.length !== 4) row('b', 'chat: list, room, direct message and search', [], [], /./);
    await unspoil(P);
    for (const w of [1536, 1000]) {
      const r = fresh(); await spoil(P, `@media (width:${w}px){${L} body #tbar{position:relative;left:900px!important}}`);
      await walk(two.cdp, two.base, P, all.hist, WIDTHS, 'black', pre, 'b', async (s, at, doc) => { r.add('b', at, await P.ev(scr(PAGE, doc, { skip: SKIP, min: 40 }))); });
      row('b', 'break at ' + w + 'px only', [], r.bad.filter(x => x[1][1] === w).map(x => x[2]), / · outside the window/); await unspoil(P);
    }
    await P.close();
  };
  const def = async () => {
    const P = await open(two.cdp, two.base, 'black', 'ko', 'base', 1440); await tabTo(P, 'hist', pre, 'c', at);
    const eq = async n => (await P.ev(`__LK.baseEqual(document, ${n || RULES})`)).bad, back = async () => (await P.ev(`__LK.restored('body', document, true)`)).bad;
    await spoil(P, 'html[data-look=base][data-ui] #feed .hsr{letter-spacing:1px}');
    row('c', 'rule that reaches the default style', [], await eq(RULES + 1), /letter-spacing/); await unspoil(P);
    row('c', 'rule missing on the page', [], await eq(RULES + 1), /data-look rules on the page/);
    const was = await back(); await P.ev('(window.__sq = lookSquare, window.lookSquare = (d, on) => { if (on) __sq(d, on); }, 1)');
    row('c', 'corners stay square after «Default»', was, await back(), /not restored/); await P.ev('(window.lookSquare = __sq, lookSquare(document, false), 1)');
    const set = async () => (await P.ev(`__LK.restored('body', document, true, 'grey')`)).bad, was2 = await set(); await P.ev('(window.__ik = inkSheet, window.inkSheet = (d, k) => { if (k) __ik(d, k); }, 1)');
    row('c', 'colours of a set stay after «Default»', was2, await set(), /not restored/);
    await P.close();
  };
  // The colour sets: each on its own page, with what the four tones cannot show
  const sets = async () => {
    const tint = LITS.find(c => { const v = /^#[0-9a-f]{6}$/.test(c) ? [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)) : [0]; return Math.min(...v) > 200 && Math.max(...v) - Math.min(...v) > 24; });   // a light tint written in the sheets
    const scan = (P, ink, o = {}, doc = 'document') => async () => (await P.ev(scr(PAGE, doc, { con: true, skip: SKIP, min: 40, ink, ...o }))).bad;
    const G = await open(cdp, base, 'set-grey', 'en', 'bbs', 1440); await overviewReady(G, pre, at); await size(G.S, 900); await rest(G);
    await css(G, 'a', async () => (await G.ev(`__LK.overview()`)).bad, [
      ['title line of the grey set inside its padding', `${L} header:not(#x):not(#y) .hrow{margin:0!important}`, /hrow.* · title line not full width/],
      ['title line on the page ground', `${L} header:not(#x):not(#y) .hrow{background:none!important}`, /title line without its ground/]]);
    await css(G, 'a', async () => { const r = await saverOn(G); await saverOff(G); return r; }, [
      ['saver wash over the grey page', `${L} body.svon{background-image:linear-gradient(#cdc6b8,#cdc6b8)!important}`, /body\S* · saver wash/],
      ['saver title in its pulse colours', `${L} .saver.on b{--svp:#ffe6a8!important}`, /contrast in the saver pulse/]]);
    await size(G.S, 1440); await tabTo(G, 'pipe', pre, 'b', at); await seen(G, FONT_IN, 'dot font', pre, 'b', at);
    await css(G, 'b', scan(G, 'grey'), [['tint of the sheets not moved into the grey set (' + tint + ')', `${L} body #feed .plw .plnl{background:${tint}!important}`, /plnl · ground outside the set/]]);
    await G.ev('(tourOpen(0), 1)'); await seen(G, vis('#tour .tourbub *'), '#tour', pre, 'b', at);
    await css(G, 'b', async () => (await G.ev(`__LK.veil('#tour', '--tour-dim')`)).bad, [['solid veil behind the tour', `${L} body #tour{--tour-dim:#000!important}`, /#tour.* · the veil hides the page/]]);
    await G.close();
    const P = await open(two.cdp, two.base, 'set-blue', 'ko', 'bbs', 1440); await tabTo(P, 'pipe', pre, 'b', at); await seen(P, FONT_IN, 'dot font', pre, 'b', at);
    await css(P, 'b', scan(P, 'blue'), [
      ['ground of the old tone in the blue set', `${L} body #feed .plw .plnl{background:#1b2027!important}`, /plnl · ground outside the set/],
      ['faint text in the blue set', `${L} body #feed .plnl .plnli *{color:var(--nx-hover)!important}`, /plnli.* · contrast · /]]);
    await css(P, 'b', scan(P, 'blue', { hov: true }), [['grey under the pointer that the pass does not know (a colour name)', `${L} body #feed .plnl .plnli:hover{background:dimgray!important}`, /plnli[^ ]*:hover · ground outside the set/]]);
    row('b', 'set that did not reach the page', [], await scan(P, 'grey')(), /the colour set did not reach this screen/);
    await walk(two.cdp, two.base, P, all.struct.filter(s => /^struct(\[size\])?$/.test(s.v)), [1440], 'set-blue', pre, 'b', async (s, at, doc) => {
      const get = scan(P, 'blue', {}, doc);
      if (s.v === 'struct') return css(P, 'b', get, [['light shape under light text in the map', `${L} #feed .archbody svg :is(rect,path,polygon){fill:var(--nx-t1)!important}`, /contrast in a drawing/]]);
      const was = await get(); await P.ev(`(() => { const c = document.querySelector('#feed canvas'), x = c.getContext('2d'); x.setTransform(1, 0, 0, 1, 0, 0); x.fillStyle = '#1b2027'; x.fillRect(0, 0, c.width / 2, c.height); return 1; })()`);
      row('b', 'ground of the old tone in the size drawing', was, await get(), /canvas.* · ground outside the set/);
    });
    await P.close();
  };
  const D = (what, how, k, re, run = partDE) => async () => { const r = fresh(); await run(two.cdp, two.base, r, how, true); row(k, what, [], r.bad.filter(x => x[0] === k).map(x => x[2]), re); };
  await Promise.all([ovw, tab, map, def, sets,
    D('dot font used in the default style', { css: 'html[data-look=base][data-ui][data-ui] #rail *{font-family:NeoDGM!important}' }, 'd', /default style: 1 font request/),
    D('pref not saved', { drop: true }, 'e', /reload after the pick: base/),
    D('flash of the default style', { boot: `document.addEventListener('DOMContentLoaded', () => { const h = document.documentElement, v = h.dataset.look; h.dataset.look = 'base'; setTimeout(() => { h.dataset.look = v; }); });` }, 'e', /reload after the pick: style, set and theme from <body> on were/),
    D('colour set not saved', { drop: true }, 'e', /reload with blue: bbs,black,light /, partInk),
    D('flash of the tone before the set', { boot: `document.addEventListener('DOMContentLoaded', () => { const h = document.documentElement, v = h.dataset.ink; h.dataset.ink = 'none'; setTimeout(() => { h.dataset.ink = v; }); });` }, 'e', /reload with blue: style, set and theme from <body> on were/, partInk),
  ].map(f => f().catch(e => { rows.push(false); console.log('MISSED ' + (e.stack || e)); })));
  for (const x of pre.bad) console.log('NOTE not ready: ' + x[2].join(' · '));
  const bad = rows.filter(x => !x).length + pre.bad.length;
  console.log((bad ? 'SELFTEST FAILED' : 'SELFTEST OK: ' + rows.length + ' breaks, all caught') + ' · ' + ((Date.now() - T0) / 1000).toFixed(1) + 's');
  return bad ? 1 : 0;
}

async function main() {
  if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  const X = await Promise.all([boot('look-check-1'), boot('look-check-2')]);
  if (SELFTEST) return selftest(X);
  const ctx = await context(X[0].cdp, X[0].base, X[0].sb), all = SCREENS(ctx), res = fresh(), has = k => !ONLY || ONLY.includes(k);
  for (const k of ctx.tabs) if (!TABS[k]) res.fail('b', [k, 1440, 'black'], 'tab ' + k, 'missing: not listed in TABS');
  if (!ctx.cats.length) res.fail('b', ['cfg', 1440, 'black'], '#cfgm .cfgnv', 'missing: no categories');
  const pick = ks => ks.filter(has).flatMap(k => all[k]), jobs = [];
  RUNS.forEach(([t, l], i) => {
    const { cdp, base } = X[i < 4 ? i >> 1 : i - 4], add = (f, ...a) => jobs.push(f(cdp, base, t, l, ...a, res));
    if (has('ov')) add(partA);
    for (const ks of SHAPE.includes(t) ? GROUPS4 : GROUPS1) { const s = pick(ks).filter(x => x.v !== 'ov'), n = SHAPE.includes(t) ? 6 : s.length; for (let i = 0; i < s.length; i += n) add(partB, s.slice(i, i + n)); }
    if (!SETS[t]) for (const ks of GROUPS1) { const s = pick(ks); if (s.length) add(partC, s); }   // the default style has no colour set
  });
  if (!ONLY) jobs.push(partDE(X[1].cdp, X[1].base, res), partInk(X[0].cdp, X[0].base, res));
  await Promise.all(jobs);
  let bad = 0;
  for (const k of ONLY ? 'abc' : 'abcde') {
    if (k === 'a' && !has('ov')) continue;
    if (!res.n[k]) res.fail(k, [ONLY ? ONLY.join() : 'all', '-', '-'], '-', 'nothing was checked');
    const n = new Set(res.bad.filter(x => x[0] === k).map(x => [x[1][0], x[2][0], x[2][1]].join('\0'))).size;
    if (n) bad++;
    console.log((n ? 'FAIL ' : 'PASS ') + k + ' ' + TITLE[k] + ' (' + res.n[k] + ' checked' + (n ? ', ' + n + ' problem(s)' : '') + ')');
    report(res.bad, k, ONLY ? 1e9 : 25);
  }
  const notes = res.note.length ? new Set(res.note.map(x => [x[1][0], x[2][0], x[2][1]].join('\0'))).size : 0;
  if (notes) { console.log('NOTE ' + notes + ' not failed' + (ONLY ? ': cut, faint or outside the window in the default style too, or not read' : ' (--only lists them)')); if (ONLY) for (const k of 'ab') report(res.note, k, 1e9); }
  console.log((SHOTS ? 'screenshots: ' + SHOTS + ' · ' : '') + ((Date.now() - T0) / 1000).toFixed(1) + 's');
  return bad ? 1 : 0;
}

main().then(code => process.exit(code), e => { console.error('FAIL look_check: ' + (e && e.stack || e)); process.exit(1); });   // ⚠sandbox() cleans up on exit
