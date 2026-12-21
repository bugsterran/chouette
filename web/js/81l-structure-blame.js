// ── Source viewer: hover blame (Structure › «Source») — GET /api/structure/blame (chouette/structure_blame.py)
// ⚠Metadata only (rule 1): hash · author · time · subject (repo content) and file-history labels (sid8 · model · Agent description).
// ⚠The popup may be a child window: state comes from the hovered document's window (_sp), and the tip lives in that document.
// ⚠Read-only: no gutter, no commit jump, no diff (non-goal). Edit mode (81k) and the template preview never show a tip.
const STR_BL_MS = 300;          // hover delay before the tip (and the first fetch)
const STR_BL_KEEP = 8;          // cached replies, oldest dropped
const STR_BL_RETRY_MS = 30000;  // an ok or unavailable reply is asked again on a hover after this (server cache TTL)
const STR_BL_PART_MS = 5000;    // a reply with partial file history is asked again on a hover after this
const STR_BL_QUIET = { root: 1, path: 1, list: 1, secret: 1, bin: 1, big: 1, link: 1, nogit: 1, demo: 1 };   // no tip, no error
const strBlC = {};              // p\nfile\nsha → adapted reply
const strBlLoad = {};           // same key → newest callback while in flight
function strBlKey(p, file, sha){ return p + '\n' + file + '\n' + sha; }
// Pure: server reply → {ok, n, commits, ranges, wt} | {none} (no tip) | {na} («Blame unavailable») | {stale} (sha differs).
// ⚠Unknown is not zero: a failed or unrecognised reply is «Blame unavailable», never an empty blame.
function strBlAdapt(j, sha){
  if(!j || typeof j !== 'object') return { ok: false, na: 1 };
  if(j.ok !== true) return STR_BL_QUIET[String(j.why || '')] ? { ok: false, none: 1 } : { ok: false, na: 1 };
  if(!Array.isArray(j.ranges)) return { ok: false, none: 1 };          // a bare {ok: true} (demo fallback) carries no blame
  if(String(j.sha || '') !== sha) return { ok: false, stale: 1 };
  const cm = (j.commits && typeof j.commits === 'object') ? j.commits : {}, commits = {};
  Object.keys(cm).forEach(h => { const c = cm[h] || {}; commits[h] = { a: String(c.a || ''), t: +c.t || 0, s: String(c.s || '') }; });
  const ranges = j.ranges.filter(r => Array.isArray(r) && +r[0] > 0 && +r[1] > 0)
    .map(r => [+r[0], +r[1], String(r[2] || '')]).sort((a, b) => a[0] - b[0]);
  const w = (j.wt && typeof j.wt === 'object') ? j.wt : {};
  return { ok: true, n: +j.n || 0, commits: commits, ranges: ranges,
           wt: { since: (w.since == null) ? null : +w.since || 0, partial: !!w.partial,
                 sessions: (Array.isArray(w.sessions) ? w.sessions : []).filter(e => e && typeof e === 'object') } };
}
// Pure: the range holding 1-based `line` → {h, c} (h '' = uncommitted) or null (outside every range).
function strBlAt(g, line){
  const rs = (g && g.ranges) || [];
  let lo = 0, hi = rs.length - 1;
  while(lo <= hi){
    const m = (lo + hi) >> 1, r = rs[m];
    if(line < r[0]) hi = m - 1;
    else if(line >= r[0] + r[1]) lo = m + 1;
    else return { h: r[2], c: r[2] ? (g.commits[r[2]] || null) : null };
  }
  return null;
}
// Pure: tip markup for one line; '' = no tip. Every repo or session string goes through esc(), never T().
function strBlTipHtml(g, line){
  if(!g) return '<div class=srbln>' + esc(T('Loading blame…')) + '</div>';
  if(g.stale) return '<div class=srbln>' + esc(T('Blame unavailable — file changed since it was opened')) + '</div>';
  if(g.na) return '<div class=srbln>' + esc(T('Blame unavailable')) + '</div>';
  if(!g.ok) return '';
  const r = strBlAt(g, line);
  if(!r) return '';
  if(r.h){
    const c = r.c || { a: '', t: 0, s: '' };
    return '<div class=srblh><code>⎇ ' + esc(r.h.slice(0, 7)) + '</code>' + (c.a ? ' · <b>' + esc(c.a) + '</b>' : '')
      + (c.t ? ' · ' + esc(agoAt(c.t)) : '') + '</div>' + (c.s ? '<div class=srbls>' + esc(c.s) + '</div>' : '');
  }
  const wt = g.wt || { since: null, partial: false, sessions: [] };
  const rows = wt.sessions.map(e => '<div class=srblr><b>' + esc(fhWho(e)) + '</b>'
    + [String(e.sid8 || ''), String(e.model || ''), +e.t ? agoAt(+e.t) : ''].filter(Boolean).map(x => ' · ' + esc(x)).join('') + '</div>');
  // ⚠`since: null` = last-commit time unknown: no session list is known, so «No recorded session» would claim zero.
  const none = (!rows.length && wt.since != null) ? '<div class=srbln>' + esc(T('No recorded session')) + '</div>' : '';
  return '<div class=srblh><b>' + esc(T('Uncommitted')) + '</b></div>' + rows.join('') + none
    + (wt.partial ? '<div class=srbln>' + esc(T('File history still loading')) + '</div>' : '');
}
function strBlPut(k, g){
  const ks = Object.keys(strBlC).filter(x => x !== k);
  if(ks.length >= STR_BL_KEEP) ks.slice(0, ks.length - STR_BL_KEEP + 1).forEach(x => { delete strBlC[x]; });
  strBlC[k] = g;
}
// Cached reply for this file version, or null while loading (one request per key; `cb` = the newest hover waiting on it).
function strBlGet(p, file, sha, cb){
  const k = strBlKey(p, file, sha), g = strBlC[k], age = g ? Date.now() - (g.at || 0) : 0;
  // ⚠A commit that leaves the bytes alone keeps the key, so ok and unavailable replies age out like the server's 30 s cache;
  //   a partial file history (never cached server-side) sooner. The age limit also stops the reply's own callback from looping.
  const keep = !!(g && g.ok), lim = !g ? 0 : (keep && g.wt.partial) ? STR_BL_PART_MS : (keep || g.na) ? STR_BL_RETRY_MS : Infinity;
  if(g && age <= lim) return g;
  const busy = Object.prototype.hasOwnProperty.call(strBlLoad, k);
  strBlLoad[k] = cb || null;
  if(busy) return keep ? g : null;
  const done = r => {
    const f = strBlLoad[k];
    delete strBlLoad[k];
    if(keep && !r.ok) r = Object.assign({}, g);     // a failed refresh keeps the ok reply it was refreshing
    r.at = Date.now(); strBlPut(k, r); if(f) f();
  };
  getJSON('/api/structure/blame?path=' + encodeURIComponent(p) + '&file=' + encodeURIComponent(file))
    .then(j => done(strBlAdapt(j, sha)))
    .catch(() => done({ ok: false, na: 1 }));
  return keep ? g : null;
}
// Pure: hover state → {p, file, sha} when blame may show, else null (edit mode, template preview, no file sha yet).
function strBlTarget(sp){
  const q = sp && sp.tree;
  if(!q || q.edit || !q.file) return null;
  if(strIsTpl(q.file) && strTplv === 'prev') return null;
  const fc = strTreeFc[q.p + '\n' + q.file];
  if(!fc || !fc.ok || !/^[0-9a-f]{64}$/.test(String(fc.sha || ''))) return null;
  return { p: q.p, file: q.file, sha: fc.sha };
}
// Pure: tip box (w×h) near the pointer (x, y) under/over the row, kept inside the W×H viewport; flips above near the bottom.
function strBlPlace(x, rt, w, h, W, H){
  const left = Math.max(4, Math.min(x + 12, W - w - 4));
  const top = (rt.bottom + 4 + h > H - 4) ? Math.max(4, rt.top - h - 4) : rt.bottom + 4;
  return { left: left, top: top };
}
function strBlHide(D){
  clearTimeout(D._srblT); D._srblT = 0; D._srblTr = null;
  if(D._srblMo){ D._srblMo.disconnect(); D._srblMo = null; }
  const t = D.getElementById('srbltip');
  if(t) t.remove();
}
function strBlShow(D, tr, x){
  const W = D.defaultView, tg = strBlTarget((W && W._sp) || strPop);
  if(D._srblTr !== tr || !tr.isConnected || !tg){ strBlHide(D); return; }
  const g = strBlGet(tg.p, tg.file, tg.sha, () => { if(D._srblTr === tr) strBlShow(D, tr, x); });   // a late reply re-checks the key
  const h = strBlTipHtml(g, +tr.getAttribute('data-l') || 0);
  if(!h){ const t0 = D.getElementById('srbltip'); if(t0) t0.remove(); return; }
  let t = D.getElementById('srbltip');
  if(!t){ t = D.createElement('div'); t.id = 'srbltip'; t.setAttribute('role', 'tooltip'); D.body.appendChild(t); }
  t.innerHTML = h;
  const p = strBlPlace(x, tr.getBoundingClientRect(), t.offsetWidth, t.offsetHeight, W.innerWidth, W.innerHeight);
  t.style.left = p.left + 'px'; t.style.top = p.top + 'px';
  // ⚠A pane repaint replaces the rows under a fixed tip: watch the code pane and hide on any child swap.
  const pane = tr.closest('.srtc');
  if(pane && !D._srblMo && W.MutationObserver){ D._srblMo = new W.MutationObserver(() => strBlHide(D)); D._srblMo.observe(pane, { childList: true }); }
}
// Bound once per #spbody (81b strTreeWire). Pointer rests on a code row for STR_BL_MS → tip; any scroll/key/click/blur hides it.
function strBlameWire(body){
  const D = body.ownerDocument, W = D.defaultView, hide = () => strBlHide(D);
  body.addEventListener('mouseover', ev => {
    const tr = ev.target.closest ? ev.target.closest('table.srft tr[data-l]') : null;
    if(tr === D._srblTr) return;
    strBlHide(D);
    if(!tr || !strBlTarget((W && W._sp) || strPop)) return;
    D._srblTr = tr;
    const x = ev.clientX;
    D._srblT = setTimeout(() => strBlShow(D, tr, x), STR_BL_MS);
  });
  body.addEventListener('mouseout', ev => {
    const to = ev.relatedTarget, tr = D._srblTr;
    if(tr && !(to && tr.contains(to))) hide();
  });
  body.addEventListener('scroll', hide, true);
  body.addEventListener('keydown', hide, true);
  body.addEventListener('click', hide, true);
  if(W) W.addEventListener('blur', hide);
}
