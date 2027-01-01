// Colour sets of the Dial-up BBS style: html[data-ink=none|blue|grey], tokens in web/css/97a-look-ink.css, pick and switch in 90-settings.js.
// The sheets and the JS drawings hold ~1,900 colour literals made for the tones. inkOf turns one into a role of the set, or keeps its hue at a
// lightness that reads there; inkSheet does that for every rule of a document and can undo it exactly.
// ⚠No set = nothing is read or rewritten. ⚠No colour of a set is repeated here: the roles are read from the page.
const INK_ROLE = {bg: '--nx-bg', deep: '--nx-hover', soft: '--nx-rule', line: '--nx-field', t1: '--nx-t1', t2: '--nx-t2', t3: '--nx-t3', info: '--nx-info'};
const INK = {set: ''};   // roles, luminance bounds and answers of the set in use
function inkSet(){ const v = document.documentElement.dataset.ink; return v === 'blue' || v === 'grey' ? v : ''; }
const inkLin = x => (x /= 255) <= .04045 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4);
const inkLum = c => .2126 * inkLin(c[0]) + .7152 * inkLin(c[1]) + .0722 * inkLin(c[2]);
const inkCr = (a, b) => { const x = inkLum(a), y = inkLum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
const inkHex = c => '#' + c.slice(0, 3).map(x => Math.max(0, Math.min(255, Math.round(x))).toString(16).padStart(2, '0')).join('');
function inkRgb(h, s, l){
  const a = s * Math.min(l, 1 - l), f = n => { const k = (n + h / 30) % 12; return Math.round(255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))); };
  return [f(0), f(8), f(4)];
}
function inkHsl(v){   // [hue, saturation, lightness, chroma]
  const r = v[0] / 255, g = v[1] / 255, b = v[2] / 255, mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, d = mx - mn;
  if(!d) return [0, 0, l, 0];
  const h = mx === r ? ((g - b) / d + 6) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [h * 60, d / (1 - Math.abs(2 * l - 1)), l, d];
}
function inkParse(s){   // '#hex' | 'rgb()' | 'hsl()' | white | black -> [r, g, b, alpha], anything else null
  s = s === 'white' ? '#fff' : s === 'black' ? '#000' : String(s || '');
  let m = /^#([0-9a-f]{3,8})$/i.exec(s);
  if(m){
    const x = m[1].length < 6 ? [...m[1]].map(c => c + c).join('') : m[1];
    return x.length % 2 || x.length < 6 ? null : [0, 2, 4].map(i => parseInt(x.slice(i, i + 2), 16)).concat(x.length === 8 ? parseInt(x.slice(6), 16) / 255 : 1);
  }
  m = /^(rgb|hsl)a?\(([^()]*)\)$/i.exec(s);
  const n = m ? m[2].split(/[\s,\/]+/).filter(Boolean).map(x => /%$/.test(x) ? parseFloat(x) / 100 : parseFloat(x)) : [];
  if(n.length < 3 || n.some(isNaN)) return null;
  return (m[1].toLowerCase() === 'rgb' ? n.slice(0, 3) : inkRgb(n[0], n[1], n[2])).concat(n.length > 3 ? n[3] : 1);
}
// The same hue, moved up or down in lightness just until its luminance passes `lim`.
function inkFit(v, lim, up){
  if(up ? inkLum(v) >= lim : inkLum(v) <= lim) return v.slice(0, 3);
  const h = inkHsl(v); let lo = up ? h[2] : 0, hi = up ? 1 : h[2];
  for(let i = 0; i < 14; i++){
    const m = (lo + hi) / 2, x = inkLum(inkRgb(h[0], h[1], m));
    if(up){ if(x >= lim) hi = m; else lo = m; } else if(x <= lim) lo = m; else hi = m;
  }
  return inkRgb(h[0], h[1], up ? hi : lo);
}
function inkRoles(){
  const k = inkSet(); if(INK.set === k) return INK;
  INK.set = k; INK.seen = new Map(); INK.live = new Map(); if(!k) return INK;
  const cs = getComputedStyle(document.documentElement);
  INK.val = {}; for(const r in INK_ROLE) INK.val[r] = cs.getPropertyValue(INK_ROLE[r]).trim();
  INK.dark = k === 'blue';
  const L = r => inkLum(inkParse(INK.val[r])), far = INK.dark ? Math.max : Math.min, step = (l, n) => INK.dark ? (l + .05) * n - .05 : (l + .05) / n - .05;
  INK.tint = INK.dark ? (L('t3') + .05) / 4.6 - .05 : (L('t3') + .05) * 4.6 - .05;   // the strongest tint t3 still reads on (4.5:1 with room for rounding)
  INK.text = step(far(L('bg'), L('deep'), INK.tint), 4.6);   // text on the ground, the hover ground and that tint
  INK.mark = step(L('bg'), 3.05);   // a line, bar or dot on the page
  return INK;
}
// A role name or a hex; null = leave it. kind: text | bg | line | shadow, or fill | js (not known which: told from the lightness).
function inkOne(R, s, kind){
  const v = inkParse(s); if(!v || !v[3]) return null;
  const [h, , l, d] = inkHsl(v), a = v[3], D = R.dark, neutral = d <= .025 || (d <= .06 && l < .8) || (h >= 190 && h <= 250 && d <= .18);
  const veil = a < 1 && neutral && l < .3 && (D || a >= .25);   // the scrim behind a dialog or the tour
  if(veil && kind === 'js') return null;   // ⚠before js is told from the lightness: on a light ground a dark one reads as text, drawn solid
  if(kind === 'js' || kind === 'fill') kind = (D ? l < .3 : l > .8) ? 'bg' : 'text';
  if(kind === 'shadow'){ if(a < 1 && neutral) return null; kind = 'line'; }
  if(neutral){
    if(kind === 'text') return D ? (l < .2 ? null : l >= .75 ? 't1' : l >= .62 ? 't2' : 't3') : (l > .9 ? null : l < .2 ? 't1' : l < .3 ? 't2' : 't3');   // null = text that was on an inverted fill
    if(kind === 'line') return D ? (l < .2 || a < .5 ? 'soft' : l < .5 ? 'line' : 't2') : (l > .75 || a < .5 ? 'soft' : l > .5 ? 'line' : 't2');
    if(veil) return null;
    if(a < .5) return 'deep';
    return D ? (l < .115 ? 'bg' : l < .3 ? 'deep' : l < .5 ? 'soft' : 't2') : (l > .955 ? 'bg' : l > .8 ? 'deep' : l > .5 ? 'soft' : 't2');
  }
  if(kind === 'text') return inkHex(inkFit(v, R.text, D));
  if(kind === 'line' && a < .5) return 'soft';
  if(kind === 'bg' && (a < .5 || (D ? l < .3 : l > .8))){   // a tint: opaque, a fainter one nearer to the ground, and never so strong that t3 stops reading on it
    const t = Math.min(1, a < 1 ? a * 3 : d * (D ? 3 : 5)), w = a < .5 ? Math.min(1, .3 + a * 2) : 1, g = inkParse(R.val.bg);
    return inkHex(inkFit(inkRgb(h, D ? .75 : .45, D ? .14 + .1 * t : .79 - .09 * t), R.tint, !D).map((x, i) => g[i] + (x - g[i]) * w));
  }
  return inkHex(inkFit(v, R.mark, D));
}
function inkAsk(s, kind){ const R = inkRoles(), k = kind + s; let o = R.seen.get(k); if(o === undefined) R.seen.set(k, o = inkOne(R, s, kind)); return o; }
// One colour drawn by JS, in the set in use. No set, or not a colour literal = returned as it came.
function inkOf(s, kind){ if(!inkSet() || typeof s !== 'string') return s; const o = inkAsk(s, kind || 'js'); return o ? INK.val[o] || o : s; }
// A data scale (t 0..1) from the quiet ground to the accent, and the text that reads on a fill. '' = no set.
function inkMix(t){ if(!inkSet()) return ''; const R = inkRoles(), a = inkParse(R.val.deep), b = inkParse(R.val.info); return inkHex([0, 1, 2].map(i => a[i] + (b[i] - a[i]) * t)); }
const inkBw = b => inkCr([0, 0, 0], b) > inkCr([255, 255, 255], b) ? '#000' : '#fff';
function inkOn(fill){ const b = inkSet() && inkParse(fill); return b ? inkBw(b) : ''; }

