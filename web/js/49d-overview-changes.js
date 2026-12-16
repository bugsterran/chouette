// «Overview» «Changes» layer (#ovcp): one session's changed files (GET /api/session/changes) and one file's diff, over the cards from the right.
// Opens only on a click (top-right opener · card head · card «Changes»); Esc, an outside click and «Close» shut it, focus goes back to the opener.
// ⚠The body goes through the 30-diff renderers (splitDiff · diffHtml · sbsHtml), never diffBody (bound to the popup globals diffPick/sbsOn/...)
//   and never the 35c document-handler classes (.dfi[data-fi] .dwsbs .dwfull .dgrip .dfc .dscb .dtb [data-dnav]): they call diffShow on the main page.
// ⚠Rule 1: the list is metadata (path · +a −d); the body is the owner-approved git diff of the session's repo, shown in this pane only.
// ⚠Non-goal: file level only. A file another session also edited shows its whole diff against the base, other sessions' lines included.
// Width: 0 = the CSS default (75vw); a dragged width is clamped here and again by CSS to the viewport minus 48px.
const OVCP_TTL = 15, OVCP_WMIN = 640, OVCP_WMAX = 3840, OVCP_STEP = 24, OVCP_OPT_MAX = 40;
function ovcpW(v){ const n = Math.round(+v); return Number.isFinite(n) && n > 0 ? Math.max(OVCP_WMIN, Math.min(OVCP_WMAX, n)) : 0; }
// open: layer shown (never persisted) · ret: element focus returns to · sid: chosen session ('' = none yet) · pin: chosen by a person · seq/bseq: drop late list/body replies · d: last list reply · at: its fetch time (ms)
// pick {root, rel}: shown file · raw {k, d}: last body reply · want: body key in flight · body {key, pk, html}: what #ovcpb holds.
const OVCP = { open: false, ret: null, sid: '', pin: false, seq: 0, d: null, at: 0, busy: false, err: false, pick: null, raw: null, want: '', bseq: 0, body: null,
  w: ovcpW(lsGet('sidereus.ovcp.w', '')), sbs: lsGet('sidereus.ovcp.sbs', '0') === '1' };
