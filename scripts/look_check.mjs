#!/usr/bin/env node
// Headless check of «Screen style» (html[data-look], web/css/97-look-bbs.css, setLook in web/js/90-settings.js) in all four tones.
// One `--demo` server and one Chrome with temp dirs (readme_cdp.mjs). ⚠Never touches the live viewer. Not in check.sh (an extra Chrome run).
//
//   node scripts/look_check.mjs               exit 0/1
//   node scripts/look_check.mjs --shots DIR   also save every screen with the style on
//   node scripts/look_check.mjs --selftest    break each part once in the page; exit 0 only if every break is caught
//
// a) style on, Overview at 4 widths: dot font 16px, square shapes, contrast, no overflow, no clipped label, status bar fitted,
//    request form of «Findings» (buttons, focus rings) and the level colour of the tab badges
// b) every other screen: same colours and body font with the style on and off, no px corner left, corners back after «Default»
// c) default style: all computed styles are equal with and without the data-look rules
// d) the font is requested only with the style on, once, from this server
// e) a pick in Settings survives a reload, is set before the first paint, and never moves the tone (nor the reverse)
import fs from 'node:fs';
import path from 'node:path';
import { sandbox, CDP, openApp, until, sleep } from './readme_cdp.mjs';

const TONES = [['black', 'ko'], ['grey', 'en'], ['blue', 'ko'], ['white', 'en']];   // overflow depends on the language, contrast on the tone: both languages get covered
const WIDTHS = [1920, 1440, 1100, 900];
const HEIGHT = 900;
// A node each tab draws last. ⚠A tab missing here, or here but not on the page, is a failure: an unlisted screen would never be compared.
const TABS = {
  ov: '.ovw .ovgr .tlgri[data-tlgrf]', pipe: '.plw .plev', time: '#feed .tlpls.pl-wait', struct: '#feed .archbody svg', tools: '.tvw .hnnx',
  br: '#feed .brr .brlk', token: '#feed .brep .rgw', hist: '#feed .hsr', retro: '#feed .rtg', chat: '#feed .rcard',
};
const argv = process.argv.slice(2);
const SELFTEST = argv.includes('--selftest');
const SHOTS = argv.includes('--shots') ? path.resolve(argv[argv.indexOf('--shots') + 1] || 'look-shots') : '';
const T0 = Date.now();