const INK_RX = /url\([^)]*\)|var\((--[\w-]+)\s*,\s*(?:#[0-9a-f]{3,8}|(?:rgb|hsl)a?\([^()]*\))\s*\)|#[0-9a-f]{3,8}\b|(?:rgb|hsl)a?\([^()]*\)/gi;
const INK_LIT = /#[0-9a-f]{3,8}\b|(?:rgb|hsl)a?\(/i;
const inkKind = p => /^(color|caret-color|-webkit-text-fill-color)$/.test(p) ? 'text' : p === 'fill' ? 'fill' : /^background/.test(p) ? 'bg' : /shadow/.test(p) ? 'shadow' : /^--/.test(p) ? 'js' : 'line';
// A shorthand with a var() in it leaves its longhands empty, so these are asked by name too.
const INK_SHORT = ['background', 'border', 'border-top', 'border-right', 'border-bottom', 'border-left', 'border-color', 'outline', 'text-decoration'];
// A fallback reaches the screen only where its variable is not set for the whole page.
function inkSetVar(n){ let v = INK.live.get(n); if(v === undefined) INK.live.set(n, v = !!getComputedStyle(document.body || document.documentElement).getPropertyValue(n).trim()); return v; }
function inkValue(v, kind){
  return v.replace(INK_RX, (c, name) => {
    if(/^url/i.test(c) || (name && inkSetVar(name))) return c;
    if(name){ const i = c.indexOf(',') + 1; return c.slice(0, i) + inkValue(c.slice(i, -1).trim(), kind) + ')'; }
    const o = inkAsk(c, kind); return !o ? c : INK_ROLE[o] ? 'var(' + INK_ROLE[o] + ')' : o;   // ⚠a role as its variable: the grey set's title line has other values
  });
}
const inkRoleRgb = s => { for(const r in INK_ROLE) if(s === 'var(' + INK_ROLE[r] + ')') return inkParse(INK.val[r]); return inkParse(s); };
const INK_DONE = new WeakMap();
// Puts every rule of `doc` in the set, or back ('' or another set). ⚠Keyed by documentElement like lookSquare (90). ⚠A sheet added to `doc` afterwards is not covered.
// ⚠Undo writes the whole rule back, so square corners go on before this and off after it.
function inkSheet(doc, set){
  const de = doc.documentElement, had = INK_DONE.get(de); if((had ? had.set : '') === (set || '')) return;
  if(had){ had.was.forEach(q => { q[0].cssText = q[1]; }); INK_DONE.delete(de); }
  if(!set) return;
  inkRoles(); const was = [], put = [];   // ⚠written after the walk: a write between two computed reads would restyle the page each time
  const walk = rs => { for(const r of rs){
    const st = r.selectorText && r.style, old = st && !r.selectorText.includes('data-ink') ? st.cssText : '';   // ⚠not instanceof: a window's rules belong to another realm
    if(INK_LIT.test(old)){
      const now = {}, ps = [...st].filter(p => !/^--(?:nx|stat|lk)-/.test(p)).concat(INK_SHORT.filter(p => /var\(/.test(st.getPropertyValue(p))));
      for(const p of ps){ const v = st.getPropertyValue(p), n = v && INK_LIT.test(v) ? inkValue(v, inkKind(p)) : v; if(n !== v) now[p] = n; }
      if(Object.keys(now).length){
        const c = inkRoleRgb(now.color || st.color), b = inkRoleRgb(now['background-color'] || st.backgroundColor);
        if(c && b && c[3] === 1 && b[3] === 1 && inkCr(c, b) < 4.5) now.color = inkBw(b);   // text and fill of one rule moved apart from each other
        was.push([st, old]); put.push([st, now]);
      }
    }
    if(r.cssRules && r.cssRules.length) walk(r.cssRules);
  } };
  for(const sh of doc.styleSheets){ let rs; try{ rs = sh.cssRules; }catch(e){ continue; } walk(rs); }
  put.forEach(q => { for(const p in q[1]) q[0].setProperty(p, q[1][p], q[0].getPropertyPriority(p)); });
  INK_DONE.set(de, {set, was});
}