const ovcpOwn = (o, k) => !!o && Object.prototype.hasOwnProperty.call(o, k);
// 40e FHL.last_sid {sid: newest edit t} and sid_meta {sid: {proj, n, top, todo?}} (7-day window); unknown = {} (never read as «no edits»).
function ovcpFh(k){ const f = typeof FHL !== 'undefined' ? FHL : null; return f && f.ok && f[k] && typeof f[k] === 'object' ? f[k] : {}; }
function ovcpLast(){ return ovcpFh('last_sid'); }
function ovcpMeta(sid){ const m = ovcpFh('sid_meta'); return ovcpOwn(m, sid) && m[sid] && typeof m[sid] === 'object' ? m[sid] : null; }
// R2 pure pick, only sessions with file-history edits (a pick with nothing to show is useless): live sessions that need a person
// (attention order, then «Needs you» cards), then the live sid with the newest edit, then the newest ended one. '' = empty-state line.
function ovcpPick(live, attnRows, lastSid){
  const L = lastSid && typeof lastSid === 'object' ? lastSid : {}, ls = (live || []).filter(x => x && x.sid && ovcpOwn(L, x.sid)), ids = new Set(ls.map(x => x.sid));
  for(const r of attnRows || []) if(r && r.sid && ids.has(r.sid)) return r.sid;
  const nd = ls.find(x => plNowSt(x) === 'need');
  if(nd) return nd.sid;
  const newest = ks => { let b = '', bt = -Infinity; ks.forEach(k => { const t = +L[k]; if(ovcpOwn(L, k) && Number.isFinite(t) && t > bt){ bt = t; b = k; } }); return b; };
  return newest(ls.map(x => x.sid)) || newest(Object.keys(L));
}
// Picks only while nothing is chosen; it decides what the opener shows and what the layer opens on (never opens it).
// ⚠A chosen session that ends stays selected (its files stay reachable); never jumps while reading.
// ⚠Waits for the first attention list (ATTN null = unknown): picking before it landed chose a lower-ranked session for good.
function ovcpSync(live){
  if(OVCP.sid || typeof ATTN === 'undefined' || !ATTN) return;
  const s = ovcpPick(live, ATTN.rows, ovcpLast());
  if(s) ovcpSet(s, false);
}
function ovcpSet(sid, pin){
  OVCP.pin = !!pin;
  if(sid === OVCP.sid) return false;
  Object.assign(OVCP, { sid, d: null, at: 0, busy: false, err: false, pick: null, raw: null, want: '', body: null });
  OVCP.seq++; OVCP.bseq++;   // replies still in flight for the old sid are dropped
  return true;
}
// Card head / card «Changes» (from = that element) / picker: select the session and open the layer on it.
function ovcpSelect(sid, pin, from){
  if(!sid) return;
  ovcpSet(sid, pin);
  if(from || !OVCP.open) ovcpOpen(from); else ovPaint();
}
// R2: opens only from a click. The list is refetched on open; focus moves into the layer.
function ovcpOpen(from){
  if(!OVCP.open || from) OVCP.ret = from && from.nodeType === 1 ? from : null;
  OVCP.open = true;
  if(!OVCP.busy) OVCP.at = 0;
  ovPaint();
  const h = ovcpHost();
  if(h && typeof h.focus === 'function' && !(h.contains && h.contains(document.activeElement))) h.focus({ preventScroll: true });
}
function ovcpClose(focus){
  if(!OVCP.open) return;
  OVCP.open = false;
  const r = OVCP.ret;
  OVCP.ret = null;
  ovPaint();
  if(!focus) return;
  const t = r && r.isConnected ? r : (document.querySelector ? document.querySelector('.ovw .ovcpo') : null);
  if(t && typeof t.focus === 'function') t.focus({ preventScroll: true });
}
function ovcpHost(){ return typeof document === 'object' && document && document.querySelector ? document.querySelector('.ovw .ovcp') : null; }
function ovcpRow(){ return OVCP.sid ? ovLive(SESS).find(x => x.sid === OVCP.sid) || null : null; }
// File history records Claude Code (no plat key) and pi only; another CLI's live row reads «does not record», never «no files».
function ovcpCan(x){ const p = x ? x.plat || 'cc' : 'cc'; return p === 'cc' || p === 'pi'; }
// Refetch every OVCP_TTL s while Overview shows and the layer is open (ovPaint runs only on the Overview tab).
function ovcpTick(ms){
  if(!OVCP.open || !OVCP.sid || OVCP.busy || !ovcpCan(ovcpRow())) return;
  if(OVCP.at && ms - OVCP.at < OVCP_TTL * 1000) return;
  ovcpLoad(ms);
}
function ovcpLoad(ms){
  const sid = OVCP.sid, q = ++OVCP.seq;
  OVCP.busy = true; OVCP.at = ms || Date.now();
  const done = (j, ok) => {
    if(q !== OVCP.seq || sid !== OVCP.sid) return;   // late reply for an old selection
    OVCP.busy = false;
    if(ok){ OVCP.d = j; OVCP.err = false; }
    else if(OVCP.d && OVCP.d.ok) OVCP.err = true;   // keep the last good list, say the refresh failed
    else OVCP.d = { ok: false };
    ovcpRender();
  };
  return getJSON('/api/session/changes?sid=' + encodeURIComponent(sid), { timeout: 30000 })
    .then(j => done(j, !!(j && j.ok && Array.isArray(j.repos))), () => done(null, false));
}
function ovcpRender(){
  const box = typeof document === 'object' && document ? document.getElementById('feed') : null;
  if(box && (typeof mainView === 'undefined' || mainView === 'ov')) ovcpPaint(box);
}
// Body scope: «Since session start» against the recorded base sha, else uncommitted (HEAD) — the label follows the same test.
function ovcpScope(r){ return r && r.kind === 'start' && /^[0-9a-f]{4,40}$/i.test(r.base || '') ? 'b:' + r.base : 'work'; }
function ovcpScopeTxt(r){ return ovcpScope(r) === 'work' ? T('Uncommitted') : T('Since session start'); }
function ovcpRepos(d){ return d && d.ok && Array.isArray(d.repos) ? d.repos.filter(r => r && typeof r.root === 'string' && r.root) : []; }
function ovcpFilesOf(r){ return Array.isArray(r.files) ? r.files.filter(f => f && typeof f.rel === 'string' && f.rel) : []; }
// Changed files first, then the edited-but-restored ones (same: true), per repo.
function ovcpSorted(r){ const fs = ovcpFilesOf(r); return fs.filter(f => !f.same).concat(fs.filter(f => f.same)); }
// R2 auto file: the first changed file; ⚠never a secret-named (sec) or restored (same) one.
function ovcpAuto(d){
  for(const r of ovcpRepos(d)) for(const f of ovcpFilesOf(r)) if(!f.sec && !f.same) return { root: r.root, rel: f.rel };
  return null;
}
// Current {repo, f}: the kept pick while it is still listed, else the auto file (stored, so a reorder never jumps the body).
function ovcpCur(){
  const d = OVCP.d, find = p => { if(!p) return null; for(const r of ovcpRepos(d)) if(r.root === p.root) for(const f of ovcpFilesOf(r)) if(f.rel === p.rel) return { repo: r, f }; return null; };
  let c = find(OVCP.pick);
  if(!c){ OVCP.pick = ovcpAuto(d); c = find(OVCP.pick); }
  return c;
}
// Project of a session: file history (most-edited file's repo), else the live row, else the loaded list's first repo.
function ovcpName(x, d, m){
  if(m && m.proj) return m.proj;
  if(x) return x.project || ovRepoName(x.cwd || '');
  const r = ovcpRepos(d)[0];
  return r ? r.proj || ovRepoName(r.root) : '';
}
// R3 task label: the newest To-do label the session recorded, else «N files · most-edited file». ⚠Never a prompt or any conversation text.
function ovcpTask(m){
  if(!m) return '';
  if(typeof m.todo === 'string' && m.todo) return m.todo;
  const n = +m.n;
  return n > 0 ? ovFilesTxt(n) + (m.top ? ' · ' + m.top : '') : '';
}
// Picker: live sessions with edits (or the chosen one) + ended sids from FHL.last_sid, newest edit first; ended ones capped, never the live or chosen.
function ovcpOpts(live, L, sel, selNm){
  const by = new Map(), o = (sid, x, nm) => { const m = ovcpMeta(sid); return { sid, t: +L[sid] || 0, live: !!x, nm: ovcpName(x, null, m) || nm || '', lab: ovcpTask(m) }; };
  (live || []).forEach(x => { if(x && x.sid && (ovcpOwn(L, x.sid) || x.sid === sel) && !by.has(x.sid)) by.set(x.sid, o(x.sid, x)); });
  const ended = Object.keys(L).filter(k => k && !by.has(k)).map(k => o(k, null, k === sel ? selNm : '')).sort((a, b) => b.t - a.t);
  const keep = ended.slice(0, OVCP_OPT_MAX);
  if(sel && !by.has(sel) && !keep.some(e => e.sid === sel)) keep.push(ended.find(e => e.sid === sel) || o(sel, null, selNm));
  return Array.from(by.values()).concat(keep).sort((a, b) => b.t - a.t);
}
// R3 «<project> · <task label> · <time>» (+ «Ended»); sid8 only in the title.
function ovcpOptTxt(o){
  const at = o.t > 0 && typeof hhmm === 'function' ? hhmm(o.t, { date: true }) : '';
  return [o.nm, o.lab, at, o.live ? '' : T('Ended')].filter(Boolean).join(' · ');
}
// Options grouped by project (<optgroup>), groups in order of their newest session; user data through esc() only.
function ovcpSelHtml(opts){
  const gs = new Map();
  opts.forEach(o => { const k = o.nm || ''; if(!gs.has(k)) gs.set(k, []); gs.get(k).push(o); });
  const opt = o => '<option value="' + esc(o.sid) + '" title="' + esc(sid8(o.sid)) + '"' + (o.sid === OVCP.sid ? ' selected' : '') + '>' + esc(ovcpOptTxt(o)) + '</option>';
  return '<select class=ovcpsel data-ovcpsel aria-label="' + esc(T('Session')) + '">' + Array.from(gs).map(g =>
    '<optgroup label="' + esc(g[0] || T('Unknown project')) + '">' + g[1].map(opt).join('') + '</optgroup>').join('') + '</select>';
}
// Distinct files in the loaded list (0 = not loaded or none).
function ovcpCount(d){ return ovcpRepos(d).reduce((n, r) => n + ovcpFilesOf(r).length, 0); }
// R1 opener at the right end of the KPI row: «Changes · <project> · N files» for the current pick, «Changes» alone when none.
function ovcpOpenerHtml(){
  const sid = OVCP.sid, m = sid ? ovcpMeta(sid) : null, x = sid ? ovcpRow() : null;
  const n = m && +m.n > 0 ? +m.n : ovcpCount(OVCP.d), lab = [T('Changes', 'chip'), sid ? ovcpName(x, OVCP.d, m) : '', sid && n ? ovFilesTxt(n) : ''].filter(Boolean).join(' · ');
  return '<button type=button class=ovcpo data-ovcpa=open aria-controls=ovcp aria-haspopup=dialog aria-expanded=' + (OVCP.open ? 'true' : 'false')
    + ' title="' + esc(T("Open this session's changed files") + (sid ? ' · ' + sid8(sid) : '')) + '">' + esc(lab) + '</button>';
}
function ovcpBtn(a, lab, tip, extra){ return '<button type=button class=ovcpbt data-ovcpa=' + a + (extra || '') + ' title="' + esc(tip || lab) + '">' + esc(lab) + '</button>'; }
// Header: picker · scope · «Work log» · «Open in window» · «Unified»/«Side by side» · «Close».
function ovcpHeadHtml(x, cur, cwd){
  const cl = '<button type=button class="ovcpbt ovcpcl" data-ovcpa=close title="' + esc(T('Close')) + '" aria-label="' + esc(T('Close')) + '">✕</button>';
  const opts = ovcpOpts(ovLive(SESS), ovcpLast(), OVCP.sid, ovcpName(x, OVCP.d));
  const sel = opts.length ? ovcpSelHtml(opts) : '';
  const r = cur ? cur.repo : ovcpRepos(OVCP.d)[0];
  return '<b class=ovcpt>' + esc(T('Changes', 'chip')) + '</b>' + sel + (r ? '<span class=ovcpx>' + esc(ovcpScopeTxt(r)) + '</span>' : '')
    + '<span class=ovcpsp></span>'
    + (cwd && OVCP.sid ? ovcpBtn('log', T('Work log'), T("Open this session's work log")) : '')
    + (cur ? ovcpBtn('win', T('Open in window'), T('Open this file in the diff window')) : '')
    + ovcpBtn('sbs', OVCP.sbs ? T('Side by side') : T('Unified'), T('Switch between side-by-side (IntelliJ style) and unified diff'), ' aria-pressed=' + (OVCP.sbs ? 'true' : 'false'))
    + cl;
}
// One file row. ⚠rel and root are user data: esc() only, never T().
function ovcpRowHtml(r, f, on){
  const n = f.same ? '<span class=ovcpsm>' + esc(T('No net change')) + '</span>' : f.bin ? '<span class=ovcpsm>bin</span>'
    : (Number.isFinite(+f.add) && Number.isFinite(+f.del) && f.add != null && f.del != null ? '<b class=ovcpa>+' + (+f.add) + '</b> <b class=ovcpd>−' + (+f.del) + '</b>' : '');
  const tip = f.rel + (f.sec ? '\n' + T('Secret-named file — shown only when clicked') : '') + (f.same ? '\n' + T('Edited, then restored — no difference from session start') : '');
  return '<button type=button class="ovcpi' + (on ? ' on' : '') + (f.same ? ' sm' : '') + (f.sec ? ' sec' : '') + '" data-ovcpr="' + esc(r.root) + '" data-ovcpp="' + esc(f.rel)
    + '" title="' + esc(tip) + '"' + (on ? ' aria-current=true' : '') + '>' + ficon(f.rel) + (f.st ? '<i class=ovcpst>' + esc(String(f.st).slice(0, 2)) + '</i>' : '')
    + '<span class=ovcpp>' + esc(f.rel) + '</span><span class=ovcpn>' + n + '</span></button>';
}
function ovcpNote(s){ return '<div class=ovcpnote>' + esc(s) + '</div>'; }
// File list grouped by repo; returns {html, msg} — msg = the one empty/unknown line the body shows instead of a diff.
function ovcpList(d, cur){
  if(!d) return { html: '', msg: T('Loading…') };
  if(!d.ok) return { html: '', msg: T('Could not load') };
  const rs = ovcpRepos(d);
  let n = 0, bad = 0;
  const h = rs.map(r => {
    const fs = ovcpSorted(r);
    n += fs.length;
    if(!Array.isArray(r.files)) bad++;
    return '<div class=ovcprg role=group aria-label="' + esc(r.proj || ovRepoName(r.root)) + '"><div class=ovcprh title="' + esc(r.root) + '"><b>' + esc(r.proj || ovRepoName(r.root)) + '</b><span>'
      + esc(ovcpScopeTxt(r)) + '</span></div>' + (Array.isArray(r.files) ? fs.map(f => ovcpRowHtml(r, f, !!cur && cur.repo === r && cur.f === f)).join('')
      : '<div class=ovcpe>' + esc(T('Could not load')) + '</div>') + '</div>';
  }).join('');
  const notes = (OVCP.err ? ovcpNote(T('Could not load')) : '') + (d.partial ? ovcpNote(T('Edit history is still being read — some files may be missing')) : '')
    + (d.cut ? ovcpNote(T('Some files are not listed')) : '');
  if(!n) return { html: notes + (bad ? h : ''), msg: bad ? T('Could not load') : T('No changed files since session start') };
  return { html: notes + h, msg: cur ? '' : T('Select a file to show its diff') };
}
// Body html from one /api/git/diff reply (filtered to one path by the server).
function ovcpDiffHtml(d, rel){
  if(!d || !d.ok) return '<div class=ovcpe>' + esc(d && d.msg ? TV(d) : T('Could not fetch')) + '</div>';
  const ps = splitDiff(d.diff || ''), one = ps.find(p => p.path === rel) || ps[0], lang = typeof agLang === 'function' ? agLang(rel) : '';
  if(one && one.isBin) return '<div class=ovcpe>' + esc(T('Binary file — git gives no line diff')) + '</div>';
  const src = one ? one.body : '';
  return (d.cutBytes ? ovcpNote(TV({ msg: 'First part of {n}KB only', vars: { n: Math.round(d.cutBytes / 1024) } })) : '')
    + (OVCP.sbs ? sbsHtml(src, lang, rel) : diffHtml(src, lang, rel));
}
function ovcpBodyUrl(r, f){
  return '/api/git/diff?cwd=' + encodeURIComponent(r.root) + '&scope=' + ovcpScope(r) + '&path=' + encodeURIComponent(f.rel) + (f.untr ? '&new=' + encodeURIComponent(f.rel) : '');
}
function ovcpBodyLoad(fk, r, f){
  const q = ++OVCP.bseq, sid = OVCP.sid;
  OVCP.want = fk;
  const done = d => { if(q !== OVCP.bseq || sid !== OVCP.sid) return; OVCP.want = ''; OVCP.raw = { k: fk, d }; ovcpRender(); };
  return getJSON(ovcpBodyUrl(r, f), { timeout: 30000 }).then(j => done(j && typeof j === 'object' ? j : { ok: false }), () => done({ ok: false }));
}
// 88e line comments on the pane body (s3 contract): pane target set before rendering, painted after each write.
function ovcpRvn(el, r){
  if(typeof rvnPaneSet === 'function') rvnPaneSet(OVCP.sid, r.root);
  if(typeof rvnPaint === 'function') rvnPaint(el);
}
function ovcpPut(el, key, pk, html, r){
  OVCP.body = { key, pk, html };
  if(setHtml(el, html) && r) ovcpRvn(el, r);
}
// Body = state line, restored note, binary line or the diff. Same key = setHtml writes nothing (scroll, selection and comment rows stay).
function ovcpBodyPaint(el, cur, msg){
  if(!cur){ ovcpPut(el, 'm\0' + msg, '', '<div class=ovcpe>' + esc(msg) + '</div>'); return; }
  const r = cur.repo, f = cur.f, pk = [OVCP.sid, r.root, f.rel].join('\0');
  if(f.same){
    ovcpPut(el, 'same\0' + pk, pk, '<div class=ovcpe>' + esc(T('Edited, then restored — no difference from session start')) + ' '
      + ovcpBtn('win', T('Open in window'), T('Open this file in the diff window')) + '</div>');
    return;
  }
  if(f.bin){ ovcpPut(el, 'bin\0' + pk, pk, '<div class=ovcpe>' + esc(T('Binary file — git gives no line diff')) + '</div>'); return; }
  const fk = [pk, ovcpScope(r), f.add, f.del, f.untr ? 1 : 0].join('\0');
  if(!OVCP.raw || OVCP.raw.k !== fk){
    if(OVCP.want !== fk) ovcpBodyLoad(fk, r, f);
    if(!OVCP.body || OVCP.body.pk !== pk) ovcpPut(el, 'load\0' + pk, pk, '<div class=ovcpe>' + esc(T('Loading…')) + '</div>');   // same file: the old body stays until the new one lands
    return;
  }
  const key = fk + '\0' + (OVCP.sbs ? 's' : 'u');
  if(OVCP.body && OVCP.body.key === key){ if(setHtml(el, OVCP.body.html)) ovcpRvn(el, r); return; }   // a recreated host is refilled
  if(OVCP.body && OVCP.body.pk === pk && typeof rvnEditing === 'function' && rvnEditing()) return;   // ⚠an open comment editor survives a refresh of the same file
  if(typeof rvnPaneSet === 'function') rvnPaneSet(OVCP.sid, r.root);
  ovcpPut(el, key, pk, ovcpDiffHtml(OVCP.raw.d, f.rel), r);
}
function ovcpFootHtml(x){
  const n = OVCP.sid && typeof rvnLoad === 'function' ? rvnLoad(OVCP.sid).length : 0;
  return '<span class=ovcpcn>' + esc(n === 1 ? T('1 comment') : TV({ msg: '{n} comments', vars: { n } })) + '</span>'
    + (x && x.cwd ? ovcpBtn('rv', T('Request changes'), T('Review and send a change request to this session (preview + confirm)')) : '');
}
// Header on top, then file list (left) | diff (right), footer; the grip is the layer's left edge.
const OVCP_SKEL = '<div class=ovcph></div><div class=ovcpm><div class=ovcpl></div><div class=ovcpb id=ovcpb></div></div><div class=ovcpft></div>'
  + '<div class=ovcpg tabindex=0 role=separator aria-orientation=vertical></div>';