// Runs in the page as window.__LK. ⚠Every comparison is made inside one task: a poll can never repaint between its two sides.
function pageKit() {
  const own = e => e.ownerDocument.defaultView;
  const name = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + [...e.classList].slice(0, 3).map(c => '.' + c).join('');
  const desc = (e, ps) => (e.parentElement && e.parentElement !== e.ownerDocument.body ? name(e.parentElement) + '>' : '') + name(e) + (ps || '');
  // One line per selector and message, with a count, so a broken rule is one finding and not a thousand
  const pack = xs => { const m = new Map(); for (const x of xs) m.set(x, (m.get(x) || 0) + 1); return [...m].map(([x, n]) => n > 1 ? x + ' (x' + n + ')' : x); };
  // ⚠A running colour transition reports its start value, which would hide a difference
  const still = doc => { if (doc.getElementById('lkq')) return; const s = doc.createElement('style'); s.id = 'lkq'; s.textContent = '*,::before,::after{transition:none!important}'; doc.head.append(s); };
  const PS = ['', '::before', '::after'];
  const shown = c => c && c !== 'none' && c !== 'normal';
  const styles = function* (els) { for (const e of els) for (const p of PS) { const cs = own(e).getComputedStyle(e, p || null); if (!p || shown(cs.content)) yield [e, p, cs]; } };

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
    const own1 = getComputedStyle(e, ps || null);
    f = rgba(e instanceof SVGElement ? own1.fill : own1.color).slice();
    if (ps) layer(own1);
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) layer(getComputedStyle(n));
    if (!alpha) return null;   // not visible at all
    const w = [255, 255, 255, 1], a = lum(over(f, w)), b = lum(over(g, w));
    return Math.round((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) * 100) / 100;
  };

  const raw = on => { document.documentElement.dataset.look = on ? 'bbs' : 'base'; lookSquare(document, on); };
  const px = v => parseFloat(v) || 0;
  const RAD = ['border-top-left-radius', 'border-top-right-radius', 'border-bottom-right-radius', 'border-bottom-left-radius'];
  const round = v => !v.includes('%') && /[1-9]/.test(v);   // 50% dots and avatars stay round by design
  // SVG boxes with an rx attribute. ⚠Icon drawings (viewBox up to 24) keep their shape: they are glyphs, not boxes on the screen.
  const icon = v => { const b = v.viewBox.baseVal; return !!b && b.width > 0 && b.width <= 24; };
  const rx = e => e.localName === 'rect' && !icon(e.ownerSVGElement) ? own(e).getComputedStyle(e).rx : '';

  // (a) ---------------------------------------------------------------------
  function overview(where, tol) {
    const bad = [], same = [], q = s => [...document.querySelectorAll(s)];
    if (document.documentElement.dataset.look !== 'bbs') return { bad: ['data-look is not bbs'], same, n: 0 };
    still(document);
    const probe = document.createElement('i'); document.body.append(probe);
    const v = n => { probe.style.color = 'var(' + n + ')'; return getComputedStyle(probe).color; };
    const t1 = v('--nx-t1'), bg = v('--nx-bg'), need = v('--stat-need'); probe.remove();
    const want = (s, f) => { const xs = q(s).filter(e => e.getClientRects().length); if (!xs.length) bad.push('missing: ' + s); else if (f) xs.forEach(f); return xs; };
    // Shapes
    const edge = (e, st, w, col) => { const cs = getComputedStyle(e); for (const k of ['Top', 'Right', 'Bottom', 'Left']) {
      const s = cs['border' + k + 'Style'], x = px(cs['border' + k + 'Width']);
      if (!st.includes(s) || x !== w || (col && cs['border' + k + 'Color'] !== col)) { bad.push('border ' + desc(e) + ' ' + k.toLowerCase() + ': ' + x + 'px ' + s + ' ' + cs['border' + k + 'Color']); return; } } };
    const inv = e => { const cs = getComputedStyle(e); if (cs.backgroundColor !== t1 || cs.color !== bg) bad.push('not inverted: ' + desc(e) + ' ' + cs.color + ' on ' + cs.backgroundColor); };
    want('.ovw .ovc.ovc-need', e => edge(e, ['double'], 3, need));
    want('.ovw .ovc:not(.ovc-need)', e => edge(e, ['solid', 'dashed'], 1));
    want('.ovw .ovtabs', e => edge(e, ['solid'], 1)); want('.ovw .ovgr>.tlgrp', e => edge(e, ['solid'], 1));
    want('#rail .mvb.on', inv); want('.ovw .ovtb.on', inv);
    // Text: font, size, contrast. The base ratio is taken on the same nodes, so only pairs the style makes or worsens fail.
    const areas = ['.ovw', '#rail', '#sbar', 'header'], seen = new Map(), all = new Set();
    for (const s of areas) {
      let n = 0;
      for (const r of want(s)) {
        for (const e of [r, ...r.querySelectorAll('*')]) if (!e.closest('#ovcp')) all.add(e);
        const w = document.createTreeWalker(r, NodeFilter.SHOW_TEXT), g = document.createRange();
        for (let t; (t = w.nextNode());) {
          const e = t.parentElement; if (!t.data.trim() || e.closest('#ovcp,script,style,title,option')) continue;
          g.selectNodeContents(t);
          if (![...g.getClientRects()].some(b => b.width > 0 && b.height > 0) || getComputedStyle(e).visibility !== 'visible') continue;
          n++; seen.set(e, ['']);
        }
      }
      if (!n) bad.push('missing: visible text in ' + s);
    }
    for (const [e, p, cs] of styles(all)) if (p && /["'][^"']*\S[^"']*["']/.test(cs.content) && e.getClientRects().length && cs.display !== 'none') { if (seen.has(e)) seen.get(e).push(p); else seen.set(e, [p]); }
    const on = [];
    for (const [e, ps] of seen) for (const p of ps) {
      const cs = getComputedStyle(e, p || null);
      if (!/^"?NeoDGM"?,/.test(cs.fontFamily) || cs.fontSize !== '16px') bad.push('font ' + desc(e, p) + ': ' + cs.fontSize + ' ' + cs.fontFamily.slice(0, 30));
      const c = ratio(e, p); if (c != null && c < 4.5) on.push([e, p, c]);
    }
    for (const e of all) { const cs = getComputedStyle(e); if (RAD.some(k => round(cs.getPropertyValue(k)))) bad.push('round corner ' + desc(e) + ': ' + cs.borderRadius); }
    raw(false);
    // A bracket or dot the style adds has no base text of its own: its element's ratio is the reference
    const was = on.map(([e, p]) => ratio(e, p && shown(getComputedStyle(e, p).content) ? p : ''));
    raw(true);
    on.forEach(([e, p, c], i) => {
      const b = was[i], t = desc(e, p) + ' ' + c + ':1 (default ' + b + ':1)';
      if (b != null && c >= b - tol) same.push([desc(e, p), c, b]); else bad.push('contrast ' + t);
    });
    // Overflow: the page, the bar and the grid
    for (const e of [document.scrollingElement, ...q('#sbar,.ovw,.ovw .ovc,.ovw .ovtabs,.ovw .ovgr>.tlgrp')]) if (e.scrollWidth > e.clientWidth + 1) bad.push('overflow ' + desc(e) + ': ' + e.scrollWidth + ' > ' + e.clientWidth);
    // Labels on a border: cut by an ancestor (what a scroll can reach is not cut), or lower than their own line
    let labels = 0;
    for (const s of ['.ovw .ovs1>*', '.ovw .ovtb', '.ovw .tlgrh>*']) want(s, e => {
      let r = e.getBoundingClientRect(); if (!r.width || !r.height) return;
      labels++;
      if (e.scrollHeight > e.clientHeight + 1 && e.clientHeight && getComputedStyle(e).overflowY !== 'visible') bad.push('clipped label ' + desc(e) + ': ' + e.clientHeight + ' of ' + e.scrollHeight + 'px high');
      for (let n = e.parentElement; n; n = n.parentElement) {
        const cs = getComputedStyle(n), page = n === document.body;   // <body>'s overflow belongs to the page scroll
        if (!page && cs.overflowX === 'visible' && cs.overflowY === 'visible') continue;
        const o = page ? document.scrollingElement : n, b = page ? { top: 0, left: 0 } : n.getBoundingClientRect();
        const t = b.top + (page ? 0 : n.clientTop) - o.scrollTop, l = b.left + (page ? 0 : n.clientLeft) - o.scrollLeft;
        const cut = Math.max(t - r.top, l - r.left, r.bottom - (t + o.scrollHeight), r.right - (l + o.scrollWidth));
        if (cut > 1) { bad.push('clipped label ' + desc(e) + ' by ' + name(n) + ': ' + Math.round(cut) + 'px'); return; }
        if (page) return;
        r = b;   // reachable by this scroll: from here on its box is what an outer one can cut
      }
    });
    if (!labels) bad.push('missing: labels on a border');
    return { bad: pack(bad).map(x => where + ' :: ' + x), same, n: seen.size };
  }

  // Request form open: its buttons, every badge and the focus rings. ⚠A flat 4.5:1 (ring 3:1), not «as low as the default»: the style replaces these pairs.
  function form(where) {
    const bad = [], q = s => [...document.querySelectorAll(s)].filter(e => e.getClientRects().length), at = document.activeElement;
    still(document);
    const probe = document.createElement('i'); document.body.append(probe);
    const col = v => { probe.style.color = ''; probe.style.color = v; return getComputedStyle(probe).color; };
    const fill = col('var(--nx-info-bg)'), plain = col('var(--nx-t3)');
    const min = (e, p) => { const c = ratio(e, p); if (c == null || c < 4.5) bad.push('contrast ' + desc(e, p) + ' ' + c + ':1'); };
    const go = q('.ovw .fdpv .wkrgb.archok:not([disabled])'), bg = q('.ovw .ovtb .ovbg');
    if (!go.length) bad.push('missing: an enabled «Confirm — send»');
    go.forEach(e => { const c = getComputedStyle(e).backgroundColor; if (c !== fill) bad.push('primary button not filled ' + desc(e) + ': ' + c); });
    q('.ovw .fdr .wkrgb:not([disabled])').forEach(e => ['', '::before', '::after'].forEach(p => min(e, p)));
    let lv = 0;
    bg.forEach(e => { const cs = getComputedStyle(e), c = col(cs.getPropertyValue('--ovbc')); if (c !== plain) lv++;
      min(e); if (cs.color !== c) bad.push('badge without its level colour ' + desc(e) + ': ' + cs.color + ', not ' + c); });
    if (!lv) bad.push('missing: a tab badge with a level');
    probe.remove();
    // Ring against what it is drawn on: the box itself when it is inset, else the ground around it
    for (const s of ['.ovw .ovtb.on', '#rail .mvb.on', '.ovw .ovc-need .tmgo', '.ovw .fdpv .wkrgb:not([disabled])']) {
      const xs = q(s); if (!xs.length) bad.push('missing: ' + s);
      xs.forEach(e => {
        e.focus({ preventScroll: true }); const cs = getComputedStyle(e), o = px(cs.outlineOffset);
        if (!e.matches(':focus-visible')) { bad.push('no keyboard focus ' + desc(e)); return; }
        let g = [0, 0, 0, 0]; for (let n = o < 0 ? e : e.parentElement; n; n = n.parentElement) g = over(g, rgba(getComputedStyle(n).backgroundColor));
        const a = lum(rgba(cs.outlineColor)), b = lum(over(g, [255, 255, 255, 1])), c = Math.round((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) * 100) / 100;
        if (cs.outlineStyle === 'none' || px(cs.outlineWidth) < 2 || c < 3) bad.push('focus ring ' + desc(e) + ': ' + cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + c + ':1');
      });
    }
    if (at && at.focus && at !== document.body) at.focus({ preventScroll: true }); else document.activeElement.blur();
    return { bad: pack(bad).map(x => where + ' :: ' + x), n: go.length + bg.length };
  }

  // The status bar hides whole parts to fit its width: what it hides now must be what a fresh fit hides. ⚠Cut text is not an overflow, so it is read here.
  function bar(where) {
    const el = document.getElementById('sbar'), read = () => { const q = [...el.querySelectorAll('*')];
      return [q.filter(e => e.classList.contains('sbh')).length, q.filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible' && e.getClientRects().length).length]; };
    if (!el || el.children.length < 4) return [where + ' :: missing: status bar parts'];
    const a = read(); el._sh = null; buildSbar();   // _sh = the last HTML (setHtml): cleared, so the bar is built and fitted again
    const b = read(), bad = [];
    if (String(a) !== String(b)) bad.push('status bar not fitted: ' + a[0] + ' parts hidden, ' + a[1] + ' cut; a fresh fit has ' + b[0] + ' hidden, ' + b[1] + ' cut');
    if (b[1]) bad.push('status bar text cut after a fresh fit: ' + b[1] + ' part(s)');
    return bad.map(x => where + ' :: ' + x);
  }

  // (b) ---------------------------------------------------------------------
  const COL = ['color', 'background-color', 'background-image', 'border-top-color', 'border-right-color', 'border-bottom-color', 'border-left-color', 'fill', 'stroke', 'font-family', 'font-size'];
  const SHAPE = ['#rail', '#railtip', '#sbar'].flatMap(s => [s, s + ' *']).join(',');   // the style's own areas, part (a)
  function others(where, root, doc, min) {
    doc = doc || document;
    const r = doc.querySelector(root), bad = [];
    if (!r || !r.getClientRects().length) return { bad: [where + ' missing: ' + root], n: 0 };
    still(doc);
    const els = [r, ...r.querySelectorAll('*')].filter(e => !e.matches('script,style'));
    if (els.length < min) return { bad: [where + ' only ' + els.length + ' elements in ' + root + ' (expected ' + min + ' or more)'], n: els.length };
    const read = () => { const m = new Map(); for (const [e, p, cs] of styles(els)) { let o = m.get(e); if (!o) m.set(e, o = {}); o[p] = [COL.map(k => cs.getPropertyValue(k)), RAD.map(k => cs.getPropertyValue(k)).concat(p ? '' : rx(e))]; } return m; };
    const base = read(); setLook('bbs');
    const bbs = read(), on = doc.documentElement.dataset.look; setLook('base');
    const back = read();
    if (on !== 'bbs') bad.push('the style did not reach this screen (data-look ' + on + ')');
    for (const e of els) for (const p of PS) {
      const a = base.get(e)[p], b = bbs.get(e)[p], c = back.get(e)[p];
      if (!a && !b) continue;
      if (b && b[1].some(round)) bad.push('px corner left ' + desc(e, p) + ': ' + b[1].filter(round)[0]);
      if (c && a && String(c[1]) !== String(a[1])) bad.push('corner not restored ' + desc(e, p) + ': ' + a[1] + ' -> ' + c[1]);
      if (e.matches(SHAPE)) continue;
      if (!a || !b) { bad.push('text added or removed ' + desc(e, p)); continue; }
      COL.forEach((k, i) => { if (a[0][i] !== b[0][i]) bad.push('changed ' + desc(e, p) + ' ' + k + ': ' + a[0][i].slice(0, 50) + ' -> ' + b[0][i].slice(0, 50)); });
    }
    return { bad: pack(bad).map(x => where + ' :: ' + x), n: els.length };
  }

  // (c) ---------------------------------------------------------------------
  // A rule is taken out by giving it a selector nothing matches: same effect as deleting it, and it goes back unchanged.
  function baseEqual(where, doc) {
    doc = doc || document;
    if (doc.documentElement.dataset.look !== 'base') return { bad: [where + ' data-look is not base'], n: 0 };
    const rs = [], walk = xs => { for (const r of xs) { if (r.selectorText && r.selectorText.includes('data-look')) rs.push(r); if (r.cssRules) walk(r.cssRules); } };
    for (const s of doc.styleSheets) walk(s.cssRules);
    if (rs.length < 40) return { bad: [where + ' only ' + rs.length + ' data-look rules found'], n: 0 };
    still(doc);
    const els = [...doc.querySelectorAll('*')].filter(e => !e.matches('head,head *,script,style'));
    const names = [...getComputedStyle(document.body)];
    const read = () => { const m = new Map(); for (const [e, p, cs] of styles(els)) { let o = m.get(e); if (!o) m.set(e, o = {}); o[p] = names.map(k => cs.getPropertyValue(k)); } return m; };
    const a = read(), sel = rs.map(r => r.selectorText);
    rs.forEach(r => { r.selectorText = 'x-none'; });
    const out = rs.every(r => r.selectorText === 'x-none'), b = read();
    rs.forEach((r, i) => { r.selectorText = sel[i]; });
    const bad = out && rs.every((r, i) => r.selectorText === sel[i]) ? [] : ['a data-look rule could not be taken out or put back'];
    for (const e of els) for (const p of PS) {
      const x = a.get(e)[p], y = b.get(e)[p];
      if (!x && !y) continue;
      if (!x || !y) { bad.push('default style differs ' + desc(e, p) + ': text added or removed'); continue; }
      const i = x.findIndex((v, j) => v !== y[j]);
      if (i >= 0) bad.push('default style differs ' + desc(e, p) + ' ' + names[i] + ': ' + y[i].slice(0, 40) + ' -> ' + x[i].slice(0, 40));
    }
    return { bad: pack(bad).map(x => where + ' :: ' + x), n: els.length, rules: rs.length };
  }
  return { overview, form, bar, others, baseEqual };
}
const KIT = `window.__LK=(${pageKit})();`;

// ---- helpers ---------------------------------------------------------------
const vis = sel => `!!([...document.querySelectorAll(${JSON.stringify(sel)})].find(e => e.getClientRects().length))`;
const click = sel => `(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) throw new Error('nothing to click: ' + ${JSON.stringify(sel)}); e.click(); return 1; })()`;
// true, or an issue line: «not there» must never read as «nothing wrong»
const seen = async (P, expr, what, out, ms = 8000) => { try { await until(() => P.ev(expr), ms, what); return true; } catch { out.push(what + ': missing after ' + ms / 1000 + ' s'); return false; } };
// Text (digits masked: ages tick) and element count unchanged for 3 samples; a page that never rests is measured anyway, in one task
async function rest(P) {
  let prev = null, same = 0;
  for (const end = Date.now() + 2500; Date.now() < end && same < 2; await sleep(60)) {
    const s = await P.ev(`document.querySelectorAll('*').length + '|' + innerWidth + '|' + document.body.innerText.replace(/\\d+/g, '#').length`);
    same = s === prev ? same + 1 : 0; prev = s;
  }
}
async function shot(P, name) {
  const r = await P.S('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(path.join(SHOTS, name + '.png'), Buffer.from(r.data, 'base64'));
}
async function open(cdp, base, tone, lang, look, w) {
  const P = await openApp(cdp, base, { name: tone, lang, prefs: { mbTone: tone, mbLook: look, 'chouette.rail': '0' }, w, h: HEIGHT, dsf: 1, boot: KIT });
  await P.S('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  await P.S('Emulation.setFocusEmulationEnabled', { enabled: true });   // ⚠pages share one browser; an unfocused one is throttled
  const t = await P.ev(`[document.documentElement.dataset.tone, document.documentElement.dataset.theme, document.documentElement.dataset.look].join()`);
  const want = (tone === 'white' ? 'black,light,' : tone + ',dark,') + look;
  if (t !== want) throw new Error('page opened as ' + t + ', not ' + want);
  return P;
}
// Rule or script broken on purpose (--selftest); returns the undo
const spoil = (P, css) => P.ev(`(() => { const s = document.createElement('style'); s.id = 'lkbad'; s.textContent = ${JSON.stringify(css)}; document.head.append(s); return 1; })()`);
const unspoil = P => P.ev(`(document.getElementById('lkbad').remove(), 1)`);

// ---- parts -----------------------------------------------------------------
const FONT_IN = `[...document.fonts].some(f => /NeoDGM/.test(f.family) && f.status === 'loaded') && document.fonts.check('16px NeoDGM')`;   // ⚠check() alone is true for a font nobody declared
async function overviewReady(P, out, where) {
  let ok = await seen(P, FONT_IN, where + ' dot font', out);
  for (const s of [TABS.ov, '.ovw .ovc.ovc-need', '.ovw .ovvd', '#sbar *']) ok = await seen(P, vis(s), where + ' ' + s, out) && ok;
  await rest(P);
  return ok;
}
const reqForm = async (P, out, at) => {
  if (!(await seen(P, vis('.ovw .ovtp [data-fdreq]'), at + ' «Request fix» button', out))) return false;
  await P.ev(click('.ovw .ovtp [data-fdreq]'));
  if (!(await seen(P, vis('.ovw .fdpv .wkrgb.archok'), at + ' request form', out))) return false;
  await rest(P); return true;
};
// R2/R3. `same` collects text that was already under 4.5:1 in the default style.
async function partA(cdp, base, tone, lang, res) {
  const P = await open(cdp, base, tone, lang, 'bbs', WIDTHS[0]);
  const look = async where => { const r = await P.ev(`__LK.overview(${JSON.stringify(where)}, 0.01)`); res.a.push(...r.bad); r.same.forEach(([k, c, b]) => { k = tone + ' ' + k; if (!res.same.has(k) || c < res.same.get(k)[0]) res.same.set(k, [c, b]); }); res.n.a += r.n; };
  for (const w of WIDTHS) {
    const at = tone + ' ' + lang + ' ' + w;
    await P.S('Emulation.setDeviceMetricsOverride', { width: w, height: HEIGHT, deviceScaleFactor: 1, mobile: false });
    await seen(P, `innerWidth === ${w}`, at + ' width', res.a);
    await overviewReady(P, res.a, at);
    res.a.push(...await P.ev(`__LK.bar(${JSON.stringify(at)})`));
    const tabs = await P.ev(`[...document.querySelectorAll('.ovw .ovtb[data-ovtab]')].map(b => b.dataset.ovtab)`);
    if (tabs.length < 2) res.a.push(at + ' side box tabs: ' + tabs.length);
    for (const t of tabs) {
      await P.ev(click(`.ovw .ovtb[data-ovtab="${t}"]`));
      await seen(P, vis(`.ovw .ovtb.on[data-ovtab="${t}"]`), at + ' side box tab ' + t, res.a);
      await rest(P); await look(at + ' [' + t + ']');
      if (SHOTS) await shot(P, `a-${tone}-${w}-${t}`);
      if (t !== 'pipe' || !(await reqForm(P, res.a, at))) continue;
      await look(at + ' [request form]');
      const f = await P.ev(`__LK.form(${JSON.stringify(at + ' [request form]')})`); res.a.push(...f.bad); res.n.a += f.n;
      if (SHOTS) await shot(P, `a-${tone}-${w}-form`);
      await P.ev(click('.ovw .fdpv [data-fdx]'));
      await seen(P, `!document.querySelector('.ovw .fdpv')`, at + ' request form closed', res.a);
    }
    if (tabs.length) await P.ev(click(`.ovw .ovtb[data-ovtab="${tabs[0]}"]`));
    // Open rail: its labels and the Attention list have no box while collapsed
    await P.ev(click('#railtg'));
    if (await seen(P, `document.getElementById('rail').classList.contains('open') && ${vis('#rattnl *')}`, at + ' open rail', res.a)) { await rest(P); await look(at + ' [rail open]'); }
    if (SHOTS) await shot(P, `a-${tone}-${w}-rail`);
    await P.ev(click('#railtg'));
    await seen(P, `!document.getElementById('rail').classList.contains('open')`, at + ' closed rail', res.a);
  }
  await P.close();
}

// R3 + R5 on every other screen, at 1440.
async function partBC(cdp, base, tone, lang, pop, res) {
  const P = await open(cdp, base, tone, lang, 'base', 1440);
  const add = (k, r) => { res[k].push(...r.bad); res.n[k] += r.n; };
  const cmp = async (where, root, min, name) => {
    where = tone + ' ' + where;
    add('b', await P.ev(`__LK.others(${JSON.stringify(where)}, ${JSON.stringify(root)}, null, ${min})`));
    if (SHOTS) { await P.ev(`(setLook('bbs'), 1)`); await sleep(150); await shot(P, `b-${tone}-${name}`); await P.ev(`(setLook('base'), 1)`); }
  };
  const same = async where => add('c', await P.ev(`__LK.baseEqual(${JSON.stringify(tone + ' ' + where)})`));
  const tabs = await P.ev(`[...document.querySelectorAll('#mvw .mvb')].map(b => b.dataset.mv)`);
  for (const k of new Set([...tabs, ...Object.keys(TABS)])) {
    if (!tabs.includes(k) || !TABS[k]) { res.b.push('tab ' + k + (TABS[k] ? ': not on the page' : ': no expected node listed in TABS')); continue; }
    await P.ev(click(`#mvw .mvb[data-mv="${k}"]`));
    if (!(await seen(P, vis(TABS[k]), tone + ' tab ' + k + ' ' + TABS[k], res.b))) continue;
    await rest(P);
    await same('tab ' + k);
    if (k !== 'ov') { await cmp('tab ' + k, 'body', 200, k); continue; }
    // Overview: its «Changes» layer and the status bar popover keep the default font, so they count as other screens
    await P.ev(`(window.loadDiff = () => {}, 1)`);   // a row no session recorded opens a window instead: not this check
    let up = false;
    for (let i = 0; i < 8 && !up; i++) { await P.ev(`(() => { const b = document.querySelectorAll('.ovw .ovgr .tlgri[data-tlgrf]')[${i}]; if (b) b.click(); return 1; })()`); up = await seen(P, vis('.ovcp.on .ovcpi'), '', [], 700); }
    if (up && await seen(P, vis('#ovcpb table.sbs'), tone + ' «Changes» layer diff', res.b)) { await rest(P); await cmp('«Changes» layer', '#ovcp', 40, 'changes'); await same('«Changes» layer'); }
    else if (!up) res.b.push(tone + ' «Changes» layer did not open');
    await P.ev(`(document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })), 1)`);
    await P.ev(click('#sbar'));
    if (await seen(P, vis('#sblpop *'), tone + ' status bar popover', res.b)) { await cmp('status bar popover', '#sblpop', 5, 'sblpop'); await same('status bar popover'); }
    await P.ev(`(sblClose(false), 1)`);
  }
  // Structure popup window: it holds its own copy of the <style> text. ⚠Opened with the style on, then with it off: both paths write the window.
  await P.ev(click('#mvw .mvb[data-mv="struct"]'));
  await seen(P, `!!strOn[0]`, tone + ' Structure project', res.b);
  const W = `Object.values(strWins).find(w => !w.closed)`;
  for (const on of ['bbs', 'base']) {
    await P.ev(`(setLook('${on}'), 1)`);
    const r = await P.S('Runtime.evaluate', { expression: `strPopOpenTree(strOn[0], '')`, userGesture: true });   // window.open needs a gesture
    if (r.exceptionDetails) res.b.push(tone + ' Structure popup: ' + r.exceptionDetails.exception?.description);
    const at = 'Structure popup (opened in ' + on + ')';
    if (!(await seen(P, `!!${W} && !!${W}.document.querySelector('.srtt .dfi')`, tone + ' ' + at + ' file list', res.b))) continue;
    await P.ev(`(() => { const w = ${W}, f = [...w.document.querySelectorAll('.srtt .dfi')]; f[f.length - 1].click(); return 1; })()`);
    if (await seen(P, `!!${W}.document.querySelector('.srtc table')`, tone + ' ' + at + ' code', res.b)) {
      if (on === 'bbs') { const n = await P.ev(`${W}.document.documentElement.dataset.look`); if (n !== 'bbs') res.b.push(tone + ' ' + at + ': data-look ' + n); await P.ev(`(setLook('base'), 1)`); }
      add('b', await P.ev(`__LK.others(${JSON.stringify(tone + ' ' + at)}, 'body', ${W}.document, 40)`));
      add('c', await P.ev(`__LK.baseEqual(${JSON.stringify(tone + ' ' + at)}, ${W}.document)`));
    }
    await P.ev(`(${W}.close(), 1)`); await seen(P, `!${W}`, tone + ' ' + at + ' closed', res.b);
  }
  // Settings, every category
  await P.ev(click('#gear'));
  await seen(P, vis('#cfgm .cfgnv'), tone + ' Settings', res.b);
  const cats = await P.ev(`[...document.querySelectorAll('#cfgm .cfgnv')].map(b => b.dataset.cat)`);
  if (!cats.length) res.b.push(tone + ' Settings: no categories');
  for (const c of cats) {
    await P.ev(click(`#cfgm .cfgnv[data-cat="${c}"]`));
    if (!(await seen(P, vis(`#cfgm .cfgpn[data-cat="${c}"] *`), tone + ' Settings ' + c, res.b))) continue;
    await rest(P); await cmp('Settings ' + c, '#cfgm', 20, 'cfg-' + c); await same('Settings ' + c);
  }
  // The /diff and /work windows
  for (const [name, url, sel] of [['/diff', pop.diff, '#dbody .dfi'], ['/work', pop.work, '#wkmb .aghd']]) {
    await P.S('Page.navigate', { url: base + url + '&autobar=0&tour=0&nosave=1' });
    if (!(await seen(P, `location.pathname === '${name}' && ${vis(sel)}`, tone + ' ' + name + ' ' + sel, res.b))) continue;
    await rest(P); await cmp(name, 'body', 40, name.slice(1)); await same(name);
  }
  await P.close();
}

// R1 + R4. ⚠The demo server drops pref writes and an automated page never sends them, so the server's pref store is played here over CDP (Fetch):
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
  // Every data-look value from the moment <body> exists (what a frame could have painted), and the corners of the first frame
  await S('Page.addScriptToEvaluateOnNewDocument', { source: `Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false });
    ${KIT} window.__seen = []; { const d = document, note = () => { const v = d.documentElement && d.documentElement.dataset.look || '(none)'; if (d.body && __seen[__seen.length - 1] !== v) __seen.push(v); };
    new MutationObserver(note).observe(d, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-look'] });
    const tick = () => { note(); if (!d.body) return requestAnimationFrame(tick); const r = d.getElementById('rail'); window.__first = r ? getComputedStyle(r).fontFamily : ''; }; requestAnimationFrame(tick); }` + (how.boot || '') });
  const P = { S, ev, fonts, posts, load: async () => {
    await ev('(window.__old = 1, 1)');
    await S('Page.navigate', { url: base + '/?autobar=0&tour=0' });
    await until(() => ev(`!window.__old && document.readyState === 'complete' && ${vis('#mvw .mvb')} && document.getElementById('sbar').innerText.trim().length > 0 && typeof __first === 'string'`), 10000, 'prefs page first render');
  } };
  P.close = async () => { await cdp.send('Target.closeTarget', { targetId }).catch(() => {}); await cdp.send('Target.disposeBrowserContext', { browserContextId }).catch(() => {}); };
  return P;
}
const AT = `[document.documentElement.dataset.look, document.documentElement.dataset.tone, document.documentElement.dataset.theme].join()`;
async function pick(P, k, v, out) {
  if (!(await P.ev(vis('#cfgm .cfgnv')))) await P.ev(click('#gear'));
  await seen(P, vis('#cfgm .cfgnv[data-cat=disp]'), 'Settings', out); await P.ev(click('#cfgm .cfgnv[data-cat=disp]'));
  const sel = `#cfgm .strp[data-${k}="${v}"]`;
  if (!(await seen(P, vis(sel), 'Settings option ' + sel, out))) return;
  const [x, y] = await P.ev(`(() => { const b = document.querySelector(${JSON.stringify(sel)}); b.scrollIntoView({ block: 'center' }); const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
  for (const type of ['mousePressed', 'mouseReleased']) await P.S('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1 });
  await seen(P, `document.querySelector(${JSON.stringify(sel)}).classList.contains('on')`, 'Settings option selected ' + sel, out, 2000);
}
async function partDE(cdp, base, res, how = {}, quick = false) {
  const store = { _v: '1', mbLang: 'en', mbTone: 'blue', mbToneDk: 'blue' };
  const P = await rawPage(cdp, base, store, how);
  const is = async (want, when) => { const v = await P.ev(AT); res.n.e++; if (v !== want) res.e.push(when + ': ' + v + ' (expected ' + want + ')'); };
  const saved = (k, v, when) => until(() => store[k] === v, 3000, '').catch(() => res.e.push(when + ': ' + k + ' stored as ' + store[k] + ' (expected ' + v + ')'));
  const fitted = async when => { await rest(P); res.a.push(...await P.ev(`__LK.bar(${JSON.stringify(when)})`)); };
  const reload = async (want, when) => {
    await P.load(); await is(want, when);
    if (want.startsWith('bbs')) await seen(P, FONT_IN, 'dot font: ' + when, res.d);
    await fitted(when);
    const [s, f] = await P.ev('[__seen, __first]'), look = want.split(',')[0];
    if (String(s) !== look) res.e.push(when + ': data-look from <body> on was ' + JSON.stringify(s) + ' (expected only ' + look + ')');
    if (/NeoDGM/.test(f) !== (look === 'bbs')) res.e.push(when + ': the first frame has the ' + (look === 'bbs' ? 'default' : 'dot') + ' font on the rail');
  };
  await reload('base,blue,dark', 'first load');
  if (how.css) await spoil(P, how.css);
  for (const k of quick ? ['ov'] : Object.keys(TABS)) { await P.ev(click(`#mvw .mvb[data-mv="${k}"]`)); await seen(P, vis(TABS[k]), 'prefs page tab ' + k, res.d); await rest(P); }
  res.n.d++;
  if (P.fonts.length) res.d.push('default style: ' + P.fonts.length + ' font request(s): ' + P.fonts[0].url);
  P.fonts.length = 0;
  await pick(P, 'look', 'bbs', res.e);
  await is('bbs,blue,dark', 'after the pick');
  await seen(P, FONT_IN, 'dot font after the pick', res.d);
  res.n.d++;
  if (P.fonts.length !== 1 || P.fonts[0].status !== 200 || !P.fonts[0].url.startsWith(base + '/fonts/')) res.d.push('style on: font requests ' + JSON.stringify(P.fonts) + ' (expected one 200 from this server)');
  await fitted('after the pick');
  await saved('mbLook', 'bbs', 'after the pick');
  await reload('bbs,blue,dark', 'reload after the pick');
  if (!quick) {
    await pick(P, 'tone', 'grey', res.e); await is('bbs,grey,dark', 'tone switch with the style on'); await saved('mbTone', 'grey', 'tone switch');
    await pick(P, 'tone', 'white', res.e); await is('bbs,grey,light', 'white tone with the style on'); await saved('mbTone', 'white', 'tone switch');
    await reload('bbs,black,light', 'reload after the tone switch');
    await pick(P, 'look', 'base', res.e); await is('base,black,light', 'back to Default'); await fitted('back to Default'); await saved('mbLook', undefined, 'back to Default');
    await reload('base,black,light', 'reload after Default');
    if (store.mbTone !== 'white' || store.mbToneDk !== 'grey') res.e.push('a style pick changed the stored tone: ' + store.mbTone + '/' + store.mbToneDk);
  }
  await P.close();
}

// ---- runs ------------------------------------------------------------------
const fresh = () => ({ a: [], b: [], c: [], d: [], e: [], same: new Map(), n: { a: 0, b: 0, c: 0, d: 0, e: 0 } });
const TITLE = { a: 'Overview shapes, font, contrast, overflow, status bar', b: 'other screens keep colours and font', c: 'default style without the look rules', d: 'font requests', e: 'pick, reload, first paint' };

// Each break must turn its own part red with the expected message; the same check is green before it.
async function selftest(cdp, base) {
  const rows = [], row = (part, what, issues, re) => { const hit = issues.find(x => re.test(x)); rows.push(!!hit); console.log((hit ? 'CAUGHT ' : 'MISSED ') + part + ' ' + what + ' -> ' + (hit || issues[0] || 'no issue').slice(0, 200)); };
  const A = await open(cdp, base, 'black', 'ko', 'bbs', 1440), pre = []; await overviewReady(A, pre, 'selftest');
  const over = async () => (await A.ev(`__LK.overview('1440', 0.01)`)).bad;
  const L = 'html[data-look=bbs][data-ui][data-ui]';
  const clean = pre.concat(await over()); if (clean.length) console.log('NOTE part a is not green before the breaks: ' + clean[0]);
  for (const [what, css, re] of [
    ['low contrast', `${L} #rail .mvb.on{color:var(--nx-t2)!important}${L} .ovw .ovs1 *{color:var(--nx-line)!important}`, /contrast .*ovs1/],
    ['wrong size', `${L} #sbar *{font-size:15px!important}`, /font .*15px/],
    ['clipped label', `${L} .ovw .ovc{overflow:hidden!important}`, /clipped label/],
    ['overflow', `${L} .ovw .ovsl{width:3000px!important}`, /overflow /],
    ['missing card', `${L} .ovw .ovc-need{display:none!important}`, /missing: .ovw .ovc.ovc-need/],
  ]) { await spoil(A, css); row('a', what, await over(), re); await unspoil(A); }
  await A.ev(click('.ovw .ovtb[data-ovtab=pipe]')); await reqForm(A, pre, 'selftest');
  const form = async () => (await A.ev(`__LK.form('1440')`)).bad, f0 = await form(); clean.push(...f0);
  if (f0.length) console.log('NOTE request form is not green before the breaks: ' + f0[0]);
  for (const [what, css, re] of [
    ['primary button without its fill', `${L} .ovw .fdr .wkrgb.archok{background:none!important}`, /primary button not filled/],
    ['tab badge without its level', `${L} .ovw .ovbg{color:var(--nx-t1)!important}`, /badge without its level colour/],
    ['focus ring on an inverted tab', `${L} #feed .ovw .ovtb.on:focus-visible{outline-offset:-2px!important}`, /focus ring .*ovtb/],
  ]) { await spoil(A, css); row('a', what, await form(), re); await unspoil(A); }
  await A.ev(`(document.querySelectorAll('#sbar .sbh').forEach(e => e.classList.remove('sbh')), 1)`); row('a', 'status bar not fitted', await A.ev(`__LK.bar('1440')`), /status bar not fitted/);
  await A.close();
  const B = await open(cdp, base, 'black', 'ko', 'base', 1440);
  await B.ev(click('#mvw .mvb[data-mv="hist"]')); await seen(B, vis(TABS.hist), 'selftest history', pre); await rest(B);
  const oth = async () => (await B.ev(`__LK.others('hist', 'body', null, 200)`)).bad, eq = async () => (await B.ev(`__LK.baseEqual('hist')`)).bad;
  const c0 = (await oth()).concat(await eq()); if (c0.length) console.log('NOTE parts b, c are not green before the breaks: ' + c0[0]);
  await spoil(B, `${L} #feed .hsr{color:var(--stat-fail)!important}`); row('b', 'colour', await oth(), /changed .* color/); await unspoil(B);
  await B.ev('(window.__sq = lookSquare, window.lookSquare = () => {}, 1)');   // ⚠a bad rule is no break here: the corner pass squares that one too
  row('b', 'px corner', await oth(), /px corner left/); await B.ev('(window.lookSquare = __sq, 1)');
  await spoil(B, 'html[data-look=base][data-ui] #feed .hsr{letter-spacing:1px}'); row('c', 'rule that reaches the default style', await eq(), /letter-spacing/); await unspoil(B);
  await B.close();
  const d = fresh(); await partDE(cdp, base, d, { css: 'html[data-look=base][data-ui][data-ui] #rail *{font-family:NeoDGM!important}' }, true);
  row('d', 'dot font used in the default style', d.d, /default style: 1 font request/);
  const e1 = fresh(); await partDE(cdp, base, e1, { drop: true }, true); row('e', 'pref not saved', e1.e, /reload after the pick: base/);
  const e2 = fresh(); await partDE(cdp, base, e2, { boot: `document.addEventListener('DOMContentLoaded', () => { const h = document.documentElement, v = h.dataset.look; h.dataset.look = 'base'; setTimeout(() => { h.dataset.look = v; }); });` }, true);
  row('e', 'flash of the default style', e2.e, /reload after the pick: data-look from <body> on was/);
  const bad = rows.filter(x => !x).length + pre.length + clean.length + c0.length;
  console.log(bad ? 'SELFTEST FAILED' : 'SELFTEST OK: ' + rows.length + ' breaks, all caught');
  return bad ? 1 : 0;
}

async function main(sb) {
  if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  const [base, ws] = await Promise.all([sb.startDemo(), sb.startChrome()]);
  const cdp = new CDP(ws); await cdp.open();
  if (SELFTEST) return selftest(cdp, base);
  const st = await (await fetch(base + '/api/state')).json(), ses = (st.sessions || []).find(x => x.cwd && (x.sub || []).length);
  if (!ses) throw new Error('demo /api/state has no session with a subagent');
  const cwd = encodeURIComponent(ses.cwd), pop = { diff: '/diff?cwd=' + cwd, work: '/work?cwd=' + cwd + '&tid=' + encodeURIComponent(ses.sub[0].tid) };
  const res = fresh();
  await Promise.all(TONES.map(async ([t, l]) => { await partA(cdp, base, t, l, res); await partBC(cdp, base, t, l, pop, res); }).concat(partDE(cdp, base, res)));
  let bad = 0;
  for (const k of 'abcde') {
    const xs = [...new Set(res[k])];
    if (!xs.length && !res.n[k]) xs.push('nothing was checked');
    if (xs.length) bad++;
    console.log((xs.length ? 'FAIL ' : 'PASS ') + k + ' ' + TITLE[k] + ' (' + res.n[k] + ' checked' + (xs.length ? ', ' + xs.length + ' problem(s)' : '') + ')');
    // One line per finding with the places it was seen in
    const by = new Map(); for (const x of xs) { const [w, m] = x.includes(' :: ') ? x.split(' :: ') : ['', x]; by.set(m, (by.get(m) || []).concat(w || [])); }
    for (const [m, w] of [...by].slice(0, 60)) console.log('    ' + m + (w.length ? '  @ ' + w.slice(0, 4).join(', ') + (w.length > 4 ? ' +' + (w.length - 4) : '') : ''));
    if (by.size > 60) console.log('    ... ' + (by.size - 60) + ' more');
  }
  if (res.same.size) console.log('unchanged (under 4.5:1 in the default style too, not lower now): ' + res.same.size);
  for (const [k, [c, b]] of [...res.same].sort()) console.log('    ' + k + ' ' + c + ':1 (default ' + b + ':1)');
  console.log((SHOTS ? 'screenshots: ' + SHOTS + ' · ' : '') + ((Date.now() - T0) / 1000).toFixed(1) + 's');
  return bad ? 1 : 0;
}

const sb = sandbox('look-check');
main(sb).then(code => { sb.cleanup(); process.exit(code); }, e => { console.error('FAIL look_check: ' + (e && e.stack || e)); sb.cleanup(); process.exit(1); });