// Fills the morph-kept host (data-mkeep): a recreated host (first paint, tab switch) gets the skeleton and its listeners again.
// A closed layer keeps its last content and does no work (no fetch, no repaint) until it opens.
function ovcpPaint(box){
  const host = box && typeof box.querySelector === 'function' ? box.querySelector('.ovw .ovcp') : null;
  if(!host) return;
  if(!host._ovcp){ host._ovcp = 1; host.innerHTML = OVCP_SKEL; ovcpWire(host); }
  ovcpSetW(OVCP.w, false);
  if(!OVCP.open) return;
  ovcpTop(box);
  const q = s => host.querySelector(s), x = ovcpRow(), d = OVCP.d;
  let cur = null, list = { html: '', msg: '' };
  if(!OVCP.sid) list.msg = T('No session has changed files yet');
  else if(x && !ovcpCan(x)) list.msg = T('File history does not record this CLI');
  else{ cur = ovcpCur(); list = ovcpList(d, cur); }
  const cwd = x && x.cwd ? x.cwd : (ovcpRepos(d)[0] || {}).root || '';
  morphHtml(q('.ovcph'), ovcpHeadHtml(x, cur, cwd));
  const sel = q('.ovcpsel');
  if(sel && sel.value !== OVCP.sid) sel.value = OVCP.sid;   // ⚠a select the person changed ignores later «selected» attributes
  morphHtml(q('.ovcpl'), list.html);
  ovcpBodyPaint(q('.ovcpb'), list.msg ? null : cur, list.msg);
  morphHtml(q('.ovcpft'), OVCP.sid ? ovcpFootHtml(x) : '');
  const g = q('.ovcpg'), lab = T('Resize the Changes layer — drag · arrows 24px · double-click/Home = default width');
  if(g && g.getAttribute('aria-label') !== lab){ g.setAttribute('aria-label', lab); g.title = lab; }
}
// Delegated from 49 ovClick (data-ovcpp / data-ovcpa targets in the layer and the opener).
function ovcpClick(t){
  const sid = OVCP.sid;
  if(t.hasAttribute('data-ovcpp')){ OVCP.pick = { root: t.getAttribute('data-ovcpr') || '', rel: t.getAttribute('data-ovcpp') || '' }; ovcpRender(); return; }
  const a = t.getAttribute('data-ovcpa'), x = ovcpRow();
  if(a === 'open'){ if(OVCP.open) ovcpClose(true); else ovcpOpen(t); return; }
  if(a === 'close'){ ovcpClose(true); return; }
  if(a === 'sbs'){ OVCP.sbs = !OVCP.sbs; lsSet('sidereus.ovcp.sbs', OVCP.sbs ? '1' : '0'); ovcpRender(); return; }
  if(a === 'log'){ const c = x && x.cwd ? x.cwd : (ovcpRepos(OVCP.d)[0] || {}).root; if(c && sid) sessOpenRow(c, sid); return; }
  if(a === 'win'){ const c = ovcpCur(); if(c) loadDiff(c.repo.root, c.f.rel, ovcpScope(c.repo), sid, sid); return; }
  if(a === 'rv' && x && x.cwd) rvOpen(x.cwd, sid);   // 88c drawer previews and confirms; the layer sends nothing itself (rule 7)
}
// Width lives in --ovcpw on #feed (morphHtml drops attributes the markup lacks); 0 = no property, the CSS default (75vw).
function ovcpSetW(w, save){
  OVCP.w = ovcpW(w);
  const f = typeof document === 'object' && document ? document.getElementById('feed') : null;
  if(f && f.style && f._ovcpw !== OVCP.w){
    f._ovcpw = OVCP.w;
    if(OVCP.w) f.style.setProperty('--ovcpw', OVCP.w + 'px'); else if(f.style.removeProperty) f.style.removeProperty('--ovcpw');
  }
  if(save){ if(OVCP.w) lsSet('sidereus.ovcp.w', String(OVCP.w)); else lsDel('sidereus.ovcp.w'); }
}
// Layer top = the header's bottom (it wraps to more rows at narrow widths), as --ovcpt on #feed.
function ovcpTop(f){
  const h = typeof document === 'object' && document && document.querySelector ? document.querySelector('body > header') : null;
  const t = h && h.getBoundingClientRect ? Math.max(0, Math.round(h.getBoundingClientRect().bottom)) : 0;
  if(f && f.style && t && f._ovcpt !== t){ f._ovcpt = t; f.style.setProperty('--ovcpt', t + 'px'); }
}
function ovcpCurW(host){ return OVCP.w || (host && host.getBoundingClientRect ? Math.round(host.getBoundingClientRect().width) : 0) || OVCP_WMIN; }
function ovcpWire(host){
  if(!host.addEventListener) return;
  host.addEventListener('change', e => { const s = e.target && e.target.closest ? e.target.closest('[data-ovcpsel]') : null; if(s && s.value) ovcpSelect(s.value, true); });
  // Grip on the layer's left edge: dragging left widens; the drag starts from the rendered width when none is saved.
  host.addEventListener('pointerdown', e => {
    const g = e.target && e.target.closest ? e.target.closest('.ovcpg') : null;
    if(!g || e.button) return;
    e.preventDefault();
    const x0 = e.clientX, w0 = ovcpCurW(host);
    dragTrack(e, g, ev => ovcpSetW(w0 + (x0 - ev.clientX), false), () => ovcpSetW(OVCP.w, true));
  });
  host.addEventListener('keydown', e => {
    if(!(e.target && e.target.classList && e.target.classList.contains('ovcpg'))) return;
    const k = e.key, dw = k === 'ArrowLeft' ? OVCP_STEP : k === 'ArrowRight' ? -OVCP_STEP : 0;
    if(dw){ e.preventDefault(); ovcpSetW(ovcpCurW(host) + dw, true); }
    else if(k === 'Home'){ e.preventDefault(); ovcpSetW(0, true); }
  });
  host.addEventListener('dblclick', e => { if(e.target && e.target.closest && e.target.closest('.ovcpg')) ovcpSetW(0, true); });
}
// R2 close: Esc in the bubble phase (88e's editor Esc and 08 popovers stop it first, so they close before the layer) and a click outside.
// ⚠Clicks on cards, the opener, other dialogs (review drawer, relay preview, confirm) and detached targets (a row a repaint replaced) keep it open.
const OVCP_KEEP = '.ovw .ovcp, .ovw .ovcpo, .ovw [data-ovcwd], #rvpop, #rvq, .ucf, .thpop, .tlhc, [role=dialog], #toasts';
function ovcpDocKey(e){
  if(!OVCP.open || e.key !== 'Escape' || e.defaultPrevented || e.isComposing) return;
  e.preventDefault();
  ovcpClose(true);
}
function ovcpDocClick(e){
  const t = e.target;
  if(!OVCP.open || !t || !t.closest || t.isConnected === false || t.closest(OVCP_KEEP)) return;
  ovcpClose(false);
}
if(typeof window === 'object' && !window._ovcpDoc && typeof document === 'object' && document && typeof document.addEventListener === 'function'){
  window._ovcpDoc = 1;
  document.addEventListener('keydown', ovcpDocKey);
  document.addEventListener('click', ovcpDocClick);
}
